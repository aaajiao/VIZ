# AGENTS.md

This file provides guidance to Codex (Codex.ai/code) when working with code in this repository.

## What This Is

ASCII art visualization toolkit producing 1080x1080 PNG/GIF/MP4 images with kaomoji, procedural effects, and emotion-driven visual styles. Pure Python 3 + Pillow. Packaged as the `aaajiao-viz` CLI, with `viz.py` as the console entry module.

## Development Workflow

**This repository now uses `main` as the only long-lived branch.** Land changes on `main` unless a temporary feature branch is explicitly needed.

```bash
# Create the locked CPython 3.15.3 editable dev environment (uv 0.14.0)
uv sync --locked --extra dev

# Run all tests
uv run --locked --extra dev pytest tests/ -v

# Build wheel + sdist
uv run --locked --extra dev python -m build --no-isolation

# Run single test file
uv run --locked --extra dev pytest tests/test_emotion.py -v

# Run single test
uv run --locked --extra dev pytest tests/test_emotion.py::TestEmotionAnchors::test_joy -v

# Generate a test visualization
uv run --locked viz generate --emotion euphoria --seed 42 --output-dir ./media
```

Project metadata lives in `pyproject.toml`; Python 3.15 is the minimum supported version, `.python-version` pins CPython 3.15.3, and `uv.lock` records runtime/test/build dependencies. Runtime dependency is `Pillow>=13.0.0`. Keep the exact build backend requirements aligned with the `dev` extra. Use `--locked` to detect dependency drift and `--no-isolation` to build with the locked backend. CI runs only for a release, not on pull requests or on `main`: run the full test suite locally before merging. At release it tests on Linux, macOS and Windows, builds an sdist and wheel on the pinned interpreter, and smoke-tests the wheel outside the source checkout. `test.yml` can also be started by hand from the Actions tab, for example for a change to a workflow or to platform-specific code. Do not commit `.venv/` or generated distributions.

## Architecture

**Two-layer design**: `lib/` provides shared utilities (kaomoji, content, character data, text rendering), `procedural/` is the rendering engine.

**Rendering pipeline** (the critical path):
1. `viz.py generate` parses CLI args + stdin JSON -> calls `FlexiblePipeline`
2. `FlexiblePipeline` (`procedural/flexible/pipeline.py`) orchestrates: emotion -> VAD vector -> visual grammar -> effect selection -> sprite layout -> decoration. Grammar uses near-uniform random selection for effects, gradients, layouts, decorations, postfx, transforms, composition modes. Emotion parameters provide <=20% bias, not deterministic selection.
3. `Engine` (`procedural/engine.py`) renders: creates Buffer of Cells (default 160x160, auto-scaled from output resolution) -> effect fills buffer -> PostFX chain -> **bg_fill second render pass** -> `buffer_to_image()` -> brightness scaling (quiet emotions are darker, but a floor on `picture_level()` keeps every picture visible) -> `lift_levels()` for pictures that are almost flat -> upscale to output resolution (default 1080x1080) via NEAREST (with `char_size`, `draw_characters()` applies the same brightness and replaces the last two steps) -> faces, decorations and ambient words -> filter + contrast -> title and content text (`on_top` sprites) -> save. Filter modes: sharpen/blur/detail/none (grammar selects randomly). Contrast range: 0.7-1.8.

**Composition layer**: `procedural/transforms.py` (9 domain transforms + `TransformedEffect`), `procedural/postfx.py` (7 buffer-level post-FX), `procedural/masks.py` (6 spatial masks + `MaskedCompositeEffect`), `procedural/effects/variants.py` (86 structural variants across 17 effects). Grammar auto-selects all composition features; CLI also exposes them via `--transforms`, `--postfx`, `--composition`, `--mask`, `--variant` for precise control ("Director Mode"). All three composition layers support **time-aware animation** for GIF/video output: transforms use animated kwargs (`_resolve_animated_kwargs`), PostFX receive `_time` from Engine, masks read `mask_anim_speed` from params. Static PNG (time=0) is unaffected. See `docs/composition.md`.

**Background fill** (`procedural/bg_fill.py`): Second render pass that fills `bg=None` cells. Runs a separate effect (with variant + transforms + postfx + mask + color scheme) on a temp buffer, extracts `char_idx` as intensity, maps through color scheme, dims to ~30%, and blends with fg. Grammar selects all layers independently via `_choose_bg_fill_spec()`. Combinatorial space: 13 effects x variants x transforms (incl. rotate/zoom) x postfx (incl. invert/edge_detect/pixelate) x masks (incl. horizontal_split/vertical_split/sdf) x color schemes (7 named + procedural generation default) = effectively infinite combos. Excludes heavy simulation effects (game_of_life, sand_game, slime_dish, dyna).

**Key types** (in `procedural/types.py`): `Context` (immutable by convention), `Cell` (char_idx 0-9, fg RGB, bg RGB|None), `Buffer` (2D Cell grid), `Effect` (Protocol: pre/main/post).

**Emotion system**: VAD (Valence-Arousal-Dominance) continuous space with 34 anchors in `procedural/flexible/emotion.py`. Each axis -1 to +1. Drives all visual parameters.

**Content flow**: stdin JSON, `--input FILE|-`, or CLI args -> `make_content()` sanitizes + warns -> `FlexiblePipeline` -> rendered image -> stdout JSON with path. All errors, argparse ones included, exit code 1 with `{"status":"error"}`. stdout carries that one JSON object only; progress and tracebacks go to stderr. Successful output includes `"vad"` (the vector used) and an optional `"warnings"` list when inputs were clamped, truncated or ignored. Output schema is per-command (`generate` vs `convert`).

**Director Mode**: CLI args `--transforms`, `--postfx`, `--blend-mode`, `--overlay`, `--overlay-mix`, `--composition`, `--mask`, `--variant`, `--color-scheme`, `--gradient`, `--char-size` expose all composition dimensions for precise AI control. Every accepted option must change the picture; a name that does not exist is an error, and input that cannot take effect is listed in `warnings`. Extra random choices an override needs come from their own seeded stream, so the rest of the picture stays the same. `tests/test_overrides.py` checks this for every option and effect parameter.

**Character data**: `lib/box_chars.py` is the single source of truth for all character/gradient data (`GRADIENTS`, `CHARSETS`, `BORDER_SETS`). `procedural/palette.py` re-exports `GRADIENTS` as `ASCII_GRADIENTS` and owns color functions. `grammar.py` imports `CHARSETS`/`BORDER_SETS` to build decoration and particle char pools.

**Color scheme**: Grammar defaults to procedural per-seed palette generation (`generate_palette()`); named schemes (`heat`, `rainbow`, `cool`, `matrix`, `plasma`, `ocean`, `fire`) are Director Mode overrides via `--color-scheme` and are sampled into a 16-color palette, so every effect follows them; `default` means the per-seed palette. Continuous coloring via `value_to_color_continuous(warmth, saturation)` and custom palettes (`palette` field: list of RGB tuples) via `value_to_color_from_palette()` also supported. Stored in `SceneSpec.color_scheme` / `SceneSpec.palette` and passed to both Engine and bg_fill.

**Variable resolution**: Output size configurable via `width`/`height` (120-3840px, default 1080x1080). Internal buffer auto-computed as output ÷ 6.75 (minimum 40px). Supports non-square (portrait 1080x1920, preview 540x540). `FlexiblePipeline` already parameterized; `viz.py` computes sizes and passes through.

## Forbidden Patterns

- **NumPy** - all math must be pure Python stdlib (`procedural/core/` has vec, sdf, noise, mathx)
- **High-res compute** - internal buffer auto-scaled (~output ÷ 6.75), upscale to output resolution
- **Type hints** - not used except in `procedural/types.py` and `procedural/flexible/`
- **Empty catch blocks** - only acceptable for pixel manipulation glitch effects and font loading fallbacks

## Code Conventions

- **Imports**: stdlib -> third-party -> local, blank-line separated. Local imports use `try/except ImportError` for path flexibility (`from lib.x` with fallback to `from viz.lib.x`).
- **Naming**: `SCREAMING_SNAKE` constants, `snake_case` functions, `PascalCase` classes, `snake_case` dict keys.
- **Docstrings**: Bilingual Chinese/English format: `"""生成可视化 - Generate visualization"""`
- **Font loading**: Always provide fallback with `try: truetype() except: load_default()`
- **Canvas**: Default 1080x1080 (configurable via `--width`/`--height`, 120-3840px), post-process with filter (sharpen/blur/detail/none) + contrast (0.7-1.8)
- **Scaling**: sprite sizes, offsets and margins are designed for 1080 px and scale with `min(width, height) / 1080`. New effects should measure in shares of the short side, not in cells
- **Time**: an effect that simulates steps advances by elapsed time (`StepClock` in `effects/base.py`), never once per frame, and has something to show at time 0. `ctx.rng` restarts every frame, so keep a seeded RNG of its own
- **Output paths**: `viz_{timestamp}_s{seed}.{png|gif}` in `--output-dir` (required), with companion `.json` that replays that one image via `--input`. Same version + same input + same seed must give the same bytes: draw every random choice from an RNG derived from the seed, never from the global `random` module

## Where to Make Changes

| Task | Location |
|------|----------|
| New CLI command | `viz.py` -> add subparser + command function |
| New background effect | `procedural/effects/` + register in `__init__.py` EFFECT_REGISTRY + list its params in `params.py` EFFECT_PARAMS + a table in the skill's `EFFECTS.md` |
| Color scheme | `procedural/palette.py` -> `COLOR_SCHEMES` + `generate_palette()` + color functions |
| Style preset | `procedural/style_presets.py` -> `STYLE_PRESETS` dict |
| Readable background characters | `procedural/renderer.py` -> `draw_characters()` |
| ASCII gradient | `lib/box_chars.py` -> `GRADIENTS` (single source; `palette.py` re-exports as `ASCII_GRADIENTS`) |
| Kaomoji faces | `lib/kaomoji_data.py` -> `KAOMOJI_SINGLE` dict |
| Box-drawing charset | `lib/box_chars.py` -> `CHARSETS`, `BORDER_SETS` |
| Video/GIF/MP4 rendering | `procedural/engine.py` -> `render_video()`, `save_gif()`, `gif_timing()`, `Mp4Writer` |
| Emotion mapping | `procedural/flexible/emotion.py` -> VAD anchors |
| Visual grammar rules | `procedural/flexible/grammar.py` |
| Decoration style | `procedural/flexible/decorations.py` -> add `deco_xxx()` + register |
| Content integration | `procedural/flexible/pipeline.py` -> `FlexiblePipeline` |
| Layout algorithms | `procedural/layouts.py` -> scatter, grid, spiral, force |
| Sprite animation | `procedural/layers.py` -> breathing, floating, color_cycle |
| Text, face and decoration drawing | `lib/text.py` -> `draw_text()`, `fit_text()`; positions are centres, sizes are pixels |
| New domain transform | `procedural/transforms.py` -> add function + TRANSFORM_REGISTRY |
| New post-FX | `procedural/postfx.py` -> add function + POSTFX_REGISTRY |
| New spatial mask | `procedural/masks.py` -> add class + MASK_REGISTRY |
| New effect variant | `procedural/effects/variants.py` -> VARIANT_REGISTRY dict |
| Composition mode | `viz.py` -> `_VALID_COMPOSITION_MODES` + `procedural/flexible/grammar.py` -> `_choose_composition_mode()` |
| New layout/decoration/blend mode | `viz.py` -> `_VALID_LAYOUTS` / `_VALID_DECORATIONS` / `_VALID_BLEND_MODES` (capabilities, argparse, validation auto-sync) |
| New input field | `viz.py` -> `_INPUT_SCHEMA` + CLI option + `_SAME_NAME_ARGS` (or `_merge_cli_args()` when the value needs parsing; without it the option is silently ignored), `lib/content.py` -> `make_content()`, `tests/test_overrides.py` -> `_OPTIONS`; document it in `docs/ai-integration.md`, `SKILL.md` and `VISUAL_OPTIONS.md` |
| Names, parameters, defaults and ranges in the docs | `skills/viz-ascii-art/references/`: the only written copy. `docs/` explains how things work and links to it; `TestDocs` in `tests/test_overrides.py` checks most of the tables against the code, but not their descriptions |
| Background fill logic | `procedural/bg_fill.py` -> `bg_fill()` |
| Background fill grammar | `procedural/flexible/grammar.py` -> `_choose_bg_fill_spec()` |

## Adding a New Effect

```python
# procedural/effects/my_effect.py
class MyEffect:
    def pre(self, ctx, buffer):    # Init state, called once per frame, return dict
        return {'param': ctx.params.get('param', 1.0)}
    def main(self, x, y, ctx, state):  # Per-pixel, return Cell
        return Cell(char_idx=int(value * 9), fg=color, bg=None)
    def post(self, ctx, buffer, state):  # Optional global modifications
        pass

# Register in procedural/effects/__init__.py:
from .my_effect import MyEffect
EFFECT_REGISTRY['my_effect'] = MyEffect

# List its params and defaults in procedural/effects/params.py. The CLI checks
# names against this table, and tests check that every param changes the output:
EFFECT_PARAMS['my_effect'] = {'param': 1.0}
```

## MP4 Output

MP4 uses FFmpeg subprocess (not a Python library). Triggered via `--mp4`, which implies `--video`. `Mp4Writer` pipes raw frames to FFmpeg while `save_gif()` writes the GIF from the same stream, so full-color frames are never kept in memory (Pillow keeps a palette copy of each until the GIF is written, a little over 1 MB at 1080x1080). Without FFmpeg, or when it fails, the GIF is still written and the reason goes to `warnings`.

## Version & Release

`viz_version.py` -> `__version__` is the only place that stores the version. `pyproject.toml` reads it at build time and `viz capabilities` reads it at run time.

Release:
1. Set `__version__` in `viz_version.py`.
2. In `CHANGELOG.md`, rename `## Unreleased` to `## X.Y.Z - YYYY-MM-DD` and start a new empty `## Unreleased`.
3. Bring the README, the API and the skill up to date with the new version. This is part of every release: do it without being asked. Go through the changelog entry line by line, and check each change against all three:
   - **README.md**: features, install steps, commands and sample output. When pictures changed, render `assets/example-*` again with the commands written next to them. Keep `assets/viz_20260211_*`: the PyPI pages of older versions show them.
   - **API**: `_INPUT_SCHEMA`, `_CONVERT_INPUT_SCHEMA`, `_CONVERT_OPTIONS`, `output_schema` and the `--help` texts in `viz.py`; `docs/ai-integration.md` and the other guides in `docs/`; the docstrings of `FlexiblePipeline` and `Engine`.
   - **Skill**: `skills/viz-ascii-art/SKILL.md` and its `references/`.
   - Then set the version that `README.md`, `SKILL.md` and `docs/ai-integration.md` say they describe. Do this last: it states that the file was checked.
4. Run the full test suite, on Linux if you can: the README pictures are compared only there. It fails when `README.md`, `SKILL.md` or `docs/ai-integration.md` names another version, when an input field is missing from the docs, when a default or limit in the output settings is missing or wrong, when a parameter default in the skill's tables differs from the code, when a JSON input example in those three files or the skill's `references/` does not run, or when a README picture clearly differs from what its command renders. It does not run the other `viz ...` command lines in the docs and does not check descriptions: do that yourself.
5. Land all of it on `main`, then `git tag vX.Y.Z` + `git push origin vX.Y.Z`.

The `v*` tag triggers `.github/workflows/release.yml`: check that the tag matches the version and that the changelog has an entry -> run `test.yml`, which also builds once -> publish those files to PyPI -> create the GitHub Release with the same files and the changelog entry as its text.

If a job got no runner, re-run the failed jobs. If a test fails, nothing has been published yet: fix it on `main`, delete the tag (and its GitHub Release, if there is one), and tag the fixed commit with the same version.

`pyproject.toml` `required-version` is the only uv pin that CI and the Dev Container read; when changing it, also update the number shown in `README.md` and this file. GitHub Actions are pinned to commit SHAs with the version in a comment; Dependabot proposes updates monthly.

## Further Reference

Detailed docs in `docs/`: `ai-integration.md` (start here), `flexible.md`, `effects.md`, `composition.md`, `kaomoji.md`, `box_chars.md`. Option reference in `skills/viz-ascii-art/references/`.
