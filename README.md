# 剪辑 Skills

本仓库整理了一套面向中文口播、采访、访谈和竖屏短视频的剪辑工作流 skill，可用于 Codex/Agent 环境。

> **当前粗剪主流程：v2.1（2026-12-29）**。新增双向防漏校验、禁止擅自删未划线文字、5–12 秒风险试听评审、GPU 优先转写/渲染、冻结候选才整片复检、自动阶段计时。详见 `skills/source-first-talking-video-rough-cut/references/end-to-end-workflow.md` 与 `references/gpu-workflow.md`。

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
6. 交付 HTML 前必须跑 `validate_bidirectional_coverage.py`：所有未划线、非视觉、非定位段落必须完整进入口播；禁止擅自以“最小修复”删未划线文字。
7. HTML 评审页：全局规则合并为 1 张确认卡；只给风险项配 5–12 秒风险窗试听；低风险行纯文字确认；“脚本原话”列显示原稿文字。
8. GPU 优先（用户要求且环境可用时）：faster-whisper CUDA float16 做源片/整片反向转写；`render_gpu_plan.py`（Windows Media Foundation `h264_mf -hw_encoding true`）做硬件渲染；必须通过解码/黑帧并与 CPU x264 版做 SSIM/PSNR 对比。
9. 候选片段局部复听用 GPU small；完整反向转写只对冻结候选跑一次；改切点只修对应 render atom + 重跑一次整片验证。
10. 从头重跑/不用旧缓存时，不继承旧确认版、旧修复决定、旧计划/渲染/转写；用 `stage_timer.py` 记录并交付 `流程耗时记录.md`。
11. 粗剪审批通过即生成精修交接包（`build_finecut_handoff.py`）：复用粗剪整片反向转写与音频，不重跑 Whisper；可选 stream-copy 拼高码率 `finecut_master.mkv` 供精修使用。

## v2.1 新增工具

| 脚本 | 用途 |
|---|---|
| `source-first-talking-video-rough-cut/scripts/audit_docx_format.py` | 不依赖 python-docx 的 Word 格式审计（run-level 删除线/颜色/底纹/高亮） |
| `.../scripts/validate_bidirectional_coverage.py` | 双向防漏校验：未划线内容不得遗漏（原校验无法发现漏句） |
| `.../scripts/render_gpu_plan.py` | GPU 优先渲染（h264_mf 硬件编码；同源范围计划格式） |
| `.../scripts/stage_timer.py` | 逐阶段开始/结束/用时记录，生成 `流程耗时记录.md` |
| `.../scripts/build_finecut_handoff.py` | 审批后秒级生成精修交接包（复用反向转写；可选无转码母版拼接） |
| `.../references/gpu-workflow.md` | GPU 转写/渲染实测数据、环境配置、评审提效与防漏事故复盘 |

## 环境

- Python 3.10+
- FFmpeg / FFprobe
- 可选（GPU 路径）：faster-whisper（CUDA/cuBLAS/cuDNN）、Whisper medium 模型、PyTorch；Windows 硬件渲染可用 Media Foundation `h264_mf -hw_encoding true`
- 剪映/CapCut 桌面版与可用的 GUI 或 MCP 通道

脚本依赖和运行方式见各 skill 的 `SKILL.md` 与 `references/`。
