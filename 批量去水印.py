import os
import cv2
import numpy as np
import tkinter as tk
from tkinter import filedialog, messagebox
from PIL import Image, ImageTk

class PercentAnchorMosaicTool:
    def __init__(self, root):
        self.root = root
        self.root.title("微博智能百分比锚点去水印工具")
        self.root.geometry("1000x700")

        self.image_folder = ""
        self.image_files = []
        self.cv_img_original = None  # 模板原图 (RGB)
        self.mask = np.array([])     # 记录涂抹动作的列表，比单纯传图更稳健
        
        # 视口与缩放
        self.zoom_scale = 1.0
        self.offset_x = 0
        self.offset_y = 0
        self.is_panning = False
        self.pan_start_x = 0
        self.pan_start_y = 0

        # 画笔交互
        self.brush_size = 25
        self.drawing = False
        self.current_mouse_x = -1000
        self.current_mouse_y = -1000
        
        # 记录用户在模板上涂抹的所有 (归一化中心坐标x, 归一化中心坐标y, 相对半径)
        self.strokes = []

        # --- 界面布局 ---
        top_bar = tk.Frame(root, bg="#2d2d2d", pady=8)
        top_bar.pack(side=tk.TOP, fill=tk.X)

        self.btn_load = tk.Button(top_bar, text="1. 选择图片文件夹", command=self.load_folder, bg="#4CAF50", fg="white", font=("SimHei", 10, "bold"))
        self.btn_load.pack(side=tk.LEFT, padx=10)

        self.lbl_info = tk.Label(top_bar, text="请先选择包含微博图片的文件夹", bg="#2d2d2d", fg="white", font=("SimHei", 10))
        self.lbl_info.pack(side=tk.LEFT, padx=10)

        self.btn_save = tk.Button(top_bar, text="2. 一键批量去水印", command=self.process_all, bg="#2196F3", fg="white", font=("SimHei", 10, "bold"))
        self.btn_save.pack(side=tk.RIGHT, padx=10)

        self.canvas = tk.Canvas(root, bg="#1e1e1e", cursor="cross")
        self.canvas.pack(side=tk.TOP, fill=tk.BOTH, expand=True)

        tip_bar = tk.Frame(root, bg="#fff3cd", pady=3)
        tip_bar.pack(side=tk.BOTTOM, fill=tk.X)
        tk.Label(tip_bar, text="【百分比锚点逻辑】按比例定位：完美适配任意大小、横竖比例不同的微博图，图片绝不变形！", bg="#fff3cd", fg="#856404", font=("SimHei", 9)).pack()

        # 事件绑定
        self.canvas.bind("<Button-1>", self.on_left_down)
        self.canvas.bind("<B1-Motion>", self.on_left_drag)
        self.canvas.bind("<ButtonRelease-1>", self.on_left_up)
        
        self.canvas.bind("<Button-2>", self.on_right_down)
        self.canvas.bind("<Button-3>", self.on_right_down)
        self.canvas.bind("<B2-Motion>", self.on_right_drag)
        self.canvas.bind("<B3-Motion>", self.on_right_drag)
        
        self.canvas.bind("<MouseWheel>", self.on_mouse_wheel)
        self.canvas.bind("<Button-4>", self.on_mouse_wheel_linux)
        self.canvas.bind("<Button-5>", self.on_mouse_wheel_linux)
        
        self.canvas.bind("<Motion>", self.on_mouse_move)
        self.canvas.bind("<Leave>", self.on_mouse_leave)

    def load_image_safely(self, path):
        try:
            return np.array(Image.open(path).convert("RGB"))
        except:
            return None

    def load_folder(self):
        self.image_folder = filedialog.askdirectory()
        if not self.image_folder:
            return

        exts = ('.jpg', '.jpeg', '.png', '.bmp', '.webp')
        self.image_files = [f for f in os.listdir(self.image_folder) if f.lower().endswith(exts)]
        if not self.image_files:
            messagebox.showerror("错误", "文件夹内没有找到图片！")
            return

        first_path = os.path.join(self.image_folder, self.image_files[0])
        self.cv_img_original = self.load_image_safely(first_path)
        if self.cv_img_original is None:
            messagebox.showerror("错误", "无法读取第一张图片！")
            return

        h, w = self.cv_img_original.shape[:2]
        self.mask = np.zeros((h, w), dtype=np.uint8)
        self.strokes = []

        self.canvas.update()
        cw, ch = self.canvas.winfo_width(), self.canvas.winfo_height()
        self.zoom_scale = min(cw / w, ch / h, 1.0)
        self.offset_x = (cw - w * self.zoom_scale) / 2
        self.offset_y = (ch - h * self.zoom_scale) / 2

        self.lbl_info.config(text=f"已加载 | 共 {len(self.image_files)} 张 | 模板: {self.image_files[0]}")
        self.redraw()

    def apply_mosaic(self, img, mask):
        if np.count_nonzero(mask) == 0:
            return img
        h, w = img.shape[:2]
        intensity = 15
        small = cv2.resize(img, (max(1, w // intensity), max(1, h // intensity)), interpolation=cv2.INTER_LINEAR)
        mosaic = cv2.resize(small, (w, h), interpolation=cv2.INTER_NEAREST)
        
        mask_3ch = cv2.cvtColor(mask, cv2.COLOR_GRAY2RGB)
        np.place(mask_3ch, mask_3ch > 0, 255)
        return np.where(mask_3ch == 255, mosaic, img)

    def redraw(self):
        if self.cv_img_original is None:
            return
        self.canvas.delete("all")
        h, w = self.cv_img_original.shape[:2]

        rendered = self.apply_mosaic(self.cv_img_original.copy(), self.mask)

        dw, dh = int(w * self.zoom_scale), int(h * self.zoom_scale)
        if dw > 0 and dh > 0:
            resized = cv2.resize(rendered, (dw, dh), interpolation=cv2.INTER_AREA if self.zoom_scale < 1.0 else cv2.INTER_NEAREST)
            self.tk_img = ImageTk.PhotoImage(image=Image.fromarray(resized))
            self.canvas.create_image(self.offset_x, self.offset_y, image=self.tk_img, anchor=tk.NW)

        self.canvas.create_oval(
            self.current_mouse_x - self.brush_size, self.current_mouse_y - self.brush_size,
            self.current_mouse_x + self.brush_size, self.current_mouse_y + self.brush_size,
            outline="red", width=2, tags="cursor"
        )

    def screen_to_image(self, sx, sy):
        ix = int((sx - self.offset_x) / self.zoom_scale)
        iy = int((sy - self.offset_y) / self.zoom_scale)
        return ix, iy

    def on_left_down(self, event):
        self.drawing = True
        self.paint(event)

    def on_left_drag(self, event):
        if self.drawing:
            self.paint(event)

    def on_left_up(self, event):
        self.drawing = False
        self.redraw()

    def paint(self, event):
        if self.cv_img_original is None:
            return
        self.current_mouse_x, self.current_mouse_y = event.x, event.y
        ix, iy = self.screen_to_image(event.x, event.y)
        h, w = self.cv_img_original.shape[:2]

        if 0 <= ix < w and 0 <= iy < h:
            radius = int(self.brush_size / self.zoom_scale)
            cv2.circle(self.mask, (ix, iy), radius, 255, -1)
            
            # 记录百分比轨迹 (x比例, y比例, 相对当前图宽高的半径比例)
            self.strokes.append((ix / w, iy / h, radius / w))
            
            self.canvas.create_oval(
                event.x - self.brush_size, event.y - self.brush_size,
                event.x + self.brush_size, event.y + self.brush_size,
                fill="red", outline="", stipple="gray50", tags="temp_paint"
            )

    def on_right_down(self, event):
        self.is_panning = True
        self.pan_start_x, self.pan_start_y = event.x, event.y

    def on_right_drag(self, event):
        if self.is_panning:
            self.offset_x += event.x - self.pan_start_x
            self.offset_y += event.y - self.pan_start_y
            self.pan_start_x, self.pan_start_y = event.x, event.y
            self.redraw()

    def on_mouse_wheel(self, event):
        factor = 1.1 if event.delta > 0 else 1/1.1
        self.zoom_at(event.x, event.y, factor)

    def on_mouse_wheel_linux(self, event):
        factor = 1.1 if event.num == 4 else 1/1.1
        self.zoom_at(event.x, event.y, factor)

    def zoom_at(self, x, y, factor):
        if self.cv_img_original is None:
            return
        ns = self.zoom_scale * factor
        if 0.1 <= ns <= 20.0:
            self.offset_x = x - (x - self.offset_x) * (ns / self.zoom_scale)
            self.offset_y = y - (y - self.offset_y) * (ns / self.zoom_scale)
            self.zoom_scale = ns
            self.redraw()

    def on_mouse_move(self, event):
        self.current_mouse_x, self.current_mouse_y = event.x, event.y
        self.canvas.delete("cursor")
        self.canvas.create_oval(
            event.x - self.brush_size, event.y - self.brush_size,
            event.x + self.brush_size, event.y + self.brush_size,
            outline="red", width=2, tags="cursor"
        )

    def on_mouse_leave(self, event):
        self.current_mouse_x = -1000
        self.current_mouse_y = -1000
        self.canvas.delete("cursor")

    def process_all(self):
        if not self.image_folder or not self.image_files:
            messagebox.showerror("错误", "请先选择文件夹！")
            return
        if not self.strokes:
            messagebox.showwarning("提示", "还没涂抹任何马赛克！")
            return

        out_dir = os.path.join(self.image_folder, "processed_output")
        os.makedirs(out_dir, exist_ok=True)

        success = 0
        for f in self.image_files:
            path = os.path.join(self.image_folder, f)
            img = self.load_image_safely(path)
            if img is None: 
                continue

            h, w = img.shape[:2]
            target_mask = np.zeros((h, w), dtype=np.uint8)

            # 根据百分比轨迹，在新图上等比例还原马赛克位置
            for cx_ratio, cy_ratio, r_ratio in self.strokes:
                nx = int(cx_ratio * w)
                ny = int(cy_ratio * h)
                nr = int(r_ratio * w) # 以宽度比例计算半径
                cv2.circle(target_mask, (nx, ny), max(1, nr), 255, -1)

            # 应用马赛克（图片绝不变形）
            processed = self.apply_mosaic(img, target_mask)
            
            out_path = os.path.join(out_dir, f)
            if Image.fromarray(processed).save(out_path):
                success += 1

        messagebox.showinfo("完成", f"批量去水印完成！\n成功处理 {success} 张图片。\n保存在子文件夹：\n{out_dir}")

if __name__ == "__main__":
    root = tk.Tk()
    app = PercentAnchorMosaicTool(root)
    root.mainloop()