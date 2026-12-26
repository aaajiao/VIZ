# VIZ Effects Reference

Detailed documentation for all 17 procedural background effects.

## Effect Selection

VIZ picks an effect at random per seed. Override it with the `effect` field:

```json
{"emotion": "joy", "effect": "plasma"}
```

`params` go to that effect and win over `variant` values. A name the effect does not read is ignored with a warning. Without `effect`, VIZ picks one that reads the given params. `viz capabilities` lists all names and defaults under `effect_params`.

Ranges cover what VIZ picks on its own. They are a guide, not a limit, except that `mod_xor.layers` and `wobbly.iterations` stop at 3, and `flame.intensity` above 3 looks the same as 3.

A parameter you leave out is usually picked per seed, not set to its default. `Default` is a neutral value: pass it yourself when you need it. For a fully fixed effect, pass every parameter in its table.

Some patterns are measured in cells of about 6.75 px, so a smaller image shows fewer and larger details, not the same picture: `wave`, `wobbly`, `mod_xor`, `ten_print`, `game_of_life`, the grains of `sand_game`, the tongues of `flame`, the sensors of `slime_dish`, the `noise` mask, the outlines of `edge_detect`, `scanlines` and `pixelate`. Check these at the final size.

## Effects

### plasma

**Animated sine wave interference patterns (4-layer)**

Best for: High-energy emotions (euphoria, excitement, joy)

```json
{"effect": "plasma", "params": {"frequency": 0.08, "speed": 1.0}}
```

| Param | Default | Range | Description |
|-------|---------|-------|-------------|
| frequency | 0.05 | 0.005-0.35 | Wave density |
| speed | 1.0 | 0.1-7.0 | Animation speed |
| color_phase | 0.0 | 0.0-1.0 | Color offset (0 and 1 are the same) |
| self_warp | 0.0 | 0.0-1.0 | Output-feedback coordinate warp |
| noise_injection | 0.0 | 0.0-1.0 | Random coordinate offset |

---

### flame

**Doom-style fire propagation with heat decay**

Best for: Panic, anger, intense negative emotions

```json
{"effect": "flame", "params": {"intensity": 1.5}}
```

| Param | Default | Range | Description |
|-------|---------|-------|-------------|
| intensity | 1.0 | 0.3-3.0 | Fire intensity and height: 1.0 fills about half the image, 3.0 about 80% |

---

### wave

**Multi-frequency sine stacking**

Best for: Flowing, calm, meditative moods

```json
{"effect": "wave", "params": {"wave_count": 4, "amplitude": 1.5}}
```

| Param | Default | Range | Description |
|-------|---------|-------|-------------|
| wave_count | 5 | 1-10 | Number of stacked waves |
| frequency | 0.1 | 0.005-0.35 | Base frequency in radians per cell: 0.1 is about 2.5 waves over 1080 px |
| amplitude | 1.0 | 0.5-3.0 | Wave height; larger means more contrast |
| speed | 1.0 | 0.1-7.0 | Animation speed |
| self_warp | 0.0 | 0.0-1.0 | Wave-feedback coordinate warp |
| noise_injection | 0.0 | 0.0-1.0 | Random coordinate offset |

---

### moire

**Radial wave multiplication patterns**

Best for: Mysterious, psychedelic, awe-inspiring

```json
{"effect": "moire", "params": {"freq_a": 8, "freq_b": 13}}
```

| Param | Default | Range | Description |
|-------|---------|-------|-------------|
| freq_a | 8.0 | 1-20 | Rays in field A |
| freq_b | 13.0 | 1-20 | Rays in field B |
| speed_a | 0.5 | -5-5 | Rotation speed of field A |
| speed_b | -0.3 | -5-5 | Rotation speed of field B |
| offset_a | 0.0 | -0.5-0.5 | Horizontal shift of field A's center, as a share of the width. No effect when `multi_center` is above 1 |
| offset_b | 0.0 | -0.5-0.5 | Horizontal shift of field B's center, as a share of the width |
| distortion | 0.0 | 0.0-1.0 | Polar noise distortion |
| multi_center | 1 | 1-4 | Number of interference centers |

---

### sdf_shapes

**Smooth distance field geometry (circles, boxes, rings, crosses)**

Best for: Structural, modern, clean aesthetics

```json
{"effect": "sdf_shapes", "params": {"shape_count": 5, "smoothness": 0.1}}
```

| Param | Default | Range | Description |
|-------|---------|-------|-------------|
| shape_count | 5 | 1-20 | Number of shapes |
| shape_type | "circle" | circle/box/ring/cross | Shape |
| radius_min | 0.05 | 0.02-0.1 | Smallest radius |
| radius_max | 0.15 | 0.1-0.3 | Largest radius |
| smoothness | 0.1 | 0.01-0.5 | How softly shapes merge |
| animate | true | bool | Move the shapes over time |
| speed | 1.0 | 0.1-7.0 | Animation speed |

---

### noise_field

**Perlin-like value noise with FBM (Fractional Brownian Motion)**

Best for: Organic, natural, calm moods

```json
{"effect": "noise_field", "params": {"octaves": 4, "gain": 0.5}}
```

| Param | Default | Range | Description |
|-------|---------|-------|-------------|
| octaves | 4 | 1-8 | FBM octave layers |
| scale | 0.05 | 0.005-0.35 | Size of the noise blobs, as a share of the image height: smaller is finer |
| lacunarity | 2.0 | 1.5-3.0 | Frequency step per octave |
| gain | 0.5 | 0.3-0.8 | Amplitude decay per octave |
| animate | true | bool | Move over time |
| speed | 0.5 | 0.1-7.0 | Animation speed |
| turbulence | false | bool | Sharp, smoke-like ridges. Needs `octaves` of 2 or more |

---

### cppn

**CPPN (Compositional Pattern-Producing Network) neural patterns**

Best for: Unique, seed-dependent artistic patterns. Every seed produces completely different output.

```json
{"effect": "cppn", "params": {"num_hidden": 4, "use_radial": true}}
```

| Param | Default | Range | Description |
|-------|---------|-------|-------------|
| num_hidden | 3 | 2-5 | Hidden layers |
| layer_size | 8 | 4-16 | Neurons per layer; larger is slower |
| use_radial | true | bool | Feed the distance from the center |
| use_time | true | bool | Feed the time, so videos change |
| color_mode | "hsv" | hsv/rgb | Colors when no `color_scheme` or `palette` is set |
| seed | image seed | int | Network seed; fix it to keep one pattern. Left out, it is a number derived from the image seed, not the image seed itself |

---

### ten_print

**Classic Commodore 64 maze pattern with animated diagonal lines**

Best for: Retro, nostalgic, chaotic/playful moods

```json
{"effect": "ten_print", "params": {"cell_size": 6, "probability": 0.5}}
```

| Param | Default | Range | Description |
|-------|---------|-------|-------------|
| cell_size | 6 | 4-12 | Grid cell size |
| probability | 0.5 | 0.3-0.8 | Probability of \ vs / |
| speed | 1.0 | 0.1-7.0 | Animation speed |

---

### game_of_life

**Conway's Game of Life cellular automaton with cell age tracking**

Best for: Organic complexity, contemplative moods

```json
{"effect": "game_of_life", "params": {"density": 0.4, "speed": 5.0}}
```

| Param | Default | Range | Description |
|-------|---------|-------|-------------|
| density | 0.4 | 0.1-0.8 | Initial fill ratio |
| speed | 5.0 | 1.0-20.0 | Generations per second |
| wrap | true | bool | Toroidal (wrapping) topology |

---

### donut

**Rotating 3D torus with z-buffer and per-pixel lighting (donut.c)**

It turns only in a GIF or MP4. A PNG always shows the starting pose, edge-on, where the hole cannot be seen.

Best for: Futuristic, technical aesthetics

```json
{"effect": "donut", "params": {"R1": 1.0, "R2": 2.0, "rotation_speed": 1.0}}
```

| Param | Default | Range | Description |
|-------|---------|-------|-------------|
| R1 | 1.0 | 0.1-3.0 | Minor radius (cross-section) |
| R2 | 2.0 | 0.05-5.0 | Major radius (ring distance) |
| rotation_speed | 1.0 | 0.1-7.0 | Rotation speed |
| light_x | 0.0 | -1-1 | Light direction X |
| light_y | 1.0 | -1-1 | Light direction Y |
| light_z | -1.0 | -1-1 | Light direction Z |
| surface_noise | 0.0 | 0.0-1.0 | Surface noise deformation |
| asymmetry_x | 1.0 | 0.3-2.0 | X-axis non-uniform scaling |
| asymmetry_y | 1.0 | 0.3-2.0 | Y-axis non-uniform scaling |
| twist | 0.0 | 0.0-2.0 | Cross-section twist |
| count | 1 | 1-3 | Number of tori |
| ring_offset | 0.3 | 0.1-0.5 | Multi-torus orbit offset |

---

### mod_xor

**Fractal patterns via bitwise XOR/AND/OR with modular arithmetic**

Best for: Mathematical, abstract, high-energy visuals

```json
{"effect": "mod_xor", "params": {"modulus": 16, "operation": "xor"}}
```

| Param | Default | Range | Description |
|-------|---------|-------|-------------|
| modulus | 16 | 2-64 | Base modulus value |
| operation | "xor" | xor/and/or | Bitwise operation |
| layers | 1 | 1-3 | Number of stacked layers |
| speed | 0.5 | 0.1-7.0 | Animation speed |
| zoom | 1.0 | 0.5-3.0 | Coordinate zoom |
| distortion | 0.0 | 0.0-1.0 | Coordinate noise distortion |

---

### wireframe_cube

**3D rotating wireframe cube via SDF edge rendering with perspective**

It turns only in a GIF or MP4. A PNG always shows the starting pose, face-on: two nested squares, with displaced corners if `vertex_noise` is above 0. At the default `scale` and `edge_thickness` the two merge into one thick frame; `scale` 0.6 with `edge_thickness` 0.01 keeps them apart.

Best for: Geometric, tech aesthetics, structured moods

```json
{"effect": "wireframe_cube", "params": {"scale": 0.3, "edge_thickness": 0.015}}
```

| Param | Default | Range | Description |
|-------|---------|-------|-------------|
| rotation_speed_x | 0.7 | 0.0-3.0 | X-axis rotation speed |
| rotation_speed_y | 1.0 | 0.0-3.0 | Y-axis rotation speed |
| rotation_speed_z | 0.3 | 0.0-3.0 | Z-axis rotation speed |
| scale | 0.3 | 0.1-0.8 | Cube scale factor |
| edge_thickness | 0.015 | 0.005-0.05 | Edge line thickness |
| vertex_noise | 0.0 | 0.0-1.0 | Vertex displacement noise |
| morph | 0.0 | 0.0-1.0 | Shape morphing factor |

---

### chroma_spiral

**Polar spiral made of three overlapping, shifted copies**

Best for: Psychedelic, hypnotic, colorful aesthetics

```json
{"effect": "chroma_spiral", "params": {"arms": 3, "chroma_offset": 0.1}}
```

| Param | Default | Range | Description |
|-------|---------|-------|-------------|
| arms | 3 | 1-8 | Number of spiral arms |
| tightness | 0.5 | 0.1-2.0 | Spiral compression |
| speed | 1.0 | 0.1-7.0 | Animation speed |
| chroma_offset | 0.1 | 0.0-0.3 | Distance between the three copies. 0 gives one sharp spiral. The copies line up again about every 0.1 / `tightness`, so larger is not always blurrier: at `tightness` 0.5, 0.07 blurs the arms and 0.2 is nearly sharp again. Colors come from the palette, so there are no RGB fringes |
| distortion | 0.0 | 0.0-1.0 | Polar noise distortion |
| multi_center | 1 | 1-4 | Number of spiral centers |

---

### wobbly

**Domain warping via iterative noise displacement for fluid distortion**

Best for: Dreamy, soft, organic visuals

```json
{"effect": "wobbly", "params": {"warp_amount": 0.4, "iterations": 2}}
```

| Param | Default | Range | Description |
|-------|---------|-------|-------------|
| warp_amount | 0.4 | 0.1-1.0 | Displacement magnitude |
| warp_freq | 0.03 | 0.01-0.15 | Base warping frequency |
| iterations | 2 | 1-3 | Warp iterations |
| speed | 0.5 | 0.1-7.0 | Animation speed |

---

### sand_game

**Falling sand particle simulation with gravity and sliding**

Best for: Meditative, calm, passive observation

```json
{"effect": "sand_game", "params": {"spawn_rate": 0.3, "particle_types": 2}}
```

| Param | Default | Range | Description |
|-------|---------|-------|-------------|
| spawn_rate | 0.3 | 0.05-0.8 | Particle spawn probability and height of the dunes |
| gravity_speed | 2 | 1-5 | How fast the sand falls (updates per 1/15 s) |
| particle_types | 2 | 1-3 | Distinct color types |

---

### slime_dish

**Physarum slime mold agent simulation with chemotaxis trails**

Best for: Biological, organic, contemplative moods

```json
{"effect": "slime_dish", "params": {"agent_count": 2000, "decay_rate": 0.95}}
```

| Param | Default | Range | Description |
|-------|---------|-------|-------------|
| agent_count | 2000 | 500-5000 | Number of agents at 1080×1080; other sizes scale by area |
| sensor_distance | 9 | 3-15 | Agent sensing range |
| sensor_angle | 0.4 | 0.2-1.0 | Sensor cone angle (rad) |
| decay_rate | 0.95 | 0.9-0.99 | Trail decay per step |
| speed | 3 | 1-5 | Simulation steps per 1/15 s |

---

### dyna

**Dynamic moving attractors generating sine wave interference**

Best for: Energetic, excited, joyful moods

```json
{"effect": "dyna", "params": {"attractor_count": 4, "frequency": 0.5}}
```

| Param | Default | Range | Description |
|-------|---------|-------|-------------|
| attractor_count | 4 | 1-8 | Moving wave sources |
| frequency | 0.5 | 0.05-2.0 | Wave frequency (1.0 = six waves across the short side) |
| speed | 1.0 | 0.1-7.0 | Attractor movement speed (1.0 = at most a tenth of the short side per second) |
| bounce | true | bool | Bounce vs. wrap at edges |

---

## Effect Overlay

Combine two effects using overlay:

```json
{
  "effect": "noise_field",
  "overlay": {
    "effect": "wave",
    "blend": "SCREEN",
    "mix": 0.3
  }
}
```

`params` apply to `effect` only. The overlay's parameters are picked per seed and cannot be set.

With `effect` alone, the seed decides how the two are combined, and about half of the images use a mask. Give `blend` or `mix` to blend them everywhere, or `mask` to give each its own region (see [COMPOSITION.md](COMPOSITION.md)).

**Blend modes**:
- `ADD` — Additive blending (brightens)
- `SCREEN` — Screen blend (soft brightening)
- `OVERLAY` — Contrast enhancement
- `MULTIPLY` — Darkening blend

---

## Color Schemes

By default every seed gets its own 16-color palette, shifted by the emotion, and a second one for the background fill. `cppn` uses the colors its network computes.

`color_scheme` replaces all of them with a named scheme (`heat` / `rainbow` / `cool` / `matrix` / `plasma` / `ocean` / `fire`), and `palette` with your own colors. `palette` wins when both are given. See [VISUAL_OPTIONS.md](VISUAL_OPTIONS.md) for what each scheme looks like.
