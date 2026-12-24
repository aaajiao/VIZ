# VIZ Composition System Reference

Transforms, PostFX, masks, and variants are **auto-selected by grammar** by default. You can also **precisely control** them via Director Mode fields: `transforms`, `postfx`, `composition`, `mask`, `variant`. Use `params` to tune the effect itself.

All Director Mode fields work via both stdin JSON and CLI args:

| JSON field | CLI arg | Description |
|-----------|---------|-------------|
| `transforms` | `--transforms` | Domain transform chain |
| `postfx` | `--postfx` | Post-processing chain |
| `composition` | `--composition` | Composition mode |
| `mask` | `--mask` | Spatial mask type + params |
| `variant` | `--variant` | Named structural variant |
| `color_scheme` | `--color-scheme` | Color scheme override |
| `params` | *(stdin only)* | Effect-specific tuning |

An empty list for `transforms` or `postfx` means none. Unknown names are errors, and input that cannot take effect is listed in `warnings`.

## Deformation Params

`params` tunes the main effect. These parameters bend its shape: `surface_noise`, `twist`, `asymmetry_x`, `asymmetry_y`, `count`, `ring_offset` (donut), `vertex_noise`, `morph` (wireframe_cube), `self_warp`, `noise_injection` (plasma, wave), `distortion` (moire, chroma_spiral, mod_xor), `multi_center` (moire, chroma_spiral). Defaults and ranges are in [EFFECTS.md](EFFECTS.md).

```json
{"effect": "donut", "params": {"surface_noise": 0.5, "twist": 1.2, "count": 2}}
```

## Domain Transforms (9, auto-selected)

Grammar selects 0-3 transforms per render. They apply in list order. Give each as `kaleidoscope:segments=6` or `{"type": "kaleidoscope", "segments": 6}`. Parameters are shown with their default; the range in parentheses is what the grammar picks from.

| Transform | Params | Description |
|-----------|--------|-------------|
| `mirror_x` | — | Horizontal mirror |
| `mirror_y` | — | Vertical mirror |
| `mirror_quad` | — | Four-fold symmetry |
| `kaleidoscope` | `segments=6` (3-12), `cx=0.5`, `cy=0.5` | N-fold rotational symmetry |
| `tile` | `cols=2` (2-4), `rows=2` (2-4) | Repeat/tile |
| `rotate` | `angle=0.0` (-1.0-1.0), `cx=0.5`, `cy=0.5` | Rotation in radians |
| `zoom` | `factor=2.0` (1.1-4.0), `cx=0.5`, `cy=0.5` | Zoom in |
| `spiral_warp` | `twist=1.0` (0.2-2.0), `cx=0.5`, `cy=0.5` | Spiral domain warp |
| `polar_remap` | `cx=0.5`, `cy=0.5` | Cartesian to polar |

### Animated params

In a GIF or video, any transform parameter can be an object instead of a number. A still image uses `base`.

```json
{"emotion": "joy", "video": true, "transforms": [{"type": "rotate", "angle": {"base": 0.0, "speed": 0.5, "mode": "linear"}}]}
```

| Mode | Value at time `t` | Use |
|------|-------------------|-----|
| `linear` | `base + t * speed` | Steady rotation |
| `oscillate` (default) | `base + amp * sin(t * speed * TAU)` | Breathing |
| `ping_pong` | `base + amp * triangle(t * speed)`, triangle runs 0 → 1 → 0 | Back and forth |

`amp` defaults to 1.0.

## PostFX Chain (7, auto-selected)

Applied to the cell buffer after rendering, in list order. Grammar selects 0-3. The parameters in the last column animate the effect in a GIF or video; 0 is still.

| PostFX | Params | Description | Animation params |
|--------|--------|-------------|------------------|
| `vignette` | `strength=0.5` (0.2-0.8) | Darken edges | `pulse_speed=0.0` (0.3-1.0), `pulse_amp=0.0` (0.1-0.25) |
| `scanlines` | `spacing=4` (3-6), `darkness=0.3` (0.15-0.45) | Horizontal lines | `scroll_speed=0.0` (0.5-2.5) |
| `threshold` | `threshold=0.5` (0.25-0.75) | Binary contrast | — |
| `edge_detect` | — | Sobel edge outlines | — |
| `invert` | — | Invert colors + density | — |
| `color_shift` | `hue_shift=0.1` (0.05-0.3) | Hue rotation | `drift_speed=0.0` (0.02-0.2) |
| `pixelate` | `block_size=4` (3-6) | Lower resolution blocks | `pulse_speed=0.0` (0.3-0.8), `pulse_amp=0.0` (1.0-2.0) |

After the upscale VIZ also applies one `sharpen` / `blur` / `detail` / `none` filter and a contrast change, both picked per seed. No input field controls them.

## Spatial Masks (6, auto-selected)

Control how two effects blend across different regions. `mask` alone is enough: it switches to masked composition. Give it as `"radial:radius=0.3"` or `{"type": "radial", "radius": 0.3}`; parameters left out use the defaults below. `softness` is the width of the blended edge. `anim_speed` moves the boundary in a GIF or video (grammar uses up to 2.0).

| Mask | Description | Params | Animation |
|------|-------------|--------|-----------|
| `horizontal_split` | Top vs bottom | `split=0.5`, `softness=0.1`, `anim_speed=0.0` | Split oscillates |
| `vertical_split` | Left vs right | `split=0.5`, `softness=0.1`, `anim_speed=0.0` | Split oscillates |
| `diagonal` | Diagonal split with angle | `split=0.5`, `angle=0.0`, `softness=0.15`, `anim_speed=0.0` | Angle rotates |
| `radial` | Center vs edges gradient | `center_x=0.5`, `center_y=0.5`, `radius=0.5`, `invert=false`, `softness=0.15`, `anim_speed=0.0` | Radius pulses |
| `noise` | Organic blobs via fractal noise | `noise_scale=0.05`, `noise_octaves=3`, `threshold=0.5`, `seed_offset=777`, `softness=0.15`, `anim_speed=0.0` | Pattern drifts |
| `sdf` | Geometric shape, `sdf_shape` is circle/box/ring | `sdf_shape=circle`, `sdf_size=0.3`, `sdf_thickness=0.05`, `center_x=0.5`, `center_y=0.5`, `invert=false`, `softness=0.05`, `anim_speed=0.0` | Size pulses |

## Structural Variants (86 named, auto-selected)

Grammar picks a named variant per effect and samples params from its ranges. With `variant` but no `effect`, VIZ picks an effect that has it.

| Effect | Variants |
|--------|----------|
| donut (6) | classic, alien, thin_ring, fat_blob, multi, twisted |
| wireframe_cube (4) | classic, irregular, morphing, deformed |
| plasma (5) | classic, warped, noisy, turbulent, slow_morph |
| wave (4) | classic, warped, chaotic, minimal |
| moire (4) | classic, distorted, multi_center, dense |
| chroma_spiral (5) | classic, warped, multi, tight, loose |
| mod_xor (4) | classic, distorted, fine, layered |
| flame (4) | classic, intense, faint, turbulent |
| noise_field (6) | classic, dense, coarse, turbulent, smooth_flow, sharp |
| ten_print (5) | classic, compact, spacious, biased, dynamic |
| wobbly (5) | classic, gentle, violent, fine_ripple, coarse_warp |
| sdf_shapes (6) | classic, single, swarm, boxes, sharp, fuzzy |
| game_of_life (5) | classic, sparse, dense, fast_evolution, bounded |
| sand_game (5) | classic, rain, drizzle, avalanche, rainbow |
| slime_dish (6) | classic, sparse, dense, explorer, focused, persistent |
| dyna (6) | classic, single, many, long_waves, short_ripples, chaotic |
| cppn (6) | classic, delicate, intricate, radiant, chaotic, linear |

## Composition Modes (5, auto-selected or via `composition` field)

| Mode | Description |
|------|-------------|
| `blend` | Mix the two effects' colors everywhere. The only mode that uses the blend mode and `mix` |
| `masked_split` | Split the image with a `horizontal_split`, `vertical_split` or `diagonal` mask |
| `radial_masked` | Center vs edges with the `radial` mask |
| `noise_masked` | Organic regions with the `noise` mask |
| `sdf_masked` | A circle, box or ring with the `sdf` mask |

A masked mode without `mask` gets a matching mask with random parameters.

## Background Fill (automatic)

After the main render, a second pass draws a dim texture behind the characters. It picks its own effect, variant, transforms, PostFX and mask per seed, and follows `color_scheme` / `palette`. No input field controls it.

## Director Mode (precise control)

**Delegate mode** (default): omit composition fields — grammar auto-selects optimal transforms, PostFX, masks, and variants from emotion+energy.

**Director mode**: specify any subset of fields — each specified field overrides grammar; unspecified fields are still auto-selected.

### Examples

**Single override** — force a variant, let grammar handle everything else:
```json
{"effect": "donut", "variant": "alien"}
```

**Transform + PostFX** — kaleidoscope symmetry with vignette and hue rotation:
```json
{
  "emotion": "awe",
  "effect": "chroma_spiral",
  "transforms": [{"type": "kaleidoscope", "segments": 8}],
  "postfx": [{"type": "vignette", "strength": 0.5}, {"type": "color_shift", "hue_shift": 0.15}]
}
```

**Full Director** — all composition dimensions specified:
```json
{
  "emotion": "euphoria",
  "effect": "plasma",
  "variant": "warped",
  "transforms": [{"type": "kaleidoscope", "segments": 6}],
  "postfx": [{"type": "vignette", "strength": 0.5}, {"type": "color_shift", "hue_shift": 0.1}],
  "composition": "radial_masked",
  "mask": "radial:center_x=0.5,radius=0.3",
  "seed": 100
}
```

### Common Combos

| Transforms | PostFX | Visual Character |
|------------|--------|------------------|
| `kaleidoscope` (6-8 segments) | `vignette` | Mandala, spiritual |
| `mirror_quad` | `scanlines` | Retro symmetry |
| `spiral_warp` | `color_shift` | Psychedelic swirl |
| `tile` (3x3) | `edge_detect` | Grid wireframe |
| `polar_remap` | `vignette` + `scanlines` | Tunnel / portal |

### CLI equivalent

```bash
viz generate --effect plasma --variant warped \
  --transforms kaleidoscope:segments=6 \
  --postfx vignette:strength=0.5 color_shift:hue_shift=0.1 \
  --composition radial_masked --mask radial:center_x=0.5,radius=0.3 \
  --output-dir ./runs/composition
```
