#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""把多段整帧动画（缩窗动画面板 / 全屏 B-roll）按时间叠回母版——一次 ffmpeg 合成。

用法：
    python scripts/compose_anim.py --base "<剪好、未烧字幕的母版.mp4>" ^
        --seg "22.05=out/p4.mp4" --seg "31.20=out/p5.mp4" --out "<叠好、未烧字幕.mp4>"

--seg 格式：`START=片段.mp4`
    START   成片时间（秒），和 render_cutaway_anim.py 的 --start 是同一个数
    片段    整帧无声视频（render_cutaway_anim.py 的产物，1080x1920、和母版同 fps）
    每段结束时间 = START + 片段时长（ffprobe 读），片段之间不要重叠。

为什么要它：
    动画面板是整帧视频（口播缩进右下小窗、背景虚化），直接盖在母版上会把母版底部的
    字幕一起盖掉。所以顺序必须是：
        compose_anim.py（叠动画）→ captions_cover.py（烧字幕，字幕压在缩窗画面之上）
        → render_visual_aid.py（最后烧进度条 / 卡片）
    静帧图片卡的 cutaways 走 render_cutaway.py / package_finished_video.py 即可，不用本脚本。

音频：直接拷贝母版那条（-c:a copy），不重新编码；片段是无声的，不会改声音。
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _env import FFMPEG, FFPROBE  # noqa: E402


def probe_duration(path: str) -> float:
    out = subprocess.run(
        [FFPROBE, "-v", "error", "-show_entries", "format=duration",
         "-of", "json", path],
        capture_output=True, text=True, check=True).stdout
    return float(json.loads(out)["format"]["duration"])


def parse_seg(spec: str):
    if "=" not in spec:
        raise SystemExit(f"--seg 格式是 START=片段.mp4，收到：{spec}")
    st, path = spec.split("=", 1)
    try:
        st = float(st)
    except ValueError:
        raise SystemExit(f"--seg 的 START 要是秒数（数字），收到：{st}")
    if not os.path.isfile(path):
        raise SystemExit(f"找不到片段：{path}")
    if st < 0:
        raise SystemExit(f"START 不能是负数：{st}")
    return st, os.path.abspath(path)


def main() -> None:
    ap = argparse.ArgumentParser(description="多段整帧动画按时间叠回母版（叠完再烧字幕）")
    ap.add_argument("--base", required=True, help="剪好、未烧字幕的母版 mp4")
    ap.add_argument("--seg", action="append", default=[], metavar="START=片段.mp4",
                    help="可重复；START 是成片秒数，和 render_cutaway_anim.py --start 一致")
    ap.add_argument("--out", required=True, help="输出 mp4（仍未烧字幕）")
    ap.add_argument("--crf", type=int, default=18, help="视频质量，默认 18（越小越清晰越大）")
    ap.add_argument("--preset", default="medium", help="x264 preset，默认 medium")
    ap.add_argument("--dry", action="store_true", help="只打印命令")
    a = ap.parse_args()

    if not os.path.isfile(a.base):
        raise SystemExit(f"找不到母版：{a.base}")
    if not a.seg:
        raise SystemExit("至少给一个 --seg START=片段.mp4")
    segs = [parse_seg(s) for s in a.seg]
    segs.sort(key=lambda x: x[0])

    # 时长 + 重叠检查
    rows = []
    for st, path in segs:
        dur = probe_duration(path)
        rows.append((st, st + dur, dur, path))
    for (s1, e1, _, p1), (s2, e2, _, p2) in zip(rows, rows[1:]):
        if s2 < e1 - 0.05:
            raise SystemExit(f"两段重叠了：{os.path.basename(p1)} 到 {e1:.2f}s，"
                             f"{os.path.basename(p2)} 从 {s2:.2f}s 开始")

    cmd = [FFMPEG, "-y", "-hide_banner", "-loglevel", "warning", "-i", a.base]
    for _, _, _, path in rows:
        cmd += ["-i", path]
    fc = ["[0:v]setpts=PTS-STARTPTS[b]"]
    for i, (st, en, dur, path) in enumerate(rows, 1):
        fc.append(f"[{i}:v]setpts=PTS-STARTPTS+{st:.3f}/TB[v{i}]")
    prev = "b"
    for i, (st, en, dur, path) in enumerate(rows, 1):
        fc.append(f"[{prev}][v{i}]overlay=0:0:eof_action=pass:"
                  f"enable='gte(t,{st:.3f})*lt(t,{en:.3f})'[o{i}]")
        prev = f"o{i}"
    cmd += ["-filter_complex", ";".join(fc), "-map", f"[{prev}]", "-map", "0:a?",
            "-c:v", "libx264", "-preset", a.preset, "-crf", str(a.crf),
            "-pix_fmt", "yuv420p", "-c:a", "copy", "-movflags", "+faststart", a.out]

    print(f"母版：{a.base}")
    for st, en, dur, path in rows:
        print(f"  {st:7.2f} → {en:7.2f}  ({dur:.2f}s)  {os.path.basename(path)}")
    if a.dry:
        print("$ " + " ".join(f'"{x}"' if " " in x else x for x in cmd))
        return
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(cmd, check=True)
    print(f"写出：{a.out}（{len(rows)} 段动画已叠上；字幕还没烧，下一步跑 captions_cover.py）")


if __name__ == "__main__":
    main()
