# Flexible Output System（柔性输出系统）

打破刚性的一一对应映射，实现连续、可插值、可组合的视觉生成。

```
旧系统: text → 离散类别 → 固定效果 → 固定参数 → 单一输出
新系统: text → VAD向量 → 连续参数空间 → 文法组合 → 噪声调制 → 千变万化
```

## 模块概览

| 模块 | 文件 | 职责 |
|------|------|------|
| Emotion | `procedural/flexible/emotion.py` | 文本 → VAD 连续情感向量 |
| ColorSpace | `procedural/flexible/color_space.py` | 连续颜色空间（取代固定调色板） |
| Modulator | `procedural/flexible/modulator.py` | 噪声调制器（参数随时间漂移） |
| Grammar | `procedural/flexible/grammar.py` | 随机文法（组合爆炸式的场景规格） |
| Decorations | `procedural/flexible/decorations.py` | 装饰精灵（角、边、边框、网格、电路板） |
| CPPN | `procedural/flexible/cppn.py` | 神经网络图案生成 |
| Pipeline | `procedural/flexible/pipeline.py` | 编排所有模块的主管线 |

---

## 1. EmotionVector — VAD 情感空间

`procedural/flexible/emotion.py`

### VAD 三维模型

| 维度 | 范围 | 含义 |
|------|------|------|
| Valence (效价) | [-1, +1] | 消极 → 积极 |
| Arousal (唤醒度) | [-1, +1] | 平静 → 兴奋 |
| Dominance (支配感) | [-1, +1] | 被动 → 控制 |

### 预定义锚点（VAD_ANCHORS）

系统预定义 34 种情绪，名称和 VAD 值见 [EMOTIONS.md](../skills/viz-ascii-art/references/EMOTIONS.md)。

### text_to_emotion()

找出文本里的情绪词，把它们的 VAD 相加、除以词数的平方根，再用 tanh 压到 (-1, 1)。所以单个词的结果比词典里的值弱一些，同方向的词越多，情绪越强：

```python
ev = text_to_emotion("市场暴跌 恐慌蔓延")
# 内部: "暴跌" → (-0.8, +0.9, -0.5), "恐慌" → (-0.7, +0.9, -0.6)
# 结果: EmotionVector(-0.79, +0.85, -0.65)
```

- 词典（`_WORD_VAD`）包含除 `neutral` 以外的 33 个情绪名，以及常用的中英文情绪词和行情词。英文按整词匹配，也认 -s / -es / -ed / -ing 变化。
- 否定词会反转后面的情绪词：“不开心”、“没有恐慌”、“no crash”。只在同一个分句内有效。中文的否定词和情绪词之间可以有程度词（“不是很开心”），“特别开心”里的“别”不算否定。
- `find_emotion_words(text)` 返回匹配到的 VAD 列表，空列表表示没有找到情绪词，此时结果是全 0 的中性向量。

### to_visual_params()

将 VAD 向量映射为连续视觉参数。影响画面的只有下面这些，加上 V 和 A 本身（D 只通过 `structure`、`brightness` 和 `intensity` 起作用）：

| 参数 | 映射关系 | 用在哪里 |
|------|----------|----------|
| `warmth` | valence 越高越暖 | 调色板 |
| `saturation` | 主要看 valence 的绝对值，arousal 的绝对值辅助 | 低于 0.6 时背景再暗一点（最多约 12%）；颜色上只有 `cppn` 用它，其他效果按调色板上色 |
| `brightness` | arousal 主导，valence、dominance 辅助：越安静越暗，但不会暗到看不见（见[亮度下限](#亮度下限)） | 背景亮度 |
| `energy` | arousal | 效果参数的范围、叠加概率、颜文字数量、动画幅度和速度 |
| `structure` | dominance | 效果参数的范围、中心颜文字的概率 |
| `intensity` | 向量长度 | 颜文字大小、精灵的饱和度 |

返回的字典里还有 `frequency`、`speed`、`complexity`、`octaves`、`turbulence`、`density`、`contrast`、`float_amp`、`breath_amp`、`animation_speed`，渲染时不读它们：效果参数和对比度由文法按种子随机选。

### 亮度下限

安静的情绪画得更暗，这是有意的，但图案要看得见。压暗的不止 `brightness` 一处：调色板、字符密度、`bg_fill` 的 dim 和暗角都会叠上来，所以同一个 `brightness` 可能让一张图刚好、另一张全黑。

因此下限管的是整幅画面，不是系数。`Engine` 先按情绪压暗，再用 `picture_level()`（最亮通道的均方根，0–1）看结果；低于 `SceneSpec.brightness_floor` 就少压一点，场景本身太暗时最多提亮 3 倍。下限约 0.11–0.18，越安静越低。高于下限的画面不受影响。它管的是放大之前的背景：`brightness_adjust` 压暗的部分会先补上，之后的低对比度还可能再压低一点（最多约两成）。

### 向量操作

```python
ev1.lerp(ev2, t=0.5)         # 线性插值
ev1.slerp(ev2, t=0.5)        # 球面插值：方向沿球面走，长度线性过渡；超出 [-1, 1] 的分量会被截断
ev1.distance(ev2)             # 欧几里得距离
ev1.magnitude()               # 向量长度
blend_emotions([ev1, ev2], [0.7, 0.3])  # 加权混合
```

---

## 2. ContinuousColorSpace — 连续颜色空间

`procedural/flexible/color_space.py`

取代旧系统的 5 种固定调色板（heat/rainbow/cool/matrix/plasma），用 warmth/saturation/brightness 三个连续参数生成颜色。

### 色温曲线

warmth 到 HSV 色相的分段线性映射：

```
warmth: 0.0 ──→ 0.2 ──→ 0.3 ──→ 0.4 ──→ 0.5 ──→ 0.6 ──→ 0.7 ──→ 0.8 ──→ 0.9 ──→ 1.0
hue:    0.75    0.58    0.50    0.40    0.30    0.18    0.12    0.05    0.00    0.92
        紫      蓝      青蓝    青      绿      黄绿    黄      橙      红      粉
```

最后一段从红色直接走到粉色，不绕回色环另一侧。

### 核心方法

```python
cs = ContinuousColorSpace()

# 单色采样
color = cs.sample(value=0.5, warmth=0.7, saturation=0.8)
# → (r, g, b) 元组

# 完整调色板（7色）
palette = cs.generate_palette(warmth=0.3, saturation=0.9, brightness=0.8)
# → {bg, primary, secondary, accent, glow, outline, dim}
```

### 调色板结构

| 角色 | 生成逻辑 |
|------|----------|
| `bg` | 极暗 + 色温倾向（V=0.04-0.25） |
| `primary` | 高饱和高亮（V=0.7-1.0） |
| `secondary` | 色相偏移 +0.08 到 +0.15，稍暗 |
| `accent` | 互补色方向偏移（或高亮白色） |
| `glow` | 主色的淡化版（低饱和高亮） |
| `outline` | 主色的暗化版（V=0.18），文字和脸的描边 |
| `dim` | 装饰和粒子的暗色（V=0.45） |

用户给了 `palette` 时，这些角色由 `palette_from_colors()` 从自定义颜色里挑：最鲜明的作主色，与它反差最大的作副色，最亮的作强调色，最暗的作背景和描边。

### interpolate_palettes()

在两个调色板之间逐通道线性插值，用于动画过渡。

---

## 3. NoiseModulator — 噪声调制器

`procedural/flexible/modulator.py`

让视觉参数随时间/空间平滑漂移，避免静态输出的机械感。

### NoiseModulator

```python
mod = NoiseModulator(seed=42, base=0.5, amplitude=0.2, frequency=0.3)
value = mod.sample(t=1.5)        # 一维时间采样
value = mod.sample_2d(x, y, t)   # 二维空间+时间（支持域扭曲）
```

- 底层：FBM 噪声（3-4 层）
- 域扭曲（Domain Warping）：噪声扭曲噪声坐标，产生有机变形
- 可选 min/max 截断

### ModulatedParams

```python
mp = ModulatedParams(seed=42)
mp.add("frequency", base=0.05, amplitude=0.02, speed=0.3)
mp.add("warmth", base=0.7, amplitude=0.1, speed=0.2)

params = mp.sample(t=1.5)
# → {"frequency": 0.040, "warmth": 0.692}
```

- 批量管理多个调制参数
- `NoiseModulator` 和 `ModulatedParams` 是独立工具，管线不用它们。管线的漂移由同一文件里的 `modulate_visual_params()` 完成：单帧按种子偏移情绪参数，视频里让效果的浮点参数缓慢变化，强度是 `FlexiblePipeline(drift_amount=...)`

---

## 4. VisualGrammar — 随机文法

`procedural/flexible/grammar.py`

概率产生规则生成完整的 `SceneSpec`（场景规格），类似上下文无关文法。

### SceneSpec 字段

```python
@dataclass
class SceneSpec:
    # 效果层
    bg_effect: str              # 背景效果名（plasma/wave/...）
    bg_params: dict             # 背景参数
    overlay_effect: str | None  # 叠加效果（可选）
    overlay_params: dict        # 叠加参数
    overlay_blend: str          # 混合模式
    overlay_mix: float          # 混合比例

    # 布局
    layout_type: str            # random_scatter/grid_jitter/spiral/force_directed/preset
    layout_count: int           # 布局生成几个位置，颜文字不会比它多
    kaomoji_count: int          # 颜文字数量（2-11）
    kaomoji_size_range: tuple   # 大小范围
    has_central_kaomoji: bool   # 是否有中心大颜文字
    central_size: int           # 中心大小

    # 装饰
    text_elements: list         # 氛围文字列表
    particle_chars: str         # 粒子字符集
    decoration_style: str       # corners/edges/scattered/minimal/none/frame/grid_lines/circuit
    decoration_chars: list[str] # 装饰字符 (含 box-drawing)

    # 动画
    animations: list            # 动画模板
    float_amp: float            # 浮动幅度
    breath_amp: float           # 呼吸幅度

    # 后处理
    gradient_name: str          # ASCII 字符梯度
    char_size: int | None       # 背景字符高度，None 为色块；文法不会自己选
    postprocess_spec: dict      # 放大之后的滤镜：filter_mode/contrast/blur_radius/brightness_adjust
    sharpen: bool               # 没有 postprocess_spec 时才用，文法总会填 postprocess_spec
    contrast: float             # 同上
    warmth: float               # 色温
    saturation: float           # 饱和度
    brightness: float           # 颜文字和文字的亮度
    brightness_floor: float     # 背景压暗的下限 (picture_level)

    # 域变换 (Domain transforms — kwargs 可包含动画规格)
    domain_transforms: list[dict]   # 变换链 [{"type": "kaleidoscope", "segments": 6}, ...]
    postfx_chain: list[dict]        # 后处理链 [{"type": "vignette", "strength": 0.5, "pulse_speed": 0.5}, ...]

    # 合成模式 (Composition mode)
    composition_mode: str           # "blend" / "masked_split" / "radial_masked" / "noise_masked" / "sdf_masked"
    mask_type: str | None           # 遮罩类型 (horizontal_split/vertical_split/diagonal/radial/noise/sdf)
    mask_params: dict               # 遮罩参数

    # 背景填充 (第二渲染通道)
    bg_fill_spec: dict[str, Any]    # bg_fill 完整规格 (effect/transforms/postfx/mask/color)
    palette: list | None            # 16 色调色板，默认按 seed 生成；命名方案和自定义调色板也放在这里
    palette_forced: bool            # 调色板是用户指定的，自带配色的效果也要服从
    color_scheme: str               # 颜色方案名，默认 "heat"；实际上色用 palette
```

### 产生规则

v0.8.0 起，所有离散选择采用**近均匀随机**，情绪参数仅提供 ≤20% 的轻微偏移（`_biased_choice()`）。这确保每个 seed 都能产出独特的视觉组合。

| 规则 | 选项数 | 选择方式 |
|------|--------|----------|
| `_choose_bg_effect()` | 17 种效果 | 近均匀随机，从 EFFECT_REGISTRY 动态读取 |
| `_choose_overlay_effect()` | 16 种（排除 bg） | 均匀随机 |
| `_choose_blend_mode()` | 4 种 | 均匀随机 |
| `_choose_layout()` | 5 种 | 均匀随机 |
| `_choose_decoration_style()` | 8 种 | 均匀随机 |
| `_choose_gradient()` | 73 种 | 均匀随机，从 ASCII_GRADIENTS 动态读取 |
| `_choose_domain_transforms()` | 0-3 个，从 9 种中选 | 均匀随机 |
| `_choose_postfx_chain()` | 0-3 个，从 7 种中选 | 均匀随机（允许空链） |
| `_choose_composition_mode()` | 5 种 | 均匀随机 |
| 调色板 | 程序化生成 | `generate_palette(seed, warmth, energy, saturation)` |
| `_choose_kaomoji_count()` | 2-11 | base=4 + energy*4 |
| `_choose_animations()` | floating, breathing, color_cycle | energy/arousal 概率 |
| `_choose_text_elements()` | 7 组情绪词池 | valence × arousal |
| `_choose_bg_fill_spec()` | 13 effect × 0-2 transform × 0-1 postfx × 0-1 mask | 各层均匀随机，独立程序化调色板 |

详见 [box_chars.md](box_chars.md) 获取完整的字符集和梯度参考。

### 变体系统集成（Variant Integration）

文法通过 `_sample_variant_params(effect_name)` 从 `VARIANT_REGISTRY`（`procedural/effects/variants.py`）采样结构变体参数。17 个效果共 86 个命名变体，每个变体定义参数范围预设（如 `surface_noise: (0.3, 0.8)`），文法按权重选择变体后在范围内均匀采样。

辅助方法 `_jitter(base, amount, lo, hi)` 在基础值附近添加高斯随机偏移（σ = amount × 0.6），用于所有连续参数的微调。

**导演模式覆盖**：效果、变体、效果参数、布局、装饰、梯度、字符大小、配色、叠加层、变换、后处理、合成模式和遮罩都可以精确指定，选项见 [VISUAL_OPTIONS.md](../skills/viz-ascii-art/references/VISUAL_OPTIONS.md) 和 [COMPOSITION.md](../skills/viz-ascii-art/references/COMPOSITION.md)。`--style` 由 `viz.py` 先用 `resolve_style()` 展开成其中几项，明确给出的选项优先；管线本身不认识 `style`。覆盖在 `_apply_overrides()` 中执行，完全替换文法选择的对应字段，没有覆盖的部分保持该 seed 原来的选择。换了效果时，参数会按新效果重新生成。补全覆盖所需的随机选择使用各自独立的随机流，不影响其他部分。

每个效果可用的参数在 `procedural/effects/params.py`，变体说明见 [composition.md](composition.md#4-structural-variants结构变体)。

### 组合空间

离散选择相乘已经远远超过能看完的数量，加上连续参数（warmth, saturation, deformation, ...）→ 无限变体。各层的选项数见 [composition.md](composition.md#8-combinatorial-impact)。

---

## 5. CPPNEffect — 神经网络图案

`procedural/flexible/cppn.py`

详见 [effects.md](effects.md) 中 CPPNEffect 章节。

---

## 6. FlexiblePipeline — 主管线

`procedural/flexible/pipeline.py`

编排所有模块的完整生成流程。现在接受可选的 `content` 参数，支持 AI 传入结构化内容数据。

### 完整管线流程

```
输入（文本 / 情绪名 / VAD 向量 + 可选 content）
        │
        ▼
  emotion_vector > emotion_from_name() > text_to_emotion()
        │
        ▼
  EmotionVector (VAD 连续空间)
        │
        ▼
  to_visual_params() → 参数字典
        │
        ▼
  VisualGrammar.generate() → SceneSpec
        │
        ├── bg_fill_spec (第二渲染通道规格)
        ├── color_scheme (颜色方案)
        │
        ▼
  grammar.place_content(spec, content, visual_params)
  ← 放置 headline / metrics / timestamp / ambient words
        │
        ▼
  _apply_overrides(spec, overrides)
  ← 导演模式和风格预设
        │
        ├─────────────────┐
        ▼                 ▼
  _build_effect()    _build_sprites()
  (Effect 或          (Kaomoji + Text +
   Composite/Masked    Decoration + Particle +
   → TransformedEffect  Content Overlay)
   包装)
        ▼                 │
  ContinuousColorSpace.generate_palette()
        │
        ▼
  Engine(color_scheme=spec.color_scheme)
  render_params["_bg_fill_spec"] = spec.bg_fill_spec
        │
        ▼
  Engine.render_frame(effect, sprites, params)
  └── PostFX → bg_fill(buffer, ...) → buffer_to_image → brightness（有 char_size 时再 draw_characters）
        │
        ▼
  PIL Image / GIF
```

### 主要方法

```python
from procedural.flexible import FlexiblePipeline

pipe = FlexiblePipeline()

# 单帧（纯视觉）
img = pipe.generate(
    text="市场暴跌",      # 或 emotion="panic" 或 emotion_vector=ev
    seed=42,
    title="PANIC",
    output_path="output.png",
)

# 单帧 + 内容数据（AI 集成）
content = {
    'headline': 'DOW +600',
    'metrics': ['BTC: $92k', 'ETH: $4.2k'],
    'timestamp': '2026-02-03 12:00',
    'vocabulary': {'particles': '$€¥₿↑↓'},
}
img = pipe.generate(emotion="bull", content=content)

# 动画
pipe.generate_video(
    text="hope rising",
    duration=3.0,
    fps=15,
    output_path="output.gif",
)

# 长视频边渲染边保存，不把所有帧留在内存里
from procedural.engine import Engine, Mp4Writer, frame_count

frames = pipe.iter_video(text="hope rising", duration=20.0, fps=30)
with Mp4Writer("output.mp4", fps=30) as mp4:
    Engine.save_gif(mp4.tee(frames), "output.gif", fps=30, count=frame_count(20.0, 30))
if mp4.error:
    print(mp4.error)

# 多变体
imgs = pipe.generate_variants(text="neutral", count=5)
```

`generate()` 的全部参数，包括 `overrides` 的键名，见它的 docstring。不给 `seed` 时每次调用都是新的一张图。

### _build_sprites() 精灵构建

所有坐标都是中心点。字号、间距和边距按 1080 的画布设计，其他尺寸按短边等比缩放，所以 540 的预览和 1080 的成图布局相同。

1. **位置生成**：根据 `layout_type` 选择布局算法
2. **颜文字精灵**：遍历位置，从 `_mood_from_valence_arousal()` 给出的几种情绪里随机选，添加动画
3. **中心颜文字**：可选大尺寸中心角色，压到它的小脸会被移开
4. **装饰精灵**：按 `decoration_style` 分布（corners/edges/scattered/minimal/**frame/grid_lines/circuit**），新增 box-drawing 边框、网格和电路板风格，详见 [box_chars.md](box_chars.md)
5. **粒子精灵**：随机散布字符，浮动动画
6. **文字**：标题、headline、metrics、timestamp 和 grammar 生成的氛围文字。太长的内容先换行再缩小；内容画在氛围文字上面，互不重叠，也不盖住中心的脸，实在放不下时写进 `warnings`；内容在滤镜和对比度调整之后才画，和描边的对比度至少 4.5

位置、情绪、脸、装饰、粒子和文字各用一条由 seed 派生的随机流，换掉布局或装饰不影响其余部分。

### 视频

视频和单帧用同一个 `SceneSpec`，所以 GIF 第一帧和同一 seed 的 PNG 相同。之后每一帧里，效果的浮点参数由 `modulate_visual_params()` 缓慢漂移；整数、开关和用户明确给的 `params`、`mask` 参数保持不变。

### 背景亮度

放大到输出尺寸之前，`renderer.lift_levels()` 检查背景的明暗起伏。标准差低于 10 的画面会被拉开（最多 8 倍），安静的情绪仍然偏暗，但看得见纹理。

### 颜文字情绪

`_mood_from_valence_arousal()` 按 valence 分段、再按 arousal 高低，给出 3-4 种候选情绪，每张脸从中随机选一种。`vocabulary.kaomoji_moods` 会替换候选列表。对照表见 [kaomoji.md](kaomoji.md)。

### 构造参数

- `seed`：不给 `generate(seed=...)` 时，用它派生出每张图的种子，所以画出来的不是这个种子的图。`generate_variants()` 例外：默认直接从这个种子开始，依次加 1
- `output_size`：成图尺寸 `(宽, 高)`，默认 1080 × 1080。`--width`/`--height` 和它们的范围检查只在 CLI 里
- `internal_size`：渲染用的 Buffer，默认 160 × 160，**不会跟着 `output_size` 变**。CLI 用输出尺寸 ÷ 6.75（最小 40）。要和 CLI 得到同一张图，或者画布不是正方形时，自己算好传进去
- `drift_amount`：参数漂移强度，0 为不漂移，默认 0.2。单帧也受它影响

```python
from procedural.flexible import FlexiblePipeline

size = (540, 960)
pipe = FlexiblePipeline(
    output_size=size,
    internal_size=tuple(max(40, round(side / 6.75)) for side in size),
)
# 和 viz generate --emotion joy --seed 42 --width 540 --height 960 相同
img = pipe.generate(emotion="joy", seed=42)
```

---

## 7. Content 数据结构

`lib/content.py`

AI 传入的结构化内容数据，所有字段可选。

```python
from lib.content import make_content, content_has_data

content = make_content({
    'headline': 'DOW +600',       # 主标题
    'metrics': ['BTC: $92k'],     # 指标列表
    'timestamp': '2026-02-03',    # 时间戳
    'body': 'Markets rally...',   # 正文，不画在图上；CLI 用它推断情绪，直接调用管线时没有作用
})
# 没写 timestamp 时 make_content() 填当前时间，图每分钟都不同；要可复现就写明，或传 None 不画
# 标题不在 content 里，用 generate(title=...)

if content_has_data(content):
    # headline/metrics/body 中至少有一项非空
    pass
```

### Content 如何影响渲染

`VisualGrammar.place_content()` 将内容数据概率性地放置到 SceneSpec 中：

| 内容字段 | 放置策略 |
|----------|----------|
| `headline` | 5 种位置概率分布（中上、中央、底部、左上角、右下角） |
| `metrics` | 竖排成一组，或散布在各处。只画前 4 条，多出的由 CLI 写进 `warnings`，直接调用管线时没有提示 |
| `timestamp` | 4 种角落/底部位置 |
| `vocabulary.ambient_words` | 随机散布到 `text_elements` 中 |

SceneSpec 新增字段：`content_headline`, `content_metrics`, `content_timestamp`, `kaomoji_mood_overrides`。

---

## 8. Vocabulary Overrides — 视觉词汇覆盖

`lib/content.py::make_content()`

默认由情绪决定颜文字的心情；粒子和装饰字符按种子随机选，情绪影响选到各类字符的概率（见 [box_chars.md](box_chars.md)）。`vocabulary` 字段可以覆盖任意部分，字段含义见 [ai-integration.md](ai-integration.md#视觉词汇覆盖-vocabulary-overrides)。

### Vocabulary 如何影响渲染

1. **粒子字符** → `SceneSpec.particle_chars`（覆盖文法默认选择）
2. **颜文字情绪** → `SceneSpec.kaomoji_mood_overrides`（覆盖 VAD 推断的情绪池）
3. **装饰字符** → `SceneSpec.decoration_chars`

完整可用资产清单通过 `viz capabilities --format json` 查询。
