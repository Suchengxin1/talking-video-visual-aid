from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _find_post() -> Path:
    """找配套的 talking-video-post：环境变量 → 同级目录 → 默认 skills 目录。"""
    cands = []
    env = os.environ.get("TALKING_VIDEO_POST")
    if env:
        cands.append(Path(env))
    cands.append(ROOT.parent / "talking-video-post")
    cands.append(Path.home() / ".workbuddy" / "skills" / "talking-video-post")
    for c in cands:
        if (c / "scripts" / "captions_cover.py").is_file():
            return c
    raise SystemExit("找不到 talking-video-post：把它放在本文件夹同级，或设环境变量 TALKING_VIDEO_POST 指向它")


POST = _find_post()


def resolve_seg(explicit: str, video: Path) -> str:
    if explicit:
        return str(Path(explicit).resolve())
    for name in (video.stem + "-断句稿.txt", video.stem + "_断句稿.txt", video.stem + ".断句.txt"):
        candidate = video.parent / name
        if candidate.is_file():
            return str(candidate.resolve())
    return ""


def resolve_srt(explicit: str, video: Path) -> str:
    if explicit:
        return str(Path(explicit).resolve())
    candidate = video.with_suffix(".srt")
    return str(candidate.resolve()) if candidate.is_file() else ""


def main() -> None:
    p = argparse.ArgumentParser(description="A-cut input -> optional cutaway -> captions -> cover -> chapter cards")
    p.add_argument("--input", required=True, help="已剪好的 A 保守版（未烧字幕）")
    p.add_argument("--original", required=True, help="未剪辑原片，只用于从前5秒挑封面")
    p.add_argument("--config", required=True, help="章节、辅助卡、可选 cutaways 的 JSON，时间基于 A 保守版")
    p.add_argument("--output", required=True, help="最终视觉包装成片")
    p.add_argument("--cover", required=True, help="封面 JPG 输出路径")
    p.add_argument("--day", default="")
    p.add_argument("--title", required=True, help="封面标题，须用户确认")
    p.add_argument("--cover-time", type=float, default=1.0, help="原片第几秒，必须在前5秒内")
    p.add_argument("--srt", default="")
    p.add_argument("--seg", default="")
    p.add_argument("--dry", action="store_true")
    a = p.parse_args()
    if not 0 <= a.cover_time < 5:
        p.error("--cover-time 必须在原片前5秒内（0 <= t < 5）")
    for f in (a.input, a.original, a.config):
        if not Path(f).is_file():
            p.error(f"找不到文件：{f}")

    input_path = Path(a.input).resolve()
    stem = input_path.stem
    cfg = json.loads(Path(a.config).read_text(encoding="utf-8-sig"))
    has_cutaway = bool(cfg.get("cutaways"))
    seg = resolve_seg(a.seg, input_path)
    srt = resolve_srt(a.srt, input_path)
    if seg:
        print(f"断句稿：{seg}", flush=True)
    else:
        print("警告：未找到断句稿，本次字幕不会有关键词标黄", flush=True)

    tmpdir = Path(tempfile.gettempdir()) / "va_cutaway_preview" if a.dry else Path(tempfile.mkdtemp(prefix="va_cutaway_"))
    try:
        if has_cutaway:
            pre_caption = tmpdir / (stem + ".mp4")
            cut_cmd = [sys.executable, str(ROOT / "scripts" / "render_cutaway.py"),
                       "--input", str(input_path), "--config", str(Path(a.config).resolve()),
                       "--output", str(pre_caption)]
            caption_input = str(pre_caption)
            cap_outdir = str(tmpdir)
        else:
            cut_cmd = None
            caption_input = str(input_path)
            cap_outdir = None

        cap_cmd = [sys.executable, str(POST / "scripts" / "captions_cover.py"), caption_input,
                   "--cover-source", a.original, "--time", str(a.cover_time),
                   "--title", a.title, "--day", a.day, "--font-scale", "0.85"]
        if srt:
            cap_cmd += ["--srt", srt]
        if seg:
            cap_cmd += ["--seg", seg]
        if cap_outdir:
            cap_cmd += ["--outdir", cap_outdir]
        base_dir = tmpdir if has_cutaway else input_path.parent
        captioned = str(base_dir / (stem + "-字幕版.mp4"))
        default_cover = str(base_dir / (stem + "-封面.jpg"))
        visual_cmd = [sys.executable, str(ROOT / "scripts" / "render_visual_aid.py"),
                      "--input", captioned, "--config", str(Path(a.config).resolve()), "--output", a.output]
        check_cmd = [sys.executable, str(POST / "scripts" / "publish_check.py"), a.output]
        for cmd in ([cut_cmd] if cut_cmd else []) + [cap_cmd, visual_cmd, check_cmd]:
            print("$ " + " ".join(cmd), flush=True)
        if a.dry:
            return
        if cut_cmd:
            tmpdir.mkdir(parents=True, exist_ok=True)
            subprocess.run(cut_cmd, check=True)
            if not Path(caption_input).is_file():
                raise RuntimeError(f"缩窗合成未生成：{caption_input}")
        subprocess.run(cap_cmd, check=True)
        if not Path(captioned).is_file():
            raise RuntimeError(f"字幕成片未生成：{captioned}")
        subprocess.run(visual_cmd, check=True)
        Path(a.cover).parent.mkdir(parents=True, exist_ok=True)
        if Path(default_cover).resolve() != Path(a.cover).resolve():
            Path(default_cover).replace(a.cover)
        subprocess.run(check_cmd, check=True)
        print(f"视频：{a.output}")
        print(f"封面：{a.cover}")
    finally:
        if not a.dry and tmpdir.exists():
            shutil.rmtree(tmpdir, ignore_errors=True)


if __name__ == "__main__":
    main()
