#!/usr/bin/env python3
"""Download a YouTube video (H.264 preferred) plus its source-language auto-caption VTT.

Usage:
    python3 download_video.py <url> <workdir> [--src-lang es-orig] [--max-height 1080]
"""

import argparse
import json
import os
import re
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from subtitle_tools import run, which


def system_proxy():
    """Read macOS HTTP proxy from scutil (HTTP/HTTPS proxy, not SOCKS)."""
    if sys.platform != "darwin":
        return None
    try:
        out = subprocess.check_output(["scutil", "--proxy"], text=True)
        host = re.search(r"HTTPSProxy\s*:\s*(\S+)", out) or re.search(r"HTTPProxy\s*:\s*(\S+)", out)
        port = re.search(r"HTTPSPort\s*:\s*(\d+)", out) or re.search(r"HTTPPort\s*:\s*(\d+)", out)
        if host and port:
            return f"http://{host.group(1)}:{port.group(1)}"
    except Exception:
        pass
    return None


def proxy_candidates():
    cands = []
    for key in ("HTTPS_PROXY", "https_proxy", "HTTP_PROXY", "http_proxy"):
        val = os.environ.get(key)
        if val and val not in cands:
            cands.append(val)
    sp = system_proxy()
    if sp and sp not in cands:
        cands.append(sp)
    cands.append(None)  # direct
    return cands


def test_proxy(proxy, video_id):
    url = f"https://www.youtube.com/watch?v={video_id}"
    env = os.environ.copy()
    for key in ("HTTPS_PROXY", "https_proxy", "HTTP_PROXY", "http_proxy"):
        env.pop(key, None)
    if proxy:
        env["HTTPS_PROXY"] = proxy
        env["HTTP_PROXY"] = proxy
        env["https_proxy"] = proxy
        env["http_proxy"] = proxy
    try:
        res = subprocess.run(
            ["curl", "-sS", "-I", "-m", "12", "-o", "/dev/null", "-w", "%{http_code}", url],
            env=env, text=True, capture_output=True, timeout=15,
        )
        return res.stdout.strip() == "200", env
    except Exception:
        return False, env


def choose_formats(info, max_height):
    formats = info.get("formats") or []
    vids = [f for f in formats if f.get("vcodec") not in (None, "none")
            and f.get("ext") == "mp4" and str(f.get("vcodec", "")).startswith("avc1")
            and (f.get("height") or 0) <= max_height]
    vids.sort(key=lambda f: (f.get("height") or 0, f.get("tbr") or 0), reverse=True)
    auds = [f for f in formats if f.get("acodec") not in (None, "none") and f.get("ext") == "m4a"]
    auds.sort(key=lambda f: (f.get("abr") or 0), reverse=True)
    if vids and auds:
        return [f"{vids[0]['format_id']}+{auds[0]['format_id']}"]
    combined = [f for f in formats if f.get("acodec") not in (None, "none")
                and f.get("vcodec") not in (None, "none") and (f.get("height") or 0) <= max_height]
    combined.sort(key=lambda f: (f.get("height") or 0), reverse=True)
    return [f["format_id"] for f in combined[:2]] or ["best"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("url")
    ap.add_argument("workdir")
    ap.add_argument("--src-lang", default="es-orig", help="Auto-caption language, e.g. es-orig, es, en")
    ap.add_argument("--max-height", type=int, default=1080)
    ap.add_argument("--skip-captions", action="store_true")
    args = ap.parse_args()

    m = re.search(r"(?:v=|\b)([A-Za-z0-9_-]{11})", args.url)
    video_id = m.group(1) if m else ""
    os.makedirs(args.workdir, exist_ok=True)

    env = None
    for proxy in proxy_candidates():
        ok, cand_env = test_proxy(proxy, video_id)
        print(f"[proxy] {proxy or 'direct'}: {'OK' if ok else 'failed'}", flush=True)
        if ok:
            env = cand_env
            break
    if env is None:
        sys.exit("ERROR: no working network route to YouTube found")

    info_path = os.path.join(args.workdir, "info.json")
    raw = run(["yt-dlp", "--dump-single-json", "--skip-download", args.url],
              env=env, capture=True)
    info = json.loads(raw.stdout)
    with open(info_path, "w", encoding="utf-8") as f:
        json.dump(info, f, ensure_ascii=False)

    video_path = os.path.join(args.workdir, "video.mp4")
    if not os.path.exists(video_path) or os.path.getsize(video_path) < 100_000:
        for spec in choose_formats(info, args.max_height):
            print(f"[download] trying format {spec}", flush=True)
            res = subprocess.run(
                ["yt-dlp", "--no-playlist", "-f", spec, "--merge-output-format", "mp4",
                 "-o", os.path.join(args.workdir, "video.%(ext)s"), args.url],
                env=env, text=True, capture_output=True,
            )
            print(res.stdout[-600:] if res.stdout else "", flush=True)
            if res.returncode == 0 and os.path.exists(video_path):
                break
            print(res.stderr[-400:] if res.stderr else "", flush=True)
    if not os.path.exists(video_path):
        sys.exit("ERROR: video download failed; check yt-dlp output above")

    caption_path = None
    if not args.skip_captions and args.src_lang:
        captions = info.get("automatic_captions") or {}
        subtitles = info.get("subtitles") or {}
        track = (subtitles.get(args.src_lang) or captions.get(args.src_lang)
                 or captions.get(args.src_lang.split("-")[0]))
        vtt_url = next((f.get("url") for f in (track or []) if f.get("ext") == "vtt"), None)
        if vtt_url:
            caption_path = os.path.join(args.workdir, "source.vtt")
            res = subprocess.run(
                ["curl", "-sS", "-L", "-m", "60", "-A", "Mozilla/5.0",
                 "-H", "Referer: https://www.youtube.com/", vtt_url, "-o", caption_path,
                 "-w", "%{http_code}"],
                env=env, text=True, capture_output=True,
            )
            if res.stdout.strip() == "200" and os.path.getsize(caption_path) > 1000:
                print(f"[captions] saved {caption_path}", flush=True)
            else:
                os.remove(caption_path) if os.path.exists(caption_path) else None
                caption_path = None
                print(f"[captions] VTT HTTP {res.stdout.strip()} (rate-limited or unavailable)", flush=True)

    summary = {
        "id": info.get("id"),
        "title": info.get("title"),
        "duration": info.get("duration"),
        "uploader": info.get("uploader"),
        "video": video_path,
        "source_vtt": caption_path,
        "src_lang": args.src_lang,
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
