# The look: 中式梦核 · zhōngshì mènghé · Chinese dreamcore

## What it is
- A nostalgia aesthetic from the Chinese internet. It took off around 2020, when Gen Z creators born in the late 1990s
  and 2000s started posting the everyday China of their childhood, around the year 2000.
- It grew out of Western "dreamcore", but it is different:
  - **Western dreamcore** is surreal and placeless: rainbows, pink clouds, a red balloon, an empty lawn chair, VHS
    glitches. It feels like someone else's dream.
  - **Chinese dreamcore** is built from *real* collective memories of fast urbanisation: housing blocks, tiled
    stairwells, CRT TVs, vending machines, a bed in a room that is somehow outdoors. It feels like your own childhood,
    slightly too empty, slightly too foggy.
- In its current, retro-futurist form (the moodboard these looks were built from), the city of 2000 is remembered as a
  science-fiction city: foggy night, pink domed towers, yellow and red capsule buildings on rooftops, neon in Chinese
  and Japanese characters, beds and televisions in open-air rooms, potted plants everywhere, never a crowd.
- Background reading:
  - 夏雨忻 & 黄晓华, "千禧年、废墟与Z世代的断裂感知：中式梦核的审美寓言" (*Millennium, Ruin, and Generation Z's
    Disjunctive Sensibility: Aesthetic Allegory of Chinese Dreamcore*), 中北大学学报（社会科学版） 2026, 42(1): 127–134.
    https://cjournal.hep.com.cn/1673-1646/CN/1242878600430302032
  - Their reading: a "failed time-travel" allegory. The best-known caption in the genre is
    "你可以回去，但那里已经没有人了" ("you can go back, but no one is there anymore").
  - Sixth Tone, "The Dream of the '90s Is Alive on the Chinese Internet": https://www.sixthtone.com/news/1018582

## What the moodboard measures (20 images, medians)
| | value | what it means |
|---|---|---|
| tone | p1 0.08 · p5 0.11 · median 0.29 · p95 0.58 · p99.5 0.86 | low-key, but blacks are lifted (faded film) and the lights still reach near-white |
| saturation | 0.33 | muted overall: colour lives in small, bright things |
| saturated hues | red 33 %, orange 24 %, yellow 9 %, teal/cyan 26 %, pink 6 % | greens, blues and violets are almost absent |
| midtones | lean green (G +0.017) | the teal-green fog |
| highlights | cream / sodium yellow (B −0.054) | warm windows and lamps |
| texture | soft (sharpness about a third of a phone photo), fine grain | 35 mm night film, not digital |

Four families in it, one look each:
- **neon-fog** (refs: night towers in teal fog, sodium windows, red rooms, CRTs): the default.
- **pink-fog**: pale, thick fog; pink domed towers; mint air.
- **blue-hour**: deep blue dusk, lamp-lit windows, strongest warm/cool split.
- **capsule**: warm yellow and red capsule buildings, amber interiors, dark plants, grey-teal city behind.

## What the grade does (dreamcore.py)
| stage (strength) | what | why |
|---|---|---|
| 0–45 soft focus + mist | blend a slightly blurred copy, screen a wide blur | film, fog, memory |
| 30–100 tone curve | the photo's tone quantiles are moved onto the look's (learned from the moodboard) | daylight becomes dusk; night keeps its lights |
| 30–100 palette | per-hue shift and saturation, 12 sectors | reds/oranges/yellows stay; greens → teal, blues → cyan, violets → pink |
| 30–100 zones, black/white points | tinted shadows, mids and highlights; faded black floor, cream ceiling | split toning of night film |
| 30–100 fog | coloured veil, thicker at the top and over bright, flat, far areas | the atmosphere of the references |
| 15–75 glow | bloom that keeps each light's colour, light scattered into the fog, red film halation | neon in fog |
| 55–100 grain, fringing | colour grain heavier in shadows, slight lateral CA | fast night film, cheap glass |

`dreamcore.py learn` rebuilds the tone curve, black/white points, zone tints and palette from any folder of images and
then calibrates on test photos until graded photos land on the moodboard's numbers.

## Typical imagery (for labels, B-roll and AI prompts)
- **Towers and rooftops**: pink domed towers with porthole windows, yellow and red capsule buildings, stacked
  "space-age" floors, external staircases, satellite dishes, water tanks, air-con units, laundry poles.
- **Rooms with no wall**: a bed on a rooftop or in a half-open room, a CRT TV left on, a vending machine glowing beside
  it, plastic chairs, potted plants.
- **Street**: neon signs in Chinese/Japanese characters, sodium street lamps, a minibus, scooters, wet asphalt.
- **Classic 中式梦核 memories**: terrazzo elephant slides, mint-tiled stairwells, fluorescent tubes, lace doilies on
  the TV, orange wooden furniture, plastic flowers, thermos flasks.
- **People**: none, or one small figure with its back turned. No faces.

## Virtual world: AI prompt recipe
Use the photo as the reference image and keep its framing, light and main subject. Add 1–3 set pieces, not ten.

```
Keep this exact place, camera angle and composition. Turn it into a Chinese dreamcore (中式梦核) memory: the same
city at night in thick teal-green fog, as if remembered from the year 2000 as a science-fiction city. Add
[SET PIECES] as if they had always been there, at real-world scale. Warm sodium-orange windows, a few red and pink
neon signs glowing in the fog, potted plants, air-con units, laundry. Empty: no people, or one tiny distant figure
with its back turned, no faces. 35 mm night film photo, soft focus, lifted blacks, fine grain, gentle halation
around lights. Photographic, not an illustration. No readable text, no watermark. Vertical 9:16.
```

Set pieces that read instantly:
- A pink domed tower with round porthole windows and an external staircase.
- A yellow or red capsule building on the roof, lit from inside.
- A bed in an open-air room with a CRT TV left on and a vending machine glowing beside it.
- A terrazzo elephant slide, empty.
- A red neon sign in Chinese characters (keep it unreadable / generic).
- A mint-tiled stairwell with a fluorescent tube.

Moods: "blue hour, deep blue sky, warm windows" → pair with `blue-hour`; "pale pink fog, mint air" → `pink-fog`;
"warm amber, yellow capsule" → `capsule`.

After generating, always grade locally (`dreamcore.py grade --strength 90–100`). The AI pass adds objects; the grade
makes it a memory. Check that the real place is still recognisable and that no faces or garbled text appeared.
