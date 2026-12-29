# 更新记录

## v1.3（公开版）— 2026-12-29
- 新增 `scripts/compose_anim.py`：把多段整帧动画面板（缩窗 / 全屏 B-roll）按 `START=片段.mp4` 一次叠回母版（ffmpeg overlay + enable 时间窗），音频 `-c:a copy`；段间重叠会报错
- 定位：`package_finished_video.py` 只吃静帧 cutaways；**动画面板多段叠加以前要自己写 ffmpeg filter，现在一条命令**
- 实测：Day7 母版前 21 秒 + p1/p2 两段，21 秒合成 20.8 秒；4s/10s 缩窗正常、18s 回母版、aac 音轨保留

## v1.2（公开版）— 2026-12-29
- 上 GitHub 公开：README / 先读我 补仓库地址、`git clone` 拿法、三个配套包的链接

## v1.1（公开版）— 2026-12-29
- 新增**面板模板** `scripts/panel_lib.py` + `scripts/panel_scene.py`：940×760 缩窗面板，**填 JSON 就出**，不用写 `paint(t)`
  - 5 种版式：`steps`（编号步骤逐条出）/ `list`（清单，可打红叉、末行黄框、尾注大字、黄框条）/ `pills`（胶囊依次亮）/ `image`（截图 + 黄标题）/ `stat`（大数字）
  - 版式与视频里那套一致：深底 #16191F、圆角 32、白字 + 黄关键词、避开右下角人像小窗
- `render_cutaway_anim.py` 新增 `--scene-config <panels.json>` / `--scene-id <面板id>`：`--scene` 给 `scripts/panel_scene.py` 即可渲任意模板面板
- 新增 `references/面板模板.md`（字段表 + 每种模板的完整例子）、`examples/panels_demo.json`（6 张面板）+ `examples/demo_shot.png`
- 校验：`panel_lib.py --config examples/panels_demo.json --id p1 --png out.png` 出静帧；`render_cutaway_anim.py ... --peek` 带小窗整帧正常

## v1.0（公开版）— 2026-12-29
- 首次公开：把口播成片的「画面包装」独立成包，与 `talking-video-post` 配套使用
- 章节文字进度条（已完成黄 / 未完成灰 / 白色播放头，从 0 连续覆盖全片）
- 辅助卡片：`text` 文字卡、`image` 图片卡、`compare` 并排对比卡、`stat` 大数字卡；可逐条出现 + 合成提示音（`motion` / `row_at`）
- 缩窗展示 `cutaways`：口播缩到右下角小窗，背景虚化压暗，中央 940×760 面板 + 顶部黄色胶囊；支持 `pip_crop_top`、`panel_bg`
- 动态面板 `render_cutaway_anim.py`：`paint(t)` 逐帧动画放进缩窗
- 安全区写死（左右裁边 0.148 / 右 0.78 / 底 0.73 / 进度条宽 ≤0.70），每张卡用人脸检测自动选位
- 音画同步：按源视频每帧 pts 对齐（`frame_timing.py`），`check_av_offset.py` 抽查
- 分段渲染 `--from/--to` + `assemble_blocks.py` 拼装
- 公开版整理：去掉个人路径；新增 `_env.py` 自动定位 ffmpeg（本包 / 同级 talking-video-post / PATH）；`package_finished_video.py` 自动找同级 `talking-video-post`（或环境变量 `TALKING_VIDEO_POST`）；补《先读我》《README》《examples/scene_demo.py》
