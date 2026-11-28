"""sound.py: the soundtrack for a film3d (or any render.mjs) film, made from its events, with no samples and no network.

    python sound.py plan.json out.wav

plan.json:
{
  "duration": 24, "events": "video.mp4.events.json",           # render.mjs writes <out>.events.json
  "vo": [{"file": "vo1.wav", "at": 0.15, "gain": 0}],           # voice lines (edge-tts: python -m edge_tts --voice tr-TR-AhmetNeural ...)
  "music": [
    {"kind": "pad",   "from": 3.1, "to": 13.3, "chords": [[57,64,67,71],[53,60,64,69]], "bar": 2.4, "gain": -20},
    {"kind": "pluck", "from": 13.3, "to": 16.3, "chords": [[60,64,67,72]], "step": 0.2, "gain": -16},
    {"kind": "riser", "from": 16.3, "to": 18.85, "gain": -14},
    {"kind": "hit",   "at": 18.85, "gain": -6}
  ],
  "ambience": [{"kind": "rain", "from": 3.1, "to": 24, "gain": -34}],
  "sfx": {"key": -14, "space": -16, "ret": -12, "whip": -12}      # per event type, dB; missing type = silent
}
Event types it voices: key (typewriter strike), space, ret (bell + carriage zip), whip (whoosh), hit, click.
An event may carry "gain" (dB, added to its type's level), e.g. a physics contact's impulse mapped to -18..0.
Music and ambience duck 8 dB under the voice. Master: soft clip, peak -1 dBFS.
"""
import json, sys, os
import numpy as np
import soundfile as sf
from scipy.signal import butter, sosfilt

SR = 48000
rng = np.random.default_rng(7)
db = lambda g: 10 ** (g / 20)
mtof = lambda m: 440 * 2 ** ((m - 69) / 12)


def bp(x, lo, hi, order=2):
    return sosfilt(butter(order, [lo, hi], 'bandpass', fs=SR, output='sos'), x)


def lp(x, f, order=2):
    return sosfilt(butter(order, f, 'lowpass', fs=SR, output='sos'), x)


def hp(x, f, order=2):
    return sosfilt(butter(order, f, 'highpass', fs=SR, output='sos'), x)


def put(buf, x, at, gain=1.0):
    i = int(at * SR)
    if i >= len(buf): return
    if i < 0: x, i = x[-i:], 0
    n = min(len(x), len(buf) - i)
    buf[i:i + n] += x[:n] * gain


def env(n, a, d):  # attack/decay seconds, exponential decay
    t = np.arange(n) / SR
    return np.minimum(1, t / max(a, 1e-4)) * np.exp(-t / max(d, 1e-4))


# ---------- sfx ----------
def key_strike(r):
    n = int(0.16 * SR)
    noise = rng.standard_normal(n)
    click = bp(noise, 2200 * r, 7000) * env(n, 0.0004, 0.012) * 1.1
    thunk = np.sin(2 * np.pi * (150 * r) * np.arange(n) / SR) * env(n, 0.001, 0.03) * 0.8
    ring = sum(np.sin(2 * np.pi * f * r * np.arange(n) / SR) * a for f, a in [(2100, .12), (3420, .08), (5150, .05)]) * env(n, 0.001, 0.05)
    slap = bp(noise, 600, 1800) * env(n, 0.0008, 0.02) * 0.5
    return click + thunk + ring + slap


def space_strike():
    n = int(0.18 * SR)
    return bp(rng.standard_normal(n), 300, 2500) * env(n, 0.001, 0.025) + np.sin(2 * np.pi * 95 * np.arange(n) / SR) * env(n, 0.001, 0.05) * 0.9


def bell():
    n = int(1.6 * SR); t = np.arange(n) / SR
    return sum(np.sin(2 * np.pi * f * t) * a * np.exp(-t / d) for f, a, d in [(2637, .5, .9), (5274, .2, .45), (7911, .1, .25), (3950, .12, .6)])


def zip_return():  # carriage ratchet: clicks slowing down over 0.38 s
    out = np.zeros(int(0.5 * SR))
    for k in range(9):
        tt = 0.38 * (1 - (1 - k / 9) ** 1.6)
        put(out, key_strike(0.7 + 0.05 * rng.random()) * 0.35, tt)
    n = len(out)
    out += bp(rng.standard_normal(n), 400, 3000) * env(n, 0.02, 0.2) * 0.15
    return out


def whoosh(length=0.5):
    n = int(length * SR); t = np.linspace(0, 1, n)
    x = rng.standard_normal(n)
    out = np.zeros(n)
    for i in range(0, n, 2400):  # sweeping band, block by block
        k = i / n; c = 300 + 3500 * np.sin(np.pi * k) ** 2
        seg = x[i:i + 2400]
        out[i:i + len(seg)] = bp(seg, c * 0.6, c * 1.6)
    return out * np.sin(np.pi * t) ** 2 * 1.4


def hit():
    n = int(2.2 * SR); t = np.arange(n) / SR
    f = 30 + 40 * np.exp(-t / 0.12)
    sub = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t / 0.7)
    crash = hp(rng.standard_normal(n), 3000) * np.exp(-t / 0.5) * 0.35
    body = bp(rng.standard_normal(n), 120, 900) * np.exp(-t / 0.12) * 0.6
    return sub + crash + body


def click():
    n = int(0.05 * SR)
    return bp(rng.standard_normal(n), 1500, 6000) * env(n, 0.0005, 0.008)


# ---------- music ----------
def saw(f, n, det=0.0):
    t = np.arange(n) / SR
    return 2 * ((t * f * (1 + det)) % 1) - 1


def pad(m, buf):
    a, b = m['from'], m['to']; bar = m.get('bar', 2.4); chords = m['chords']
    t0 = a; k = 0
    while t0 < b - 0.05:
        dur = min(bar, b - t0) + 0.9
        n = int(dur * SR)
        x = np.zeros(n)
        for note in chords[k % len(chords)]:
            f = mtof(note)
            for d in (-0.004, 0, 0.005):
                x += saw(f, n, d) * 0.12
        x = lp(x, 900 + 500 * np.sin(k), 2)
        e = np.minimum(1, np.arange(n) / (0.5 * SR)) * np.minimum(1, (n - np.arange(n)) / (0.9 * SR))
        put(buf, x * e, t0, db(m.get('gain', -20)))
        t0 += bar; k += 1


def pluck_note(f, dur=0.6):  # Karplus-Strong
    n = int(dur * SR); p = max(2, int(SR / f))
    y = np.zeros(n); y[:p] = rng.uniform(-1, 1, p)
    for i in range(p, n):
        y[i] = 0.996 * 0.5 * (y[i - p] + y[i - p - 1])
    return y


def pluck(m, buf):
    step = m.get('step', 0.2); chords = m['chords']; t = m['from']; i = 0
    while t < m['to'] - 0.05:
        ch = chords[(i // 8) % len(chords)]
        note = ch[[0, 2, 1, 3, 2, 1, 3, 2][i % 8] % len(ch)] + (12 if i % 4 == 3 else 0)
        put(buf, pluck_note(mtof(note)), t, db(m.get('gain', -16)) * (1.0 if i % 2 == 0 else 0.7))
        if i % 4 == 0:
            put(buf, np.sin(2 * np.pi * mtof(ch[0] - 24) * np.arange(int(0.35 * SR)) / SR) * env(int(0.35 * SR), 0.005, 0.15), t, db(m.get('gain', -16)) * 0.9)
        t += step; i += 1


def riser(m, buf):
    n = int((m['to'] - m['from']) * SR); t = np.linspace(0, 1, n)
    f = 180 * 2 ** (t * 3)
    tone = np.sin(2 * np.pi * np.cumsum(f) / SR) * 0.4 + np.sin(2 * np.pi * np.cumsum(f * 1.5) / SR) * 0.2
    noise = np.zeros(n); x = rng.standard_normal(n)
    for i in range(0, n, 2400):
        c = 400 + 6000 * (i / n) ** 2
        noise[i:i + 2400] = bp(x[i:i + 2400], c * 0.7, min(c * 1.5, 20000))
    put(buf, (tone + noise * 0.8) * t ** 2.2, m['from'], db(m.get('gain', -14)))


def rain(m, buf):
    n = int((m['to'] - m['from']) * SR)
    w = rng.standard_normal(n)
    pink = lp(w, 2500, 1) * 0.6 + lp(w, 600, 1) * 0.6
    drops = np.zeros(n)
    for _ in range(int(n / SR * 40)):
        i = rng.integers(0, n - 2000)
        drops[i:i + 1200] += bp(rng.standard_normal(1200), 2500, 8000) * env(1200, 0.0003, 0.004) * rng.uniform(0.1, 0.5)
    fade = np.minimum(1, np.arange(n) / (1.0 * SR)) * np.minimum(1, (n - np.arange(n)) / (1.0 * SR))
    put(buf, (pink + drops) * fade, m['from'], db(m.get('gain', -34)))


def main(plan_path, out):
    P = json.load(open(plan_path, encoding='utf8'))
    base = os.path.dirname(os.path.abspath(plan_path))
    D = P['duration']; N = int((D + 0.5) * SR)
    sfxb, mus, amb, vo = (np.zeros(N) for _ in range(4))
    ev = json.load(open(os.path.join(base, P['events']), encoding='utf8')) if P.get('events') else []
    ev = ev.get('events', ev) if isinstance(ev, dict) else ev
    G = P.get('sfx', {})
    for e in ev:
        ty, t = e['type'], e['t']
        if ty not in G: continue
        g = db(G[ty] + e.get('gain', 0))
        if ty == 'key': put(sfxb, key_strike(0.9 + 0.2 * rng.random()), t, g * (0.8 + 0.4 * rng.random()))
        elif ty == 'space': put(sfxb, space_strike(), t, g)
        elif ty == 'ret': put(sfxb, bell(), t - 0.05, g * 0.8); put(sfxb, zip_return(), t + 0.02, g)
        elif ty == 'whip': w = whoosh(0.5); put(sfxb, w, t - 0.25, g)
        elif ty == 'hit': put(sfxb, hit(), t, g)
        elif ty == 'click': put(sfxb, click(), t, g)
    for m in P.get('music', []):
        {'pad': pad, 'pluck': pluck, 'riser': riser, 'hit': lambda m, b: put(b, hit(), m['at'], db(m.get('gain', -6)))}[m['kind']](m, mus)
    for a in P.get('ambience', []):
        rain(a, amb)
    for v in P.get('vo', []):
        x, sr = sf.read(os.path.join(base, v['file']))
        if x.ndim > 1: x = x.mean(1)
        if sr != SR: x = np.interp(np.arange(int(len(x) * SR / sr)) * sr / SR, np.arange(len(x)), x)
        x = x / (np.abs(x).max() + 1e-9) * 0.9
        put(vo, x, v['at'], db(v.get('gain', 0)))
    # duck music + ambience under the voice
    venv = np.convolve(np.abs(vo), np.ones(int(0.05 * SR)) / (0.05 * SR), 'same')
    venv = np.convolve((venv > 0.02).astype(float), np.ones(int(0.25 * SR)) / (0.25 * SR), 'same')
    duck = 1 - (1 - db(-8)) * np.clip(venv, 0, 1)
    mix = vo + sfxb + (mus + amb) * duck
    mix = np.tanh(mix * 1.2) / np.tanh(1.2)
    mix = mix / (np.abs(mix).max() + 1e-9) * db(-1)
    sf.write(out, np.stack([mix, mix], 1)[: int(D * SR)], SR, subtype='PCM_24')
    print('wrote', out, f'{D}s')


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2])
