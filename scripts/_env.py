# -*- coding: utf-8 -*-
"""定位 ffmpeg / ffprobe。所有脚本共用。

查找顺序（先到先用）：
  1. 环境变量 FFMPEG_BIN（指向含 ffmpeg 的目录）
  2. 本包 vendor/ffmpeg/bin
  3. 配套的 talking-video-post 的 vendor/ffmpeg/bin（它的 setup_ffmpeg.py 装在这里）
     —— 位置可用环境变量 TALKING_VIDEO_POST 指定；默认找同级的 talking-video-post
  4. 系统 PATH
"""
from __future__ import annotations

import os
import shutil
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
_EXE = ".exe" if os.name == "nt" else ""


def post_dirs() -> list[Path]:
    out: list[Path] = []
    env = os.environ.get("TALKING_VIDEO_POST")
    if env:
        out.append(Path(env))
    out.append(ROOT.parent / "talking-video-post")
    out.append(Path.home() / ".workbuddy" / "skills" / "talking-video-post")
    return out


def _find(name: str) -> str:
    cands: list[Path] = []
    if os.environ.get("FFMPEG_BIN"):
        cands.append(Path(os.environ["FFMPEG_BIN"]))
    cands.append(ROOT / "vendor" / "ffmpeg" / "bin")
    for d in post_dirs():
        cands.append(d / "vendor" / "ffmpeg" / "bin")
    for d in cands:
        p = d / (name + _EXE)
        if p.is_file():
            return str(p)
    w = shutil.which(name)
    if w:
        return w
    raise SystemExit(
        "找不到 %s。先装 talking-video-post 并跑一次它的 scripts/setup_ffmpeg.py；"
        "或者把环境变量 FFMPEG_BIN 设成含 %s 的目录；或者把 ffmpeg 加进系统 PATH。" % (name, name))


FFMPEG = _find("ffmpeg")
FFPROBE = _find("ffprobe")
