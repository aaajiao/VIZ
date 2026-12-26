# Changelog

All notable changes to this project are documented here.

## Unreleased

## 0.10.1 - 2026-12-26

The API reports more mistakes, and its docs and the agent skill were checked line by line against the code. Pictures from `generate` do not change.

### Added

- `viz capabilities` describes the input fields and options of `convert` (`input_schema_convert`, `options_convert`) and the error output, and `input_schema` states defaults, ranges and length limits. `--format text` lists styles, gradients, transforms, post-FX, masks, composition modes, blend modes and convert charsets too.
- The skill explains how to install VIZ, how to use `convert`, and which defaults and limits apply.

### Changed

- An animated transform parameter with an unknown `mode` or key is an error. A misspelt mode used to run as `oscillate`.
- A fraction given for a whole number (`seed`, `fps`, `width`, `height`, `variants`, `char_size`) and palette values that are not whole numbers from 0 to 255 are listed in `warnings`. They were changed silently.

### Fixed

- `convert` no longer draws an empty dark bar when the input JSON has no text for it.
- `EmotionVector.slerp()` moves the strength evenly from one emotion to the other, and an emotion interpolated with itself stays the same.
- Docs: examples that failed as written, wrong units, formulas and parameter meanings, and the settings of `FlexiblePipeline` and `Engine`.

## 0.10.0 - 2026-12-26

Backgrounds can be drawn with readable characters, and quiet emotions can be seen. Seeds from 0.9.1 keep their scene, but dark ones are brighter.

### Added

- `char_size` (`--char-size`) draws the background with characters you can read. Each character used to be one flat block, so the 73 gradients differed only in brightness. The seed keeps its composition, colors, faces and text. Without the option the background is drawn in blocks, as before.

### Changed

- Quiet emotions such as `calm`, `sadness` and `apathy` no longer come out almost black. They are still darker than lively ones, but no picture is dimmed below a level where its pattern shows, and scenes that are too dark to begin with are brightened up to three times. Dark pictures of lively emotions get the same lower limit; pictures that were bright enough look the same.

### Fixed

- Almost flat backgrounds in one strong color keep their brightness when their pattern is stretched. A few seeds turned into a loud red or green field.

## 0.9.1 - 2026-12-24

A newer bundled font. Most seeds from 0.9.0 render the same scene with slightly redrawn faces.

### Changed

- The bundled font is Unifont-JP 18.0.02 (was 15.1.01). It adds 1,533 characters. Kana and a few Hangul letters are redrawn, so about four in five default images have a face that looks slightly different. ASCII, box-drawing characters and blocks are the same.
- Develop and release with CPython 3.15.3, and use Ubuntu 26.04 in the dev container.

### Fixed

- The dev container setup stops with an error when FFmpeg cannot be installed. It used to report success.

## 0.9.0 - 2026-12-24

A repair release: options do what the docs say, the same input gives the same bytes, and text, faces and almost-black backgrounds can be seen. Seeds from 0.8.0 render differently, and Python 3.15 is now required.

### Fixed

- Same input and seed now give byte-identical PNG and GIF files. Kaomoji faces were picked from an unseeded global random source at render time, so every run differed and faces changed on every GIF frame. Existing seeds keep their layout but show different faces.
- stdin JSON is no longer dropped when it takes more than 0.1 s to arrive. `generate` and `convert` wait up to 3 s for the first byte and then read to the end; if an open pipe stays silent, the output says so in `warnings`.
- stdout holds exactly one JSON object for `--video` and `--mp4` too. Progress messages moved to stderr. FFmpeg no longer reads the caller's stdin.
- Every failure prints `{"status":"error"}` and exits 1, including usage errors (previously exit 2 with no JSON), unexpected exceptions, an unusable `--output-dir`, and input that is not a JSON object.
- Top-level fields of the wrong type are converted or dropped with a warning instead of crashing; `video` and `mp4` accept only `true` or `false`. `convert` names the input fields it does not draw. `transforms`, `postfx` and `mask` accept the documented `"name:key=value"` strings in JSON.
- Mask parameters work as documented (`radial:center_x=0.5,radius=0.3`); before, only names with a `mask_` prefix had any effect. Unknown transform and mask parameters are reported as errors.
- The `brutal` style no longer fails on some seeds because of a gradient name that did not exist.
- Sizes under 160 px no longer crash on some seeds, clips too short for one frame render a single frame, and zero or fractional effect, transform and post-FX parameters no longer raise.
- The `.json` saved next to an image replays exactly that image: it records the drawn timestamp and the VIZ version, and each variant resolves its style from its own seed.
- Runs that finish in the same second get `-2`, `-3` suffixes instead of overwriting each other.
- `color_scheme` works again: a named scheme colors every effect and the background fill. It had no effect since 0.8.0. `default` is accepted and means the per-seed palette, and a custom `palette` now reaches `cppn` too.
- `mask` alone turns on masked composition, a masked `composition` gets a mask that matches it, and parameters left out of `mask` use the documented defaults. `sdf` masks now read their shape and size.
- `variant` replaces the variant the grammar picked, `params` win over both, and a forced `effect` no longer inherits the parameters of the effect it replaced. Without `effect`, `variant` and `params` pick an effect that has them. `cppn` variants and parameters work.
- The overlay effect uses its own parameters instead of those of the main effect.
- `cppn` can be picked automatically by the CLI again. An import cycle had dropped it from the effect list.
- `sdf_shapes` draws shapes. A NaN had turned the whole effect into one flat value. Its `ring` and `cross` shapes work too.
- `amplitude` changes the `wave` effect.
- An unknown `emotion` or `style` is an error instead of being replaced or skipped, and `vad` wins over `emotion`, also when one is on the command line and the other in the JSON.
- Emotion is inferred from `headline` and `body` together. The word list covers every emotion name except `neutral`, more English and Chinese words, word endings, and negation ("no panic", "不开心", "不是很开心").
- Command-line values win over the JSON even when they equal the default. `blend_mode`, `overlay_mix` and an overlay given as a plain name work in JSON.
- `vocabulary` and an explicit `timestamp` work without any other text. `vocabulary.decoration_chars` picks a decoration style that draws them.
- An empty `transforms` or `postfx` list means none.
- Overriding only `layout` or `decoration` leaves the faces' moods, the particles and the rest of the picture as the seed chose them.
- The first GIF frame equals the PNG of the same seed. Switches, counts, and explicit `params` and `mask` values no longer drift during a clip.
- `convert` gives brighter characters for brighter input on dark backgrounds. The ramp was reversed. The `bull`, `bear` and `money` sets no longer contain emoji that the font cannot draw, and overlay text shows Chinese and currency signs.
- A line break or control character in a text field becomes a space instead of an empty box.
- Text, faces and decorations are all drawn with the bundled font, so Chinese, currency signs and box-drawing characters no longer turn into empty boxes. Long headlines wrap and then shrink, content no longer overlaps or runs off the canvas, and `warnings` says so when there is too much of it. Your text is drawn after the blur and contrast filters with a contrast of at least 4.5 against its outline.
- Faces are centred on their position and stay whole on the canvas, also while they float and breathe. Small faces no longer cover the central one. Breathing is smooth instead of jumping between whole sizes.
- Sizes scale with the canvas: a 540 px preview has the layout and the blur of the 1080 px image, and portrait and landscape canvases are filled. The force-directed layout no longer pushes everything into the corners.
- Warm colors from orange to red no longer run backwards through the whole color wheel, and the `heat` scheme has no jump. A custom `palette` colors faces and text too. `color_cycle` starts from the color of the sprite.
- Backgrounds that came out almost black are lifted until their pattern shows. Quiet emotions are still dark.
- Character gradients are ordered by how much ink each character has in the bundled font, so higher values are always brighter.
- `flame`, `sand_game`, `slime_dish` and `game_of_life` fill the image from the first frame. They used to start from nothing, so still images were empty. Together with `dyna` they now run at the same speed at any frame rate.
- `plasma` shows waves instead of a flat gradient, `dyna` shows more than a fraction of a wave, and `donut` is solid at any size and shape. Sand drains at the bottom, so `sand_game` clips keep moving instead of filling up. `donut`, `wireframe_cube` and `sdf_shapes` keep their proportions on non-square canvases.
- MP4 files have every frame, the right duration and full color. They used to be made from a temporary GIF, which dropped frames and cut colors to 256: a 3 s clip at 15 fps came out as 2.73 s with 41 of 45 frames. A missing or failing FFmpeg is now reported in `warnings`, and never stops the GIF.
- GIFs play at the requested speed. Delays were rounded down, so 15 fps ran at 16.7 and 60 fps at 100. Above 50 fps, which browsers cannot play, a GIF skips frames and says so in `warnings`.
- `convert` turns phone photos upright and fits the caption, metrics and timestamp to the width of the image; `warnings` names what had to be cut or left out.
- The docs and the skill list the real effect parameters, defaults, mask names and emotion values. The options they described but that never existed (`filter`, `--filter-mode`) are gone.

### Added

- `--input FILE` reads the input JSON from a file, and `--input -` waits for stdin without a time limit.
- `warnings` names every input that was ignored: unknown fields, parameters the effect does not read, options that contradict each other, metrics after the fourth, and text without any emotion word.
- The `generate` output has `vad`, the emotion vector that was used.
- `capabilities` lists the parameters of every effect with their defaults (`effect_params`) and allowed values (`effect_param_choices`). Wrong values, unknown post-FX and mask parameters, and `name:value` parts without a `=` are errors.
- `mp4` as an input field. It implies `video`.
- `FlexiblePipeline.iter_video()` yields frames one by one, and `Mp4Writer` encodes them as they come. The CLI uses both, so frames are no longer all held in full color. The GIF writer still keeps a little over 1 MB per 1080x1080 frame until the end.

### Changed

- Rendering takes about half the time.
- `FlexiblePipeline.last_frames` is gone; `generate_video()` returns the frames.
- Old seeds render differently: effects can now be `cppn`, emotion text gives other vectors, overlays, masks and `sdf_shapes` draw what they were meant to, and colors, layouts, text and the effects named above have changed.
- License metadata now covers the bundled font and ported code: `MIT AND OFL-1.1 AND Apache-2.0`, with `THIRD_PARTY_NOTICES.md` and the licence texts in the package. VIZ's own code stays MIT.
- The version is stored only in `viz_version.py`. The `VERSION` file is gone.
- Releases check the tag against the version, run the full test suite, build once, and publish the same files to PyPI and GitHub with the changelog entry as release notes.
- CI also runs on macOS and Windows and tests MP4 output. Actions are pinned to commit SHAs and Dependabot proposes updates monthly.
- Develop and release with uv 0.14.0.
- README images and links use full URLs, so they also work on PyPI.
- Option names, parameters, defaults and ranges are written down once, in `skills/viz-ascii-art/references/`, and tests compare every table with the code. The guides in `docs/` had their own copies that no longer agreed; they now explain how things work and link there.
- Adopt Python 3.15 as the minimum supported version, with CPython 3.15.2 as the development and CI baseline and Pillow 13 as the runtime dependency baseline.
- Record runtime, test and build dependencies in `uv.lock`; use the same locked environment for local development, CI and release builds.
- Run CLI subprocess tests with the test interpreter and verify the built wheel outside the source checkout, including its bundled font and PNG rendering.

### Removed

- Python code that nothing used: `lib/effects.py`, `lib/glow.py`, `lib/ascii_texture.py`, `lib/vocabulary.py`, the drawing half of `lib/kaomoji.py`, the mood palettes and lookup helpers in `lib/box_chars.py` (use the `CHARSETS` and `GRADIENTS` dicts), the format converters in `lib/kaomoji_data.py`, `interpolate_cppns`, `layers.render_to_image`, `layouts.get_preset_layout`, `ModulatedParams.sample_static`, and the `SceneSpec` fields `layout_params`, `kaomoji_mood` and `content_body`. The CLI is not affected.
- The second copy of the font in `assets/fonts/` (4.9 MB). The package always used the one in `lib/assets/`.

## 0.8.0 - 2026-04-10

Every seed now produces its own visual configuration. Seeds from 0.7.0 render differently.

### Added

- Procedural palettes: each seed gets its own 16-color palette, and all effects take their colors from it.
- 8 style presets as a middle layer between emotion-only input and Director Mode: `geometric`, `organic`, `retro`, `psychedelic`, `minimal`, `brutal`, `ethereal`, `glitch`.
- 8 more named emotions, 34 in total, with wider visual parameter ranges.

### Changed

- The grammar picks effects, gradients, layouts, decorations, post-FX, transforms and composition modes almost uniformly at random. Emotion shifts the odds by at most 20% instead of deciding the choice.
- The brightness floor depends on the emotion (0.08-0.40), the final filter is one of sharpen, blur, detail or none, and contrast ranges from 0.7 to 1.8.

## 0.7.0 - 2026-04-10

### Breaking Changes

- All error paths now exit with code 1 (previously exited 0 with JSON `status: error`). Callers that only check `status` field are unaffected; callers that relied on exit code 0 will now correctly see failures.
- Malformed stdin JSON is now a fatal error (exit 1). Previously the CLI silently continued with empty input.
- `output_schema` in `capabilities` is now per-command (`generate` / `convert`), no longer a flat dict.
- Removed dead `meta` field from `make_content()` content dict.

### Added

- `--color-scheme` CLI argument for `generate` (previously only available via stdin JSON).
- `sdf_masked` composition mode exposed in CLI `--composition` choices and `capabilities` output (was already supported by the grammar engine at ~12% probability).
- Sanitization warnings: when inputs are clamped (duration, fps, width, height) or truncated (headline, title, body, metrics), the `generate` output JSON includes a `warnings` list describing what changed.
- `_VALID_COMPOSITION_MODES` module-level constant; capabilities now derives layouts, decorations, blend modes, and composition modes dynamically from `_VALID_*` constants instead of hardcoded lists.
- Strict `--palette` validation: non-numeric values and fewer than 2 triplets produce structured errors instead of crashes.
- `_parse_compound_arg` rejects empty strings and missing type names with `ValueError`.

### Changed

- Skill `SKILL.md` slimmed from 241 to 90 lines as a minimal agent protocol. Detailed content moved to `references/VISUAL_OPTIONS.md` (new) and existing reference files. Agent loads references on demand instead of all at once.

### Documentation

- All docs (usage, ai-integration, AGENTS, README, skill references) aligned with new error/warning semantics, `sdf_masked`, `--color-scheme`, and per-command `output_schema`.
- Fixed missing `--output-dir` in `docs/usage.md` convert examples and `README.md` Director Mode example.

### Testing

- 36 new tests: exit codes for all error paths, malformed stdin JSON, bad VAD (3 variants), bad palette (3 variants), sanitization warnings, `--color-scheme` CLI, `sdf_masked` composition (unit + CLI + capabilities), `_parse_compound_arg` edge cases, `meta` field removal, `_warnings` coverage for all clamp/truncation scenarios.

## 0.6.5 - 2026-03-17

### Documentation

- Added a top-level `CHANGELOG.md`.
- Added release notes links to the README install section.
- Added `Releases` and `Changelog` project URLs for PyPI metadata.

## 0.6.4 - 2026-03-17

### Changed

- `viz generate` and `viz convert` now require an explicit `--output-dir`.
- The CLI no longer falls back to `./media`, preventing ambiguous output locations after install.

### Documentation

- Updated README examples to use explicit output directories.
- Updated `docs/usage.md` and `docs/ai-integration.md` for the new CLI requirement.
- Updated the bundled `viz-ascii-art` skill and references to use `--output-dir`.

### Testing

- Added CLI coverage for missing `--output-dir` failure cases.
