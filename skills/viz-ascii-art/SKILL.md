---
name: viz-ascii-art
description: "Generate ASCII art images and animations (PNG, GIF, MP4, 120 to 3840 px) with the viz CLI: procedural backgrounds, kaomoji faces, short headlines, and a mood set by one of 34 emotions. Also converts a photo to ASCII art. Use when the user wants ASCII art, kaomoji art, a picture that expresses an emotion, an artistic card for a headline or a few numbers, or an image turned into ASCII. Not for charts: numbers are drawn as text."
---

# VIZ ASCII Art Generator

AI handles intent, data, and emotion; VIZ renders ASCII art.

## Setup

This skill describes VIZ 0.10.1. Run `viz --version` first: it must print that version or a newer one. If `viz` is missing, install the PyPI package `aaajiao-viz` (the package named `viz` is an unrelated project):

```bash
uv tool install --python 3.15 aaajiao-viz
# or
pipx install --python python3.15 aaajiao-viz
```

Upgrade with `uv tool upgrade --python 3.15 aaajiao-viz`, or with `pipx reinstall --python python3.15 aaajiao-viz` if it was installed with pipx. VIZ needs Python 3.15 or newer. On an older one, plain `pip install` gives you 0.8.0 without an error, and that version silently ignores newer fields such as `char_size`.

In a checkout of the VIZ repository, use `uv run --locked viz` after `uv sync --locked --extra dev`.

## Protocol

```bash
viz generate --output-dir <dir> <<'EOF'
<JSON>
EOF
```

The quoted `'EOF'` passes every character unchanged. `echo '<JSON>' | viz generate --output-dir <dir>` is shorter, but breaks on text with an apostrophe. `--input file.json` reads a file instead.

`--output-dir` is **required** for both `generate` and `convert`.

### Input (JSON via stdin, all fields optional)

| Field | Type | Description |
|-------|------|-------------|
| `emotion` | string | One of 34 emotions (run `viz capabilities` to list). Unknown names are errors |
| `headline` | string | Main text overlay |
| `metrics` | list[str] | Data lines, the first 4 are drawn |
| `body` | string | Never drawn. Read together with `headline` to infer the emotion when `emotion` and `vad` are absent. Next to `emotion` or `vad` its only effect is that the current time is drawn (see `timestamp`), so leave it out |
| `title` | string | Title overlay |
| `timestamp` | string / null | Small date line. With `headline`, `metrics` or `body` the current time is drawn unless you give your own text; `null` leaves it out |
| `vad` | str/list | Direct VAD vector `[V,A,D]` each -1 to +1, wins over `emotion` |
| `effect` | string | Background effect name |
| `style` | string | Visual style preset (`geometric`/`organic`/`retro`/`psychedelic`/`minimal`/`brutal`/`ethereal`/`glitch`) |
| `char_size` | int | Draw the background with readable characters this tall, for example `24`. Without it characters are flat blocks |
| `seed` | int | Reproducibility seed -- **vary it**, don't always use 42 |
| `video` | bool | Output GIF animation |
| `mp4` | bool | Also output MP4 as `mp4_path`, turns on `video` (requires FFmpeg; without it `warnings` says why there is none) |
| `duration` / `fps` | float / int | Length in seconds and frame rate of the animation |
| `width` / `height` | int | Output size 120-3840px (default 1080) |
| `variants` | int | Generate N variants with different seeds |

More fields for precise control: `gradient`, `layout`, `decoration`, `color_scheme`, `palette`, `overlay`, `blend_mode`, `overlay_mix`, `transforms`, `postfx`, `composition`, `mask`, `variant`, `params`, `vocabulary`. See **references/** for details; defaults, ranges and length limits are in references/VISUAL_OPTIONS.md.

A still image takes about a second. An animation at 1080x1080 takes 0.5-1 s per frame, so the default clip (3 s at 15 fps) needs about half a minute. Raise the timeout of your command for longer clips, or render 540x540, which is several times faster.

### Output (stdout JSON)

**Success** (exit code 0):
```json
{"status":"ok","results":[{"path":"/abs/runs/out/viz_20260203_120000_s42.png","seed":42,"format":"png"}],"emotion":"euphoria","vad":[0.9,0.85,0.6],"resolution":[1080,1080]}
```

`path` is absolute. A GIF entry also has `duration` and `fps`. `emotion` is `null` when `vad` or the text set the mood; `vad` is always the vector that was used. A `.json` with the same name is saved next to each image: `viz generate --input <that file> --output-dir <dir>` draws the same image again.

**Success with warnings** (exit code 0). Read them: they name the inputs that were changed or ignored. Not listed: `body` next to `emotion` or `vad`, `ambient_words` that were not drawn (the seed skipped them, their group does not fit the emotion, or the group is not named exactly `positive`, `neutral` or `negative`), and animation params such as `speed`, which only show in a GIF or MP4:
```json
{"status":"ok","results":[...],"warnings":["duration clamped from 100.0 to 30.0 (range 0.1-30.0)","unknown input fields ignored: ['colour']"]}
```

**Error** (exit code 1):
```json
{"status":"error","message":"Invalid --vad: vad requires exactly 3 values (V,A,D), got 2"}
```

When `message` is only `Invalid override values`, an extra `errors` list says which options or parameters are wrong and names the valid ones.

Always check **both** exit code and `status` field. stdout is a single JSON object; progress goes to stderr.

If the command feeding the pipe is slow (over 3 seconds before its first byte), add `--input -` so VIZ waits for it. With CLI options only and nothing piped in, end the command with `</dev/null`: otherwise VIZ may wait 3 seconds for stdin and warn `stdin ignored`. Do not add `--input -` then: with `</dev/null` it is an error (the input is empty), without it VIZ may wait forever.

### Turn a Picture into ASCII Art

```bash
viz convert photo.jpg --scale 0.06 --output-dir ./runs/photo </dev/null
```

Prints `{"status":"ok","path":"/abs/runs/photo/convert_20260203_120000.png","size":[1920,1440],"charset":"classic"}`, without `results`. Set `--scale`: the result is `source width x scale x 8` pixels wide, so the default 0.3 makes a 4000 px photo 9600 px wide. All options are in references/VISUAL_OPTIONS.md.

### Discover Options at Runtime

```bash
viz capabilities --format json
```

Returns all available emotions, effects, effect parameters with defaults (`effect_params`), gradients, color schemes, layouts, decorations, transforms, postfx, masks, composition modes, variants, and input/output schemas. **Prefer this over hardcoded lists** -- it reflects the installed version. Transforms, postfx and masks are listed by name only; their parameters are in references/COMPOSITION.md.

## Quick Examples

```bash
# Minimal — each seed produces unique colors, effects, and composition
echo '{"emotion":"joy"}' | viz generate --output-dir ./runs/joy

# Style preset — lock visual character while keeping emotion direction
echo '{"emotion":"joy","style":"geometric"}' | viz generate --output-dir ./runs/joy-geo
echo '{"emotion":"joy","style":"psychedelic"}' | viz generate --output-dir ./runs/joy-psych

# Market data
echo '{"headline":"BTC $95K","emotion":"euphoria","metrics":["ETH: $4.2k"]}' | viz generate --output-dir ./runs/market

# Readable characters instead of flat blocks
echo '{"emotion":"euphoria","char_size":24,"gradient":"alpha_upper"}' | viz generate --output-dir ./runs/chars

# Animated GIF
echo '{"emotion":"panic","video":true,"duration":3}' | viz generate --output-dir ./runs/panic

# Director Mode -- precise control over composition
echo '{"emotion":"euphoria","effect":"plasma","variant":"warped","transforms":[{"type":"kaleidoscope","segments":6}],"postfx":[{"type":"vignette","strength":0.5}],"composition":"radial_masked"}' | viz generate --output-dir ./runs/director
```

## Visual Diversity

Every seed produces a unique visual: procedural palette, randomized effects, varied post-processing. To create distinct visuals:

1. **Omit seed** — simplest. Each call generates completely fresh output
2. **Use `style`** — consistent visual character with per-seed variation:
   - `geometric` / `organic` / `retro` / `psychedelic` / `minimal` / `brutal` / `ethereal` / `glitch`
3. **Director Mode** — override one or more dimensions (effect, gradient, transforms, postfx)

## References (load on demand)

| File | When to load |
|------|-------------|
| **references/STYLES.md** | Need style preset details: what each style includes |
| **references/EMOTIONS.md** | Need VAD values for all 34 emotions, custom VAD, or a brighter quiet picture |
| **references/EFFECTS.md** | Need effect parameters, ranges, or overlay/blend details |
| **references/COMPOSITION.md** | Need Director Mode: transforms, postfx, masks, variants, deformation params |
| **references/VISUAL_OPTIONS.md** | Need output settings and limits, layouts, decorations, gradients, readable characters, color schemes, vocabulary overrides, `convert` options |
| **references/EXAMPLES.md** | Need complete worked examples for various use cases |
