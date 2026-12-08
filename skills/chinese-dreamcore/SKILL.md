---
name: chinese-dreamcore
description: Turn ordinary photos and clips into Chinese dreamcore (中式梦核 · zhōngshì mènghé), the foggy, neon-lit "memory of the year 2000 as a science-fiction city" look (teal-green fog, sodium-orange windows, red and pink neon that glows, lifted film blacks, fine grain), and cut a "fake memory 0 → 100" slider reel around it. A free local grade with looks learned from a 20-image moodboard (neon-fog, pink-fog, blue-hour, capsule, plus the daylight memory and ccd looks) runs on one 0–100 strength value; it can learn new looks from any moodboard and export .cube LUTs. An optional AI "virtual world" pass adds dreamcore set pieces (pink domed towers, capsule buildings, rooftop beds with CRT TVs, vending machines). Use it whenever someone says dreamcore, Chinese dreamcore, 中式梦核, liminal / nostalgic / Y2K / retro-futurist city filter, "make it look like a childhood memory", "fake memory", "foggy neon night", "turn my photo into a dreamcore world", wants a LUT or a filter learned from their moodboard, or wants the slider / before-after reel, even if they don't name the skill.
---

# Chinese dreamcore (中式梦核)

**If `LOCAL.md` exists next to this file, read it first.** It holds the owner's own paths and house rules and
overrides the defaults below.

The look, where it comes from and the AI prompt recipe: `references/look.md` (read once per session).
A worked reel spec: `examples/reel_spec.json`.

## Setup (once)

```bash
DC=<this skill's folder>            # e.g. ~/.claude/skills/chinese-dreamcore
bash $DC/setup.sh                   # .venv with NumPy, Pillow and a bundled ffmpeg (~100 MB)
bash $DC/setup.sh --reel            # + faster-whisper, only needed to time a reel to a voiceover
PY=$DC/.venv/bin/python
```
`VENV=/path/to/existing/venv bash setup.sh` reuses a venv instead of making one. The npm CLI does the same thing:
`npx github:vladasanadev/chinese-dreamcore setup`, then `npx github:vladasanadev/chinese-dreamcore grade photo.jpg`.

## 1. Grade photos and clips (free, local)

```bash
$PY -I $DC/scripts/dreamcore.py looks  IN.jpg -o looks.jpg          # raw + every look: show this first
$PY -I $DC/scripts/dreamcore.py ladder IN.jpg -o ladder.jpg --look neon-fog   # strength 0/25/50/75/100
$PY -I $DC/scripts/dreamcore.py grade  IN.jpg [MORE.jpg | FOLDER] -o OUT(.jpg|/) --look neon-fog --strength 100
$PY -I $DC/scripts/dreamcore.py video  IN.mov -o OUT.mp4 --look neon-fog --strength 90   # keeps the clip's sound
$PY -I $DC/scripts/dreamcore.py list
```

Looks (`--look NAME` or a path to a look `.json`):
| look | what it does |
|---|---|
| `neon-fog` (default) | foggy night city: teal-green fog, sodium-orange windows, red/pink neon that glows |
| `pink-fog` | thick pale fog, mint air, reds turn candy pink |
| `blue-hour` | deep blue dusk, warm lamp-lit windows, strongest warm/cool split |
| `capsule` | warm retro-futurist: yellows and reds pop, amber light, grey-teal city behind |
| `memory` | daylight memory: warm, glowing, faded pastel afternoon (the classic 中式梦核 playground look) |
| `ccd` | early-2000s point-and-shoot: blown highlights, JPEG crunch; add `--stamp "03 08 '01"` |

The strength goes in stages, so a slider reads as a story:
0–45 soft focus and mist · 15–75 glow (bloom, halation, light in the fog) · 30–100 colour (tone curve, palette, fog)
· 55–100 grain and fringing. Daylight photos turn into foggy dusk (the tone curve is learned from night references);
night photos keep their lights. If a daylight portrait comes out too dark, try `memory` or `--strength 70`.

### A look from your own moodboard
```bash
$PY -I $DC/scripts/dreamcore.py learn MOODBOARD_DIR -o my-look.json --base neon-fog --test SOME_PHOTOS_DIR
$PY -I $DC/scripts/dreamcore.py grade IN.jpg --look my-look.json
```
`learn` measures the moodboard (tone quantiles, black/white points, zone tints, which hues it is made of), takes
bloom/fog/grain from `--base`, then calibrates on the test photos until graded photos land on the moodboard's numbers.
`--keep-palette` keeps the base look's colours and only learns tone. `stats IMAGES` prints the numbers.

### LUT for phone and desktop editors
`$PY -I $DC/scripts/dreamcore.py lut --look neon-fog -o neon-fog.cube` → a 33³ colour-only LUT (CapCut, VN,
Premiere, DaVinci, Final Cut). Glow, fog gradient, grain and softness can't live in a LUT; say so when handing one over.

## 2. "Virtual world" (AI image model; costs credits, ask first)

When the photo should become a dreamcore *world*, not just a graded memory: use an image-edit model that takes the
photo as a reference, with the prompt recipe in `references/look.md` → "Virtual world". 1–3 set pieces, same
framing, 9:16. Always finish with the local grade (`grade --strength 90–100`). Never generate the person in the photo
with AI; keep real people as they are.

## 3. The reel: "fake memory 0 → 100"

Spec-driven, timed to the voiceover. Copy `examples/reel_spec.json` next to the photo and edit it.

```bash
$PY -I $DC/scripts/reel.py spec.json --times    # where every cue landed
$PY -I $DC/scripts/reel.py spec.json --stills   # key-moment sheet -> work/stills.jpg (show before the full render)
$PY -I $DC/scripts/reel.py spec.json            # full render, 1080x1920, x264 crf 16 -> spec["out"]
```

- **Source**: a photo (portrait, ≥1080 wide) or a clip / Live Photo `.mov`. A clip keeps its street sound:
  `"street": {"src": "source", "keys": [["sound of the street", -16, 1.5]]}`. Clips are graded frame by frame on
  every core.
- **Look**: `"look": "neon-fog"` (any look name or `.json`).
- **Voiceover**: `"vo": "vo.m4a"` is transcribed locally (needs `setup.sh --reel`) and every cue is a phrase from it.
  `"scratch_vo": true` reads the script with a macOS voice to check pacing; never post a scratch render
  (name them `_TEST`). With neither, words are timed at 2.6/s.
- **Cues**: seconds, `"phrase"` (start), `"end:phrase"`, `"phrase +0.3s"`, `"vo_end"`.
- **Tracks**: `strength` / `zoom` keys `[cue, value, ramp_s]`; `slider` windows `[on, off]`; `texts` (hook / label /
  cta, or `name: [han, pinyin]`); `split` (before/after divider); `sfx` `{at, file, db}`; `music` `{file, db, at}`.
- **Text**: static, white with a thin black stroke. Put a variable sans (e.g. TikTok Sans or Inter) in
  `assets/fonts/` to use it; otherwise a bold system sans is used.
- **Beat plan that works**: raw shot with the slider at 0 and the hook on top → slider blooms 0 → 100 on the hook's
  key words → title card 中式梦核 · zhōngshì mènghé with one label per thing named → snap back to raw, then step
  0 → 35 → 75 → 100 on "focus / glow / street" → slow push-in on the personal line → before/after split held ~2 s past
  the last word, so people can try it on their own photo.

## Rules
- Previews first: looks or ladder sheet, then the stills sheet, then the full render.
- Never lower the source's quality: render at full size (reels 1080×1920, crf 16). The grain is intended.
- Other creators' footage or reels are reference only; credit the original creator in the caption.
- No AI-generated faces of real people.
