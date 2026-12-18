import os
import json
import base64
import re
import time
import tempfile
import threading
import pyperclip
import webview
import hashlib
import io
import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageOps, ImageGrab

CONFIG_FILE = 'config_min.json'

class Api:
    def __init__(self):
        self.save_dir_1 = os.path.expanduser("D:\\yifa\\1【每日杂图】")
        self.save_dir_2 = os.path.expanduser("D:\\yifa")
        self.load_config()
        self.temp_dir = os.path.join(tempfile.gettempdir(), "img_merge_min_temp")
        os.makedirs(self.temp_dir, exist_ok=True)
        self.last_image_hash = None
        self._minimize_requested = False
        self._dock_side = None
        self._dock_docked = False
        self._dock_busy = False
        self._dock_win_w = 420
        self._dock_win_h = 740

    def load_config(self):
        if os.path.exists(CONFIG_FILE):
            try:
                with open(CONFIG_FILE, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                    self.save_dir_1 = data.get('save_dir_1', self.save_dir_1)
                    self.save_dir_2 = data.get('save_dir_2', self.save_dir_2)
            except:
                pass

    def save_config(self):
        with open(CONFIG_FILE, 'w', encoding='utf-8') as f:
            json.dump({'save_dir_1': self.save_dir_1, 'save_dir_2': self.save_dir_2}, f)

    def choose_directory(self, index):
        result = webview.windows[0].create_file_dialog(webview.FOLDER_DIALOG)
        if result and len(result) > 0:
            if index == 1:
                self.save_dir_1 = result[0]
            else:
                self.save_dir_2 = result[0]
            self.save_config()
            return result[0]
        return None

    def request_minimize(self):
        self._minimize_requested = True
        return {"success": True}

    def get_clipboard(self):
        try:
            return pyperclip.paste()
        except:
            return ""

    def check_new_clipboard_image(self):
        try:
            img = ImageGrab.grabclipboard()
            if isinstance(img, Image.Image):
                img = img.convert("RGBA")
                buffered = io.BytesIO()
                img.save(buffered, format="PNG")
                img_bytes = buffered.getvalue()
                img_hash = hashlib.md5(img_bytes).hexdigest()
                if img_hash != self.last_image_hash:
                    self.last_image_hash = img_hash
                    b64_str = "data:image/png;base64," + base64.b64encode(img_bytes).decode('utf-8')
                    return {"has_new": True, "data": b64_str}
            elif isinstance(img, list) and len(img) > 0:
                filepath = img[0]
                if isinstance(filepath, str) and os.path.exists(filepath):
                    ext = os.path.splitext(filepath)[1].lower()
                    if ext in ['.png', '.jpg', '.jpeg', '.bmp', '.webp', '.gif']:
                        with Image.open(filepath) as pil_img:
                            pil_img = pil_img.convert("RGBA")
                            buffered = io.BytesIO()
                            pil_img.save(buffered, format="PNG")
                            img_bytes = buffered.getvalue()
                            img_hash = hashlib.md5(img_bytes).hexdigest()
                            if img_hash != self.last_image_hash:
                                self.last_image_hash = img_hash
                                b64_str = "data:image/png;base64," + base64.b64encode(img_bytes).decode('utf-8')
                                return {"has_new": True, "data": b64_str}
        except Exception:
            pass
        return {"has_new": False}

    def stash_temp_file(self, filename, b64_data):
        try:
            header, encoded = b64_data.split(",", 1)
            data = base64.b64decode(encoded)
            safe_name = f"{int(time.time()*1000)}_{filename}"
            filepath = os.path.join(self.temp_dir, safe_name)
            with open(filepath, "wb") as f:
                f.write(data)
            return filepath
        except:
            return ""

    @staticmethod
    def opencv_inpaint(pil_image, mask_image, radius=5):
        rgb = np.array(pil_image.convert("RGB"))
        mask = np.array(mask_image.convert("L"), dtype=np.uint8)
        if not np.any(mask):
            return pil_image.convert("RGBA")
        bgr = cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)
        repaired = cv2.inpaint(bgr, mask, radius, cv2.INPAINT_TELEA)
        return Image.fromarray(cv2.cvtColor(repaired, cv2.COLOR_BGR2RGB)).convert("RGBA")

    def save_blueprint(self, blueprint_json, is_single, path_index, custom_text):
        try:
            blueprint = json.loads(blueprint_json)
            clip_text = custom_text.strip()
            if clip_text:
                clip_text = re.sub(r'\s+', '', clip_text)
                clip_text = re.sub(r'[\\/*?:"<>|]', '', clip_text)[:100]
            if not clip_text:
                clip_text = "合成图片_" + time.strftime("%H%M%S")

            target_dir = self.save_dir_1 if path_index == 1 else self.save_dir_2
            if not target_dir or not os.path.exists(target_dir):
                target_dir = os.path.expanduser("~/Desktop")

            images_data = blueprint.get('images', [])
            if not images_data:
                return {"success": False, "msg": "无图片可保存"}

            bg_color = blueprint.get('bgColor', '#ffffff')

            if is_single:
                count = 0
                for i, d in enumerate(images_data):
                    img = Image.open(d['path']).convert("RGBA")
                    crop = d['crop']
                    cropped = img.crop((crop['left'], crop['top'], img.width - crop['right'], img.height - crop['bottom']))
                    if d.get('wholeInvert'):
                        cropped = ImageOps.invert(cropped.convert('RGB')).convert('RGBA')
                    solid_bg = Image.new('RGBA', cropped.size, bg_color)
                    solid_bg.paste(cropped, (0, 0), cropped)
                    cropped = solid_bg

                    if d.get('masks'):
                        for stroke in d['masks']:
                            mask = Image.new('L', cropped.size, 0)
                            draw = ImageDraw.Draw(mask)
                            pts = [(p['x'] - crop['left'], p['y'] - crop['top']) for p in stroke['points']]
                            if len(pts) > 1:
                                draw.line(pts, fill=255, width=stroke['size'], joint='curve')
                            elif len(pts) == 1:
                                rad = stroke['size'] / 2
                                draw.ellipse([pts[0][0]-rad, pts[0][1]-rad, pts[0][0]+rad, pts[0][1]+rad], fill=255)

                            stype = stroke.get('type', 'mosaic')
                            if stype == 'color':
                                layer_img = Image.new('RGBA', cropped.size, stroke.get('color', '#000000'))
                            elif stype == 'invert':
                                layer_img = ImageOps.invert(cropped.convert('RGB')).convert('RGBA')
                            else:
                                cropped = self.opencv_inpaint(cropped, mask)
                                continue
                            cropped.paste(layer_img, (0, 0), mask)

                    filename = f"{clip_text}_片段{i+1}.png"
                    cropped.save(os.path.join(target_dir, filename), "PNG")
                    count += 1
                return {"success": True, "msg": f"✅ 已极速保存 {count} 张单图到 路径{path_index}"}

            else:
                max_w = 0
                for d in images_data:
                    w = d['originalWidth'] - d['crop']['left'] - d['crop']['right']
                    if w > max_w: max_w = w

                total_h = 0
                layout = []
                for i, d in enumerate(images_data):
                    w = d['originalWidth'] - d['crop']['left'] - d['crop']['right']
                    h = d['originalHeight'] - d['crop']['top'] - d['crop']['bottom']
                    if w <= 0 or h <= 0: continue
                    scale = max_w / w
                    rw, rh = int(w * scale), int(h * scale)
                    layout.append({'data': d, 'rw': rw, 'rh': rh, 'scale': scale, 'y': total_h})
                    space = d.get('spacingBottom', 0) if i < len(images_data) - 1 else 0
                    total_h += rh + space

                bg = Image.new('RGB', (int(max_w), int(total_h)), bg_color)

                for item in layout:
                    d = item['data']
                    crop = d['crop']
                    img = Image.open(d['path']).convert("RGBA")
                    cropped = img.crop((crop['left'], crop['top'], img.width - crop['right'], img.height - crop['bottom']))
                    if d.get('wholeInvert'):
                        cropped = ImageOps.invert(cropped.convert('RGB')).convert('RGBA')
                    solid_bg = Image.new('RGBA', cropped.size, bg_color)
                    solid_bg.paste(cropped, (0, 0), cropped)
                    cropped = solid_bg
                    resized = cropped.resize((item['rw'], item['rh']), Image.Resampling.LANCZOS)

                    if d.get('masks'):
                        for stroke in d['masks']:
                            mask = Image.new('L', (item['rw'], item['rh']), 0)
                            draw = ImageDraw.Draw(mask)
                            pts = [(int((p['x'] - crop['left']) * item['scale']), int((p['y'] - crop['top']) * item['scale'])) for p in stroke['points']]
                            if len(pts) > 1:
                                draw.line(pts, fill=255, width=int(stroke['size'] * item['scale']), joint='curve')
                            elif len(pts) == 1:
                                rad = int(stroke['size'] * item['scale'] / 2)
                                draw.ellipse([pts[0][0]-rad, pts[0][1]-rad, pts[0][0]+rad, pts[0][1]+rad], fill=255)

                            stype = stroke.get('type', 'mosaic')
                            if stype == 'color':
                                layer_img = Image.new('RGBA', (item['rw'], item['rh']), stroke.get('color', '#000000'))
                            elif stype == 'invert':
                                layer_img = ImageOps.invert(resized.convert('RGB')).convert('RGBA')
                            else:
                                resized = self.opencv_inpaint(resized, mask)
                                continue
                            resized.paste(layer_img, (0, 0), mask)

                    if resized.mode == 'RGBA':
                        bg.paste(resized, (0, int(item['y'])), resized)
                    else:
                        bg.paste(resized, (0, int(item['y'])))

                filename = f"{clip_text}.jpg"
                bg.save(os.path.join(target_dir, filename), "JPEG", quality=95)
                return {"success": True, "msg": f"✅ 闪电保存成功: {filename}"}

        except Exception as e:
            return {"success": False, "msg": f"❌ 保存失败: {str(e)}"}

    def _get_screen_size(self):
        try:
            import ctypes
            u = ctypes.windll.user32
            return u.GetSystemMetrics(0), u.GetSystemMetrics(1)
        except Exception:
            return 1920, 1080

    def _get_cursor_pos(self):
        try:
            import ctypes
            pt = ctypes.wintypes.POINT()
            ctypes.windll.user32.GetCursorPos(ctypes.byref(pt))
            return pt.x, pt.y
        except Exception:
            return -1, -1

    def _get_window_rect(self):
        try:
            win = webview.windows[0]
            return int(win.x), int(win.y), int(win.width), int(win.height)
        except Exception:
            return 0, 0, self._dock_win_w, self._dock_win_h

    def _move_window(self, x, y):
        try:
            win = webview.windows[0]
            win.move(int(x), int(y))
        except Exception:
            pass

    def _slide_window(self, target_x, target_y, steps=8, delay=0.018):
        try:
            win = webview.windows[0]
            x0, y0 = int(win.x), int(win.y)
            for i in range(1, steps + 1):
                t = i / steps
                e = 1 - (1 - t) ** 2
                nx = int(x0 + (target_x - x0) * e)
                ny = int(y0 + (target_y - y0) * e)
                self._move_window(nx, ny)
                time.sleep(delay)
            self._move_window(int(target_x), int(target_y))
        except Exception:
            pass

    def dock_tick(self):
        if self._dock_busy:
            return {"side": self._dock_side, "docked": self._dock_docked}
        try:
            sw, sh = self._get_screen_size()
            wx, wy, ww, wh = self._get_window_rect()
            self._dock_win_w, self._dock_win_h = ww, wh
            cx, cy = self._get_cursor_pos()

            EDGE = 8
            PEEK = 6
            MARGIN = 2

            if self._dock_side is not None:
                if self._dock_side == 'left' and wx > 40:
                    self._dock_side = None
                    self._dock_docked = False
                elif self._dock_side == 'right' and (wx + ww) < sw - 40:
                    self._dock_side = None
                    self._dock_docked = False

            if self._dock_side is None:
                if wx <= EDGE:
                    self._dock_side = 'left'
                elif wx + ww >= sw - EDGE:
                    self._dock_side = 'right'

            if self._dock_side == 'left':
                in_trigger = (cx <= PEEK + 2) and (wy - MARGIN <= cy <= wy + wh + MARGIN)
                in_window = (wx <= cx <= wx + ww) and (wy - MARGIN <= cy <= wy + wh + MARGIN)
                if self._dock_docked:
                    if in_trigger or in_window:
                        self._dock_busy = True
                        threading.Thread(target=self._slide_and_release,
                                         args=(0, wy, False), daemon=True).start()
                else:
                    if not in_window and cx > ww + 10:
                        self._dock_busy = True
                        threading.Thread(target=self._slide_and_release,
                                         args=(-ww + PEEK, wy, True), daemon=True).start()

            elif self._dock_side == 'right':
                in_trigger = (cx >= sw - PEEK - 2) and (wy - MARGIN <= cy <= wy + wh + MARGIN)
                in_window = (wx <= cx <= wx + ww) and (wy - MARGIN <= cy <= wy + wh + MARGIN)
                if self._dock_docked:
                    if in_trigger or in_window:
                        self._dock_busy = True
                        threading.Thread(target=self._slide_and_release,
                                         args=(sw - ww, wy, False), daemon=True).start()
                else:
                    if not in_window and cx < sw - ww - 10:
                        self._dock_busy = True
                        threading.Thread(target=self._slide_and_release,
                                         args=(sw - PEEK, wy, True), daemon=True).start()

            return {"side": self._dock_side, "docked": self._dock_docked}
        except Exception:
            return {"side": self._dock_side, "docked": self._dock_docked}

    def _slide_and_release(self, tx, ty, docked):
        try:
            self._slide_window(tx, ty)
            self._dock_docked = docked
        finally:
            self._dock_busy = False


HTML_CONTENT = """
<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0, user-scalable=no">
<title>极简拼图 - 置顶</title>
<style>
    * { box-sizing: border-box; margin: 0; padding: 0; font-family: 'Segoe UI', Roboto, system-ui, sans-serif; }
    body { background: #eef2f7; display: flex; height: 100vh; overflow: hidden; user-select: none; }

    /* ===== 左侧窄竖栏（固定显示，不再隐藏）===== */
    .sidebar { width: 48px; background: white; border-right: 1px solid #ddd; flex-shrink: 0; height: 100vh; display: flex; flex-direction: column; align-items: center; padding: 6px 0; gap: 5px; overflow-y: auto; overflow-x: hidden; }
    .sidebar::-webkit-scrollbar { width: 4px; }
    .sidebar::-webkit-scrollbar-thumb { background: #cbd5e1; border-radius: 4px; }

    .icon-btn { width: 36px; height: 36px; display: flex; align-items: center; justify-content: center; background: #f8fafd; border: 1px solid #dce5ef; border-radius: 6px; cursor: pointer; font-size: 17px; transition: 0.15s; color: #2c3e58; flex-shrink: 0; }
    .icon-btn:hover { background: #eef3fc; border-color: #a0bbdf; }
    .icon-btn.active-single { background: #e8f0fe; border-color: #4b6cb7; color: #4b6cb7; }
    .icon-btn.active-locked { background: #4b6cb7; border-color: #4b6cb7; color: white; }
    .icon-btn.gallery-on { background: #e8f0fe; border-color: #4b6cb7; color: #4b6cb7; }
    .icon-btn.multiselect-on { background: #4b6cb7; border-color: #4b6cb7; color: white; }

    .text-btn { width: 36px; height: 36px; display: flex; align-items: center; justify-content: center; background: #f8fafd; border: 1px solid #dce5ef; border-radius: 6px; cursor: pointer; font-size: 16px; font-weight: bold; transition: 0.15s; color: #2c3e58; flex-shrink: 0; }
    .text-btn:hover { background: #eef3fc; border-color: #a0bbdf; }

    .path-btn { width: 36px; height: 36px; display: flex; align-items: center; justify-content: center; background: #f8fafd; border: 1px solid #dce5ef; border-radius: 6px; cursor: pointer; font-size: 17px; transition: 0.15s; color: #2c3e58; position: relative; flex-shrink: 0; }
    .path-btn:hover { background: #eef3fc; border-color: #a0bbdf; }
    .setting-gear { position: absolute; top: -2px; right: -2px; font-size: 9px; cursor: pointer; background: #fff; border: 1px solid #dce5ef; border-radius: 50%; width: 14px; height: 14px; display: flex; align-items: center; justify-content: center; }
    .setting-gear:hover { background: #eef3fc; }

    .num-btn { width: 36px; height: 36px; flex-shrink: 0; border: 1px solid #dce5ef; border-radius: 6px; background: #f8fafd; color: #2c3e58; text-align: center; font-size: 12px; font-weight: 600; outline: none; cursor: ns-resize; padding: 0; }
    .num-btn:focus { border-color: #4b6cb7; background: #fff; }
    .num-btn::-webkit-inner-spin-button, .num-btn::-webkit-outer-spin-button { -webkit-appearance: none; margin: 0; }

    .color-btn { width: 36px; height: 36px; flex-shrink: 0; border: 1px solid #dce5ef; border-radius: 6px; padding: 2px; background: #f8fafd; cursor: pointer; }

    .divider { width: 32px; height: 1px; background: #e2e8f0; flex-shrink: 0; margin: 2px 0; }

    /* ===== 主图区 ===== */
    .main-area { flex: 1; display: flex; flex-direction: column; height: 100vh; min-width: 0; }

    .preview-area { flex: 1; position: relative; background: #dadfe8; overflow: hidden; min-height: 0; }
    .canvas-wrapper { position: absolute; top: 0; left: 0; width: 100%; height: 100%; touch-action: none; cursor: grab; overflow: hidden; }
    canvas { position: absolute; transform-origin: 0 0; image-rendering: crisp-edges; }
    .empty-overlay { position: absolute; top: 0; left: 0; width: 100%; height: 100%; display: flex; align-items: center; justify-content: center; background: #f8fafc; cursor: pointer; z-index: 20; }
    .big-plus { background: rgba(75, 108, 183, 0.08); width: 160px; height: 160px; border-radius: 40px; display: flex; align-items: center; justify-content: center; border: 2px dashed #9bb4da; transition: 0.2s; }
    .big-plus:hover { transform: scale(1.05); }
    .big-plus span { font-size: 64px; font-weight: 300; color: #4b6cb7; }
    #cutLineGuide { position: absolute; left: 0; width: 100%; height: 2px; border-top: 2px dashed #ff3b30; pointer-events: none; display: none; z-index: 100; }
    #cutLineGuide::after { content: '✂️ 单击切割'; position: absolute; right: 20px; top: -24px; background: rgba(255,59,48,0.9); color: white; padding: 4px 8px; border-radius: 6px; font-size: 12px; font-weight: bold; }
    #brushCursor { position: absolute; border: 1.5px solid rgba(0,0,0,0.8); border-radius: 50%; pointer-events: none; display: none; z-index: 999; transform: translate(-50%, -50%); box-shadow: 0 0 0 1.5px rgba(255,255,255,0.8); }
    #dragTrash { position: fixed; display: none; z-index: 10000; pointer-events: none; transform: translate(14px, 14px); background: rgba(220,38,38,.94); color: white; border: 2px solid white; border-radius: 14px; padding: 8px 11px; font-size: 26px; box-shadow: 0 3px 14px rgba(0,0,0,.3); }
    #dragTrash.ready { background: #b91c1c; transform: translate(10px,10px) scale(1.18); }

    .bottom-resizer { height: 6px; background: #e2e8f0; cursor: ns-resize; flex-shrink: 0; transition: background 0.15s; position: relative; }
    .bottom-resizer:hover, .bottom-resizer.active { background: #4b6cb7; }

    .bottom-bar { flex-shrink: 0; display: flex; gap: 8px; padding: 8px; background: white; border-top: 1px solid #e2e8f0; }
    .bottom-bar textarea { flex: 55; min-width: 0; height: 100%; border: 1px solid #cbd5e1; border-radius: 6px; padding: 6px 8px; font-size: 13px; line-height: 1.3; resize: none; outline: none; color: #0f172a; }
    .bottom-bar textarea::placeholder { color: #94a3b8; font-size: 12px; }
    .save-btn { flex: 45; min-width: 0; height: 100%; background: #4b6cb7; color: white; border: none; border-radius: 8px; font-size: 14px; font-weight: bold; cursor: pointer; display: flex; justify-content: center; align-items: center; gap: 6px; transition: 0.2s; box-shadow: 0 3px 10px rgba(75,108,183,0.25); }
    .save-btn:hover { background: #3a579a; }
    .save-btn:active { transform: translateY(1px); }

    .thumbnail-sidebar { width: 150px; background: #f9fbfd; display: flex; flex-direction: column; flex-shrink: 0; height: 100vh; overflow: hidden; border-right: 1px solid #e6edf4; }
    .thumbnail-sidebar.hidden { display: none; }
    .thumbnail-header { padding: 9px 9px; background: white; border-bottom: 1px solid #e6edf4; display: flex; justify-content: space-between; align-items: center; flex-shrink: 0; }
    .thumbnail-header h4 { font-size: 11px; font-weight: 600; }
    .select-all-btn { background: #eef2f5; border: 1px solid #dce5ef; color: #4a627a; padding: 3px 7px; border-radius: 30px; font-size: 9px; font-weight: bold; cursor: pointer; transition: 0.2s; }
    .select-all-btn.active { background: #4b6cb7; border-color: #4b6cb7; color: white; }
    .thumbnail-list { flex: 1; overflow-y: auto; padding: 9px 6px; }
    .thumbnail-item { background: white; border-radius: 10px; margin-bottom: 9px; padding: 6px; cursor: pointer; border: 2px solid transparent; transition: 0.1s; box-shadow: 0 1px 3px rgba(0,0,0,0.05); position: relative; }
    .thumbnail-item.selected { border-color: #ff9900; background: #fffdf8; box-shadow: 0 2px 8px rgba(255,153,0,0.15); }
    .thumbnail-img { width: 100%; aspect-ratio: 130/80; height: auto; background: #f1f5f9; border-radius: 8px; display: flex; align-items: center; justify-content: center; margin-bottom: 4px; overflow: hidden; pointer-events: none; }
    .thumb-canvas { width: 100%; height: 100%; object-fit: contain; }
    .thumbnail-info { display: flex; justify-content: space-between; align-items: center; font-size: 9px; }
    .thumbnail-del { color: #aaa; font-size: 12px; cursor: pointer; padding: 0 3px; }
    .drag-hint { height: 3px; background: #ff9900; margin: 2px 0; opacity: 0; transition: 0.1s; }
    .drag-hint.active { opacity: 1; }
    .empty-thumbnails { text-align: center; padding-top: 20px; color: #aaa; font-size: 11px; }
</style>
</head>
<body>
<div id="dragTrash">🗑️</div>

<!-- 左侧窄竖栏（固定显示） -->
<div class="sidebar">
    <div class="icon-btn" id="addBtn" title="添加图片">➕</div>
    <div class="icon-btn" id="galleryBtn" onclick="toggleGallery()" title="图库">🖼️</div>
    <div class="icon-btn" id="expandBtn" title="扩展（向外拖拽留白）">⤡</div>
    <div class="icon-btn" onclick="clearAll()" title="清空">🗑️</div>
    <div class="icon-btn" id="multiSelectSideBtn" title="多选">多</div>
    <div class="divider"></div>
    <div class="icon-btn" id="colorBtn" title="画笔">🖌️</div>
    <div class="icon-btn" id="invertBtn" title="画笔反相">🌗</div>
    <div class="icon-btn" id="invertWholeBtn" title="整图反相">🔄</div>
    <div class="icon-btn" id="mosaicBtn" title="智能修复">修</div>
    <div class="divider"></div>
    <div class="path-btn" onclick="saveLongImage(1, false)" title="保存长图到路径1">
        <div class="setting-gear" onclick="changeDir(1); event.stopPropagation();" title="更改路径1">⚙</div>
        📂1
    </div>
    <div class="path-btn" onclick="saveLongImage(2, false)" title="保存长图到路径2">
        <div class="setting-gear" onclick="changeDir(2); event.stopPropagation();" title="更改路径2">⚙</div>
        📂2
    </div>
    <div class="path-btn" id="saveSingleBtn" title="存单张">📸</div>
    <div class="divider"></div>
    <input type="number" id="spacingNumber" class="num-btn" min="0" max="1000" value="0" title="间距（滚轮±1）">
    <input type="number" id="brushSizeNumber" class="num-btn" min="1" max="150" value="40" title="画笔粗细（滚轮±1）">
    <input type="color" id="brushColor" class="color-btn" value="#ffffff" title="画笔颜色">
    <input type="color" id="bgColor" class="color-btn" value="#ffffff" title="背景色">
    <div class="divider"></div>
    <div class="text-btn" onclick="fitAllView()" title="显示全部">全</div>
</div>

<!-- 图库栏（默认隐藏） -->
<div class="thumbnail-sidebar hidden" id="thumbnailSidebar">
    <div class="thumbnail-header">
        <h4>图库 (<span id="imgCount">0</span>)</h4>
        <button class="select-all-btn" id="multiSelectToggleBtn" title="开启/关闭多选">多选</button>
    </div>
    <div class="thumbnail-list" id="thumbnailList"><div class="empty-thumbnails">空空如也</div></div>
</div>

<!-- 主图区 -->
<div class="main-area">
    <div class="preview-area" id="previewContent">
        <div class="canvas-wrapper" id="canvasWrapper">
            <canvas id="previewCanvas"></canvas>
            <div id="cutLineGuide"></div>
            <div id="brushCursor"></div>
        </div>
        <div id="emptyOverlay" class="empty-overlay">
            <div class="big-plus"><span>+</span></div>
        </div>
        <input type="file" id="fileInput" multiple accept="image/*" style="display:none">
    </div>

    <div class="bottom-resizer" id="bottomResizer" title="上下拖动调整底部高度"></div>

    <div class="bottom-bar" id="bottomBar">
        <textarea id="filenameInput" placeholder="命名 (自动读取剪贴板)，空格和非法字符自动抹除"></textarea>
        <button class="save-btn" onclick="saveLongImage(1, true)" title="存长图到路径1并清空">⬇️ 存长图并清空</button>
    </div>
</div>

<script>
const CURSOR_UP = `url('data:image/svg+xml;utf8,<svg xmlns="http://www.w3.org/2000/svg" width="28" height="28" viewBox="0 0 24 24"><path d="M12 2l-7 8h4.5v12h5V10H19z" fill="%23ff9900" stroke="white" stroke-width="1.5"/></svg>') 14 2, pointer`;
const CURSOR_DOWN = `url('data:image/svg+xml;utf8,<svg xmlns="http://www.w3.org/2000/svg" width="28" height="28" viewBox="0 0 24 24"><path d="M12 22l7-8h-4.5V2h-5v12H5z" fill="%23ff9900" stroke="white" stroke-width="1.5"/></svg>') 14 22, pointer`;

const BOTTOM_BAR_MIN = 48;
const BOTTOM_BAR_DEFAULT = 192;
const STORAGE_KEY = 'imgMergeBottomBarHeight';

let images = [];
let historyStack = [];
let historyIndex = -1;
let activeTool = null;
let toolState = 0;
let isCutMode = false;
let isMultiSelectMode = false;
let isExpandMode = false;
let transformMatrix = { x: 0, y: 0, scale: 1 };
let canvasSize = { width: 800, height: 400 };
let imageHitBoxes = [];
let isPanning = false;
let isDrawing = false;
let isSpacebarDown = false;
let lastMousePos = { x: 0, y: 0 };
let lastMouseX = 0, lastMouseY = 0;
let activeDrag = null;
let hoverTarget = null;
let filenameManualEdited = false;

const previewCanvas = document.getElementById('previewCanvas');
const canvasWrapper = document.getElementById('canvasWrapper');
const cutLineGuide = document.getElementById('cutLineGuide');
const emptyOverlay = document.getElementById('emptyOverlay');
const bottomBar = document.getElementById('bottomBar');
const bottomResizer = document.getElementById('bottomResizer');
const filenameInput = document.getElementById('filenameInput');

function getMaxBottomBarHeight() {
    return Math.max(BOTTOM_BAR_MIN, Math.floor(window.innerHeight * 0.6));
}

function applyBottomBarHeight(h) {
    const maxH = getMaxBottomBarHeight();
    h = Math.max(BOTTOM_BAR_MIN, Math.min(maxH, parseInt(h) || BOTTOM_BAR_DEFAULT));
    bottomBar.style.height = h + 'px';
    if (typeof queueRenderPreview === 'function') queueRenderPreview();
    return h;
}

function loadBottomBarHeight() {
    let saved = parseInt(localStorage.getItem(STORAGE_KEY) || '');
    applyBottomBarHeight(isNaN(saved) ? BOTTOM_BAR_DEFAULT : saved);
}

let isResizingBottom = false;
let resizeStartY = 0;
let resizeStartH = 0;

bottomResizer.addEventListener('mousedown', (e) => {
    if (e.button !== 0) return;
    e.preventDefault();
    isResizingBottom = true;
    resizeStartY = e.clientY;
    resizeStartH = bottomBar.getBoundingClientRect().height;
    bottomResizer.classList.add('active');
    document.body.style.cursor = 'ns-resize';
});

window.addEventListener('mousemove', (e) => {
    if (!isResizingBottom) return;
    const dy = resizeStartY - e.clientY;
    applyBottomBarHeight(resizeStartH + dy);
});

window.addEventListener('mouseup', () => {
    if (isResizingBottom) {
        isResizingBottom = false;
        bottomResizer.classList.remove('active');
        document.body.style.cursor = '';
        const cur = parseInt(bottomBar.style.height) || BOTTOM_BAR_DEFAULT;
        localStorage.setItem(STORAGE_KEY, String(cur));
    }
});

window.addEventListener('resize', () => {
    const cur = parseInt(bottomBar.style.height) || BOTTOM_BAR_DEFAULT;
    const maxH = getMaxBottomBarHeight();
    if (cur > maxH) {
        const clamped = applyBottomBarHeight(maxH);
        localStorage.setItem(STORAGE_KEY, String(clamped));
    }
    if (typeof queueRenderPreview === 'function') queueRenderPreview();
});

/* ===== 剪贴板自动填充（修复：切回前台立即读 + 手动编辑保护）===== */
filenameInput.addEventListener('input', () => { filenameManualEdited = true; });

let pyApiReady = false;
let lastClipboardText = "";

function pollClipboard() {
    if (!pyApiReady) return;
    pywebview.api.get_clipboard().then(text => {
        if (text !== lastClipboardText) {
            lastClipboardText = text;
            if (text && text.trim().length > 0 && !filenameManualEdited) {
                filenameInput.value = text;
            }
        }
        return pywebview.api.check_new_clipboard_image();
    }).then(res => {
        if (res && res.has_new) {
            fetch(res.data).then(r => r.blob()).then(blob => {
                let file = new File([blob], "自动录入_" + Date.now() + ".png", {type: "image/png"});
                uploadFiles([file], 'clipboard');
            }).catch(e => console.error(e));
        }
    }).catch(e => {});
}

window.addEventListener('pywebviewready', function() {
    pyApiReady = true;
    setInterval(pollClipboard, 250);
    window.addEventListener('focus', () => { pollClipboard(); });
    setInterval(() => {
        if (!pyApiReady) return;
        pywebview.api.dock_tick().catch(() => {});
    }, 120);
});

function changeDir(index) {
    if(!pyApiReady) return;
    pywebview.api.choose_directory(index).then(path => {});
}

function toggleGallery() {
    const sb = document.getElementById('thumbnailSidebar');
    const btn = document.getElementById('galleryBtn');
    const hidden = sb.classList.toggle('hidden');
    btn.classList.toggle('gallery-on', !hidden);
    setTimeout(() => queueRenderPreview(true), 30);
}

function buildBlueprint() {
    return {
        bgColor: document.getElementById('bgColor').value,
        images: images.map(img => ({
            path: img.localPath, crop: img.crop, spacingBottom: img.spacingBottom || 0,
            masks: img.masks, wholeInvert: !!img.wholeInvert,
            originalWidth: img.originalWidth, originalHeight: img.originalHeight
        }))
    };
}

function saveLongImage(pathIndex, autoClear) {
    if(images.length === 0) return;
    if(!pyApiReady) return;
    let blueprint = buildBlueprint();
    let customName = filenameInput.value;
    pywebview.api.save_blueprint(JSON.stringify(blueprint), false, pathIndex, customName).then(res => {
        if (res.success && autoClear) {
            images = [];
            saveHistory();
            renderThumbnails();
            queueRenderPreview(true);
            filenameInput.value = '';
            filenameManualEdited = false;
        }
    });
}

document.getElementById('saveSingleBtn').addEventListener('click', () => {
    if (images.length === 0) return;
    if (!pyApiReady) return;
    let blueprint = buildBlueprint();
    let customName = filenameInput.value;
    pywebview.api.save_blueprint(JSON.stringify(blueprint), true, 2, customName).then(res => {
        if (res.success) {
            images = [];
            saveHistory();
            renderThumbnails();
            queueRenderPreview(true);
            filenameInput.value = '';
            filenameManualEdited = false;
        }
    });
});

function saveHistory() {
    const state = images.map(img => ({
        id: img.id, name: img.name, imgObj: img.imgObj, pixelCanvas: img.pixelCanvas,
        localPath: img.localPath, originalWidth: img.originalWidth, originalHeight: img.originalHeight,
        crop: { ...img.crop }, spacingBottom: img.spacingBottom, selected: img.selected,
        masks: JSON.parse(JSON.stringify(img.masks)), wholeInvert: !!img.wholeInvert
    }));
    if (historyIndex < historyStack.length - 1) historyStack = historyStack.slice(0, historyIndex + 1);
    historyStack.push(state); historyIndex++; updateUI();
}

function restoreHistory(index) {
    if (index < 0 || index >= historyStack.length) return;
    historyIndex = index;
    images = historyStack[index].map(img => ({ ...img, crop: { ...img.crop }, masks: JSON.parse(JSON.stringify(img.masks)) }));
    updateUI(); renderThumbnails(); queueRenderPreview(true);
}

document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape') {
        e.preventDefault();
        if (pyApiReady) pywebview.api.request_minimize().catch(() => {});
        return;
    }
    if (e.key === 'Enter' && !e.ctrlKey && !e.shiftKey && !e.altKey) {
        e.preventDefault();
        if (images.length > 0) {
            if (document.activeElement) document.activeElement.blur();
            saveLongImage(1, true);
        }
        return;
    }
    if (e.target.tagName === 'INPUT' || e.target.tagName === 'TEXTAREA') return;
    if (e.code === 'Space') {
        e.preventDefault();
        if (!isSpacebarDown) { isSpacebarDown = true; updateCursor({clientX: lastMouseX, clientY: lastMouseY}); updateBrushCursor(); }
    }
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'z') { e.preventDefault(); e.shiftKey ? restoreHistory(historyIndex + 1) : restoreHistory(historyIndex - 1); }
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'y') { e.preventDefault(); restoreHistory(historyIndex + 1); }
});

document.addEventListener('keyup', (e) => {
    if (e.target.tagName === 'INPUT' || e.target.tagName === 'TEXTAREA') return;
    if (e.code === 'Space') {
        e.preventDefault(); isSpacebarDown = false;
        updateCursor({clientX: lastMouseX, clientY: lastMouseY}); updateBrushCursor();
    }
});

function generatePixelCanvas(imgObj, originalWidth, originalHeight) {
    const sw = Math.max(1, Math.min(imgObj.width, Math.floor(originalWidth * 0.04)));
    const sh = Math.max(1, Math.min(imgObj.height, Math.floor(originalHeight * 0.04)));
    const c = document.createElement('canvas'); c.width = sw; c.height = sh;
    const ctx = c.getContext('2d'); ctx.imageSmoothingEnabled = false;
    ctx.drawImage(imgObj, 0, 0, sw, sh);
    return c;
}

function updateUI() {
    emptyOverlay.style.display = images.length === 0 ? 'flex' : 'none';
    document.getElementById('imgCount').innerText = images.length;
    let selectedImgs = images.filter(i => i.selected);
    let spacing = selectedImgs.length > 0 ? (selectedImgs[0].spacingBottom || 0) : 0;
    document.getElementById('spacingNumber').value = spacing;
    document.getElementById('multiSelectSideBtn').classList.toggle('multiselect-on', isMultiSelectMode);
}

function toggleMultiSelect() {
    isMultiSelectMode = !isMultiSelectMode;
    document.getElementById('multiSelectToggleBtn').classList.toggle('active', isMultiSelectMode);
    document.getElementById('multiSelectSideBtn').classList.toggle('multiselect-on', isMultiSelectMode);
    if (isMultiSelectMode) { images.forEach(img => img.selected = true); }
    else { images.forEach(img => img.selected = false); }
    updateUI(); renderThumbnails(); queueRenderPreview();
}

document.getElementById('multiSelectToggleBtn').addEventListener('click', toggleMultiSelect);
document.getElementById('multiSelectSideBtn').addEventListener('click', toggleMultiSelect);

document.getElementById('expandBtn').addEventListener('click', function() {
    isExpandMode = !isExpandMode;
    this.classList.toggle('active-locked', isExpandMode);
});

function renderThumbnails() {
    const container = document.getElementById('thumbnailList');
    if (images.length === 0) { container.innerHTML = '<div class="empty-thumbnails">空空如也</div>'; return; }
    container.innerHTML = '';
    images.forEach((item, idx) => {
        if (idx > 0) { const hint = document.createElement('div'); hint.className = 'drag-hint'; container.appendChild(hint); }
        const div = document.createElement('div');
        div.className = `thumbnail-item ${item.selected ? 'selected' : ''}`;
        div.draggable = true; div.dataset.index = idx;
        div.addEventListener('dragstart', (e) => { e.dataTransfer.setData('text/plain', idx); div.classList.add('dragging'); document.querySelectorAll('.drag-hint').forEach(h => h.classList.add('active')); });
        div.addEventListener('dragend', () => { div.classList.remove('dragging'); document.querySelectorAll('.drag-hint').forEach(h => h.classList.remove('active')); });
        div.addEventListener('dragover', e => e.preventDefault());
        div.addEventListener('drop', (e) => { e.preventDefault(); const from = parseInt(e.dataTransfer.getData('text/plain')); if (from !== idx) { let moved = images.splice(from, 1)[0]; images.splice(idx, 0, moved); saveHistory(); renderThumbnails(); queueRenderPreview(); } });
        div.addEventListener('click', (e) => {
            if (!e.target.classList.contains('thumbnail-del')) {
                if (isMultiSelectMode) item.selected = !item.selected;
                else { images.forEach(i => i.selected = false); item.selected = true; }
                updateUI(); renderThumbnails(); queueRenderPreview();
            }
        });
        div.innerHTML = `<div class="thumbnail-img"><canvas class="thumb-canvas" width="130" height="80"></canvas></div><div class="thumbnail-info"><span>${idx+1}. ${item.name.slice(0,10)}</span><span class="thumbnail-del">✕</span></div>`;
        div.querySelector('.thumbnail-del').addEventListener('click', (e) => { e.stopPropagation(); images.splice(idx, 1); saveHistory(); renderThumbnails(); queueRenderPreview(images.length===0); });
        container.appendChild(div);
        const tCtx = div.querySelector('.thumb-canvas').getContext('2d');
        const c = item.crop; const sw = Math.max(1, item.originalWidth - c.left - c.right); const sh = Math.max(1, item.originalHeight - c.top - c.bottom);
        const scale = Math.min(130/sw, 80/sh) * 0.9;
        tCtx.fillStyle = '#f1f5f9'; tCtx.fillRect(0,0,130,80);
        const sx = item.imgObj.width / item.originalWidth; const sy = item.imgObj.height / item.originalHeight;
        tCtx.drawImage(item.imgObj, c.left*sx, c.top*sy, sw*sx, sh*sy, (130-sw*scale)/2, (80-sh*scale)/2, sw*scale, sh*scale);
    });
}

function applySpacing(val) {
    val = Math.max(0, Math.min(1000, parseInt(val) || 0));
    document.getElementById('spacingNumber').value = val;
    images.filter(img => img.selected).forEach(img => img.spacingBottom = val);
    queueRenderPreview();
}
const spacingEl = document.getElementById('spacingNumber');
spacingEl.addEventListener('input', (e) => applySpacing(e.target.value));
spacingEl.addEventListener('change', saveHistory);
spacingEl.addEventListener('wheel', (e) => {
    e.preventDefault();
    let cur = parseInt(spacingEl.value) || 0;
    applySpacing(cur + (e.deltaY > 0 ? -1 : 1));
    saveHistory();
}, { passive: false });

function applyBrushSize(val) {
    val = Math.max(1, Math.min(150, parseInt(val) || 40));
    document.getElementById('brushSizeNumber').value = val;
    updateBrushCursor();
}
const brushSizeEl = document.getElementById('brushSizeNumber');
brushSizeEl.addEventListener('input', (e) => applyBrushSize(e.target.value));
brushSizeEl.addEventListener('wheel', (e) => {
    if(toolState === 0) return;
    e.preventDefault();
    let cur = parseInt(brushSizeEl.value) || 40;
    applyBrushSize(cur + (e.deltaY > 0 ? -1 : 1));
}, { passive: false });

document.getElementById('bgColor').addEventListener('input', queueRenderPreview);
document.getElementById('brushColor').addEventListener('input', queueRenderPreview);

let toolClickTimer = null;
let pendingTool = null;
function handleToolClick(type) {
    if (pendingTool === type && toolClickTimer) {
        clearTimeout(toolClickTimer); toolClickTimer = null; pendingTool = null;
        activeTool = type; toolState = 2; updateToolUI(); return;
    }
    pendingTool = type;
    if (toolClickTimer) clearTimeout(toolClickTimer);
    toolClickTimer = setTimeout(() => {
        toolClickTimer = null; pendingTool = null;
        if (activeTool === type) { toolState = toolState === 0 ? 1 : 0; }
        else { activeTool = type; toolState = 1; }
        updateToolUI();
    }, 300);
}

document.getElementById('colorBtn').addEventListener('click', () => handleToolClick('color'));
document.getElementById('invertBtn').addEventListener('click', () => handleToolClick('invert'));
document.getElementById('mosaicBtn').addEventListener('click', () => handleToolClick('mosaic'));
document.getElementById('invertWholeBtn').addEventListener('click', () => {
    const selected = images.filter(img => img.selected);
    if (!selected.length) return;
    selected.forEach(img => { img.wholeInvert = !img.wholeInvert; });
    saveHistory(); renderThumbnails(); queueRenderPreview(true);
    document.getElementById('invertWholeBtn').classList.toggle('active-single', selected.some(img => img.wholeInvert));
});

function updateToolUI() {
    ['color', 'invert', 'mosaic'].forEach(t => {
        let btn = document.getElementById(t + 'Btn');
        btn.className = 'icon-btn';
        if (activeTool === t) {
            if (toolState === 1) btn.classList.add('active-single');
            if (toolState === 2) btn.classList.add('active-locked');
        }
    });
    isCutMode = false; cutLineGuide.style.display = 'none';
    updateBrushCursor(); queueRenderPreview();
}

let renderFrame = null;
function queueRenderPreview(viewMode = false) {
    if (renderFrame) cancelAnimationFrame(renderFrame);
    renderFrame = requestAnimationFrame(() => renderPreview(viewMode));
}

function fitAllView() {
    let rect = canvasWrapper.getBoundingClientRect();
    if (canvasSize.width === 0 || canvasSize.height === 0) return;
    let scaleW = (rect.width - 40) / canvasSize.width;
    let scaleH = (rect.height - 40) / canvasSize.height;
    let targetScale = Math.min(scaleW, scaleH);
    transformMatrix.scale = Math.max(0.01, Math.min(20, targetScale));
    transformMatrix.x = (rect.width - canvasSize.width * transformMatrix.scale) / 2;
    transformMatrix.y = (rect.height - canvasSize.height * transformMatrix.scale) / 2;
    updateCanvasDisplay(); updateBrushCursor();
}

function focusLatestImage() {
    if (images.length === 0) return;
    const lastBox = imageHitBoxes[imageHitBoxes.length - 1];
    if (!lastBox) { fitAllView(); return; }
    const rect = canvasWrapper.getBoundingClientRect();
    const boxCenterX = (lastBox.x0 + lastBox.x1) / 2;
    const boxCenterY = (lastBox.y0 + lastBox.y1) / 2;
    let keepScale = transformMatrix.scale;
    if (keepScale < 0.05) keepScale = Math.min(rect.width / canvasSize.width, rect.height / canvasSize.height);
    transformMatrix.scale = keepScale;
    transformMatrix.x = rect.width / 2 - boxCenterX * keepScale;
    transformMatrix.y = rect.height / 2 - boxCenterY * keepScale;
    updateCanvasDisplay(); updateBrushCursor();
}

function renderPreview(viewMode = false) {
    imageHitBoxes = [];
    if (images.length === 0) {
        previewCanvas.width = 800; previewCanvas.height = 400; canvasSize = { width: 800, height: 400 };
        const ctx = previewCanvas.getContext('2d'); ctx.fillStyle = '#f5f7fc'; ctx.fillRect(0, 0, 800, 400);
        updateCanvasDisplay(); resetView(); return;
    }
    let maxWidth = 0;
    let itemsData = images.map(img => {
        let c = img.crop; let sw = Math.max(1, img.originalWidth - c.left - c.right); let sh = Math.max(1, img.originalHeight - c.top - c.bottom);
        if(sw > maxWidth) maxWidth = sw;
        return { imgObj: img.imgObj, pixelCanvas: img.pixelCanvas, originalWidth: img.originalWidth, originalHeight: img.originalHeight, sw, sh, sx: c.left, sy: c.top, masks: img.masks, selected: img.selected, wholeInvert: !!img.wholeInvert };
    });
    let totalH = 0;
    itemsData.forEach((d, i) => { totalH += d.sh * (maxWidth / d.sw) + (i < itemsData.length - 1 ? (images[i].spacingBottom || 0) : 0); });
    const previewFactor = Math.min(1, 1800 / Math.max(1, maxWidth), 12000 / Math.max(1, totalH));
    const renderWidth = Math.max(1, Math.round(maxWidth * previewFactor));
    const renderHeight = Math.max(1, Math.round(totalH * previewFactor));
    canvasSize.width = renderWidth; canvasSize.height = renderHeight; previewCanvas.width = renderWidth; previewCanvas.height = renderHeight;
    let ctx = previewCanvas.getContext('2d');
    ctx.fillStyle = document.getElementById('bgColor').value;
    ctx.fillRect(0, 0, renderWidth, renderHeight);
    let curY = 0;
    itemsData.forEach((d, i) => {
        let scaleRender = renderWidth / d.sw; let rh = d.sh * scaleRender; let rw = d.sw * scaleRender;
        let handles = { tl: { x: 0, y: curY }, tr: { x: rw, y: curY }, bl: { x: 0, y: curY + rh }, br: { x: rw, y: curY + rh } };
        imageHitBoxes.push({ index: i, x0: 0, x1: rw, y0: curY, y1: curY + rh, scaleRender: scaleRender, handles: handles });
        const chunkCanv = document.createElement('canvas'); chunkCanv.width = rw; chunkCanv.height = rh;
        const chunkCtx = chunkCanv.getContext('2d');
        const sourceScaleX = d.imgObj.width / d.originalWidth; const sourceScaleY = d.imgObj.height / d.originalHeight;
        chunkCtx.drawImage(d.imgObj, d.sx*sourceScaleX, d.sy*sourceScaleY, d.sw*sourceScaleX, d.sh*sourceScaleY, 0, 0, rw, rh);
        if (d.wholeInvert) {
            chunkCtx.globalCompositeOperation = 'difference';
            chunkCtx.fillStyle = '#ffffff'; chunkCtx.fillRect(0, 0, rw, rh);
            chunkCtx.globalCompositeOperation = 'source-over';
        }
        if (d.masks && d.masks.length > 0) {
            d.masks.forEach(stroke => {
                if (stroke.points.length === 0) return;
                const strokeCanv = document.createElement('canvas'); strokeCanv.width = rw; strokeCanv.height = rh;
                const strokeCtx = strokeCanv.getContext('2d');
                strokeCtx.lineCap = 'round'; strokeCtx.lineJoin = 'round'; strokeCtx.lineWidth = stroke.size * scaleRender;
                strokeCtx.strokeStyle = 'black';
                strokeCtx.beginPath(); strokeCtx.moveTo((stroke.points[0].x - d.sx) * scaleRender, (stroke.points[0].y - d.sy) * scaleRender);
                for (let j = 1; j < stroke.points.length; j++) strokeCtx.lineTo((stroke.points[j].x - d.sx) * scaleRender, (stroke.points[j].y - d.sy) * scaleRender);
                strokeCtx.stroke();
                if (stroke.type === 'color') {
                    strokeCtx.globalCompositeOperation = 'source-in'; strokeCtx.fillStyle = stroke.color; strokeCtx.fillRect(0,0,rw,rh);
                    chunkCtx.drawImage(strokeCanv, 0, 0);
                } else if (stroke.type === 'invert') {
                    strokeCtx.globalCompositeOperation = 'source-in'; strokeCtx.fillStyle = 'white'; strokeCtx.fillRect(0,0,rw,rh);
                    chunkCtx.globalCompositeOperation = 'difference'; chunkCtx.drawImage(strokeCanv, 0, 0); chunkCtx.globalCompositeOperation = 'source-over';
                } else {
                    strokeCtx.globalCompositeOperation = 'source-in';
                    const pixelScaleX = d.pixelCanvas.width / d.imgObj.width;
                    const pixelScaleY = d.pixelCanvas.height / d.imgObj.height;
                    const proxyScaleX = d.imgObj.width / d.originalWidth;
                    const proxyScaleY = d.imgObj.height / d.originalHeight;
                    strokeCtx.drawImage(d.pixelCanvas, d.sx * proxyScaleX * pixelScaleX, d.sy * proxyScaleY * pixelScaleY, d.sw * proxyScaleX * pixelScaleX, d.sh * proxyScaleY * pixelScaleY, 0, 0, rw, rh);
                    chunkCtx.drawImage(strokeCanv, 0, 0);
                }
            });
        }
        ctx.drawImage(chunkCanv, 0, curY);
        if (d.selected && !isCutMode) {
            ctx.save(); ctx.lineWidth = 2; ctx.setLineDash([6, 6]); ctx.strokeStyle = '#ff9900'; ctx.strokeRect(1, curY + 1, rw - 2, rh - 2);
            ctx.lineDashOffset = 6; ctx.strokeStyle = '#ffffff'; ctx.strokeRect(1, curY + 1, rw - 2, rh - 2);
            let visualRadius = 7 / transformMatrix.scale;
            ctx.setLineDash([]); ctx.fillStyle = '#ffffff'; ctx.strokeStyle = '#ff9900'; ctx.lineWidth = 2 / transformMatrix.scale;
            for (let corner in handles) { ctx.beginPath(); ctx.arc(handles[corner].x, handles[corner].y, visualRadius, 0, Math.PI * 2); ctx.fill(); ctx.stroke(); }
            ctx.restore();
        }
        curY += rh + (i < itemsData.length - 1 ? (images[i].spacingBottom || 0) * previewFactor : 0);
    });
    if (hoverTarget && hoverTarget.type === 'edge' && !isCutMode && !activeDrag && toolState === 0) {
        let box = imageHitBoxes.find(b => b.index === hoverTarget.index);
        if (box) {
            ctx.save(); ctx.strokeStyle = '#ff9900'; ctx.lineWidth = 5 / transformMatrix.scale; ctx.setLineDash([]); ctx.beginPath();
            if (hoverTarget.edge === 'top') { ctx.moveTo(box.x0, box.y0); ctx.lineTo(box.x1, box.y0); }
            else if (hoverTarget.edge === 'bottom') { ctx.moveTo(box.x0, box.y1); ctx.lineTo(box.x1, box.y1); }
            else if (hoverTarget.edge === 'left') { ctx.moveTo(box.x0, box.y0); ctx.lineTo(box.x0, box.y1); }
            else if (hoverTarget.edge === 'right') { ctx.moveTo(box.x1, box.y0); ctx.lineTo(box.x1, box.y1); }
            ctx.stroke(); ctx.restore();
        }
    }
    updateCanvasDisplay();
    if (viewMode === 'all') fitAllView();
    else if (viewMode === 'latest') focusLatestImage();
    else if (viewMode === true) resetView(true);
}

function updateCanvasDisplay() {
    previewCanvas.style.transform = `translate(${transformMatrix.x}px, ${transformMatrix.y}px) scale(${transformMatrix.scale})`;
}

function resetView(isInitial = false) {
    const rect = canvasWrapper.getBoundingClientRect();
    if (canvasSize.width === 0) return;
    let targetScale;
    if (isInitial && images.length > 0) {
        let firstImg = images[0];
        let sw = Math.max(1, firstImg.originalWidth - firstImg.crop.left - firstImg.crop.right);
        let sh = Math.max(1, firstImg.originalHeight - firstImg.crop.top - firstImg.crop.bottom);
        let scaleToMaxW = canvasSize.width / sw;
        let firstImgRenderHeight = sh * scaleToMaxW;
        let targetH = firstImgRenderHeight * 1.5;
        if (targetH === 0) targetH = canvasSize.height;
        let scaleByHeight = (rect.height * 0.85) / targetH;
        let scaleByWidth = (rect.width * 0.8) / canvasSize.width;
        targetScale = Math.min(scaleByHeight, scaleByWidth);
    } else {
        targetScale = Math.min(rect.width / canvasSize.width, rect.height / canvasSize.height) * 0.9;
    }
    transformMatrix.scale = Math.max(0.01, Math.min(20, targetScale));
    transformMatrix.x = (rect.width - canvasSize.width * transformMatrix.scale) / 2;
    transformMatrix.y = isInitial ? 20 : (rect.height - canvasSize.height * transformMatrix.scale) / 2;
    updateCanvasDisplay();
}

function getMouseCanvasCoords(e) {
    let rect = canvasWrapper.getBoundingClientRect();
    let cx = (e.clientX - rect.left - transformMatrix.x) / transformMatrix.scale;
    let cy = (e.clientY - rect.top - transformMatrix.y) / transformMatrix.scale;
    return { cx, cy, rawX: e.clientX, rawY: e.clientY };
}

function getHitTarget(cx, cy) {
    if (isCutMode || toolState > 0) return null;
    let hitRadius = 14 / transformMatrix.scale;
    for (let i = 0; i < imageHitBoxes.length; i++) {
        let box = imageHitBoxes[i]; if (!images[box.index].selected) continue;
        for (let corner in box.handles) { if (Math.hypot(cx - box.handles[corner].x, cy - box.handles[corner].y) <= hitRadius) return { type: 'corner', index: box.index, corner: corner }; }
    }
    let closestEdge = null; let minVal = hitRadius;
    for (let i = 0; i < imageHitBoxes.length; i++) {
        let box = imageHitBoxes[i]; if (!images[box.index].selected) continue;
        if (cx >= box.x0 && cx <= box.x1) {
            let dTop = Math.abs(cy - box.y0); if (cy > box.y0) dTop -= 0.1; if (dTop < minVal) { minVal = dTop; closestEdge = { type: 'edge', index: box.index, edge: 'top' }; }
            let dBottom = Math.abs(cy - box.y1); if (cy < box.y1) dBottom -= 0.1; if (dBottom < minVal) { minVal = dBottom; closestEdge = { type: 'edge', index: box.index, edge: 'bottom' }; }
        }
        if (cy >= box.y0 && cy <= box.y1) {
            let dLeft = Math.abs(cx - box.x0); if (cx > box.x0) dLeft -= 0.1; if (dLeft < minVal) { minVal = dLeft; closestEdge = { type: 'edge', index: box.index, edge: 'left' }; }
            let dRight = Math.abs(cx - box.x1); if (cx < box.x1) dRight -= 0.1; if (dRight < minVal) { minVal = dRight; closestEdge = { type: 'edge', index: box.index, edge: 'right' }; }
        }
    }
    return closestEdge;
}

function updateBrushCursor() {
    const brushCursor = document.getElementById('brushCursor');
    if (toolState === 0 || isSpacebarDown) { brushCursor.style.display = 'none'; return; }
    let rect = canvasWrapper.getBoundingClientRect();
    if (lastMouseX < rect.left || lastMouseX > rect.right || lastMouseY < rect.top || lastMouseY > rect.bottom) { brushCursor.style.display = 'none'; return; }
    let cx = (lastMouseX - rect.left - transformMatrix.x) / transformMatrix.scale;
    let cy = (lastMouseY - rect.top - transformMatrix.y) / transformMatrix.scale;
    let box = imageHitBoxes.find(b => cy >= b.y0 && cy <= b.y1 && cx >= b.x0 && cx <= b.x1);
    let brushSize = parseInt(document.getElementById('brushSizeNumber').value) || 40;
    let screenDiameter = brushSize * transformMatrix.scale; if (box) screenDiameter = brushSize * box.scaleRender * transformMatrix.scale;
    brushCursor.style.width = screenDiameter + 'px'; brushCursor.style.height = screenDiameter + 'px';
    brushCursor.style.left = (lastMouseX - rect.left) + 'px'; brushCursor.style.top = (lastMouseY - rect.top) + 'px'; brushCursor.style.display = 'block';
}

canvasWrapper.addEventListener('wheel', (e) => {
    e.preventDefault();
    const { cx, cy, rawX, rawY } = getMouseCanvasCoords(e);
    let ns = transformMatrix.scale * (e.deltaY > 0 ? 0.95 : 1.05); if (ns < 0.01 || ns > 20) return;
    const rect = canvasWrapper.getBoundingClientRect(); transformMatrix.scale = ns;
    transformMatrix.x = rawX - rect.left - cx * ns; transformMatrix.y = rawY - rect.top - cy * ns;
    updateCanvasDisplay(); updateCursor(e); updateBrushCursor();
}, { passive: false });

function updateCursor(e) {
    if (isSpacebarDown) { canvasWrapper.style.cursor = isPanning ? 'grabbing' : 'grab'; return; }
    if (isCutMode || toolState > 0) { canvasWrapper.style.cursor = 'crosshair'; return; }
    if (isPanning || isDrawing || activeDrag) return;
    const { cx, cy } = getMouseCanvasCoords(e); hoverTarget = getHitTarget(cx, cy);
    if (hoverTarget) {
        if (hoverTarget.type === 'corner') { canvasWrapper.style.cursor = (hoverTarget.corner === 'tl' || hoverTarget.corner === 'br') ? 'nwse-resize' : 'nesw-resize'; }
        else { if (hoverTarget.edge === 'bottom') canvasWrapper.style.cursor = CURSOR_UP; else if (hoverTarget.edge === 'top') canvasWrapper.style.cursor = CURSOR_DOWN; else canvasWrapper.style.cursor = 'ew-resize'; }
    } else { canvasWrapper.style.cursor = 'grab'; }
    queueRenderPreview();
}

let rightPress = null;
const dragTrash = document.getElementById('dragTrash');
canvasWrapper.addEventListener('contextmenu', (e) => e.preventDefault());
canvasWrapper.addEventListener('mousedown', (e) => {
    if (e.button !== 2) return;
    e.preventDefault();
    const { cx, cy } = getMouseCanvasCoords(e);
    const hit = imageHitBoxes.find(b => cy >= b.y0 && cy <= b.y1 && cx >= b.x0 && cx <= b.x1);
    rightPress = { x: e.clientX, y: e.clientY, startX: cx, startY: cy, hitIndex: hit ? hit.index : -1, moved: false };
});
window.addEventListener('mousemove', (e) => {
    if (!rightPress) return;
    const distance = Math.hypot(e.clientX - rightPress.x, e.clientY - rightPress.y);
    if (distance > 8) rightPress.moved = true;
    if (rightPress.moved && rightPress.hitIndex >= 0) {
        dragTrash.style.display = 'block';
        dragTrash.style.left = e.clientX + 'px'; dragTrash.style.top = e.clientY + 'px';
        dragTrash.classList.toggle('ready', distance > 12);
    }
});
window.addEventListener('mouseup', (e) => {
    if (!rightPress || e.button !== 2) return;
    const press = rightPress; rightPress = null; dragTrash.style.display = 'none'; dragTrash.classList.remove('ready');
    const distance = Math.hypot(e.clientX - press.x, e.clientY - press.y);
    if (press.moved && distance > 12 && press.hitIndex >= 0 && press.hitIndex < images.length) {
        images.splice(press.hitIndex, 1);
        saveHistory(); renderThumbnails(); queueRenderPreview(images.length === 0);
        return;
    }
    if (isCutMode) { isCutMode = false; cutLineGuide.style.display = 'none'; }
    else {
        isCutMode = true; activeDrag = null; hoverTarget = null; cutLineGuide.style.display = 'block';
        const rect = canvasWrapper.getBoundingClientRect();
        cutLineGuide.style.top = (press.y - rect.top) + 'px';
    }
    updateCursor({clientX:e.clientX, clientY:e.clientY}); queueRenderPreview();
});

canvasWrapper.addEventListener('dblclick', (e) => {
    if (toolState > 0 || isCutMode) return;
    const { cx, cy } = getMouseCanvasCoords(e);
    let box = imageHitBoxes.find(b => cy >= b.y0 && cy <= b.y1 && cx >= b.x0 && cx <= b.x1);
    if (box) { images.forEach(img => img.selected = false); images[box.index].selected = true; updateUI(); renderThumbnails(); queueRenderPreview(); }
});

canvasWrapper.addEventListener('mousedown', (e) => {
    if (e.button !== 0) return;
    const { cx, cy } = getMouseCanvasCoords(e);
    if (isCutMode) {
        let box = imageHitBoxes.find(b => cy >= b.y0 && cy <= b.y1 && cx >= b.x0 && cx <= b.x1);
        isCutMode = false; cutLineGuide.style.display = 'none'; updateCursor(e); queueRenderPreview();
        if (!box) return;
        let img = images[box.index]; let cutYOrig = Math.round((cy - box.y0) / box.scaleRender + img.crop.top);
        if (cutYOrig <= img.crop.top + 10 || cutYOrig >= img.originalHeight - img.crop.bottom - 10) return;
        let bottomImg = { id: Date.now() + Math.random(), imgObj: img.imgObj, pixelCanvas: img.pixelCanvas, name: img.name, localPath: img.localPath, originalWidth: img.originalWidth, originalHeight: img.originalHeight, crop: { ...img.crop, top: cutYOrig }, spacingBottom: img.spacingBottom, selected: img.selected, wholeInvert: !!img.wholeInvert, masks: JSON.parse(JSON.stringify(img.masks)) };
        img.crop.bottom = img.originalHeight - cutYOrig; img.spacingBottom = 0;
        images.splice(box.index + 1, 0, bottomImg); saveHistory(); renderThumbnails(); queueRenderPreview();
        return;
    }
    if (toolState > 0 && !isSpacebarDown) {
        let box = imageHitBoxes.find(b => cy >= b.y0 && cy <= b.y1 && cx >= b.x0 && cx <= b.x1); if (!box) return;
        isDrawing = true; let img = images[box.index]; let brushSize = parseInt(document.getElementById('brushSizeNumber').value) || 40;
        let origX = (cx - box.x0) / box.scaleRender + img.crop.left; let origY = (cy - box.y0) / box.scaleRender + img.crop.top;
        let stroke = { type: activeTool, size: brushSize, points: [{ x: origX, y: origY }] };
        if (activeTool === 'color') stroke.color = document.getElementById('brushColor').value;
        img.masks.push(stroke); queueRenderPreview(); return;
    }
    if (hoverTarget && !isSpacebarDown) {
        activeDrag = { ...hoverTarget, startX: cx, startY: cy };
        let targets = images.map((_, i) => i).filter(i => images[i].selected);
        activeDrag.startCrops = targets.map(i => ({ index: i, crop: { ...images[i].crop } }));
        activeDrag.startBox = imageHitBoxes.find(b => b.index === hoverTarget.index); return;
    }
    isPanning = true; lastMousePos = { x: e.clientX, y: e.clientY }; canvasWrapper.style.cursor = 'grabbing';
});

window.addEventListener('mousemove', (e) => {
    lastMouseX = e.clientX; lastMouseY = e.clientY; updateBrushCursor();
    if (isCutMode) { let rectTop = canvasWrapper.getBoundingClientRect().top; cutLineGuide.style.top = Math.max(0, e.clientY - rectTop) + 'px'; return; }
    const { cx, cy } = getMouseCanvasCoords(e); updateCursor(e);
    if (isDrawing) {
        let box = imageHitBoxes.find(b => cy >= b.y0 && cy <= b.y1 && cx >= b.x0 && cx <= b.x1);
        if (box) {
            let img = images[box.index]; let origX = (cx - box.x0) / box.scaleRender + img.crop.left; let origY = (cy - box.y0) / box.scaleRender + img.crop.top;
            let currentStroke = img.masks[img.masks.length - 1]; if (currentStroke) { currentStroke.points.push({ x: origX, y: origY }); queueRenderPreview(); }
        } return;
    }
    if (activeDrag) {
        let dx = cx - activeDrag.startX; let dy = cy - activeDrag.startY;
        let scaleRender = activeDrag.startBox.scaleRender; let ndx = dx / scaleRender; let ndy = dy / scaleRender;
        activeDrag.startCrops.forEach(item => {
            let img = images[item.index]; let start = item.crop; let maxW = img.originalWidth; let maxH = img.originalHeight;
            let processEdge = (edge) => {
                if (edge === 'top') { let val = start.top + ndy; if (!isExpandMode) val = Math.max(0, val); if (val + start.bottom < maxH - 10) img.crop.top = val; }
                if (edge === 'bottom') { let val = start.bottom - ndy; if (!isExpandMode) val = Math.max(0, val); if (start.top + val < maxH - 10) img.crop.bottom = val; }
                if (edge === 'left') { let val = start.left + ndx; if (!isExpandMode) val = Math.max(0, val); if (val + start.right < maxW - 10) img.crop.left = val; }
                if (edge === 'right') { let val = start.right - ndx; if (!isExpandMode) val = Math.max(0, val); if (start.left + val < maxW - 10) img.crop.right = val; }
            };
            if (activeDrag.type === 'edge') processEdge(activeDrag.edge);
            if (activeDrag.type === 'corner') {
                if(activeDrag.corner.includes('t')) processEdge('top'); if(activeDrag.corner.includes('b')) processEdge('bottom');
                if(activeDrag.corner.includes('l')) processEdge('left'); if(activeDrag.corner.includes('r')) processEdge('right');
            }
        }); queueRenderPreview(); return;
    }
    if (isPanning) { transformMatrix.x += e.clientX - lastMousePos.x; transformMatrix.y += e.clientY - lastMousePos.y; lastMousePos = { x: e.clientX, y: e.clientY }; updateCanvasDisplay(); }
});

window.addEventListener('mouseup', () => {
    if (isDrawing) { isDrawing = false; saveHistory(); if (toolState === 1) { toolState = 0; updateToolUI(); } }
    if (activeDrag) { activeDrag = null; saveHistory(); }
    if (isPanning) { isPanning = false; updateCursor({clientX: lastMouseX, clientY: lastMouseY}); }
});

canvasWrapper.addEventListener('mouseleave', () => { document.getElementById('brushCursor').style.display = 'none'; });

function uploadFiles(files, source = 'drag') {
    if (!files.length) return;
    const fileList = Array.from(files);
    const batchSize = 3;
    (async () => {
        const newImgs = [];
        for (let start = 0; start < fileList.length; start += batchSize) {
            const batch = fileList.slice(start, start + batchSize);
            const results = await Promise.all(batch.map(async file => {
                let localPath = file.path;
                if (!localPath) {
                    let b64 = await new Promise((resolve, reject) => {
                        let reader = new FileReader();
                        reader.onload = e => resolve(e.target.result);
                        reader.onerror = () => reject(reader.error || new Error('读取失败'));
                        reader.readAsDataURL(file);
                    });
                    localPath = await pywebview.api.stash_temp_file(file.name, b64);
                }
                const objectUrl = URL.createObjectURL(file);
                try {
                    const fullImg = new Image();
                    await new Promise((resolve, reject) => { fullImg.onload = resolve; fullImg.onerror = () => reject(new Error('解码失败')); fullImg.src = objectUrl; });
                    const originalWidth = fullImg.naturalWidth || fullImg.width;
                    const originalHeight = fullImg.naturalHeight || fullImg.height;
                    const editMaxEdge = 1800;
                    const editScale = Math.min(1, editMaxEdge / Math.max(originalWidth, originalHeight));
                    let editImg = fullImg;
                    if (editScale < 1) {
                        const editCanvas = document.createElement('canvas');
                        editCanvas.width = Math.max(1, Math.round(originalWidth * editScale));
                        editCanvas.height = Math.max(1, Math.round(originalHeight * editScale));
                        const editCtx = editCanvas.getContext('2d');
                        editCtx.drawImage(fullImg, 0, 0, editCanvas.width, editCanvas.height);
                        editImg = new Image();
                        editImg.src = editCanvas.toDataURL('image/png');
                        await new Promise((resolve, reject) => { editImg.onload = resolve; editImg.onerror = reject; });
                        editCanvas.width = 1; editCanvas.height = 1;
                    }
                    const pixelCanvas = generatePixelCanvas(editImg, originalWidth, originalHeight);
                    return { id: Date.now() + Math.random(), localPath, imgObj: editImg, originalWidth, originalHeight, pixelCanvas, name: file.name, crop: { top: 0, bottom: 0, left: 0, right: 0 }, spacingBottom: 0, masks: [], selected: false, wholeInvert: false };
                } finally { URL.revokeObjectURL(objectUrl); }
            }));
            newImgs.push(...results);
        }
        if (isMultiSelectMode) { newImgs.forEach(i => i.selected = true); }
        else { images.forEach(i => i.selected = false); if (newImgs.length > 0) newImgs[0].selected = true; }
        images.push(...newImgs); saveHistory(); renderThumbnails();
        if (images.length === 1) queueRenderPreview('all');
        else queueRenderPreview('latest');
    })().catch(error => { console.error(error); });
}

document.getElementById('fileInput').addEventListener('change', e => { uploadFiles(e.target.files, 'click'); e.target.value=''; });
document.getElementById('addBtn').addEventListener('click', () => document.getElementById('fileInput').click());
emptyOverlay.addEventListener('click', () => document.getElementById('fileInput').click());
window.addEventListener('dragover', e => e.preventDefault());
window.addEventListener('drop', e => { e.preventDefault(); if (e.dataTransfer.files.length) uploadFiles(e.dataTransfer.files, 'drag'); });
function clearAll() { images = []; saveHistory(); renderThumbnails(); queueRenderPreview(true); }

function changeZoom(delta){
    const rect = canvasWrapper.getBoundingClientRect(); let centerX = rect.width/2, centerY = rect.height/2;
    let cx = (centerX - transformMatrix.x) / transformMatrix.scale, cy = (centerY - transformMatrix.y) / transformMatrix.scale;
    let ns = transformMatrix.scale + delta; if (ns < 0.01 || ns > 20) return;
    transformMatrix.scale = ns; transformMatrix.x = centerX - cx * ns; transformMatrix.y = centerY - cy * ns;
    updateCanvasDisplay(); updateBrushCursor();
}

function init() {
    saveHistory(); updateUI(); renderThumbnails(); queueRenderPreview(true);
    loadBottomBarHeight();
}
init();
</script>
</body>
</html>
"""

def _minimize_watcher(api):
    while True:
        try:
            if api._minimize_requested:
                api._minimize_requested = False
                win = webview.windows[0] if webview.windows else None
                if win:
                    try:
                        win.minimize()
                    except Exception:
                        pass
        except Exception:
            pass
        time.sleep(0.15)


if __name__ == '__main__':
    api = Api()
    window = webview.create_window(
        '极简拼图 - 置顶',
        html=HTML_CONTENT,
        js_api=api,
        width=420,
        height=740,
        resizable=True,
        text_select=True,
        on_top=True
    )
    threading.Thread(target=_minimize_watcher, args=(api,), daemon=True).start()
    webview.start()