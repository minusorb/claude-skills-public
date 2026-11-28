"""Watch a video for Claude: download it, pick the frames that matter, lay them out as contact sheets, pull the
transcript, and write one summary file.

    python watch.py URL_OR_FILE [--frames 24] [--start 0:30] [--end 2:00] [--out DIR] [--cookies chrome]

URL: YouTube, YouTube Shorts, TikTok, Instagram reels/posts, X, Twitch clips and anything else yt-dlp knows, or a
local video file. Output (printed at the end): DIR/summary.md, DIR/sheet-01.jpg ... (3x3 frames, each stamped with
its time), DIR/transcript.txt when the video has captions. Claude reads the sheets with the Read tool.
"""
import argparse
import glob
import json
import os
import re
import sys

import subprocess
import warnings

import cv2
import imageio_ffmpeg
import numpy as np

warnings.filterwarnings("ignore")

FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()


def clock(s):
    s = int(round(s))
    return f"{s // 3600}:{s % 3600 // 60:02d}:{s % 60:02d}" if s >= 3600 else f"{s // 60}:{s % 60:02d}"


def seconds(text):
    if text is None:
        return None
    parts = [float(p) for p in str(text).split(":")]
    total = 0.0
    for p in parts:
        total = total * 60 + p
    return total


def download(url, base, cookies):
    """Into base/<site>-<video id>/; returns that folder, the video file and the post's details."""
    import yt_dlp

    opts = {
        "outtmpl": os.path.join(base, "%(extractor_key)s-%(id)s", "video.%(ext)s"),
        "noprogress": True,
        # small enough to read quickly, sharp enough to read text on screen
        "format": "bv*[height<=720][ext=mp4]+ba[ext=m4a]/b[height<=720][ext=mp4]/bv*[height<=720]+ba/b",
        "merge_output_format": "mp4",
        "ffmpeg_location": FFMPEG,
        "writesubtitles": True,
        "writeautomaticsub": True,
        "subtitleslangs": ["tr", "tr-orig", "en", "en-orig", ".*-orig"],
        "subtitlesformat": "vtt/srt/best",
        "noplaylist": True,
        "quiet": True,
        "no_warnings": True,
        "ignoreerrors": False,
    }
    if cookies:
        opts["cookiesfrombrowser"] = (cookies,)
    with yt_dlp.YoutubeDL(opts) as ydl:
        try:
            info = ydl.extract_info(url, download=True)
        except yt_dlp.utils.DownloadError as e:
            if "subtitles" not in str(e).lower():
                raise
            # captions failed (rate limit and the like): get the video alone
            ydl.params["writesubtitles"] = ydl.params["writeautomaticsub"] = False
            info = ydl.extract_info(url, download=True)
        out = os.path.dirname(ydl.prepare_filename(info))
    video = next((p for p in glob.glob(os.path.join(out, "video.*")) if p.endswith((".mp4", ".webm", ".mkv", ".mov"))), None)
    meta = {k: info.get(k) for k in ("title", "uploader", "channel", "duration", "upload_date", "view_count", "like_count", "description", "webpage_url")}
    return out, video, meta


def pick_frames(video, count, start, end):
    """Sample the clip, then keep frames spread over time plus the biggest scene changes."""
    cap = cv2.VideoCapture(video)
    fps = cap.get(cv2.CAP_PROP_FPS) or 30
    length = cap.get(cv2.CAP_PROP_FRAME_COUNT) / fps if fps else 0
    t0, t1 = max(0.0, start or 0.0), min(length, end) if end else length
    span = max(0.1, t1 - t0)
    if not count:                                      # about one frame per 15 s of what is watched, 24 to 90
        count = int(min(90, max(24, span / 15)))
    step = max(0.25, span / 240)                       # at most ~240 samples
    samples, prev = [], None
    t = t0
    while t < t1:
        cap.set(cv2.CAP_PROP_POS_MSEC, t * 1000)
        ok, frame = cap.read()
        if not ok:
            break
        small = cv2.resize(frame, (64, 36))
        hist = cv2.calcHist([cv2.cvtColor(small, cv2.COLOR_BGR2HSV)], [0, 1], None, [16, 8], [0, 180, 0, 256])
        cv2.normalize(hist, hist)
        change = 1.0 if prev is None else cv2.compareHist(prev, hist, cv2.HISTCMP_BHATTACHARYYA)
        samples.append((t, change))
        prev = hist
        t += step
    if not samples:
        cap.release()
        return [], length
    count = min(count, len(samples))
    even = max(1, count // 2)
    chosen = {samples[int(i * (len(samples) - 1) / max(1, even - 1))][0] for i in range(even)} if even > 1 else {samples[0][0]}
    for t, _ in sorted(samples, key=lambda s: -s[1]):  # then the sharpest cuts, not too close to one already taken
        if len(chosen) >= count:
            break
        if all(abs(t - c) > step * 1.5 for c in chosen):
            chosen.add(t)
    frames = []
    for t in sorted(chosen):
        cap.set(cv2.CAP_PROP_POS_MSEC, t * 1000)
        ok, frame = cap.read()
        if ok:
            frames.append((t, frame))
    cap.release()
    return frames, length


def sheets(frames, out):
    """3x3 grids, each frame stamped with its time."""
    paths = []
    cell_w = 480
    for n in range(0, len(frames), 9):
        group = frames[n:n + 9]
        h0, w0 = group[0][1].shape[:2]
        cell_h = int(cell_w * h0 / w0)
        cols = 3
        rows = (len(group) + cols - 1) // cols
        sheet = np.full((rows * cell_h, cols * cell_w, 3), 24, np.uint8)
        for i, (t, frame) in enumerate(group):
            img = cv2.resize(frame, (cell_w, cell_h))
            label = clock(t)
            cv2.rectangle(img, (0, 0), (12 + 14 * len(label), 30), (0, 0, 0), -1)
            cv2.putText(img, label, (6, 22), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 2, cv2.LINE_AA)
            r, c = divmod(i, cols)
            sheet[r * cell_h:(r + 1) * cell_h, c * cell_w:(c + 1) * cell_w] = img
        path = os.path.join(out, f"sheet-{n // 9 + 1:02d}.jpg")
        cv2.imwrite(path, sheet, [cv2.IMWRITE_JPEG_QUALITY, 82])
        paths.append(path)
    return paths


def transcript(out):
    """Captions to plain timed lines; auto-captions repeat each line, so repeats are dropped."""
    files = sorted(glob.glob(os.path.join(out, "*.vtt")) + glob.glob(os.path.join(out, "*.srt")))
    if not files:
        return None, None
    # prefer Turkish, then English, then whatever there is; human captions over automatic ones
    def rank(p):
        name = os.path.basename(p).lower()
        lang = 0 if ".tr" in name else 1 if ".en" in name else 2
        return (lang, "orig" in name)
    path = sorted(files, key=rank)[0]
    lines, seen, stamp = [], set(), None
    with open(path, encoding="utf-8", errors="replace") as fh:
        for raw in fh:
            raw = raw.strip()
            m = re.match(r"(\d+:)?(\d+):(\d+)[.,](\d+)\s+-->", raw)
            if m:
                stamp = seconds(raw.split("-->")[0].strip().replace(",", "."))
                continue
            if not raw or raw.isdigit() or raw.startswith(("WEBVTT", "Kind:", "Language:", "NOTE")):
                continue
            text = re.sub(r"<[^>]+>", "", raw).strip()
            if text and text not in seen:
                seen.add(text)
                lines.append(f"[{clock(stamp or 0)}] {text}")
    return "\n".join(lines), os.path.basename(path)


def hear(video, out, model_name, start=None, end=None):
    """Speech to text with faster-whisper on the CPU (any language, auto-detected). Returns (text, note)."""
    cmd = [FFMPEG, "-nostdin", "-loglevel", "error"]
    if start:
        cmd += ["-ss", str(start)]
    cmd += ["-i", video]
    if end:
        cmd += ["-t", str(end - (start or 0))]
    cmd += ["-vn", "-ac", "1", "-ar", "16000", "-f", "s16le", "-"]
    raw = subprocess.run(cmd, capture_output=True).stdout
    audio = np.frombuffer(raw, np.int16).astype(np.float32) / 32768
    if audio.size < 1600:
        return None, "no audio track"
    rms = float(np.sqrt(np.mean(audio ** 2)))
    if rms < 0.002:
        return None, "audio is silent"
    try:
        os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")
        from faster_whisper import WhisperModel
    except ImportError:
        return None, "faster-whisper not installed (pip install --user faster-whisper)"
    model = WhisperModel(model_name, device="cpu", compute_type="int8", cpu_threads=max(2, (os.cpu_count() or 4) // 2))
    segs, info = model.transcribe(audio, vad_filter=True, beam_size=5)
    off = start or 0
    lines = [f"[{clock(off + s.start)}] {s.text.strip()}" for s in segs if s.text.strip()]
    speech = sum(1 for _ in lines)
    if not lines:
        return None, f"no speech; the sound is music or effects only (loudness {20 * np.log10(rms):.0f} dBFS)"
    return "\n".join(lines), f"speech-to-text, whisper {model_name}, language {info.language} ({info.language_probability:.0%}), {speech} lines"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("source")
    ap.add_argument("--frames", type=int, help="default: by length, 24 for a short clip up to 90 for a long video")
    ap.add_argument("--start")
    ap.add_argument("--end")
    ap.add_argument("--out")
    ap.add_argument("--no-audio", action="store_true", help="skip speech-to-text")
    ap.add_argument("--stt-model", default="small", help="whisper size: base (fast), small (default), medium (best, slower)")
    ap.add_argument("--stt", action="store_true", help="run speech-to-text even when captions exist")
    ap.add_argument("--cookies", help="browser to borrow the login from (chrome, edge, firefox) when a site needs it")
    a = ap.parse_args()

    base = a.out or os.path.join(os.path.expanduser("~"), ".claude", "watch")
    local = os.path.isfile(a.source)
    if local:
        out = os.path.join(base, "file-" + (re.sub(r"[^\w-]+", "-", os.path.splitext(os.path.basename(a.source))[0])[:40] or "video"))
        os.makedirs(out, exist_ok=True)
        video, meta = a.source, {"title": os.path.basename(a.source)}
    else:
        out, video, meta = download(a.source, base, a.cookies)
    if not video:
        sys.exit("no video file came down; the post may be photos only, private, or need --cookies")
    for old in glob.glob(os.path.join(out, "sheet-*.jpg")):
        os.remove(old)

    frames, length = pick_frames(video, a.frames, seconds(a.start), seconds(a.end))
    sheet_paths = sheets(frames, out)
    text, caption_file = (None, None) if local else transcript(out)
    audio_note = None
    if not a.no_audio and (a.stt or not text):
        heard, audio_note = hear(video, out, a.stt_model, seconds(a.start), seconds(a.end))
        if heard:
            text, caption_file = heard, audio_note
    if text:
        with open(os.path.join(out, "transcript.txt"), "w", encoding="utf-8") as fh:
            fh.write(text)

    summary = [f"# {meta.get('title') or 'video'}", ""]
    for key, label in (("uploader", "By"), ("upload_date", "Date"), ("view_count", "Views"), ("like_count", "Likes"), ("webpage_url", "URL")):
        if meta.get(key):
            summary.append(f"- {label}: {meta[key]}")
    summary.append(f"- Length: {clock(length)}; {len(frames)} frames on {len(sheet_paths)} sheet(s)")
    summary.append(f"- Sound: {caption_file or audio_note or 'not checked (--no-audio)'}")
    if meta.get("description"):
        summary += ["", "## Description", meta["description"].strip()[:1500]]
    summary += ["", "## Sheets"] + [f"- {p}" for p in sheet_paths]
    if text:
        summary += ["", "## Transcript", text[:12000] + ("\n[... cut, full text in transcript.txt]" if len(text) > 12000 else "")]
    with open(os.path.join(out, "summary.md"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(summary) + "\n")

    print(os.path.join(out, "summary.md"))
    for p in sheet_paths:
        print(p)


if __name__ == "__main__":
    main()
