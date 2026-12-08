#!/usr/bin/env python3
"""Build the "fake memory 0 -> 100" Chinese dreamcore reel (1080x1920) from a JSON spec.

    reel.py SPEC.json                 # full render -> spec["out"]
    reel.py SPEC.json --stills        # contact sheet of key moments (fast; show this before the full render)
    reel.py SPEC.json --times         # print where every cue landed

Everything is timed to the spoken words. Cues are:
    12.5                      seconds
    "childhood memory"        start of that phrase in the voiceover
    "end:childhood memory"    end of that phrase
    "childhood memory +0.3s"  any cue plus/minus an offset
    "vo_end"                  end of the last word
The voiceover is the creator's own recording (spec "vo"), transcribed locally for word timings (needs
faster-whisper: setup.sh --reel). Without one, "scratch_vo": true reads the script with a macOS voice so the timing
can be reviewed; never post a scratch-voice render. With neither, words are timed at ~2.6 words a second.

The look comes from spec "look" (any built-in look or a .json path; default neon-fog).
"""
import argparse
import difflib
import json
import os
import re
import shutil
import subprocess
import sys
import wave
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import dreamcore as dc  # noqa: E402

SKILL = HERE.parent
# Any variable TikTok Sans / Inter style font dropped in assets/fonts/ is used first (fonts are not shipped);
# otherwise a bold system sans.
FONTS = sorted((SKILL / "assets" / "fonts").glob("*.ttf")) + [Path(p) for p in (
    "/System/Library/Fonts/HelveticaNeue.ttc", "/System/Library/Fonts/Helvetica.ttc", "/System/Library/Fonts/SFNS.ttf",
    "C:/Windows/Fonts/arialbd.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf")]
FONT = next((f for f in FONTS if f.exists()), None)
CJK_FONTS = [("/System/Library/Fonts/Hiragino Sans GB.ttc", 2), ("/System/Library/Fonts/STHeiti Medium.ttc", 1),
             ("C:/Windows/Fonts/msyhbd.ttc", 0), ("/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc", 2)]
TRANSCRIBE = Path(os.environ.get("DREAMCORE_TRANSCRIBE", Path.home() / ".claude/skills/reel-studio/scripts/transcribe.py"))
W, H, SR = 1080, 1920, 48000


# ============================================================================================== text
def tiktok(size, weight=650):
    if FONT is None:
        return ImageFont.load_default(size)
    f = ImageFont.truetype(str(FONT), size, index=1 if FONT.suffix == ".ttc" and "Helvetica" in FONT.name else 0)
    try:
        axes = f.get_variation_axes()
        names = [a.get("name", b"") for a in axes]
        vals = []
        for a, n in zip(axes, names):
            n = n.decode() if isinstance(n, bytes) else str(n)
            vals.append(weight if n.lower().startswith("weight") else min(36, size) if "optical" in n.lower()
                        else a.get("default", a["minimum"]))
        f.set_variation_by_axes(vals)
    except Exception:
        pass
    return f


def cjk(size):
    for path, idx in CJK_FONTS:
        if os.path.exists(path):
            return ImageFont.truetype(path, size, index=idx)
    return ImageFont.load_default()


def has_cjk(t):
    return any("⺀" <= ch <= "鿿" or "豈" <= ch <= "﫿" for ch in t)


# her Instagram text: white, thin black stroke, straight, static (no pop, no wobble). Sizes at 1080 wide.
STYLES = {
    "hook": dict(size=58, weight=700, stroke=5, line=1.13),
    "label": dict(size=46, weight=650, stroke=4, line=1.2),
    "cta": dict(size=58, weight=750, stroke=5, line=1.12),
    "name": dict(size=124, weight=700, stroke=6, line=1.1),
    "pinyin": dict(size=52, weight=600, stroke=4, line=1.1),
}


def wrap(draw, text, font, max_w):
    lines = []
    for para in text.split("\n"):
        cur = ""
        for word in para.split(" "):
            t = (cur + " " + word).strip()
            if draw.textlength(t, font=font) <= max_w or not cur:
                cur = t
            else:
                lines.append(cur)
                cur = word
        lines.append(cur)
    return lines


def text_image(text, style="label", max_w=W - 96, color=(255, 255, 255)):
    st = STYLES[style]
    font = cjk(st["size"]) if has_cjk(text) else tiktok(st["size"], st["weight"])
    probe = ImageDraw.Draw(Image.new("RGBA", (8, 8)))
    lines = wrap(probe, text, font, max_w)
    lh = int(st["size"] * st["line"])
    pad = st["stroke"] * 2 + 4
    widths = [probe.textlength(l, font=font) for l in lines]
    iw, ih = int(max(widths)) + 2 * pad, lh * len(lines) + 2 * pad + int(st["size"] * 0.25)
    im = Image.new("RGBA", (iw, ih), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    for i, (l, lw) in enumerate(zip(lines, widths)):
        d.text(((iw - lw) / 2, pad + i * lh), l, font=font, fill=color + (255,),
               stroke_width=st["stroke"], stroke_fill=(0, 0, 0, 255))
    return im


def name_card(han, pinyin):
    a, b = text_image(han, "name"), text_image(pinyin, "pinyin")
    im = Image.new("RGBA", (max(a.width, b.width), a.height + b.height - 18), (0, 0, 0, 0))
    im.alpha_composite(a, ((im.width - a.width) // 2, 0))
    im.alpha_composite(b, ((im.width - b.width) // 2, a.height - 18))
    return im


# ============================================================================================== UI
class Slider:
    """Static editing-app slider: "fake memory" on the left, the value on the right, white track + knob."""

    def __init__(self, label="fake memory", y=1400, x0=150, x1=930):
        self.y, self.x0, self.x1 = y, x0, x1
        self.label = text_image(label, "label")
        self.vals = {}

    def value_img(self, v):
        if v not in self.vals:
            self.vals[v] = text_image(str(v), "label")
        return self.vals[v]

    def draw(self, frame, value):
        v = int(round(np.clip(value, 0, 100)))
        y, x0, x1 = self.y, self.x0, self.x1
        lay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        d = ImageDraw.Draw(lay)
        kx = x0 + (x1 - x0) * v / 100.0
        d.rounded_rectangle((x0, y - 6, x1, y + 6), 6, fill=(255, 255, 255, 105), outline=(0, 0, 0, 170), width=2)
        if kx > x0 + 2:
            d.rounded_rectangle((x0, y - 6, kx, y + 6), 6, fill=(255, 255, 255, 255), outline=(0, 0, 0, 200), width=2)
        sh = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        ImageDraw.Draw(sh).ellipse((kx - 25, y - 22, kx + 25, y + 28), fill=(0, 0, 0, 90))
        lay = Image.alpha_composite(sh.filter(ImageFilter.GaussianBlur(5)), lay)
        d = ImageDraw.Draw(lay)
        d.ellipse((kx - 25, y - 25, kx + 25, y + 25), fill=(255, 255, 255, 255), outline=(0, 0, 0, 220), width=3)
        lab, val = self.label, self.value_img(v)
        pad = 10
        lay.alpha_composite(lab, (x0 - pad, y - 34 - lab.height + pad))
        lay.alpha_composite(val, (int(x1 - val.width + pad), y - 34 - val.height + pad))
        frame.alpha_composite(lay)


def split_ui(frame, x, labels=None, label_y=1400):
    """Before/after divider with a round handle; labels sit under the image's middle."""
    lay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    d.rectangle((x - 4, 0, x + 4, H), fill=(0, 0, 0, 120))
    d.rectangle((x - 2, 0, x + 2, H), fill=(255, 255, 255, 255))
    cy, r = H // 2, 36
    d.ellipse((x - r, cy - r, x + r, cy + r), fill=(255, 255, 255, 255), outline=(0, 0, 0, 200), width=3)
    for s in (-1, 1):  # little ‹ › chevrons
        tip = x + s * 22
        d.polygon([(tip, cy), (tip - s * 12, cy - 12), (tip - s * 12, cy + 12)], fill=(20, 20, 20, 255))
    if labels:
        left, right = labels
        lay.alpha_composite(left, (int(x / 2 - left.width / 2), label_y - left.height // 2))
        lay.alpha_composite(right, (int(x + (W - x) / 2 - right.width / 2), label_y - right.height // 2))
    frame.alpha_composite(lay)


# ============================================================================================== timing
def norm(w):
    return re.sub(r"[^a-z0-9']", "", w.lower().replace("’", "'"))


class Timeline:
    def __init__(self, words):
        self.words = [(norm(w), s, e) for w, s, e in words if norm(w)]

    @classmethod
    def from_whisper(cls, path):
        j = json.load(open(path))
        return cls([(w["w"], w["s"], w["e"]) for seg in j["segments"] for w in seg.get("words", [])])

    @classmethod
    def synthetic(cls, script, wps=2.6):
        """No voiceover yet: ~2.6 words/s with pauses at punctuation."""
        out, t = [], 0.4
        for tok in script.split():
            d = 1.0 / wps
            out.append((tok, t, t + d * 0.9))
            t += d + (0.38 if tok[-1] in ".?!" else 0.16 if tok[-1] in ",;:" else 0)
        return cls(out)

    @property
    def end(self):
        return self.words[-1][2]

    def find(self, phrase):
        toks = [norm(x) for x in phrase.split() if norm(x)]
        ws = [w for w, _, _ in self.words]
        n = len(toks)
        for i in range(len(ws) - n + 1):
            if ws[i:i + n] == toks:
                return i, i + n - 1
        best, bi = 0.0, None
        target = " ".join(toks)
        for i in range(len(ws) - n + 1):
            r = difflib.SequenceMatcher(None, " ".join(ws[i:i + n]), target).ratio()
            if r > best:
                best, bi = r, i
        if bi is None or best < 0.6:
            raise SystemExit(f"cue not found in the voiceover: {phrase!r}")
        return bi, bi + n - 1

    def cue(self, c):
        if isinstance(c, (int, float)):
            return float(c)
        c = c.strip()
        off = 0.0
        m = re.match(r"^(.*?)\s*([+-]\d*\.?\d+)s$", c)
        if m:
            c, off = m.group(1).strip(), float(m.group(2))
        if c in ("start", ""):
            return off
        if c == "vo_end":
            return self.end + off
        at_end = c.startswith("end:")
        i, j = self.find(c[4:] if at_end else c)
        return (self.words[j][2] if at_end else self.words[i][1]) + off


def track(keys, t, default=0.0):
    """keys: [(time, value, ramp_seconds)] sorted. Holds each value, smoothstep ramps between."""
    v = default
    for (kt, kv, kr) in keys:
        if t < kt:
            break
        if kr > 0 and t < kt + kr:
            u = (t - kt) / kr
            u = u * u * (3 - 2 * u)
            return v + (kv - v) * u
        v = kv
    return v


# ============================================================================================== audio
def ff():
    return dc.ffmpeg()


def decode(path, sr=SR):
    raw = subprocess.run([ff(), "-v", "error", "-i", str(path), "-vn", "-ac", "2", "-ar", str(sr), "-f", "f32le", "-"],
                         check=True, capture_output=True).stdout
    return np.frombuffer(raw, np.float32).reshape(-1, 2).copy()


def db(x):
    return 10 ** (x / 20.0)


def mix_audio(spec, tl, dur, base, out_wav):
    n = int(dur * SR)
    mix = np.zeros((n, 2), np.float32)

    def add(sig, at, gain=1.0):
        i = int(at * SR)
        if i >= n:
            return
        k = min(len(sig), n - i)
        mix[i:i + k] += sig[:k] * gain

    if spec.get("_vo"):
        add(decode(spec["_vo"]), 0.0)
    st = spec.get("street")
    if st:
        src = spec["source"] if st.get("src") == "source" else st["src"]
        sig = decode(base / src if not os.path.isabs(src) else src)
        if len(sig):
            reps = int(np.ceil(n / len(sig)))
            sig = np.tile(sig, (reps, 1))[:n]
            keys = sorted((tl.cue(k[0]), k[1], k[2] if len(k) > 2 else 0) for k in st.get("keys", [[0, -20]]))
            t = np.arange(n) / SR
            env_db = np.array([track(keys, x, -80.0) for x in t[::480]], np.float32)
            env = np.interp(t, t[::480], db(env_db)).astype(np.float32)
            mix += sig * env[:, None]
    mu = spec.get("music")
    if mu and mu.get("file"):
        p = mu["file"] if os.path.isabs(mu["file"]) else str(base / mu["file"])
        if os.path.exists(p):
            sig = decode(p)
            at = tl.cue(mu.get("at", 0))
            need = n - int(at * SR)
            if len(sig) and need > 0:
                sig = np.tile(sig, (int(np.ceil(need / len(sig))), 1))[:need]
                fi = min(len(sig), int(mu.get("fade_in", 0.6) * SR))
                sig[:fi] *= np.linspace(0, 1, fi)[:, None]
                add(sig, at, db(mu.get("db", -20)))
        else:
            print(f"music file not found, skipped: {p}", file=sys.stderr)
    for s in spec.get("sfx", []):
        p = s["file"] if os.path.isabs(s["file"]) else str(base / s["file"])
        if not os.path.exists(p):
            print(f"sfx file not found, skipped: {p}", file=sys.stderr)
            continue
        add(decode(p), tl.cue(s["at"]), db(s.get("db", -14)))
    fade = int(0.35 * SR)
    mix[-fade:] *= np.linspace(1, 0, fade)[:, None]
    peak = float(np.abs(mix).max() or 1)
    mix = mix / max(peak, 1e-3) * 0.89
    tmp = str(out_wav) + ".raw.wav"
    with wave.open(tmp, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((np.clip(mix, -1, 1) * 32767).astype(np.int16).tobytes())
    subprocess.run([ff(), "-v", "error", "-y", "-i", tmp, "-af", "loudnorm=I=-14:TP=-1.5:LRA=11", "-ar", str(SR),
                    str(out_wav)], check=True)
    os.remove(tmp)


# ============================================================================================== picture
class PhotoSource:
    """One photo, cropped to 9:16 around spec focus. Graded frames are cached per strength."""

    def __init__(self, path, preset="neon-fog", focus=(0.5, 0.5), work_scale=1.12):
        im = ImageOps.exif_transpose(Image.open(path)).convert("RGB")
        sw, sh = im.size
        tw = min(sw, int(sh * W / H))
        th = int(tw * H / W)
        fx, fy = focus
        x0 = int(np.clip(fx * sw - tw / 2, 0, sw - tw))
        y0 = int(np.clip(fy * sh - th / 2, 0, sh - th))
        im = im.crop((x0, y0, x0 + tw, y0 + th))
        ww = int(W * work_scale)
        if im.width > ww:
            im = im.resize((ww, int(ww * H / W)), Image.LANCZOS)
        self.raw = im
        self.prep = dc.Prepared(im, preset)
        self.cache = {}

    def graded(self, s, i=0):
        key = round(s * 2) / 2
        if key not in self.cache:
            if len(self.cache) > 6:
                self.cache.pop(next(iter(self.cache)))
            self.cache[key] = dc.to_im(self.prep.compose(key, grain=False)) if key > 0 else self.raw
        return self.cache[key]


class VideoSource:
    """A clip (or Live Photo .mov) cropped to 9:16 around focus, looped to cover the reel. Each frame is graded
    on its own; the full render grades frames in parallel."""

    def __init__(self, path, preset="neon-fog", focus=(0.5, 0.5), start=0.0, fps=30, work_scale=1.12):
        self.path, self.preset, self.start, self.fps = str(path), preset, float(start), fps
        ww = int(W * work_scale) // 2 * 2
        wh = int(ww * H / W) // 2 * 2
        self.size = (ww, wh)
        fx, fy = focus
        self.vf = (f"scale={ww}:{wh}:force_original_aspect_ratio=increase,"
                   f"crop={ww}:{wh}:(iw-{ww})*{fx}:(ih-{wh})*{fy},fps={fps}")
        self.prep = dc.Prepared(self.frame_at(0.0), preset)  # for grain_amount()

    def _read(self, args, count):
        ww, wh = self.size
        p = subprocess.Popen([ff(), "-v", "error", *args, "-i", self.path, "-vf", self.vf, "-frames:v", str(count),
                              "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], stdout=subprocess.PIPE)
        while True:
            buf = p.stdout.read(ww * wh * 3)
            if len(buf) < ww * wh * 3:
                break
            yield np.frombuffer(buf, np.uint8).reshape(wh, ww, 3)
        p.wait()

    def frames(self, n):
        return self._read(["-stream_loop", "-1", "-ss", f"{self.start}"], n)

    def frame_at(self, t):
        for f in self._read(["-ss", f"{self.start + t}"], 1):
            return f
        for f in self._read(["-ss", f"{self.start}"], 1):  # past the end: first frame
            return f
        raise SystemExit(f"could not read a frame from {self.path}")


def grade_job(job):
    """Worker: (uint8 frame, strength, preset) -> graded uint8 frame (no grain; that goes on after zoom)."""
    raw, s, preset = job
    if s <= 0:
        return raw
    a = dc.Prepared(raw.astype(np.float32) / 255.0, preset).compose(s, grain=False)
    return (a * 255.0 + 0.5).astype(np.uint8)


def grade_pair(job):
    """Worker for the parallel render: returns (graded, raw) so the before/after split has both."""
    return grade_job(job), job[0]


def zoomed(im, z, focus=(0.5, 0.5)):
    """Crop 1/z of the working image around focus and scale to 1080x1920."""
    w, h = im.size
    cw, ch = w / z, h / z
    x0 = float(np.clip(focus[0] * w - cw / 2, 0, w - cw))
    y0 = float(np.clip(focus[1] * h - ch / 2, 0, h - ch))
    return im.resize((W, H), Image.BICUBIC, box=(x0, y0, x0 + cw, y0 + ch))


class Renderer:
    def __init__(self, spec, base, tl):
        self.spec, self.root, self.tl = spec, base, tl
        src = spec["source"]
        src = str(base / src) if not os.path.isabs(src) else src
        self.preset = spec.get("look", spec.get("preset", "neon-fog"))  # "preset" = v0.1 name
        self.is_video = Path(src).suffix.lower() in (".mp4", ".mov", ".m4v", ".webm", ".mkv")
        if self.is_video:
            self.src = VideoSource(src, self.preset, tuple(spec.get("focus", (0.5, 0.5))),
                                   spec.get("source_start", 0.0), spec.get("fps", 30))
        else:
            self.src = PhotoSource(src, self.preset, tuple(spec.get("focus", (0.5, 0.5))))
        self.prep = self.src.prep
        cue = tl.cue
        k3 = lambda k: (cue(k[0]), float(k[1]), float(k[2]) if len(k) > 2 else 0.0)  # noqa: E731
        self.strength = sorted(k3(k) for k in spec.get("strength", []))
        self.zoom = sorted(k3(k) for k in spec.get("zoom", [[0, 1.0]]))
        self.slider_on = [(cue(a), cue(b)) for a, b in spec.get("slider", [])]
        self.slider = Slider(spec.get("slider_label", "fake memory"))
        self.texts = []
        for t in spec.get("texts", []):
            img = name_card(*t["name"]) if "name" in t else text_image(t["text"], t.get("style", "label"))
            top = t.get("top", 336)
            self.texts.append((cue(t["on"]), cue(t["off"]), img, top))
        sp = spec.get("split")
        self.split = None
        if sp:
            labs = [text_image(x, "label") for x in sp.get("labels", ["before", "after"])]
            self.split = (cue(sp["on"]), float(sp.get("sweep", 0.7)), labs)
        self.dur = cue(spec.get("end", "vo_end +1.8s"))

    def strength_at(self, t):
        return track(self.strength, t, 0.0)

    def base(self, t, i):
        """(graded, raw) Pillow images at working size for time t."""
        s = self.strength_at(t)
        if self.is_video:
            raw = self.src.frame_at(t)
            return Image.fromarray(grade_job((raw, s, self.preset))), Image.fromarray(raw)
        return self.src.graded(s, i), self.src.raw

    def frame(self, t, i, base=None):
        s = self.strength_at(t)
        z = track(self.zoom, t, 1.0)
        graded, raw_im = base or self.base(t, i)
        img = zoomed(graded, z)
        a = dc.to_f(img)
        a = dc.add_grain(a, self.prep.grain_amount(s), seed=i)
        div = None
        if self.split and t >= self.split[0]:
            u = min(1.0, (t - self.split[0]) / max(self.split[1], 1e-3))
            u = 1 - (1 - u) ** 3
            div = int(W / 2 * u)
            if div > 0:
                raw = dc.to_f(zoomed(raw_im, z))
                a[:, :div] = raw[:, :div]
        frame = dc.to_im(a).convert("RGBA")
        if div is not None and div > 0:  # divider under the text
            split_ui(frame, div, self.split[2] if div >= W / 2 - 1 else None)
        for (on, off, im, top) in self.texts:
            if on <= t < off:
                frame.alpha_composite(im, ((W - im.width) // 2, top))
        if any(a0 <= t < b0 for a0, b0 in self.slider_on):
            self.slider.draw(frame, s)
        return frame.convert("RGB")


# ============================================================================================== main
def voiceover(spec, base, work):
    """Returns (timeline, vo path or None)."""
    vo = spec.get("vo")
    if not vo and spec.get("scratch_vo"):
        vo = str(work / "scratch_vo.aiff")
        if not os.path.exists(vo):
            if not shutil.which("say"):
                print("scratch_vo needs macOS `say`; timing the words at 2.6/s instead", file=sys.stderr)
                return Timeline.synthetic(spec["script"]), None
            subprocess.run(["say", "-v", spec.get("scratch_voice", "Samantha"), "-r", "172", "-o", vo,
                            spec["script"]], check=True)
    if not vo:
        return Timeline.synthetic(spec["script"]), None
    vo = vo if os.path.isabs(vo) else str(base / vo)
    tj = work / (Path(vo).stem + ".words.json")
    if not tj.exists() and not transcribe(vo, tj):
        print("no faster-whisper (bash setup.sh --reel): timing the script at 2.6 words/s, cues will drift",
              file=sys.stderr)
        return Timeline.synthetic(spec["script"]), vo
    return Timeline.from_whisper(tj), vo


def transcribe(vo, out_json):
    """Word timestamps with faster-whisper, in this Python or via an external transcribe.py."""
    try:
        from faster_whisper import WhisperModel
    except ImportError:
        if TRANSCRIBE.exists():
            py = TRANSCRIBE.parent.parent / ".venv" / "bin" / "python"
            subprocess.run([str(py if py.exists() else sys.executable), "-I", str(TRANSCRIBE), vo, str(out_json)],
                           check=True)
            return True
        return False
    model = WhisperModel(os.environ.get("WHISPER_MODEL", "small"), device="cpu", compute_type="int8")
    segs, _ = model.transcribe(vo, word_timestamps=True)
    out = {"segments": [{"text": s.text, "words": [{"w": w.word.strip(), "s": round(w.start, 3), "e": round(w.end, 3)}
                                                   for w in (s.words or [])]} for s in segs]}
    json.dump(out, open(out_json, "w"), ensure_ascii=False, indent=1)
    return True


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("spec")
    ap.add_argument("--stills", action="store_true")
    ap.add_argument("--times", action="store_true")
    a = ap.parse_args()
    spec_path = Path(a.spec).resolve()
    spec = json.load(open(spec_path))
    base = spec_path.parent
    work = base / "work"
    work.mkdir(exist_ok=True)
    tl, vo = voiceover(spec, base, work)
    spec["_vo"] = vo
    r = Renderer(spec, base, tl)

    if a.times:
        for k in spec.get("strength", []):
            print(f"strength {k[1]:>5} at {tl.cue(k[0]):6.2f}s  <- {k[0]!r}")
        for t in spec.get("texts", []):
            print(f"text {tl.cue(t['on']):6.2f}-{tl.cue(t['off']):6.2f}s  {t.get('text', t.get('name'))!r}"[:110])
        print(f"duration {r.dur:.2f}s")
        return

    if a.stills:
        times = spec.get("still_times") or [0.3] + [tl.cue(k[0]) + (k[2] if len(k) > 2 else 0) + 0.05
                                                    for k in spec.get("strength", [])] + [r.dur - 0.3]
        times = sorted(set(round(min(max(float(t), 0), r.dur - 0.05), 2) for t in times))
        tiles = []
        for t in times:
            im = r.frame(t, int(t * 30))
            im.thumbnail((270, 480))
            tiles.append(dc.label(im, f"{t:.1f}s"))
        cols = 6
        rows = (len(tiles) + cols - 1) // cols
        sheet = Image.new("RGB", (cols * 276, rows * 486), "white")
        for k, im in enumerate(tiles):
            sheet.paste(im, ((k % cols) * 276, (k // cols) * 486))
        out = work / "stills.jpg"
        sheet.save(out, quality=88)
        print(out)
        return

    fps = spec.get("fps", 30)
    out = Path(spec["out"]) if os.path.isabs(spec["out"]) else base / spec["out"]
    out.parent.mkdir(parents=True, exist_ok=True)
    wav = work / "mix.wav"
    mix_audio(spec, tl, r.dur, base, wav)
    n = int(round(r.dur * fps))
    enc = subprocess.Popen([ff(), "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                            "-r", str(fps), "-i", "-", "-i", str(wav), "-map", "0:v", "-map", "1:a",
                            "-c:v", "libx264", "-preset", "slow", "-crf", "16", "-pix_fmt", "yuv420p",
                            "-c:a", "aac", "-b:a", "256k", "-shortest", "-movflags", "+faststart", str(out)],
                           stdin=subprocess.PIPE)
    if r.is_video:  # grade frames on all cores, keep order
        import multiprocessing as mp
        jobs = ((f, r.strength_at(i / fps), r.preset) for i, f in enumerate(r.src.frames(n)))
        with mp.get_context("spawn").Pool(max(1, (os.cpu_count() or 2) - 1)) as pool:
            for i, (g, raw) in enumerate(pool.imap(grade_pair, jobs, chunksize=2)):
                enc.stdin.write(r.frame(i / fps, i, (Image.fromarray(g), Image.fromarray(raw))).tobytes())
                if i % 150 == 0:
                    print(f"  frame {i}/{n}", file=sys.stderr)
    else:
        for i in range(n):
            enc.stdin.write(r.frame(i / fps, i).tobytes())
            if i % 150 == 0:
                print(f"  frame {i}/{n}", file=sys.stderr)
    enc.stdin.close()
    enc.wait()
    print(out)


if __name__ == "__main__":
    main()
