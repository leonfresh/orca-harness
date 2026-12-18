---
title: H3 video, 720p two-card farm
description: AI video shots with MiniMax H3 DWD UltraFrame at 720p on the 3090 + 5080 in parallel, upscaled to 1080p afterwards.
owner: leonf
---
## AI video workflow (MiniMax H3 + DWD UltraFrame, 720p master)

Use this workflow whenever the brief asks for an AI-generated video clip, shot or short film.

**H3 vs LTX (19 Dec 2026):** H3 is at its best on talking close-ups and faces. Its weak spots are ships / vehicles, wide establishing shots, and readable numbers or lettering (hull registrations, dial scales, signs). For those shots use the **LTX-2.5** workflow (`ltx-video-720p`, 10 s 1280x704 with native audio, 70-110 s per clip per card): LTX rendered a trawler with a crisp, stable `LH 204` hull number and a legible `TUNING` radio dial. A film can mix the two (LTX for ships / wides / lettering, H3 for speaking close-ups) with a matching look in the prompt.

**Recipe**
- MiniMax H3 Ref2VA int8 ConvRot + DWD UltraFrame adapter (`DWD_Ultraframe.safetensors`), DWD mode **2+1 Fast (3 steps)**, resolution preset **RTX 3090 / 24GB Fast 720p (1280x704 <- 640x352)**, 124 frames = 5.17 s at 24 fps (`snap_valid_frames` on; other lengths: 73 = 3.0 s, 192 = 8.0 s, 243 = 10.1 s).
- Render every shot at 720p; upscale accepted shots to 1080p afterwards (RealESRGAN x2, then downscale to 1920x1080; ffmpeg lanczos only when speed matters). Render native 1080p only for a hero shot whose upscale looks soft: preset "RTX 3090 / 24GB Landscape 1080p", about 82 s on the 5080 and 99 s on the 3090 per clip.
- Two clips at once, one per card: the RTX 5080 ComfyUI at `http://127.0.0.1:8188` and the RTX 3090 ComfyUI at `http://127.0.0.1:8190` (a second ComfyUI instance on the same box; if 8190 does not answer, the Worker starts it on the 3090 box with `C:\mira-scratch\bench\run-comfy-3090-bench.cmd` and brings the tunnel up). Warm timing when both run together: about 35 s (5080) and 41 s (3090) per 5.17 s 720p clip.
- The 5080 `:8188` may be running the LTX-ready profile (`Mira-5080-comfy`: `--vram-headroom 0.75 --fast-disk --fast fp16_accumulation`); H3 DWD runs on it fine (47 s for a 2+1 Fast 720p clip cold right after a model swap). The 3090 `:8190` is the bench instance (`C:\mira-scratch\bench\run-comfy-3090-bench.cmd`).
- No other GPU work on the 3090 box while rendering (never start HyperQwen there); the Worker is Qwen4 on the 3080 box. A new prompt costs about 10-15 s extra to load the 15 GB text encoder, so batch the shots into one script run.
- **Multi-shot jobs run in PARALLEL, one job per card at all times.** From the start, keep the 5080 and the 3090 both rendering (two drivers at once, or one thread/process per card on its own queue). Never a single blocking loop that submits a clip, waits for it and then submits the next - that leaves a card idle and doubles the wall time. "No conflicting jobs" means never two jobs in the SAME card's queue, not one job overall. Say this in the Worker task in plain words: "render one shot per card concurrently, both cards busy, skip clips already on disk".

**How the Worker runs a batch**
- Existing driver scripts in `C:\Users\leonf\ai-os\experiments\h3-5080\`: `dwd_bench.py --base <url> --label <name> --preset "RTX 3090 / 24GB Fast 720p" --seed <n> --prefix <prefix>` (one job; `--low W H --high W H` for a custom size) and `dwd_parallel.py` (two jobs at once, one per card). Edit its JOBS / prompt / seed or copy the script per shot. The graph template is `C:\Users\leonf\ai-os\drafts\h3-compare\wf_dwd_3090.json`; the prompt lives in nodes "10" and "11".
- Facts and timings: `C:\Users\leonf\ai-os\experiments\h3-5080\README.md`. Clips land in `C:\Users\leonf\ai-os\uploads\`; report each path.

**Accept a step only after**
- `ffprobe`: 1280x704, 124 frames, 5.17 s, audio stream present.
- One frame per clip was looked at and judged.
- Speech quirk: DWD sometimes improvises a short opening phrase ("Hi, I'm ...") before the scripted line. If the line must be exact, retry with another seed or use base H3 for that shot (pika 8-step, 1024x576, about 96 s on the 5080).
