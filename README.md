# Agents Skills

可复制到项目中使用的 Codex 技能。

| 技能 | 适用任务 |
| --- | --- |
| [demo-video-production](skills/demo-video-production/SKILL.md) | 用真实操作和运行结果制作系统演示、产品宣传片，或为已有视频重配音、重剪和验收。 |
| [presentation-deck-production](skills/presentation-deck-production/SKILL.md) | 面向创新评审、项目汇报与技术方案制作或精修 PPT；提供「沉稳蓝阶」与「现代精修」双模式，支持官方模板复用、原生视频嵌入、同源演讲稿与逐页视觉验收。 |

## 在项目中使用

将所需的 `skills/<skill-name>` 目录复制到目标项目的 `.agents/skills/`，保持 `SKILL.md`、`references/` 和 `scripts/` 的目录关系。目标项目已有同名技能时，先比较版本。

以下命令在目标项目根目录运行。将 `$SkillName` 和源路径替换为所需技能名称与技能仓库所在位置（例如 `demo-video-production` 或 `presentation-deck-production`）。

```powershell
$SkillName = 'presentation-deck-production'
$Source = "E:/MyProjects/agents/skills/$SkillName"
$Destination = '.agents/skills'
New-Item -ItemType Directory -Path $Destination -Force | Out-Null
if (Test-Path (Join-Path $Destination $SkillName)) { throw '目标已有同名技能，请先比较版本。' }
Copy-Item -LiteralPath $Source -Destination $Destination -Recurse
```

把下面的提示词发给 Codex / Antigravity 即可开始。

- **演示视频制作**：

> 使用 $demo-video-production 制作一支 1080P 产品宣传片。用一个真实案例展示从输入到导出的流程，保留处理中间结果，统一配音语气并检查成片播放。

- **汇报 PPT 制作与精修**（可按场景指定「沉稳蓝阶模式」或「现代精修模式」）：

> 使用 $presentation-deck-production 基于官方模板按「沉稳蓝阶模式」优化这份 5 分钟微创新汇报 PPT，嵌入演示视频、同步每页演讲备注并导出高清预览图逐页检查。

## 环境和检查

阅读技能和参考文件即可开始策划，所有脚本均要求 Python 3.10 或更高版本。仓库可独立分发各技能目录及其文档。

- **`demo-video-production`**：合成和媒体检查使用 FFmpeg 与 ffprobe；配音脚本适用于项目自有的 Qwen HTTP 封装，其他引擎可走各自接口并沿用同样的时间线和验收流程。在技能仓库根目录可运行以下自测（使用合成样片和本地模拟服务，Windows 上可用虚拟环境 Python 路径替换 `python`）：

```bash
python -X utf8 skills/demo-video-production/scripts/self_test.py
```

- **`presentation-deck-production`**：构稿与素材生成使用 `python-pptx`、`pillow`、`lxml`（推荐通过 `uv run --with python-pptx --with pillow --with lxml` 执行）；原生视频嵌入与逐页导出 `1920×1080` PNG 验收在 Windows 上依赖本机 Microsoft PowerPoint COM。模板解析与脚本语法检查命令如下：

```bash
python skills/presentation-deck-production/scripts/inspect_pptx.py --help
```
