"""Synthesizes every sound effect + the music bed from scratch (numpy only, no samples = no copyright).

python tools/sfx.py [out_dir]     -> assets/sfx/*.wav
"""
import os
import sys
import wave

import numpy as np

SR = 44100
rng = np.random.default_rng(7)
OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.dirname(__file__)), "assets", "sfx")


def t(sec):
    return np.arange(int(sec * SR)) / SR


def noise(sec):
    return rng.standard_normal(int(sec * SR))


def band(x, lo=None, hi=None):
    """Brick-ish FFT band filter with soft edges."""
    f = np.fft.rfftfreq(len(x), 1 / SR)
    X = np.fft.rfft(x)
    m = np.ones_like(f)
    if lo:
        m *= 1 / (1 + (lo / np.maximum(f, 1e-3)) ** 4)
    if hi:
        m *= 1 / (1 + (f / hi) ** 4)
    return np.fft.irfft(X * m, len(x))


def env(n, attack=0.005, decay=1.0, sec=None):
    tt = np.arange(n) / SR
    a = np.clip(tt / max(attack, 1e-4), 0, 1)
    return a * np.exp(-tt / decay)


def norm(x, peak=0.9):
    return x / (np.max(np.abs(x)) + 1e-9) * peak


def fade(x, fin=0.01, fout=0.05):
    n = len(x)
    i, o = int(fin * SR), int(fout * SR)
    if i:
        x[:i] *= np.linspace(0, 1, i)
    if o:
        x[-o:] *= np.linspace(1, 0, o)
    return x


def pad(x, sec):
    out = np.zeros(int(sec * SR))
    out[:min(len(x), len(out))] = x[:len(out)]
    return out


def save(name, x, stereo_width=0.0):
    os.makedirs(OUT, exist_ok=True)
    x = np.clip(x, -1, 1)
    if stereo_width:
        d = int(stereo_width * SR)
        l, r = x, np.concatenate([np.zeros(d), x[:-d]]) if d else x
    else:
        l = r = x
    data = (np.stack([l, r], 1) * 32767).astype(np.int16)
    with wave.open(os.path.join(OUT, name + ".wav"), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(data.tobytes())
    print(f"  {name}.wav {len(x) / SR:.2f}s")


# ------------------------------------------------------------------ effects
def crack():
    """Lightning strike: a white-hot snap, a sizzling tail, then a huge rolling rumble."""
    n = int(4.5 * SR)
    snap = band(noise(0.09), lo=900) * env(int(0.09 * SR), 0.0005, 0.02)
    sizzle = band(noise(0.6), lo=2500) * env(int(0.6 * SR), 0.001, 0.18)
    sizzle *= (rng.random(len(sizzle)) > 0.55)
    rumble = band(np.cumsum(noise(4.5)) * 0.02, lo=25, hi=260)
    rumble *= env(n, 0.03, 1.4) * (0.6 + 0.4 * np.abs(band(noise(4.5), hi=4) * 6).clip(0, 1.5))
    out = 0.45 * norm(rumble)
    out[:len(snap)] += norm(snap)
    out[:len(sizzle)] += 0.4 * norm(sizzle)
    return fade(norm(out, 0.95), 0, 0.4)


def thunder_far(sec=4.0):
    n = int(sec * SR)
    r = band(np.cumsum(noise(sec)) * 0.02, lo=20, hi=160)
    r *= np.sin(np.pi * np.arange(n) / n) ** 1.5 * (0.5 + 0.5 * np.abs(band(noise(sec), hi=3) * 6).clip(0, 1))
    return fade(norm(r, 0.8), 0.2, 0.6)


def zap(sec=1.2):
    """Electric buzz: 120 Hz mains-like square + random crackle, wobbling."""
    tt = t(sec)
    hum = np.sign(np.sin(2 * np.pi * 120 * tt)) * 0.5 + np.sin(2 * np.pi * 240 * tt) * 0.3
    hum = band(hum, hi=3000) * (0.7 + 0.3 * np.sin(2 * np.pi * 13 * tt))
    cr = band(noise(sec), lo=1500) * (rng.random(len(tt)) > 0.985) * 6
    cr = band(cr, hi=9000)
    out = 0.6 * norm(hum) + 0.7 * norm(cr)
    return fade(norm(out, 0.85), 0.01, 0.15)


def crackle(sec=3.0):
    """Sustained arcing over skin: dense random snaps."""
    tt = t(sec)
    clicks = (rng.random(len(tt)) > 0.992).astype(float) * rng.uniform(0.3, 1, len(tt))
    k = np.exp(-np.arange(int(0.004 * SR)) / (0.0008 * SR))
    snaps = np.convolve(clicks * noise(sec), k, mode="same")
    buzz = band(np.sign(np.sin(2 * np.pi * 90 * tt)), hi=1200) * 0.15
    out = band(snaps, lo=1200) + buzz * (0.6 + 0.4 * np.sin(2 * np.pi * 7 * tt))
    return fade(norm(out, 0.8), 0.05, 0.3)


def whoosh(sec=0.8, up=True):
    n = int(sec * SR)
    x = noise(sec)
    out = np.zeros(n)
    seg = 2048
    for i in range(0, n, seg):  # sweep a band through the noise
        p = i / n
        c = 300 + 3500 * (p if up else 1 - p)
        out[i:i + seg] = band(x[i:i + seg], lo=c * 0.6, hi=c * 1.6)
    out *= np.sin(np.pi * np.arange(n) / n) ** 2
    return norm(out, 0.7)


def hiss_pop():
    """Steam blast + two shoe pops."""
    h = band(noise(1.6), lo=3000) * env(int(1.6 * SR), 0.02, 0.6)
    out = 0.6 * norm(h)
    for at in (0.02, 0.09):
        tt = t(0.15)
        p = np.sin(2 * np.pi * (180 - 600 * tt) * tt) * env(len(tt), 0.001, 0.03)
        i = int(at * SR)
        out[i:i + len(p)] += norm(p)
    return fade(norm(out, 0.9), 0, 0.3)


def heartbeat_stop(sec=3.4, stop=1.7):
    """Lub-dub + ECG beeps until `stop`, a zap, then a flatline tone."""
    n = int(sec * SR)
    out = np.zeros(n)

    def thump(f0, dur=0.13):
        tt = t(dur)
        return np.sin(2 * np.pi * f0 * tt * (1 - 0.4 * tt / dur)) * env(len(tt), 0.004, 0.04)

    def beep(dur=0.09, f=1000):
        tt = t(dur)
        return np.sin(2 * np.pi * f * tt) * 0.25 * fade(np.ones(len(tt)), 0.005, 0.02)

    period = 0.8
    b = 0.05
    while b < stop - 0.2:
        for off, f0, a in ((0, 55, 1.0), (0.24, 48, 0.7)):
            i = int((b + off) * SR)
            x = thump(f0) * a
            out[i:i + len(x)] += x[:n - i]
        i = int(b * SR)
        x = beep()
        out[i:i + len(x)] += x[:n - i]
        b += period
    z = zap(0.35) * 0.5
    i = int(stop * SR)
    out[i:i + len(z)] += z[:n - i]
    i = int((stop + 0.4) * SR)
    flat = np.sin(2 * np.pi * 1000 * t(sec - stop - 0.4)) * 0.22
    out[i:i + len(flat)] += fade(flat, 0.01, 0.2)
    return norm(out, 0.85)


def boom_ring(sec=3.0, at=0.0):
    """Thunder boom straight into the ear, then muffled world + tinnitus ring."""
    n = int(sec * SR)
    b = band(np.cumsum(noise(1.6)) * 0.03, lo=20, hi=200) * env(int(1.6 * SR), 0.003, 0.5)
    snap = band(noise(0.05), lo=500) * env(int(0.05 * SR), 0.0005, 0.015)
    out = np.zeros(n)
    i = int(at * SR)
    out[i:i + len(b)] += norm(b)[:n - i]
    out[i:i + len(snap)] += 0.7 * norm(snap)[:n - i]
    rt = t(sec - at - 0.15)
    ring = np.sin(2 * np.pi * 4200 * rt) * 0.12 * np.clip(rt / 0.3, 0, 1) * np.exp(-rt / 2.5)
    j = i + int(0.15 * SR)
    out[j:j + len(ring)] += ring[:n - j]
    return fade(norm(out, 0.95), 0, 0.3)


def thud():
    tt = t(0.6)
    x = np.sin(2 * np.pi * (70 - 30 * tt) * tt) * env(len(tt), 0.002, 0.12)
    x += 0.3 * band(noise(0.6), hi=900) * env(len(tt), 0.001, 0.05)
    return norm(x, 0.9)


def shimmer(sec=4.0):
    """Eerie rising shimmer for the fern patterns spreading."""
    tt = t(sec)
    out = np.zeros(len(tt))
    for k, f in enumerate((660, 880, 990, 1320, 1760)):
        out += np.sin(2 * np.pi * f * tt * (1 + 0.02 * tt) + k) * (0.5 + 0.5 * np.sin(2 * np.pi * (0.7 + k * 0.3) * tt))
    out *= np.clip(tt / sec, 0, 1) ** 1.5
    return fade(norm(out, 0.5), 0.2, 0.5)


def chime():
    """Hopeful major chime for the 'survive' ending."""
    tt = t(2.5)
    out = np.zeros(len(tt))
    for k, f in enumerate((523.25, 659.25, 783.99, 1046.5)):
        d = int(k * 0.07 * SR)
        seg = np.sin(2 * np.pi * f * tt[:len(tt) - d]) * np.exp(-tt[:len(tt) - d] / 0.9)
        seg += 0.3 * np.sin(2 * np.pi * 2 * f * tt[:len(tt) - d]) * np.exp(-tt[:len(tt) - d] / 0.4)
        out[d:] += seg
    return fade(norm(out, 0.6), 0.002, 0.3)


def rain(sec=12.0):
    """Loopable rain bed: filtered noise + random droplets."""
    x = band(noise(sec), lo=400, hi=9000) * 0.5
    drops = (rng.random(int(sec * SR)) > 0.9985) * rng.uniform(0.2, 1, int(sec * SR))
    k = np.sin(2 * np.pi * 2500 * t(0.01)) * np.exp(-np.arange(int(0.01 * SR)) / (0.002 * SR))
    x += np.convolve(drops, k, mode="same") * 0.6
    n = len(x)
    xf = int(0.5 * SR)  # crossfade the ends so it loops
    x[:xf] = x[:xf] * np.linspace(0, 1, xf) + x[-xf:] * np.linspace(1, 0, xf)
    return norm(x[:n - xf], 0.6)


def music(sec=56.0, bpm=96):
    """Dark, tense pulse: detuned low drone + ticking pulse + rising tension; brighter in the last 6s."""
    tt = t(sec)
    n = len(tt)
    beat = 60 / bpm
    prog = [55.0, 55.0, 43.65, 49.0]  # A, A, F, G  (low)
    bar = beat * 4
    root = np.array([prog[int(x // bar) % 4] for x in tt[::512]])
    root = np.repeat(root, 512)[:n]
    ph = 2 * np.pi * np.cumsum(root) / SR
    drone = sum(np.sin(ph * m * (1 + d)) / m for m in (1, 2, 3, 4) for d in (-0.003, 0.003))
    drone = band(drone, hi=900) * 0.5
    # pulse: short filtered plucks on every 8th note
    pulse = np.zeros(n)
    step = beat / 2
    pl = int(0.18 * SR)
    pt = np.arange(pl) / SR
    k = 0
    while k * step < sec:
        i = int(k * step * SR)
        f = prog[int((k * step) // bar) % 4] * 4 * (1.5 if k % 4 == 2 else 1)
        s = np.sign(np.sin(2 * np.pi * f * pt)) * np.exp(-pt / 0.05)
        pulse[i:i + pl] += s[:n - i] * (1.0 if k % 2 == 0 else 0.6)
        k += 1
    pulse = band(pulse, hi=2200) * 0.22
    # soft kick on beats
    kick = np.zeros(n)
    kt = t(0.25)
    kk = np.sin(2 * np.pi * (90 * np.exp(-kt * 18) + 40) * kt) * np.exp(-kt / 0.08)
    k = 0
    while k * beat < sec:
        i = int(k * beat * SR)
        kick[i:i + len(kk)] += kk[:n - i]
        k += 1
    swell = 0.6 + 0.4 * np.clip(tt / (sec - 8), 0, 1)
    out = (drone + pulse + 0.35 * kick) * swell
    end = sec - 6  # resolve: major pad, pulse drops out
    m = tt > end
    w = np.clip((tt - end) / 1.5, 0, 1)
    pad_ = sum(np.sin(2 * np.pi * f * tt) for f in (220, 277.18, 329.63, 440)) * 0.12
    out = out * (1 - 0.7 * w) + pad_ * w * m
    return fade(norm(out, 0.8), 0.5, 2.5)


if __name__ == "__main__":
    print("synthesizing into", OUT)
    save("crack", crack())
    save("thunder_far", thunder_far(), 0.012)
    save("zap", zap())
    save("crackle", crackle(), 0.008)
    save("whoosh", whoosh())
    save("whoosh_down", whoosh(0.7, up=False))
    save("hiss_pop", hiss_pop())
    save("heartbeat_stop", heartbeat_stop())
    save("boom_ring", boom_ring())
    save("thud", thud())
    save("shimmer", shimmer())
    save("chime", chime())
    save("rain", rain(), 0.01)
    save("music", music(), 0.015)
