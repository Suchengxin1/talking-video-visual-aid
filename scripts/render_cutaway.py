from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
for p in (ROOT / "pylibs", ROOT / "vendor"):
    if p.exists():
        sys.path.insert(0, str(p))

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps

sys.path.insert(0, str(Path(__file__).resolve().parent))
from frame_timing import iter_frames, probe_pts  # noqa: E402
from _env import FFMPEG  # noqa: E402

FONT = ROOT / "assets" / "DouyinSansBold.ttf"
YELLOW = (245, 233, 101, 255)
WHITE = (255, 255, 255, 255)


def font(size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(FONT), max(12, int(size)))


def ease(x: float) -> float:
    x = max(0.0, min(1.0, x))
    return 1 - (1 - x) ** 3


def load_config(path: Path) -> dict:
    cfg = json.loads(path.read_text(encoding="utf-8-sig"))
    cutaways = cfg.get("cutaways", [])
    if not cutaways:
        raise ValueError("配置里没有 cutaways")
    duration = float(cfg["duration"])
    for item in cutaways:
        if item["start"] < 0 or item["end"] > duration or item["end"] <= item["start"]:
            raise ValueError(f"无效 cutaway 时间: {item}")
        ip = Path(item["image"])
        item["image"] = str(ip if ip.is_absolute() else path.parent / ip)
        if not Path(item["image"]).is_file():
            raise FileNotFoundError(item["image"])
    return cfg


def parse_rgb(v, default=(252, 252, 250)):
    """'#RRGGBB' / [r,g,b] -> (r,g,b)。缺省用浅色面板底（原样式）。"""
    if isinstance(v, (list, tuple)) and len(v) >= 3:
        return tuple(int(x) for x in v[:3])
    if isinstance(v, str):
        t = v.strip().lstrip("#")
        if len(t) == 6:
            return tuple(int(t[i:i + 2], 16) for i in (0, 2, 4))
    return default


def make_panel(item: dict, w: int, h: int, s: float, panel_rgb=(252, 252, 250)) -> tuple[Image.Image, int, int]:
    pw, ph = int(940 * s), int(760 * s)
    pad = int(42 * s)
    canvas = Image.new("RGBA", (pw + pad * 2, ph + pad * 2), (0, 0, 0, 0))
    shadow = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    sd = ImageDraw.Draw(shadow)
    sd.rounded_rectangle((pad + int(4 * s), pad + int(16 * s), pad + pw + int(4 * s), pad + ph + int(16 * s)),
                         radius=int(42 * s), fill=(0, 0, 0, 175))
    canvas = Image.alpha_composite(canvas, shadow.filter(ImageFilter.GaussianBlur(int(18 * s))))

    panel = Image.new("RGBA", (pw, ph), (0, 0, 0, 0))
    pd = ImageDraw.Draw(panel)
    pd.rounded_rectangle((0, 0, pw - 1, ph - 1), radius=int(40 * s), fill=tuple(panel_rgb) + (255,))
    src = Image.open(item["image"]).convert("RGB")
    inner_w, inner_h = pw - int(46 * s), ph - int(46 * s)
    fit = ImageOps.contain(src, (inner_w, inner_h), Image.Resampling.LANCZOS)
    # White page behind contained image so non-matching aspect ratios still look intentional.
    # Top-align: the presenter PiP overlaps the panel bottom, so content belongs to the top.
    page = Image.new("RGB", (inner_w, inner_h), tuple(panel_rgb))
    page.paste(fit, ((inner_w - fit.width) // 2, 0))
    page_rgba = page.convert("RGBA")
    page_mask = Image.new("L", (inner_w, inner_h), 0)
    ImageDraw.Draw(page_mask).rounded_rectangle((0, 0, inner_w - 1, inner_h - 1), radius=int(24 * s), fill=255)
    panel.paste(page_rgba, (int(23 * s), int(23 * s)), page_mask)
    canvas.alpha_composite(panel, (pad, pad))
    panel_x, panel_y = (w - pw) // 2, int(300 * s)
    return canvas, panel_x - pad, panel_y - pad


def make_pill(text: str, w: int, s: float) -> Image.Image:
    fnt = font(46 * s)
    tmp = ImageDraw.Draw(Image.new("RGBA", (10, 10)))
    box = tmp.textbbox((0, 0), text, font=fnt)
    tw, th = box[2] - box[0], box[3] - box[1]
    pw, ph = tw + int(86 * s), int(86 * s)
    pill = Image.new("RGBA", (pw, ph), (0, 0, 0, 0))
    d = ImageDraw.Draw(pill)
    d.rounded_rectangle((0, 0, pw - 1, ph - 1), radius=ph // 2, fill=YELLOW)
    d.text((pw // 2, ph // 2 - int(2 * s)), text, font=fnt, fill=(18, 18, 22, 255), anchor="mm")
    return pill


def prepare_assets(cfg: dict, w: int, h: int) -> list[dict]:
    s = w / 1080.0
    assets = []
    cfg_panel = parse_rgb(cfg.get("panel_bg"))
    for item in cfg["cutaways"]:
        panel, px, py = make_panel(item, w, h, s, parse_rgb(item.get("panel_bg"), cfg_panel))
        pill = make_pill(item.get("title", ""), w, s)
        pip_w = int(item.get("pip_width", 300) * s)
        pip_y_cfg = int(item.get("pip_y", 840) * s)
        # pip_crop_top: 小窗从原画面上方裁掉的比例（去掉头顶多余的天花板），
        # 底边保持不动，裁掉的高度变成卡片可用的上方空间。
        crop_top = float(item.get("pip_crop_top", cfg.get("pip_crop_top", 0.0)))
        crop_top = max(0.0, min(0.45, crop_top))
        full_h = pip_w * h / w
        vis_h = full_h * (1.0 - crop_top)
        pip_bottom = pip_y_cfg + full_h
        assets.append({
            "start": float(item["start"]), "end": float(item["end"]),
            "panel": panel, "panel_x": px, "panel_y": py,
            "pill": pill, "pill_x": (w - pill.width) // 2, "pill_y": int(205 * s),
            "pip_w": pip_w,
            "pip_x": int(item.get("pip_x", 528) * s),
            "pip_y": int(round(pip_bottom - vis_h)),
            "pip_crop_top": crop_top,
        })
    return assets


def render_frame(src: Image.Image, q: float, asset: dict, w: int, h: int) -> Image.Image:
    s = w / 1080.0
    # Cheap blurred/darkened copy of the source as backdrop.
    small = src.resize((max(1, w // 6), max(1, h // 6)), Image.Resampling.BILINEAR).filter(ImageFilter.GaussianBlur(10 * s))
    bg = small.resize((w, h), Image.Resampling.BILINEAR)
    bg = Image.blend(Image.new("RGB", (w, h), (7, 7, 11)), bg, 0.30).convert("RGBA")

    content_alpha = ease(min(1.0, q * 1.35))
    if content_alpha > 0.01:
        yoff = int((1 - content_alpha) * 36 * s)
        panel = asset["panel"].copy()
        panel.putalpha(panel.getchannel("A").point(lambda v: int(v * content_alpha)))
        bg.alpha_composite(panel, (asset["panel_x"], asset["panel_y"] + yoff))
        pill = asset["pill"].copy()
        pill.putalpha(pill.getchannel("A").point(lambda v: int(v * content_alpha)))
        bg.alpha_composite(pill, (asset["pill_x"], asset["pill_y"] + yoff))

    # Presenter window interpolates from full frame to rounded PiP.
    pw = max(2, int(round(w + (asset["pip_w"] - w) * q)))
    crop_src = int(round(h * asset.get("pip_crop_top", 0.0) * q))
    src_h = h - crop_src
    ph = max(2, int(round(pw * src_h / w)))
    px = int(round(asset["pip_x"] * q))
    py = int(round(asset["pip_y"] * q))
    body = src.crop((0, crop_src, w, h)) if crop_src > 0 else src
    pip = body.resize((pw, ph), Image.Resampling.LANCZOS)
    radius = int(round(34 * s * q))
    mask = Image.new("L", (pw, ph), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, pw - 1, ph - 1), radius=radius, fill=255)
    bg.paste(pip, (px, py), mask)
    d = ImageDraw.Draw(bg)
    d.rounded_rectangle((px, py, px + pw - 1, py + ph - 1), radius=radius,
                        outline=WHITE, width=max(1, int(round(6 * s * q))))
    return bg.convert("RGB")


def render(args) -> None:
    cfg = load_config(Path(args.config))
    w, h, fps = int(cfg.get("width", 1080)), int(cfg.get("height", 1920)), int(cfg.get("fps", 30))
    duration = float(cfg["duration"])
    start = float(cfg.get("start", 0))
    assets = prepare_assets(cfg, w, h)
    cap = cv2.VideoCapture(args.input)
    src_fps = cap.get(cv2.CAP_PROP_FPS) or fps
    pts = probe_pts(args.input)
    if not pts:
        print("警告：读不到帧时间表（ffprobe），退回按平均帧率重采样，VFR 源可能音画漂移", flush=True)
        if start > 0:
            cap.set(cv2.CAP_PROP_POS_MSEC, start * 1000)
    out = Path(args.output)
    out.parent.mkdir(parents=True, exist_ok=True)
    cmd = [FFMPEG, "-y", "-hide_banner", "-loglevel", "warning",
           "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{w}x{h}", "-r", str(fps), "-i", "-",
           "-ss", str(start), "-t", str(duration), "-i", args.input,
           "-map", "0:v:0", "-map", "1:a:0?", "-c:v", "libx264", "-preset", "medium", "-crf", "18",
           "-pix_fmt", "yuv420p", "-af", "loudnorm=I=-16:TP=-1.5:LRA=11", "-ar", "48000",
           "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart", str(out)]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    total = int(round(duration * fps))
    if pts:
        print(f"帧时间表：{len(pts)} 帧，{pts[0]:.3f}s → {pts[-1]:.3f}s（按 PTS 对齐，不按帧号）", flush=True)
    try:
        for i, frame in iter_frames(cap, pts, start, fps, total, src_fps):
            t = i / fps
            rgb = cv2.cvtColor(cv2.resize(frame, (w, h)), cv2.COLOR_BGR2RGB)
            src = Image.fromarray(rgb)
            image = src
            for asset in assets:
                begin, end = asset["start"], asset["end"]
                if begin <= t < end:
                    tin, tout = 0.30, 0.26
                    if t < begin + tin:
                        q = ease((t - begin) / tin)
                    elif t > end - tout:
                        q = ease((end - t) / tout)
                    else:
                        q = 1.0
                    if q > 0.004:
                        image = render_frame(src, q, asset, w, h)
                    break
            proc.stdin.write(np.asarray(image, dtype=np.uint8).tobytes())
            if i % 60 == 0:
                print(f"cutaway {i}/{total}", flush=True)
    finally:
        cap.release()
        proc.stdin.close()
        code = proc.wait()
    if code:
        raise RuntimeError(f"ffmpeg exited with code {code}")
    print(f"done: {out}")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description="Shrink presenter into PiP and show a large content card for configured cutaways")
    p.add_argument("--input", required=True)
    p.add_argument("--config", required=True)
    p.add_argument("--output", required=True)
    render(p.parse_args())
