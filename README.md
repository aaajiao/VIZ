# viz - ASCII Art Visualization Toolkit

[![Release](https://github.com/aaajiao/VIZ/actions/workflows/release.yml/badge.svg)](https://github.com/aaajiao/VIZ/actions/workflows/release.yml)
[![PyPI version](https://img.shields.io/pypi/v/aaajiao-viz.svg)](https://pypi.org/project/aaajiao-viz/)

PNG/GIF/MP4 ASCII art. Variable resolution (default 1080x1080, up to 3840px), custom palettes, kaomoji, procedural effects, emotion-driven styles, backgrounds in flat blocks or readable characters. Pure Python 3 + Pillow.

<p align="center">
  <img src="https://raw.githubusercontent.com/aaajiao/VIZ/main/assets/example-joy.png" width="49%" alt="Joy: a purple crescent and a green-to-violet square in flat blocks, with happy kaomoji" />
  <img src="https://raw.githubusercontent.com/aaajiao/VIZ/main/assets/example-panic.gif" width="49%" alt="Panic, animated: dark blue circles with alarmed kaomoji that change color" />
</p>

Both come from an emotion and a seed, with VIZ 0.10.1:

```bash
viz generate --emotion joy --seed 3 --output-dir ./runs/joy
viz generate --emotion panic --seed 2 --video --fps 10 --width 540 --height 540 --output-dir ./runs/panic
```

## Install

Python **3.15 or newer** is required (0.8.0 was the last version for older Pythons). Development and CI use **CPython 3.15.3**.

```bash
# Preferred: uv tool
uv tool install --python 3.15 aaajiao-viz

# Alternative: pipx
pipx install --python python3.15 aaajiao-viz
```

Upgrade an existing install:

```bash
# uv tool
uv tool upgrade --python 3.15 aaajiao-viz

# pipx: move an existing tool environment to Python 3.15
pipx reinstall --python python3.15 aaajiao-viz
```

Or install into the current environment. It must be Python 3.15 or newer: on an older one, pip installs 0.8.0 without an error.

```bash
pip install aaajiao-viz
pip install -U aaajiao-viz
```

Release notes (a new version can draw old seeds differently; the changelog says when):

- [Changelog](https://github.com/aaajiao/VIZ/blob/main/CHANGELOG.md)
- [GitHub Releases](https://github.com/aaajiao/VIZ/releases)

Verify the CLI is available:

```bash
viz --version
viz --help
viz capabilities --format json
```

## AI Agent Skill

Install the `viz-ascii-art` skill so your AI coding agent knows how to use VIZ:

```bash
npx skills add aaajiao/VIZ --skill viz-ascii-art
```

Target a specific agent:

```bash
# Claude Code
npx skills add aaajiao/VIZ --skill viz-ascii-art -a claude-code

# OpenAI Codex
npx skills add aaajiao/VIZ --skill viz-ascii-art -a codex

# OpenClaw
npx skills add aaajiao/VIZ --skill viz-ascii-art -a openclaw
```

Or install manually — copy `skills/viz-ascii-art/` into your agent's skills directory:

| Agent | Skills directory |
|-------|-----------------|
| Claude Code | `.claude/skills/` or `~/.claude/skills/` |
| Codex | `.agents/skills/` or `~/.agents/skills/` |
| OpenClaw | `skills/` or `~/.openclaw/skills/` |

## Quick Start

```bash
# Generate from emotion. Leave out --seed for a new picture every time
viz generate --emotion euphoria --seed 42 --output-dir ./runs/euphoria

# AI integration via stdin JSON
echo '{"headline":"BTC $95K","emotion":"euphoria","metrics":["ETH: $4.2k"]}' | viz generate --output-dir ./runs/market

# Style preset
echo '{"emotion":"joy","style":"geometric"}' | viz generate --output-dir ./media

# Background drawn with readable characters instead of flat blocks
viz generate --emotion euphoria --char-size 24 --gradient alpha_upper --output-dir ./runs/chars

# Portrait, or any size from 120 to 3840 px
viz generate --emotion calm --width 1080 --height 1920 --output-dir ./runs/portrait

# Animated GIF. "mp4" also writes the clip as MP4 (needs FFmpeg)
echo '{"emotion":"panic","video":true}' | viz generate --output-dir ./runs/panic
echo '{"emotion":"panic","mp4":true}' | viz generate --output-dir ./runs/panic

# Turn a photo into ASCII art. The result is 8 x scale times as wide as the photo
viz convert photo.jpg --scale 0.1 --output-dir ./runs/photo

# Discover all options
viz capabilities --format json
```

## Readable Characters

By default each background character is one flat block of color. `--char-size` (`char_size` in JSON) draws the same scene with characters you can read, and `--gradient` picks which ones:

<p align="center">
  <img src="https://raw.githubusercontent.com/aaajiao/VIZ/main/assets/example-love-blocks.png" width="49%" alt="Love, seed 21, in flat blocks" />
  <img src="https://raw.githubusercontent.com/aaajiao/VIZ/main/assets/example-love-characters.png" width="49%" alt="The same scene drawn with stars" />
</p>

```bash
viz generate --emotion love --seed 21 --gradient stars_density --output-dir ./runs/love
viz generate --emotion love --seed 21 --gradient stars_density --char-size 24 --output-dir ./runs/love-chars
```

`24` is a good start, `16` keeps more of the picture, `48` is bold. `alpha_upper`, `digits` and `stars_density` read well. More in the [option reference](https://github.com/aaajiao/VIZ/blob/main/skills/viz-ascii-art/references/VISUAL_OPTIONS.md#readable-characters).

## How It Works

`viz` is an installed CLI for procedural ASCII image generation. AI decides *what* to express; VIZ decides *how* it looks.

```
emotion/text  -->  VAD vector  -->  grammar  -->  SceneSpec  -->  Engine  -->  output
                   (continuous)     (stochastic)   (full spec)    (auto-      (PNG/GIF/MP4,
                                                                  scaled)     variable res)
```

Emotions use the **VAD model** (Valence-Arousal-Dominance): 34 named emotions map to points in continuous 3D space. The emotion sets the mood: warmth, saturation, brightness, faces and speed. The seed picks the effect, layout, gradient and the rest almost evenly, and the emotion only tilts those choices a little — same emotion + different seed = different output.

Quiet emotions such as `calm` and `sadness` come out darker than lively ones, but never so dark that the pattern is lost.

Every seed generates a **unique 16-color palette procedurally**. Named color schemes (heat/rainbow/cool/matrix/plasma/ocean/fire) and your own `palette` are available as Director Mode overrides.

**8 style presets** shape the overall visual character: `geometric` / `organic` / `retro` / `psychedelic` / `minimal` / `brutal` / `ethereal` / `glitch`. Pass one via `"style"` in stdin JSON or `--style`.

Combinatorial space: 86 variants of 17 effects x 9 transforms x 7 postfx x 6 masks x 73 gradients x 8 decorations x bg_fill combos x per-seed palette x 8 style presets x continuous params = effectively infinite.

## Commands

| Command | Purpose |
|---------|---------|
| `generate` | Render visualization (variable resolution, PNG/GIF/MP4) |
| `convert` | Convert image to ASCII art |
| `capabilities` | Output full inventory as JSON for AI discovery |

## Input (stdin JSON, all fields optional)

```json
{
  "emotion": "euphoria",
  "headline": "BTC $95K",
  "metrics": ["ETH: $4.2k", "SOL: $300"],
  "vocabulary": {"particles": "$€¥₿↑↓", "kaomoji_moods": ["euphoria", "excitement"]}
}
```

Without `emotion` or `vad`, the emotion is read from `headline` and `body`, in English or Chinese. `vocabulary` overrides specific visual assets, such as particles, kaomoji moods, decoration chars and ambient words. The fields are explained in [docs/ai-integration.md](https://github.com/aaajiao/VIZ/blob/main/docs/ai-integration.md) (Chinese); [SKILL.md](https://github.com/aaajiao/VIZ/blob/main/skills/viz-ascii-art/SKILL.md) has the main ones in English.

## Output

stdout is one JSON object. Progress goes to stderr. `generate` prints:

```json
{"status": "ok", "results": [{"path": "/tmp/viz_out/viz_20260203_120000_s42.png", "seed": 42, "format": "png"}], "emotion": "euphoria", "vad": [0.9, 0.85, 0.6], "resolution": [1080, 1080]}
```

`vad` is the emotion vector that was used. A `warnings` list is added when an input was changed or ignored. Every error exits with code 1 and prints `{"status": "error", "message": "..."}`. When `message` is only `Invalid override values`, an `errors` list says what is wrong, one entry per mistake.

`generate` also saves a `.json` with the same name next to each image. Replay it with the same VIZ version to get the same bytes back:

```bash
viz generate --input /tmp/viz_out/viz_20260203_120000_s42.json --output-dir ./replay
```

`convert` prints `status`, `path`, `size` and `charset`, and saves only the PNG.

## Director Mode

The grammar picks everything from the seed and the emotion. Override any dimension for precise control:

```bash
viz generate --emotion euphoria --seed 100 \
  --effect plasma --variant warped \
  --transforms kaleidoscope:segments=6 \
  --postfx vignette:strength=0.5 scanlines:spacing=4 \
  --composition radial_masked \
  --output-dir ./runs/director-euphoria
```

Details in [docs/composition.md](https://github.com/aaajiao/VIZ/blob/main/docs/composition.md).

## Project Structure

```
viz.py                          # Single CLI entry
lib/                            # Shared: kaomoji, content, text drawing, box-drawing chars
procedural/
  engine.py                     # Render orchestrator (auto-scaled buffer -> output)
  renderer.py                   # Flat blocks or readable characters
  bg_fill.py                    # Second pass that textures the background
  effects/                      # 17 pluggable effects + 86 structural variants
  transforms.py                 # 9 domain transforms (mirror, kaleidoscope, tile, ...)
  postfx.py                     # 7 buffer-level post-FX (vignette, scanlines, ...)
  masks.py                      # 6 spatial masks (radial, noise, sdf, ...)
  flexible/
    emotion.py                  # VAD continuous emotion space (34 anchors)
    grammar.py                  # Stochastic visual grammar
    pipeline.py                 # Main pipeline orchestrator
docs/                           # Detailed documentation
skills/viz-ascii-art/           # AgentSkills integration
```

## Documentation

The guides in `docs/` are mostly in Chinese. The option reference is in English.

| Doc | Content |
|-----|---------|
| [ai-integration.md](https://github.com/aaajiao/VIZ/blob/main/docs/ai-integration.md) | **Start here.** JSON protocol, capabilities, examples |
| [flexible.md](https://github.com/aaajiao/VIZ/blob/main/docs/flexible.md) | VAD model, grammar, SceneSpec |
| [composition.md](https://github.com/aaajiao/VIZ/blob/main/docs/composition.md) | How transforms, masks, PostFX and background fill work |
| [effects.md](https://github.com/aaajiao/VIZ/blob/main/docs/effects.md) | How the 17 effects work |
| [kaomoji.md](https://github.com/aaajiao/VIZ/blob/main/docs/kaomoji.md) | 22 moods, 330 faces |
| [box_chars.md](https://github.com/aaajiao/VIZ/blob/main/docs/box_chars.md) | 73 gradients, 37 charsets |
| [Option reference](https://github.com/aaajiao/VIZ/tree/main/skills/viz-ascii-art/references) | Every name, parameter, default and range: emotions, effects, composition, visual options, styles |

## Development

Install [uv](https://docs.astral.sh/uv/getting-started/installation/) **0.14.0** first. `.python-version` selects CPython 3.15.3; uv can download it if it is not installed. `uv.lock` records exact runtime and development dependencies, including their distribution hashes. `.venv/` is generated locally and is not committed.

```bash
git clone https://github.com/aaajiao/VIZ.git
cd VIZ
uv sync --locked --extra dev
uv run --locked --extra dev pytest tests/ -v
uv run --locked --extra dev python -m build --no-isolation
uv run --locked viz --help
```

The build command creates an sdist and then builds the wheel from that sdist. `--no-isolation` uses the build frontend, setuptools and wheel versions installed from the lockfile; the backend versions are also pinned in `pyproject.toml`. GitHub runs the tests on Linux, macOS and Windows and builds the package, but only for a release, so run the tests locally before merging.

For a clean rebuild, close any process using the old environment, remove the generated `.venv/` directory, and run `uv sync --locked --extra dev` again. For an isolated check without replacing `.venv/`, set `UV_PROJECT_ENVIRONMENT` to an empty directory outside the checkout before running the commands above. Use `uv run` for project commands, or activate `.venv` before running the bare `viz` examples in the detailed documentation.

The Dev Container uses the same setup through `.devcontainer/setup.sh`: it installs the pinned uv release when needed, syncs the lockfile into `.venv`, and installs system FFmpeg. VS Code uses `.venv/bin/python` with Pylance. Nothing is installed into the global Python environment.

To update dependencies intentionally, change `pyproject.toml` when needed, run `uv lock --upgrade-package PACKAGE`, and review the lockfile diff. Update `.python-version` when changing the interpreter baseline. Rebuild, run the full test suite, and check the built wheel before committing the version configuration, lockfile and documentation together. A stale lockfile makes `--locked` fail instead of silently resolving new versions.

Published package: [aaajiao-viz on PyPI](https://pypi.org/project/aaajiao-viz/)

Runtime dependency: `Pillow>=13.0.0` (the exact development version is locked). All math is pure Python stdlib (no NumPy). MP4 output requires system FFmpeg.

## License

MIT - see [LICENSE](https://github.com/aaajiao/VIZ/blob/main/LICENSE). The bundled GNU Unifont font (SIL OFL 1.1) and the parts ported from play.core (Apache-2.0) keep their own licences, see [THIRD_PARTY_NOTICES.md](https://github.com/aaajiao/VIZ/blob/main/THIRD_PARTY_NOTICES.md).

## Reference

- [play.ertdfgcvb.xyz](https://play.ertdfgcvb.xyz) - Inspiration
- [play.core v1.1](https://github.com/ertdfgcvb/play.core/tree/v1.1) - Core reference
