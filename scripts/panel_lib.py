# -*- coding: utf-8 -*-
"""panel_lib —— 填一份 JSON 就出的 940×760 缩窗面板（和 Day7 视频里同一套版式）。

为什么有这个：以前想做成 Day7 里那种「编号步骤逐条冒出来」「打红叉的清单」「三个胶囊」
「截图 + 一句黄标题」，每种都得手写一个 paint(t) 的 py 文件。现在写成 JSON 就行。

两种用法:
    # 1) 出静帧看版式（先看再渲）
    python scripts/panel_lib.py --config examples/panels_demo.json --id p1 --png out/p1.png --at 9
    # 2) 交给 render_cutaway_anim.py 当 scene 渲成缩窗段
    python scripts/render_cutaway_anim.py --input 原片.mp4 --scene scripts/panel_scene.py \
        --scene-config examples/panels_demo.json --scene-id p1 --start 22.05 --duration 8.5 \
        --title "今天放上 GitHub" --out p1.mp4

面板 940×760（2x 超采样）。右下角（x>=458 且 y>=600）是口播小窗，别往里放东西。
字段说明见 references/面板模板.md。
"""
from __future__ import annotations

import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _p in (os.path.join(ROOT, "pylibs"), os.path.join(ROOT, "vendor")):
    if os.path.isdir(_p) and _p not in sys.path:
        sys.path.insert(0, _p)

from PIL import Image, ImageDraw, ImageFont  # noqa: E402

W, H, S = 940, 760, 2          # 逻辑尺寸；绘图用 S 倍超采样，合成时自动缩回


def u(v):
    return int(round(v * S))


BG = (22, 25, 31)
LINE = (52, 58, 70)
ROW = (29, 33, 41)
WHITE = (246, 246, 244)
GRAY = (168, 172, 182)
DIM = (128, 133, 144)
YELLOW = (245, 233, 101)
GREEN_L = (150, 220, 180)
CYAN = (92, 200, 255)
RED = (255, 110, 100)

COLORS = {"BG": BG, "LINE": LINE, "ROW": ROW, "WHITE": WHITE, "GRAY": GRAY, "DIM": DIM,
          "YELLOW": YELLOW, "GREEN": GREEN_L, "GREEN_L": GREEN_L, "CYAN": CYAN, "RED": RED}


def col(v, default=WHITE):
    """颜色名（YELLOW/CYAN/...）或 #RRGGBB 或 [r,g,b] -> rgb。"""
    if v is None:
        return default
    if isinstance(v, (list, tuple)):
        return tuple(int(x) for x in v[:3])
    if isinstance(v, str):
        if v.startswith("#"):
            h = v.lstrip("#")
            return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))
        if v.upper() in COLORS:
            return COLORS[v.upper()]
    raise ValueError("不认识的颜色: %r（用 YELLOW/CYAN/RED/GREEN/WHITE/GRAY/DIM 或 #RRGGBB）" % (v,))


def mix(fg, a, bg=BG):
    a = max(0.0, min(1.0, a))
    return tuple(int(round(fg[i] * a + bg[i] * (1 - a))) for i in range(3))


def ease(x):
    x = max(0.0, min(1.0, x))
    return x * x * (3 - 2 * x)


# ---------------------------------------------------------------- 字体
def _first(paths, env_key=None):
    env = os.environ.get(env_key) if env_key else None
    if env and os.path.isfile(env):
        return env
    for p in paths:
        if p and os.path.isfile(p):
            return p
    return None


FONT_B = _first([
    os.path.join(ROOT, "assets", "DouyinSansBold.ttf"),
    os.path.join(ROOT, "..", "talking-video-data-anim", "assets", "DouyinSansBold.ttf"),
], "TVA_FONT_B")
FONT_R = _first([
    r"C:/Windows/Fonts/msyh.ttc", r"C:/Windows/Fonts/msyh.ttf", r"C:/Windows/Fonts/simhei.ttf",
    "/System/Library/Fonts/PingFang.ttc", "/System/Library/Fonts/STHeiti Medium.ttc",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/truetype/wqy/wqy-microhei.ttc",
], "TVA_FONT_R")


# ---------------------------------------------------------------- 画笔
class P:
    def __init__(self, border=True, bg=BG):
        self.bg = bg
        self.img = Image.new("RGB", (u(W), u(H)), bg)
        self.d = ImageDraw.Draw(self.img)
        if border:
            self.d.rounded_rectangle((u(2), u(2), u(W - 2), u(H - 2)), radius=u(32), outline=LINE, width=u(3))

    def fb(self, s):
        if not FONT_B:
            raise RuntimeError("缺 DouyinSansBold.ttf：放回本包 assets/ 或设环境变量 TVA_FONT_B")
        return ImageFont.truetype(FONT_B, u(s))

    def fr(self, s):
        if not FONT_R:
            raise RuntimeError("缺正文字体（微软雅黑/苹方）：设环境变量 TVA_FONT_R 指向一个 .ttf/.ttc")
        return ImageFont.truetype(FONT_R, u(s))

    def text(self, x, y, s, f, fill, anchor="la"):
        self.d.text((u(x), u(y)), s, font=f, fill=fill, anchor=anchor)

    def tw(self, s, f):
        return self.d.textlength(s, font=f) / S

    def rrect(self, box, r, fill=None, outline=None, width=1):
        self.d.rounded_rectangle(tuple(u(v) for v in box), radius=u(r), fill=fill, outline=outline, width=u(width))

    def line(self, a, b, fill, width=1):
        self.d.line((u(a[0]), u(a[1]), u(b[0]), u(b[1])), fill=fill, width=u(width))

    def shot(self, path, x, y, w, border=(86, 92, 104)):
        im = Image.open(path).convert("RGB")
        h = int(round(im.height * w / im.width))
        im = im.resize((u(w), u(h)), Image.Resampling.LANCZOS)
        self.img.paste(im, (u(x), u(y)))
        if border:
            self.d.rounded_rectangle((u(x - 2), u(y - 2), u(x + w + 2), u(y + h + 2)), radius=u(10), outline=border, width=u(2))
        return h

    def out(self):
        return self.img


# ---------------------------------------------------------------- 小工具
def _head(p, cfg, tsize=36):
    if cfg.get("title"):
        p.text(W / 2, cfg.get("title_y", 34), cfg["title"], p.fb(int(cfg.get("title_size", tsize))),
               col(cfg.get("title_col"), WHITE), "mm")
    sub = cfg.get("subtitle") or cfg.get("sub")
    if sub:
        p.text(W / 2, cfg.get("sub_y", 74), sub, p.fr(21), DIM, "mm")


def _rows_dyn(rows, gap=1.2, t0=0.25):
    """动态行 -> [{rel,num,name,memo}]。行可以是 dict，也可以 [rel,num,name,memo] / [num,name,memo] / [name,memo]。"""
    out = []
    for i, r in enumerate(rows):
        if isinstance(r, dict):
            out.append({"rel": float(r.get("rel", t0 + i * gap)),
                        "num": str(r.get("num") or "%02d" % (i + 1)),
                        "name": r.get("name", ""), "memo": r.get("memo", "")})
        elif isinstance(r, (list, tuple)):
            if len(r) >= 4:
                out.append({"rel": float(r[0]), "num": str(r[1]), "name": r[2], "memo": r[3]})
            elif len(r) == 3:
                out.append({"rel": t0 + i * gap, "num": str(r[0]), "name": r[1], "memo": r[2]})
            elif len(r) == 2:
                out.append({"rel": t0 + i * gap, "num": "%02d" % (i + 1), "name": r[0], "memo": r[1]})
            else:
                raise ValueError("rows 每行要 dict 或 [num,name,memo]：%r" % (r,))
        else:
            raise ValueError("rows 每行要 dict 或 list：%r" % (r,))
    return out


def _rows_static(rows):
    out = []
    for i, r in enumerate(rows):
        if isinstance(r, dict):
            out.append((str(r.get("num") or "%02d" % (i + 1)), r.get("name", ""), r.get("memo", "")))
        elif isinstance(r, (list, tuple)) and len(r) >= 3:
            out.append((str(r[0]), r[1], r[2]))
        elif isinstance(r, (list, tuple)) and len(r) == 2:
            out.append(("%02d" % (i + 1), r[0], r[1]))
        else:
            raise ValueError("rows 每行要 [num,name,memo] 或 [name,memo]：%r" % (r,))
    return out


def _draw_box(p, spec, t):
    """黄框提示条（动态）：{"rel":16.9,"text":"...","y":430}"""
    if not spec or not spec.get("text"):
        return
    a = ease((t - float(spec.get("rel", 0))) / 0.3)
    if a <= 0:
        return
    y = int(spec.get("y", 430))
    hh = int(spec.get("h", 82))
    c = col(spec.get("col"), YELLOW)
    fill = col(spec.get("fill"), (38, 42, 34))
    dy = (1 - a) * 12
    p.rrect((44, y + dy, W - 44, y + hh + dy), 20, fill=mix(fill, a, BG), outline=mix(c, a, BG), width=2)
    p.text(W / 2, y + hh / 2 + dy, spec["text"], p.fb(int(spec.get("size", 38))), mix(c, a, BG), "mm")


def _draw_line(p, spec, t):
    """一句大字（动态）：{"rel":6.4,"text":"...","y":600}"""
    if not spec or not spec.get("text"):
        return
    a = ease((t - float(spec.get("rel", 0))) / 0.3)
    if a <= 0:
        return
    c = col(spec.get("col"), GRAY)
    p.text(spec.get("x", 44), spec.get("y", 600), spec["text"], p.fb(int(spec.get("size", 36))), mix(c, a, BG))


def _timed(spec):
    return bool(spec and spec.get("text") and float(spec.get("rel", 0)) > 0)


# ---------------------------------------------------------------- steps：编号步骤逐条出
def _build_steps(cfg, base):
    rows = _rows_dyn(cfg["rows"], gap=float(cfg.get("gap_t", 1.2)), t0=float(cfg.get("t0", 0.25)))
    n = len(rows)
    top = int(cfg.get("top", 112))
    bottom = int(cfg.get("bottom", 600))
    rh = int(cfg.get("row_h", min(128, max(64, (bottom - top) // max(1, n)))))
    big = rh >= 112
    num_size = int(cfg.get("num_size", 38 if big else 34))
    name_size = int(cfg.get("name_size", 40 if big else 36))
    memo_size = int(cfg.get("memo_size", 25 if big else 23))
    x_num = int(cfg.get("x_num", 46))
    x_txt = int(cfg.get("x_txt", 124))
    note = cfg.get("note") or {}

    def paint(t):
        p = P()
        _head(p, cfg)
        for i, r in enumerate(rows):
            a = ease((t - r["rel"]) / 0.28)
            if a <= 0:
                continue
            y0 = top + i * rh
            dy = (1 - a) * 14
            p.text(x_num, y0 + rh * 0.24 + dy, r["num"], p.fb(num_size), mix(YELLOW, a, BG), "lm")
            p.text(x_txt, y0 + 2 + dy, r["name"], p.fb(name_size), mix(WHITE, a, BG))
            if r["memo"]:
                p.text(x_txt, y0 + rh * 0.46 + dy, r["memo"], p.fr(memo_size), mix(GRAY, a, BG))
            if i < n - 1:
                p.line((44, y0 + rh - 12), (W - 44, y0 + rh - 12), mix(LINE, a, BG), 2)
        if note.get("text"):
            a = ease((t - float(note.get("rel", 0))) / 0.3)
            if a > 0:
                p.text(44, note.get("y", 600), note["text"], p.fr(int(note.get("size", 26))),
                       mix(col(note.get("col"), GRAY), a, BG))
        _draw_box(p, cfg.get("box"), t)
        return p.out()

    t_end = float(cfg.get("t_end") or (max([r["rel"] for r in rows] + [float(note.get("rel", 0))]) + 2.0))
    return paint, t_end


# ---------------------------------------------------------------- list：静态清单（可带动态尾注/黄框）
def _build_list(cfg, base):
    rows = _rows_static(cfg["rows"])
    n = len(rows)
    marks = cfg.get("marks", "num")            # num | x | none
    top = int(cfg.get("top", 112))
    bottom = int(cfg.get("bottom", 600))
    rh = int(cfg.get("row_h", min(96, max(56, (bottom - top) // max(1, n)))))
    name_size = int(cfg.get("name_size", 34))
    memo_size = int(cfg.get("memo_size", 22))
    hi = cfg.get("highlight")
    if hi == "last":
        hi = n - 1
    hi = int(hi) if hi is not None else None
    x_txt = int(cfg.get("x_txt", 118 if marks == "num" else (92 if marks == "x" else 46)))
    line_spec = cfg.get("line")
    box_spec = cfg.get("box")
    dynamic = _timed(line_spec) or _timed(box_spec)

    def draw_base(p):
        _head(p, cfg)
        for i, (num, name, memo) in enumerate(rows):
            y0 = top + i * rh
            on = (hi == i)
            if marks == "num":
                p.text(46, y0 + rh * 0.28, num, p.fb(32), YELLOW if on else GRAY, "lm")
            elif marks == "x":
                cx, cy, rr = 56, y0 + rh * 0.3, 11
                p.line((cx - rr, cy - rr), (cx + rr, cy + rr), RED, 5)
                p.line((cx - rr, cy + rr), (cx + rr, cy - rr), RED, 5)
            if on:
                p.rrect((44, y0 - 4, W - 44, y0 + rh - 10), 14, fill=(38, 42, 34), outline=YELLOW, width=2)
            p.text(x_txt, y0 + 2, name, p.fb(name_size), YELLOW if on else WHITE)
            if memo:
                p.text(x_txt, y0 + rh * 0.48, memo, p.fr(memo_size), WHITE if on else GRAY)
            if i < n - 1 and not on:
                p.line((44, y0 + rh - 8), (W - 44, y0 + rh - 8), LINE, 1)
        return p

    if not dynamic:
        cache = {}

        def paint(t):
            if "img" not in cache:
                p = draw_base(P())
                if line_spec and line_spec.get("text"):
                    c = col(line_spec.get("col"), YELLOW)
                    p.text(line_spec.get("x", 46), line_spec.get("y", 508), line_spec["text"],
                           p.fb(int(line_spec.get("size", 36))), c)
                if box_spec and box_spec.get("text"):
                    _draw_box(p, box_spec, 0.0)
                cache["img"] = p.out()
            return cache["img"]

        return paint, float(cfg.get("t_end") or 1.0)

    def paint(t):
        p = draw_base(P())
        _draw_line(p, line_spec, t)
        _draw_box(p, box_spec, t)
        return p.out()

    rels = [float((s or {}).get("rel", 0)) for s in (line_spec, box_spec)]
    return paint, float(cfg.get("t_end") or (max(rels) + 2.0))


# ---------------------------------------------------------------- pills：几个胶囊依次出
def _build_pills(cfg, base):
    intro = cfg.get("intro") or []          # [{"rel":0.3,"text":"...","size":40,"col":"WHITE","y":146}]
    chips = cfg.get("chips") or []          # [{"rel":13.6,"text":"去发掘","col":"GREEN","fill":"#1A342C"}]
    chip_y = int(cfg.get("chip_y", 320))
    chip_h = int(cfg.get("chip_h", 96))
    chip_size = int(cfg.get("chip_size", 40))
    gap = int(cfg.get("chip_gap", 18))
    x0 = int(cfg.get("x0", 44))
    # 宽度：给了就按给的，没给按文字宽度量
    probe = P(border=False)
    widths = []
    for c in chips:
        if c.get("w"):
            widths.append(int(c["w"]))
        else:
            widths.append(int(round(probe.tw(c.get("text", ""), probe.fb(chip_size)) + 84)))
    xs = []
    cur = x0
    for w in widths:
        xs.append(cur)
        cur += w + gap
    foot = cfg.get("note") or {}

    def paint(t):
        p = P()
        _head(p, cfg)
        for it in intro:
            a = ease((t - float(it.get("rel", 0))) / 0.3)
            if a <= 0:
                continue
            p.text(it.get("x", W / 2), it.get("y", 146), it["text"], p.fb(int(it.get("size", 40))),
                   mix(col(it.get("col"), WHITE), a, BG), it.get("anchor", "mm"))
        for i, c in enumerate(chips):
            a = ease((t - float(c.get("rel", 0.25 + i * 1.2))) / 0.3)
            if a <= 0:
                continue
            x, w = xs[i], widths[i]
            dy = (1 - a) * 14
            cc = col(c.get("col"), YELLOW)
            fill = col(c.get("fill"), (50, 48, 30))
            p.rrect((x, chip_y + dy, x + w, chip_y + chip_h + dy), chip_h // 2,
                    fill=mix(fill, a, BG), outline=mix(cc, a, BG), width=3)
            p.text(x + w / 2, chip_y + chip_h / 2 + dy, c.get("text", ""), p.fb(chip_size), mix(cc, a, BG), "mm")
        if foot.get("text"):
            a = ease((t - float(foot.get("rel", 0))) / 0.3)
            if a > 0:
                p.text(foot.get("x", 48), foot.get("y", 650), foot["text"], p.fr(int(foot.get("size", 24))),
                       mix(col(foot.get("col"), GRAY), a, BG))
        return p.out()

    rels = [float(c.get("rel", 0.25 + i * 1.2)) for i, c in enumerate(chips)]
    rels += [float(it.get("rel", 0)) for it in intro] + [float(foot.get("rel", 0))]
    return paint, float(cfg.get("t_end") or (max(rels + [0.0]) + 1.6))


# ---------------------------------------------------------------- image：截图 + 标题/说明
def _build_image(cfg, base):
    path = cfg.get("image")
    if not path:
        raise ValueError("image 面板要写 image（图片路径，相对 json 所在目录）")
    if not os.path.isabs(path):
        path = os.path.normpath(os.path.join(base, path))
    if not os.path.isfile(path):
        raise ValueError("找不到图片: %s" % path)
    cap = cfg.get("caption") or {}
    lines = cfg.get("lines") or []
    foot = cfg.get("note") or {}
    cache = {}

    def paint(t):
        if "img" not in cache:
            p = P()
            _head(p, cfg)
            p.shot(path, cfg.get("img_x", 30), cfg.get("img_y", 12), cfg.get("img_w", 880),
                   border=cfg.get("border", True))
            if cap.get("text"):
                p.text(cap.get("x", 44), cap.get("y", 520), cap["text"], p.fb(int(cap.get("size", 38))),
                       col(cap.get("col"), YELLOW))
            for ln in lines:
                p.text(ln.get("x", 44), ln.get("y", 500), ln["text"], p.fb(int(ln.get("size", 34))),
                       col(ln.get("col"), WHITE))
            if foot.get("text"):
                p.text(foot.get("x", 44), foot.get("y", 650), foot["text"], p.fr(int(foot.get("size", 22))),
                       col(foot.get("col"), DIM))
            cache["img"] = p.out()
        return cache["img"]

    return paint, float(cfg.get("t_end") or 1.0)


# ---------------------------------------------------------------- stat：大数字
def _build_stat(cfg, base):
    val = str(cfg.get("value", ""))
    note = cfg.get("note") or {}
    cache = {}

    def paint(t):
        if "img" not in cache:
            p = P()
            _head(p, cfg)
            p.text(W / 2, cfg.get("value_y", 320), val, p.fb(int(cfg.get("value_size", 150))),
                   col(cfg.get("value_col"), YELLOW), "mm")
            if note.get("text"):
                p.text(W / 2, note.get("y", 470), note["text"], p.fr(int(note.get("size", 30))),
                       col(note.get("col"), WHITE), "mm")
            cache["img"] = p.out()
        return cache["img"]

    return paint, float(cfg.get("t_end") or 1.0)


BUILDERS = {"steps": _build_steps, "list": _build_list, "pills": _build_pills,
            "image": _build_image, "stat": _build_stat}


# ---------------------------------------------------------------- 对外
def load_config(path):
    with open(path, encoding="utf-8") as f:
        cfg = json.load(f)
    if isinstance(cfg, list):
        cfg = {"panels": cfg}
    if "panels" not in cfg:
        cfg = {"panels": [cfg]}          # 单个面板也能直接写成一个 json
    return cfg


def find_panel(cfg, pid):
    panels = cfg.get("panels") or []
    for p in panels:
        if str(p.get("id")) == str(pid):
            return p
    raise SystemExit("配置里没有 id=%r 的面板（有：%s）" % (pid, ", ".join(str(p.get("id")) for p in panels)))


def build_panel(pcfg, base_dir="."):
    typ = pcfg.get("type")
    if typ not in BUILDERS:
        raise SystemExit("不认识的 type: %r（可用：%s）" % (typ, " / ".join(BUILDERS)))
    return BUILDERS[typ](pcfg, base_dir)


def build_scene(config_path, panel_id):
    """给 panel_scene.py 用：返回 {id,type,t_end,paint}。"""
    cfg = load_config(config_path)
    pcfg = find_panel(cfg, panel_id)
    paint, t_end = build_panel(pcfg, os.path.dirname(os.path.abspath(config_path)))
    return {"id": str(panel_id), "type": pcfg.get("type"), "t_end": t_end, "paint": paint, "cfg": pcfg}


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="panel_lib：面板 JSON → PNG 静帧（预览）/ 列清单")
    ap.add_argument("--config", required=True)
    ap.add_argument("--id", default=None, help="面板 id；不给就列出全部")
    ap.add_argument("--png", default=None, help="输出 PNG 路径（或目录）")
    ap.add_argument("--at", type=float, default=None, help="取第几秒的画面；默认取末尾（全部内容都已出现）")
    a = ap.parse_args()
    cfg = load_config(a.config)
    base = os.path.dirname(os.path.abspath(a.config))
    if not a.id:
        for pc in cfg["panels"]:
            _, te = build_panel(pc, base)
            print("%-6s %-6s t_end=%.1fs  %s" % (pc.get("id"), pc.get("type"), te, pc.get("title", "")))
        sys.exit(0)
    sc = build_scene(a.config, a.id)
    t = a.at if a.at is not None else max(0.0, sc["t_end"] - 0.3)
    im = sc["paint"](t)
    if im.size != (W, H):
        im = im.resize((W, H), Image.Resampling.LANCZOS)
    out = a.png or ("%s.png" % a.id)
    if os.path.isdir(out) or out.endswith(("/", "\\")):
        os.makedirs(out, exist_ok=True)
        out = os.path.join(out, "%s.png" % a.id)
    else:
        os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    im.save(out)
    print("saved", out, im.size, "at t=%.2fs" % t)
