"""按源视频真实帧时间（PTS）把帧对到固定的输出时间格上。

背景（2026-12-17 第69条 v3 排查）：
    手机拍的原片/A 版常常不是严格 CFR——中间掉帧后，平均帧率（如 29.28）会低于
    标称帧率（30）。旧逻辑用 `target = round(i/fps * 平均fps)` 按「帧号比例」取帧，
    等于把整段视频按平均帧率重排了一遍：前 78 秒每秒慢 2.4%，画面最多落后声音
    ~1.9 秒，到片尾又慢慢追平——听起来就是「口播缩窗之后音画有点延迟」。

这里改成：输出第 i 帧取「pts <= 输出时间」的最后一帧（播放器也是这么放的），
掉帧的地方就重复上一帧，画面和声音始终对齐。
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _env import FFPROBE  # noqa: E402


def probe_pts(path: str) -> list[float]:
    """用 ffprobe 读源视频每帧的显示时间（秒）。读不到就返回空列表，调用方退回老逻辑。"""
    cmd = [FFPROBE, "-v", "error", "-select_streams", "v:0",
           "-show_entries", "frame=pts_time", "-of", "csv=p=0", str(path)]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True)
    except OSError:
        return []
    if r.returncode != 0:
        return []
    out: list[float] = []
    for line in r.stdout.splitlines():
        line = line.strip().rstrip(",")
        if not line:
            continue
        try:
            out.append(float(line))
        except ValueError:
            pass
    return out


def iter_frames(cap, pts: list[float], start: float, fps: int, total: int, src_fps: float):
    """逐帧产出 (输出帧号 i, 帧图像)。

    - 有 PTS 表：输出第 i 帧（时间 = start + i/fps）取 pts <= 该时间的最后一帧。
    - 没 PTS 表：退回老的按平均帧率重采样（不推荐，但没有别的信息可用）。
    """
    if pts:
        idx, last = 0, None
        for i in range(total):
            t_abs = start + i / fps
            while idx < len(pts) and pts[idx] <= t_abs + 1e-4:
                ok, frame = cap.read()
                if not ok:
                    break
                last = frame
                idx += 1
            if last is None:
                # 输出时间落在源第一帧之前（少见）：先取一帧顶上
                ok, frame = cap.read()
                if not ok:
                    break
                last = frame
                idx += 1
            yield i, last
        return

    last, next_src = None, 0
    for i in range(total):
        target_src = int(round((i / fps) * src_fps))
        while next_src <= target_src:
            ok, frame = cap.read()
            if not ok:
                break
            last = frame
            next_src += 1
        if last is None:
            break
        yield i, last
