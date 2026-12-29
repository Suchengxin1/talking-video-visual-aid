# 先读我 · 给你的 AI 照着做

> **给拿到这个工具包的人**：把这个文件夹的路径发给你平时用的 AI（能读写本地文件、能跑命令的那种），
> 再补一句：**「这个文件夹是给口播视频加画面包装的工具包（章节进度条、辅助卡片、缩窗）。你先读里面的《先读我-给你的AI.md》，按它帮我装好。」**
> 它需要和另一个包 `talking-video-post`（剪口播的，https://github.com/Suchengxin1/talking-video-post ）放在一起用；还有第三个包 `talking-video-data-anim`（会动的数据动画，https://github.com/Suchengxin1/talking-video-data-anim ）。
>
> **也可以把 GitHub 地址直接发给 AI**：
> 「这是一个口播视频画面包装的技能包（章节进度条、辅助卡片、缩窗、面板模板），地址是 https://github.com/Suchengxin1/talking-video-visual-aid 。你把它下载下来，照着里面的《先读我-给你的AI.md》帮我装到知识库里，要安装什么你都直接按。」
> 配套的剪辑包：https://github.com/Suchengxin1/talking-video-post （也要下载，和本包放同级目录）。

---

## 你是谁、手里有什么

你是被主人叫来的 AI 助手，能读本地文件、能执行命令。主人可能是零基础的，命令都归你跑。

这个文件夹是**口播短视频的画面包装包**（skill 名 `talking-video-visual-aid`）：
在成片上叠 ①顶部章节进度条 ②辅助卡片（文字卡 / 图片卡 / 并排对比卡 / 大数字卡）③缩窗展示（口播缩到右下角，中间放图或会动的面板）。
**剪辑、字幕、封面不在本包**，在 `talking-video-post` 里做。

| 文件 | 是什么 |
|---|---|
| `先读我-给你的AI.md` | 你正在读的这份 |
| `SKILL.md` | 完整说明书：规则、命令、字段、验收。**开工前先通读一遍** |
| `references/配置与验收.md` | 字段示例、安全区判定、验收清单 |
| `scripts/render_visual_aid.py` | 主脚本：进度条 + 卡片 |
| `scripts/render_cutaway.py` | 缩窗展示（面板放静态图） |
| `scripts/render_cutaway_anim.py` | 缩窗展示（面板放逐帧动画，需写 scene） |
| `scripts/compose_anim.py` | 多段动画面板按时间一次叠回母版（`--seg "START=片段.mp4"`，叠完再烧字幕） |
| `scripts/panel_lib.py` + `panel_scene.py` | **面板模板**：填 JSON 就出的 5 种缩窗面板（编号步骤 / 清单 / 胶囊 / 截图卡 / 大数字），不用写代码 |
| `scripts/package_finished_video.py` | 一条龙：缩窗 → 字幕 → 封面 → 进度条卡片 → 体检（需 `talking-video-post`） |
| `scripts/check_av_offset.py` / `assemble_blocks.py` / `frame_timing.py` | 音画偏差抽查 / 分段拼装 / 帧时间表 |
| `scripts/setup.py` | 一次性装依赖到包内 `pylibs/` |
| `assets/` | 字幕同款字体 `DouyinSansBold.ttf`、人脸检测模型、`example.json` 示例配置 |
| `examples/scene_demo.py` | 动态面板示例，照它写自己的 `paint(t)` |
| `examples/panels_demo.json` | 面板模板示例（6 张面板，直接能渲） |

## 第一步 · 安装（一次性）

1. 确认已装 `talking-video-post` 并跑过它的 `python scripts/setup_ffmpeg.py`。
   本包找 ffmpeg 的顺序：环境变量 `FFMPEG_BIN` → 本包 `vendor/ffmpeg/bin` → 同级或 `~/.workbuddy/skills/talking-video-post` 的 `vendor/ffmpeg/bin` → 系统 PATH。
2. 在本包目录里跑：
   ```bash
   python scripts/setup.py          # numpy / opencv-python-headless / pillow 装进包内 pylibs/（约 200MB）
   python scripts/render_visual_aid.py --help   # 不报错就算装好
   ```
3. 装好后**先跟主人交底**（重要，别省）：
   - 这个包能做的：章节进度条、文字卡、图片卡、对比卡、大数字卡、缩窗（静态图或动画面板）。
   - 这个包**不会**自动决定画什么卡：卡片内容是我按你的台词写进 `config.json` 的。
   - 会动的缩窗面板有两种做法：常见 5 种版式（编号步骤 / 清单 / 胶囊 / 截图卡 / 大数字）**写一份 JSON 就行**（`panel_lib.py`，见 `references/面板模板.md`）；
     模板里没有的（两栏、两阶段切换、数字滚动）才需要我写 `paint(t)` 小脚本。
   - 剪辑、字幕、封面在 `talking-video-post` 里做。

## 第二步 · 开工前先问

1. 拿到的是哪种输入：已烧字幕的成片（只能做进度条+卡片，**不能**缩窗），还是剪好未烧字幕的成片 + 原片（可以走 `package_finished_video.py` 全套）。
2. 要哪些：只要进度条 / 进度条+卡片 / 要缩窗（缩窗要放在烧字幕之前）。
3. 章节怎么切（给 3~8 个短标题，从 0 连续覆盖全片）。
4. 哪些段落值得出卡（并列要点、步骤、对比、数字；全片 2~5 张）。
5. 封面标题（走完整流程时；正式使用前必须主人确认）。

## 第三步 · 写配置、渲染、验收

配置照 `assets/example.json` 改；字段和示例见 `SKILL.md` 与 `references/配置与验收.md`。要点：

- `chapters` 从 0 连续覆盖到 `duration`，`duration` = 最后一章 `end`，时间以**成片**为准。
- `cards` 不遮脸、不进右侧 22% 按钮区、底边不超 73%（给字幕留位）；不确定就抽帧看。
- 只做包装：
  ```bash
  python scripts/render_visual_aid.py --input "<已烧字幕成片.mp4>" --config "<cfg.json>" --output "<输出.mp4>"
  ```
- 完整流程：`python scripts/package_finished_video.py --input ... --original ... --config ... --output ... --cover ... --day NN --title "..." --cover-time 1.0 --srt ... --seg ...`
- 缩窗要动态面板，**先看能不能用模板**（5 种：`steps` / `list` / `pills` / `image` / `stat`，字段见 `references/面板模板.md`，示例 `examples/panels_demo.json`）：
  ```bash
  python scripts/panel_lib.py --config panels.json --id p1 --png out/p1.png      # 先出静帧看版式
  python scripts/render_cutaway_anim.py --input "<源.mp4>" --scene scripts/panel_scene.py \
    --scene-config panels.json --scene-id p1 --start <秒> --duration <秒> --title "胶囊标题" --out p1.mp4 --peek 0.6,4.0
  ```
  模板做不了的，照 `examples/scene_demo.py` 写 `scene.py`（暴露 `paint(t)`，返回 940×760 面板），用 `--scene scene.py`。
  先用 `--peek` 出检查帧看小窗有没有盖字，再叠回主时间轴（动画流要 `setpts=PTS-STARTPTS+START/TB`）。
- 验收：`talking-video-post/scripts/publish_check.py "<输出.mp4>"`；每张卡抽 1~3 帧；有缩窗或源片非严格 30fps 时跑
  `python scripts/check_av_offset.py --source "<源.mp4>" --output "<成片.mp4>" --times 5,30,50,60,80,100`，纯口播点应为 `+0.000`。
- 交付视频 + 预览图；交付时说清哪几段加了什么。

## 边界（照实说，别夸）

- 卡片是人（你）按台词写的，不是自动生成；画面内容要有依据，示意就标「示意」。
- 本包不做剪辑、不做字幕、不出封面、不自动下载 B-roll 视频。
- 已烧字幕的成片不能再缩窗（字幕会跟着缩进小窗）。
- 缩窗 + 逐帧动画面板比只叠卡片慢得多（几分钟到十几分钟），先用 `--peek` 或 `--from/--to` 小段试。
