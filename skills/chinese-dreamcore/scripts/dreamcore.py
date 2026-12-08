#!/usr/bin/env python3
"""中式梦核 Chinese dreamcore: turn any photo or clip into a foggy, neon-lit memory.

A look is a JSON file in looks/. One strength value (0-100) drives it in stages, so a slider reads as a story:
    0-45    soft focus and mist
    15-75   glow: neon bloom that keeps each light's colour, red film halation, light scattered into the fog
    30-100  colour: the tone curve learned from the moodboard (dark, lifted blacks, lights still bright), the
            moodboard palette (reds, oranges, teal; greens pushed to teal, blues to cyan, violets to pink),
            zone tints, the fog veil, vignette
    55-100  film grain (colour noise in the shadows) and lens fringing

usage:
  dreamcore.py grade IN... [-o OUT] [--look neon-fog] [--strength 100]   files or folders; OUT = file or folder
  dreamcore.py looks IN [-o sheet.jpg]                                   the photo in every look, side by side
  dreamcore.py ladder IN [-o sheet.jpg] [--look neon-fog]                0 / 25 / 50 / 75 / 100
  dreamcore.py video IN.mp4 [-o OUT.mp4] [--look] [--strength]           keeps the clip's sound
  dreamcore.py lut [--look neon-fog] [-o neon-fog.cube]                  colour-only 33^3 LUT (CapCut, Premiere, DaVinci)
  dreamcore.py learn REFS... -o my-look.json [--base neon-fog] [--test PHOTOS...]   a look from your own moodboard
  dreamcore.py stats IMAGES...                                           tone / colour numbers of any images
  dreamcore.py list
"""
import argparse
import copy
import glob
import io
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageOps

SKILL = Path(__file__).resolve().parent.parent
LOOKS_DIR = SKILL / "looks"
LEVELS = [0.0, 0.01, 0.05, 0.10, 0.25, 0.50, 0.75, 0.90, 0.95, 0.99, 0.995, 1.0]  # tone quantiles
HUES = 12  # palette table: one entry every 30 degrees, 0 = red
IMG_EXT = (".jpg", ".jpeg", ".png", ".webp", ".tif", ".tiff", ".bmp", ".heic")
VID_EXT = (".mp4", ".mov", ".m4v", ".webm", ".mkv")

# Every look starts from these values; a look file only lists what it changes.
DEFAULT = {
    "label": "", "about": "",
    "expo": 0.0,                       # exposure in stops, before everything
    "soft": {"focus": 0.35, "mist": 0.20},
    "tone": {"amount": 0.0, "target": None, "contrast": 0.0},
    "palette": {"shift": [0] * HUES, "sat": [1.0] * HUES},
    "sat": 1.0,
    "zones": {"shadow": [0, 0, 0], "mid": [0, 0, 0], "high": [0, 0, 0]},
    "floor": [0.0, 0.0, 0.0],          # black point colour (faded print)
    "ceiling": [1.0, 1.0, 1.0],        # white point colour
    "fog": {"color": [0.5, 0.5, 0.5], "amount": 0.0, "top": 0.5, "glow": 0.0, "depth": 0.0},  # depth: bright, far areas take more fog
    "bloom": {"thr": 0.72, "amount": 0.0, "keep_hue": 0.8, "tint": [1.0, 0.9, 0.8], "radius": [0.012, 0.05]},
    "halation": {"thr": 0.85, "amount": 0.0, "color": [1.0, 0.32, 0.12], "radius": 0.006},
    "vignette": 0.15,
    "grain": {"amount": 0.016, "chroma": 0.2, "shadows": 1.0},
    "ca": 1.2,
    "digicam": 0.0,
    "stamp": None,
}


# ============================================================================================== looks
def deep_merge(base, over):
    out = copy.deepcopy(base)
    for k, v in (over or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = deep_merge(out[k], v)
        else:
            out[k] = copy.deepcopy(v)
    return out


def look_names():
    return sorted(p.stem for p in LOOKS_DIR.glob("*.json"))


def load_look(name_or_path):
    """A built-in look name, or a path to a look JSON. Looks may name a "base" look to inherit from."""
    if isinstance(name_or_path, dict):
        raw = name_or_path
    else:
        p = Path(name_or_path)
        if not (p.suffix == ".json" and p.exists()):
            p = LOOKS_DIR / f"{name_or_path}.json"
        if not p.exists():
            raise SystemExit(f"no look {name_or_path!r}. Built in: {', '.join(look_names())}")
        raw = json.load(open(p))
    base = DEFAULT
    if raw.get("base") and raw.get("base") != raw.get("name"):
        base = load_look(raw["base"])
    return deep_merge(base, {k: v for k, v in raw.items() if k != "base"})


# ============================================================================================== maths
def smooth(x, a, b):
    t = np.clip((x - a) / max(b - a, 1e-6), 0.0, 1.0)
    return t * t * (3 - 2 * t)


def stages(s):
    """strength 0..1 -> how far along each stage is."""
    return dict(focus=float(smooth(s, 0.0, 0.45)), glow=float(smooth(s, 0.15, 0.75)),
                color=float(smooth(s, 0.30, 1.0)), grain=float(smooth(s, 0.55, 1.0)))


def to_f(im):
    return np.asarray(im.convert("RGB"), dtype=np.float32) / 255.0


def to_im(a):
    return Image.fromarray((np.clip(a, 0, 1) * 255.0 + 0.5).astype(np.uint8))


def lum(a):
    return a[..., 0] * 0.2126 + a[..., 1] * 0.7152 + a[..., 2] * 0.0722


def _box(a, r, axis):
    if r < 1:
        return a
    pad = [(0, 0)] * a.ndim
    pad[axis] = (r + 1, r)
    c = np.cumsum(np.pad(a, pad, mode="edge"), axis=axis, dtype=np.float32)
    n = a.shape[axis]
    hi = np.take(c, np.arange(2 * r + 1, 2 * r + 1 + n), axis=axis)
    lo = np.take(c, np.arange(0, n), axis=axis)
    return (hi - lo) / (2 * r + 1)


def resize_f(a, w, h):
    if a.ndim == 2:
        return np.asarray(Image.fromarray(np.ascontiguousarray(a), mode="F").resize((w, h), Image.BICUBIC), np.float32)
    return np.stack([resize_f(a[..., i], w, h) for i in range(a.shape[2])], axis=-1)


def blur(a, radius):
    """Near-Gaussian blur (sigma = radius px), 3 box passes per axis; big radii run on a downscaled copy."""
    h, w = a.shape[:2]
    if radius < 0.5:
        return a
    k = 1
    while radius / k > 12 and min(h, w) / (k * 2) > 48:
        k *= 2
    small = resize_f(a, max(1, w // k), max(1, h // k)) if k > 1 else a
    sigma = radius / k
    r = max(1, int(round((np.sqrt(12 * sigma * sigma / 3 + 1) - 1) / 2)))
    for _ in range(3):
        small = _box(small, r, 0)
        small = _box(small, r, 1)
    return resize_f(small, w, h) if k > 1 else small


def screen(a, b):
    return 1 - (1 - a) * (1 - np.clip(b, 0, 1))


def rgb_to_hsv(a):
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    mx, mn = a.max(-1), a.min(-1)
    d = mx - mn
    s = np.where(mx > 1e-6, d / np.maximum(mx, 1e-6), 0.0)
    dd = np.maximum(d, 1e-6)
    h = np.where(mx == r, ((g - b) / dd) % 6, np.where(mx == g, (b - r) / dd + 2, (r - g) / dd + 4)) * 60.0
    h = np.where(d < 1e-6, 0.0, h)
    return h, s, mx


def hsv_to_rgb(h, s, v):
    h = (h % 360.0) / 60.0
    i = np.floor(h).astype(np.int32) % 6
    f = h - np.floor(h)
    p, q, t = v * (1 - s), v * (1 - s * f), v * (1 - s * (1 - f))
    r = np.choose(i, [v, q, p, p, t, v])
    g = np.choose(i, [t, v, v, q, p, p])
    b = np.choose(i, [p, p, t, v, v, q])
    return np.stack([r, g, b], axis=-1)


def hue_table(values, h):
    """Interpolate a 12-entry circular table (0, 30, ... 330 degrees) at hues h."""
    v = np.asarray(values, np.float32)
    x = (h % 360.0) / 30.0
    i0 = np.floor(x).astype(np.int32) % HUES
    t = x - np.floor(x)
    t = t * t * (3 - 2 * t)
    return v[i0] * (1 - t) + v[(i0 + 1) % HUES] * t


def palette(a, look, c):
    """The moodboard palette: per-hue shift and saturation, then global saturation; luminance kept."""
    pal = look["palette"]
    if c <= 0:
        return a
    L0 = lum(a)
    h, s, v = rgb_to_hsv(np.clip(a, 0, None))
    w = smooth(s, 0.04, 0.30) * c  # leave greys alone
    h2 = h + hue_table(pal["shift"], h) * w
    sk = hue_table(pal["sat"], h)
    s2 = np.clip(s * (1 + (sk * look["sat"] - 1) * c), 0, 1)
    out = hsv_to_rgb(h2, s2, v)
    L1 = lum(out)
    return out * ((L0 + 0.02) / (L1 + 0.02))[..., None]


def tone_lut(src_q, target, contrast=0.0):
    """256-entry curve that moves the photo's tone quantiles onto the look's target quantiles."""
    xs = np.maximum.accumulate(np.asarray(src_q, np.float64) + np.arange(len(src_q)) * 1e-4)
    xs[0], xs[-1] = 0.0, max(1.0, xs[-1])
    ys = np.maximum.accumulate(np.asarray(target, np.float64))
    grid = np.linspace(0, 1, 256)
    lut = np.interp(grid, xs, ys)
    k = 9  # smooth the kinks between quantiles
    lut = np.convolve(np.pad(lut, k, mode="edge"), np.ones(2 * k + 1) / (2 * k + 1), mode="same")[k:-k]
    if contrast:
        mid = np.interp(0.5, grid, lut)
        lut = mid + (lut - mid) * (1 + contrast)
    return np.clip(np.maximum.accumulate(lut), 0, 1).astype(np.float32)


def apply_tone(a, lut, amount):
    if amount <= 0:
        return a
    L = lum(np.clip(a, 0, None))
    Lm = np.interp(np.clip(L, 0, 1), np.linspace(0, 1, 256), lut).astype(np.float32)
    Lt = L + (Lm - L) * amount
    e = 0.03
    return (a + e) * ((Lt + e) / (L + e))[..., None] - e


def soft_clip(a, knee=0.9):
    return np.where(a > knee, knee + (1 - knee) * np.tanh((a - knee) / (1 - knee)), a)


def fringe(a, px):
    """Lateral chromatic aberration: red pushed outward (only zooms in, so no coloured border)."""
    if px < 0.25:
        return a
    h, w = a.shape[:2]
    out = a.copy()
    sc = 1.0 / (1.0 + px / (0.5 * max(w, h)))
    cx, cy = w / 2.0, h / 2.0
    c = Image.fromarray(np.ascontiguousarray(a[..., 0]), mode="F")
    c = c.transform((w, h), Image.AFFINE, (sc, 0, cx - cx * sc, 0, sc, cy - cy * sc), Image.BILINEAR)
    out[..., 0] = np.asarray(c, dtype=np.float32)
    return out


_GEOM = {}


def _geometry(h, w):
    if (h, w) not in _GEOM:
        yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
        ygrad = (1.0 - yy / max(h - 1, 1)) ** 1.5
        d = ((xx - w / 2) / (w / 2)) ** 2 + ((yy - h / 2) / (h / 2)) ** 2
        _GEOM[(h, w)] = (ygrad, np.clip(d / 2.0, 0, 1) ** 1.2)
    return _GEOM[(h, w)]


def quantiles(a):
    L = lum(a)
    step = max(1, int(np.sqrt(L.size / 250000)))
    return np.quantile(L[::step, ::step], LEVELS)


# ============================================================================================== engine
class Prepared:
    """The expensive, strength-independent parts of one image. Build once, compose at any strength often."""

    def __init__(self, img, look="neon-fog"):
        self.look = look if isinstance(look, dict) and "soft" in look else load_look(look)
        p = self.look
        if isinstance(img, Image.Image):
            a = to_f(img)
        else:
            a = np.asarray(img)
            a = a.astype(np.float32) / 255.0 if a.dtype == np.uint8 else a.astype(np.float32, copy=False)
        if p["expo"]:
            a = a * (2.0 ** p["expo"])
        self.a = a
        h, w = a.shape[:2]
        self.h, self.w = h, w
        base = float(max(h, w))
        self.soft = blur(a, 0.0030 * base)
        self.mist = blur(a, 0.020 * base)
        t = p["tone"]
        self.lut = tone_lut(quantiles(a), t["target"], t.get("contrast", 0.0)) if t.get("target") else None
        # what the photo looks like after the tone curve and palette: the light sources that glow
        full = apply_tone(a, self.lut, t["amount"]) if self.lut is not None else a
        full = np.clip(palette(full, p, 1.0), 0, 1.5)
        Lf = lum(full)
        b = p["bloom"]
        # the brightest ~1.5 % always glows, so a daylight photo with no lamps still gets light in the fog
        thr = float(np.clip(min(b["thr"], np.quantile(Lf[::4, ::4], 0.985) - 0.05), 0.3, 1.0))
        bright = full * smooth(Lf, thr, thr + 0.18)[..., None]
        r1, r2 = b["radius"]
        self.bloom = 0.6 * blur(bright, r1 * base) + 0.4 * blur(bright, r2 * base) if b["amount"] else None
        hl = p["halation"]
        if hl["amount"]:
            m = smooth(lum(a), hl["thr"], 1.0)
            ring = blur(m[..., None], hl["radius"] * base)[..., 0]
            self.halo = np.clip(ring - 0.55 * m, 0, 1)
        else:
            self.halo = None
        self.scatter = blur(full, 0.10 * base) if p["fog"]["glow"] else None
        # a rough "how far away": bright, smooth areas (sky, distant towers) read as far; dark, near detail as near
        self.far = smooth(lum(blur(full, 0.03 * base)), 0.15, 0.7) if p["fog"].get("depth") else None
        self.ygrad, self.vig = _geometry(h, w)

    def grain_amount(self, strength):
        return self.look["grain"]["amount"] * stages(float(np.clip(strength / 100.0, 0, 1)))["grain"]

    def compose(self, strength, seed=0, stamp=None, grain=True):
        """strength 0..100 -> float image."""
        s = float(np.clip(strength / 100.0, 0, 1))
        p, st = self.look, stages(s)
        a = self.a
        if s <= 0:
            return np.clip(a, 0, 1)
        g, c = st["glow"], st["color"]
        # 1. soft focus + mist
        img = a + (self.soft - a) * (p["soft"]["focus"] * st["focus"])
        img = screen(img, self.mist * (p["soft"]["mist"] * st["focus"] * 0.8))
        # 2. tone curve learned from the moodboard
        if self.lut is not None:
            img = apply_tone(img, self.lut, p["tone"]["amount"] * c)
        # 3. palette
        img = palette(np.clip(img, 0, 1.5), p, c)
        # 4. zone tints, faded black and white points
        L = lum(np.clip(img, 0, 1))
        ws = smooth(0.28 - L, 0.0, 0.28) ** 1.5
        wh = smooth(L, 0.55, 1.0) ** 1.5
        wm = np.clip(1 - ws - wh, 0, 1)
        z = p["zones"]
        img = img + c * (ws[..., None] * np.array(z["shadow"], np.float32) + wm[..., None] * np.array(z["mid"], np.float32)
                         + wh[..., None] * np.array(z["high"], np.float32))
        fl = np.array(p["floor"], np.float32) * c
        ce = 1 - (1 - np.array(p["ceiling"], np.float32)) * c
        img = fl + soft_clip(np.clip(img, 0, None)) * (ce - fl)
        # 5. fog veil (thicker towards the top of the frame)
        fg = p["fog"]
        if fg["amount"]:
            f = (fg["amount"] * c) * ((1 - fg["top"]) + fg["top"] * self.ygrad)
            if fg.get("depth"):
                f = f * ((1 - fg["depth"]) + fg["depth"] * 2.4 * self.far)
            f = np.clip(f, 0, 0.9)
            img = img * (1 - f[..., None]) + np.array(fg["color"], np.float32) * f[..., None]
        # 6. glow: neon bloom keeping each light's colour, light scattered into the fog, red film halation
        b = p["bloom"]
        if self.bloom is not None:
            bl = self.bloom * b["keep_hue"] + lum(self.bloom)[..., None] * np.array(b["tint"], np.float32) * (1 - b["keep_hue"])
            img = screen(np.clip(img, 0, 1), bl * (b["amount"] * g * 1.6))
        if self.scatter is not None:
            img = screen(img, self.scatter * (fg["glow"] * g))
        if self.halo is not None:
            hl = p["halation"]
            img = screen(img, self.halo[..., None] * np.array(hl["color"], np.float32) * (hl["amount"] * g))
        # 7. vignette, lens fringing, cheap-camera crunch
        img = np.clip(img, 0, 1) * (1 - p["vignette"] * c * self.vig[..., None])
        img = fringe(img, p["ca"] * st["grain"] * self.w / 1080.0)
        if p.get("digicam", 0) * c > 0.01:
            img = digicam(img, p["digicam"] * c)
        # 8. grain
        if grain:
            img = add_grain(img, self.grain_amount(strength), seed, p["grain"])
        img = np.clip(img, 0, 1)
        stamp = stamp or p.get("stamp")
        if stamp:
            img = to_f(date_stamp(to_im(img), stamp, alpha=min(1.0, c * 1.4)))
        return img


def add_grain(img, amount, seed=0, spec=None):
    """Film grain: luminance grain plus a little colour noise, stronger in the shadows (fast night film)."""
    if amount <= 0:
        return img
    spec = spec or DEFAULT["grain"]
    h, w = img.shape[:2]
    rng = np.random.default_rng(seed)
    cell = max(1.0, 1.6 * min(w, h) / 1080.0)
    gh, gw = int(h / cell) + 1, int(w / cell) + 1

    def field(n):
        x = rng.standard_normal((gh, gw, n)).astype(np.float32)
        return resize_f(x, w, h) if n > 1 else resize_f(x[..., 0], w, h)[..., None]

    L = lum(np.clip(img, 0, 1))
    weight = (0.45 + 2.2 * L * (1 - L) + spec.get("shadows", 1.0) * 0.6 * (1 - L) ** 3)[..., None]
    n = field(1) + (field(3) * spec.get("chroma", 0.0) if spec.get("chroma", 0.0) > 0 else 0)
    return np.clip(img + n * amount * weight, 0, 1)


def digicam(a, amt):
    """Downscale/upscale + JPEG crunch: the blurry texture of a 2000s point-and-shoot."""
    h, w = a.shape[:2]
    f = 1 - 0.55 * amt
    im = to_im(a).resize((max(8, int(w * f)), max(8, int(h * f))), Image.BILINEAR)
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=int(92 - 50 * amt))
    return to_f(Image.open(buf).convert("RGB").resize((w, h), Image.BICUBIC))


def date_stamp(im, text, alpha=1.0):
    """Orange LCD date stamp, bottom right, like a 2000s camera."""
    from PIL import ImageFilter
    w, h = im.size
    size = int(min(w, h) * 0.045)
    font = None
    for path in ("/System/Library/Fonts/SFNSMono.ttf", "/System/Library/Fonts/Menlo.ttc",
                 "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"):
        if os.path.exists(path):
            font = ImageFont.truetype(path, size)
            break
    font = font or ImageFont.load_default()
    layer = Image.new("RGBA", im.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    tw = d.textlength(text, font=font)
    d.text((w - tw - int(w * 0.06), h - int(h * 0.075) - size), text, font=font, fill=(255, 150, 40, int(255 * alpha)))
    glow = layer.filter(ImageFilter.GaussianBlur(size * 0.18))
    out = im.convert("RGBA")
    out.alpha_composite(glow)
    out.alpha_composite(glow)
    out.alpha_composite(layer)
    return out.convert("RGB")


def grade(img, strength=100, look="neon-fog", seed=7, stamp=None):
    """Pillow image in, Pillow image out."""
    return to_im(Prepared(img, look).compose(strength, seed=seed, stamp=stamp))


# ============================================================================================== LUT
def write_cube(look_name, out, n=33):
    """Colour-only 3D LUT: tone curve (for a typical photo), palette, zone tints, black/white points, fog colour.
    Spatial effects (bloom, halation, fog gradient, grain, softness) can't live in a LUT."""
    look = load_look(look_name)
    typical = [0.0, 0.02, 0.05, 0.08, 0.18, 0.40, 0.64, 0.82, 0.90, 0.97, 0.985, 1.0]
    lut = tone_lut(typical, look["tone"]["target"], look["tone"].get("contrast", 0)) if look["tone"].get("target") else None
    g = np.linspace(0, 1, n, dtype=np.float32)
    b, gg, r = np.meshgrid(g, g, g, indexing="ij")  # .cube order: red fastest
    a = np.stack([r, gg, b], axis=-1).reshape(n * n, n, 3)
    if look["expo"]:
        a = a * (2.0 ** look["expo"])
    if lut is not None:
        a = apply_tone(a, lut, look["tone"]["amount"])
    a = palette(np.clip(a, 0, 1.5), look, 1.0)
    L = lum(np.clip(a, 0, 1))
    ws = smooth(0.28 - L, 0.0, 0.28) ** 1.5
    wh = smooth(L, 0.55, 1.0) ** 1.5
    wm = np.clip(1 - ws - wh, 0, 1)
    z = look["zones"]
    a = a + ws[..., None] * np.array(z["shadow"]) + wm[..., None] * np.array(z["mid"]) + wh[..., None] * np.array(z["high"])
    fl, ce = np.array(look["floor"]), np.array(look["ceiling"])
    a = fl + soft_clip(np.clip(a, 0, None)) * (ce - fl)
    f = look["fog"]["amount"] * (1 - look["fog"]["top"] * 0.5)
    a = a * (1 - f) + np.array(look["fog"]["color"]) * f
    a = np.clip(a, 0, 1).reshape(-1, 3)
    with open(out, "w") as fh:
        fh.write(f'TITLE "chinese-dreamcore {look_name}"\nLUT_3D_SIZE {n}\nDOMAIN_MIN 0 0 0\nDOMAIN_MAX 1 1 1\n')
        for row in a:
            fh.write(f"{row[0]:.6f} {row[1]:.6f} {row[2]:.6f}\n")
    return out


# ============================================================================================== learn a look
def image_stats(a):
    """Tone quantiles, zone colours, saturation and hue shares of one image (float RGB)."""
    L = lum(a)
    mx, mn = a.max(-1), a.min(-1)
    S = np.where(mx > 1e-3, (mx - mn) / np.maximum(mx, 1e-3), 0)
    h, _, _ = rgb_to_hsv(a)
    m = (S > 0.35) & (mx > 0.3)
    hist = np.histogram((h[m] + 15) % 360, bins=HUES, range=(0, 360))[0] if m.any() else np.zeros(HUES)
    hist = hist / max(1, hist.sum())

    def zone(mask):
        return a[mask].mean(0) if mask.sum() > 50 else np.array([np.nan] * 3)

    return dict(q=np.quantile(L, LEVELS), sat=float(S.mean()), hue=hist,
                shadow=zone(L < 0.12), mid=zone((L > 0.25) & (L < 0.55)), high=zone(L > 0.7))


def collect(paths):
    out = []
    for p in paths:
        p = Path(p)
        if p.is_dir():
            out += sorted(x for x in p.iterdir() if x.suffix.lower() in IMG_EXT)
        elif p.suffix.lower() in IMG_EXT:
            out.append(p)
    return out


def load(path, max_side=None):
    im = ImageOps.exif_transpose(Image.open(path)).convert("RGB")
    if max_side and max(im.size) > max_side:
        im.thumbnail((max_side, max_side), Image.LANCZOS)
    return im


def moodboard_stats(paths, side=700):
    st = [image_stats(to_f(load(p, side))) for p in paths]
    med = lambda k: np.nanmedian(np.stack([s[k] for s in st]), axis=0)  # noqa: E731
    return dict(q=med("q"), sat=float(np.median([s["sat"] for s in st])), hue=med("hue"),
                shadow=med("shadow"), mid=med("mid"), high=med("high"), n=len(st))


def learn(refs, base="neon-fog", tests=None, name="my-look", iters=4, quiet=False, keep_palette=False,
          zones=("shadow", "mid", "high")):
    """Build a look from a moodboard: tone quantiles, black/white points, zone tints and palette come from the
    references; bloom, fog, halation and grain come from the base look. With test photos, the look is then
    calibrated so graded photos land on the moodboard's numbers."""
    refs = collect(refs)
    if not refs:
        raise SystemExit("no reference images found")
    R = moodboard_stats(refs)
    look = load_look(base)
    q = R["q"].copy()
    if keep_palette:
        floor, ceiling = np.array(look["floor"], np.float64), np.array(look["ceiling"], np.float64)
    else:
        floor = np.clip(R["shadow"] * 0.7, 0, 0.16)
        hi = R["high"] / max(1e-3, float(np.max(R["high"])))
        ceiling = np.clip(0.97 * hi, 0.6, 1.0)
    fl, ce = float(lum(floor[None])[0]), float(lum(ceiling[None])[0])
    look["tone"]["target"] = [float(x) for x in np.clip((q - fl) / max(ce - fl, 0.3), 0, 1)]
    look["tone"]["amount"] = look["tone"].get("amount") or 0.9
    look["floor"] = [round(float(x), 4) for x in floor]
    look["ceiling"] = [round(float(x), 4) for x in ceiling]
    if not keep_palette:
        mid_chroma = R["mid"] - R["mid"].mean()
        look["zones"]["mid"] = [round(float(x) * 0.8, 4) for x in mid_chroma]
        # palette: hues the moodboard is made of keep their colour, absent hues fade (their shift comes from the base)
        share = R["hue"] / max(1e-6, R["hue"].max())
        look["palette"]["sat"] = [round(float(np.clip(0.38 + 0.8 * np.sqrt(x), 0.38, 1.15)), 3) for x in share]
    look["name"], look["label"] = name, look.get("label") or name
    look["learned_from"] = dict(images=len(refs), tone_quantiles=[round(float(x), 4) for x in R["q"]],
                                saturation=round(R["sat"], 4), hue_share=[round(float(x), 4) for x in R["hue"]])
    tests = collect(tests or [])
    if tests:
        imgs = [load(p, 600) for p in tests]
        chroma = lambda c: c - np.nanmean(c)  # noqa: E731
        for it in range(iters):
            outs = [to_f(grade(im, 100, look)) for im in imgs]
            st = [image_stats(o) for o in outs]
            O = dict(q=np.median([s["q"] for s in st], axis=0), sat=float(np.median([s["sat"] for s in st])))
            for z in ("shadow", "mid", "high"):
                O[z] = np.nanmedian(np.stack([s[z] for s in st]), axis=0)
            err = R["q"] - O["q"]
            t = np.array(look["tone"]["target"])
            t[1:-1] = np.clip(t[1:-1] + 0.8 * err[1:-1] / max(ce - fl, 0.3), 0, 1)
            look["tone"]["target"] = [round(float(x), 4) for x in np.maximum.accumulate(t)]
            look["sat"] = round(float(np.clip(look["sat"] * (R["sat"] / max(O["sat"], 1e-3)) ** 0.8, 0.4, 1.6)), 4)
            # zone colours: nudge each zone's tint until graded photos lean the way the moodboard leans
            for z in zones:
                d = chroma(R[z]) - chroma(O[z])
                if np.all(np.isfinite(d)):
                    look["zones"][z] = [round(float(np.clip(v + 0.7 * dv, -0.12, 0.12)), 4) for v, dv in zip(look["zones"][z], d)]
            if not quiet:
                print(f"  calibrate {it + 1}: median tone {O['q'][5]:.3f} -> ref {R['q'][5]:.3f}, "
                      f"p95 {O['q'][8]:.3f} -> {R['q'][8]:.3f}, sat {O['sat']:.3f} -> {R['sat']:.3f}, "
                      f"mid tint {np.round(chroma(O['mid']), 3)} -> {np.round(chroma(R['mid']), 3)}")
    return look


def compact(look):
    """Only what differs from DEFAULT, for a tidy look file."""
    out = {}
    for k, v in look.items():
        d = DEFAULT.get(k, None)
        if isinstance(v, dict) and isinstance(d, dict):
            sub = {kk: vv for kk, vv in v.items() if d.get(kk) != vv}
            if sub:
                out[k] = sub
        elif v != d:
            out[k] = v
    return out


# ============================================================================================== video
def ffmpeg():
    exe = os.environ.get("FFMPEG") or shutil.which("ffmpeg")
    if not exe:
        try:
            import imageio_ffmpeg
            exe = imageio_ffmpeg.get_ffmpeg_exe()
        except ImportError:
            raise SystemExit("video needs ffmpeg: install it, or pip install imageio-ffmpeg")
    return exe


def probe(path):
    err = subprocess.run([ffmpeg(), "-hide_banner", "-i", path], capture_output=True, text=True).stderr
    m = re.search(r"Video:.*?(\d{2,5})x(\d{2,5})", err)
    f = re.search(r"([\d.]+) fps", err)
    rot = re.search(r"rotation of (-?[\d.]+)", err) or re.search(r"rotate\s*:\s*(-?\d+)", err)
    w, h = int(m.group(1)), int(m.group(2))
    if rot and abs(float(rot.group(1))) in (90.0, 270.0):
        w, h = h, w
    return w, h, float(f.group(1)) if f else 30.0, "Audio:" in err


def _grade_frame(job):
    raw, strength, look, seed = job
    return (Prepared(raw, look).compose(strength, seed=seed) * 255 + 0.5).astype(np.uint8)


def grade_video(src, out, strength=100, look="neon-fog", crf=16, workers=None):
    """Grade every frame (in parallel), keep the clip's own sound."""
    import multiprocessing as mp
    w, h, fps, audio = probe(src)
    lk = load_look(look)
    dec = subprocess.Popen([ffmpeg(), "-v", "error", "-i", src, "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                           stdout=subprocess.PIPE)
    cmd = [ffmpeg(), "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{w}x{h}", "-r", f"{fps}", "-i", "-"]
    if audio:
        cmd += ["-i", src, "-map", "0:v", "-map", "1:a", "-c:a", "aac", "-b:a", "256k"]
    cmd += ["-c:v", "libx264", "-preset", "slow", "-crf", str(crf), "-pix_fmt", "yuv420p", "-movflags", "+faststart", out]
    enc = subprocess.Popen(cmd, stdin=subprocess.PIPE)

    def frames():
        i = 0
        while True:
            buf = dec.stdout.read(w * h * 3)
            if len(buf) < w * h * 3:
                return
            yield np.frombuffer(buf, np.uint8).reshape(h, w, 3), strength, lk, i
            i += 1

    n = 0
    with mp.get_context("spawn").Pool(workers or max(1, (os.cpu_count() or 2) - 1)) as pool:
        for fr in pool.imap(_grade_frame, frames(), chunksize=2):
            enc.stdin.write(fr.tobytes())
            n += 1
            if n % 60 == 0:
                print(f"  {n} frames", file=sys.stderr)
    enc.stdin.close()
    enc.wait()
    dec.wait()
    print(f"graded {n} frames -> {out}")


# ============================================================================================== sheets
def label(im, text):
    d = ImageDraw.Draw(im)
    size = max(18, im.width // 14)
    f = None
    for path in ("/System/Library/Fonts/SFNS.ttf", "/System/Library/Fonts/Helvetica.ttc",
                 "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"):
        if os.path.exists(path):
            f = ImageFont.truetype(path, size)
            break
    f = f or ImageFont.load_default()
    d.text((size // 2, size // 3), text, font=f, fill="white", stroke_width=max(2, size // 12), stroke_fill="black")
    return im


def strip(images, gap=12, cols=None):
    cols = cols or len(images)
    rows = (len(images) + cols - 1) // cols
    cw, ch = max(i.width for i in images), max(i.height for i in images)
    out = Image.new("RGB", (cols * cw + gap * (cols - 1), rows * ch + gap * (rows - 1)), "white")
    for k, i in enumerate(images):
        out.paste(i, ((k % cols) * (cw + gap), (k // cols) * (ch + gap)))
    return out


# ============================================================================================== CLI
def out_path(src, out, look, multi):
    src = Path(src)
    if out and (multi or Path(out).is_dir() or str(out).endswith("/")):
        Path(out).mkdir(parents=True, exist_ok=True)
        return Path(out) / f"{src.stem}_{look}.jpg"
    if out:
        return Path(out)
    return src.with_name(f"{src.stem}_{look}.jpg")


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and argv[0] == "photo":  # v0.1: photo IN OUT [--preset]
        argv = ["grade", argv[1], "-o", argv[2]] + argv[3:]
    argv = ["--look" if x == "--preset" else x for x in argv]
    ap = argparse.ArgumentParser(prog="dreamcore", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    g = sub.add_parser("grade", help="grade photos (files or folders)")
    g.add_argument("inputs", nargs="+")
    for name in ("looks", "ladder", "video", "lut", "learn", "stats", "list"):
        sub.add_parser(name)
    known = {"grade", "looks", "ladder", "video", "lut", "learn", "stats", "list"}
    if not argv or argv[0] not in known:
        ap.print_help()
        return 0 if not argv else 2
    cmd, rest = argv[0], argv[1:]
    p = argparse.ArgumentParser(prog=f"dreamcore {cmd}")
    if cmd in ("grade", "looks", "ladder", "video", "learn", "stats"):
        p.add_argument("inputs", nargs="+" if cmd != "list" else "*")
    p.add_argument("-o", "--out")
    p.add_argument("--look", default="neon-fog", help=f"built in: {', '.join(look_names())} (or a .json path)")
    p.add_argument("--strength", type=float, default=100)
    p.add_argument("--stamp", default=None, help="date stamp text, e.g. \"03 08 '01\"")
    p.add_argument("--max-side", type=int, default=0, help="downscale big photos first (0 = full size)")
    p.add_argument("--seed", type=int, default=7)
    p.add_argument("--base", default="neon-fog", help="learn: look to take the effects from")
    p.add_argument("--test", nargs="*", default=None, help="learn: photos to calibrate on")
    p.add_argument("--name", default=None, help="learn: name of the new look")
    p.add_argument("--keep-palette", action="store_true", help="learn: keep the base look's palette, black and white points")
    a = p.parse_args(rest)

    if cmd == "list":
        for n in look_names():
            lk = load_look(n)
            print(f"{n:<12} {lk.get('about', '')}")
        return 0
    if cmd == "lut":
        out = a.out or f"{Path(a.look).stem}.cube"
        print(write_cube(a.look, out))
        return 0
    if cmd == "stats":
        for f in collect(a.inputs):
            s = image_stats(to_f(load(f, 800)))
            print(f"{f.name}: median tone {s['q'][5]:.2f}, p5 {s['q'][2]:.2f}, p95 {s['q'][8]:.2f}, sat {s['sat']:.2f}")
        return 0
    if cmd == "learn":
        name = a.name or (Path(a.out).stem if a.out else "my-look")
        look = learn(a.inputs, base=a.base, tests=a.test, name=name, keep_palette=a.keep_palette)
        out = a.out or f"{name}.json"
        raw = compact(look)
        raw["base"] = a.base
        raw["name"] = name
        json.dump(raw, open(out, "w"), indent=2, ensure_ascii=False)
        print(out)
        return 0
    if cmd == "video":
        src = a.inputs[0]
        out = a.out or str(Path(src).with_name(f"{Path(src).stem}_{Path(a.look).stem}.mp4"))
        grade_video(src, out, a.strength, a.look)
        return 0
    files = collect(a.inputs)
    if not files:
        raise SystemExit("no images found")
    if cmd == "grade":
        multi = len(files) > 1
        for f in files:
            im = load(f, a.max_side or None)
            o = out_path(f, a.out, Path(a.look).stem, multi)
            grade(im, a.strength, a.look, a.seed, a.stamp).save(o, quality=95)
            print(o)
        return 0
    im = load(files[0], 900)
    if cmd == "ladder":
        prep = Prepared(im, a.look)
        tiles = [label(to_im(prep.compose(v, seed=a.seed)), f"{v}") for v in (0, 25, 50, 75, 100)]
    else:
        tiles = [label(im.copy(), "raw")] + [label(grade(im, a.strength, n, a.seed), n) for n in look_names()]
    out = a.out or str(Path(files[0]).with_name(f"{Path(files[0]).stem}_{cmd}.jpg"))
    strip(tiles, cols=min(len(tiles), 4 if cmd == "looks" else 5)).save(out, quality=90)
    print(out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
