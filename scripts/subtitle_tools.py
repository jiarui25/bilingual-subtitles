#!/usr/bin/env python3
"""Shared helpers for YouTube bilingual subtitle generation."""

import os
import re
import shutil
import subprocess

FILLER_PATTERNS = {
    "es": r"\b(?:eh|ehm|Eh|Ehm)\b,?\s*",
    "en": r"\b(?:um|uh|Um|Uh)\b,?\s*",
}


def ts_to_seconds(value):
    h, m, s = value.split(":")
    return int(h) * 3600 + int(m) * 60 + float(s)


def fmt_time(seconds, srt=True):
    h = int(seconds // 3600)
    m = int((seconds % 3600) // 60)
    s = seconds % 60
    if srt:
        return f"{h:02d}:{m:02d}:{s:06.3f}"
    return f"{h}:{m:02d}:{s:05.2f}"


def clean_text(text, lang="es"):
    text = re.sub(r"\s+", " ", text).strip()
    pattern = FILLER_PATTERNS.get((lang or "").split("-")[0])
    if pattern:
        text = re.sub(pattern, "", text)
        text = re.sub(r"\s+", " ", text).strip()
        # Repair lowercase sentence starts left by removed interjections.
        text = re.sub(r"([.!?]\s+)([a-záéíóúñü])", lambda m: m.group(1) + m.group(2).upper(), text)
    return text


def write_srt(path, cues, key):
    with open(path, "w", encoding="utf-8") as f:
        for i, cue in enumerate(cues, 1):
            f.write(f"{i}\n{fmt_time(cue['start'])} --> {fmt_time(cue['end'])}\n{cue[key]}\n\n")


def detect_cjk_font():
    """Return (font_name, fontsdir) for Chinese/Japanese/Korean rendering on macOS."""
    fontsdir = "/System/Library/Fonts"
    if os.path.isdir(fontsdir):
        for candidate in ("PingFang SC", "Hiragino Sans GB", "Arial Unicode MS", "STHeiti Medium"):
            # libass resolves by family name when fontsdir is passed to ffmpeg's ass filter.
            if candidate == "PingFang SC" and os.path.exists(os.path.join(fontsdir, "PingFang.ttc")):
                return candidate, fontsdir
            if candidate == "Hiragino Sans GB" and os.path.exists(os.path.join(fontsdir, "Hiragino Sans GB.ttc")):
                return candidate, fontsdir
            if candidate == "Arial Unicode MS" and os.path.exists(os.path.join(fontsdir, "Supplemental", "Arial Unicode.ttf")):
                return candidate, fontsdir
            if candidate == "STHeiti Medium" and os.path.exists(os.path.join(fontsdir, "STHeiti Medium.ttc")):
                return candidate, fontsdir
    return "Arial Unicode MS", fontsdir


def build_ass(cues, src_lang="es", tgt_lang="zh", src_size=None, tgt_size=None,
              src_font=None, tgt_font=None, src_color="&H00FFFFFF&",
              tgt_color="&H0000FFFF&", margin_v=None, play_res=(1440, 1080),
              outline=2.5, shadow=1.0, bold_target=False):
    """Build stacked dual-subtitle ASS text (source line white on top, target yellow below).

    Font sizes and margins scale with play_res[1] relative to a 1080p baseline,
    so the same style works for 720p/1080p/4K renders.
    """
    width, height = play_res
    scale = height / 1080.0
    if src_size is None:
        src_size = 38 * scale
    if tgt_size is None:
        tgt_size = 38 * scale
    if margin_v is None:
        margin_v = 68 * scale
    margin_x = 50 * scale
    cjk = str(tgt_lang).lower().startswith(("zh", "ja", "ko"))
    cjk_font, _ = detect_cjk_font() if cjk else ("Arial", "")
    if src_font is None:
        src_font = cjk_font if cjk else "Arial"
    if tgt_font is None:
        tgt_font = cjk_font
    header = f"""[Script Info]
Title: Bilingual Subtitles ({src_lang} / {tgt_lang})
ScriptType: v4.00+
PlayResX: {int(width)}
PlayResY: {int(height)}
WrapStyle: 2
ScaledBorderAndShadow: yes
YCbCr Matrix: TV.709

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Dual,{src_font},{src_size:.1f},{src_color},{src_color},&H00000000,&H80000000,0,0,0,0,100,100,0,0,1,{outline},{shadow},2,{margin_x:.0f},{margin_x:.0f},{margin_v:.0f},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    lines = [header]
    for cue in cues:
        src = cue["src"].replace("{", "(").replace("}", ")")
        tgt = cue["tgt"].replace("{", "(").replace("}", ")")
        text = (f"{{\\fn{src_font}\\fs{src_size:.1f}\\c{src_color}}}{src}"
                f"\\N{{\\fn{tgt_font}\\fs{tgt_size:.1f}\\b{1 if bold_target else 0}\\c{tgt_color}}}{tgt}")
        lines.append(
            f"Dialogue: 0,{fmt_time(cue['start'], False)},{fmt_time(cue['end'], False)},"
            f"Dual,,0,0,0,,{text}\n"
        )
    return "".join(lines)


def run(cmd, env=None, capture=False, check=True):
    """Run a command with optional env override."""
    if capture:
        return subprocess.run(cmd, env=env, text=True, capture_output=True, check=check)
    return subprocess.run(cmd, env=env, check=check)


def which(name):
    return shutil.which(name)
