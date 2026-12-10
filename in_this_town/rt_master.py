"""Optional step 5. Master: the finished short at 2160x3840 with an edit-room pass on top.
python rt_master.py stories/<story>.json [--out output/name.mp4] [--scale 1.0] [--from 0 --to 20]
Reads build/frames (or RT_FRAMES) at the story's fps, build/words.json, build/shots.json and build/mix.wav (else vo.wav).

What it adds over rt_finish.py, all driven by the story's "master" block:
  - one high-quality resample from the render size to 2160x3840 (Lanczos plus a light unsharp mask; this is an upscale,
    it sharpens edges but cannot invent detail that was never rendered)
  - time remapping inside a shot: "freeze" holds a frame on a word, "ramp" slows a shot down then speeds it up
    (or the reverse); every shot still starts and ends on its own cut, so the picture stays on the voice
  - a different transition into each shot: whip (sideways or vertical), zoom blur, glitch, spin, flash or a clean cut
  - captions word by word in bold yellow with a thick black edge: each word pops in as it is spoken,
    the spoken word bounces, chosen words come in bigger and tilted, and captions ride the camera shake
  - zooms, punch-ins and shake from fx ("zoom", "shake", "punch_words"), the speed lines and flashes of rt_finish.py

"master": {
  "freeze": [["@too", 0.22], ["@stopped", 0.3]],       # word (or time), how long the picture holds
  "ramp":   {"stampede": "slowfast", "atme": "fastslow"},
  "transitions": {"late": "whip_h", "clock": "zoom", ...},   # whip_h whip_v zoom glitch spin flash cut
  "emphasis": ["never", "run", "dog", "stopped", ...]   # caption words that come in big
}"""
import sys, os, json, re, math, subprocess
import numpy as np, cv2
from PIL import Image, ImageDraw, ImageFont
from rt_finish import grade, speed_lines, cards, word_time

HERE = os.path.dirname(os.path.abspath(__file__)); BUILD = os.path.join(HERE, "build")
FONT = next((f for f in (r"C:\Windows\Fonts\seguibl.ttf", "/usr/share/fonts/opentype/inter/Inter-Black.otf",
                         "/usr/share/fonts/opentype/inter/Inter-ExtraBold.otf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf") if os.path.exists(f)), "DejaVuSans-Bold.ttf")
YELLOW = (255, 226, 0)


def ease_out(k): return 1 - (1 - min(1.0, max(0.0, k))) ** 3
def back_out(k, s=1.7):
    k = min(1.0, max(0.0, k)) - 1; return 1 + (s + 1) * k ** 3 + s * k ** 2


# ---------------------------------------------------------------- time
class Remap:
    """Out-time -> source-time. Each shot maps [t0, t1] onto itself."""
    def __init__(self, shots, words, M):
        self.shots = shots; self.freezes = []
        for ref, d in M.get("freeze", []):
            tf = word_time(words, ref) if isinstance(ref, str) else float(ref)
            if tf is not None: self.freezes.append((tf + 0.04, d))
        self.ramp = M.get("ramp", {})

    def shot(self, t):
        return next((i for i, s in enumerate(self.shots) if s["t0"] <= t < s["t1"]), len(self.shots) - 1)

    def __call__(self, t):
        """Returns (source time, frozen?)."""
        s = self.shots[self.shot(t)]; a, b = s["t0"], s["t1"]; u = (t - a) / max(1e-6, b - a)
        r = self.ramp.get(s["id"])
        if r == "slowfast": u = 0.45 * u + 0.55 * u * u
        elif r == "fastslow": u = 1.55 * u - 0.55 * u * u
        src = a + u * (b - a)
        for tf, d in self.freezes:
            if a <= tf < b and b - tf > d + 0.05:
                if t < tf: break
                if t < tf + d: return tf, True
                return tf + (t - tf - d) * (b - tf) / (b - tf - d), False
        return src, False

    def freeze_k(self, t):
        for tf, d in self.freezes:
            if tf <= t < tf + d: return (t - tf) / d, tf
        return None, None


# ---------------------------------------------------------------- captions
class Captions:
    def __init__(self, words, W, H, total, emphasis):
        self.W, self.H = W, H; self.size = int(W * 0.088); self.cards = cards(words)
        self.emph = {re.sub(r"[^a-z']", "", e.lower()) for e in emphasis}; self.sprites = {}; self.times = []
        for i, c in enumerate(self.cards):
            t0 = c[0]["t0"] - 0.04; t1 = self.cards[i + 1][0]["t0"] - 0.04 if i + 1 < len(self.cards) else total
            self.times.append((t0, min(t1, c[-1]["t1"] + 0.5)))

    def clean(self, w): return re.sub(r"[.,…]+$", "", w["word"])
    def is_emph(self, w): return re.sub(r"[^a-z']", "", w["word"].lower()) in self.emph

    def sprite(self, text, big):
        key = (text, big)
        if key in self.sprites: return self.sprites[key]
        size = int(self.size * (1.3 if big else 1.0)); f = ImageFont.truetype(FONT, size); sw = max(6, int(size * 0.15))
        w = int(f.getlength(text)) + sw * 2 + 30; h = int(size * 1.45) + sw * 2
        img = Image.new("RGBA", (w, h), (0, 0, 0, 0)); d = ImageDraw.Draw(img); x, y = sw + 12, sw
        d.text((x + size * 0.05, y + size * 0.08), text, font=f, fill=(0, 0, 0, 170), stroke_width=sw, stroke_fill=(0, 0, 0, 170))
        d.text((x, y), text, font=f, fill=YELLOW + (255,), stroke_width=sw, stroke_fill=(0, 0, 0, 255))
        a = np.asarray(img).astype(np.float32) / 255.0; a[..., :3] = a[..., 2::-1].copy()   # to BGR
        self.sprites[key] = (a, f.getlength(text)); return self.sprites[key]

    def blit(self, frame, a, cx, cy, sc, rot):
        if sc <= 0.03: return
        h, w = a.shape[:2]
        M = cv2.getRotationMatrix2D((w / 2, h / 2), rot, sc); ow, oh = int(w * sc * 1.25) + 4, int(h * sc * 1.25) + 4
        M[0, 2] += ow / 2 - w / 2; M[1, 2] += oh / 2 - h / 2
        s = cv2.warpAffine(a, M, (ow, oh), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=(0, 0, 0, 0))
        x0, y0 = int(cx - ow / 2), int(cy - oh / 2); x1, y1 = max(0, x0), max(0, y0); x2, y2 = min(self.W, x0 + ow), min(self.H, y0 + oh)
        if x2 <= x1 or y2 <= y1: return
        sub = s[y1 - y0:y2 - y0, x1 - x0:x2 - x0]; al = sub[..., 3:4]; reg = frame[y1:y2, x1:x2]
        reg[:] = reg * (1 - al) + sub[..., :3] * 255.0 * al

    def draw(self, frame, t, shake=(0.0, 0.0)):
        for ci, (t0, t1) in enumerate(self.times):
            if not (t0 <= t < t1): continue
            c = self.cards[ci]; items = [(self.clean(w), self.is_emph(w), w) for w in c]
            spr = [self.sprite(tx, big) for tx, big, _ in items]
            widths = [tw for _, tw in spr]
            lines = [[]]; lw = 0                          # wrap at 86% of the width
            for i, wd in enumerate(widths):
                if lines[-1] and lw + wd > self.W * 0.86: lines.append([]); lw = 0
                lines[-1].append(i); lw += wd + self.size * 0.42
            lh = self.size * 1.22; cy0 = self.H * 0.735 - (len(lines) - 1) * lh / 2 + shake[1] * 0.35
            age_card = t - t0; out_k = max(0.0, (t - (t1 - 0.06)) / 0.06)
            for li, ln in enumerate(lines):
                total_w = sum(widths[i] for i in ln) + self.size * 0.42 * (len(ln) - 1); x = self.W / 2 - total_w / 2 + shake[0] * 0.35
                for i in ln:
                    tx, big, w = items[i]; cx = x + widths[i] / 2; x += widths[i] + self.size * 0.42
                    appear = w["t0"] - 0.05
                    if t < appear and i > 0: continue                 # words pop on as they are said
                    k = (t - appear) / 0.16 if i > 0 else max((t - appear) / 0.16, age_card / 0.12)
                    sc = back_out(k) if k < 1 else 1.0
                    speaking = w["t0"] - 0.03 <= t < w["t1"] + 0.03
                    if speaking: sc *= 1.0 + 0.07 * math.sin(min(1.0, (t - w["t0"]) / max(0.08, w["t1"] - w["t0"])) * math.pi)
                    rot = (-5.0 + 1.5 * math.sin(t * 9)) if big else 0.0
                    dy = -self.size * 0.12 * math.sin(min(1.0, max(0.0, (t - w["t0"]) / 0.18)) * math.pi) if speaking else 0.0
                    pass
                    self.blit(frame, spr[i][0], cx, cy0 + li * lh + dy, sc, rot)
            return


# ---------------------------------------------------------------- transitions
def radial_blur(f, cx, cy, amount, n=6):
    acc = f.copy(); h, w = f.shape[:2]
    for i in range(1, n):
        s = 1 + amount * i / n; M = cv2.getRotationMatrix2D((cx, cy), 0, s)
        acc += cv2.warpAffine(f, M, (w, h), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)
    return acc / n


def transition(kind, f, k, W, H, rng):
    """k: 0 at the cut, 1 when the transition has finished (it runs on the incoming shot)."""
    if kind == "cut" or k >= 1: return f
    e = 1 - ease_out(k)
    if kind in ("whip_h", "whip_v"):
        n = int(W * 0.12 * e) | 1; f = cv2.blur(f, (n, 1) if kind == "whip_h" else (1, n))
        M = np.float32([[1, 0, W * 0.18 * e if kind == "whip_h" else 0], [0, 1, H * 0.12 * e if kind == "whip_v" else 0]])
        return cv2.warpAffine(f, M, (W, H), borderMode=cv2.BORDER_REFLECT)
    if kind == "zoom": return radial_blur(f, W / 2, H * 0.45, 0.22 * e)
    if kind == "spin":
        M = cv2.getRotationMatrix2D((W / 2, H / 2), 14 * e, 1 + 0.25 * e); f = cv2.warpAffine(f, M, (W, H), borderMode=cv2.BORDER_REFLECT)
        return radial_blur(f, W / 2, H / 2, 0.1 * e, 4)
    if kind == "glitch":
        g = f.copy(); s = int(W * 0.02 * e) + 1
        g[..., 2] = np.roll(f[..., 2], s, axis=1); g[..., 0] = np.roll(f[..., 0], -s, axis=1)
        for _ in range(int(9 * e) + 1):
            y = int(rng.integers(0, H - 40)); hh = int(rng.integers(20, H // 12)); g[y:y + hh] = np.roll(g[y:y + hh], int(rng.integers(-W // 10, W // 10)), axis=1)
        return g
    if kind == "flash": return f + (255.0 - f) * 0.85 * e
    return f


# ---------------------------------------------------------------- main
def main():
    argv = sys.argv[1:]; story_path = argv[0]
    if not os.path.isabs(story_path): story_path = os.path.join(HERE, story_path)
    def opt(name, d): return argv[argv.index(name) + 1] if name in argv else d
    story = json.load(open(story_path, encoding="utf-8")); fps = int(story.get("fps", 30)); total = float(story.get("seconds", 20))
    fx = story.get("fx", {}); M = story.get("master", {})
    frames = os.environ.get("RT_FRAMES") or os.path.join(BUILD, "frames")
    words = json.load(open(os.path.join(BUILD, "words.json"), encoding="utf-8"))["words"]
    shots = json.load(open(os.path.join(BUILD, "shots.json")))
    scale = float(opt("--scale", 1.0)); W, H = int(2160 * scale) // 2 * 2, int(3840 * scale) // 2 * 2
    name = os.path.splitext(os.path.basename(story_path))[0]
    out = opt("--out", os.path.join(HERE, "output", f"{name}.mp4")); os.makedirs(os.path.dirname(out), exist_ok=True)
    t_from, t_to = float(opt("--from", 0)), float(opt("--to", total))
    nsrc = int(round(total * fps))
    first = cv2.imread(os.path.join(frames, "f_00000.jpg")); sh, sw = first.shape[:2]; up = W / sw

    remap = Remap(shots, words, M); caps = Captions(words, W, H, total, M.get("emphasis", []))
    punch = sorted(t for t in (word_time(words, r) for r in fx.get("punch_words", [])) if t is not None)
    shake_amt = fx.get("shake", {}); flashes = [s["t0"] for s in shots if s["id"] in fx.get("flash_into", [])]
    trans = M.get("transitions", {}); cycle = ["whip_h", "zoom", "whip_v", "glitch", "spin"]
    lines = [speed_lines(W, H, i) for i in range(3)]; hook_end = shots[1]["t0"]
    mix = os.path.join(BUILD, "mix.wav"); audio = mix if story.get("audio") and os.path.exists(mix) else os.path.join(BUILD, "vo.wav")
    cmd = ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}", "-r", str(fps), "-i", "-",
           "-ss", str(t_from), "-i", audio, "-map", "0:v", "-map", "1:a",
           "-c:v", "libx264", "-preset", opt("--preset", "medium"), "-crf", opt("--crf", "15"), "-profile:v", "high", "-tune", "animation",
           "-pix_fmt", "yuv420p", "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709",
           "-c:a", "aac", "-b:a", "320k", "-ar", "48000", "-t", str(t_to - t_from), "-movflags", "+faststart", out]
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    cache = {}; rng = np.random.default_rng(3); n_out = 0; missing = 0

    def src_frame(idx):
        nonlocal missing
        idx = max(0, min(nsrc - 1, idx))
        if idx not in cache:
            fr = cv2.imread(os.path.join(frames, f"f_{idx:05d}.jpg"))
            if fr is None: missing += 1; fr = src_frame(idx - 1)
            else: fr = np.clip(grade(fr.astype(np.float32), glow=0.3, sat=1.08, contrast=1.08), 0, 255).astype(np.uint8)
            if len(cache) > 6: cache.pop(next(iter(cache)))
            cache[idx] = fr
        return cache[idx]

    for i in range(int(round(t_from * fps)), int(round(t_to * fps))):
        t = i / fps; si = remap.shot(t); s = shots[si]; src_t, frozen = remap(t)
        img = src_frame(int(round(src_t * fps)))
        # ---- camera: drift, cut punch, word punches, shake, freeze punch -- all in one resample to the output size
        u = (t - s["t0"]) / max(1e-3, s["t1"] - s["t0"]); k = min(1.0, (t - s["t0"]) / 0.22)
        sc = 1.0
        if fx.get("zoom"):
            sc += (0.05 * u if si % 2 == 0 else 0.05 * (1 - u)) + 0.1 * (1 - k) ** 3
            for tw in punch:
                if s["t0"] <= tw <= t: sc += 0.075 * ease_out((t - tw) / 0.07)
        a = shake_amt.get(s["id"], 0.0); dx = dy = rot = 0.0
        if a:
            q = t * 31.0; dx = a * W * 0.011 * (math.sin(q) + 0.6 * math.sin(q * 2.3 + 1)); dy = a * W * 0.011 * (math.sin(q * 1.7 + 2) + 0.5 * math.sin(q * 3.1))
            rot = a * 0.7 * math.sin(q * 0.9 + 0.5); sc += 0.02 * a
        fk, tf = remap.freeze_k(t)
        if fk is not None: sc += 0.09 * ease_out(fk / 0.25); rot += 2.5 * ease_out(fk / 0.25); dx = dy = 0.0
        Mt = cv2.getRotationMatrix2D((sw / 2, sh * 0.45), rot, sc); Mt[0, 2] += dx / up; Mt[1, 2] += dy / up
        Mt = Mt * up
        f = cv2.warpAffine(img, Mt, (W, H), flags=cv2.INTER_LANCZOS4, borderMode=cv2.BORDER_REFLECT)
        blur = cv2.GaussianBlur(f, (0, 0), 1.6 * up / 2); f = cv2.addWeighted(f, 1.45, blur, -0.45, 0)      # gentle unsharp mask
        f = f.astype(np.float32)
        # ---- freeze look: a quick white pop and a slight desaturation while the picture holds
        if fk is not None:
            g = f.mean(axis=2, keepdims=True); f = g + (f - g) * 0.75 + 0.0
            if fk < 0.15: f = f + (255 - f) * 0.6 * (1 - fk / 0.15)
        # ---- transition into the shot
        if si > 0:
            kind = trans.get(s["id"], cycle[si % len(cycle)]); f = transition(kind, f, (t - s["t0"]) / 0.12, W, H, rng)
        if fx.get("speed_lines", True) and t < hook_end:
            kk = 1.0 - max(0.0, (t - hook_end * 0.55) / (hook_end * 0.45)); L = lines[(i // max(1, fps // 15)) % 3] * 0.8 * kk
            f = f * (1 - L) + 255.0 * L
        for ft in flashes:
            if 0 <= t - ft < 0.1: f = f + (255.0 - f) * 0.7 * (1 - (t - ft) / 0.1)
        caps.draw(f, t, (dx, dy))
        p.stdin.write(np.clip(f, 0, 255).astype(np.uint8).tobytes()); n_out += 1
        if n_out % 120 == 0: print(f"[master] {n_out} frames", flush=True)
    p.stdin.close(); p.wait()
    print(f"wrote {out}  ({n_out} frames at {W}x{H}, {fps} fps, {missing} missing)")


if __name__ == "__main__":
    main()
