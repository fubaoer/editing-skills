# Local Runtime

Read this file when preparing a video edit. Prefer the user's existing local Whisper environment over downloading large dependencies.

## Discovery Order

1. Use paths supplied by the user for this task.
2. Check environment variables:
   - `VIDEO_PAUSE_PYTHON`
   - `VIDEO_PAUSE_FFMPEG`
   - `VIDEO_PAUSE_WHISPER_MODEL_DIR`
3. Reuse an existing local editing runtime when available:
   - A project virtualenv or the supplied Python path
   - A Whisper cache under `~/.cache/whisper` or the supplied model directory
   - FFmpeg from `VIDEO_PAUSE_FFMPEG`, `PATH`, or `%LOCALAPPDATA%\Microsoft\WinGet\Links\ffmpeg.exe`
4. Fall back to the active Python environment and `ffmpeg` on `PATH`.

Run the chosen Python with:

```powershell
& $python -c "import whisper, torch, numpy; print('runtime-ok')"
```

If imports fail, explain which dependency is missing. Do not install a second copy of CUDA PyTorch unless the user asks.

## Model Choice

Use `medium` for Chinese speech by default. Use `small` only for a quick draft, and `large-v3` only when accuracy is materially more important than runtime.

Set the model cache with `--model-dir` or `VIDEO_PAUSE_WHISPER_MODEL_DIR`.

## GPU

Use `--device auto`. The tool chooses CUDA when available and CPU otherwise. Keep FP16 automatic unless the chosen runtime has compatibility issues.

## FFmpeg

Prefer a build with `libx264` and `aac`. The WinGet FFmpeg path above supports both.
