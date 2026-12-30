#!/usr/bin/env python3
"""Convert YouTube rolling auto-caption VTT into clean, timed subtitle cues.

Usage:
    python3 vtt_to_cues.py <source.vtt> <cues.json> [--lang es] [--min-dur 2.6] [--max-dur 8.0] [--max-chars 105]

Prints the recovered source text with cue numbers and timestamps so an LLM can
translate each cue 1:1 (preserving exact timing and terminology).
"""

import argparse
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from subtitle_tools import clean_text, fmt_time, ts_to_seconds, write_srt


def parse_vtt_words(path):
    text = open(path, encoding="utf-8").read().replace("\r\n", "\n")
    blocks = re.split(r"\n\s*\n", text.strip())
    cues = []
    cur = None
    header_re = re.compile(r"(\d\d:\d\d:\d\d\.\d\d\d) --> (\d\d:\d\d:\d\d\.\d\d\d)")
    for block in blocks:
        lines = [l.strip() for l in block.split("\n") if l.strip()]
        if not lines:
            continue
        m = header_re.match(lines[0])
        if m:
            cur = [ts_to_seconds(m.group(1)), ts_to_seconds(m.group(2)), []]
            cues.append(cur)
            lines = lines[1:]
        if cur is not None:
            cur[2].extend(l for l in lines if not header_re.match(l))

    words = []
    for start, end, txtlines in cues:
        # Skip 0.01s rolling-duplicate artifacts; keep the last (most complete) line.
        if end - start < 0.05 or not txtlines:
            continue
        line = txtlines[-1]
        parts = re.split(r"(<\d\d:\d\d:\d\d\.\d\d\d>)", line)
        cur_t = start
        for part in parts:
            if not part:
                continue
            tm = re.fullmatch(r"<(\d\d:\d\d:\d\d\.\d\d\d)>", part)
            if tm:
                cur_t = ts_to_seconds(tm.group(1))
                continue
            plain = re.sub(r"</?c>", "", part).strip()
            for i, w in enumerate(plain.split()):
                words.append((round(cur_t + 0.01 * i, 3), w))

    words.sort(key=lambda x: x[0])
    deduped = []
    for t, w in words:
        if deduped:
            lt, lw = deduped[-1]
            if w == lw and t - lt < 1.2:
                continue
            if t < lt - 0.05:
                t = lt + 0.01
        deduped.append((t, w))
    return deduped


def segment(words, min_dur=2.6, max_dur=8.0, max_chars=105):
    segs = []
    if not words:
        return segs
    start = words[0][0]
    cur = []
    for i, (t, w) in enumerate(words):
        cur.append((t, w))
        txt = " ".join(x[1] for x in cur)
        dur = t - start
        gap = (words[i + 1][0] - t) if i + 1 < len(words) else 0
        strong = bool(re.search(r"[.?!:]$", w))
        soft = bool(re.search(r"[,;]$", w))
        break_now = (
            (strong and dur >= min_dur)
            or (gap >= 0.45 and dur >= min_dur)
            or (soft and dur >= 4.0 and len(txt) >= 65)
            or dur >= max_dur
            or len(txt) >= max_chars
        )
        if break_now or i == len(words) - 1:
            end = (t + 0.35) if i == len(words) - 1 else (words[i + 1][0] if gap < 0.45 else t + 0.25)
            segs.append({"start": round(start, 3), "end": round(end, 3), "src": txt})
            if i + 1 < len(words):
                start = words[i + 1][0]
            cur = []
    return segs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("vtt")
    ap.add_argument("cues_json")
    ap.add_argument("--lang", default="es")
    ap.add_argument("--min-dur", type=float, default=2.6)
    ap.add_argument("--max-dur", type=float, default=8.0)
    ap.add_argument("--max-chars", type=int, default=105)
    args = ap.parse_args()

    words = parse_vtt_words(args.vtt)
    segs = segment(words, args.min_dur, args.max_dur, args.max_chars)
    for s in segs:
        s["src"] = clean_text(s["src"], args.lang)
    with open(args.cues_json, "w", encoding="utf-8") as f:
        json.dump(segs, f, ensure_ascii=False, indent=1)

    srt_path = os.path.splitext(args.cues_json)[0] + f".{args.lang}.srt"
    write_srt(srt_path, segs, "src")
    print(f"[cues] {len(segs)} segments -> {args.cues_json}; {srt_path}")
    for i, s in enumerate(segs, 1):
        print(f"{i:02d} [{fmt_time(s['start'], False)}->{fmt_time(s['end'], False)}] {s['src']}")


if __name__ == "__main__":
    main()
