# VIZ Usage Examples

Complete examples for common use cases. Each JSON object is the input of one `viz generate` call; a block with several objects shows several calls.

## Diversity & Style Examples

### Same Emotion, Different Seeds -- All Unique
```json
{"emotion": "joy", "seed": 1}
{"emotion": "joy", "seed": 2}
{"emotion": "joy", "seed": 3}
```
Each produces completely different colors, effects, and composition.

### Style Presets
```json
{"emotion": "euphoria", "style": "geometric"}
{"emotion": "euphoria", "style": "psychedelic"}
{"emotion": "euphoria", "style": "ethereal"}
```

### Style + Director Mode Override
```json
{"emotion": "panic", "style": "glitch", "color_scheme": "fire"}
```
Style picks effects, transforms, post-FX and gradient; `color_scheme` replaces the per-seed palette.

---

## Market Visualizations

### Bull Market Celebration

```json
{
  "headline": "BTC BREAKS $100K",
  "emotion": "euphoria",
  "metrics": ["ETH: $5.2k", "SOL: $300", "Volume: $89B"],
  "effect": "plasma",
  "seed": 42
}
```

### Bear Market Warning

```json
{
  "headline": "MARKET CRASH -15%",
  "emotion": "panic",
  "metrics": ["BTC: -12%", "ETH: -18%", "Fear Index: 95"],
  "effect": "flame",
  "video": true,
  "duration": 5,
  "fps": 20
}
```

### Volatile Trading Day

```json
{
  "headline": "WILD SWINGS",
  "emotion": "volatile",
  "metrics": ["High: $98k", "Low: $82k", "Range: 16%"],
  "effect": "moire"
}
```

---

## Art & Creative

### Exhibition Announcement

```json
{
  "headline": "Venice Biennale 2026",
  "emotion": "awe",
  "metrics": ["Immersive digital installations", "Human-AI collaboration"],
  "effect": "cppn",
  "decoration": "minimal"
}
```

### Nostalgic Memory

```json
{
  "headline": "Summer Memories",
  "emotion": "nostalgia",
  "effect": "noise_field",
  "gradient": "organic"
}
```

### Love Letter

```json
{
  "emotion": "love",
  "title": "For You",
  "effect": "wave",
  "decoration": "scattered"
}
```

---

## News & Alerts

### Breaking News

```json
{
  "headline": "BREAKING: Major Policy Change",
  "emotion": "surprise",
  "metrics": ["Federal Reserve announces unexpected rate decision"],
  "effect": "plasma"
}
```

### Crisis Alert

```json
{
  "headline": "EMERGENCY ALERT",
  "emotion": "fear",
  "effect": "flame",
  "video": true
}
```

---

## Mood & Personal

### Morning Calm

```json
{
  "emotion": "calm",
  "title": "Sunday Morning",
  "effect": "noise_field",
  "gradient": "organic",
  "decoration": "minimal"
}
```

### Anxiety Journal

```json
{
  "emotion": "anxiety",
  "headline": "racing thoughts, can't focus",
  "effect": "moire",
  "video": true,
  "duration": 3
}
```

### Hope & Recovery

```json
{
  "emotion": "hope",
  "headline": "Things Will Get Better",
  "effect": "wave",
  "gradient": "smooth"
}
```

---

## New Effects Showcase

### Retro Maze (10 PRINT)

```json
{
  "headline": "RETRO COMPUTING",
  "emotion": "nostalgia",
  "effect": "ten_print",
  "params": {"cell_size": 8, "probability": 0.5}
}
```

### Game of Life

```json
{
  "headline": "EMERGENCE",
  "emotion": "awe",
  "effect": "game_of_life",
  "video": true,
  "duration": 5
}
```

### 3D Donut

```json
{
  "headline": "DIGITAL SCULPTURE",
  "emotion": "excitement",
  "effect": "donut",
  "video": true
}
```

### Fractal Math

```json
{
  "headline": "ALGORITHMIC BEAUTY",
  "emotion": "surprise",
  "effect": "mod_xor",
  "params": {"modulus": 32, "operation": "xor"}
}
```

### Wireframe Geometry

```json
{
  "headline": "TECH FORWARD",
  "emotion": "trust",
  "effect": "wireframe_cube",
  "video": true
}
```

### Psychedelic Spiral

```json
{
  "emotion": "euphoria",
  "effect": "chroma_spiral",
  "params": {"arms": 5, "chroma_offset": 0.2},
  "video": true
}
```

### Dreamy Fluid

```json
{
  "headline": "DRIFTING",
  "emotion": "serenity",
  "effect": "wobbly",
  "gradient": "organic"
}
```

### Falling Sand Meditation

```json
{
  "emotion": "calm",
  "effect": "sand_game",
  "video": true,
  "duration": 5,
  "fps": 15
}
```

### Slime Mold Network

```json
{
  "headline": "LIVING SYSTEMS",
  "emotion": "awe",
  "effect": "slime_dish",
  "video": true
}
```

### Dynamic Energy

```json
{
  "headline": "MOMENTUM",
  "emotion": "excitement",
  "effect": "dyna",
  "params": {"attractor_count": 6}
}
```

---

## Characters & Vocabulary

### Readable Characters

The background is drawn with characters you can read instead of flat blocks:

```json
{
  "emotion": "love",
  "char_size": 24,
  "gradient": "stars_density"
}
```

### Topic Words and Symbols

```json
{
  "emotion": "euphoria",
  "headline": "BTC $95K",
  "vocabulary": {
    "particles": "$€¥₿↑↓",
    "kaomoji_moods": ["euphoria", "excitement"],
    "ambient_words": {"positive": ["HODL", "MOON"]}
  }
}
```

---

## Composition & Deformation

### Alien Donut (deformation params)

```json
{
  "effect": "donut",
  "emotion": "awe",
  "params": {"surface_noise": 0.6, "twist": 1.5, "asymmetry_x": 1.5}
}
```

### Warped Plasma

```json
{
  "effect": "plasma",
  "emotion": "euphoria",
  "params": {"self_warp": 0.5, "noise_injection": 0.3}
}
```

### Multi-Center Moire

```json
{
  "effect": "moire",
  "emotion": "volatile",
  "params": {"distortion": 0.4, "multi_center": 3}
}
```

### Deformed Wireframe

```json
{
  "effect": "wireframe_cube",
  "emotion": "anxiety",
  "params": {"vertex_noise": 0.5, "morph": 0.6}
}
```

### Multi-Center Spiral

```json
{
  "effect": "chroma_spiral",
  "emotion": "excitement",
  "params": {"multi_center": 3, "distortion": 0.3, "arms": 5}
}
```

Transforms, PostFX, masks and variants are picked per seed when you leave them out.

---

## Advanced Techniques

### Custom VAD (Fine-tuned Emotion)

When predefined emotions don't match, specify exact VAD:

```json
{
  "vad": [0.3, 0.7, -0.2],
  "headline": "Excited but Uncertain"
}
```

VAD ranges: Valence (-1 to +1), Arousal (-1 to +1), Dominance (-1 to +1)

### Effect Overlay

Layer two effects together:

```json
{
  "emotion": "serenity",
  "effect": "noise_field",
  "overlay": {
    "effect": "wave",
    "blend": "SCREEN",
    "mix": 0.25
  }
}
```

### Animated Composition

Transforms, PostFX and masks can all move in a GIF or MP4:

```json
{
  "emotion": "euphoria",
  "video": true,
  "transforms": [{"type": "rotate", "angle": {"base": 0.0, "speed": 0.3, "mode": "linear"}}],
  "postfx": [{"type": "scanlines", "spacing": 4, "darkness": 0.3, "scroll_speed": 2.0}],
  "mask": {"type": "radial", "radius": 0.4, "anim_speed": 1.0}
}
```

### Custom Palette

```json
{
  "emotion": "joy",
  "palette": [[255, 0, 0], [255, 255, 0], [0, 255, 0]]
}
```

### Other Sizes

Portrait and landscape both work. A smaller preview renders faster, but some patterns show fewer details, see [EFFECTS.md](EFFECTS.md):

```json
{"emotion": "calm", "width": 540, "height": 540}
{"emotion": "euphoria", "width": 1080, "height": 1920}
```

### Multiple Variants

Generate 5 variations with different seeds:

```json
{
  "emotion": "joy",
  "headline": "Celebration",
  "variants": 5
}
```

Output: 5 PNG files with consecutive seeds, starting from `seed` or from a random one. Same emotion, different visuals.

### Reproducible Output

Lock the exact output with seed:

```json
{
  "emotion": "euphoria",
  "seed": 12345
}
```

Same version + same seed + same input = byte-identical output. Images with a headline, metrics or body also draw the current time unless you pass `timestamp`, so to reproduce one exactly, replay the `.json` saved next to it:

```bash
viz generate --input ./runs/out/viz_20260203_120000_s42.json --output-dir ./runs/replay
```

---

## CLI Alternative

Most JSON fields can also be passed via CLI args. `body` is `--text`; `params`, `timestamp` and `vocabulary` work in JSON only:

```bash
# A still image
viz generate \
  --emotion euphoria \
  --headline 'BTC BREAKS $100K' \
  --metrics 'ETH: $5.2k' 'SOL: $300' \
  --seed 42 \
  --output-dir ./runs/market </dev/null

# Animation
viz generate \
  --emotion panic \
  --video \
  --duration 5 \
  --fps 20 \
  --output-dir ./runs/panic </dev/null
```

Put text with a `$` in single quotes: inside double quotes the shell turns `$5.2k` into `.2k`. CLI args override stdin JSON values if both are given.

---

## Output Handling

### Parse stdout JSON

```python
import subprocess
import json

result = subprocess.run(
    ['viz', 'generate', '--output-dir', './runs/joy'],
    input='{"emotion": "joy"}',
    capture_output=True,
    text=True
)

if result.returncode != 0:
    error = json.loads(result.stdout)
    print(f"Error: {error['message']}")
    for e in error.get('errors', []):
        print(f"  {e}")
else:
    output = json.loads(result.stdout)
    image_path = output['results'][0]['path']
    print(f"Generated: {image_path}")
    if 'warnings' in output:
        for w in output['warnings']:
            print(f"  Warning: {w}")
```

### Batch Generation

```bash
for emotion in joy fear calm panic; do
  echo "{\"emotion\": \"$emotion\"}" | viz generate --output-dir "./runs/$emotion"
done
```
