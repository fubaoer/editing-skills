---
name: video-pause-editor
description: Tighten talking videos by removing breaths and long pauses without swallowing words. Use for 口播去气口、视频停顿精剪、换气清理、成片复检，or when a previous cut clipped word tails.
---

# Video Pause Editor

The controlling rule is: **never swallow a word or syllable**. A longer natural pause is acceptable; a clipped consonant, nasal tail, or changed word is not.

Use this skill for local talking-head videos, screen-recorded narration, interviews with clean speech, and short product voiceovers. Do not use it as a generic sound-effects or music-editing workflow.

Script-external phrase and filler deletion belongs to the approved
script-aligned content pass. Complete that pass first; this tool should then
tighten pauses and breaths without guessing semantic deletions from ASR.

## Workflow

1. Resolve the local Python, Whisper model, and FFmpeg paths using [references/runtime.md](references/runtime.md).
2. Analyze the source:

   ```powershell
   & $python "<skill-root>\scripts\video_pause_tool.py" analyze `
     -i "C:\path\input.mp4" `
     -o "C:\path\analysis" `
     --model-dir "C:\path\to\whisper-cache"
   ```

3. Read `analysis/report.md`, `source_transcript.txt`, and `draft_segments.json`. Treat the draft as conservative but not final.
4. Before rendering, verify that every source phrase is covered and that no segment ends closer than about `120ms` after its last word timestamp. Preserve short gaps under `300ms`.
5. Render:

   ```powershell
   & $python "<skill-root>\scripts\video_pause_tool.py" render `
     -i "C:\path\input.mp4" `
     -s "C:\path\analysis\draft_segments.json" `
     -o "C:\path\input_no_breaths.mp4"
   ```

6. Verify the rendered file:

   ```powershell
   & $python "<skill-root>\scripts\video_pause_tool.py" verify `
     -i "C:\path\input.mp4" `
     -r "C:\path\input_no_breaths.mp4" `
     -s "C:\path\analysis\source_transcript.json" `
     -o "C:\path\analysis\verification" `
     --model-dir "C:\path\to\whisper-cache"
   ```

7. Compare `source_transcript.txt` with `verification/rendered_transcript.txt`. If a content word is missing or changed, move the nearest cut outward by `100-200ms` and rerender. Do not ship a version with suspected swallowed speech.
8. Run a full decode check:

   ```powershell
   ffmpeg -hide_banner -v error -i "C:\path\input_no_breaths.mp4" -f null NUL
   ```

For detailed cut-point and QA rules, read [references/editing-rules.md](references/editing-rules.md) before manually adjusting a cut list.

## Output Rules

- Keep the source frame size and frame rate unless the user requests otherwise.
- Use H.264 video, AAC audio, and fast-start MP4 by default.
- Preserve `100-200ms` of low-energy room tone between compressed phrases unless the user asks for a harder cut.
- If word preservation and tightness conflict, preserve the word.
- Report the source duration, output duration, verification result, and final file path.

## Scripts

- `scripts/video_pause_tool.py`: analyze, render, and verify.
- `scripts/video_pause_tool.py analyze --help`: adjust language, model, device, guards, or minimum pause length.
