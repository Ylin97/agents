# Agents Skills

可复制到项目中使用的 Codex 技能。

| 技能 | 适用任务 |
| --- | --- |
| [demo-video-production](skills/demo-video-production/SKILL.md) | 用真实操作和运行结果制作系统演示、产品宣传片，或为已有视频重配音、重剪和验收。 |

## 在项目中使用

将整个 `skills/demo-video-production` 目录复制到目标项目的 `.agents/skills/`，保持 `SKILL.md`、`references/` 和 `scripts/` 的目录关系。目标项目已有同名技能时，先比较版本。

以下命令在目标项目根目录运行。将源路径改为技能仓库所在位置。

```powershell
$Source = 'E:/MyProjects/agents/skills/demo-video-production'
$Destination = '.agents/skills'
New-Item -ItemType Directory -Path $Destination -Force | Out-Null
if (Test-Path (Join-Path $Destination 'demo-video-production')) { throw '目标已有同名技能，请先比较版本。' }
Copy-Item -LiteralPath $Source -Destination $Destination -Recurse
```

把下面的提示词发给 Codex 即可开始。

> 使用 $demo-video-production 制作一支 1080P 产品宣传片。用一个真实案例展示从输入到导出的流程，保留处理中间结果，统一配音语气并检查成片播放。

## 环境和检查

阅读技能和参考文件即可开始策划。脚本使用 Python 3.10 或更高版本，合成和媒体检查使用 FFmpeg 与 ffprobe。配音脚本适用于项目自有的 Qwen HTTP 封装，其他引擎可以走各自接口并沿用同样的时间线和验收流程。仓库可独立分发技能目录及其文档。

在技能仓库根目录运行以下自测。它使用合成样片和本地模拟服务，验证配音、帧时钟和音轨核对流程。Windows 上可用项目虚拟环境的 Python 路径替换 `python`。

```bash
python -X utf8 skills/demo-video-production/scripts/self_test.py
```
