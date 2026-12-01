
import os
import cv2
import numpy as np
import tkinter as tk
from tkinter import filedialog
from PIL import Image, ImageTk


class WeiboWatermarkTool:

    def __init__(self, root):
        self.root = root
        self.root.title("微博智能批量去水印工具")
        self.root.geometry("1100x760")
        self.root.minsize(800, 550)
        self.root.configure(bg="#1e1e1e")

        self.image_folder = ""
        self.image_files = []
        self.cv_img_original = None
        self.mask = None
        self.strokes = []

        # 三种独立定位模式
        self.anchor_type = None

        self.anchor_names = {
            "bottom_center": "底部居中",
            "center": "图片居中",
            "bottom_right": "底部居右"
        }

        self.anchor_buttons = {}

        # 视口
        self.zoom_scale = 1.0
        self.offset_x = 0
        self.offset_y = 0

        self.is_panning = False
        self.pan_start_x = 0
        self.pan_start_y = 0

        # 画笔
        self.brush_size = 25
        self.drawing = False
        self.current_mouse_x = -1000
        self.current_mouse_y = -1000

        self.tk_img = None

        self.build_interface()

    # =====================================
    # 界面
    # =====================================

    def build_interface(self):

        # 顶部工具栏
        self.top_bar = tk.Frame(
            self.root,
            bg="#292929",
            height=62
        )
        self.top_bar.pack(
            side=tk.TOP,
            fill=tk.X
        )
        self.top_bar.pack_propagate(False)

        # 三个模式按钮
        modes = [
            ("bottom_center", "底部居中"),
            ("center", "图片居中"),
            ("bottom_right", "底部居右")
        ]

        for mode, text in modes:

            btn = tk.Button(
                self.top_bar,
                text=text,
                command=lambda m=mode: self.select_mode(m),
                bg="#444444",
                fg="white",
                activebackground="#2679bd",
                activeforeground="white",
                relief=tk.FLAT,
                font=("Microsoft YaHei", 10, "bold"),
                padx=18,
                pady=9,
                cursor="hand2"
            )

            btn.pack(
                side=tk.LEFT,
                padx=(10, 0),
                pady=10
            )

            self.anchor_buttons[mode] = btn

        # 批量处理按钮容器
        # 完成后直接在这个位置展开
        self.process_holder = tk.Frame(
            self.top_bar,
            bg="#292929"
        )

        self.process_holder.pack(
            side=tk.RIGHT,
            padx=15,
            pady=10,
            anchor=tk.NE
        )

        self.create_process_button()

        # 主工作区域
        self.work_area = tk.Frame(
            self.root,
            bg="#1e1e1e"
        )
        self.work_area.pack(
            fill=tk.BOTH,
            expand=True
        )

        # 初始加号界面
        self.empty_frame = tk.Frame(
            self.work_area,
            bg="#1e1e1e"
        )

        self.empty_frame.pack(
            fill=tk.BOTH,
            expand=True
        )

        self.plus_button = tk.Button(
            self.empty_frame,
            text="+",
            command=self.load_folder,
            bg="#1e1e1e",
            fg="white",
            activebackground="#292929",
            activeforeground="white",
            relief=tk.FLAT,
            font=("Arial", 76, "normal"),
            cursor="hand2",
            bd=0
        )

        self.plus_button.place(
            relx=0.5,
            rely=0.45,
            anchor=tk.CENTER,
            width=150,
            height=150
        )

        self.plus_label = tk.Label(
            self.empty_frame,
            text="选择图片文件夹",
            bg="#1e1e1e",
            fg="#cccccc",
            font=("Microsoft YaHei", 15),
            cursor="hand2"
        )

        self.plus_label.place(
            relx=0.5,
            rely=0.62,
            anchor=tk.CENTER
        )

        self.plus_label.bind(
            "<Button-1>",
            lambda e: self.load_folder()
        )

        # 图片画布
        self.canvas = tk.Canvas(
            self.work_area,
            bg="#1e1e1e",
            highlightthickness=0,
            cursor="cross"
        )

        # 底部状态栏
        self.bottom_bar = tk.Frame(
            self.root,
            bg="#292929",
            height=32
        )

        self.bottom_bar.pack(
            side=tk.BOTTOM,
            fill=tk.X
        )

        self.bottom_bar.pack_propagate(False)

        self.lbl_info = tk.Label(
            self.bottom_bar,
            text="请选择水印位置，然后点击中间的 + 选择图片文件夹",
            bg="#292929",
            fg="#cccccc",
            font=("Microsoft YaHei", 9)
        )

        self.lbl_info.pack(
            side=tk.LEFT,
            padx=12,
            pady=5
        )

        # 鼠标事件
        self.canvas.bind(
            "<Button-1>",
            self.on_left_down
        )

        self.canvas.bind(
            "<B1-Motion>",
            self.on_left_drag
        )

        self.canvas.bind(
            "<ButtonRelease-1>",
            self.on_left_up
        )

        self.canvas.bind(
            "<Button-2>",
            self.on_right_down
        )

        self.canvas.bind(
            "<Button-3>",
            self.on_right_down
        )

        self.canvas.bind(
            "<B2-Motion>",
            self.on_right_drag
        )

        self.canvas.bind(
            "<B3-Motion>",
            self.on_right_drag
        )

        self.canvas.bind(
            "<ButtonRelease-2>",
            self.on_right_up
        )

        self.canvas.bind(
            "<ButtonRelease-3>",
            self.on_right_up
        )

        self.canvas.bind(
            "<MouseWheel>",
            self.on_mouse_wheel
        )

        self.canvas.bind(
            "<Button-4>",
            self.on_mouse_wheel_linux
        )

        self.canvas.bind(
            "<Button-5>",
            self.on_mouse_wheel_linux
        )

        self.canvas.bind(
            "<Motion>",
            self.on_mouse_move
        )

        self.canvas.bind(
            "<Leave>",
            self.on_mouse_leave
        )

    # =====================================
    # 创建原始批量处理按钮
    # =====================================

    def create_process_button(self):

        self.process_holder.config(
            width=0,
            height=0
        )

        self.process_holder.pack_propagate(True)

        self.btn_process = tk.Button(
            self.process_holder,
            text="一键批量去水印",
            command=self.process_all,
            bg="#2196F3",
            fg="white",
            activebackground="#1976D2",
            activeforeground="white",
            relief=tk.FLAT,
            font=("Microsoft YaHei", 10, "bold"),
            padx=20,
            pady=9,
            cursor="hand2"
        )

        self.btn_process.pack()

    # =====================================
    # 选择定位模式
    # =====================================

    def select_mode(self, mode):

        if self.anchor_type == mode:
            return

        self.anchor_type = mode

        self.strokes = []

        if self.mask is not None:
            self.mask.fill(0)

        for key, btn in self.anchor_buttons.items():

            if key == mode:
                btn.config(
                    bg="#1976D2",
                    relief=tk.SUNKEN
                )
            else:
                btn.config(
                    bg="#444444",
                    relief=tk.FLAT
                )

        self.lbl_info.config(
            text=f"当前模式：{self.anchor_names[mode]} | 请在图片上涂抹水印"
        )

        if self.cv_img_original is not None:
            self.redraw()

    # =====================================
    # 选择文件夹
    # =====================================

    def load_folder(self):

        folder = filedialog.askdirectory(
            title="选择微博图片文件夹"
        )

        if not folder:
            return

        exts = (
            ".jpg",
            ".jpeg",
            ".png",
            ".bmp",
            ".webp"
        )

        files = [
            f for f in os.listdir(folder)
            if f.lower().endswith(exts)
            and os.path.isfile(
                os.path.join(folder, f)
            )
        ]

        files.sort()

        if not files:
            return

        first_path = os.path.join(
            folder,
            files[0]
        )

        img = self.load_image_safely(first_path)

        if img is None:
            return

        self.image_folder = folder
        self.image_files = files
        self.cv_img_original = img

        h, w = img.shape[:2]

        self.mask = np.zeros(
            (h, w),
            dtype=np.uint8
        )

        self.strokes = []

        self.empty_frame.pack_forget()

        self.canvas.pack(
            fill=tk.BOTH,
            expand=True
        )

        self.canvas.update()

        cw = self.canvas.winfo_width()
        ch = self.canvas.winfo_height()

        self.zoom_scale = min(
            cw / w,
            ch / h,
            1.0
        )

        self.offset_x = (
            cw - w * self.zoom_scale
        ) / 2

        self.offset_y = (
            ch - h * self.zoom_scale
        ) / 2

        if self.anchor_type:

            self.lbl_info.config(
                text=f"已加载 {len(files)} 张图片 | 模式：{self.anchor_names[self.anchor_type]}"
            )

        else:

            self.lbl_info.config(
                text=f"已加载 {len(files)} 张图片 | 请先选择顶部的水印位置"
            )

        self.redraw()

    # =====================================
    # 安全读取图片
    # =====================================

    def load_image_safely(self, path):

        try:
            return np.array(
                Image.open(path).convert("RGB")
            )

        except Exception:
            return None

    # =====================================
    # 修复算法
    # =====================================

    def apply_effect(self, img, mask):

        if mask is None:
            return img

        if np.count_nonzero(mask) == 0:
            return img

        return cv2.inpaint(
            img,
            mask,
            3,
            cv2.INPAINT_TELEA
        )

    # =====================================
    # 重绘图片
    # =====================================

    def redraw(self):

        if self.cv_img_original is None:
            return

        self.canvas.delete("all")

        h, w = self.cv_img_original.shape[:2]

        rendered = self.apply_effect(
            self.cv_img_original,
            self.mask
        )

        dw = max(
            1,
            int(w * self.zoom_scale)
        )

        dh = max(
            1,
            int(h * self.zoom_scale)
        )

        resized = cv2.resize(
            rendered,
            (dw, dh),
            interpolation=(
                cv2.INTER_AREA
                if self.zoom_scale < 1
                else cv2.INTER_NEAREST
            )
        )

        self.tk_img = ImageTk.PhotoImage(
            Image.fromarray(resized)
        )

        self.canvas.create_image(
            self.offset_x,
            self.offset_y,
            image=self.tk_img,
            anchor=tk.NW
        )

        self.draw_cursor()

    # =====================================
    # 画笔圆圈
    # =====================================

    def draw_cursor(self):

        if self.current_mouse_x < 0:
            return

        self.canvas.create_oval(
            self.current_mouse_x - self.brush_size,
            self.current_mouse_y - self.brush_size,
            self.current_mouse_x + self.brush_size,
            self.current_mouse_y + self.brush_size,
            outline="red",
            width=2,
            tags="cursor"
        )

    # =====================================
    # 坐标转换
    # =====================================

    def screen_to_image(self, sx, sy):

        ix = int(
            (sx - self.offset_x)
            / self.zoom_scale
        )

        iy = int(
            (sy - self.offset_y)
            / self.zoom_scale
        )

        return ix, iy

    # =====================================
    # 开始涂抹
    # =====================================

    def on_left_down(self, event):

        if self.cv_img_original is None:
            return

        if self.anchor_type is None:

            self.lbl_info.config(
                text="请先选择顶部的水印位置"
            )

            return

        self.drawing = True
        self.paint(event)

    def on_left_drag(self, event):

        if self.drawing:
            self.paint(event)

    def on_left_up(self, event):

        self.drawing = False

        if self.cv_img_original is not None:
            self.redraw()

    # =====================================
    # 涂抹并记录锚点坐标
    # =====================================

    def paint(self, event):

        if self.cv_img_original is None:
            return

        ix, iy = self.screen_to_image(
            event.x,
            event.y
        )

        h, w = self.cv_img_original.shape[:2]

        if not (0 <= ix < w and 0 <= iy < h):
            return

        radius = max(
            1,
            int(self.brush_size / self.zoom_scale)
        )

        cv2.circle(
            self.mask,
            (ix, iy),
            radius,
            255,
            -1
        )

        if self.anchor_type == "bottom_center":

            dx = ix - w / 2
            dy = h - iy

        elif self.anchor_type == "center":

            dx = ix - w / 2
            dy = iy - h / 2

        elif self.anchor_type == "bottom_right":

            dx = w - ix
            dy = h - iy

        else:
            return

        self.strokes.append(
            (
                dx / w,
                dy / w,
                radius / w
            )
        )

        self.current_mouse_x = event.x
        self.current_mouse_y = event.y

        self.canvas.create_oval(
            event.x - self.brush_size,
            event.y - self.brush_size,
            event.x + self.brush_size,
            event.y + self.brush_size,
            fill="red",
            outline="",
            stipple="gray50",
            tags="temp_paint"
        )

    # =====================================
    # 右键平移
    # =====================================

    def on_right_down(self, event):

        self.is_panning = True

        self.pan_start_x = event.x
        self.pan_start_y = event.y

    def on_right_drag(self, event):

        if not self.is_panning:
            return

        self.offset_x += (
            event.x - self.pan_start_x
        )

        self.offset_y += (
            event.y - self.pan_start_y
        )

        self.pan_start_x = event.x
        self.pan_start_y = event.y

        self.redraw()

    def on_right_up(self, event):

        self.is_panning = False

    # =====================================
    # 滚轮缩放
    # =====================================

    def on_mouse_wheel(self, event):

        factor = (
            1.1 if event.delta > 0
            else 1 / 1.1
        )

        self.zoom_at(
            event.x,
            event.y,
            factor
        )

    def on_mouse_wheel_linux(self, event):

        factor = (
            1.1 if event.num == 4
            else 1 / 1.1
        )

        self.zoom_at(
            event.x,
            event.y,
            factor
        )

    def zoom_at(self, x, y, factor):

        if self.cv_img_original is None:
            return

        new_scale = self.zoom_scale * factor

        if 0.1 <= new_scale <= 20:

            ratio = new_scale / self.zoom_scale

            self.offset_x = (
                x - (x - self.offset_x) * ratio
            )

            self.offset_y = (
                y - (y - self.offset_y) * ratio
            )

            self.zoom_scale = new_scale

            self.redraw()

    # =====================================
    # 鼠标移动
    # =====================================

    def on_mouse_move(self, event):

        self.current_mouse_x = event.x
        self.current_mouse_y = event.y

        self.canvas.delete("cursor")
        self.draw_cursor()

    def on_mouse_leave(self, event):

        self.current_mouse_x = -1000
        self.current_mouse_y = -1000

        self.canvas.delete("cursor")

    # =====================================
    # 根据选择的算法生成遮罩
    # =====================================

    def create_target_mask(self, w, h):

        target_mask = np.zeros(
            (h, w),
            dtype=np.uint8
        )

        for dx_ratio, dy_ratio, radius_ratio in self.strokes:

            radius = max(
                1,
                int(radius_ratio * w)
            )

            if self.anchor_type == "bottom_center":

                nx = int(
                    w / 2 + dx_ratio * w
                )

                ny = int(
                    h - dy_ratio * w
                )

            elif self.anchor_type == "center":

                nx = int(
                    w / 2 + dx_ratio * w
                )

                ny = int(
                    h / 2 + dy_ratio * w
                )

            elif self.anchor_type == "bottom_right":

                nx = int(
                    w - dx_ratio * w
                )

                ny = int(
                    h - dy_ratio * w
                )

            else:
                continue

            cv2.circle(
                target_mask,
                (nx, ny),
                radius,
                255,
                -1
            )

        return target_mask

    # =====================================
    # 批量处理
    # =====================================

    def process_all(self):

        if self.cv_img_original is None:
            return

        if self.anchor_type is None:
            self.lbl_info.config(
                text="请先选择水印位置"
            )
            return

        if not self.strokes:
            self.lbl_info.config(
                text="请先在图片上涂抹水印区域"
            )
            return

        out_dir = os.path.join(
            self.image_folder,
            "processed_output"
        )

        os.makedirs(
            out_dir,
            exist_ok=True
        )

        success = 0
        failed = 0

        # 按钮变成处理中
        self.btn_process.config(
            text="正在处理……",
            state=tk.DISABLED
        )

        self.root.update_idletasks()

        try:

            for f in self.image_files:

                path = os.path.join(
                    self.image_folder,
                    f
                )

                img = self.load_image_safely(path)

                if img is None:
                    failed += 1
                    continue

                try:

                    h, w = img.shape[:2]

                    target_mask = self.create_target_mask(
                        w,
                        h
                    )

                    processed = self.apply_effect(
                        img,
                        target_mask
                    )

                    out_path = os.path.join(
                        out_dir,
                        f
                    )

                    Image.fromarray(processed).save(
                        out_path
                    )

                    success += 1

                except Exception:
                    failed += 1

        finally:

            self.btn_process.config(
                state=tk.NORMAL
            )

        self.show_complete_window(
            success,
            failed,
            out_dir
        )

    # =====================================
    # 原按钮原地展开：处理完成面板
    # =====================================

    def show_complete_window(
        self,
        success,
        failed,
        out_dir
    ):

        # 删除原按钮
        self.btn_process.destroy()

        # 扩大顶部工具栏
        self.top_bar.config(
            height=175
        )

        self.top_bar.pack_propagate(False)

        # 扩大原按钮所在容器
        self.process_holder.config(
            width=360,
            height=150,
            bg="#333333"
        )

        self.process_holder.pack_propagate(False)

        # 完成面板直接在原按钮位置显示
        panel = tk.Frame(
            self.process_holder,
            bg="#333333",
            highlightthickness=1,
            highlightbackground="#555555"
        )

        panel.pack(
            fill=tk.BOTH,
            expand=True
        )

        # 标题
        tk.Label(
            panel,
            text="✓  批量处理完成！",
            bg="#333333",
            fg="#4CAF50",
            font=("Microsoft YaHei", 14, "bold")
        ).pack(
            pady=(12, 5)
        )

        # 处理数量
        tk.Label(
            panel,
            text=f"成功处理：{success} 张    处理失败：{failed} 张",
            bg="#333333",
            fg="white",
            font=("Microsoft YaHei", 10)
        ).pack(
            pady=3
        )

        # 保存位置
        tk.Label(
            panel,
            text="保存位置：processed_output",
            bg="#333333",
            fg="#aaaaaa",
            font=("Microsoft YaHei", 9)
        ).pack(
            pady=3
        )

        # 两个操作按钮
        button_frame = tk.Frame(
            panel,
            bg="#333333"
        )

        button_frame.pack(
            fill=tk.X,
            padx=12,
            pady=(8, 10)
        )

        tk.Button(
            button_frame,
            text="关闭程序",
            command=self.close_program,
            bg="#555555",
            fg="white",
            activebackground="#666666",
            activeforeground="white",
            relief=tk.FLAT,
            font=("Microsoft YaHei", 10, "bold"),
            cursor="hand2",
            pady=7
        ).pack(
            side=tk.LEFT,
            fill=tk.X,
            expand=True,
            padx=(0, 5)
        )

        tk.Button(
            button_frame,
            text="继续工作",
            command=self.continue_work,
            bg="#2196F3",
            fg="white",
            activebackground="#1976D2",
            activeforeground="white",
            relief=tk.FLAT,
            font=("Microsoft YaHei", 10, "bold"),
            cursor="hand2",
            pady=7
        ).pack(
            side=tk.RIGHT,
            fill=tk.X,
            expand=True,
            padx=(5, 0)
        )

        self.lbl_info.config(
            text=f"处理完成 | 成功：{success} 张 | 失败：{failed} 张"
        )

    # =====================================
    # 关闭程序
    # =====================================

    def close_program(self):

        self.root.destroy()

    # =====================================
    # 继续工作，恢复初始界面
    # =====================================

    def continue_work(self):

        # 清空图片数据
        self.image_folder = ""
        self.image_files = []

        self.cv_img_original = None
        self.mask = None
        self.strokes = []

        self.anchor_type = None

        self.zoom_scale = 1.0
        self.offset_x = 0
        self.offset_y = 0

        self.drawing = False
        self.is_panning = False

        self.current_mouse_x = -1000
        self.current_mouse_y = -1000

        # 重置顶部三个模式按钮
        for btn in self.anchor_buttons.values():

            btn.config(
                bg="#444444",
                relief=tk.FLAT
            )

        # 清空画布
        self.canvas.delete("all")
        self.canvas.pack_forget()

        # 恢复加号界面
        self.empty_frame.pack(
            fill=tk.BOTH,
            expand=True
        )

        # =================================
        # 收起完成面板，恢复原来的按钮
        # =================================

        for widget in self.process_holder.winfo_children():
            widget.destroy()

        self.process_holder.config(
            width=0,
            height=0,
            bg="#292929"
        )

        self.process_holder.pack_propagate(True)

        # 恢复顶部工具栏高度
        self.top_bar.config(
            height=62
        )

        self.top_bar.pack_propagate(False)

        # 重新创建原来的批量处理按钮
        self.create_process_button()

        self.lbl_info.config(
            text="请选择水印位置，然后点击中间的 + 选择图片文件夹"
        )


if __name__ == "__main__":

    root = tk.Tk()

    app = WeiboWatermarkTool(root)

    root.mainloop()
