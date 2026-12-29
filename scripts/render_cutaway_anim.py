# -*- coding: utf-8 -*-
"""把「缩窗 + 动态面板」做成一段视频：主持人缩到右下角小窗，大面板里放 PIL 逐帧动起来的内容。

和 render_cutaway.py（面板放静态图）配套：静态卡用那个，会动的面板（清单逐站点亮、抽屉逐格亮）用这个。
样式完全沿用 render_cutaway.py：虚化压暗的背景、940x760 圆角深色面板、顶部黄色胶囊、右下白边圆角人像小窗，
进出各有 0.30 / 0.26 秒缓动（缩窗过程本身就是从整屏画面缩到小窗，可无缝叠在原视频上）。

用法：
    python render_cutaway_anim.py --input <源视频.mp4> --scene <场景.py> \
        --start 9.85 --duration 54.60 --title "进门先过 5 站" --out <段.mp4>

scene 约定（和 talking-video-data-anim 的 scene 一样）：
    T_END = 54.60            # 秒（可选，用于自检）
    paint(t) -> PIL.Image    # t=相对本段起点的秒，返回 940x760 的 RGB 面板内容（可 2x 超采样，这里自动缩）

输出：1080x1920 / 30fps / H.264 yuv420p / 无声（音频仍用原片的，叠放时只取画面）。
--peek 0.5,4.0,12.0 只出关键帧拼图（含人像小窗的整帧），不渲染 mp4。
"""
from __future__ import annotations

import argparse
import importlib.util
import os
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
for p in (ROOT / "pylibs", ROOT / "vendor"):
    if p.exists():
        sys.path.insert(0, str(p))
sys.path.insert(0, str(HERE))

import cv2  # noqa: E402
import numpy as np  # noqa: E402
from PIL import Image, ImageDraw, ImageFilter  # noqa: E402

import render_cutaway as RC  # noqa: E402
from frame_timing import iter_frames, probe_pts  # noqa: E402
from _env import FFMPEG  # noqa: E402


def load_scene(path: str):
    path = os.path.abspath(path)
    d = os.path.dirname(path)
    if d not in sys.path:
        sys.path.insert(0, d)
    spec = importlib.util.spec_from_file_location("tva_cutaway_scene", path)
    m = importlib.util.module_from_spec(spec)
    sys.modules["tva_cutaway_scene"] = m
    spec.loader.exec_module(m)
    if not hasattr(m, "paint"):
        raise SystemExit("scene 里没有 paint(t)：%s" % path)
    return m


class Compositor:
    """逐帧合成器：把 scene.paint(t) 的面板叠到缩窗画面里。"""

    def __init__(self, scene, w=1080, h=1920, panel_w=940, panel_h=760, panel_bg="#16191F",
                 title="", pip_w=280, pip_x=528, pip_y=900, crf=17, fps=30, duration=0.0,
                 tin=0.30, tout=0.26):
        self.scene = scene
        self.w, self.h, self.fps = w, h, fps
        self.duration = duration
        self.tin, self.tout = tin, tout
        s = w / 1080.0
        self.s = s
        self.pw, self.ph = int(panel_w * s), int(panel_h * s)
        self.panel_x, self.panel_y = (w - self.pw) // 2, int(300 * s)
        self.pill = RC.make_pill(title, w, s) if title else None
        self.pill_x, self.pill_y = (w - self.pill.width) // 2, int(205 * s)
        self.pip_w, self.pip_x, self.pip_y = int(pip_w * s), int(pip_x * s), int(pip_y * s)
        self.panel_bg = RC.parse_rgb(panel_bg)
        # 面板圆角蒙版（一次生成，逐帧只调透明度）
        self.panel_mask = Image.new("L", (self.pw, self.ph), 0)
        ImageDraw.Draw(self.panel_mask).rounded_rectangle(
            (0, 0, self.pw - 1, self.ph - 1), radius=int(40 * s), fill=255)
        self._bg_dark = Image.new("RGB", (w, h), (7, 7, 11))

    def _panel(self, t: float) -> Image.Image:
        img = self.scene.paint(t)
        if img.size != (self.pw, self.ph):
            img = img.resize((self.pw, self.ph), Image.Resampling.LANCZOS)
        if img.mode != "RGBA":
            img = img.convert("RGBA")
        return img

    def frame(self, src_rgb: Image.Image, t: float, q: float) -> Image.Image:
        """src_rgb: 源视频一帧 1080x1920 RGB；t: 相对本段起点秒；q: 缩窗进度 0..1。"""
        w, h, s = self.w, self.h, self.s
        small = src_rgb.resize((max(1, w // 6), max(1, h // 6)), Image.Resampling.BILINEAR)
        small = small.filter(ImageFilter.GaussianBlur(10 * s))
        bg = small.resize((w, h), Image.Resampling.BILINEAR)
        bg = Image.blend(self._bg_dark, bg, 0.30).convert("RGBA")
        content_alpha = RC.ease(min(1.0, q * 1.35))
        if content_alpha > 0.01:
            yoff = int((1 - content_alpha) * 36 * s)
            panel = self._panel(t)
            amask = self.panel_mask if content_alpha >= 0.999 else self.panel_mask.point(
                lambda v, a=content_alpha: int(v * a))
            panel.putalpha(amask)
            bg.alpha_composite(panel, (self.panel_x, self.panel_y + yoff))
            if self.pill is not None:
                pill = self.pill
                if content_alpha < 0.999:
                    pill = pill.copy()
                    pill.putalpha(pill.getchannel("A").point(lambda v, a=content_alpha: int(v * a)))
                bg.alpha_composite(pill, (self.pill_x, self.pill_y + yoff))
        # 人像：整屏 → 右下圆角小窗
        pw = max(2, int(round(w + (self.pip_w - w) * q)))
        ph = max(2, int(round(pw * h / w)))
        px = int(round(self.pip_x * q))
        py = int(round(self.pip_y * q))
        pip = src_rgb.resize((pw, ph), Image.Resampling.LANCZOS)
        radius = int(round(34 * s * q))
        pmask = Image.new("L", (pw, ph), 0)
        ImageDraw.Draw(pmask).rounded_rectangle((0, 0, pw - 1, ph - 1), radius=radius, fill=255)
        bg.paste(pip, (px, py), pmask)
        if q > 0.02:
            d = ImageDraw.Draw(bg)
            d.rounded_rectangle((px, py, px + pw - 1, py + ph - 1), radius=radius,
                                outline=(255, 255, 255, 255), width=max(1, int(round(6 * s * q))))
        return bg.convert("RGB")


def q_at(t: float, duration: float, tin: float, tout: float) -> float:
    if t < tin:
        return RC.ease(t / tin)
    if t > duration - tout:
        return RC.ease((duration - t) / tout)
    return 1.0


def run(args):
    # 面板模板（panel_lib）走环境变量传配置：--scene-config / --scene-id
    if getattr(args, "scene_config", None):
        os.environ["TVA_PANEL_CONFIG"] = os.path.abspath(args.scene_config)
    if getattr(args, "scene_id", None):
        os.environ["TVA_PANEL_ID"] = str(args.scene_id)
    scene = load_scene(args.scene)
    comp = Compositor(scene, panel_w=args.panel_w, panel_h=args.panel_h, panel_bg=args.panel_bg,
                      title=args.title, pip_w=args.pip_width, pip_x=args.pip_x, pip_y=args.pip_y,
                      crf=args.crf, fps=args.fps, duration=args.duration, tin=args.tin, tout=args.tout)
    w, h, fps = comp.w, comp.h, comp.fps
    total = int(round(args.duration * fps))
    cap = cv2.VideoCapture(args.input)
    src_fps = cap.get(cv2.CAP_PROP_FPS) or fps
    pts = probe_pts(args.input)
    if pts:
        print(f"帧时间表：{len(pts)} 帧，{pts[0]:.3f}s → {pts[-1]:.3f}s（按 PTS 对齐）", flush=True)
    else:
        print("警告：读不到帧时间表，退回按平均帧率重采样", flush=True)

    def src_frame(i):
        t_abs = args.start + i / fps
        cap.set(cv2.CAP_PROP_POS_FRAMES, int(round(t_abs * src_fps)))
        ok, fr = cap.read()
        if not ok:
            return None
        rgb = cv2.cvtColor(cv2.resize(fr, (w, h)), cv2.COLOR_BGR2RGB)
        return Image.fromarray(rgb)

    if args.peek:
        os.makedirs(args.peek_dir, exist_ok=True)
        thumbs = []
        for ts in args.peek:
            i = int(round(ts * fps))
            src = src_frame(i)
            t = i / fps
            img = comp.frame(src, t, q_at(t, args.duration, args.tin, args.tout))
            p = os.path.join(args.peek_dir, "peek_%06.2f.jpg" % ts)
            img.save(p, quality=92)
            thumbs.append(img.resize((360, 640), Image.Resampling.LANCZOS))
            print("peek", ts, p)
        cols = min(len(thumbs), 6)
        rows = (len(thumbs) + cols - 1) // cols
        sheet = Image.new("RGB", (360 * cols, 640 * rows), "black")
        for k, im in enumerate(thumbs):
            sheet.paste(im, ((k % cols) * 360, (k // cols) * 640))
        sp = os.path.join(args.peek_dir, "peek_sheet.jpg")
        sheet.save(sp, quality=88)
        print("sheet ->", sp)
        return

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    cmd = [FFMPEG, "-y", "-hide_banner", "-loglevel", "error",
           "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{w}x{h}", "-r", str(fps), "-i", "-",
           "-an", "-c:v", "libx264", "-preset", "medium", "-crf", str(args.crf),
           "-pix_fmt", "yuv420p", "-r", str(fps), "-movflags", "+faststart", str(out)]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    t0 = time.time()
    cap = cv2.VideoCapture(args.input)
    try:
        for i, frame in iter_frames(cap, pts, args.start, fps, total, src_fps):
            t = i / fps
            src = cv2.cvtColor(cv2.resize(frame, (w, h)), cv2.COLOR_BGR2RGB)
            img = comp.frame(Image.fromarray(src), t, q_at(t, args.duration, args.tin, args.tout))
            proc.stdin.write(np.asarray(img, dtype=np.uint8).tobytes())
            if i % 90 == 0:
                print(f"  {t:5.2f}s / {args.duration:.1f}s  (frame {i}/{total}, {time.time()-t0:.0f}s)", flush=True)
        proc.stdin.close()
        rc = proc.wait()
    finally:
        cap.release()
    if rc != 0:
        raise SystemExit("ffmpeg 编码失败 rc=%d" % rc)
    print(f"done {args.duration:.2f}s -> {out}  ({time.time()-t0:.1f}s, {os.path.getsize(out)/1048576:.1f} MB)")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="缩窗 + 动态面板（scene.paint(t) 逐帧）")
    ap.add_argument("--input", required=True, help="源视频（提供人像画面）")
    ap.add_argument("--scene", required=True, help="暴露 paint(t) 的场景文件，返回 940x760 面板内容"
                    "（用面板模板时给 scripts/panel_scene.py）")
    ap.add_argument("--scene-config", default=None, help="panel_scene.py 用：面板 JSON（panel_lib 格式）")
    ap.add_argument("--scene-id", default=None, help="panel_scene.py 用：要渲哪个面板 id")
    ap.add_argument("--start", type=float, required=True, help="源视频起点（秒）")
    ap.add_argument("--duration", type=float, required=True, help="本段时长（秒）")
    ap.add_argument("--out", default=None)
    ap.add_argument("--title", default="", help="面板上方黄色胶囊文字（留空=不显示胶囊）")
    ap.add_argument("--pip-width", type=int, default=280)
    ap.add_argument("--pip-x", type=int, default=528)
    ap.add_argument("--pip-y", type=int, default=900)
    ap.add_argument("--panel-w", type=int, default=940)
    ap.add_argument("--panel-h", type=int, default=760)
    ap.add_argument("--panel-bg", default="#16191F")
    ap.add_argument("--crf", type=int, default=17)
    ap.add_argument("--fps", type=int, default=30)
    ap.add_argument("--tin", type=float, default=0.30)
    ap.add_argument("--tout", type=float, default=0.26)
    ap.add_argument("--peek", default=None, help="逗号分隔相对秒：只出带小窗的检查帧")
    ap.add_argument("--peek-dir", default=None)
    a = ap.parse_args()
    if a.peek:
        a.peek = [float(x) for x in a.peek.split(",") if x.strip()]
        a.peek_dir = a.peek_dir or os.path.join(os.path.dirname(os.path.abspath(a.scene)), "peek_cutaway")
    elif not a.out:
        raise SystemExit("要么给 --out，要么给 --peek")
    run(a)
