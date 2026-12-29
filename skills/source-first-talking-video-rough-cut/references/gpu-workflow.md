# GPU-First + Efficient Review Workflow (v2.1, validated 2026-12-29)

Validated on a 10m25s talking-head rough cut (33 clips) and a 46m31s source:

| Operation | CPU baseline | GPU (this machine) |
|---|---|---|
| Source transcription (46.5 min, medium) | — | **4m33s** (CUDA float16, 1320 segments) |
| 33-clip targeted ASR (small) | ~2 min (CPU small) | **34.9s** (CUDA float16) |
| Full-film reverse (10.4 min, medium) | 4m50s (CPU int8) | **63–65s** (CUDA float16) |
| Full render from zero (33 clips, 625s, 1080p30) | 5m34s for 25 clips/564s | **3m03s** (h264_mf hardware) |
| Single-clip re-render + final concat | 2m36–2m50 | **1m15s** (32/33 cache hits + final concat 72.6s) |

GPU output check: CPU x264 CRF18 vs GPU h264_mf pc_vbr 3M — SSIM 0.9881,
PSNR avg 39.33 dB, duration identical, GPU file ~8.7% larger. GPU is for
faster intermediate/review renders; keep a CPU x264 baseline if quality is
in question, and always run decode + blackdetect.

## 1. Environment on this workstation

Python 3.12 standalone with vendored faster-whisper
(`C:\Users\Administrator\Documents\ChatGPT\剪辑\.tools\faster-whisper-py`,
faster-whisper 1.2.1 / ctranslate2 4.9.3), plus CUDA runtime DLLs from the
AutoCut torch installation:

```powershell
$py312 = "C:\Users\Administrator\AppData\Roaming\uv\python\cpython-3.12.13-windows-x86_64-none\python.exe"
$env:PYTHONPATH = "C:\Users\Administrator\Documents\ChatGPT\剪辑\.tools\faster-whisper-py"
$env:PATH = "D:\桌面\代码工作区\剪辑\AutoCut-Local\.venv\Lib\site-packages\torch\lib;$env:PATH"
```

Without the torch `lib` directory in `PATH`, `device="cuda"` fails with
`Library cublas64_12.dll is not found or cannot be loaded`. Verify first
(40s sample: CPU ~18–20s, GPU ~9.2s).

Fallback if CUDA is unavailable: `--device cpu --compute-type int8`
(proven ~4m50s for a 10-minute film).

## 2. Transcription commands

Source (fresh, no old cache; extract audio yourself first):

```powershell
ffmpeg -y -i source.mp4 -vn -ac 1 -ar 16000 -c:a pcm_s16le work/source_audio_16k_mono.wav
& $py312 transcribe_faster_whisper.py work/source_audio_16k_mono.wav `
  work/source_transcript_gpu_medium.json --model medium --device cuda --compute-type float16 --language zh
```

Full reverse transcription of an approved/review candidate:

```powershell
ffmpeg -y -i cut.mp4 -vn -ac 1 -ar 16000 -c:a pcm_s16le work/cut_audio_16k_mono.wav
& $py312 transcribe_faster_whisper.py work/cut_audio_16k_mono.wav `
  work/cut_reverse_medium_gpu.json --model medium --device cuda --compute-type float16 --language zh
```

`transcribe_faster_whisper.py` options: language zh, beam_size 5,
word_timestamps, vad_filter (min_silence 500ms), condition_on_previous_text=False;
prints progress every 60s; writes `.json` + `.txt`.

Local clip check (small, CUDA) uses `scripts/targeted_asr.py`-style loading of
16k PCM WAV arrays (do not pass paths to `faster_whisper` decode_audio: the
vendored `av` version is incompatible).

## 3. GPU video render

`h264_nvenc` may be unusable with old NVIDIA drivers (e.g. driver 536.23,
NVENC API 12.1, while ffmpeg 9.1 requires 13.1). On Windows, use Media
Foundation hardware encoding instead:

```powershell
python scripts/render_gpu_plan.py -i source.mp4 -p work/source_range_plan_normalized.json `
  -o 项目_无字幕内容粗剪_v1.mp4 --cache-dir work/.gpu_cache_v1 --final-bitrate 3M
```

* intermediates: `h264_mf -hw_encoding true -rate_control quality -quality 100 -b:v 20M` + PCM audio
* final: `h264_mf -hw_encoding true -rate_control pc_vbr -b:v 3M` + AAC 192k, `+faststart`
* verbose log confirms `MFT_ENUM_HARDWARE_URL_Attribute='NVIDIA H.264 Encoder MFT'`
* always run: full decode (`ffmpeg -v error -i out -f null -`), blackdetect
  (`blackdetect=d=0.10:pix_th=0.10`), ffprobe (1920x1080/30fps/AAC 44.1k stereo)
* quality baseline: compare against CPU `render_source_first_plan.py` output
  with SSIM/PSNR; adopt GPU only if visual quality is acceptable. GPU file is
  usually larger at the same target bitrate.

## 4. Efficient HTML review (still mandatory per-item)

Rules added after the 个人故事 vs 讲师故事 comparison:

* 1 combined `global-rules` card (specs, strikethrough/red/yellow rules,
  interviewer-question handling, unscripted follow-up handling) instead of
  5 separate global rows.
* Each section row still has Pass / Revise + comment.
* Audio previews only for audible/decision risk items: **5–12 seconds** windows
  around the actual risk (cut boundary, crossed-out phrase, reorder, source
  reuse). Never attach full-block previews or whole sections.
* Low-risk rows are text-only (quick confirm).
* Measured effect: 22 items / 39 previews / 600.7s audio (22m42s user review)
  → 16 items / 23 previews / 198.6s audio (7m26s user review).
* The “脚本原话” column must show the literal document text (after formatting
  cleanup), not a silently repaired spoken copy; otherwise omissions are
  invisible to the reviewer.

## 5. Verification ladder & timing discipline

1. After review: cut candidate clips + GPU small ASR on all candidates;
   inspect boundaries with a 20 ms RMS envelope (`audio_env.py` / `voiced.py`)
   and adjust.
2. Build/normalize plan; render; decode + blackdetect.
3. Run full reverse transcription once on the stable candidate (GPU medium).
4. If it finds a boundary leak or missing content: fix only that atom, reuse
   cached parts, rerender, then rerun full reverse once. Do not run full reverse
   on each exploratory iteration.
5. Do not run full reverse on every tiny change; targeted checks are for
   iteration, full reverse is for the frozen candidate.
6. Keep per-stage timing with `scripts/stage_timer.py` (start/end/elapsed,
   note parallel stages, cache hits, user review wait) and publish
   `流程耗时记录.md` with the deliverable.

## 6. Bidirectional anti-omission gate (was a real failure)

A round-1 cut from 个人故事 dropped the unstruck clause “也是从那个学习当中”
because the assistant copied an old “minimum repair” decision. All other gates
passed: the format validator only checks that spoken text is *supported* by
the source (dropping an unstruck clause leaves coverage at 100%); the anchor
list was derived from the already-shortened spoken copy, so full reverse
transcription could not see the omission either.

Required fixes:

* Run `scripts/validate_bidirectional_coverage.py --ledger format_ledger.json
  --manifest script_manifest.json --json-report bidirectional_coverage_check.json`
  before delivering the HTML. It requires every unstruck, non-visual,
  non-locator paragraph to be **fully contained** in the spoken copy of its
  section(s).
* Never delete an unstruck word/clause as “minimum repair” without an explicit
  review item. Prefer keeping the unstruck wording (even if it ends in a
  comma/fragment) and let the user decide.
* If re-running a project, do not read or inherit old confirmed scripts /
  repair decisions. If the user says “no cache”, regenerate source audio,
  source transcript, format ledger, manifests and plan from original files.
* Validate “script target vs spoken” with literal document text, and add a
  sentence-level check (script sentences vs final reverse transcript) at
  delivery.

## 7. Fine-cut handoff (approval -> fine-cut starts in seconds)

Once the rough cut is approved, do **not** re-run `video_pause_tool analyze`
(which re-extracts audio and re-runs Whisper). Build the handoff from what the
rough-cut pass already produced:

```powershell
python scripts/build_finecut_handoff.py `
  --input approved_rough_cut.mp4 `
  --transcript work/rough_cut_reverse_medium_gpu.json `
  --output-dir fine_cut/handoff `
  --audio-wav work/rough_cut_audio_16k_mono.wav `
  --max-phrase-gap 0.30 `
  --parts-dir work/.gpu_cache_v1/parts `
  --plan work/source_range_plan_normalized.json `
  --master-out fine_cut/handoff/finecut_master.mkv
```

* `source_transcript.json` is converted from the faster-whisper reverse JSON
  (same schema as `video_pause_tool analyze`).
* `draft_segments.json` / `analysis.json` / `report.md` contain ≥0.30s pause
  candidates; `finecut_master.mkv` concatenates high-quality cached parts with
  `-c:v copy -c:a copy` (no transcode).
* Measured (623s film, 33 parts): conversion 0.01s + audio reuse 0.05s +
  analysis 0.04s + master concat 2.14s = **2.46s total** (vs ~3 min for
  `analyze` re-transcription).
* Always run the script-aligned pass (`plan_script_filler_removals.py`); if all
  candidates are KEEP_MORE (0 SAFE), apply no content deletion and record it.
* Protect clip/section boundaries and question/emphasis pauses before trimming:
  this run kept 16 protected gaps out of 47 candidates, cut 31 gaps ≥0.25s,
  removing 18.64s (625.33 → 606.53s) with CRF18 render from the master.
* After rendering fine-cut: decode, blackdetect, GPU medium reverse; compare
  normalized text with approved rough transcript; verify every required anchor
  is still present; harmlessly explain ASR variants separately from real loss.
