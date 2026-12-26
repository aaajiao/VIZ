---
name: viz-ascii-art
description: "Generate ASCII art visualizations with kaomoji, procedural effects, and emotion-driven styles. Renders 1080x1080 PNG/GIF/MP4 (variable resolution up to 3840px). Use when users want to create visualizations, ASCII art, emotion-based graphics, or kaomoji art."
---

# VIZ ASCII Art Generator

AI handles intent, data, and emotion; VIZ renders ASCII art.

Preferred CLI: `viz` (installed in a Python 3.15+ environment). Repo-local fallback: `uv run --locked viz` after `uv sync --locked --extra dev`; this selects the repository's pinned interpreter and dependencies.

## Protocol

```bash
echo '<JSON>' | viz generate --output-dir <dir>
```

`--output-dir` is **required** for both `generate` and `convert`.

### Input (JSON via stdin, all fields optional)

| Field | Type | Description |
|-------|------|-------------|
| `emotion` | string | One of 34 emotions (run `viz capabilities` to list). Unknown names are errors |
| `headline` | string | Main text overlay |
| `metrics` | list[str] | Data lines, the first 4 are drawn |
| `body` | string | Not drawn. Read together with `headline` to infer the emotion when `emotion` and `vad` are absent |
| `title` | string | Title overlay |
| `vad` | str/list | Direct VAD vector `[V,A,D]` each -1 to +1, wins over `emotion` |
| `effect` | string | Background effect name |
| `style` | string | Visual style preset (`geometric`/`organic`/`retro`/`psychedelic`/`minimal`/`brutal`/`ethereal`/`glitch`) |
| `char_size` | int | Draw the background with readable characters this tall, for example `24`. Without it characters are flat blocks |
| `seed` | int | Reproducibility seed -- **vary it**, don't always use 42 |
| `video` | bool | Output GIF animation |
| `mp4` | bool | Also output MP4 as `mp4_path` (requires FFmpeg; without it `warnings` says why there is none) |
| `width` / `height` | int | Output size 120-3840px (default 1080) |
| `variants` | int | Generate N variants with different seeds |

More fields (overlay, color_scheme, palette, transforms, postfx, composition, mask, variant, params, vocabulary) available for advanced control. See **references/** for details.

### Output (stdout JSON)

**Success** (exit code 0):
```json
{"status":"ok","results":[{"path":"./runs/out/viz_20260203_s42.png","seed":42,"format":"png"}],"emotion":"euphoria","vad":[0.9,0.85,0.6],"resolution":[1080,1080]}
```

**Success with warnings** (exit code 0). Read them: they name every input that was changed or ignored. Not listed: animation params such as `speed`, which only show in a GIF or MP4:
```json
{"status":"ok","results":[...],"warnings":["duration clamped from 100.0 to 30.0 (range 0.1-30.0)","unknown input fields ignored: ['colour']"]}
```

**Error** (exit code 1):
```json
{"status":"error","message":"Invalid --vad: vad requires exactly 3 values (V,A,D), got 2"}
```

Always check **both** exit code and `status` field. stdout is a single JSON object; progress goes to stderr.

If the command feeding the pipe is slow (over 3 seconds before its first byte), add `--input -` so VIZ waits for it. `--input file.json` reads a file instead of stdin.

### Discover Options at Runtime

```bash
viz capabilities --format json
```

Returns all available emotions, effects, effect parameters with defaults (`effect_params`), gradients, color schemes, layouts, decorations, transforms, postfx, masks, composition modes, variants, and input/output schemas. **Prefer this over hardcoded lists** -- it reflects the installed version.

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
| **references/EMOTIONS.md** | Need VAD values for all 34 emotions or custom VAD usage |
| **references/EFFECTS.md** | Need effect parameters, ranges, or overlay/blend details |
| **references/COMPOSITION.md** | Need Director Mode: transforms, postfx, masks, variants, deformation params |
| **references/VISUAL_OPTIONS.md** | Need layouts, decorations, gradients, readable characters, color schemes, vocabulary overrides |
| **references/EXAMPLES.md** | Need complete worked examples for various use cases |
