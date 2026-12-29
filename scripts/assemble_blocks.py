# -*- coding: utf-8 -*-
r"""分段渲染后的拼装：视频轨流拷贝拼接 + 整片音频重做 loudnorm + 合流。

背景：render_visual_aid.py 加了 --from/--to 之后，可以只重渲染改动的时间段。
各段单独渲染时各自做过 loudnorm，直接拼会在接缝处响度不齐、AAC 补帧还会插进 ~20ms 静音。
所以拼装时：视频用流拷贝拼（各段必须同分辨率/帧率/编码参数），音频丢掉，从母版整条重做一遍。

    python assemble_blocks.py --source "<母版.mp4>" --blocks "A.mp4;B.mp4" --out "<成片.mp4>"

- 段边界按帧网格对齐（建议取章节边界或整秒），例：83.5 → 段 A [0, 83.5]，段 B [83.5, 片尾]。
- 母版 = 包装前那条已经剪好、烧好字幕的整片（即 render_visual_aid 的 --input）。
- 注意：配置里开了卡片提示音（motion.sfx）时，音效是混在段音频里的，这里换整条音频会把音效丢掉；
  目前口播流水线不开 sfx，若开了就别用这个脚本，或改回整片渲染。
"""
import argparse
import os
import subprocess
import sys
import tempfile

from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _env import FFMPEG as FF, FFPROBE as FP  # noqa: E402


def run(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode != 0:
        print(r.stderr[-2000:])
        raise SystemExit(f"命令失败：{' '.join(cmd[:6])} …")
    return r.stdout


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", required=True, help="包装前的整片母版（拿它的音频）")
    ap.add_argument("--blocks", required=True, help="分段产物，分号隔开，按时间顺序")
    ap.add_argument("--out", required=True)
    ap.add_argument("--loudnorm", default="I=-16:TP=-1.5:LRA=11")
    a = ap.parse_args()

    blocks = [b.strip() for b in a.blocks.split(";") if b.strip()]
    for b in blocks:
        if not os.path.isfile(b):
            raise SystemExit(f"找不到分段文件：{b}")
    out = os.path.abspath(a.out)
    tmp = tempfile.mkdtemp(prefix="assemble_blocks_")
    try:
        lst = os.path.join(tmp, "blocks.txt")
        with open(lst, "w", encoding="utf-8") as f:
            for b in blocks:
                f.write("file '" + os.path.abspath(b).replace("\\", "/") + "'\n")
        video = os.path.join(tmp, "video.mp4")
        run([FF, "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", lst,
             "-map", "0:v:0", "-c:v", "copy", "-an", video])
        audio = os.path.join(tmp, "audio.m4a")
        run([FF, "-y", "-v", "error", "-i", a.source, "-vn", "-af", "loudnorm=" + a.loudnorm,
             "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2", "-movflags", "+faststart", audio])
        run([FF, "-y", "-v", "error", "-i", video, "-i", audio, "-map", "0:v:0", "-map", "1:a:0",
             "-c", "copy", "-shortest", "-movflags", "+faststart", out])
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    info = run([FP, "-v", "error", "-show_entries", "format=duration,size:stream=codec_type,nb_frames",
                "-of", "compact", out])
    print("拼装完成：", out)
    print(info.strip())
    print("下一步：publish_check.py 检查 + measure_audio.py 看响度（应和整片渲染一致，约 -15.9 LUFS）。")


if __name__ == "__main__":
    sys.exit(main())
