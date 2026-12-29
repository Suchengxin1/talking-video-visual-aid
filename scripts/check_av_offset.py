"""量包装后的成片相对源视频有没有音画漂移（抽查工具）。

成片第 i 帧（时间 t = i/fps）在「没被卡片/进度条改动」的时间点上，应该等于源视频
「pts <= t 的最后一帧」。这里把成片帧和源帧都缩到 180x320 灰度，在 t±3s 的源帧里找最像的，
反推它属于源视频的哪个时间点；偏差 = 源时间 − t。正数=画面落后（声音先到）。

    python check_av_offset.py --source A版.mp4 --output 成片.mp4 --times 5,30,50,60,80,100

实现注意：**源视频不能 seek**（OpenCV 对 VFR H.264 的 POS_FRAMES 定位会偏，之前就因此
把偏差整体量少 1 秒）。这里成片和源都从头顺序解码一遍，靠 pts 表对号。
说话停顿/画面静止的时段各帧长得都差不多，匹配没区分度（margin 很小），这种点结论不可信。
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
for p in (HERE.parent / "pylibs", HERE.parent / "vendor"):
    if p.exists():
        sys.path.insert(0, str(p))

import cv2
import numpy as np

from frame_timing import probe_pts


def small(frame) -> np.ndarray:
    g = cv2.cvtColor(cv2.resize(frame, (180, 320), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2GRAY)
    return g.astype(np.float32)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", required=True)
    ap.add_argument("--output", required=True)
    ap.add_argument("--fps", type=int, default=30)
    ap.add_argument("--times", default="5,30,50,60,80,100")
    ap.add_argument("--window", type=float, default=3.0)
    a = ap.parse_args()
    times = [float(x) for x in a.times.split(",")]

    pts = probe_pts(a.source)
    if not pts:
        sys.exit("源视频读不到帧时间表")

    # 1) 顺序读成片，只留抽样时间点那几帧
    want = {int(round(t * a.fps)): t for t in times}
    outs = {}
    cap_o = cv2.VideoCapture(a.output)
    i = 0
    while True:
        ok, f = cap_o.read()
        if not ok:
            break
        if i in want:
            outs[want[i]] = small(f)
        i += 1
    cap_o.release()
    n_out = i

    # 2) 顺序读源视频，凡落在任一抽样点 t±window 内的帧都和对应成片帧比一次
    best = {t: (1e9, -1) for t in times}
    second = {t: 1e9 for t in times}
    cap_s = cv2.VideoCapture(a.source)
    j = 0
    while True:
        ok, f = cap_s.read()
        if not ok or j >= len(pts):
            break
        p = pts[j]
        for t in times:
            if t in outs and abs(p - t) <= a.window:
                mad = float(np.mean(np.abs(small(f) - outs[t])))
                if mad < best[t][0]:
                    second[t] = best[t][0]
                    best[t] = (mad, j)
                elif mad < second[t]:
                    second[t] = mad
        j += 1
    cap_s.release()

    print(f"源 {len(pts)} 帧（平均 {len(pts) / pts[-1]:.3f} fps），成片 {n_out} 帧")
    print(f"{'t':>7} {'源应取帧':>8} {'最像源时间':>10} {'偏差(秒)':>9} {'MAD':>6} {'区分度':>7}")
    worst = 0.0
    for t in times:
        if t not in outs:
            print(f"{t:7.1f} 成片里没有这一帧")
            continue
        mad, bj = best[t]
        if bj < 0:
            print(f"{t:7.1f} 源里没有 ±{a.window:.0f}s 的候选")
            continue
        expect_j = max(k for k, q in enumerate(pts) if q <= t + 1e-4)
        off = pts[bj] - t
        margin = second[t] - mad
        ok = margin > 0.4
        if ok:
            worst = max(worst, abs(off))
        print(f"{t:7.1f} {expect_j:8d} {pts[bj]:10.3f} {off:+9.3f} {mad:6.2f} {margin:7.2f}"
              + ("" if ok else "  (区分度低，仅参考)"))
    print(f"区分度足够的抽查点里最大绝对偏差：{worst:.3f} 秒")


if __name__ == "__main__":
    main()
