---
name: youtube-bilingual-subtitles
description: Download a YouTube video and produce a bilingual subtitle edition (source-language + Chinese), with burned-in stacked hard subtitles, 3 embedded soft subtitle tracks, and separate aligned SRT files. Use when the user asks to download a YouTube video with Spanish/English/other subtitles plus Chinese subtitles, or to add bilingual subtitles to a YouTube video, e.g. 「下载这个视频并加西班牙语和中文字幕」「和之前一样做双语字幕」.
agent_created: true
---

# YouTube Bilingual Subtitles

## Purpose

Produce a ready-to-play bilingual edition of a YouTube video following the user's established format:
- Hard-burned stacked subtitles: source language in **white on top**, Chinese in **yellow below**.
- Three embedded soft `mov_text` tracks named `Español` / `中文` / `双语` (or corresponding language names) so the viewer can switch tracks.
- Three standalone aligned SRT files next to the video: `.es.srt`, `.zh.srt`, `.双语.srt`.
- Default output location: `~/Desktop`, named `<原视频标题>（西语+中文双字幕）.mp4` (adjust language words to match the actual pair).

## Environment Notes (macOS)

- `yt-dlp` and `ffmpeg` live in `/opt/anaconda3/bin` and may not be on `PATH`; prepend it or call them by absolute path. `ffprobe` is not installed — inspect streams with `ffmpeg -i <file>`.
- The sandbox-injected `HTTPS_PROXY` often fails TLS to YouTube (`UNEXPECTED_EOF_WHILE_READING`). Read the real system proxy via `scutil --proxy` (typically `http://127.0.0.1:7890`). `scripts/download_video.py` auto-probes env proxies, the macOS system proxy, and direct access, picking the first working route.
- YouTube's auto-translated Chinese caption endpoint frequently returns HTTP 429. Always treat the source-language auto captions (`es-orig`, `en-orig`, etc.) as the timing authority and translate each cue manually instead of relying on YouTube's translated track.
- Prefer H.264 (`avc1`) video + `m4a` audio merged to MP4. `yt-dlp`'s unconstrained `bestvideo[ext=mp4]` may pick AV1 (`av01`), which macOS QuickTime cannot play. `scripts/download_video.py` already filters for `avc1`.

## Workflow

Work in a dedicated temp directory (e.g. inside the current workspace, not on the Desktop). All script paths below are relative to the skill's `scripts/` directory.

### Step 1 — Download video and source captions

```bash
python3 <SKILL>/scripts/download_video.py "<youtube-url>" <workdir> --src-lang es-orig
```

Adjust `--src-lang` to the spoken language (`es-orig`, `en-orig`, `fr-orig`, ...). The script prints JSON with `title`, `duration`, `video`, `source_vtt`. If `source_vtt` is null, retry with the bare language code (`es`, `en`) or download auto-subs manually with `yt-dlp --write-auto-subs`.

### Step 2 — Convert rolling auto-captions to timed cues

YouTube VTT auto-captions are rolling/overlapping two-line displays, not clean sequential sentences.

```bash
python3 <SKILL>/scripts/vtt_to_cues.py <workdir>/source.vtt <workdir>/cues.json --lang es
```

This prints numbered source cues with timestamps. Read `cues.json` and translate **every cue 1:1 into Chinese**, preserving technical terminology (e.g. crystallography: red → 点阵, motivo → 基元, celdilla unidad → 晶胞, índices de Miller → 密勒指数, ley de Weiss → 魏斯定律). Keep translations concise enough to fit on one or two lines; do not add editorial annotations that are not in the speech.

Write the translations as a JSON array of strings in exact cue order to `<workdir>/translations.json`; verify `len(translations) == len(cues)`.

For long videos, translate in batches (e.g. 70–80 cues at a time) and assemble the array. Never reorder or drop cues.

### Step 3 — Generate SRT files and styled ASS

```bash
python3 <SKILL>/scripts/apply_translations.py <workdir>/cues.json <workdir>/translations.json <workdir>/out \
    --src-lang es --tgt-lang zh --width 1440 --height 1080
```

Set `--width`/`--height` to the actual video resolution (from `download_video.py`'s `info.json` or `ffmpeg -i`). Font sizes scale automatically relative to 1080p. Outputs: `es.srt`, `zh.srt`, `dual.srt`, `dual.ass` (white source on top, yellow Chinese below, PingFang SC + black outline).

Rename `es.srt` / `zh.srt` / `dual.srt` to `<title>.es.srt`, `<title>.zh.srt`, `<title>.双语.srt` when copying to the desktop.

### Step 4 — Burn hard subtitles and embed 3 soft tracks

```bash
python3 <SKILL>/scripts/burn_and_mux.py <workdir>/video.mp4 <workdir>/out/dual.ass \
    <workdir>/out/es.srt <workdir>/out/zh.srt <workdir>/out/dual.srt \
    "<desktop>/<title>（西语+中文双字幕）.mp4" \
    --src-lang es --tgt-lang zh --src-label Español --tgt-label 中文 --dual-label 双语
```

Run this in the background for long videos (roughly 5–10 minutes for a 40-minute 1080p video at 8–10x realtime). It re-encodes video with `libx264 -crf 22 -preset veryfast`, copies audio, burns the ASS, then muxes the three soft subtitle tracks with `+faststart`.

### Step 5 — Verify

1. `ffmpeg -i "<output>"` must show H.264 video, AAC audio, and 3 `mov_text` subtitle streams with the expected language tags and `handler_name`.
2. Render one or two preview frames to confirm the burned subtitle color/position:
   ```bash
   ffmpeg -y -i "<output>" -ss 9 -vf "select=eq(n\,0)" -frames:v 1 <workdir>/preview.png
   ```
   Use `-ss` **after** `-i` so filter timestamps align with the ASS timeline (putting `-ss` before `-i` resets PTS to 0 and hides subtitles).
3. Inspect the preview with `ViewImage`. Confirm white source line above, yellow Chinese line below, no clipping or overlap.
4. Copy the three SRT files to the Desktop alongside the final MP4 and present the deliverables.

## Optional Variants

- If the user asks for **text with timecodes only**, skip Steps 4–5 and deliver `<title>（双语字幕，含时间码）.srt` plus the individual language SRTs.
- If the user asks for a **Chinese timeline outline** (时间段 + 主题 + 概述), base it on `cues.json` + translations rather than raw SRT.
