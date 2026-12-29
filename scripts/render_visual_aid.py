from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import wave
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
for p in (ROOT / "pylibs", ROOT / "vendor"):
    if p.exists():
        sys.path.insert(0, str(p))

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps

sys.path.insert(0, str(HERE))
from frame_timing import iter_frames, probe_pts  # noqa: E402
from _env import FFMPEG, FFPROBE  # noqa: E402

FONT = ROOT / "assets" / "DouyinSansBold.ttf"
FACE_MODEL = ROOT / "assets" / "face_detection_yunet_2023mar.onnx"
YELLOW = (245, 233, 101, 255)
WHITE = (255, 255, 255, 255)

# 逐条出现（轻量动效）默认值：卡片落稳后再出第一条，之后每条间隔 0.55s
REVEAL_FADE = 0.20          # 单条淡入 + 上浮的时长（秒）
REVEAL_RISE = 14            # 上浮距离（1080 基准像素）
DEFAULT_LEAD = 0.30
DEFAULT_STAGGER = 0.55
MIN_TAIL = 0.45             # 最后一条出现后，至少要留这么久才允许卡片退场
SFX_SR = 48000
SFX_PEAK = 0.22             # 合成音效的峰值（约 -13 dBFS，轻量档），再乘 sfx_gain


def font(size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(FONT), max(12, int(size)))


def ease(x: float) -> float:
    x = max(0.0, min(1.0, x))
    return 1 - (1 - x) ** 3


def card_size(item: dict, scale: float) -> tuple[int, int]:
    """卡片基础尺寸（1080 基准）；对比卡更宽，大数字卡略矮；单卡可用 size:[w,h] 覆盖。"""
    kind = item.get("type")
    if kind == "compare":
        bw, bh = item.get("size", (520, 300))
    elif kind == "stat":
        bw, bh = item.get("size", (350, 280))
    else:
        bw, bh = item.get("size", (350, 300))
    return int(bw * scale), int(bh * scale)


def _rounded_photo(path: str, bw: int, bh: int, radius: int) -> Image.Image:
    """等比裁切填满（cover）成圆角小图，用于对比卡里的两个小窗口。"""
    src = Image.open(path).convert("RGB")
    fit = ImageOps.fit(src, (bw, bh), Image.Resampling.LANCZOS, centering=(0.5, 0.5))
    mask = Image.new("L", (bw, bh), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, bw - 1, bh - 1), radius=radius, fill=255)
    out = Image.new("RGBA", (bw, bh), (0, 0, 0, 0))
    out.paste(fit.convert("RGBA"), (0, 0), mask)
    return out


def _fit_font(draw: ImageDraw.ImageDraw, text: str, max_w: float, start: float, minimum: float = 12):
    size = start
    while size > minimum:
        f = font(size)
        box = draw.textbbox((0, 0), text, font=f)
        if box[2] - box[0] <= max_w:
            return f
        size -= 1
    return font(minimum)


def card_parts(item: dict, scale: float) -> tuple[Image.Image, list[dict]]:
    """卡片底板（背景、标签、标题、分隔线）与每一条要点的独立图层。

    旧版一次性把要点画进卡片；现在拆成独立图层，才能让每条要点各自淡入。
    type：text 文字要点；image 图片；compare 并排对比（左/右两张图，各自一层）；stat 大数字。
    """
    w, h = card_size(item, scale)
    s = scale
    kind = item.get("type")
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((0, 0, w - 1, h - 1), radius=int(24 * s), fill=(16, 16, 16, 242), outline=(255, 255, 255, 45), width=max(1, int(2 * s)))
    tag = item.get("tag", "辅助画面 · 示意")
    d.rounded_rectangle(tuple(int(v * s) for v in (18, 18, 142, 50)), radius=int(12 * s), fill=(245, 233, 101, 35))
    d.text((int(80 * s), int(34 * s)), tag, font=font(15 * s), fill=YELLOW, anchor="mm")

    if kind == "stat":
        d.text((int(24 * s), int(76 * s)), item["title"][:12], font=font(26 * s), fill=WHITE, anchor="lm")
        d.line((int(24 * s), int(108 * s), w - int(24 * s), int(108 * s)), fill=(255, 255, 255, 40), width=max(1, int(2 * s)))
        value = str(item.get("value", ""))
        note = str(item.get("note", ""))
        avail_w = w - int(56 * s)
        size = 76 * s
        while size > 22 * s:
            box = d.textbbox((0, 0), value, font=font(size))
            if box[2] - box[0] <= avail_w and box[3] - box[1] <= 96 * s:
                break
            size -= 1
        if note:
            d.text((w // 2, int(184 * s)), value, font=font(size), fill=YELLOW, anchor="mm")
            nf = _fit_font(d, note, avail_w, 19 * s, 12 * s)
            d.text((w // 2, int(250 * s)), note, font=nf, fill=(226, 226, 226, 235), anchor="mm")
        else:
            d.text((w // 2, int(196 * s)), value, font=font(size), fill=YELLOW, anchor="mm")
        return img, []

    d.text((int(24 * s), int(76 * s)), item["title"][:12], font=font(33 * s), fill=WHITE, anchor="lm")

    if kind == "compare":
        d.line((int(24 * s), int(124 * s), w - int(24 * s), int(124 * s)), fill=(255, 255, 255, 40), width=max(1, int(2 * s)))
        pad, gap = int(24 * s), int(52 * s)
        top, bh = int(138 * s), int(104 * s)
        bw = (w - 2 * pad - gap) // 2
        cx, cy, r = w // 2, top + bh // 2, int(20 * s)
        d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=YELLOW)
        d.text((cx, cy - int(1 * s)), str(item.get("vs", "VS")), font=font(16 * s), fill=(18, 18, 22, 255), anchor="mm")
        meta = []
        for idx, (side, col) in enumerate((("left", WHITE), ("right", YELLOW))):
            spec = item[side]
            layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
            x = pad + idx * (bw + gap)
            layer.alpha_composite(_rounded_photo(spec["image"], bw, bh, int(12 * s)), (x, top))
            label = str(spec.get("label", "")).strip()
            if label:
                ld = ImageDraw.Draw(layer)
                lf = _fit_font(ld, label, bw, 18 * s, 12 * s)
                ld.text((x + bw // 2, top + bh + int(22 * s)), label, font=lf, fill=col, anchor="mm")
            meta.append({"layer": layer, "y": top})
        return img, meta

    d.line((int(24 * s), int(126 * s), w - int(24 * s), int(126 * s)), fill=(255, 255, 255, 40), width=max(1, int(2 * s)))
    if kind == "image":
        src = Image.open(item["image"]).convert("RGBA")
        thumb = ImageOps.contain(src, (int(302 * s), int(150 * s)), Image.Resampling.LANCZOS)
        img.alpha_composite(thumb, ((w - thumb.width) // 2, int(142 * s)))
        return img, []
    rows = item.get("rows", [])
    if not rows:
        rows = [item.get("body", "")]
    n = max(1, len(rows))
    row_h = min(62, 142 / n) * s
    meta = []
    for i, row in enumerate(rows):
        y = int(146 * s + i * row_h)
        pill_h = min(48 * s, row_h - 6)
        layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        ld = ImageDraw.Draw(layer)
        ld.rounded_rectangle((int(24 * s), y, w - int(24 * s), int(y + pill_h)), radius=int(12 * s), fill=(245, 233, 101, 28) if i == 0 else (255, 255, 255, 18))
        ld.text((int(40 * s), int(y + pill_h / 2)), str(row)[:14], font=font(20 * s), fill=YELLOW if i == 0 else WHITE, anchor="lm")
        meta.append({"layer": layer, "y": y})
    return img, meta


def flat_card(base: Image.Image, meta: list[dict]) -> Image.Image:
    """把所有要点一次画齐（静态卡片，等价旧版效果）。"""
    card = base.copy()
    for m in meta:
        card.alpha_composite(m["layer"])
    return card


def revealed_card(base: Image.Image, meta: list[dict], times: list[float], t: float, scale: float) -> Image.Image:
    """按各条出现时刻合成：未到时间的不画，刚到时间的淡入并轻微上浮。"""
    card = base.copy()
    for m, at in zip(meta, times):
        if t < at:
            continue
        k = ease((t - at) / REVEAL_FADE)
        layer = m["layer"]
        if k < 1.0:
            layer = layer.copy()
            layer.putalpha(layer.getchannel("A").point(lambda v, k=k: int(v * k)))
        rise = int(round((1 - k) * REVEAL_RISE * scale))
        card.alpha_composite(layer, (0, rise))
    return card


def overlap(a, b) -> int:
    return max(0, min(a[2], b[2]) - max(a[0], b[0])) * max(0, min(a[3], b[3]) - max(a[1], b[1]))


def detect_face(frame: np.ndarray, detector):
    h, w = frame.shape[:2]
    small = cv2.resize(frame, (540, 960), interpolation=cv2.INTER_AREA)
    _, faces = detector.detect(small)
    if faces is None or not len(faces):
        return None
    x, y, fw, fh = max(faces, key=lambda r: float(r[2]) * float(r[3]))[:4]
    return int(x * w / 540), int(y * h / 960), int((x + fw) * w / 540), int((y + fh) * h / 960)


def candidates(w: int, h: int, cw: int, ch: int, cfg: dict) -> list[tuple[int, int]]:
    # 2026-12-22：长屏手机铺满高度会裁掉左右各约 97~130px，左边界锁死 >=0.148（160/1080）
    left = int(w * max(cfg.get("left_margin", 0.148), 0.148))
    top = int(h * cfg.get("top_margin", 0.065))
    center = (w - cw) // 2
    rows = cfg.get("candidate_rows", [0.065, 0.25, 0.43, 0.57])
    return [(left, int(h * rows[0])), (center, top)] + [(left, int(h * y)) for y in rows[1:]]


def choose_position(face, w: int, h: int, cw: int, ch: int, previous, cfg: dict) -> tuple[int, int]:
    opts = candidates(w, h, cw, ch, cfg)
    if face is None:
        return previous or opts[0]
    fx1, fy1, fx2, fy2 = face
    m = int(w * 0.035)
    safe_face = (fx1 - m, fy1 - m, fx2 + m, fy2 + m)
    face_area = max(1, (fx2 - fx1) * (fy2 - fy1))
    best, best_score = opts[0], float("inf")
    for i, (x, y) in enumerate(opts):
        rect = (x, y, x + cw, y + ch)
        score = overlap(rect, safe_face) / face_area * 10000
        score += i * 20
        if x + cw > w * cfg.get("right_safe_ratio", 0.78):
            score += 100000
        if y + ch > h * cfg.get("bottom_safe_ratio", 0.73):
            score += 100000
        if previous:
            score += (abs(x - previous[0]) + abs(y - previous[1])) * 0.02
        if score < best_score:
            best, best_score = (x, y), score
    return best


def draw_progress(frame: Image.Image, t: float, duration: float, chapters: list[dict], cfg: dict) -> Image.Image:
    w, h = frame.size
    overlay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(overlay)
    # 章节条最多占 0.70（x 162~918），再宽会被长屏手机裁掉两头
    pw, ph = int(w * min(cfg.get("progress_width", 0.70), 0.70)), int(150 * w / 1080)
    x0, y0 = (w - pw) // 2, int(h * cfg.get("progress_y", 0.875))
    d.rounded_rectangle((x0, y0, x0 + pw, y0 + ph), radius=int(28 * w / 1080), fill=(0, 0, 0, 145))
    n = len(chapters)
    current = next((i for i, c in enumerate(chapters) if c["start"] <= t < c["end"]), n - 1)
    seg = pw / n
    # 章节变窄后标题放不下 → 所有标题统一按最长的那个缩字（字号一致，别相邻叠字也不忽大忽小）
    tfs = 34 * w / 1080
    _f34 = font(tfs)
    _longest = max(d.textlength(c["title"], font=_f34) for c in chapters)
    _max_tw = seg - 16 * w / 1080
    if _longest > _max_tw:
        tfs = max(22 * w / 1080, tfs * _max_tw / _longest)
    tfont = font(tfs)
    for i, c in enumerate(chapters):
        color = YELLOW if i == current else (255, 255, 255, 215 if i < current else 125)
        cx = int(x0 + seg * (i + 0.5))
        d.text((cx, y0 + int(40 * w / 1080)), f"{i + 1:02d}", font=font(22 * w / 1080), fill=color, anchor="mm")
        d.text((cx, y0 + int(82 * w / 1080)), c["title"], font=tfont, fill=color, anchor="mm")
    lx0, lx1, ly = x0 + int(42 * w / 1080), x0 + pw - int(42 * w / 1080), y0 + int(122 * w / 1080)
    th = max(4, int(10 * w / 1080))
    progress = max(0.0, min(1.0, t / duration))
    px = lx0 + int((lx1 - lx0) * progress)
    d.rounded_rectangle((lx0, ly, lx1, ly + th), radius=max(2, th // 2), fill=(255, 255, 255, 55))
    for i in range(n):
        a = lx0 + int((lx1 - lx0) * chapters[i]["start"] / duration)
        b = lx0 + int((lx1 - lx0) * chapters[i]["end"] / duration)
        if px > a:
            d.rounded_rectangle((a, ly, min(px, b), ly + th), radius=max(2, th // 2), fill=YELLOW)
    for i, bx in enumerate([lx0] + [lx0 + int((lx1 - lx0) * c["end"] / duration) for c in chapters]):
        edge = i in (0, n)
        r = max(6, int((13 if edge else 10) * w / 1080))
        cy = ly + th // 2
        d.line((bx, cy - r, bx, cy + r), fill=(0, 0, 0, 170), width=max(2, int(6 * w / 1080)))
        d.line((bx, cy - r, bx, cy + r), fill=YELLOW if progress >= i / n else (210, 210, 210, 220), width=max(1, int(3 * w / 1080)))
        d.ellipse((bx - r, cy - r, bx + r, cy + r), fill=YELLOW if progress >= i / n else (35, 35, 35, 255), outline=WHITE if edge else YELLOW, width=max(1, int(4 * w / 1080)))
    r = max(4, int(8 * w / 1080))
    d.ellipse((px - r, ly + th // 2 - r, px + r, ly + th // 2 + r), fill=WHITE, outline=(0, 0, 0, 220), width=max(1, int(3 * w / 1080)))
    return Image.alpha_composite(frame.convert("RGBA"), overlay).convert("RGB")


def paste_card(frame: Image.Image, card: Image.Image, x: int, y: int, alpha: float, slide: float) -> Image.Image:
    x = int(x - (1 - slide) * 50 * frame.width / 1080)
    layer = Image.new("RGBA", frame.size, (0, 0, 0, 0))
    shadow = Image.new("RGBA", frame.size, (0, 0, 0, 0))
    sd = ImageDraw.Draw(shadow)
    sd.rounded_rectangle((x + 8, y + 12, x + card.width + 8, y + card.height + 12), radius=28, fill=(0, 0, 0, int(120 * alpha)))
    layer = Image.alpha_composite(layer, shadow.filter(ImageFilter.GaussianBlur(14)))
    card = card.copy()
    card.putalpha(card.getchannel("A").point(lambda v: int(v * alpha)))
    layer.alpha_composite(card, (x, y))
    return Image.alpha_composite(frame.convert("RGBA"), layer).convert("RGB")


# ---------------------------------------------------------------- 逐条出现的时间表

def row_count(item: dict) -> int:
    kind = item.get("type")
    if kind in ("image", "stat"):
        return 0
    if kind == "compare":
        return 2
    rows = item.get("rows") or [item.get("body", "")]
    return max(1, len(rows))


def reveal_times(item: dict, motion: dict, begin: float, end: float) -> list[float] | None:
    """返回每条要点的出现时刻（成片时间轴）；None 表示整张卡静态出现。

    优先级：row_at（逐条手写绝对时间）> 卡片自己的 stagger > 全局 motion.row_stagger。
    """
    n = row_count(item)
    if n == 0:
        return None
    if item.get("row_at"):
        times = [float(v) for v in item["row_at"]]
        if len(times) != n:
            raise ValueError(f"row_at 数量({len(times)})与要点数({n})不一致: {item.get('title')}")
        for a, b in zip(times, times[1:]):
            if b < a:
                raise ValueError(f"row_at 必须递增: {item.get('title')}")
        if times[0] < begin - 0.001 or times[-1] > end - 0.05:
            raise ValueError(f"row_at 必须落在卡片时间 [{begin}, {end}] 内: {item.get('title')} -> {times}")
        return times
    stagger = item.get("stagger", motion.get("row_stagger", 0))
    if not stagger or float(stagger) <= 0:
        return None
    stagger = float(stagger)
    lead = float(item.get("lead", motion.get("lead", DEFAULT_LEAD)))
    times = [begin + lead + i * stagger for i in range(n)]
    latest = end - MIN_TAIL
    if n == 1:
        times = [min(times[0], max(begin, latest))]
    elif times[-1] > latest:
        # 卡片太短，等距压进可用窗口
        first = min(times[0], max(begin, latest))
        span = max(0.0, latest - first)
        times = [first + span * i / (n - 1) for i in range(n)]
    if any(b - a < 0.18 for a, b in zip(times, times[1:])):
        print(f"警告：{item.get('title')} 逐条间隔不足 0.18s，音效会连成一片，建议缩短要点或延长卡片", flush=True)
    return times


# ---------------------------------------------------------------- 音效（合成，不依赖外部素材）

def synth_pop(freq: float = 880.0, dur: float = 0.085, style: str = "pop") -> np.ndarray:
    n = int(dur * SFX_SR)
    t = np.arange(n, dtype=np.float64) / SFX_SR
    if style == "tick":
        rng = np.random.default_rng(7)
        noise = rng.standard_normal(n)
        w = np.diff(noise, prepend=0.0) * np.exp(-t / 0.010)
    else:
        # 短促上滑的「啵」：音高先高后落，指数衰减
        f = freq * (1.0 + 0.55 * np.exp(-t / 0.010))
        phase = 2 * np.pi * np.cumsum(f) / SFX_SR
        env = np.exp(-t / 0.024) * np.clip(t / 0.0025, 0.0, 1.0)
        w = np.sin(phase) * env + 0.18 * np.sin(2 * phase) * env ** 2
    peak = float(np.max(np.abs(w))) or 1.0
    return w / peak


def build_sfx(times: list[float], duration: float, motion: dict, path: Path) -> None:
    """把每次要点出现的提示音叠成一条与成片等长的 WAV。"""
    gain = float(motion.get("sfx_gain", 1.0)) * SFX_PEAK
    style = str(motion.get("sfx_style", "pop"))
    base_freq = float(motion.get("sfx_freq", 880.0))
    track = np.zeros(int(duration * SFX_SR) + SFX_SR // 10, dtype=np.float64)
    for t, pitch_step in times:
        start = int(max(0.0, t) * SFX_SR)
        wave_data = synth_pop(base_freq * (1.0 + 0.06 * pitch_step), style=style) * gain
        end = min(len(track), start + len(wave_data))
        if end > start:
            track[start:end] += wave_data[: end - start]
    pcm = (np.clip(track, -1.0, 1.0) * 32767).astype("<i2")
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(SFX_SR)
        wf.writeframes(pcm.tobytes())


def has_audio(path: str) -> bool:
    try:
        r = subprocess.run([FFPROBE, "-v", "error", "-select_streams", "a", "-show_entries", "stream=index", "-of", "csv=p=0", path], capture_output=True, text=True, timeout=30)
        return bool(r.stdout.strip())
    except Exception:
        return True


def load_config(path: Path) -> dict:
    cfg = json.loads(path.read_text(encoding="utf-8-sig"))
    chapters = cfg["chapters"]
    if not chapters or chapters[0]["start"] != 0:
        raise ValueError("第一章必须从 0 秒开始")
    for a, b in zip(chapters, chapters[1:]):
        if abs(a["end"] - b["start"]) > 0.001:
            raise ValueError("章节必须连续，不能重叠或留空")
    duration = float(cfg.get("duration", chapters[-1]["end"]))
    if abs(duration - chapters[-1]["end"]) > 0.01:
        raise ValueError("duration 必须与最后一章 end 一致")
    for c in chapters:
        if not c["title"] or c["end"] <= c["start"]:
            raise ValueError(f"无效章节: {c}")
    for item in cfg.get("cards", []):
        if item["start"] < 0 or item["end"] > duration or item["end"] <= item["start"]:
            raise ValueError(f"无效卡片时间: {item}")
        if item.get("type") == "image":
            ip = Path(item["image"])
            item["image"] = str(ip if ip.is_absolute() else path.parent / ip)
        if item.get("type") == "compare":
            for side in ("left", "right"):
                spec = item.get(side)
                if isinstance(spec, str):
                    spec = {"image": spec, "label": ""}
                    item[side] = spec
                if not isinstance(spec, dict) or not spec.get("image"):
                    raise ValueError(f"compare 卡缺少 {side} 图片: {item.get('title')}")
                ip = Path(spec["image"])
                spec["image"] = str(ip if ip.is_absolute() else path.parent / ip)
                if not Path(spec["image"]).is_file():
                    raise FileNotFoundError(spec["image"])
        if item.get("type") == "stat" and not str(item.get("value", "")).strip():
            raise ValueError(f"stat 卡缺少 value: {item.get('title')}")
    return cfg


def render(args) -> None:
    cfg = load_config(Path(args.config))
    w, h, fps = int(cfg.get("width", 1080)), int(cfg.get("height", 1920)), int(cfg.get("fps", 30))
    duration = float(cfg["duration"])
    start = float(cfg.get("start", 0))
    # 分段渲染窗口（全片时间轴上的 [win_from, win_to)）；不传则整片
    win_from = float(args.win_from) if getattr(args, "win_from", None) is not None else 0.0
    win_to = float(args.win_to) if getattr(args, "win_to", None) is not None else duration
    if win_from < 0 or win_to > duration + 0.05 or win_to <= win_from:
        raise ValueError(f"无效渲染窗口: {win_from}-{win_to}（全片 {duration}）")
    win_to = min(win_to, duration)
    win = win_to - win_from
    partial = win_from > 0 or win_to < duration - 1e-6
    scale = w / 1080
    motion = cfg.get("motion") or {}
    sfx_enabled = bool(motion.get("sfx", False))

    cards, sfx_events = [], []
    for c in cfg.get("cards", []):
        begin, end = float(c["start"]), float(c["end"])
        cw, ch = card_size(c, scale)
        base, meta = card_parts(c, scale)
        times = reveal_times(c, motion, begin, end)
        if times is None:
            entry = {"begin": begin, "end": end, "static": flat_card(base, meta), "base": None, "meta": None, "times": None, "cw": cw, "ch": ch}
        else:
            entry = {"begin": begin, "end": end, "static": None, "base": base, "meta": meta, "times": times, "cw": cw, "ch": ch}
            if c.get("sfx", True) and sfx_enabled:
                sfx_events.extend((t, i) for i, t in enumerate(times))
            print(f"逐条出现 {c.get('title')}: " + ", ".join(f"{t:.2f}s" for t in times), flush=True)
        cards.append(entry)
    sfx_events.sort()

    # OpenCV ONNX importer on Windows fails on non-ASCII paths; stage the model locally.
    model_path = Path(os.environ.get("VISUAL_AID_FACE_MODEL", str(FACE_MODEL)))
    if any(ord(ch) > 127 for ch in str(model_path)):
        stage = Path(os.environ.get("TEMP", str(ROOT))) / "workbuddy_visual_aid_yunet.onnx"
        if not stage.exists():
            shutil.copy2(model_path, stage)
        model_path = stage
    detector = cv2.FaceDetectorYN_create(str(model_path), "", (540, 960), score_threshold=0.6, nms_threshold=0.3, top_k=5000)
    probe = cv2.VideoCapture(args.input)
    positions, previous = [], None
    for entry in cards:
        begin, end = entry["begin"], entry["end"]
        samples = []
        for t in (begin + min(0.35, (end - begin) / 4), (begin + end) / 2, end - min(0.35, (end - begin) / 4)):
            probe.set(cv2.CAP_PROP_POS_MSEC, (start + t) * 1000)
            ok, frame = probe.read()
            if ok:
                face = detect_face(cv2.resize(frame, (w, h)), detector)
                if face:
                    samples.append(face)
        face = tuple(int(v) for v in np.median(np.array(samples), axis=0)) if samples else None
        pos = choose_position(face, w, h, entry["cw"], entry["ch"], previous, cfg.get("safe_area", {}))
        positions.append(pos)
        previous = pos
        print(f"card {len(positions)}: face={face}, pos={pos}", flush=True)
    probe.release()

    tmpdir = None
    sfx_path = None
    if sfx_events:
        win_sfx = [t - win_from for t in sfx_events if win_from <= t < win_to]
        if win_sfx:
            tmpdir = tempfile.mkdtemp(prefix="visual_aid_sfx_")
            sfx_path = Path(tmpdir) / "sfx.wav"
            build_sfx(win_sfx, win, motion, sfx_path)
            print(f"音效：{len(win_sfx)} 个提示音，已生成 {sfx_path.name}", flush=True)

    cap = cv2.VideoCapture(args.input)
    src_fps = cap.get(cv2.CAP_PROP_FPS) or fps
    pts = probe_pts(args.input)
    if not pts:
        print("警告：读不到帧时间表（ffprobe），退回按平均帧率重采样，VFR 源可能音画漂移", flush=True)
        if seek > 0:
            cap.set(cv2.CAP_PROP_POS_MSEC, seek * 1000)
    out = Path(args.output)
    out.parent.mkdir(parents=True, exist_ok=True)
    seek = start + win_from
    head = [FFMPEG, "-y", "-hide_banner", "-loglevel", "warning", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{w}x{h}", "-r", str(fps), "-i", "-", "-ss", str(seek), "-t", str(win), "-i", args.input]
    tail = ["-map", "0:v:0", "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p", "-ar", "48000", "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart", str(out)]
    if sfx_path is not None:
        if has_audio(args.input):
            cmd = head + ["-i", str(sfx_path), "-filter_complex", "[1:a:0]loudnorm=I=-16:TP=-1.5:LRA=11[a0];[a0][2:a:0]amix=inputs=2:duration=first:normalize=0,alimiter=limit=0.841:attack=1:release=50:level=0[aout]", "-map", "[aout]"] + tail
        else:
            cmd = head + ["-i", str(sfx_path), "-filter_complex", "[2:a:0]anull[aout]", "-map", "[aout]"] + tail
    else:
        cmd = head + ["-map", "1:a:0?", "-af", "loudnorm=I=-16:TP=-1.5:LRA=11"] + tail
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    total_out = int(round(win * fps))
    if partial:
        print(f"分段渲染：全片 {duration:.2f}s 里的 {win_from:.2f}s → {win_to:.2f}s（{total_out} 帧）", flush=True)
    if pts:
        print(f"帧时间表：{len(pts)} 帧，{pts[0]:.3f}s → {pts[-1]:.3f}s（按 PTS 对齐，不按帧号）", flush=True)
    try:
        for i, frame in iter_frames(cap, pts, seek, fps, total_out, src_fps):
            t = win_from + i / fps
            rgb = cv2.cvtColor(cv2.resize(frame, (w, h)), cv2.COLOR_BGR2RGB)
            image = Image.fromarray(rgb)
            for entry, pos in zip(cards, positions):
                begin, end = entry["begin"], entry["end"]
                if begin <= t < end:
                    alpha = ease((t - begin) / 0.28) if t < begin + 0.28 else (ease((end - t) / 0.22) if t > end - 0.22 else 1.0)
                    slide = ease((t - begin) / 0.28)
                    card = entry["static"] if entry["static"] is not None else revealed_card(entry["base"], entry["meta"], entry["times"], t, scale)
                    image = paste_card(image, card, *pos, alpha, slide)
            image = draw_progress(image, t, duration, cfg["chapters"], cfg.get("progress", {}))
            proc.stdin.write(np.asarray(image, dtype=np.uint8).tobytes())
            if i % 120 == 0:
                print(f"render {i}/{total_out}" + (f" [{win_from:.1f}s+]" if partial else ""), flush=True)
    finally:
        cap.release()
        proc.stdin.close()
        code = proc.wait()
        if tmpdir:
            shutil.rmtree(tmpdir, ignore_errors=True)
    if code:
        raise RuntimeError(f"ffmpeg exited with code {code}")
    print(f"done: {out}")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description="Render face-safe chapter progress and assist cards")
    p.add_argument("--input", required=True)
    p.add_argument("--config", required=True)
    p.add_argument("--output", required=True)
    p.add_argument("--from", dest="win_from", type=float, default=None, help="只渲染全片时间 ≥ 该秒的片段（分段渲染用）")
    p.add_argument("--to", dest="win_to", type=float, default=None, help="只渲染到全片时间该秒（分段渲染用）")
    render(p.parse_args())
