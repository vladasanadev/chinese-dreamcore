# 中式梦核 · chinese-dreamcore

Turn ordinary photos and clips into **Chinese dreamcore**: the city of the year 2000, remembered as a science-fiction
city. Teal-green fog, sodium-orange windows, red and pink neon glowing through the haze, lifted film blacks, fine
grain. Everything runs locally and needs no account. It is also a **Claude skill**, so you can just ask Claude to
"make my photos dreamcore".

<p align="center"><img src="assets/slider.gif" width="330" alt="0 to 100 wipe: a Tokyo street turns into a foggy neon memory"></p>

![before and after](assets/before-after.jpg)

## Quick start

Needs Node 18+ and Python 3.9+.

```bash
npx github:vladasanadev/chinese-dreamcore grade my_photo.jpg            # -> my_photo_neon-fog.jpg
npx github:vladasanadev/chinese-dreamcore looks my_photo.jpg            # every look side by side
npx github:vladasanadev/chinese-dreamcore grade ./trip/ -o ./dreamcore/ --look pink-fog   # a whole folder
npx github:vladasanadev/chinese-dreamcore video clip.mov --look blue-hour                 # keeps the sound
npx github:vladasanadev/chinese-dreamcore lut --look neon-fog                             # neon-fog.cube
```

The first run builds a small Python env (NumPy, Pillow and a bundled ffmpeg, about 100 MB) in
`~/.cache/chinese-dreamcore`. To use the short `dreamcore` command, install it globally:

```bash
npm i -g github:vladasanadev/chinese-dreamcore
dreamcore grade my_photo.jpg --look capsule --strength 85
```

## Looks

![every look on one photo](assets/looks.jpg)

| look | |
|---|---|
| `neon-fog` (default) | foggy night city: teal-green fog, sodium-orange windows, red and pink neon that glows |
| `pink-fog` | thick pale fog, mint air, reds turn candy pink |
| `blue-hour` | deep blue dusk, warm lamp-lit windows |
| `capsule` | warm retro-futurism: yellows and reds pop, amber light, grey-teal city behind |
| `memory` | the classic daylight 中式梦核: warm, glowing, faded pastel afternoon |
| `ccd` | early-2000s point-and-shoot: blown highlights, JPEG crunch, optional `--stamp "03 08 '01"` |

### One slider, in stages

`--strength` goes from 0 to 100, and each part of the look arrives in turn, so a slider tells a story:

![strength 0, 25, 50, 75, 100](assets/ladder.jpg)

| strength | what arrives |
|---|---|
| 0–45 | soft focus, mist |
| 15–75 | glow: bloom that keeps each light's colour, light scattered into the fog, red film halation |
| 30–100 | colour: tone curve, palette (greens → teal, blues → cyan, violets → pink), fog that settles on far, bright areas |
| 55–100 | colour film grain (heavier in the shadows), a touch of lens fringing |

## Learn a look from your own moodboard

The built-in looks were measured from a 20-image moodboard of retro-futurist dreamcore. Do the same with yours:

```bash
dreamcore learn ./my_moodboard/ -o my-look.json --base neon-fog --test ./some_of_my_photos/
dreamcore grade photo.jpg --look my-look.json
```

`learn` measures the moodboard: tone quantiles, black and white points, the colour of shadows, mids and highlights,
and which hues it is made of. Glow, fog and grain come from the `--base` look. It then grades your test photos and
adjusts until they land on the moodboard's numbers:

```
calibrate 1: median tone 0.313 -> ref 0.281, p95 0.528 -> 0.490, sat 0.299 -> 0.322
calibrate 4: median tone 0.280 -> ref 0.281, p95 0.498 -> 0.490, sat 0.299 -> 0.322
```

A look is a small JSON file (see `skills/chinese-dreamcore/looks/`), so you can edit it by hand or share it.
`dreamcore stats IMAGES...` prints the numbers for any images.

## LUTs for CapCut, VN, Premiere, DaVinci, Final Cut

```bash
dreamcore lut --look neon-fog -o neon-fog.cube
```

A LUT carries the colour part of the look: tone curve, palette, tints and fog colour. Glow, the fog gradient, grain
and softness need the real filter (`grade` / `video`).

## As a Claude skill

```bash
npx github:vladasanadev/chinese-dreamcore                 # -> ~/.claude/skills/chinese-dreamcore
npx github:vladasanadev/chinese-dreamcore install --project --setup   # -> ./.claude/skills, env built now
```

Then ask Claude things like *"make these photos Chinese dreamcore"*, *"learn a look from this moodboard folder"* or
*"cut a fake-memory 0 → 100 reel from this photo and my voiceover"*. The skill also covers:
- **Virtual world**: a prompt recipe for any image-edit model that adds dreamcore set pieces (pink domed towers,
  capsule buildings, a bed with a CRT TV on a rooftop) into your photo before the grade.
- **The reel**: a 1080×1920 "fake memory 0 → 100" reel. A slider blooms from raw to dreamcore on your words, then a
  中式梦核 title card, then a before/after split held at the end. It is timed to your voiceover (spec:
  `skills/chinese-dreamcore/examples/reel_spec.json`, run with `dreamcore reel spec.json --stills`;
  voiceover timing needs `dreamcore setup --reel`).

Commands: `install`, `setup [--reel]`, `grade`, `looks`, `ladder`, `video`, `lut`, `learn`, `stats`, `list`,
`reel`. Set `DREAMCORE_PYTHON=/path/to/python` to use your own Python env.

## What 中式梦核 is

A nostalgia aesthetic from the Chinese internet that took off around 2020. Gen Z creators started posting the
everyday China of their childhood around the year 2000: empty playgrounds, mint-tiled stairwells, CRT TVs left on,
housing blocks in fog. Unlike Western dreamcore (rainbows, clouds, someone else's dream), it is built from real
collective memories of a fast-changing city. Its best-known caption is
"你可以回去，但那里已经没有人了" ("you can go back, but no one is there anymore").
More, with sources: [`references/look.md`](skills/chinese-dreamcore/references/look.md).

## Credits

Example photos (graded by this tool; the originals are on the linked pages):
- Tokyo street: "Shibuya Tokyo Color Street Photography" by Giuseppe Milo,
  [CC BY 3.0](https://creativecommons.org/licenses/by/3.0/),
  [Wikimedia Commons](https://commons.wikimedia.org/wiki/File:Shibuya_Tokyo_Color_Street_Photography_(240747567).jpeg).
- Shenzhen high-rises: BUGEE TIANM, CC0,
  [Wikimedia Commons](https://commons.wikimedia.org/wiki/File:SZ_Shenzhen_Guangming_residential_building_high-rises_October_2026_R12S_01.jpg).
- Hong Kong public housing: "Drying Clothes Outside the Window" by See-ming Lee (SML),
  [CC BY 2.0](https://creativecommons.org/licenses/by/2.0/), [Flickr](https://www.flickr.com/photos/48973657@N00/8473771986).
- Shenzhen, Nanshan: RaTeUpMyoAnwS BLO, CC0,
  [Wikimedia Commons](https://commons.wikimedia.org/wiki/File:SZ_Shenzhen_Nanshan_Chiwan_Shaodi_Road_Gangwan_brown_residential_building_March_2025_R12S_01.jpg).
- Hong Kong night street: Wilfredo Rodríguez, CC0,
  [Wikimedia Commons](https://commons.wikimedia.org/wiki/File:Hong_Kong_night_street_2.jpg).

The moodboard the looks were calibrated on is not included: those images belong to their authors.

## License

MIT, see [LICENSE](LICENSE).
