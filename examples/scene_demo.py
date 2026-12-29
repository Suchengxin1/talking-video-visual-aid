# -*- coding: utf-8 -*-
"""动态面板示例：给 render_cutaway_anim.py 用的 scene。

约定：
  - 暴露 paint(t)：t = 相对本段起点的秒，返回 PIL.Image（940×760 的 1x 面板；这里用 2x 超采样再让脚本缩）
  - 可选 T_END：本段总时长（秒），只用于自检
  - 小窗在面板本地坐标约 x≥458 且 y≥600 的区域（1x 基准），内容别画到那里

跑一下看效果（只出检查帧，不渲视频）：
  python scripts/render_cutaway_anim.py --input "<源视频.mp4>" --scene examples/scene_demo.py \
      --start 0 --duration 8 --title "示例面板" --peek 0.5,2.0,3.5,6.0
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
for _p in (ROOT / "pylibs", ROOT / "vendor"):   # 直接用 python 跑本文件时也能找到依赖
    if _p.exists():
        sys.path.insert(0, str(_p))

from PIL import Image, ImageDraw, ImageFont  # noqa: E402

S = 2                      # 超采样倍数
W, H = 940 * S, 760 * S    # 面板尺寸（1x 的 2 倍）
FONT = ROOT / "assets" / "DouyinSansBold.ttf"

BG = (22, 25, 31)
WHITE = (255, 255, 255)
YELLOW = (245, 233, 101)
GRAY = (150, 156, 168)
LINE = (52, 58, 70)

T_END = 8.0
# 每行在什么时刻冒出来（相对本段起点秒）—— 对着口播念到那一条的时间写
ROWS = [("第一步 · 装好工具包", 0.6), ("第二步 · 把路径发给 AI", 2.2), ("第三步 · 说「今天的视频拍好了」", 3.8)]


def _ease(x: float) -> float:
    x = max(0.0, min(1.0, x))
    return 1 - (1 - x) ** 3


def _font(size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(FONT), int(size * S))


def paint(t: float) -> Image.Image:
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)

    # 顶部小标题（黄色）
    d.text((80 * S, 62 * S), "示例 · 三步", font=_font(32), fill=YELLOW)
    d.line((80 * S, 112 * S, (W // S - 80) * S, 112 * S), fill=LINE, width=2 * S)

    # 三条要点：到点淡入 + 上浮 14px（1x）
    for i, (text, t0) in enumerate(ROWS):
        p = _ease((t - t0) / 0.35)
        if p <= 0.01:
            continue
        y = (170 + i * 120) * S + int((1 - p) * 14 * S)
        x = 80 * S
        # 序号圆点
        r = 26 * S
        d.ellipse((x, y + 8 * S, x + 2 * r, y + 8 * S + 2 * r), fill=YELLOW)
        d.text((x + r, y + 8 * S + r), str(i + 1), font=_font(32), fill=BG, anchor="mm")
        # 文字
        col = tuple(int(c * p + BG[k] * (1 - p)) for k, c in enumerate(WHITE))
        d.text((x + 2 * r + 24 * S, y + 8 * S + r), text, font=_font(46), fill=col, anchor="lm")

    return img


if __name__ == "__main__":
    # 直接跑这个文件：存一张 t=5.0 的面板预览，方便肉眼核对
    out = Path(__file__).with_name("scene_demo_preview.png")
    paint(5.0).resize((940, 760), Image.Resampling.LANCZOS).save(out)
    print("saved", out)
