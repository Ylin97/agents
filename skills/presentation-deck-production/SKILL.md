---
name: presentation-deck-production
description: >-
  Use when creating or optimizing presentation decks (.pptx) for innovation reviews,
  project briefings, or technical demos—especially when adapting an official corporate
  template, embedding native demo videos or animated flow GIFs, synchronizing speaker
  notes with strict time limits, and verifying slide layouts visually. Supports two
  distinct production modes: executive-monochrome (沉稳蓝阶模式) and modern-polished
  (现代精修模式).
---

# Presentation Deck Production（双模式汇报 PPT 制作与精修）

用于从零制作或深度优化技术汇报、科研/微创新评选及项目成果 PPTX，确保严格复用官方模板、保证数据真实可溯、原生嵌入高画质音视频/动图，并通过 PowerPoint 实际渲染逐页目视验收。

---

## 第一步：选择制作模式（两种流程严格区分）

在启动制稿前，先依据汇报场合与受众确定模式；未明确指定时，高管/院级评审优先推荐 **模式 A**，产品宣讲/自读材料优先推荐 **模式 B**：

| 维度 | 模式 A：`executive-monochrome`（沉稳蓝阶模式） | 模式 B：`modern-polished`（现代精修模式） |
| :--- | :--- | :--- |
| **适用场景** | 科研成果评选、微创新汇报、高管/政企正式评审 | 产品方案宣讲、技术架构评审、需兼顾现场与会后自读 |
| **色彩纪律** | **90%+ 同色系单色阶梯**（深蓝/正蓝/浅蓝/浅灰）+ 白底；仅在“风险/痛点”页使用 **≤5% 唯一警示红**；**禁止绿/黄/紫等多色胶囊** | 主品牌蓝 + 清晰语义辅助色（安全翡翠绿、风险珊瑚红、提示琥珀色）构建直观语义对比 |
| **几何与分组** | 极微圆角/直角矩形；**深蓝通栏栏头 + 浅蓝底板**、**实色编号方块（`01`–`04`）+ 同行标题**、同色系由浅入深递进色块 | 大圆角卡片（`0.05–0.08`）+ 克制 OOXML 柔阴影 + 顶部细渐变饰条 + 2x 矢量图标 |
| **文字密度与焦点** | **极简扫读**：每卡仅 1 标题 + 1–2 极短行；每页仅设 **1 个第一眼视觉焦点**（大字/实底块），详尽讲解全部下沉至演讲备注 | **详实自读**：可包含 2×2 KPI 指标网格、对比条及 2–3 行结构化说明，脱离讲者也能看懂 |
| **参考规范** | 必读 [沉稳蓝阶模式规范](references/mode-executive-monochrome.md) | 必读 [现代精修模式规范](references/mode-modern-polished.md) |

---

## 标准四阶段作业流水线

### 阶段 1｜盘点约束与模板分析
1. **收集输入与约束**：确认汇报限时（如 5 分钟或 10 分钟）、官方模板 `.pptx`、参考风格 `.pptx`（如有）、已有录屏视频 `.mp4` 与封面图、真实工程/业务验收数据来源（严禁编造指标）。
2. **保留历史版本**：除非用户明确要求覆盖，否则始终新建带版本后缀的输出文件，不改动用户原稿与历史版本。
3. **解析模板与参考配色**：运行只读检查脚本 [inspect_pptx.py](scripts/inspect_pptx.py) 了解画布尺寸、母版版式（优先选用不含冗余占位框的空白版式 `空白`/`blank`）、官方顶栏/Logo/封面波纹安全区，以及参考稿的主色调直方图：

```powershell
python SKILL_DIR/scripts/inspect_pptx.py --pptx "PATH/TO/template.pptx" --extract-media "WORK/assets"
python SKILL_DIR/scripts/inspect_pptx.py --pptx "PATH/TO/reference.pptx" --palette
```

4. 若用户希望先定结构与视觉方案，先输出「逐页结构 + 底色分组 + 时长分配」草案确认后再动工。

### 阶段 2｜模板复用与高清素材制作
1. **安全复用官方模板**：使用 [pptx_helpers.py](scripts/pptx_helpers.py) 中的 `load_clean_template()` 加载模板并清理示例页（同步 `drop_rel` 清理关系，避免 PowerPoint 打开提示修复）。封面/封底铺入抽取的模板原封面底图（严禁在右下角官方波纹处压不透明大黑块）；正文页直接使用自带官方顶栏的空白版式。
2. **重绘动图与裁剪 UI 图**：
   - 流程动图使用 Pillow 按 `1.6x–2x` 超采样绘制平滑循环 GIF（`90ms/帧` 左右），严格遵循所选模式的配色表（模式 A 下动图标签仅用蓝灰+唯一警示红，禁止多色小标签）。
   - 产品/桌面端截图先裁去过细侧边栏与空白底边，加 1px 柔和边框，嵌入白底相框中保持纵横比居中展示。
   - 图标（模式 B 常用，模式 A 仅在封面/架构/警示处少量使用）以 2x 画布抗锯齿绘制透明 PNG 后缩至 `128×128`。

### 阶段 3｜程序化构稿与同源演讲备注
1. **独立工作目录**：将脚本、中间 `pre_video.pptx` 与预览图放入独立临时/工作目录。使用 `uv run --with python-pptx --with pillow --with lxml` 执行构稿脚本，并复用 [pptx_helpers.py](scripts/pptx_helpers.py) 的双模式调色板与 OOXML 组件。
2. **视频占位**：演示页在严格 `16:9` 窗口区域放置命名图片占位（如 `视频占位图`），切勿直接用 `python-pptx` 裸写复杂媒体 XML。
3. **同源备注与演讲稿**：按 [节奏控制与演讲稿规范](references/pacing-and-notes.md) 为每页写入带累计时间与视频关键帧口播提示的 `notes_slide`，并同步导出完全一致的 `.md` 演讲稿。所有数据与边界声明必须有实测或文档依据。

### 阶段 4｜PowerPoint COM 原生媒体嵌入与逐页视觉验收
1. **原生视频嵌入与校验导出**：调用 [finalize_and_render.ps1](scripts/finalize_and_render.ps1) 使用本机 Microsoft PowerPoint COM 将占位图替换为原生嵌入式 `.mp4`（绑定封面图、设点击播放），另存为目标 `.pptx`，重新只读打开校验页数、动图、视频时长与备注，并导出全页 `1920×1080` PNG：

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File "SKILL_DIR/scripts/finalize_and_render.ps1" `
  -InputPptx "WORK/deck_pre_video.pptx" `
  -OutputPptx "OUT/汇报稿.pptx" `
  -PreviewDir "WORK/preview" `
  -VideoSlide 4 -VideoPlaceholderName "视频占位图" `
  -VideoPath "SRC/demo.mp4" -PosterPath "SRC/poster.png" `
  -ExpectedSlides 7 -RequireNotes
```

2. **逐页目视精修**：必须逐张读取导出的 `slide-*.png` 按 [逐页视觉验收清单](references/visual-qa-checklist.md) 检查（底色纯度、第一眼焦点、中文孤字/孤立标点折行、直角元素探出圆角边界、模板 Logo/波纹避让、UI 图上下灰带等）。发现任何瑕疵立即回改脚本重出并复检，直至全套零瑕疵后交付。
