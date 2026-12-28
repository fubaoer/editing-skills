# 剪辑 Skills

本仓库整理了一套面向中文口播、采访、访谈和竖屏短视频的剪辑工作流 skill，可用于 Codex/Agent 环境。

## 包含内容

| Skill | 用途 |
|---|---|
| `source-first-talking-video-rough-cut` | 源片优先的无字幕内容粗剪：脚本逐项 HTML 评审、源范围计划、反向转写、不吞字验证、气口精修与剪映交接 |
| `rough-cut-execution-script` | Word 格式审计、删除线/高亮/红字处理、粗剪执行脚本与逐项确认清单 |
| `video-pause-editor` | 口播去气口、停顿精剪、换气清理与成片复检 |
| `capcut-metro-reference-edit` | 剪映/CapCut 地铁英语类参考剪辑：逐词双语字幕、黄色关键词卡、硬切动线 |
| `capcut-reference-list-video` | 剪映/CapCut 竖屏清单式参考剪辑：弹入网格、画中画、双语卡拉 OK 字幕、循环结尾 |

## 目录结构

```text
skills/
  source-first-talking-video-rough-cut/
  rough-cut-execution-script/
  video-pause-editor/
  capcut-metro-reference-edit/
  capcut-reference-list-video/
```

## 使用方式

将需要的目录复制到对应 Agent 环境的 skills 目录：

```text
~/.codex/skills/
~/.agents/skills/
项目/.agents/skills/
```

粗剪主流程的当前规则：

1. 客户脚本决定内容、顺序、姓名、数字和最终口播目标。
2. 必须通过逐项 HTML 评审，才开始正式粗剪渲染。
3. 原片高于 1080p 时，保留原片，先生成 1080p 工作版；正式粗剪、修复试听和审片版统一保持 1080p，便于后续交接剪映继续处理。
4. 粗剪审批前不做气口精修；精修通过前不创建最终剪映工程。
5. 任何会吞字、切掉词尾或改变事实的切点都不能进入交付版。

## 环境

- Python 3.10+
- FFmpeg / FFprobe
- 可选：faster-whisper、Whisper 模型、PyTorch
- 剪映/CapCut 桌面版与可用的 GUI 或 MCP 通道

脚本依赖和运行方式见各 skill 的 `SKILL.md` 与 `references/`。
