# -*- coding: utf-8 -*-
"""panel_scene —— 把 panel_lib 的 JSON 面板当 scene 交给 render_cutaway_anim.py。

不用改这里，面板内容全在 json 里：
    python scripts/render_cutaway_anim.py --input 原片.mp4 --scene scripts/panel_scene.py \
        --scene-config examples/panels_demo.json --scene-id p1 \
        --start 22.05 --duration 8.5 --title "今天放上 GitHub" --out p1.mp4

（render_cutaway_anim.py 会把 --scene-config / --scene-id 写进环境变量
 TVA_PANEL_CONFIG / TVA_PANEL_ID，这里读出来交给 panel_lib。）
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import panel_lib  # noqa: E402

_cfg = os.environ.get("TVA_PANEL_CONFIG")
_id = os.environ.get("TVA_PANEL_ID")
if not _cfg:
    raise SystemExit("缺面板配置：给 render_cutaway_anim.py 传 --scene-config <panels.json> --scene-id <面板id>")
if not _id:
    raise SystemExit("缺面板 id：给 render_cutaway_anim.py 传 --scene-id <面板id>")

_sc = panel_lib.build_scene(_cfg, _id)
T_END = _sc["t_end"]
FPS = 30
paint = _sc["paint"]
