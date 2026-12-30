#!/usr/bin/env python3
"""Burn stacked bilingual ASS subtitles and embed 3 soft mov_text tracks into MP4.

Usage:
    python3 burn_and_mux.py <video.mp4> <dual.ass> <src.srt> <tgt.srt> <dual.srt> <output.mp4> \
        [--src-lang es] [--tgt-lang zh] [--src-label Español] [--tgt-label 中文] [--dual-label 双语]
"""

import argparse
import os
import subprocess
import sys


def escape_filter_path(path):
    p = os.path.abspath(path)
    for ch in ("\\", ":", "'", ","):
        p = p.replace(ch, "\\" + ch)
    return p


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("video")
    ap.add_argument("ass")
    ap.add_argument("src_srt")
    ap.add_argument("tgt_srt")
    ap.add_argument("dual_srt")
    ap.add_argument("output")
    ap.add_argument("--src-lang", default="es")
    ap.add_argument("--tgt-lang", default="zh")
    ap.add_argument("--src-label", default="Español")
    ap.add_argument("--tgt-label", default="中文")
    ap.add_argument("--dual-label", default="双语")
    ap.add_argument("--crf", type=int, default=22)
    ap.add_argument("--preset", default="veryfast")
    args = ap.parse_args()

    meta_lang = {"es": "spa", "zh": "zho", "en": "eng", "fr": "fre", "de": "ger", "ja": "jpn"}
    src_meta = meta_lang.get(args.src_lang.lower(), args.src_lang)
    tgt_meta = meta_lang.get(args.tgt_lang.lower(), args.tgt_lang)

    out_dir = os.path.dirname(os.path.abspath(args.output)) or "."
    os.makedirs(out_dir, exist_ok=True)
    burned = os.path.join(out_dir, ".burned_tmp.mp4")

    cmd_burn = [
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "warning",
        "-i", args.video,
        "-vf", f"ass={escape_filter_path(args.ass)}",
        "-c:v", "libx264", "-preset", args.preset, "-crf", str(args.crf),
        "-c:a", "copy", "-movflags", "+faststart", burned,
    ]
    print("[burn] rendering hard subtitles...", flush=True)
    subprocess.run(cmd_burn, check=True)

    cmd_mux = [
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
        "-i", burned,
        "-i", args.src_srt, "-i", args.tgt_srt, "-i", args.dual_srt,
        "-map", "0:v:0", "-map", "0:a:0", "-map", "1:0", "-map", "2:0", "-map", "3:0",
        "-c", "copy", "-c:s", "mov_text",
        "-metadata:s:s:0", f"language={src_meta}",
        "-metadata:s:s:0", f"title={args.src_label}",
        "-metadata:s:s:0", f"handler_name={args.src_label}",
        "-metadata:s:s:1", f"language={tgt_meta}",
        "-metadata:s:s:1", f"title={args.tgt_label}",
        "-metadata:s:s:1", f"handler_name={args.tgt_label}",
        "-metadata:s:s:2", "language=und",
        "-metadata:s:s:2", f"title={args.dual_label}",
        "-metadata:s:s:2", f"handler_name={args.dual_label}",
        "-movflags", "+faststart", args.output,
    ]
    print("[mux] embedding 3 soft subtitle tracks...", flush=True)
    subprocess.run(cmd_mux, check=True)
    os.remove(burned)

    print(f"[done] {args.output} ({os.path.getsize(args.output) / 1048576:.1f} MiB)", flush=True)
    res = subprocess.run(["ffmpeg", "-hide_banner", "-i", args.output],
                         text=True, capture_output=True)
    for line in res.stderr.splitlines():
        if any(k in line for k in ("Duration:", "Stream #", "handler_name")):
            print("  " + line.strip())


if __name__ == "__main__":
    main()
