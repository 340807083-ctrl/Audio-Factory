# -*- coding: utf-8 -*-
"""
通用工具箱
- 运行环境：Python 3.8 (32位) / Win7 SP1 / Win10
- 界面：Tkinter
- 功能1：图片批量格式转换
- 功能2：视频格式无限制转换
- 功能3：音频格式转换
- 功能4：批量重命名
- 功能5：视频裁剪提取MP3（带画面预览、进度条拖动）
"""

import os
import sys
import re
import subprocess
import threading
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from PIL import Image, ImageTk

APP_TITLE = "B-S-G-S"


# ======================================================================
# 资源路径处理
# ======================================================================
def resource_path(relative_path):
    if getattr(sys, 'frozen', False):
        base_path = os.path.dirname(sys.executable)
        if os.path.exists(os.path.join(base_path, relative_path)):
            return os.path.join(base_path, relative_path)
        if hasattr(sys, '_MEIPASS'):
            return os.path.join(sys._MEIPASS, relative_path)
    return os.path.join(os.path.abspath("."), relative_path)


FFMPEG_EXE = resource_path("ffmpeg.exe")

# ======================================================================
# 功能页1：图片格式转换
# ======================================================================
SUPPORTED_IMAGE_EXTS = (
    ".png", ".jpg", ".jpeg", ".bmp", ".gif", ".webp",
    ".tif", ".tiff", ".ico", ".ppm", ".pgm", ".pbm",
    ".tga", ".pcx", ".jfif", ".jp2"
)
TARGET_IMAGE_FORMATS = [
    ("PNG", "PNG", ".png"), ("JPG", "JPEG", ".jpg"),
    ("BMP", "BMP", ".bmp"), ("GIF", "GIF", ".gif"),
    ("WEBP", "WEBP", ".webp"), ("TIFF", "TIFF", ".tiff"),
    ("ICO", "ICO", ".ico"),
]


def convert_image(src, dst_dir, fmt, ext, quality):
    base = os.path.splitext(os.path.basename(src))[0]
    dst = os.path.join(dst_dir, base + ext)
    if os.path.abspath(dst) == os.path.abspath(src):
        dst = os.path.join(dst_dir, base + "_converted" + ext)
    final = dst
    n = 1
    while os.path.exists(final):
        final = os.path.join(dst_dir, "%s_%d%s" % (base, n, ext))
        n += 1
    dst = final

    with Image.open(src) as img:
        try:
            img.seek(0)
        except Exception:
            pass
        if fmt in ("JPEG", "BMP"):
            if img.mode == "P": img = img.convert("RGBA")
            if img.mode in ("RGBA", "LA"):
                bg = Image.new("RGB", img.size, (255, 255, 255))
                bg.paste(img, mask=img.split()[-1])
                out = bg
            elif img.mode != "RGB":
                out = img.convert("RGB")
            else:
                out = img
        elif fmt == "GIF":
            out = img.convert("P", palette=Image.ADAPTIVE) if img.mode not in ("P", "L") else img
        elif fmt == "ICO":
            out = img.copy()
            if out.mode not in ("RGBA", "RGB"): out = out.convert("RGBA")
            out.thumbnail((256, 256))
        else:
            out = img

        save_kwargs = {}
        if fmt in ("JPEG", "WEBP"): save_kwargs["quality"] = quality
        if fmt == "JPEG": save_kwargs["optimize"] = True
        out.save(dst, format=fmt, **save_kwargs)
    return dst


class ImageConverterFrame(ttk.Frame):
    def __init__(self, master, root):
        super().__init__(master)
        self.root = root
        self.files = []
        self._build()

    def _build(self):
        top = ttk.Frame(self)
        top.pack(fill=tk.X, padx=10, pady=(10, 5))
        ttk.Button(top, text="添加文件", command=self.add_files).pack(side=tk.LEFT)
        ttk.Button(top, text="添加文件夹", command=self.add_folder).pack(side=tk.LEFT, padx=(6, 0))
        ttk.Button(top, text="清空列表", command=self.clear_list).pack(side=tk.LEFT, padx=(6, 0))
        self.recursive_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(top, text="包含子文件夹", variable=self.recursive_var).pack(side=tk.LEFT, padx=(15, 0))
        self.count_var = tk.StringVar(value="共 0 个文件")
        ttk.Label(top, textvariable=self.count_var, foreground="#666").pack(side=tk.RIGHT)

        list_frame = ttk.Frame(self)
        list_frame.pack(fill=tk.BOTH, expand=True, padx=10, pady=5)
        sb = ttk.Scrollbar(list_frame, orient=tk.VERTICAL)
        self.listbox = tk.Listbox(list_frame, selectmode=tk.EXTENDED, yscrollcommand=sb.set, activestyle="none")
        sb.config(command=self.listbox.yview)
        sb.pack(side=tk.RIGHT, fill=tk.Y)
        self.listbox.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        opts = ttk.LabelFrame(self, text="转换设置", padding=10)
        opts.pack(fill=tk.X, padx=10, pady=5)
        row1 = ttk.Frame(opts)
        row1.pack(fill=tk.X, pady=3)
        ttk.Label(row1, text="目标格式：").pack(side=tk.LEFT)
        self.format_combo = ttk.Combobox(row1, values=[t[0] for t in TARGET_IMAGE_FORMATS], state="readonly", width=10)
        self.format_combo.current(0)
        self.format_combo.pack(side=tk.LEFT)
        ttk.Label(row1, text="  质量：").pack(side=tk.LEFT, padx=(15, 0))
        self.quality_var = tk.IntVar(value=95)
        tk.Spinbox(row1, from_=1, to=100, textvariable=self.quality_var, width=5).pack(side=tk.LEFT)

        row2 = ttk.Frame(opts)
        row2.pack(fill=tk.X, pady=3)
        ttk.Label(row2, text="输出目录：").pack(side=tk.LEFT)
        self.out_dir_var = tk.StringVar(value="")
        ttk.Entry(row2, textvariable=self.out_dir_var).pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 6))
        ttk.Button(row2, text="选择...", command=self.choose_out_dir).pack(side=tk.LEFT)
        ttk.Button(row2, text="清空", command=lambda: self.out_dir_var.set("")).pack(side=tk.LEFT, padx=(6, 0))
        ttk.Label(opts, text="提示：输出目录留空时，转换结果保存到原图片所在目录。", foreground="#888").pack(anchor="w",
                                                                                                          pady=(4, 0))

        bottom = ttk.Frame(self)
        bottom.pack(fill=tk.X, padx=10, pady=10)
        self.progress = ttk.Progressbar(bottom, mode="determinate")
        self.progress.pack(fill=tk.X, side=tk.TOP, pady=(0, 8))
        self.status_var = tk.StringVar(value="就绪")
        ttk.Label(bottom, textvariable=self.status_var).pack(side=tk.LEFT)
        self.start_btn = ttk.Button(bottom, text="开始转换", command=self.start_convert)
        self.start_btn.pack(side=tk.RIGHT)

    def _add_to_list(self, paths):
        existing = set(self.files)
        for p in paths:
            p = os.path.abspath(p)
            if p not in existing:
                existing.add(p)
                self.files.append(p)
                self.listbox.insert(tk.END, os.path.basename(p))
        self.count_var.set("共 %d 个文件" % len(self.files))

    def add_files(self):
        pattern = " ".join("*" + e for e in SUPPORTED_IMAGE_EXTS)
        files = filedialog.askopenfilenames(title="选择图片文件",
                                            filetypes=[("图片文件", pattern), ("所有文件", "*.*")])
        if files: self._add_to_list(files)

    def add_folder(self):
        d = filedialog.askdirectory(title="选择文件夹")
        if not d: return
        found = []
        if self.recursive_var.get():
            for cur_dir, _, fs in os.walk(d):
                for f in fs:
                    if os.path.splitext(f)[1].lower() in SUPPORTED_IMAGE_EXTS:
                        found.append(os.path.join(cur_dir, f))
        else:
            for f in os.listdir(d):
                p = os.path.join(d, f)
                if os.path.isfile(p) and os.path.splitext(f)[1].lower() in SUPPORTED_IMAGE_EXTS:
                    found.append(p)
        self._add_to_list(found)

    def clear_list(self):
        self.listbox.delete(0, tk.END)
        self.files.clear()
        self.count_var.set("共 0 个文件")

    def choose_out_dir(self):
        d = filedialog.askdirectory(title="选择输出目录")
        if d: self.out_dir_var.set(d)

    def start_convert(self):
        if not self.files:
            messagebox.showwarning("提示", "请先添加图片文件。")
            return
        idx = self.format_combo.current()
        if idx < 0: idx = 0
        _, fmt, ext = TARGET_IMAGE_FORMATS[idx]
        try:
            quality = int(self.quality_var.get())
        except:
            quality = 95
        out_dir = self.out_dir_var.get().strip() or None
        if out_dir and not os.path.isdir(out_dir):
            messagebox.showerror("错误", "输出目录不存在！")
            return

        files = list(self.files)
        self.start_btn.config(state="disabled")
        self.progress["maximum"] = len(files)
        self.progress["value"] = 0
        self.status_var.set("正在转换...")
        threading.Thread(target=self._worker, args=(files, fmt, ext, quality, out_dir), daemon=True).start()

    def _worker(self, files, fmt, ext, quality, out_dir):
        ok = fail = 0
        for i, src in enumerate(files, 1):
            try:
                dst_dir = out_dir if out_dir else os.path.dirname(src)
                convert_image(src, dst_dir, fmt, ext, quality)
                ok += 1
            except Exception:
                fail += 1
            self.root.after(0, self._on_progress, i, len(files))
        self.root.after(0, self._on_done, ok, fail)

    def _on_progress(self, i, total):
        self.progress["value"] = i
        self.status_var.set("正在转换 (%d/%d)..." % (i, total))

    def _on_done(self, ok, fail):
        self.start_btn.config(state="normal")
        self.status_var.set("完成：成功 %d 个，失败 %d 个" % (ok, fail))
        messagebox.showinfo("完成", "转换结束！\n成功：%d 个\n失败：%d 个" % (ok, fail))


# ======================================================================
# 功能页2：视频格式转换
# ======================================================================
VIDEO_EXTENSIONS = (
    ".mp4", ".mkv", ".avi", ".mov", ".wmv", ".flv", ".webm",
    ".m4v", ".mpg", ".mpeg", ".3gp", ".ts", ".mts", ".m2ts",
    ".rmvb", ".rm", ".asf", ".vob", ".ogv"
)
TARGET_VIDEO_FORMATS = [
    ("MP4", ".mp4", ["-c:v", "libx264", "-c:a", "aac", "-pix_fmt", "yuv420p"]),
    ("MKV", ".mkv", ["-c", "copy"]),
    ("AVI", ".avi", ["-c:v", "mpeg4", "-c:a", "mp3"]),
    ("MOV", ".mov", ["-c:v", "libx264", "-c:a", "aac"]),
    ("WEBM", ".webm", ["-c:v", "libvpx-vp9", "-c:a", "libopus"]),
    ("GIF", ".gif", ["-vf", "fps=10,scale=480:-1:flags=lanczos"]),
]


class VideoConverterFrame(ttk.Frame):
    def __init__(self, master, root):
        super().__init__(master)
        self.root = root
        self.files = []
        self.is_running = False
        self._build()

    def _build(self):
        top = ttk.Frame(self)
        top.pack(fill=tk.X, padx=10, pady=(10, 5))
        ttk.Button(top, text="添加视频", command=self.add_files).pack(side=tk.LEFT)
        ttk.Button(top, text="清空列表", command=self.clear_list).pack(side=tk.LEFT, padx=(6, 0))
        self.count_var = tk.StringVar(value="共 0 个视频")
        ttk.Label(top, textvariable=self.count_var, foreground="#666").pack(side=tk.RIGHT)

        list_frame = ttk.Frame(self)
        list_frame.pack(fill=tk.BOTH, expand=True, padx=10, pady=5)
        sb = ttk.Scrollbar(list_frame, orient=tk.VERTICAL)
        self.listbox = tk.Listbox(list_frame, selectmode=tk.EXTENDED, yscrollcommand=sb.set, activestyle="none")
        sb.config(command=self.listbox.yview)
        sb.pack(side=tk.RIGHT, fill=tk.Y)
        self.listbox.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        opts = ttk.LabelFrame(self, text="转换设置", padding=10)
        opts.pack(fill=tk.X, padx=10, pady=5)
        row1 = ttk.Frame(opts)
        row1.pack(fill=tk.X, pady=3)
        ttk.Label(row1, text="目标格式：").pack(side=tk.LEFT)
        self.format_combo = ttk.Combobox(row1, values=[t[0] for t in TARGET_VIDEO_FORMATS], state="readonly", width=12)
        self.format_combo.current(0)
        self.format_combo.pack(side=tk.LEFT)

        row2 = ttk.Frame(opts)
        row2.pack(fill=tk.X, pady=3)
        ttk.Label(row2, text="输出目录：").pack(side=tk.LEFT)
        self.out_dir_var = tk.StringVar(value="")
        ttk.Entry(row2, textvariable=self.out_dir_var).pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 6))
        ttk.Button(row2, text="选择...", command=self.choose_out_dir).pack(side=tk.LEFT)
        ttk.Button(row2, text="清空", command=lambda: self.out_dir_var.set("")).pack(side=tk.LEFT, padx=(6, 0))
        ttk.Label(opts, text="提示：输出目录留空时，转换结果保存到原视频所在目录。", foreground="#888").pack(anchor="w",
                                                                                                          pady=(4, 0))

        bottom = ttk.Frame(self)
        bottom.pack(fill=tk.X, padx=10, pady=10)
        self.total_progress = ttk.Progressbar(bottom, mode="determinate")
        self.total_progress.pack(fill=tk.X, side=tk.TOP, pady=(0, 8))
        self.status_var = tk.StringVar(value="就绪")
        ttk.Label(bottom, textvariable=self.status_var).pack(side=tk.LEFT)
        self.start_btn = ttk.Button(bottom, text="开始转换", command=self.start_convert)
        self.start_btn.pack(side=tk.RIGHT)

    def _add_to_list(self, paths):
        existing = set(self.files)
        for p in paths:
            p = os.path.abspath(p)
            if p not in existing:
                existing.add(p)
                self.files.append(p)
                self.listbox.insert(tk.END, os.path.basename(p))
        self.count_var.set("共 %d 个视频" % len(self.files))

    def add_files(self):
        pattern = " ".join("*" + e for e in VIDEO_EXTENSIONS)
        files = filedialog.askopenfilenames(title="选择视频文件",
                                            filetypes=[("视频文件", pattern), ("所有文件", "*.*")])
        if files: self._add_to_list(files)

    def clear_list(self):
        self.listbox.delete(0, tk.END)
        self.files.clear()
        self.count_var.set("共 0 个视频")

    def choose_out_dir(self):
        d = filedialog.askdirectory(title="选择输出目录")
        if d: self.out_dir_var.set(d)

    def start_convert(self):
        if not self.files:
            messagebox.showwarning("提示", "请先添加视频文件。")
            return
        if not os.path.isfile(FFMPEG_EXE):
            messagebox.showerror("错误", "未找到 ffmpeg.exe！\n请将其放在程序目录下。")
            return

        idx = self.format_combo.current()
        if idx < 0: idx = 0
        _, ext, extra_args = TARGET_VIDEO_FORMATS[idx]
        out_dir = self.out_dir_var.get().strip() or None
        if out_dir and not os.path.isdir(out_dir):
            messagebox.showerror("错误", "输出目录不存在！")
            return

        files = list(self.files)
        self.is_running = True
        self.start_btn.config(state="disabled")
        self.total_progress["maximum"] = len(files)
        self.total_progress["value"] = 0
        self.status_var.set("准备开始...")
        threading.Thread(target=self._worker, args=(files, ext, extra_args, out_dir), daemon=True).start()

    def _worker(self, files, ext, extra_args, out_dir):
        ok = fail = 0
        for idx, src in enumerate(files, 1):
            if not self.is_running: break
            dst_dir = out_dir if out_dir else os.path.dirname(src)
            base = os.path.splitext(os.path.basename(src))[0]
            dst = os.path.join(dst_dir, base + ext)
            if os.path.abspath(dst) == os.path.abspath(src):
                dst = os.path.join(dst_dir, base + "_converted" + ext)

            n = 1
            final_dst = dst
            while os.path.exists(final_dst):
                final_dst = os.path.join(dst_dir, "%s_%d%s" % (base, n, ext))
                n += 1
            dst = final_dst

            self.root.after(0, self._update_status, idx, len(files), os.path.basename(src))
            cmd = [FFMPEG_EXE, "-y", "-i", src] + extra_args + [dst]

            try:
                creationflags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
                proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                      creationflags=creationflags)
                if proc.returncode == 0 and os.path.exists(dst):
                    ok += 1
                else:
                    fail += 1
            except Exception:
                fail += 1
            self.root.after(0, self._update_total_progress, idx, len(files))

        self.root.after(0, self._on_done, ok, fail)

    def _update_total_progress(self, idx, total):
        self.total_progress["value"] = idx

    def _update_status(self, idx, total, filename):
        self.status_var.set("正在处理 (%d/%d)：%s" % (idx, total, filename))

    def _on_done(self, ok, fail):
        self.is_running = False
        self.start_btn.config(state="normal")
        self.status_var.set("完成：成功 %d 个，失败 %d 个" % (ok, fail))
        messagebox.showinfo("完成", "视频转换结束！\n成功：%d 个\n失败：%d 个" % (ok, fail))


# ======================================================================
# 功能页3：音频格式转换
# ======================================================================
AUDIO_EXTENSIONS = (
    ".mp3", ".wav", ".aac", ".flac", ".ogg", ".m4a",
    ".wma", ".amr", ".ape", ".opus", ".aiff", ".mid"
)
TARGET_AUDIO_FORMATS = [
    ("MP3", ".mp3", ["-c:a", "libmp3lame", "-b:a", "192k"]),
    ("WAV", ".wav", ["-c:a", "pcm_s16le"]),
    ("AAC", ".aac", ["-c:a", "aac", "-b:a", "192k"]),
    ("FLAC", ".flac", ["-c:a", "flac"]),
    ("OGG", ".ogg", ["-c:a", "libvorbis", "-q:a", "5"]),
    ("M4A", ".m4a", ["-c:a", "aac", "-b:a", "192k"]),
    ("WMA", ".wma", ["-c:a", "wmav2", "-b:a", "192k"]),
]


class AudioConverterFrame(ttk.Frame):
    def __init__(self, master, root):
        super().__init__(master)
        self.root = root
        self.files = []
        self.is_running = False
        self._build()

    def _build(self):
        top = ttk.Frame(self)
        top.pack(fill=tk.X, padx=10, pady=(10, 5))
        ttk.Button(top, text="添加音频", command=self.add_files).pack(side=tk.LEFT)
        ttk.Button(top, text="添加文件夹", command=self.add_folder).pack(side=tk.LEFT, padx=(6, 0))
        ttk.Button(top, text="清空列表", command=self.clear_list).pack(side=tk.LEFT, padx=(6, 0))
        self.recursive_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(top, text="包含子文件夹", variable=self.recursive_var).pack(side=tk.LEFT, padx=(15, 0))
        self.count_var = tk.StringVar(value="共 0 个音频")
        ttk.Label(top, textvariable=self.count_var, foreground="#666").pack(side=tk.RIGHT)

        list_frame = ttk.Frame(self)
        list_frame.pack(fill=tk.BOTH, expand=True, padx=10, pady=5)
        sb = ttk.Scrollbar(list_frame, orient=tk.VERTICAL)
        self.listbox = tk.Listbox(list_frame, selectmode=tk.EXTENDED, yscrollcommand=sb.set, activestyle="none")
        sb.config(command=self.listbox.yview)
        sb.pack(side=tk.RIGHT, fill=tk.Y)
        self.listbox.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        opts = ttk.LabelFrame(self, text="转换设置", padding=10)
        opts.pack(fill=tk.X, padx=10, pady=5)

        row1 = ttk.Frame(opts)
        row1.pack(fill=tk.X, pady=3)
        ttk.Label(row1, text="目标格式：").pack(side=tk.LEFT)
        self.format_combo = ttk.Combobox(row1, values=[t[0] for t in TARGET_AUDIO_FORMATS], state="readonly", width=12)
        self.format_combo.current(0)
        self.format_combo.pack(side=tk.LEFT)
        ttk.Label(row1, text="  提示：默认输出 192kbps 高质量音频。", foreground="#888").pack(side=tk.LEFT, padx=(15, 0))

        row2 = ttk.Frame(opts)
        row2.pack(fill=tk.X, pady=3)
        ttk.Label(row2, text="输出目录：").pack(side=tk.LEFT)
        self.out_dir_var = tk.StringVar(value="")
        ttk.Entry(row2, textvariable=self.out_dir_var).pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 6))
        ttk.Button(row2, text="选择...", command=self.choose_out_dir).pack(side=tk.LEFT)
        ttk.Button(row2, text="清空", command=lambda: self.out_dir_var.set("")).pack(side=tk.LEFT, padx=(6, 0))
        ttk.Label(opts, text="提示：输出目录留空时，转换结果保存到原音频所在目录。", foreground="#888").pack(anchor="w",
                                                                                                          pady=(4, 0))

        bottom = ttk.Frame(self)
        bottom.pack(fill=tk.X, padx=10, pady=10)
        self.total_progress = ttk.Progressbar(bottom, mode="determinate")
        self.total_progress.pack(fill=tk.X, side=tk.TOP, pady=(0, 8))
        self.status_var = tk.StringVar(value="就绪")
        ttk.Label(bottom, textvariable=self.status_var).pack(side=tk.LEFT)
        self.start_btn = ttk.Button(bottom, text="开始转换", command=self.start_convert)
        self.start_btn.pack(side=tk.RIGHT)

    def _add_to_list(self, paths):
        existing = set(self.files)
        for p in paths:
            p = os.path.abspath(p)
            if p not in existing:
                existing.add(p)
                self.files.append(p)
                self.listbox.insert(tk.END, os.path.basename(p))
        self.count_var.set("共 %d 个音频" % len(self.files))

    def add_files(self):
        pattern = " ".join("*" + e for e in AUDIO_EXTENSIONS)
        files = filedialog.askopenfilenames(title="选择音频文件",
                                            filetypes=[("音频文件", pattern), ("所有文件", "*.*")])
        if files: self._add_to_list(files)

    def add_folder(self):
        d = filedialog.askdirectory(title="选择文件夹")
        if not d: return
        found = []
        if self.recursive_var.get():
            for cur_dir, _, fs in os.walk(d):
                for f in fs:
                    if os.path.splitext(f)[1].lower() in AUDIO_EXTENSIONS:
                        found.append(os.path.join(cur_dir, f))
        else:
            for f in os.listdir(d):
                p = os.path.join(d, f)
                if os.path.isfile(p) and os.path.splitext(f)[1].lower() in AUDIO_EXTENSIONS:
                    found.append(p)
        self._add_to_list(found)

    def clear_list(self):
        self.listbox.delete(0, tk.END)
        self.files.clear()
        self.count_var.set("共 0 个音频")

    def choose_out_dir(self):
        d = filedialog.askdirectory(title="选择输出目录")
        if d: self.out_dir_var.set(d)

    def start_convert(self):
        if not self.files:
            messagebox.showwarning("提示", "请先添加音频文件。")
            return
        if not os.path.isfile(FFMPEG_EXE):
            messagebox.showerror("错误", "未找到 ffmpeg.exe！")
            return

        idx = self.format_combo.current()
        if idx < 0: idx = 0
        _, ext, extra_args = TARGET_AUDIO_FORMATS[idx]

        out_dir = self.out_dir_var.get().strip() or None
        if out_dir and not os.path.isdir(out_dir):
            messagebox.showerror("错误", "输出目录不存在！")
            return

        files = list(self.files)
        self.is_running = True
        self.start_btn.config(state="disabled")
        self.total_progress["maximum"] = len(files)
        self.total_progress["value"] = 0
        self.status_var.set("准备开始...")
        threading.Thread(target=self._worker, args=(files, ext, extra_args, out_dir), daemon=True).start()

    def _worker(self, files, ext, extra_args, out_dir):
        ok = fail = 0
        for idx, src in enumerate(files, 1):
            if not self.is_running: break
            dst_dir = out_dir if out_dir else os.path.dirname(src)
            base = os.path.splitext(os.path.basename(src))[0]
            dst = os.path.join(dst_dir, base + ext)
            if os.path.abspath(dst) == os.path.abspath(src):
                dst = os.path.join(dst_dir, base + "_converted" + ext)

            n = 1
            final_dst = dst
            while os.path.exists(final_dst):
                final_dst = os.path.join(dst_dir, "%s_%d%s" % (base, n, ext))
                n += 1
            dst = final_dst

            self.root.after(0, self._update_status, idx, len(files), os.path.basename(src))
            cmd = [FFMPEG_EXE, "-y", "-i", src] + extra_args + [dst]

            try:
                creationflags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
                proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                      creationflags=creationflags)
                if proc.returncode == 0 and os.path.exists(dst):
                    ok += 1
                else:
                    fail += 1
            except Exception:
                fail += 1
            self.root.after(0, self._update_total_progress, idx, len(files))

        self.root.after(0, self._on_done, ok, fail)

    def _update_total_progress(self, idx, total):
        self.total_progress["value"] = idx

    def _update_status(self, idx, total, filename):
        self.status_var.set("正在处理 (%d/%d)：%s" % (idx, total, filename))

    def _on_done(self, ok, fail):
        self.is_running = False
        self.start_btn.config(state="normal")
        self.status_var.set("完成：成功 %d 个，失败 %d 个" % (ok, fail))
        messagebox.showinfo("完成", "音频转换结束！\n成功：%d 个\n失败：%d 个" % (ok, fail))


# ======================================================================
# 功能页4：批量重命名
# ======================================================================
class BatchRenameFrame(ttk.Frame):
    def __init__(self, master, root):
        super().__init__(master)
        self.root = root
        self.files = []
        self._build()

    def _build(self):
        top = ttk.Frame(self)
        top.pack(fill=tk.X, padx=10, pady=(10, 5))
        ttk.Button(top, text="添加文件", command=self.add_files).pack(side=tk.LEFT)
        ttk.Button(top, text="清空列表", command=self.clear_list).pack(side=tk.LEFT, padx=(6, 0))
        self.count_var = tk.StringVar(value="共 0 个文件")
        ttk.Label(top, textvariable=self.count_var, foreground="#666").pack(side=tk.RIGHT)

        preview_frame = ttk.LabelFrame(self, text="预览（执行前请确认）", padding=5)
        preview_frame.pack(fill=tk.BOTH, expand=True, padx=10, pady=5)
        self.tree = ttk.Treeview(preview_frame, columns=("old", "new", "status"), show="headings")
        self.tree.heading("old", text="原文件名")
        self.tree.heading("new", text="新文件名")
        self.tree.heading("status", text="状态")
        self.tree.column("old", width=250)
        self.tree.column("new", width=250)
        self.tree.column("status", width=100, anchor="center")
        self.tree.tag_configure("error", foreground="red")
        sb = ttk.Scrollbar(preview_frame, orient=tk.VERTICAL, command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        sb.pack(side=tk.RIGHT, fill=tk.Y)
        self.tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        opts = ttk.LabelFrame(self, text="重命名规则", padding=10)
        opts.pack(fill=tk.X, padx=10, pady=5)

        self.var_base_name = tk.StringVar()
        self.var_use_seq = tk.BooleanVar(value=True)
        self.var_seq_start = tk.IntVar(value=1)
        self.var_seq_digits = tk.IntVar(value=3)
        self.var_seq_sep = tk.StringVar(value="_")
        self.var_new_ext = tk.StringVar()

        for var in (self.var_base_name, self.var_seq_start, self.var_seq_digits,
                    self.var_seq_sep, self.var_new_ext):
            var.trace_add("write", lambda *a: self._update_preview())
        self.var_use_seq.trace_add("write", lambda *a: self._update_preview())

        row1 = ttk.Frame(opts)
        row1.pack(fill=tk.X, pady=3)
        ttk.Label(row1, text="新名称 (留空则保留原名)：").pack(side=tk.LEFT)
        ttk.Entry(row1, textvariable=self.var_base_name, width=30).pack(side=tk.LEFT)

        row2 = ttk.Frame(opts)
        row2.pack(fill=tk.X, pady=3)
        ttk.Checkbutton(row2, text="自动追加序号", variable=self.var_use_seq).pack(side=tk.LEFT)
        ttk.Label(row2, text=" 起始：").pack(side=tk.LEFT)
        tk.Spinbox(row2, from_=0, to=9999, textvariable=self.var_seq_start, width=5).pack(side=tk.LEFT)
        ttk.Label(row2, text=" 位数：").pack(side=tk.LEFT)
        tk.Spinbox(row2, from_=1, to=10, textvariable=self.var_seq_digits, width=3).pack(side=tk.LEFT)
        ttk.Label(row2, text=" 分隔符：").pack(side=tk.LEFT)
        ttk.Entry(row2, textvariable=self.var_seq_sep, width=5).pack(side=tk.LEFT)
        ttk.Label(row2, text=" 新扩展名(留空不变)：").pack(side=tk.LEFT, padx=(15, 0))
        ttk.Entry(row2, textvariable=self.var_new_ext, width=8).pack(side=tk.LEFT)
        ttk.Label(row2, text="（例：.txt 或 jpg）", foreground="#888").pack(side=tk.LEFT)

        bottom = ttk.Frame(self)
        bottom.pack(fill=tk.X, padx=10, pady=10)
        self.status_var = tk.StringVar(value="等待添加文件...")
        ttk.Label(bottom, textvariable=self.status_var).pack(side=tk.LEFT)
        self.start_btn = ttk.Button(bottom, text="执行重命名", command=self.do_rename, state="disabled")
        self.start_btn.pack(side=tk.RIGHT)

    def _add_to_list(self, paths):
        existing = set(self.files)
        for p in paths:
            p = os.path.abspath(p)
            if p not in existing:
                existing.add(p)
                self.files.append(p)
        self.count_var.set("共 %d 个文件" % len(self.files))
        self._update_preview()

    def add_files(self):
        files = filedialog.askopenfilenames(title="选择要重命名的文件", filetypes=[("所有文件", "*.*")])
        if files: self._add_to_list(files)

    def clear_list(self):
        self.files.clear()
        self.count_var.set("共 0 个文件")
        self._update_preview()

    def _get_new_name(self, filename, index):
        base, ext = os.path.splitext(filename)
        new_base = self.var_base_name.get().strip()
        if not new_base: new_base = base
        if self.var_use_seq.get():
            try:
                start = self.var_seq_start.get()
                digits = self.var_seq_digits.get()
                sep = self.var_seq_sep.get()
                seq_str = str(start + index).zfill(digits)
                new_base = new_base + sep + seq_str
            except:
                pass
        new_ext = self.var_new_ext.get().strip()
        if new_ext:
            if not new_ext.startswith("."): new_ext = "." + new_ext
            ext = new_ext
        return new_base + ext

    def _update_preview(self):
        self.tree.delete(*self.tree.get_children())
        if not self.files:
            self.start_btn.config(state="disabled")
            self.status_var.set("等待添加文件...")
            return

        new_names = {}
        has_conflict = False
        for i, path in enumerate(self.files):
            old_name = os.path.basename(path)
            new_name = self._get_new_name(old_name, i)
            status = "就绪"
            tags = ()
            if new_name in new_names:
                status = "文件名冲突!"
                has_conflict = True
                tags = ("error",)
            elif new_name != old_name:
                dst = os.path.join(os.path.dirname(path), new_name)
                if os.path.exists(dst):
                    status = "目标已存在!"
                    has_conflict = True
                    tags = ("error",)
                else:
                    status = "待修改"
            elif new_name == old_name:
                status = "无变化"
            new_names[new_name] = True
            self.tree.insert("", tk.END, values=(old_name, new_name, status), tags=tags)

        if has_conflict:
            self.status_var.set("⚠️ 发现文件名冲突，请修改规则！")
            self.start_btn.config(state="disabled")
        else:
            self.status_var.set("预览正常，可以执行重命名。")
            self.start_btn.config(state="normal")

    def do_rename(self):
        if not self.files: return
        success = fail = 0
        for i, src in enumerate(self.files):
            old_name = os.path.basename(src)
            new_name = self._get_new_name(old_name, i)
            if old_name == new_name:
                success += 1
                continue
            dst = os.path.join(os.path.dirname(src), new_name)
            try:
                os.rename(src, dst)
                success += 1
                self.files[i] = dst
            except Exception:
                fail += 1
        self._update_preview()
        messagebox.showinfo("完成", "重命名结束！\n成功：%d 个\n失败：%d 个" % (success, fail))


# ======================================================================
# 功能页5：视频裁剪提取MP3
# ======================================================================
class VideoToMp3Frame(ttk.Frame):
    def __init__(self, master, root):
        super().__init__(master)
        self.root = root
        self.video_path = ""
        self.duration = 0.0
        self.preview_img = None
        self.is_playing = False
        self._build()

    def _build(self):
        # 顶部控制
        top = ttk.Frame(self)
        top.pack(fill=tk.X, padx=10, pady=(10, 5))
        ttk.Button(top, text="选择视频", command=self.load_video).pack(side=tk.LEFT)
        self.file_label = ttk.Label(top, text="未选择视频", foreground="#888")
        self.file_label.pack(side=tk.LEFT, padx=15)

        # 画面预览区
        preview_frame = ttk.LabelFrame(self, text="画面预览", padding=5)
        preview_frame.pack(fill=tk.BOTH, expand=True, padx=10, pady=5)
        self.canvas = tk.Canvas(preview_frame, bg="black")
        self.canvas.pack(fill=tk.BOTH, expand=True)
        self.canvas.bind("<Configure>", self._on_canvas_resize)

        # 播放控制条
        ctrl_frame = ttk.Frame(self)
        ctrl_frame.pack(fill=tk.X, padx=10, pady=5)

        self.time_label = ttk.Label(ctrl_frame, text="00:00:00 / 00:00:00")
        self.time_label.pack(side=tk.LEFT, padx=(0, 10))

        self.slider = ttk.Scale(ctrl_frame, from_=0, to=100, orient=tk.HORIZONTAL, command=self._on_slider_move)
        self.slider.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=5)
        # 松开鼠标时触发抽帧
        self.slider.bind("<ButtonRelease-1>", lambda e: self._update_preview_frame(self.slider.get()))

        # 截取设置区
        opts = ttk.LabelFrame(self, text="截取设置", padding=10)
        opts.pack(fill=tk.X, padx=10, pady=5)

        row1 = ttk.Frame(opts)
        row1.pack(fill=tk.X, pady=3)

        self.start_time_var = tk.StringVar(value="00:00:00")
        self.end_time_var = tk.StringVar(value="00:00:00")

        ttk.Label(row1, text="开始时间：").pack(side=tk.LEFT)
        ttk.Entry(row1, textvariable=self.start_time_var, width=12).pack(side=tk.LEFT)
        ttk.Button(row1, text="设为当前", command=lambda: self._set_crop_time("start")).pack(side=tk.LEFT, padx=(5, 20))

        ttk.Label(row1, text="结束时间：").pack(side=tk.LEFT)
        ttk.Entry(row1, textvariable=self.end_time_var, width=12).pack(side=tk.LEFT)
        ttk.Button(row1, text="设为当前", command=lambda: self._set_crop_time("end")).pack(side=tk.LEFT, padx=(5, 20))

        row2 = ttk.Frame(opts)
        row2.pack(fill=tk.X, pady=(10, 3))
        ttk.Label(row2, text="输出目录：").pack(side=tk.LEFT)
        self.out_dir_var = tk.StringVar(value="")
        ttk.Entry(row2, textvariable=self.out_dir_var).pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 6))
        ttk.Button(row2, text="选择...", command=self.choose_out_dir).pack(side=tk.LEFT)
        ttk.Button(row2, text="清空", command=lambda: self.out_dir_var.set("")).pack(side=tk.LEFT, padx=(6, 0))

        # 底部操作
        bottom = ttk.Frame(self)
        bottom.pack(fill=tk.X, padx=10, pady=10)
        self.status_var = tk.StringVar(value="就绪")
        ttk.Label(bottom, textvariable=self.status_var).pack(side=tk.LEFT)
        self.start_btn = ttk.Button(bottom, text="裁剪并提取 MP3", command=self.start_extract, state="disabled")
        self.start_btn.pack(side=tk.RIGHT)

    def _format_time(self, seconds):
        h = int(seconds // 3600)
        m = int((seconds % 3600) // 60)
        s = int(seconds % 60)
        return "%02d:%02d:%02d" % (h, m, s)

    def _parse_time(self, time_str):
        try:
            parts = time_str.strip().split(":")
            if len(parts) == 3:
                return int(parts[0]) * 3600 + int(parts[1]) * 60 + float(parts[2])
            elif len(parts) == 2:
                return int(parts[0]) * 60 + float(parts[1])
            else:
                return float(parts[0])
        except:
            return 0.0

    def load_video(self):
        file_path = filedialog.askopenfilename(
            title="选择视频",
            filetypes=[("视频文件", " ".join("*" + e for e in VIDEO_EXTENSIONS)), ("所有文件", "*.*")]
        )
        if not file_path: return
        if not os.path.isfile(FFMPEG_EXE):
            messagebox.showerror("错误", "未找到 ffmpeg.exe！")
            return

        self.video_path = file_path
        self.file_label.config(text=os.path.basename(file_path), foreground="black")
        self.status_var.set("正在解析视频信息...")

        # 获取时长
        self.duration = self._get_duration(file_path)
        if self.duration <= 0:
            messagebox.showerror("错误", "无法解析该视频的时长，可能文件已损坏。")
            return

        self.slider.config(from_=0, to=self.duration, value=0)
        self.time_label.config(text="00:00:00 / " + self._format_time(self.duration))
        self.start_time_var.set("00:00:00")
        self.end_time_var.set(self._format_time(self.duration))
        self.start_btn.config(state="normal")
        self.status_var.set("视频加载成功，拖动进度条预览并截取。")

        # 显示第一帧
        self._update_preview_frame(0)

    def _get_duration(self, filepath):
        try:
            creationflags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
            cmd = [FFMPEG_EXE, "-i", filepath]
            proc = subprocess.Popen(cmd, stderr=subprocess.PIPE, stdout=subprocess.PIPE, creationflags=creationflags)
            _, err = proc.communicate()
            text = err.decode("utf-8", errors="ignore")
            m = re.search(r"Duration:\s*(\d+):(\d+):(\d+)\.(\d+)", text)
            if m:
                h, mi, s, ms = map(int, m.groups())
                return h * 3600 + mi * 60 + s + ms / 100.0
        except Exception:
            pass
        return 0.0

    def _on_slider_move(self, val):
        current = float(val)
        self.time_label.config(text=self._format_time(current) + " / " + self._format_time(self.duration))

    def _on_canvas_resize(self, event):
        # 窗口改变大小时，重新渲染当前帧
        if self.video_path:
            self._update_preview_frame(self.slider.get())

    def _update_preview_frame(self, time_sec):
        if not self.video_path: return
        time_sec = float(time_sec)

        # 在后台线程获取图片
        def fetch():
            try:
                creationflags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
                # 截取该时间点的一帧画面，通过管道输出为图片
                cmd = [FFMPEG_EXE, "-ss", str(time_sec), "-i", self.video_path,
                       "-vframes", "1", "-f", "image2pipe", "-vcodec", "mjpeg", "-"]
                proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                        creationflags=creationflags)
                img_data = proc.stdout.read()
                proc.wait()

                if img_data:
                    import io
                    # 缩放到 Canvas 大小
                    img = Image.open(io.BytesIO(img_data))
                    cw, ch = self.canvas.winfo_width(), self.canvas.winfo_height()
                    if cw < 10 or ch < 10: return

                    img.thumbnail((cw, ch), Image.LANCZOS)
                    self.preview_img = ImageTk.PhotoImage(img)

                    # 回到主线程更新 UI
                    self.root.after(0, self._draw_image)
            except Exception:
                pass

        threading.Thread(target=fetch, daemon=True).start()

    def _draw_image(self):
        if self.preview_img:
            self.canvas.delete("all")
            cw, ch = self.canvas.winfo_width(), self.canvas.winfo_height()
            self.canvas.create_image(cw // 2, ch // 2, image=self.preview_img)

    def _set_crop_time(self, target):
        current = self.slider.get()
        if target == "start":
            self.start_time_var.set(self._format_time(current))
        else:
            self.end_time_var.set(self._format_time(current))

    def choose_out_dir(self):
        d = filedialog.askdirectory(title="选择输出目录")
        if d: self.out_dir_var.set(d)

    def start_extract(self):
        if not self.video_path: return

        start_sec = self._parse_time(self.start_time_var.get())
        end_sec = self._parse_time(self.end_time_var.get())

        if start_sec >= end_sec:
            messagebox.showerror("错误", "开始时间必须小于结束时间！")
            return

        out_dir = self.out_dir_var.get().strip() or None
        if out_dir and not os.path.isdir(out_dir):
            messagebox.showerror("错误", "输出目录不存在！")
            return

        dst_dir = out_dir if out_dir else os.path.dirname(self.video_path)
        base = os.path.splitext(os.path.basename(self.video_path))[0]
        dst = os.path.join(dst_dir, base + "_截取.mp3")

        n = 1
        final_dst = dst
        while os.path.exists(final_dst):
            final_dst = os.path.join(dst_dir, "%s_截取_%d.mp3" % (base, n))
            n += 1
        dst = final_dst

        self.start_btn.config(state="disabled")
        self.status_var.set("正在提取 MP3...")

        def worker():
            try:
                creationflags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
                # 裁剪并提取音频：-ss 指定起点，-to 指定终点，-vn 无视频，-q:a 2 高质量
                cmd = [FFMPEG_EXE, "-y", "-ss", str(start_sec), "-to", str(end_sec),
                       "-i", self.video_path, "-vn", "-acodec", "libmp3lame", "-q:a", "2", dst]

                proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                      creationflags=creationflags)
                if proc.returncode == 0 and os.path.exists(dst):
                    self.root.after(0, self._on_done, True, dst)
                else:
                    self.root.after(0, self._on_done, False, "")
            except Exception as e:
                self.root.after(0, self._on_done, False, str(e))

        threading.Thread(target=worker, daemon=True).start()

    def _on_done(self, success, msg):
        self.start_btn.config(state="normal")
        if success:
            self.status_var.set("提取成功！")
            messagebox.showinfo("完成", "MP3 提取成功！\n已保存至：\n" + msg)
        else:
            self.status_var.set("提取失败。")
            messagebox.showerror("失败", "提取失败，请重试。\n" + msg)


# ======================================================================
# 主窗口
# ======================================================================
class MainApp:
    def __init__(self, root):
        self.root = root
        root.title(APP_TITLE)
        root.geometry("960x700")
        root.minsize(820, 600)
        self._build()

    def _build(self):
        left = ttk.Frame(self.root, width=160)
        left.pack(side=tk.LEFT, fill=tk.Y)
        left.pack_propagate(False)
        ttk.Label(left, text="功能列表", font=("微软雅黑", 10, "bold")).pack(pady=(12, 6), anchor="w", padx=10)
        ttk.Separator(left, orient=tk.HORIZONTAL).pack(fill=tk.X, padx=8)

        self.func_listbox = tk.Listbox(left, activestyle="none", exportselection=False, bd=0,
                                       highlightthickness=0, font=("微软雅黑", 10))
        self.func_listbox.pack(fill=tk.BOTH, expand=True, padx=8, pady=8)

        self.func_listbox.insert(tk.END, " 图片格式转换")
        self.func_listbox.insert(tk.END, " 视频格式转换")
        self.func_listbox.insert(tk.END, " 音频格式转换")
        self.func_listbox.insert(tk.END, " 批量重命名")
        self.func_listbox.insert(tk.END, " 提取MP3")

        ttk.Separator(self.root, orient=tk.VERTICAL).pack(side=tk.LEFT, fill=tk.Y)

        self.content = ttk.Frame(self.root)
        self.content.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        self.frames = {
            0: ImageConverterFrame(self.content, self.root),
            1: VideoConverterFrame(self.content, self.root),
            2: AudioConverterFrame(self.content, self.root),
            3: BatchRenameFrame(self.content, self.root),
            4: VideoToMp3Frame(self.content, self.root),
        }

        self.func_listbox.bind("<<ListboxSelect>>", self._on_select)
        self.func_listbox.selection_set(0)
        self.frames[0].pack(fill=tk.BOTH, expand=True)

    def _on_select(self, event=None):
        sel = self.func_listbox.curselection()
        if not sel: return
        for f in self.frames.values():
            f.pack_forget()
        self.frames[sel[0]].pack(fill=tk.BOTH, expand=True)


def main():
    if sys.platform == "win32":
        try:
            from ctypes import windll
            windll.shcore.SetProcessDpiAwareness(1)
            # 核心修复：防止任务栏出现默认图标残留
            myappid = 'mycompany.toolbox.1.0'
            windll.shell32.SetCurrentProcessExplicitAppUserModelID(myappid)
        except Exception:
            pass

    root = tk.Tk()

    icon_path = resource_path("icon.ico")
    if os.path.exists(icon_path):
        try:
            root.iconbitmap(icon_path)
        except Exception:
            pass

    app = MainApp(root)

    def on_closing():
        try:
            if sys.platform == "win32":
                # 防止有后台 ffmpeg 残留
                subprocess.run(["taskkill", "/F", "/IM", "ffmpeg.exe"],
                               creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0,
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        except Exception:
            pass
        root.destroy()
        os._exit(0)

    root.protocol("WM_DELETE_WINDOW", on_closing)
    root.mainloop()


if __name__ == "__main__":
    main()