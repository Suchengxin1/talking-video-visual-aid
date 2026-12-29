# talking-video-visual-aid · 口播画面包装

**v1.3 公开版 · Windows · 全程本地跑，不联网 · 不花一分钱**

> **第一次用？** 先看 [《先读我-给你的AI.md》](./先读我-给你的AI.md)：把这个文件夹的路径丢给你的 AI 助手，让它照着装、照着跑。
> 配套包：[`talking-video-post`](https://github.com/Suchengxin1/talking-video-post)（剪停顿 / 变速 / 降噪 / 字幕 / 封面）和 [`talking-video-data-anim`](https://github.com/Suchengxin1/talking-video-data-anim)（会动的数据动画），三个包放同级目录。

---

## 它能干什么

| 你看到的 | 它怎么来的 |
|---|---|
| 顶部一条章节进度条，说到哪亮到哪 | `chapters` 写几章几段，脚本画结点和播放头（已完成黄、未完成灰） |
| 脸旁边弹出小卡片，几条要点跟着口播一条条冒出来 | `cards`：文字卡 / 图片卡 / 并排对比卡 / 大数字卡，可逐条出现 + 提示音 |
| 口播缩到右下角小窗，中间放一张截图或一个会动的面板 | `cutaways`（静态图）或 `render_cutaway_anim.py` + 一个 `paint(t)` 场景文件 |
| 会动的面板（编号逐条冒出 / 打叉清单 / 胶囊 / 截图卡 / 大数字） | **写一份 JSON 就行**：`panel_lib.py` 面板模板，5 种版式，见 `references/面板模板.md` |
| 卡片不挡脸、不挡字幕、不压右侧按钮 | 每张卡采样人脸位置自动选位，安全区写死在脚本里 |

**不做**：剪辑、字幕、封面（在 `talking-video-post` 里）。

---

## 仓库里有什么

```
talking-video-visual-aid/
├─ 先读我-给你的AI.md        给 AI 助手看的上手说明（第一次先读这份）
├─ SKILL.md                  完整规则：字段、命令、安全区、音画同步、分段渲染
├─ README.md                 你正在看的这份
├─ LICENSE.md                授权说明
├─ CHANGELOG.md              版本记录
├─ scripts/                  渲染脚本（进度条/卡片、缩窗、动态面板、一条龙、体检）
├─ references/配置与验收.md   字段示例、安全区判定、验收清单
├─ assets/                   字体 DouyinSansBold.ttf、人脸检测模型、example.json
├─ examples/scene_demo.py    动态面板示例（照它写自己的 paint(t)）
├─ examples/panels_demo.json 面板模板示例（6 张面板，改字就能用）
```

## 环境要求

- Windows 10 / 11，Python 3.9 以上（建议 3.10+），命令行能跑 `python`
- 先装 `talking-video-post` 并跑过它的 `scripts/setup_ffmpeg.py`（ffmpeg 由它下载到它自己的 `vendor/`，本包会自动去找）
- `python scripts/setup.py` 把 numpy / opencv-python-headless / pillow 装进包内 `pylibs/`（约 200MB）

## 怎么拿到（GitHub）

- 推荐：`git clone https://github.com/Suchengxin1/talking-video-visual-aid.git`，以后更新在目录里 `git pull` 一次就是最新版（不用再等新 zip）
- 或在仓库页点 **Code → Download ZIP** 解压
- **最新版直链**（永远指向 main 最新，不用管版本号）：`https://github.com/Suchengxin1/talking-video-visual-aid/archive/refs/heads/main.zip`
  （浏览器下载或 `curl -L -o talking-video-visual-aid.zip` 都行；解压出来文件夹叫 `talking-video-visual-aid-main`，**改回 `talking-video-visual-aid`**）
- 或者直接把地址发给你的 AI：「这是口播视频画面包装的技能包，地址是 https://github.com/Suchengxin1/talking-video-visual-aid 。你把它下载下来，照着里面的《先读我-给你的AI.md》帮我装好。」配套的剪辑包是 https://github.com/Suchengxin1/talking-video-post ，一起下。

## 安装（两步，只做一次）

```bat
:: 在 talking-video-visual-aid 文件夹里
python scripts\setup.py
python scripts\render_visual_aid.py --help
```

装好后把它放进你的 AI 助手的 skills 目录（例如 WorkBuddy：`%USERPROFILE%\.workbuddy\skills\talking-video-visual-aid`），
或者直接把文件夹路径发给 AI。

## 用法（最快一条）

在工程目录里写一份配置 `cfg.json`（照 `assets/example.json` 改：章节、卡片、可选缩窗），然后：

```bat
:: 输入：已剪好、已烧字幕的成片
python scripts\render_visual_aid.py --input "成片.mp4" --config "cfg.json" --output "成片-包装.mp4"
```

要走完整流程（缩窗 → 字幕 → 封面 → 进度条卡片 → 体检）：

```bat
python scripts\package_finished_video.py --input "剪好未烧字幕.mp4" --original "原片.mp4" ^
  --config "cfg.json" --output "最终.mp4" --cover "封面.jpg" ^
  --day 78 --title "封面标题" --cover-time 1.0 --srt "转写.srt" --seg "断句稿.txt"
```

会动的面板 · 填 JSON 就出（最常用，5 种版式）：

```bat
python scripts\panel_lib.py --config panels.json --id p1 --png out\p1.png
python scripts\render_cutaway_anim.py --input "原片.mp4" --scene scripts\panel_scene.py ^
  --scene-config panels.json --scene-id p1 --start 22 --duration 8 --title "面板标题" --out p1.mp4
```

会动的面板 · 模板做不了的才写代码（缩窗里放逐帧动画）：

```bat
python scripts\render_cutaway_anim.py --input "原片.mp4" --scene examples\scene_demo.py ^
  --start 10 --duration 12 --title "面板标题" --out "段.mp4" --peek 0.5,4.0,9.0
```

## 多段动画面板：叠回时间轴（`compose_anim.py`）

动画面板是**整帧**视频（口播缩进右下小窗），直接盖在母版上会把底部字幕一起盖掉。顺序必须是：

```bat
:: 1) 渲每一段缩窗动画面板（--start 是成片时间，记下来）
python scripts\render_cutaway_anim.py --input "原片.mp4" --scene scripts\panel_scene.py ^
  --scene-config panels.json --scene-id p1 --start 22.05 --duration 8.5 --title "面板标题" --out out\p1.mp4

:: 2) 所有段一次叠回母版（未烧字幕的 A 版）；每段结束 = START + 片段时长
python scripts\compose_anim.py --base "A版.mp4" ^
  --seg "22.05=out\p1.mp4" --seg "31.20=out\p2.mp4" --out "叠好-未烧字幕.mp4"

:: 3) 烧字幕（字幕压在缩窗画面之上）→ 最后烧进度条/卡片
python ..\talking-video-post\scripts\captions_cover.py "叠好-未烧字幕.mp4" --srt 转写.srt --seg 断句稿.txt --per-line --title "封面标题" --day 78
python scripts\render_visual_aid.py --input "叠好-未烧字幕-字幕版.mp4" --config cfg.json --output "成片.mp4"
```

- 片段要同尺寸同 fps（`render_cutaway_anim.py` 的输出默认 1080×1920 / 30fps）；段与段不要重叠（脚本会查）。
- 音频直接拷母版那条，不重编码；片段是无声的。
- 静帧图片卡的 `cutaways` 不用这个脚本，走 `render_cutaway.py` / `package_finished_video.py` 即可。

## 三条最容易踩的坑

- **缩窗必须在烧字幕之前**：已烧字幕的成片再缩窗，字幕会跟着缩进小窗。
- **别按帧号重采样**：手机拍的原片常掉帧，脚本按每帧真实 pts 对齐；验收用 `check_av_offset.py`，纯口播点应为 +0.000 秒。
- **卡片内容要人（AI）写**：脚本不会自己看图说话；示意卡就标「示意」，别冒充真实数据。

## 版本

v1.3（公开版）· 2026-12-29 新增 `compose_anim.py`：多段动画面板一次叠回母版（叠完再烧字幕，字幕压在缩窗之上）
v1.2（公开版）· 2026-12-29 上 GitHub 公开；README/先读我 补仓库地址与配套包链接
v1.1（公开版）· 2026-12-29 加「面板模板」`panel_lib.py`：5 种缩窗面板（编号步骤 / 清单 / 胶囊 / 截图卡 / 大数字）填 JSON 就出，`render_cutaway_anim.py` 新增 `--scene-config / --scene-id`
v1.0（公开版）· 2026-12-29 首次公开：章节进度条 / 辅助卡片（text·image·compare·stat）/ 缩窗（静态图 + 动态面板）/ 音画同步 / 分段渲染

更多说明见 `LICENSE.md` 与 `CHANGELOG.md`。照着做卡住了，欢迎在仓库提 Issue。
