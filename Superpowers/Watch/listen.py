"""Listen to a video or audio file for Claude: where the speech is, where music or effects play, how loud each
moment is, the beat, the hits, the silent gaps. Writes a text report and one picture (waveform + spectrogram +
loudness, time on the x axis) that Claude reads.

    python listen.py FILE_OR_URL [--out DIR] [--start 0:10] [--end 0:40]

A link is downloaded with watch.py first. Use it for editing work: where to put a sound effect, whether the music
drowns the voice or is inaudible, whether a cut lands on the beat, where the dead air is.
"""
import argparse
import os
import subprocess
import sys
import warnings

import numpy as np

warnings.filterwarnings("ignore")
os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import watch  # noqa: E402  (clock, seconds, download, FFMPEG)

SR = 16000
HOP = 0.05  # 50 ms frames


def load(path, start, end):
    cmd = [watch.FFMPEG, "-nostdin", "-loglevel", "error"]
    if start:
        cmd += ["-ss", str(start)]
    cmd += ["-i", path]
    if end:
        cmd += ["-t", str(end - (start or 0))]
    cmd += ["-vn", "-ac", "1", "-ar", str(SR), "-f", "s16le", "-"]
    raw = subprocess.run(cmd, capture_output=True).stdout
    return np.frombuffer(raw, np.int16).astype(np.float32) / 32768


def frames(a):
    n = int(SR * HOP)
    count = len(a) // n
    return a[: count * n].reshape(count, n)


def speech_mask(a, count):
    """Silero VAD from faster-whisper; per-frame True where someone speaks."""
    mask = np.zeros(count, bool)
    try:
        from faster_whisper.vad import VadOptions, get_speech_timestamps
        for seg in get_speech_timestamps(a, VadOptions(min_silence_duration_ms=300)):
            mask[int(seg["start"] / SR / HOP): int(seg["end"] / SR / HOP) + 1] = True
    except Exception as e:  # VAD missing: say so in the report instead of guessing
        print(f"(speech detection unavailable: {e})", file=sys.stderr)
        return None
    return mask


def spectrum(a):
    n = 1024
    hop = int(SR * HOP)
    win = np.hanning(n)
    pad = np.pad(a, (n // 2, n // 2))
    cols = (len(pad) - n) // hop + 1
    idx = np.arange(n)[None, :] + hop * np.arange(cols)[:, None]
    return np.abs(np.fft.rfft(pad[idx] * win, axis=1))  # (frames, bins)


def runs(mask, min_len):
    """[(start_frame, end_frame)] of True stretches at least min_len frames long."""
    out, start = [], None
    for i, v in enumerate(list(mask) + [False]):
        if v and start is None:
            start = i
        elif not v and start is not None:
            if i - start >= min_len:
                out.append((start, i))
            start = None
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("source")
    ap.add_argument("--out")
    ap.add_argument("--start")
    ap.add_argument("--end")
    a = ap.parse_args()

    base = os.path.join(os.path.expanduser("~"), ".claude", "watch")
    if os.path.isfile(a.source):
        path, out = a.source, a.out or os.path.join(base, "file-" + os.path.splitext(os.path.basename(a.source))[0][:40])
    else:
        folder, path, _ = watch.download(a.source, base, None)
        out = a.out or folder
    os.makedirs(out, exist_ok=True)
    t0 = watch.seconds(a.start) or 0.0
    audio = load(path, t0 or None, watch.seconds(a.end))
    if audio.size < SR // 2:
        sys.exit("no audio track")

    fr = frames(audio)
    count = len(fr)
    rms = np.sqrt(np.mean(fr ** 2, axis=1)) + 1e-9
    db = 20 * np.log10(rms)
    spec = spectrum(audio)[:count]
    # spectral flux -> onsets (hits, cuts, drum hits)
    flux = np.maximum(0, np.diff(np.log1p(spec), axis=0)).sum(axis=1)
    flux = np.concatenate([[0], flux])
    flux_n = (flux - np.median(flux)) / (np.std(flux) + 1e-9)
    peaks = [i for i in range(1, count - 1) if flux_n[i] > 2.5 and flux_n[i] >= flux_n[i - 1] and flux_n[i] >= flux_n[i + 1] and db[i] > -45]
    # tempo from onset autocorrelation, 60..200 bpm
    bpm = None
    if count > 100:
        f = flux - flux.mean()
        ac = np.correlate(f, f, "full")[count - 1:]
        lo, hi = int(60 / 200 / HOP), int(60 / 60 / HOP)
        if hi < len(ac):
            lag = lo + int(np.argmax(ac[lo:hi]))
            strength = ac[lag] / (ac[0] + 1e-9)
            if strength > 0.15:
                bpm = round(60 / (lag * HOP))
    # tonal steadiness: low spectral flatness + sustained energy outside speech = music likely
    geo = np.exp(np.mean(np.log(spec + 1e-9), axis=1))
    flat = geo / (np.mean(spec, axis=1) + 1e-9)
    speech = speech_mask(audio, count)
    sounding = db > -42
    music_like = sounding & (flat < 0.25)
    if speech is not None:
        bed = music_like & ~speech
    silent_runs = runs(db < -50, int(0.6 / HOP))

    T = lambda i: watch.clock(t0 + i * HOP)  # noqa: E731
    lines = ["# Listening report", ""]
    lines.append(f"- Length: {watch.clock(len(audio) / SR)}; overall loudness {20 * np.log10(np.sqrt(np.mean(audio ** 2)) + 1e-9):.0f} dBFS, peak {20 * np.log10(np.max(np.abs(audio)) + 1e-9):.1f} dBFS"
                 + (" (CLIPPING)" if np.max(np.abs(audio)) > 0.99 else ""))
    if speech is not None:
        lines.append(f"- Speech: {speech.mean():.0%} of the time; segments: " + ", ".join(f"{T(s)}-{T(e)}" for s, e in runs(speech, 4)[:40]))
        if not speech.any():
            lines[-1] = "- Speech: none (music / effects only)"
        bg = np.percentile(db[speech], 12) if speech.any() else -90
        lines.append(f"- Music/tonal sound outside speech: {bed.mean():.0%} of the time")
        if speech.any():
            lines.append(f"- Background under the voice (quietest 12% of speech frames): {bg:.0f} dBFS -> "
                         + ("a music/noise bed is audible under the speech" if bg > -38 else "faint bed under the speech" if bg > -48 else "nothing audible under the speech"))
    lines.append(f"- Tempo: {bpm} BPM" if bpm else "- Tempo: no steady beat")
    lines.append(f"- Hits/onsets ({len(peaks)}): " + ", ".join(f"{t0 + i * HOP:.1f}s" for i in peaks[:80]))
    lines.append("- Silent gaps (>0.6 s below -50 dBFS): " + (", ".join(f"{T(s)}-{T(e)}" for s, e in silent_runs) or "none"))
    # tone balance: share of the sounding energy below 150 Hz, 150 Hz-2 kHz and above 2 kHz
    power = (spec[sounding] ** 2).sum(0) if sounding.any() else (spec ** 2).sum(0)
    hz = np.arange(power.size) * SR / 1024
    total = power.sum() + 1e-12
    low, mid, high = (power[hz < 150].sum() / total, power[(hz >= 150) & (hz < 2000)].sum() / total, power[hz >= 2000].sum() / total)
    verdict = ("BASS-HEAVY: booms mask everything; cut hits/music below ~120 Hz or lower their level" if low > 0.85
               else "thin: no weight under 150 Hz" if low < 0.08 else "balanced")
    lines.append(f"- Tone balance: low <150 Hz {low:.0%}, mid {mid:.0%}, high >2 kHz {high:.0%} -> {verdict}")
    lines += ["", "## Per second", "time | loudness dBFS | speech | music-like | hits"]
    step = int(1 / HOP)
    for s in range(0, count, step):
        sl = slice(s, s + step)
        sp = "yes" if speech is not None and speech[sl].mean() > 0.3 else ("?" if speech is None else "")
        mu = "yes" if music_like[sl].mean() > 0.4 else ""
        hits = sum(1 for p in peaks if s <= p < s + step)
        lines.append(f"{T(s)} | {db[sl].mean():.0f} | {sp} | {mu} | {hits or ''}")
    report = os.path.join(out, "listen.md")
    with open(report, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")

    # picture: waveform, spectrogram, loudness with speech/music bands
    import cv2
    M = 280  # label margin on the right
    W, H = 1600, 620
    img = np.full((H, W + M, 3), 255, np.uint8)
    xs = np.linspace(0, count - 1, W).astype(int)
    # waveform
    env = np.abs(fr).max(axis=1)
    for x, i in enumerate(xs):
        h = int(env[i] * 70)
        cv2.line(img, (x, 80 - h), (x, 80 + h), (90, 90, 90), 1)
    # spectrogram (log, up to 8 kHz)
    S = np.log1p(spec[xs].T[::-1])
    S = (255 * (S - S.min()) / (S.max() - S.min() + 1e-9)).astype(np.uint8)
    S = cv2.applyColorMap(cv2.resize(S, (W, 260)), cv2.COLORMAP_MAGMA)
    img[170:430, :W] = S
    # loudness curve + bands
    for x, i in enumerate(xs):
        y = int(600 - (max(-60, db[i]) + 60) / 60 * 140)
        cv2.circle(img, (x, y), 1, (40, 40, 200), -1)
        if speech is not None and speech[i]:
            cv2.line(img, (x, 440), (x, 452), (60, 160, 60), 1)
        if music_like[i] and not (speech is not None and speech[i]):
            cv2.line(img, (x, 454), (x, 466), (40, 140, 240), 1)
    for p in peaks:
        x = int(p / max(1, count - 1) * (W - 1))
        cv2.line(img, (x, 150), (x, 166), (0, 0, 220), 2)
    total = len(audio) / SR
    tick = max(1, int(round(total / 12)))
    for s in range(0, int(total) + 1, tick):
        x = int(s / total * (W - 1))
        cv2.line(img, (x, 0), (x, H), (210, 210, 210), 1) if s else None
        cv2.putText(img, watch.clock(t0 + s), (x + 3, 612), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (0, 0, 0), 1, cv2.LINE_AA)
    for y, text in ((14, "waveform"), (164, "hits (red)"), (184, "spectrogram 0-8 kHz"), (450, "speech (green)"), (464, "music/effects, no speech (orange)"), (480, "loudness -60..0 dBFS")):
        (tw, th), _ = cv2.getTextSize(text, cv2.FONT_HERSHEY_SIMPLEX, 0.45, 1)
        cv2.putText(img, text, (W + 10, y), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (0, 0, 0), 1, cv2.LINE_AA)
    pic = os.path.join(out, "listen.png")
    cv2.imwrite(pic, img)
    print(report)
    print(pic)


if __name__ == "__main__":
    main()
