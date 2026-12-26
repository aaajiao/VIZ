# AI 集成指南 — VIZ as Your Paintbrush

**一页纸让 AI 完全掌握 VIZ。**

VIZ 是面向 AI 的 ASCII 艺术可视化后端。AI 负责理解用户意图、获取数据、组织内容；VIZ 只负责渲染。

```
用户请求 → AI 分析 → 构造 JSON → echo '...' | viz generate --output-dir ./runs/job → stdout JSON
```

本文对应 VIZ 0.10.1，先用 `viz --version` 看一下装的是哪个版本。安装方法见 [README](../README.md#install)。在仓库里不安装时，用 `uv run --locked viz` 代替 `viz`。

---

## 快速开始

```bash
# 最小示例：只需情绪（每个 seed 产生完全独特的视觉）
echo '{"emotion":"joy"}' | viz generate --output-dir ./runs/joy

# 使用风格预设获得特定视觉性格
echo '{"emotion":"joy","style":"geometric"}' | viz generate --output-dir ./runs/joy-geo
echo '{"emotion":"joy","style":"psychedelic"}' | viz generate --output-dir ./runs/joy-psych

# 完整示例：市场数据可视化
echo '{"headline":"BTC $95,000","emotion":"euphoria","metrics":["ETH: $4.2k","SOL: $180"]}' | viz generate --output-dir ./runs/market

# 动画 GIF
echo '{"emotion":"panic","video":true}' | viz generate --output-dir ./runs/panic
```

**stdout 返回**:
```json
{"status":"ok","results":[{"path":"/home/me/runs/market/viz_20260203_120000_s42.png","seed":42,"format":"png"}],"emotion":"euphoria","vad":[0.9,0.85,0.6],"resolution":[1080,1080]}
```

文字里有撇号（如 `can't`）时，`echo '...'` 会被 shell 截断。改用 `viz generate --output-dir <目录> <<'EOF'`，JSON 写在后面几行，最后一行单独写 `EOF`，所有字符都原样传入。

---

## 输入协议 (JSON via stdin)

所有字段**可选**。VIZ 会自动推断缺失的参数。

### 核心字段

| 字段 | 类型 | 说明 |
|------|------|------|
| `emotion` | string | 情绪名称，见 [EMOTIONS.md](../skills/viz-ascii-art/references/EMOTIONS.md)。写错名称会报错，不会悄悄变成 neutral |
| `headline` | string | 主标题文字 |
| `metrics` | list[string] | 数据指标（如 `["BTC: $92k", "ETH: $4.2k"]`），最多画前 4 条 |
| `body` | string | 正文文本，不画在图上。没有 `emotion` / `vad` 时，和 `headline` 一起用来推断情绪 |
| `title` | string | 叠加标题 |
| `timestamp` | string \| null | 时间戳显示。有 `headline`/`metrics`/`body` 时默认画当前时间，自己给的值总是会画，传 `null` 不画 |

### 进阶字段

| 字段 | 类型 | 说明 |
|------|------|------|
| `style` | string | 视觉风格预设（`geometric` / `organic` / `retro` / `psychedelic` / `minimal` / `brutal` / `ethereal` / `glitch`） |
| `vad` | string / list | 直接 VAD 向量，如 `"0.8,0.5,0.3"` 或 `[0.8, 0.5, 0.3]`，优先于 `emotion` |
| `effect` | string | 背景效果名称 |
| `seed` | int | 随机种子（可复现）— 不要总用 42，见下方提示 |
| `layout` | string | 布局算法 |
| `decoration` | string | 装饰风格 |
| `gradient` | string | ASCII 字符梯度 |
| `char_size` | int | 用看得清的字符画背景，见 [VISUAL_OPTIONS.md](../skills/viz-ascii-art/references/VISUAL_OPTIONS.md#readable-characters)。不给时每个字符是一个色块 |
| `color_scheme` | string | 颜色方案名称（`heat` / `rainbow` / `cool` / `matrix` / `plasma` / `ocean` / `fire`），对所有效果和背景填充都生效。`default` 等于不指定：用 seed 生成的调色板 |
| `palette` | list[[r,g,b]] | 自定义调色盘（2+ 个 RGB 三元组，0-255 的整数），覆盖 `color_scheme` |
| `overlay` | object / string | 叠加效果：`{"effect":"wave","blend":"SCREEN","mix":0.3}`，或只写效果名 |
| `blend_mode` / `overlay_mix` | string / float | 同 `overlay` 里的 `blend` / `mix`，可以单独给 |
| `vocabulary` | object | 换掉粒子、颜文字心情、装饰字符和小字，见[视觉词汇覆盖](#视觉词汇覆盖-vocabulary-overrides) |
| `params` | object | 效果参数微调，参数名和默认值见 `viz capabilities` 的 `effect_params` |

### 导演模式（Director Mode）

域变换、后处理链、空间遮罩、合成模式和效果变体现在可以通过 JSON 字段直接控制：

| 字段 | 类型 | 说明 |
|------|------|------|
| `transforms` | list[string / object] | 域变换链，如 `["kaleidoscope:segments=6"]` 或 `[{"type":"kaleidoscope","segments":6}]`；参数可以是[动画规格](../skills/viz-ascii-art/references/COMPOSITION.md#animated-params)；`[]` 表示不变换 |
| `postfx` | list[string / object] | 后处理链，如 `["vignette:strength=0.5"]` 或 `[{"type":"vignette","strength":0.5,"pulse_speed":0.5}]`；`[]` 表示不处理 |
| `composition` | string | 合成模式：`blend` / `masked_split` / `radial_masked` / `noise_masked` / `sdf_masked` |
| `mask` | string / object | 遮罩类型+参数，如 `"radial:center_x=0.5,radius=0.3"` 或 `{"type":"radial","radius":0.3}`。没写的参数用默认值 |
| `variant` | string | 强制效果变体名（如 `warped`、`alien`、`turbulent`）。没给 `effect` 时会选一个有这个变体的效果；`effect` 没有这个变体则报错 |

不指定时，文法系统按 seed 随机组合。指定时，精确覆盖文法的选择。

合成相关的几个字段会互相配合：

- 只给 `mask`：自动用遮罩合成。只给 `composition`：自动配上对应类型的遮罩（`masked_split` 配 `horizontal_split` / `vertical_split` / `diagonal`，`radial_masked` 配 `radial`，`noise_masked` 配 `noise`，`sdf_masked` 配 `sdf`）。
- `blend` / `blend_mode` / `mix` 只对颜色混合起作用，给了它们又没给 `mask` / `composition` 时，合成模式就是 `blend`。
- 同时给出互相矛盾的字段（如 `composition: "blend"` 加 `mask`）时，用不上的那个会写进 `warnings`。`mask` 比 `composition` 优先，`palette` 比 `color_scheme` 优先，`overlay` 里的 `blend` / `mix` 比顶层的 `blend_mode` / `overlay_mix` 优先。

**GIF/视频动画增强：** 合成层（transforms、PostFX、masks）在动画模式下自动产生帧间变化。Transforms 支持动画 kwargs（旋转、缩放随时间变化），PostFX 支持滚动/脉动/漂移参数，masks 支持 `anim_speed` 控制边界动画（如 `"radial:radius=0.4,anim_speed=1.0"`）。Grammar 根据 energy 自动注入动画参数；Director Mode 也可手动指定。

`params` 直接传给效果，优先于变体里的值，视频里也不会漂移。常用的是**变形参数**（deformation params）：

```json
{"params": {"surface_noise": 0.5, "twist": 1.2}}
{"params": {"self_warp": 0.3, "noise_injection": 0.4}}
{"params": {"distortion": 0.6, "multi_center": 3}}
{"params": {"vertex_noise": 0.4, "morph": 0.7}}
```

没给 `effect` 时，会选一个认识这些参数的效果。效果不认识的参数名会写进 `warnings`。`speed` 这类控制动画的参数只在 GIF/MP4 里看得出来。每个效果的参数见 [EFFECTS.md](../skills/viz-ascii-art/references/EFFECTS.md)，变体见 [COMPOSITION.md](../skills/viz-ascii-art/references/COMPOSITION.md#structural-variants-86-named-auto-selected)。

**Seed 提示：** 不要总是使用 `seed: 42`。每个 seed 会产生完全不同的视觉组合（效果、颜色、布局、梯度全部从 seed 程序化生成）。建议省略 `seed` 让 VIZ 自动随机。只在用户要求复现特定结果时才固定 seed。

### 视觉多样性

VIZ v0.8+ 采用程序化生成架构：每个 seed 产生独一无二的调色板、效果组合和后处理管线。emotion 只控制"方向感"（暖/冷、明/暗、快/慢），不决定具体视觉表达。

**获得多样化输出的方式：**

1. **省略 seed** — 最简单。每次调用自动产生全新视觉
2. **使用 `style` 预设** — 在保持情绪方向感的同时锁定视觉性格，8 种风格各自用什么见 [STYLES.md](../skills/viz-ascii-art/references/STYLES.md)
3. **Director Mode** — 精确控制单个维度（effect / gradient / transforms / postfx）

### 输出控制

| 字段 | 类型 | 说明 |
|------|------|------|
| `video` | bool | 输出 GIF 动画 |
| `mp4` | bool | 同时输出 MP4（需要 FFmpeg），自动打开 `video`。没装 FFmpeg 或编码失败时仍然输出 GIF，原因写进 `warnings` |
| `duration` | float | 动画时长（秒） |
| `fps` | int | 帧率 |
| `variants` | int | 生成几张图，种子依次加 1 |
| `width` / `height` | int | 输出尺寸（像素） |

默认值、范围和文字的长度上限见 [VISUAL_OPTIONS.md](../skills/viz-ascii-art/references/VISUAL_OPTIONS.md#output-settings)。超出范围的数字会移到最近的边界，该给整数却给了小数时去掉小数部分，过长的文字会截断，都写进 `warnings`。

---

## 情绪系统 (34 种预定义)

情绪不是离散标签，而是 VAD 三维空间中的点：

| 维度 | 范围 | 含义 |
|------|------|------|
| **Valence** | -1 ↔ +1 | 消极 ↔ 积极 |
| **Arousal** | -1 ↔ +1 | 平静 ↔ 激动 |
| **Dominance** | -1 ↔ +1 | 顺从 ↔ 掌控 |

34 个名称、中文含义和 VAD 值见 [EMOTIONS.md](../skills/viz-ascii-art/references/EMOTIONS.md)。

### 情绪推断优先级

1. `vad` → 直接使用 VAD 向量（同时给了 `emotion` 会有警告）
2. `emotion` → 用这个名称的 VAD；名称不存在则报错
3. `headline` + `body` 文本 → 按中英文情绪词推断 VAD，识别否定（“不开心”、“no panic”）
4. 都没有 → 中性向量 `[0, 0, 0]`（和 `emotion: "neutral"` 的 `[0, -0.1, 0]` 略有不同，画面也不同）。有文本但没找到情绪词时会有警告

推断只认固定的情绪词，看不懂语境。AI 调用时最好直接给 `emotion` 或 `vad`。最终用的向量在输出的 `vad` 里。

---

## 视觉词汇覆盖 (Vocabulary Overrides)

默认由情绪决定颜文字的心情；粒子和装饰字符按 seed 随机选，情绪影响选到各类字符的概率，所以同一个 seed 换了情绪，字符也可能不同。想让它们贴合主题，用 `vocabulary` 字段覆盖任意部分：

```json
{"emotion": "euphoria", "vocabulary": {"particles": "$€¥₿↑↓", "kaomoji_moods": ["euphoria", "excitement"]}}
```

| 字段 | 类型 | 作用 |
|------|------|------|
| `particles` | string | 覆盖粒子字符集 |
| `kaomoji_moods` | list[string] | 覆盖颜文字情绪池（从 `kaomoji_moods` 列表选择） |
| `decoration_chars` | list[string] | 覆盖装饰字符。只有 `corners`、`edges`、`scattered`、`minimal` 会画它们；没指定 `decoration` 时自动从中选一种 |
| `ambient_words` | object | 散落在画面里的淡色小字，按情绪分组：`{"positive": [...], "neutral": [...], "negative": [...]}`。只用和当前情绪对应的一组（valence 大于 0.2 是 `positive`，小于 -0.2 是 `negative`，其余是 `neutral`），每张图由 seed 决定画 0 到 2 个 |

`vocabulary` 可以单独使用，不需要 `headline` 等文本。不认识的字段名和 `kaomoji_moods` 会写进 `warnings`，`ambient_words` 里写错的组名不会。不传 `vocabulary` 时，文法系统自动选择视觉词汇。

---

## 全部可选项

名称、参数、默认值和范围只写在 skill 的参考文件里，测试会核对它们和代码一致：

| 内容 | 参考文件 |
|------|----------|
| 34 种情绪和 VAD 值 | [EMOTIONS.md](../skills/viz-ascii-art/references/EMOTIONS.md) |
| 17 种效果、适合的场景、每个参数 | [EFFECTS.md](../skills/viz-ascii-art/references/EFFECTS.md) |
| 变换、后处理、遮罩、变体、合成模式 | [COMPOSITION.md](../skills/viz-ascii-art/references/COMPOSITION.md) |
| 输出设置和范围、布局、装饰、混合模式、配色方案、73 种 ASCII 梯度、`convert` 的选项 | [VISUAL_OPTIONS.md](../skills/viz-ascii-art/references/VISUAL_OPTIONS.md) |
| 8 种风格预设 | [STYLES.md](../skills/viz-ascii-art/references/STYLES.md) |
| 按场景整理的输入示例 | [EXAMPLES.md](../skills/viz-ascii-art/references/EXAMPLES.md) |

程序里查询用 `viz capabilities --format json`，它反映的是当前安装的版本。

---

## 完整示例

### 1. 市场暴涨

```bash
echo '{
  "headline": "BTC BREAKS $100K",
  "emotion": "euphoria",
  "metrics": ["ETH: $5.2k", "SOL: $300", "Volume: $89B"],
  "vocabulary": {"particles": "$€¥₿↑↓"},
  "seed": 42
}' | viz generate --output-dir ./runs/market
```

### 2. 导演模式：精确控制合成维度

```bash
echo '{
  "emotion": "euphoria",
  "effect": "plasma",
  "variant": "warped",
  "transforms": [{"type": "kaleidoscope", "segments": 6}],
  "postfx": [{"type": "vignette", "strength": 0.5, "pulse_speed": 0.5, "pulse_amp": 0.2}, {"type": "color_shift", "hue_shift": 0.1, "drift_speed": 0.3}],
  "composition": "radial_masked",
  "seed": 100
}' | viz generate --output-dir ./runs/director
```

更多示例（叠加、调色盘、动画合成、竖版、多变体、自定义 VAD）见 [EXAMPLES.md](../skills/viz-ascii-art/references/EXAMPLES.md)。

---

## 输出规格

| 项 | 值 |
|----|------|
| 格式 | PNG (quality=95)、GIF 或 MP4 (via FFmpeg) |
| 尺寸 | 默认 1080 × 1080，可通过 `width`/`height` 调整（120-3840px，支持竖版/横版） |
| 内部渲染 | 自动缩放（~输出 ÷ 6.75，最近邻上采样），背景通过第二渲染通道生成纹理（约 16 万种组合） |
| 颜色 | 默认每个 seed 生成一套调色板；可换成 7 种内置方案或 `palette` 自定义 |
| 输出目录 | 必须通过 CLI `--output-dir` 显式指定 |
| 文件命名 | `viz_{timestamp}_s{seed}.{png\|gif}`，MP4 与 GIF 同名，扩展名是 `.mp4`；`variants` 大于 1 时在 seed 后加 `_v0`、`_v1`……；同一秒内重名时加 `-2`、`-3`。同名 `.json` 保存重放这一张图所需的参数，其中 `viz_version` 是生成它的版本：版本不同时重放不保证相同，VIZ 也不会提醒 |

---

## stdout 输出格式

**成功**:
```json
{
  "status": "ok",
  "results": [
    {"path": "/home/me/runs/market/viz_20260203_120000_s42.png", "seed": 42, "format": "png"}
  ],
  "emotion": "euphoria",
  "vad": [0.9, 0.85, 0.6],
  "resolution": [1080, 1080]
}
```

动画的条目还有 `duration` 和 `fps`，生成了 MP4 时再加 `mp4_path`（MP4 文件的路径）。GIF 最多每秒播 50 帧，`fps` 更高时会跳过一部分帧，总时长不变；MP4 保留全部帧和颜色。

`path` 和 `mp4_path` 总是绝对路径，和 `--output-dir` 的写法无关。

`vad` 是实际使用的情绪向量。只有用名称指定情绪时 `emotion` 才有值；情绪来自 `vad`、来自文本推断或什么都没给时，它是 `null`。

当输入值被截断、钳位或用不上时（如 `duration` 超出范围、文本超长、字段名写错），输出包含 `warnings` 列表：
```json
{
  "status": "ok",
  "results": [...],
  "emotion": "joy",
  "vad": [0.76, 0.48, 0.35],
  "resolution": [1080, 1080],
  "warnings": ["duration clamped from 100.0 to 30.0 (range 0.1-30.0)", "unknown input fields ignored: ['colour']"]
}
```

**多变体**:
```json
{
  "status": "ok",
  "results": [
    {"path": "/home/me/runs/market/viz_20260203_120000_s42_v0.png", "seed": 42, "format": "png"},
    {"path": "/home/me/runs/market/viz_20260203_120000_s43_v1.png", "seed": 43, "format": "png"},
    {"path": "/home/me/runs/market/viz_20260203_120000_s44_v2.png", "seed": 44, "format": "png"}
  ],
  "emotion": "joy",
  "vad": [0.76, 0.48, 0.35],
  "resolution": [1080, 1080]
}
```

**错误**（exit code 1）:
```json
{"status": "error", "message": "Invalid seed: expected an integer, got 'abc'"}
```

`message` 只是 `Invalid override values` 时，具体原因和可用的名称在 `errors` 列表里，每个错误一条：
```json
{"status": "error", "message": "Invalid override values", "errors": ["Unknown layout 'x', valid: ['force_directed', 'grid_jitter', 'preset', 'random_scatter', 'spiral']"]}
```

所有错误路径（包括命令行参数写错）均以 exit code 1 退出，并在 stdout 输出结构化 JSON 错误。调用方应同时检查 exit code 和 `status` 字段。进度和 traceback 只写到 stderr，stdout 整个就是一个 JSON，可以直接解析。

---

## 能力查询

AI 可随时查询 VIZ 的完整能力：

```bash
viz capabilities --format json
```

返回版本号、所有情绪和 VAD 值、风格预设、效果、每个效果的参数和默认值（`effect_params`）、文字参数的可选值（`effect_param_choices`）、变体、变换、后处理、遮罩、合成模式、混合模式、配色方案、布局、装饰、梯度、颜文字情绪、输入字段（`input_schema`）、输出格式（`output_schema`），以及 `convert` 的字符集（`charsets_convert`）、输入字段（`input_schema_convert`）和选项（`options_convert`）。

变换、后处理和遮罩只列名称，参数见 [COMPOSITION.md](../skills/viz-ascii-art/references/COMPOSITION.md)；参数名写错时，错误信息的 `errors` 里也会列出可用的参数。

---

## CLI 参数 (备选)

stdin JSON 是首选，但 CLI 参数也可用（写了就覆盖 stdin 同名值，和默认值相同也算）：

```bash
viz generate --emotion panic --headline "CRASH" --video --seed 42 --output-dir ./runs/panic
```

选项名就是字段名，下划线换成连字符（`char_size` 是 `--char-size`）。例外：

| JSON 字段 | CLI |
|-----------|-----|
| `body` | `--text` |
| `overlay` | `--overlay` 只接受效果名；`blend` 和 `mix` 用 `--blend-mode`、`--overlay-mix` |
| `transforms` / `postfx` / `mask` | 写成 `名称:参数=值,参数=值`，例如 `--transforms kaleidoscope:segments=6` |
| `palette` | `--palette 255,0,0 0,255,0` |
| `params` / `timestamp` / `vocabulary` | 没有对应选项，只能写在 JSON 里 |

文字里有 `$` 时用单引号：`--metrics 'ETH: $5.2k'`。双引号里 shell 会把 `$5` 换成空的。

输入 JSON 的三种来源：

| 写法 | 行为 |
|------|------|
| 不加 `--input` | 自动检测 stdin。管道打开后最多等 3 秒，数据一旦开始到达就读到结束；一直没有数据则忽略 stdin，并在 `warnings` 里说明 |
| `--input -` | 一直等 stdin 读完，适合上游要跑很久的管道 |
| `--input file.json` | 从文件读，不碰 stdin |

只用 CLI 参数、没有接管道时，命令末尾加 `</dev/null`，可以省掉那 3 秒等待。这时不要加 `--input -`：有 `</dev/null` 时它会报错（输入是空的），没有时可能一直等下去。

---

## 图片转 ASCII（convert）

```bash
viz convert photo.jpg --scale 0.06 --output-dir ./runs/photo </dev/null
```

把一张图片转成 ASCII 字符画，只输出一张 PNG，不存 `.json`：

```json
{"status": "ok", "path": "/home/me/runs/photo/convert_20260203_120000.png", "size": [1920, 1440], "charset": "classic"}
```

有问题时加 `warnings`。输出宽度是原图的 `8 x scale` 倍，默认的 0.3 会把 4000 像素宽的照片变成 9600 像素宽，所以大图要给更小的 `--scale`。

输入 JSON 可选，来源和 `generate` 一样，但只读 `headline`、`metrics`、`timestamp`，画在底部的深色条里；不给 `timestamp` 就不画时间。选项和默认值见 [VISUAL_OPTIONS.md](../skills/viz-ascii-art/references/VISUAL_OPTIONS.md#image-conversion)。

---

## AgentSkills 集成

VIZ 提供 [AgentSkills](https://agentskills.io) 兼容的 skill，让 AI 助手自动学会使用 VIZ。

### 安装 Skill

**OpenClaw / OpenCode:**
```bash
# 全局安装
cp -r skills/viz-ascii-art ~/.openclaw/skills/

# 或在 VIZ 项目目录工作时自动发现
```

**Claude Code / Claude.ai:**
上传 `skills/viz-ascii-art/` 文件夹。

### Skill 结构

```
skills/viz-ascii-art/
├── SKILL.md              # 主指令（AI 激活时加载）
└── references/           # 详细参考（按需加载）
    ├── EMOTIONS.md       # 34 种情绪的 VAD 值
    ├── EFFECTS.md        # 17 种效果及参数
    ├── COMPOSITION.md    # 导演模式：变换、后处理、遮罩、变体
    ├── STYLES.md         # 8 种风格预设
    ├── VISUAL_OPTIONS.md # 输出设置、布局、装饰、梯度、配色、词汇、convert 选项
    └── EXAMPLES.md       # 完整使用示例
```

安装后，AI 在用户提及 "visualization"、"ASCII art"、"kaomoji"、"emotion image" 等关键词时会自动激活此 skill。

---

## 设计原则

1. **AI 是大脑，VIZ 是画笔** — 数据获取、内容组织、情感判断由 AI 完成
2. **输入宽松，输出确定** — 所有字段可选，VIZ 自动推断缺失参数
3. **同一输入，千变万化** — 相同情绪 + 不同种子 = 无限视觉变体（背景纹理由第二渲染通道自动生成，不需要额外输入）
4. **结构化输出** — stdout 始终返回 JSON，便于程序解析
5. **可复现** — 同一版本下，相同输入 + 相同 `seed` 得到逐字节相同的文件。每张图旁边的同名 `.json` 可以直接重放：`viz generate --input <那个 .json> --output-dir ./replay`。画面上带默认时间戳时，直接重跑原命令会画上新的时间，要用 `.json` 重放或自己传 `timestamp`
