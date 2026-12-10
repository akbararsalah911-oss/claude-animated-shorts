"""Optional step 3b. Music and sound effects under the voice.
python rt_audio.py stories/<story>.json
Reads the story's "audio" block, build/vo.wav, build/words.json and build/shots.json. Writes build/mix.wav
(voice + music + effects, music ducked under the voice, loudness set for Shorts at -14 LUFS).
Everything is synthesised here, so it needs no internet and no sample library.
A story without an "audio" block keeps the voice-only finish.

"audio": {
  "bpm": 150, "music_db": -17, "sfx_db": -8,
  "music": [["groove", "hook"], ["sneak", "nobody"], ["none", "@stopped"], ...],   # style from that moment on
  "sfx":   [["boom", "hook"], ["bark", "@dog?", -4], ["whoosh", "cuts"], ...]    # name, when, optional dB
}
A time is a number of seconds, a shot id ("clock"), a shot id plus seconds ("clock+0.4"),
or a spoken word ("@stopped", "@run#3" = the third "run"). "cuts" means every cut."""
import sys, os, json, re, subprocess
import numpy as np
from scipy import signal
from scipy.io import wavfile

HERE = os.path.dirname(os.path.abspath(__file__)); BUILD = os.path.join(HERE, "build")
SR = 44100
RNG = np.random.default_rng(7)


# ---------------------------------------------------------------- basic tools
def t_(d): return np.arange(int(d * SR)) / SR
def env(d, a=0.005, r=0.2, curve=1.0):
    t = t_(d); e = np.minimum(1, t / max(a, 1e-4)) * np.exp(-t / max(r, 1e-4)) ** curve
    return e
def lp(x, f, o=2): return signal.sosfilt(signal.butter(o, min(f, SR * 0.45), "low", fs=SR, output="sos"), x)
def hp(x, f, o=2): return signal.sosfilt(signal.butter(o, f, "high", fs=SR, output="sos"), x)
def bp(x, lo, hi, o=2): return signal.sosfilt(signal.butter(o, [lo, min(hi, SR * 0.45)], "band", fs=SR, output="sos"), x)
def noise(d): return RNG.standard_normal(int(d * SR))
def midi(n): return 440.0 * 2 ** ((n - 69) / 12)
def osc(freq, d, kind="sin"):
    """freq may be a number or an array (a sweep)."""
    n = int(d * SR); f = np.full(n, freq, float) if np.isscalar(freq) else np.asarray(freq)[:n]
    ph = np.cumsum(f) / SR
    if kind == "sin": return np.sin(2 * np.pi * ph)
    if kind == "saw": return 2 * (ph % 1) - 1
    if kind == "sq": return np.sign(np.sin(2 * np.pi * ph))
    if kind == "tri": return 2 * np.abs(2 * (ph % 1) - 1) - 1
def norm(x, peak=1.0): m = np.abs(x).max(); return x * (peak / m) if m > 0 else x
def echo(x, delay=0.11, fb=0.35, n=4):
    out = np.concatenate([x, np.zeros(int(delay * SR * n))])
    for k in range(1, n + 1): s = int(delay * SR * k); out[s:s + len(x)] += x * fb ** k
    return out


def room(x, wet=0.18):
    """Small room: a few diffuse taps of decaying noise convolved in."""
    ir = noise(0.6) * np.exp(-t_(0.6) / 0.12); ir = lp(ir, 5000); ir[0] = 0
    y = signal.fftconvolve(x, ir)[:len(x) + len(ir) - 1] * wet / 6
    y[:len(x)] += x; return y


# ---------------------------------------------------------------- instruments
def pluck(n, d=0.32, bright=1.0):          # pizzicato strings
    f = midi(n); t = t_(d); y = np.zeros_like(t)
    for k in range(1, 9): y += np.sin(2 * np.pi * f * k * t + k) / k ** 1.25 * np.exp(-t * (7 + 5 * k / bright))
    return y * np.minimum(1, t / 0.003)
def marimba(n, d=0.4):
    f = midi(n); t = t_(d)
    y = np.sin(2 * np.pi * f * t) * np.exp(-t * 7) + 0.35 * np.sin(2 * np.pi * f * 3.93 * t) * np.exp(-t * 28) + 0.12 * np.sin(2 * np.pi * f * 9.2 * t) * np.exp(-t * 60)
    return y * np.minimum(1, t / 0.002)
def tuba(n, d=0.22):                         # the "oom" of oom-pah
    f = midi(n); t = t_(d); y = osc(f, d, "saw") * 0.6 + osc(f, d, "sin")
    y = lp(y, f * 4); return y * np.minimum(1, t / 0.012) * np.exp(-t * 6) * (t < d - 0.02)
def synbass(n, d=0.18):
    f = midi(n); t = t_(d); y = lp(osc(f, d, "saw") + 0.5 * osc(f / 2, d, "sq"), 900) * np.exp(-t * 9)
    return np.tanh(y * 1.6) * np.minimum(1, t / 0.004)
def brass(notes, d=1.0, cut=1800):           # a stab chord
    t = t_(d); y = np.zeros_like(t)
    for n in notes: y += osc(midi(n) * (1 + 0.003 * RNG.standard_normal()), d, "saw")
    e = np.minimum(1, t / 0.02) * (0.55 + 0.45 * np.exp(-t * 5)) * np.minimum(1, (d - t) / 0.08)
    sweep = lp(y, cut); return np.tanh(sweep * e * 0.9)
def kick(d=0.32):
    t = t_(d); f = 48 + 110 * np.exp(-t * 30); return np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 9) + 0.2 * lp(noise(d), 2000) * np.exp(-t * 80)
def snare(d=0.2):
    t = t_(d); return 0.6 * bp(noise(d), 1500, 8000) * np.exp(-t * 22) + 0.5 * np.sin(2 * np.pi * 190 * t) * np.exp(-t * 30)
def hat(d=0.05, open_=False):
    t = t_(d); return lp(hp(noise(d), 7000), 13000) * np.exp(-t * (25 if open_ else 90))


# ---------------------------------------------------------------- sound effects
def sfx_whoosh(d=0.32, lo=300, hi=3000, up=True):
    n = noise(d); t = t_(d); out = np.zeros_like(n); steps = 12
    for i in range(steps):                           # sweep a band across the noise
        k = i / (steps - 1); c = lo * (hi / lo) ** (k if up else 1 - k)
        w = np.exp(-((t / d - k) * steps / 2.2) ** 2); out += bp(n, c * 0.7, c * 1.4) * w
    return out * np.sin(np.pi * t / d) ** 1.4
def sfx_boom(d=1.3):
    t = t_(d); f = 35 + 90 * np.exp(-t * 12); s = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 3)
    return np.tanh(1.5 * (s + 0.6 * lp(noise(d), 900) * np.exp(-t * 14)))
def sfx_thud(): return room(sfx_boom(0.7) * 0.9 + 0.5 * lp(noise(0.7), 300) * np.exp(-t_(0.7) * 25), 0.4)
def sfx_bell(d=0.9):
    t = t_(d); y = np.sin(2 * np.pi * 1180 * t) + 0.6 * np.sin(2 * np.pi * 2710 * t) + 0.3 * np.sin(2 * np.pi * 3990 * t)
    trem = 0.55 + 0.45 * np.sign(np.sin(2 * np.pi * 22 * t)); return y * trem * np.minimum(1, (d - t) / 0.15) * 0.5
def sfx_step(heavy=False):
    d = 0.09; t = t_(d); y = lp(noise(d), 700 if heavy else 1500) * np.exp(-t * 60) + 0.6 * np.sin(2 * np.pi * 90 * t) * np.exp(-t * 50)
    return y
def sfx_steps(d=1.0, hz=8.0, heavy=False):
    out = np.zeros(int(d * SR) + SR // 5)
    for i in range(int(d * hz)):
        s = sfx_step(heavy) * (0.75 + 0.25 * RNG.random()); a = int(i / hz * SR); out[a:a + len(s)] += s
    return out
def sfx_bark():
    d = 0.2; t = t_(d); f0 = 520 * np.exp(-t * 3.5) + 140
    src = osc(f0, d, "saw") + 0.4 * noise(d)
    y = bp(src, 450, 800) * 1.4 + bp(src, 1000, 1700) * 0.8 + 0.3 * bp(src, 2300, 3200)
    e = np.minimum(1, t / 0.012) * np.exp(-t * 14); return np.tanh(y * e * 2.2)
def sfx_woof2():
    a = sfx_bark(); b = sfx_bark(); out = np.zeros(len(a) + int(0.21 * SR)); out[:len(a)] += a; out[int(0.21 * SR):] += b * 0.9; return out
def sfx_siren(d=1.6):
    t = t_(d); f = np.where((t * 2.6) % 2 < 1, 960, 740).astype(float)
    f = np.convolve(f, np.ones(600) / 600, mode="same")       # glide a little between the two notes
    y = 0.6 * osc(f, d, "tri") + 0.4 * osc(f, d, "sq") * 0.3
    return lp(y, 3500) * np.minimum(1, t / 0.05) * np.minimum(1, (d - t) / 0.1)
def sfx_scratch():
    d = 0.42; t = t_(d); wob = 1 + 0.7 * np.sin(2 * np.pi * 9 * t) * np.exp(-t * 2)
    f = (900 * np.exp(-t * 5.5) + 60) * wob; y = bp(noise(d), 400, 4000) * 0.6 + osc(f, d, "saw") * 0.5
    return lp(np.tanh(2 * y), 4500) * np.minimum(1, t / 0.005) * np.minimum(1, (d - t) / 0.05) * np.exp(-t * 3)
def sfx_tick(hi=True):
    d = 0.06; t = t_(d); f = 2300 if hi else 1700
    return (np.sin(2 * np.pi * f * t) + 0.4 * np.sin(2 * np.pi * f * 2.7 * t)) * np.exp(-t * 90) + 0.3 * hp(noise(d), 3000) * np.exp(-t * 300)
def sfx_clunk():
    d = 1.4; t = t_(d); y = sum(a * np.sin(2 * np.pi * f * t) * np.exp(-t * r) for f, a, r in ((110, 1, 3), (173, 0.6, 4), (262, 0.5, 5), (419, 0.4, 7), (711, 0.25, 9)))
    return room(y * 0.8 + 0.7 * lp(noise(d), 400) * np.exp(-t * 30), 0.5)
def sfx_tock(): return sfx_tick(False)
def sfx_whip(): return sfx_whoosh(0.13, 800, 5000)
def sfx_rumble(d=2.1):
    t = t_(d); y = lp(noise(d), 160, 4) * 3 + 0.5 * sfx_steps(d, 26, True)[:int(d * SR)] + 0.25 * bp(noise(d), 300, 900) * (0.6 + 0.4 * np.sin(2 * np.pi * 3 * t))
    return y * np.minimum(1, t / 0.15) * np.minimum(1, (d - t) / 0.2)
def sfx_ding():
    d = 1.3; t = t_(d); return (np.sin(2 * np.pi * 1568 * t) + 0.5 * np.sin(2 * np.pi * 3136 * t) + 0.2 * np.sin(2 * np.pi * 4704 * t)) * np.exp(-t * 3.2) * np.minimum(1, t / 0.002)
def sfx_riser(d=1.2):
    t = t_(d); f = 200 * (8 ** (t / d)); y = bp(noise(d), 1000, 9000) * (t / d) ** 2 + 0.35 * osc(f, d, "saw") * (t / d) ** 2
    return lp(y, 9000)
def sfx_boing():
    d = 0.5; t = t_(d); f = 220 + 140 * np.sin(2 * np.pi * 14 * t) * np.exp(-t * 6); return osc(f, d, "sin") * np.exp(-t * 6)
def sfx_dun1(): return brass([48, 51, 55, 60], 0.32, 1500)
def sfx_dun3(): return brass([36, 47, 50, 53, 59], 1.5, 1100) * (1 + 0.25 * np.sin(2 * np.pi * 6 * t_(1.5)))
def sfx_gasp():
    d = 0.5; t = t_(d); y = bp(noise(d), 900, 3200) * np.minimum(1, t / 0.08) * np.exp(-t * 5); return y
def sfx_impact():
    y = norm(sfx_boom(1.1)); w = norm(sfx_whoosh(0.25, 2000, 6000, up=False)); y[:len(w)] += 0.4 * w; return y

def sfx_pop():
    d = 0.07; t = t_(d); f = 900 * np.exp(-t * 40) + 500; return osc(f, d, "sin") * np.exp(-t * 55) * np.minimum(1, t / 0.002)
def sfx_snap():                              # camera shutter for a freeze-frame
    y = np.zeros(int(0.2 * SR)); a = hp(noise(0.025), 2500) * np.exp(-t_(0.025) * 150); y[:len(a)] += a; y[int(0.07 * SR):int(0.07 * SR) + len(a)] += a * 0.7
    return y


SFX = {k[4:]: v for k, v in globals().items() if k.startswith("sfx_")}


# ---------------------------------------------------------------- music
CHORDS = [(48, [60, 64, 67]), (45, [57, 60, 64]), (41, [57, 60, 65]), (43, [55, 59, 62, 65])]   # C  Am  F  G7
MELODY = [[76, None, 79, None, 84, 83, 79, None], [81, None, 76, None, 72, None, 74, 75],
          [77, None, 81, 77, 72, None, 69, None], [74, 71, 67, None, 71, None, 74, None]]
CHASE = [(45, [69, 72, 76, 81]), (41, [65, 69, 72, 77]), (38, [62, 65, 69, 74]), (40, [64, 68, 71, 76])]   # Am F Dm E


def music(total, sections, bpm):
    """sections: list of (t0, t1, style). Notes sit on one tempo grid, so every section stays in time with the others."""
    out = np.zeros(int((total + 2) * SR)); beat = 60.0 / bpm; e8 = beat / 2

    def place(x, t, g=1.0):
        a = int(t * SR); b = min(len(out), a + len(x))
        if b > a: out[a:b] += x[:b - a] * g

    def style(t):
        for a, b, s in sections:
            if a <= t < b: return s
        return "none"

    n8 = int(total / e8) + 1
    for i in range(n8):
        t = i * e8; s = style(t); bar = i // 8; pos = i % 8; root, chord = CHORDS[bar % 4]
        if s in ("groove", "light"):
            g = 0.55 if s == "light" else 1.0
            if pos in (0, 4): place(tuba(root - 12 + (7 if pos == 4 else 0)), t, 0.9 * g)
            if pos in (2, 6):
                for n in chord: place(pluck(n, 0.18), t, 0.22 * g)
            m = MELODY[bar % 4][pos]
            if m is not None: place(marimba(m, 0.35), t, 0.45 * g); place(pluck(m - 12, 0.2), t, 0.12 * g)
            if s == "groove":
                if pos in (0, 4): place(kick(), t, 0.6)
                if pos in (2, 6): place(snare(), t, 0.3)
                place(hat(), t, 0.16 if pos % 2 else 0.09)
        elif s == "sneak":                      # bass and ticking only: "nobody knows..."
            if pos % 2 == 0: place(pluck(root - 12 + [0, 3, 7, 6][pos // 2], 0.25, 0.5), t, 0.7)
            place(hat(), t, 0.07)
        elif s == "build":                      # one note per eighth, climbing
            k = int((t - next(a for a, b, st in sections if st == "build" and a <= t < b)) / e8)
            place(pluck(55 + k, 0.2), t, 0.5); place(pluck(43 + k, 0.2, 0.6), t, 0.4)
            if pos % 2 == 0: place(kick(0.2), t, 0.25)
        elif s == "drone":
            pass
        elif s == "chase":                      # frantic: sixteenth arpeggios, kick on every beat
            root, chord = CHASE[(i // 4) % 4]
            for h in range(2):
                tt = t + h * e8 / 2; nn = chord[(i * 2 + h) % 4]; place(marimba(nn + 12, 0.15), tt, 0.35); place(pluck(nn, 0.12), tt, 0.15)
            place(synbass(root - 12 if pos % 2 == 0 else root), t, 0.55)
            if pos % 2 == 0: place(kick(), t, 0.75)
            if pos in (2, 6): place(snare(), t, 0.4)
            place(hat(), t + e8 / 2, 0.12)
    # drones are held, not on the grid
    for a, b, s in sections:
        if s == "drone":
            d = b - a; tt = t_(d); y = (osc(midi(38), d, "saw") + osc(midi(38) * 1.006, d, "saw") + 0.6 * osc(midi(50) * 0.997, d, "saw"))
            y = lp(y, 500) * np.minimum(1, tt / 0.3) * np.minimum(1, (d - tt) / 0.05) * 0.35; place(y, a)
    # hard stop at the end of every section that is followed by silence, so cuts land clean
    for a, b, s in sections:
        nxt = style(b + 1e-3)
        if nxt in ("none", "drone") and s != nxt:
            i0 = int(b * SR); fade = int(0.012 * SR); out[i0:i0 + fade] *= np.linspace(1, 0, fade)[:len(out[i0:i0 + fade])]
            j = next((a2 for a2, b2, s2 in sections if a2 > b and s2 not in ("none", "drone")), total + 2)
            out[i0 + fade:int(j * SR)] = 0
    return room(out, 0.15)[:int(total * SR)]


# ---------------------------------------------------------------- times
def resolver(shots, words):
    sid = {s["id"]: s for s in shots}

    def when(x):
        if isinstance(x, (int, float)): return float(x)
        if x.startswith("@"):
            w, _, nth = x[1:].partition("#"); nth = int(nth or 1); seen = 0
            for wd in words:
                if wd["word"].lower().strip(".,!?…") == w.lower().strip(".,!?…"):
                    seen += 1
                    if seen == nth: return wd["t0"]
            raise SystemExit(f"audio: no word {x}")
        m = re.match(r"([A-Za-z_]\w*)([+-][\d.]+)?$", x)
        if m and m.group(1) in sid: return sid[m.group(1)]["t0"] + float(m.group(2) or 0)
        raise SystemExit(f"audio: can't place {x!r}")
    return when


def db(x): return 10 ** (x / 20)


def main(story_path):
    story = json.load(open(story_path, encoding="utf-8")); A = story.get("audio")
    if not A: print("no audio block: voice only"); return
    total = float(story.get("seconds", 20))
    words = json.load(open(os.path.join(BUILD, "words.json"), encoding="utf-8"))["words"]
    shots = json.load(open(os.path.join(BUILD, "shots.json"))); when = resolver(shots, words)

    sr, vo = wavfile.read(os.path.join(BUILD, "vo.wav")); vo = vo.astype(np.float32)
    if vo.ndim > 1: vo = vo.mean(axis=1)
    vo = signal.resample_poly(vo, SR, sr) if sr != SR else vo; vo = norm(vo, 0.9)
    n = int(total * SR); vo = np.pad(vo, (0, max(0, n - len(vo))))[:n]

    secs = [(when(t), s) for s, t in A["music"]]; secs.sort()
    sections = [(a, secs[i + 1][0] if i + 1 < len(secs) else total, s) for i, (a, s) in enumerate(secs)]
    mus = norm(music(total, sections, A.get("bpm", 150)), 1.0)

    fx = np.zeros(n + SR * 3)
    cues = []
    for c in A["sfx"]:
        name, at = c[0], c[1]; g = c[2] if len(c) > 2 else 0.0
        if at == "cuts": times = [s["t0"] for s in shots[1:]]
        elif at == "cards":                                     # every caption card as it pops on
            sys.path.insert(0, HERE); from rt_finish import cards
            times = [c[0]["t0"] - 0.04 for c in cards(words)]
        else: times = [when(at)]
        for t in times: cues.append((t, name, g))
    for t, name, g in cues:
        x = norm(SFX[name]()) * db(g); a = max(0, int(t * SR)); fx[a:a + len(x)] += x[:len(fx) - a]
    fx = fx[:n]

    # duck the music under the voice (fast attack, slow release), a touch less under the effects
    def follower(x, att=0.01, rel=0.25):
        e = np.abs(x); e = signal.sosfilt(signal.butter(1, 12, "low", fs=SR, output="sos"), e)
        return np.clip(e / (e.max() + 1e-9) * 3.0, 0, 1)
    duck = 1 - 0.5 * follower(vo)
    if os.environ.get("RT_STEMS"):
        r = lambda x: 20 * np.log10(np.sqrt(np.mean(x[np.abs(x) > 1e-4] ** 2)) + 1e-9)
        print("stem rms dB  voice %.1f  music %.1f  fx %.1f" % (r(vo), r(mus * db(A.get('music_db', -17)) * duck * 4), r(fx * db(A.get('sfx_db', -8)) * 0.9)))
    mix = vo + mus * db(A.get("music_db", -17)) * duck * 4 + fx * db(A.get("sfx_db", -8)) * 0.9
    mix = np.tanh(mix * 0.9) / 0.9                 # soft limit
    st = np.stack([mix, mix], 1)
    # widen the music and effects a little
    side = (mus * db(A.get("music_db", -17)) * duck * 4)
    side = side - np.roll(side, int(0.012 * SR)); st[:, 0] += side * 0.15; st[:, 1] -= side * 0.15
    raw = os.path.join(BUILD, "mix_raw.wav"); out = os.path.join(BUILD, "mix.wav")
    wavfile.write(raw, SR, (norm(st, 0.95) * 32767).astype(np.int16))
    subprocess.check_call(["ffmpeg", "-v", "error", "-y", "-i", raw, "-af", "loudnorm=I=-14:TP=-1.5:LRA=9", "-ar", str(SR), out])
    os.remove(raw)
    print(f"wrote {out}  ({len(cues)} effects, {len(sections)} music sections)")


if __name__ == "__main__":
    main(os.path.join(HERE, sys.argv[1]) if not os.path.isabs(sys.argv[1]) else sys.argv[1])
