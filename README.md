# viz - ASCII Art Visualization Toolkit

[![Release](https://github.com/aaajiao/VIZ/actions/workflows/release.yml/badge.svg)](https://github.com/aaajiao/VIZ/actions/workflows/release.yml)
[![PyPI version](https://img.shields.io/pypi/v/aaajiao-viz.svg)](https://pypi.org/project/aaajiao-viz/)

PNG/GIF/MP4 ASCII art. Variable resolution (default 1080x1080, up to 3840px), custom palettes, kaomoji, procedural effects, emotion-driven styles. Pure Python 3 + Pillow.

<p align="center">
  <img src="https://raw.githubusercontent.com/aaajiao/VIZ/main/assets/viz_20260211_121447.png" width="480" alt="VIZ static output" />
  <img src="https://raw.githubusercontent.com/aaajiao/VIZ/main/assets/viz_20260211_121607.gif" width="480" alt="VIZ animated output" />
</p>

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

Alternative if you want to install into the current Python environment:

```bash
pip install aaajiao-viz
pip install -U aaajiao-viz
```

Release notes:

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
| Codex | `.codex/skills/` or `~/.codex/skills/` |
| OpenClaw | `skills/` or `~/.openclaw/skills/` |

## Quick Start

```bash
# Generate from emotion
viz generate --emotion euphoria --seed 42 --output-dir ./runs/euphoria

# AI integration via stdin JSON
echo '{"headline":"BTC $95K","emotion":"euphoria","metrics":["ETH: $4.2k"]}' | viz generate --output-dir ./runs/market

# Style preset
echo '{"emotion":"joy","style":"geometric"}' | viz generate --output-dir ./media

# Background drawn with readable characters instead of flat blocks
viz generate --emotion euphoria --char-size 24 --gradient alpha_upper --output-dir ./runs/chars

# Animated GIF
echo '{"emotion":"panic","video":true}' | viz generate --output-dir ./runs/panic

# Discover all options
viz capabilities --format json
```

## How It Works

`viz` is an installed CLI for procedural ASCII image generation. AI decides *what* to express; VIZ decides *how* it looks.

```
emotion/text  -->  VAD vector  -->  grammar  -->  SceneSpec  -->  Engine  -->  output
                   (continuous)     (stochastic)   (full spec)    (auto-      (PNG/GIF/MP4,
                                                                  scaled)     variable res)
```

Everything is driven by the **VAD emotion model** (Valence-Arousal-Dominance). 34 named emotions map to points in continuous 3D space. The grammar system samples visual choices weighted by emotion — same emotion + different seed = different output.

Every seed generates a **unique 16-color palette procedurally**. Named color schemes (heat/rainbow/cool/matrix/plasma/ocean/fire/default) are available as Director Mode overrides.

**8 style presets** shape the overall visual character: `geometric` / `organic` / `retro` / `psychedelic` / `minimal` / `brutal` / `ethereal` / `glitch`. Pass one via `"style"` in stdin JSON or `--style`.

Combinatorial space: 17 effects x 86 variants x 9 transforms x 7 postfx x 6 masks x 73 gradients x 8 decorations x bg_fill combos x per-seed palette x 8 style presets x continuous params = effectively infinite.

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

Emotion drives all visual choices. `vocabulary` overrides specific visual assets (particles, kaomoji moods, decoration chars). Full field reference in [docs/ai-integration.md](https://github.com/aaajiao/VIZ/blob/main/docs/ai-integration.md).

## Output

```json
{"status": "ok", "results": [{"path": "/tmp/viz_out/viz_20260203_120000_s42.png", "seed": 42, "format": "png"}], "emotion": "euphoria", "resolution": [1080, 1080]}
```

A `.json` with the same name is saved next to each image. Replay it to get the same bytes back:

```bash
viz generate --input /tmp/viz_out/viz_20260203_120000_s42.json --output-dir ./replay
```

## Director Mode

Grammar auto-selects everything from emotion. Override any dimension for precise control:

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

The build command creates an sdist and then builds the wheel from that sdist. `--no-isolation` uses the build frontend, setuptools and wheel versions installed from the lockfile; the backend versions are also pinned in `pyproject.toml`. GitHub runs these same commands on Linux, macOS and Windows, but only for a release, so run the tests locally before merging.

For a clean rebuild, close any process using the old environment, remove the generated `.venv/` directory, and run `uv sync --locked --extra dev` again. For an isolated check without replacing `.venv/`, set `UV_PROJECT_ENVIRONMENT` to an empty directory outside the checkout before running the commands above. Use `uv run` for project commands, or activate `.venv` before running the bare `python3` examples in the detailed documentation.

The Dev Container uses the same setup through `.devcontainer/setup.sh`: it installs the pinned uv release when needed, syncs the lockfile into `.venv`, and installs system FFmpeg. VS Code uses `.venv/bin/python` with Pylance; the setup no longer installs Python packages or a separate type checker into the global environment.

To update dependencies intentionally, change `pyproject.toml` when needed, run `uv lock --upgrade-package PACKAGE`, and review the lockfile diff. Update `.python-version` when changing the interpreter baseline. Rebuild, run the full test suite, and check the built wheel before committing the version configuration, lockfile and documentation together. A stale lockfile makes `--locked` fail instead of silently resolving new versions.

Published package: [aaajiao-viz on PyPI](https://pypi.org/project/aaajiao-viz/)

Runtime dependency: `Pillow>=13.0.0` (the exact development version is locked). All math is pure Python stdlib (no NumPy). MP4 output requires system FFmpeg.

## License

MIT - see [LICENSE](https://github.com/aaajiao/VIZ/blob/main/LICENSE). The bundled GNU Unifont font (SIL OFL 1.1) and the parts ported from play.core (Apache-2.0) keep their own licences, see [THIRD_PARTY_NOTICES.md](https://github.com/aaajiao/VIZ/blob/main/THIRD_PARTY_NOTICES.md).

## Reference

- [play.ertdfgcvb.xyz](https://play.ertdfgcvb.xyz) - Inspiration
- [play.core v1.1](https://github.com/ertdfgcvb/play.core/tree/v1.1) - Core reference
