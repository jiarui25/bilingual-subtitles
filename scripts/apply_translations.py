#!/usr/bin/env python3
"""Attach 1:1 translations to timed cues and generate SRT + styled dual-subtitle ASS.

Usage:
    python3 apply_translations.py <cues.json> <translations.json> <out_dir> \
        [--tgt-lang zh] [--src-label Español] [--tgt-label 中文]
"""

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from subtitle_tools import build_ass, detect_cjk_font, write_srt


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cues_json")
    ap.add_argument("translations_json", help="JSON array of strings, one per cue, same order")
    ap.add_argument("out_dir")
    ap.add_argument("--src-lang", default="es")
    ap.add_argument("--tgt-lang", default="zh")
    ap.add_argument("--src-label", default="Español")
    ap.add_argument("--tgt-label", default="中文")
    ap.add_argument("--width", type=int, default=1440, help="Video width for ASS PlayResX")
    ap.add_argument("--height", type=int, default=1080, help="Video height for ASS PlayResY (scales font sizes)")
    args = ap.parse_args()

    cues = json.load(open(args.cues_json, encoding="utf-8"))
    trans = json.load(open(args.translations_json, encoding="utf-8"))
    if len(cues) != len(trans):
        sys.exit(f"ERROR: {len(cues)} cues but {len(trans)} translations; counts must match")
    for cue, t in zip(cues, trans):
        cue["tgt"] = str(t).strip()
    os.makedirs(args.out_dir, exist_ok=True)
    with open(args.cues_json, "w", encoding="utf-8") as f:
        json.dump(cues, f, ensure_ascii=False, indent=1)

    src_srt = os.path.join(args.out_dir, f"{args.src_lang}.srt")
    tgt_srt = os.path.join(args.out_dir, f"{args.tgt_lang}.srt")
    dual_srt = os.path.join(args.out_dir, "dual.srt")
    ass_path = os.path.join(args.out_dir, "dual.ass")
    write_srt(src_srt, cues, "src")
    write_srt(tgt_srt, cues, "tgt")
    with open(dual_srt, "w", encoding="utf-8") as f:
        from subtitle_tools import fmt_time
        for i, c in enumerate(cues, 1):
            f.write(f"{i}\n{fmt_time(c['start'])} --> {fmt_time(c['end'])}\n{c['src']}\n{c['tgt']}\n\n")
    tgt_font = detect_cjk_font()[0] if str(args.tgt_lang).lower().startswith(("zh", "ja", "ko")) else "Arial"
    with open(ass_path, "w", encoding="utf-8") as f:
        f.write(build_ass(cues, src_lang=args.src_lang, tgt_lang=args.tgt_lang,
                          tgt_font=tgt_font, play_res=(args.width, args.height)))
    print(json.dumps({
        "cues": len(cues), "src_srt": src_srt, "tgt_srt": tgt_srt,
        "dual_srt": dual_srt, "dual_ass": ass_path, "tgt_font": tgt_font,
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
