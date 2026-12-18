---
title: LTX-2.5 video, 10 s 720p two-card farm
description: AI video shots with LTX-2.5 (native audio, 10 s, 1280x704) on the 5080 + 3090 in parallel - best for ships, wide shots and readable numbers / lettering.
owner: leonf
---
## AI video workflow (LTX-2.5, 10 s 720p master)

Use this workflow whenever the brief asks for an AI-generated video clip, shot or short film and the shots are wide / establishing shots, ships or vehicles, objects, or anything that needs readable numbers, lettering or signs. For talking close-ups with speech the H3 workflow (`h3-video-720p`) is at least as strong; a film can mix the two (LTX for ships / wides / lettering, H3 for speaking close-ups) with a matching look in the prompt.

**Recipe**
- LTX-2.5 22B distilled (text + audio to video in one pass): official int8 ConvRot DiT (`ltx-2.5-22b-distilled-transformer-comfy-int8-convrot.safetensors`, 21.5 GB) + int8 ConvRot Gemma encoder (`gemma4-12b-with-proj-ltx-2.5-comfy-int8-convrot.safetensors`), Conv video VAE + audio VAE, 2x latent spatial upsampler.
- Default shot: stage **640x352 x 241 frames (10.04 s at 24 fps) -> 2x latent upscale -> 1280x704**, 8 steps with manual sigmas `1.0, 0.99375, 0.9875, 0.98125, 0.975, 0.909375, 0.725, 0.421875, 0.0`, then 3 refine steps `0.85, 0.7250, 0.4219, 0.0`, `euler_ancestral`, DualCFG guider `video_cfg 1.0` / `audio_cfg 1.0`.
- Sharper hero shot: `--seconds 5` (121 frames) with `--stage 960x544` -> **1920x1088** (about 95 s per clip on the 5080). `--seconds 10 --stage 960x544` gives 10 s at 1920x1088 but takes about 2.5x longer.
- Two clips at once, one per card: RTX 5080 ComfyUI at `http://127.0.0.1:8188` and RTX 3090 ComfyUI at `http://127.0.0.1:8190` (both on the 3090 box, tunnels up; Settings > GPU farm starts them). The same graph runs on both cards. No other GPU work on the 3090 box while rendering.
- **MULTI-SHOT JOBS RUN IN PARALLEL, BOTH CARDS BUSY AT ALL TIMES.** Any job with 2 or more clips must keep the 5080 and the 3090 rendering at the same time from the start: two processes at once, or a custom driver with ONE thread/process per card taking that card's shots in order. Never write a single blocking loop that submits one shot, waits for it and only then submits the next (that leaves one card idle and doubles the wall time - job 121901 did exactly this). "No conflicting jobs" means never two jobs in the SAME card's queue, not one job overall. Every card already takes one job per submit; two separate cards never collide. State this in the Worker task in plain words: "render one shot per card concurrently (two threads or two background processes, one per card); keep both cards busy until all clips are done; skip clips already on disk so a rerun resumes".
- The 5080 `:8188` should be the LTX-ready profile (scheduled task `Mira-5080-comfy`: `--vram-headroom 0.75 --fast-disk --fast fp16_accumulation`, pinned to the 5080). Its argv in `http://127.0.0.1:8188/system_stats` must contain `--fast-disk`; if not, run once: `powershell -NoProfile -ExecutionPolicy Bypass -File C:\Users\leonf\ai-os\experiments\ltx-5080\ensure_5080_ltx.ps1` (switches the box's 8188 to that profile in about 30 s; it only stops the 8188 instance). H3 DWD shots also run fine on that profile. The 3090 on `:8190` needs nothing.

**How the Worker runs a shot**
- Driver: `C:\Python314\python.exe -u C:\Users\leonf\ai-os\experiments\ltx-5080\ltx_shot.py --prompt "<prompt>" --name <shot-name> [--seconds 10] [--stage 640x352] [--base http://127.0.0.1:8188|http://127.0.0.1:8190] [--model int8|nvfp4] [--seed N]`. One call submits, waits, downloads to `C:\Users\leonf\ai-os\uploads\<shot-name>.mp4` and writes `experiments\ltx-5080\result-<shot-name>.json`; it prints `DONE {...}` at the end. Typical 70-110 s; allow 400 s for the command (cold first clip after a model swap can take ~2 min). For more than one clip, run two drivers at once (one on 8188, one on 8190) - as two threads or two background processes launched together, never one after the other - then wait for both. Check the card's own queue is empty before submitting to it, and make the driver resume-safe (skip clips already on disk).
- Prompt shape - LTX-2.5 makes the picture AND the sound from the one prompt; if the prompt never says what is heard, it speaks the visual description:
  1. Picture first: shot type, lens / film stock, subject, setting, action, then any lettering spelled exactly in quotes: `Painted in crisp white block letters on the bow is the registration "LH 204".` / `a small white printed label reading "TUNING"`.
  2. One `Audio:` sentence: ambience, sound effects, and speech in quotes with speaker and tone, e.g. `she says in a low voice: "You shouldn't have come here."`. Silent shot: `Audio: lapping waves, low diesel engine hum. No speech, no music, no narration.`
  3. End with `No narration, no voiceover.` Write action that fits 10 seconds.
- The driver's default negative prompt blocks subtitles / on-screen overlay text (`narration, voiceover, reading the prompt, subtitles, on-screen text, music, blurry, low quality, cartoon, deformed hands, extra limbs, watermark, jibberish text, garbled letters`). Keep overlay titles for the edit (Remotion / ffmpeg); lettering that belongs to a real object (hull number, label, sign) goes in the picture prompt.
- Facts and timings: `C:\Users\leonf\ai-os\experiments\ltx-5080\README.md` and `C:\Users\leonf\ai-os\drafts\rtx-5080-ltx-2-5-int8-nvfp4-10-s-720p-benchmark-*.md`. Templates: `experiments\ltx-5080\5080-ltx-int8-10s.json` and `5080-ltx-nvfp4-10s.json`. Clips land in `C:\Users\leonf\ai-os\uploads\`; report each path.

**Accept a step only after**
- `ffprobe`: 1280x704, 241 frames, 10.04 s, 24 fps, audio stream (AAC) present - or 1920x1088 for the 5 s recipe.
- Frames looked at (start / middle / end): the subject holds, requested lettering / numbers are legible and stay consistent across the frames, audio is not silent (volumedetect mean above about -40 dB).
- Speech shot: faster-whisper `base.en` hears the scripted line. LTX only says what the `Audio:` sentence quotes.

**Known (measured on the box, 19 Dec 2026)**
- Speed: 10 s 1280x704 with speech: 5080 int8 58 s warm (94 s cold), 3090 int8 98 s cold; 690 MB-21.5 GB models load with dynamic VRAM. A model swap (H3 <-> LTX) costs one cold clip.
- Ships and lettering: a red trawler with `LH 204` painted on the bow rendered clean and consistent across all 10 s; a marine-radio dial close-up gave a readable `TUNING` label and legible scale numbers. Small secondary lettering on dial faces / knob rings still comes out as pseudo-text.
- LTX is native 10 s with speech + ambience (+ about 3.5-6x faster than H3 per shot); H3 is the pick for speaking close-ups (face detail, lip-sync). Negative prompt matters: without the `narration, voiceover...` terms the model narrates the prompt out loud.
