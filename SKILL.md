---
name: talking-video-visual-aid
description: 给口播短视频加「画面包装」：顶部章节文字进度条、按台词内容定制的辅助卡片（文字卡/图片卡/对比卡/大数字卡）、以及把口播缩到右下角小窗展示大图或动态面板（cutaways）。自动避让人脸、平台右侧按钮区和底部字幕区。用户说加章节进度条、加辅助画面、加示意卡片、按台词配图、加缩窗、做会动的面板时使用。
---

# 口播画面包装：章节进度条 + 辅助卡片 + 缩窗面板

本包是 `talking-video-post`（口播后期流水线：剪停顿/变速/降噪/字幕/封面）的**配套画面包**。
剪辑、字幕、封面在那边做；这里只负责**成片上的包装层**：章节进度条、辅助卡片、缩窗。

> **能做什么、不能做什么，装好后先跟主人交底**
> 能做：章节进度条、文字卡、图片卡、并排对比卡、大数字卡、缩窗展示（静态图或逐帧动画面板）。
> 不能做：写脚本自动决定每张卡画什么——卡片内容要**你**按台词写进配置（`config.json`）；会动的面板要**你**写一个 `paint(t)` 场景文件，或用面板模板 `panel_lib.py` 写一份 JSON（5 种现成版式：编号步骤 / 清单 / 胶囊 / 截图卡 / 大数字，见下）。包里带示例，照着改。
> 不做：剪辑、字幕、封面（在 `talking-video-post` 里）。

## 固定规则

- 章节条只用文字和进度条，不放缩略图。每章起止点画结点：已完成黄色、未完成灰色、白色播放头。
- **所有元素收进 x∈[160, 920]（1080 基准）**：抖音在长屏手机上会把 9:16 成片铺满高度，左右各裁约 97~130px。`render_visual_aid.py` 已把 `left_margin` 最低锁 0.148、进度条宽度锁 ≤0.70，章节标题过长会自动缩字。别再把 `left_margin` 写小。
- 卡片优先左上，其次顶部居中，再次左侧纵向候选；右侧 22% 禁放；卡片底边不超过画面 73%（底部留给字幕）。
- 每张卡片显示前采样人脸位置（YuNet），选整段最稳定的安全位置；检测不到人脸沿用上一位置，首张回退左上。**必须抽帧复核**，脸挡住就砍卡或缩短时间，别硬塞。
- 卡片必须依据台词内容制作，默认角标「辅助画面 · 示意」；不能把示意卡冒充真实截图、数据来源或他人原话。引用别人的画面要写清来源。
- 字幕优先级最高：卡片不进字幕带，不压平台按钮区。
- 一段口播通常 2~5 张卡，每张 2~4 秒；宁少勿多。

## 安装（一次性）

1. 先装配套的 `talking-video-post`，并在它目录里跑过 `python scripts/setup_ffmpeg.py`（本包找 ffmpeg 的顺序：`FFMPEG_BIN` → 本包 `vendor/ffmpeg/bin` → 同级或 `~/.workbuddy/skills/talking-video-post` 的 `vendor/ffmpeg/bin` → 系统 PATH）。
2. 在本包目录里跑 `python scripts/setup.py`：把 numpy / opencv-python-headless / pillow 装到包内 `pylibs/`（约 200MB，不污染系统环境）。
3. 验证：`python scripts/render_visual_aid.py --help` 不报错即可。

## 工作流

1. **拿到素材**：已剪好、已烧字幕的成片（或让 `package_finished_video.py` 一路做完）。用 `talking-video-post/scripts/check_media.py` 检查输入。
2. **读台词定结构**：按转写稿划章节（从 0 连续覆盖全片）和 2~5 张卡。时间以**成片**为准，不用原片时间。
3. **写配置**：复制 `assets/example.json` 到工程目录改。字段见下。`duration` 等于最后一章 `end`。
4. **渲染**（二选一）：
   - 只做包装（输入已烧字幕成片）：
     ```bash
     python scripts/render_visual_aid.py --input "<已烧字幕成片.mp4>" --config "<cfg.json>" --output "<输出.mp4>"
     ```
   - 完整流程（输入剪好但未烧字幕的成片 + 原片，自动出字幕→封面→包装→体检）：
     ```bash
     python scripts/package_finished_video.py --input "<剪好未烧字幕.mp4>" --original "<原始录屏.mp4>" \
       --config "<cfg.json>" --output "<最终.mp4>" --cover "<封面.jpg>" \
       --day "<NN>" --title "<用户确认过的封面标题>" --cover-time 1.0 --srt "<转写.srt>" --seg "<断句稿.txt>"
     ```
     封面标题正式使用前必须问用户。
5. **验收**：`talking-video-post/scripts/publish_check.py "<输出.mp4>"`；每张卡抽 1~3 帧看脸/字幕/按钮区；有 `cutaways` 或源片非严格 30fps 时跑 `check_av_offset.py`；章节结点在起点、切换点、结尾各看一眼。
6. **交付视频 + 预览图**，不要只交文档。

## 配置字段

- `width/height/fps/duration/start`：默认 1080×1920 / 30fps。
- `chapters`：`{start,end,title}`，必须从 0 连续覆盖到 `duration`；章节边界直接决定进度条结点，不必等分。
- `cards`：`{start,end,type,title,rows?}`，时间不要与 `cutaways` 重叠。
  - `type=text`：文字卡，默认 350×300，`rows` 是要点数组。
  - `type=image`：`image` 填图片路径（相对配置文件解析），等比缩放不裁切，适合截图/示意图/静帧。
  - `type=compare`：并排对比，`left`/`right` 各写 `{"image": "...", "label": "..."}`（或只写路径），默认 520×300，中间 VS 圆徽；`row_at` 给 2 个时间则先左后右。
  - `type=stat`：大数字卡，必填 `value`（如 `"94%"`），可选 `note` 一行小注释，默认 350×280，整张静态。
  - 可用 `size:[w,h]` 覆盖单卡尺寸；`tag` 可改角标文字。
- `motion`（可选，轻量动效）：`row_stagger` 相邻要点间隔秒；`lead` 卡片落稳后第一条出现（默认 0.30）；`sfx` 是否配提示音；`sfx_style`（`pop`/`tick`）；`sfx_gain`；`sfx_freq`。不写 `motion` 就是静态卡。
  - 单卡覆盖：`row_at`（逐条绝对时间，最准，条数=要点数且递增）、`stagger`（写 0 强制整张静态）、`sfx:false`、`lead`。
  - 每条要点 0.20s 淡入 + 上浮 14px；间隔不足 0.18s 会警告，这时减要点或拉长卡片。
- `safe_area`：`left_margin`（≥0.148）、`top_margin`、`right_safe_ratio`（0.78）、`bottom_safe_ratio`（0.73）、`candidate_rows`。
- `progress`：`y`（默认 0.875，字幕下方）、`width`（≤0.70）。
- `cutaways`（可选）：`{start,end,title,image?,pip_width,pip_x,pip_y}`，时间段内口播缩成右下角圆角小窗，背景虚化压暗，中央 940×760 内容卡，顶部黄色标题胶囊，进出 0.30/0.26s 缓动。默认 `pip_width=300, pip_x=528, pip_y=840`。内容卡右下角（本地 x>435、y>517）别放字，会被小窗盖住。`pip_crop_top`（0~0.45，建议 0.14~0.18）从画面顶部裁掉一段，去掉头顶的天花板。`panel_bg` 可换面板底色（默认浅 `#FCFCFA`，深色系用 `#16191F`）。
  - **`cutaways` 必须在烧字幕之前做**（`package_finished_video.py` 会自动先缩窗再烧字幕）；已烧字幕的成片不能再缩窗，否则字幕跟着缩进小窗。

### 会动的面板（`render_cutaway_anim.py`）

缩窗里放 PIL 逐帧动画：写一个 `scene.py`，暴露 `paint(t)`（t=相对本段起点秒），返回 940×760 的面板图（可 2x 超采样，脚本自动缩）。示例见 `examples/scene_demo.py`。

```bash
python scripts/render_cutaway_anim.py --input "<源视频.mp4>" --scene examples/scene_demo.py \
  --start 9.85 --duration 12 --title "黄色胶囊标题" --out "<段.mp4>" --peek 0.5,4.0,9.0
```

- 输出是整帧 1080×1920 **无声**视频。叠回主片时动画流必须 `setpts=PTS-STARTPTS+START/TB` 再 `overlay`，否则整体早到。
- 小窗默认 280 宽 @ (528, 900)：面板本地禁区 = `x≥458 且 y≥600`（1080 基准），内容只画在 y<600 或避开右下。
- `--peek 相对秒,逗号分隔` 只出带小窗的检查帧，不渲视频。

### 不想写代码：面板模板 `panel_lib.py`（填 JSON 就出）

5 种最常用的缩窗面板已经做成模板，**写一份 JSON 就行，不用写 `paint(t)`**：

| type | 长什么样 | 对应视频里的例子 |
|---|---|---|
| `steps` | 编号 01/02/03 + 一句说明，**逐条冒出来** | 「改法一 4 步」「GitHub 三步」 |
| `list` | 静态清单；`marks:"x"` 打红叉，`highlight:"last"` 末行黄框，`line` 尾注大字，`box` 黄框条 | 「什么都不改 = 这条视频」「AI 做不到的」 |
| `pills` | 两行大字 + 2~3 个胶囊依次亮 | 「去发掘 / 去创作 / 去提升自己」 |
| `image` | 截图 + 一句黄标题 + 小灰注 | 群聊报喜、AI 回复、评论区 |
| `stat` | 大数字 + 一行注释 | 「4 分钟」 |

```bash
# 先看这份 JSON 有哪些面板
python scripts/panel_lib.py --config panels.json
# 出静帧看版式（--at 第几秒；不给=末尾全部已出现）
python scripts/panel_lib.py --config panels.json --id p1 --png out/p1.png --at 6
# 渲成缩窗段：--scene 固定给 scripts/panel_scene.py，面板靠 --scene-config / --scene-id 选
python scripts/render_cutaway_anim.py --input "<源视频.mp4>" --scene scripts/panel_scene.py   --scene-config panels.json --scene-id p1 --start 22.05 --duration 8.5   --title "今天放上 GitHub" --out out/p1.mp4 --peek 0.6,4.0,7.8
```

- 完整字段、每种模板的例子 → `references/面板模板.md`；可直接跑的示例 → `examples/panels_demo.json`（6 张面板）。
- 面板里的 `rel` 是**相对这一段开头**的秒数（`rel` = 成片时间 − `--start`），按台词逐句起点写；`--title` 黄色胶囊和面板 `title` 写不同的句子，别重复。
- 模板只覆盖常见版式；要做模板里没有的（左右两栏、两阶段切换、数据滚动），再写 `scene.py` 的 `paint(t)`。

## 音画同步（重要）

手机拍的原片常常不是严格 CFR（中间掉帧后平均帧率偏低）。`render_cutaway.py` / `render_visual_aid.py` 都走 `scripts/frame_timing.py`：用 ffprobe 读源视频每帧 pts，输出第 i 帧取「pts ≤ i/fps 的最后一帧」，掉帧处重复上一帧；**不要**按帧号×平均帧率重采样，会让画面落后声音最多近 2 秒。

验收：`python scripts/check_av_offset.py --source "<源.mp4>" --output "<包装成片.mp4>" --times 5,30,50,60,80,100`，纯口播点偏差应为 `+0.000`（正数=画面落后）。停顿/静止时段各帧太像，区分度低，这种点结论不可信，多挑几个有动作的点。

## 分段渲染（成片长时用）

- `render_visual_aid.py --from <秒> --to <秒>` 只渲染该区间，输出与整片一致；边界取章节边界或整秒，对齐 30fps 帧网格。
- 拼装用 `scripts/assemble_blocks.py --source "<包装前母版.mp4>" --blocks "A.mp4;B.mp4" --out "<成片.mp4>"`：视频流拷贝拼，音频从母版整条重做 loudnorm。**不能**把各段直接 `-c copy` 拼（响度不齐、接缝插静音）。
- 开了 `motion.sfx`（卡片提示音）时不要分段，音效混在段音频里会被换掉。

### 多段动画面板叠回母版（`compose_anim.py`）

`render_cutaway_anim.py` 每段单独渲成**整帧**无声 mp4；多段叠回时间轴用 `compose_anim.py`，一次 ffmpeg 合成：

```bash
python scripts/compose_anim.py --base "<剪好、未烧字幕的 A 版.mp4>" \
  --seg "22.05=out/p1.mp4" --seg "31.20=out/p2.mp4" --out "叠好-未烧字幕.mp4"
```

- `START` 就是渲那段时的 `--start`（成片时间）；结束 = START + 片段时长（脚本自己 ffprobe）；段间重叠会报错。
- **顺序不能反**：`compose_anim.py`（叠动画）→ `talking-video-post/scripts/captions_cover.py`（烧字幕，字幕压在缩窗画面之上；建议加 `--per-line`）→ `render_visual_aid.py`（最后烧进度条/卡片）。
- 音频 `-c:a copy` 拷母版，不重编码。静帧图片卡的 `cutaways` 仍走 `render_cutaway.py` / `package_finished_video.py`，不需要本脚本。

## 什么时候加卡（轻量原则）

- 该加：并列 1/2/3 点、前后对比、流程步骤、需要看一眼才懂的名词、数字清单。标准是「听到记不住、看一眼就懂」。
- 不加：纯观点、情绪、个人故事、一句话能讲完的、开头钩子和金句。
- 逐条出现 + 提示音只给「口播一条条念出来的并列要点」用；1 条要点的卡、图片卡、短于 1.8 秒的卡保持整张静态。全片提示音 ≤10 个；严肃内容关音效。

更多字段示例与验收细则见 `references/配置与验收.md`。
