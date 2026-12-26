# VIZ Visual Options Reference

Run `viz capabilities --format json` for the authoritative, version-accurate list. This file provides context and categories.

## Output Settings

| Field | Default | Range | Meaning |
|-------|---------|-------|---------|
| `seed` | random | any integer | The seed that was used is in `results` |
| `width` / `height` | 1080 | 120-3840 | Pixels. Giving only one changes the proportions |
| `video` | false | | GIF instead of PNG |
| `mp4` | false | | Also an MP4 (needs FFmpeg), turns on `video` |
| `duration` | 3.0 | 0.1-30 | Seconds, only with `video` |
| `fps` | 15 | 1-60 | Only with `video`. A GIF plays at most 50 frames per second and skips the rest, an MP4 has them all |
| `variants` | 1 | 1-20 | Number of images, with consecutive seeds |

Text is cut at 120 characters for `headline`, 80 for `title`, 500 for `body` and 60 for each of the `metrics`, of which the first 4 are drawn. Values that were cut, moved into their range or turned into a whole number are listed in `warnings`.

## Layouts (5)

| Layout | Description |
|--------|-------------|
| `random_scatter` | Random placement |
| `grid_jitter` | Grid + random offset |
| `spiral` | Spiral arrangement |
| `force_directed` | Force-directed (mutual repulsion) |
| `preset` | Preset positions |

## Decorations (8)

`corners` / `edges` / `scattered` / `minimal` / `none` / `frame` / `grid_lines` / `circuit`

## Color Schemes (8)

| Scheme | Colors | Best For |
|--------|--------|----------|
| `heat` | Black -> Red -> Orange -> Yellow -> White | High arousal |
| `rainbow` | HSV hue cycle | Positive valence |
| `cool` | Blue -> Cyan -> White | Low arousal |
| `matrix` | Dark Green -> Bright Green | Neutral/tech |
| `plasma` | Multi-color with brightness pulse | Mixed |
| `ocean` | Deep Blue -> Cyan -> Sea White | Calm/oceanic |
| `fire` | Black -> Dark Red -> Orange -> Bright Yellow | Intense/fiery |
| `default` | Per-seed palette | Same as leaving the field out |

Set via `color_scheme` field in JSON or `--color-scheme` CLI arg. A named scheme colors every effect and the background fill. Custom palettes (`palette` field: 2+ RGB triplets of whole numbers from 0 to 255) override named schemes.

### Procedural Palette Generation

Every seed generates a unique 16-color palette derived from the emotion's VAD vector and the seed value. This means two renders with the same emotion but different seeds will have completely different color palettes.

**Priority order (highest wins):**
1. **Custom palette** (`palette` field) -- explicit list of RGB triplets, full user control
2. **Named color scheme** (`color_scheme` field) -- Director Mode override (`heat`/`rainbow`/`cool`/`matrix`/`plasma`/`ocean`/`fire`)
3. **Procedural palette** (default) -- auto-generated from seed + emotion, guarantees unique colors per render

## Blend Modes (overlay effects)

`ADD` / `SCREEN` / `OVERLAY` / `MULTIPLY`

Used in the `overlay` field: `{"effect":"wave","blend":"SCREEN","mix":0.3}`

## ASCII Gradients (73)

Control the character density ramp. Set via `gradient` field. All sourced from `lib/box_chars.py`.

| Category | Gradients |
|----------|-----------|
| Classic ASCII (5) | `classic` / `default` / `smooth` / `matrix` / `plasma` |
| Block Fill (8) | `blocks` / `blocks_fine` / `blocks_ultra` / `glitch` / `vbar` / `hbar` / `quadrant` / `halves` |
| Box-Drawing (20) | `box_density` / `box_vertical` / `box_cross` / `box_thin` / `box_thin_corner` / `box_thick` / `box_thick_corner` / `box_double` / `box_double_corner` / `box_rounded` / `box_mixed_dh` / `box_mixed_dv` / `box_mixed_a` / `box_mixed_b` / `box_complex_a` / `box_complex_b` / `box_complex_c` / `box_ends` / `box_weight` / `diagonal` |
| Geometric (14) | `dots_density` / `geometric` / `braille_density` / `circles` / `circles_half` / `circles_arc` / `squares` / `diamonds` / `triangles` / `quarters_geo` / `squares_fill` / `arrows_sm` / `arrows_lg` / `geo_misc` |
| Typography (15) | `punctuation` / `editorial` / `math` / `math_rel` / `brackets` / `greek` / `currency` / `symbols` / `superscript` / `quotes` / `ligature` / `diacritics` / `digits` / `alpha_lower` / `alpha_upper` |
| Stars / Arrows (4) | `stars_density` / `sparkles` / `arrows_flow` / `arrows_double` |
| CP437 / Misc (2) | `cp437_retro` / `misc_symbols` |
| Mixed (5) | `tech` / `cyber` / `organic` / `noise` / `circuit` |

## Readable Characters

By default each background character is one flat block of color, so the gradient only changes light and dark. Set `char_size` (`--char-size`) to draw the same scene with real characters:

```json
{"emotion": "euphoria", "char_size": 24, "gradient": "alpha_upper"}
```

| Field | Range | Meaning |
|-------|-------|---------|
| `char_size` | 8-120 | Character height in pixels on a 1080 px canvas. Other canvases scale it, and it is never less than 8 real pixels. `24` gives 90 x 45 characters (45 x 45 with the full-width gradients `stars_density`, `sparkles`, `geo_misc` and `misc_symbols`), `16` keeps more of the picture, `48` is bold. `16`, `32`, `48` and other multiples of 16 have the crispest edges |

- `gradient` decides which characters you see. `alpha_upper`, `digits`, `classic`, `punctuation` and `stars_density` read as text; `vbar`, `hbar` and `blocks` look like stripes or tiles.
- The seed keeps its composition, colors, faces and text. Thin lines and fine patterns soften, because one character covers several cells.
- Characters are brighter than the flat blocks, make room for faces and text, and are never blurred. The solid block `█` that ends most gradients is left out.

## Vocabulary Overrides

By default the emotion picks the moods of the faces, and the seed picks particles and decoration characters. Override them with the `vocabulary` field to fit your topic:

```json
{"emotion": "euphoria", "vocabulary": {"particles": "$€¥₿↑↓", "kaomoji_moods": ["euphoria", "excitement"]}}
```

| Field | Type | Effect |
|-------|------|--------|
| `particles` | string | Override particle charset |
| `kaomoji_moods` | list[str] | Override kaomoji mood pool |
| `decoration_chars` | list[str] | Override decoration characters. Drawn by `corners`, `edges`, `scattered` and `minimal`; without a `decoration` one of these is picked |
| `ambient_words` | object | Faint small words scattered over the picture, grouped by mood: `{"positive": [...], "neutral": [...], "negative": [...]}`. Only the group that fits the emotion is used (`positive` above valence 0.2, `negative` below -0.2, else `neutral`), and the seed draws 0 to 2 words from it |

`vocabulary` works without any text fields. Unknown keys and unknown `kaomoji_moods` are listed in `warnings`; a wrong group name inside `ambient_words` is not.

Run `viz capabilities --format json` to discover all available `kaomoji_moods`.

## Image Conversion

`viz convert <image> --output-dir <dir>` turns a picture into ASCII art and saves one PNG, without a `.json`.

| Option | Default | Meaning |
|--------|---------|---------|
| `--charset` | `classic` | `classic` / `simple` / `blocks` / `bull` / `bear` / `numbers` / `money`. Any other text is used as your own characters, from sparse to dense, so a misspelt name is not an error |
| `--scale` | 0.3 | Characters per source pixel. The output is `source width x scale x 8` pixels wide: for about 1080 px use 135 / source width |
| `--emotion` | `neutral` | `bull` tints green, `bear` tints red |

Input JSON is optional and adds a caption in a dark bar at the bottom. Only `headline`, `metrics` and `timestamp` are read, and no time is drawn without `timestamp`:

```bash
viz convert photo.jpg --scale 0.06 --emotion bull --output-dir ./runs/photo <<'EOF'
{"headline": "BTC $95K", "metrics": ["ETH: $4.2k"]}
EOF
```
