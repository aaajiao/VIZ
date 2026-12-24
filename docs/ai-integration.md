# AI 集成指南 — VIZ as Your Paintbrush

**一页纸让 AI 完全掌握 VIZ。**

VIZ 是面向 AI 的 ASCII 艺术可视化后端。AI 负责理解用户意图、获取数据、组织内容；VIZ 只负责渲染。

```
用户请求 → AI 分析 → 构造 JSON → echo '...' | python3 viz.py generate --output-dir ./runs/job → stdout JSON
```

---

## 快速开始

```bash
# 最小示例：只需情绪（每个 seed 产生完全独特的视觉）
echo '{"emotion":"joy"}' | python3 viz.py generate --output-dir ./runs/joy

# 使用风格预设获得特定视觉性格
echo '{"emotion":"joy","style":"geometric"}' | python3 viz.py generate --output-dir ./runs/joy-geo
echo '{"emotion":"joy","style":"psychedelic"}' | python3 viz.py generate --output-dir ./runs/joy-psych

# 完整示例：市场数据可视化
echo '{"headline":"BTC $95,000","emotion":"euphoria","metrics":["ETH: $4.2k","SOL: $180"]}' | python3 viz.py generate --output-dir ./runs/market

# 动画 GIF
echo '{"emotion":"panic","video":true}' | python3 viz.py generate --output-dir ./runs/panic
```

**stdout 返回**:
```json
{"status":"ok","results":[{"path":"./runs/market/viz_20260203_120000_s42.png","seed":42,"format":"png"}],"emotion":"euphoria"}
```

---

## 输入协议 (JSON via stdin)

所有字段**可选**。VIZ 会自动推断缺失的参数。

### 核心字段

| 字段 | 类型 | 说明 |
|------|------|------|
| `emotion` | string | 情绪名称（见下方列表） |
| `headline` | string | 主标题文字 |
| `metrics` | list[string] | 数据指标（如 `["BTC: $92k", "ETH: $4.2k"]`） |
| `body` | string | 正文文本（用于情绪推断兜底） |
| `title` | string | 叠加标题 |
| `timestamp` | string \| null | 时间戳显示。有 `headline`/`metrics`/`body` 时默认画当前时间，传 `null` 不画 |

### 进阶字段

| 字段 | 类型 | 说明 |
|------|------|------|
| `style` | string | 视觉风格预设（`geometric` / `organic` / `retro` / `psychedelic` / `minimal` / `brutal` / `ethereal` / `glitch`） |
| `vad` | string / list | 直接 VAD 向量，如 `"0.8,0.5,0.3"` 或 `[0.8, 0.5, 0.3]` |
| `effect` | string | 背景效果名称 |
| `seed` | int | 随机种子（可复现）— 不要总用 42，见下方提示 |
| `layout` | string | 布局算法 |
| `decoration` | string | 装饰风格 |
| `gradient` | string | ASCII 字符梯度 |
| `color_scheme` | string | 颜色方案名称（`heat` / `rainbow` / `cool` / `matrix` / `plasma` / `ocean` / `fire` / `default`） |
| `palette` | list[[r,g,b]] | 自定义调色盘（2+ 个 RGB 三元组 0-255），覆盖 `color_scheme` |
| `overlay` | object | 叠加效果：`{"effect":"wave","blend":"SCREEN","mix":0.3}` |
| `params` | object | 效果参数微调 |

### 导演模式（Director Mode）

域变换、后处理链、空间遮罩、合成模式和效果变体现在可以通过 JSON 字段直接控制：

| 字段 | 类型 | 说明 |
|------|------|------|
| `transforms` | list[dict] | 域变换链，如 `[{"type":"kaleidoscope","segments":6}]`；参数可为动画规格 |
| `postfx` | list[dict] | 后处理链，如 `[{"type":"vignette","strength":0.5,"pulse_speed":0.5}]` |
| `composition` | string | 合成模式：`blend` / `masked_split` / `radial_masked` / `noise_masked` / `sdf_masked` |
| `mask` | string | 遮罩类型+参数（CLI 格式：`radial:center_x=0.5,radius=0.3`） |
| `variant` | string | 强制效果变体名（如 `warped`、`alien`、`turbulent`） |

不指定时，文法系统根据情绪参数自动选择最优组合。指定时，精确覆盖文法选择。

**GIF/视频动画增强：** 合成层（transforms、PostFX、masks）在动画模式下自动产生帧间变化。Transforms 支持动画 kwargs（旋转、缩放随时间变化），PostFX 支持滚动/脉动/漂移参数，masks 支持 `mask_anim_speed` 控制边界动画。Grammar 根据 energy 自动注入动画参数；Director Mode 也可手动指定。

`params` 字段可用于微调效果的**变形参数**（deformation params），这些参数直接传递给效果：

```json
{"params": {"surface_noise": 0.5, "twist": 1.2}}
{"params": {"self_warp": 0.3, "noise_injection": 0.4}}
{"params": {"distortion": 0.6, "multi_center": 3}}
{"params": {"vertex_noise": 0.4, "morph": 0.7}}
```

可用变形参数因效果而异，详见 [composition.md](composition.md#structural-variants)。

**Seed 提示：** 不要总是使用 `seed: 42`。每个 seed 会产生完全不同的视觉组合（效果、颜色、布局、梯度全部从 seed 程序化生成）。建议省略 `seed` 让 VIZ 自动随机。只在用户要求复现特定结果时才固定 seed。

### 视觉多样性

VIZ v0.8+ 采用程序化生成架构：每个 seed 产生独一无二的调色板、效果组合和后处理管线。emotion 只控制"方向感"（暖/冷、明/暗、快/慢），不决定具体视觉表达。

**获得多样化输出的方式：**

1. **省略 seed** — 最简单。每次调用自动产生全新视觉
2. **使用 `style` 预设** — 在保持情绪方向感的同时锁定视觉性格：
   - `geometric`: 结构化、棱角分明（镜像/万花筒 + 边缘检测）
   - `organic`: 流动、自然（螺旋扭曲 + 暗角）
   - `retro`: 怀旧、像素化（平铺 + 扫描线）
   - `psychedelic`: 迷幻、多彩（万花筒 + 色相偏移）
   - `minimal`: 简洁、克制（阈值/无后处理）
   - `brutal`: 粗犷、强烈（镜像 + 扫描线+阈值）
   - `ethereal`: 梦幻、柔和（螺旋扭曲 + 色相偏移）
   - `glitch`: 数字故障（平铺+镜像 + 像素化+反转）
3. **Director Mode** — 精确控制单个维度（effect / gradient / transforms / postfx）

### 输出控制

| 字段 | 类型 | 默认 | 说明 |
|------|------|------|------|
| `video` | bool | false | 输出 GIF 动画 |
| `duration` | float | 3.0 | GIF 时长（秒） |
| `fps` | int | 15 | 帧率 |
| `variants` | int | 1 | 生成多个变体 |
| `width` | int | 1080 | 输出宽度（120-3840 像素） |
| `height` | int | 1080 | 输出高度（120-3840 像素） |

---

## 情绪系统 (34 种预定义)

情绪不是离散标签，而是 VAD 三维空间中的点：

| 维度 | 范围 | 含义 |
|------|------|------|
| **Valence** | -1 ↔ +1 | 消极 ↔ 积极 |
| **Arousal** | -1 ↔ +1 | 平静 ↔ 激动 |
| **Dominance** | -1 ↔ +1 | 顺从 ↔ 掌控 |

### 可用情绪名称

**高能量正面** (V+, A+):
- `euphoria` — 狂喜 (0.9, 0.85, 0.6)
- `excitement` — 兴奋 (0.62, 0.75, 0.38)
- `joy` — 喜悦 (0.76, 0.48, 0.35)
- `surprise` — 惊喜 (0.4, 0.67, -0.13)
- `awe` — 敬畏 (0.5, 0.55, -0.3)

**低能量正面** (V+, A-):
- `calm` — 平静 (0.3, -0.6, 0.2)
- `serenity` — 安详 (0.5, -0.4, 0.3)
- `love` — 爱 (0.85, 0.35, 0.25)
- `hope` — 希望 (0.55, 0.2, 0.15)
- `trust` — 信任 (0.6, -0.1, 0.4)
- `nostalgia` — 怀旧 (0.2, -0.2, -0.1)
- `contentment` — 满足 (0.45, -0.35, 0.30)
- `gratitude` — 感恩 (0.65, -0.25, 0.15)
- `peace` — 和平 (0.40, -0.55, 0.35)
- `satisfaction` — 满意 (0.55, -0.45, 0.45)

**高能量负面** (V-, A+):
- `panic` — 恐慌 (−0.8, 0.9, −0.6)
- `fear` — 恐惧 (−0.64, 0.72, −0.43)
- `anxiety` — 焦虑 (−0.51, 0.50, −0.33)
- `anger` — 愤怒 (−0.51, 0.42, 0.25)
- `rage` — 狂怒 (−0.70, 0.80, 0.40)
- `volatile` — 动荡 (−0.1, 0.8, −0.2)

**低能量负面** (V-, A-):
- `sadness` — 悲伤 (−0.63, −0.27, −0.33)
- `despair` — 绝望 (−0.8, −0.4, −0.7)
- `melancholy` — 忧郁 (−0.3, −0.3, −0.2)
- `boredom` — 无聊 (−0.2, −0.6, −0.2)
- `resignation` — 认命 (−0.40, −0.50, −0.45)
- `apathy` — 冷漠 (−0.15, −0.70, −0.35)
- `loneliness` — 孤独 (−0.55, −0.45, −0.50)
- `wistfulness` — 惆怅 (−0.20, −0.35, −0.15)

**特殊**:
- `bull` — 牛市 (0.7, 0.5, 0.4)
- `bear` — 熊市 (−0.6, 0.4, −0.3)
- `neutral` — 中性 (0, −0.1, 0)
- `contempt` — 蔑视 (−0.4, 0.1, 0.5)
- `disgust` — 厌恶 (−0.6, 0.35, 0.2)

### 情绪推断优先级

1. `emotion` 字段指定 → 直接使用
2. `vad` 字段指定 → 直接使用 VAD 向量
3. `headline` + `body` 文本 → 关键词匹配推断 VAD
4. 都没有 → 默认 `neutral`

---

## 视觉词汇覆盖 (Vocabulary Overrides)

情感系统自动驱动所有视觉选择（粒子、颜文字、装饰）。AI 可通过 `vocabulary` 字段覆盖任意部分：

```json
{"emotion": "euphoria", "vocabulary": {"particles": "$€¥₿↑↓", "kaomoji_moods": ["euphoria", "excitement"]}}
```

| 字段 | 类型 | 作用 |
|------|------|------|
| `particles` | string | 覆盖粒子字符集 |
| `kaomoji_moods` | list[string] | 覆盖颜文字情绪池（从 `kaomoji_moods` 列表选择） |
| `decoration_chars` | list[string] | 覆盖装饰字符 |

不传 `vocabulary` 时，文法系统根据 VAD 情感向量自动选择最优视觉词汇。

完整可用资产清单可通过 `python3 viz.py capabilities --format json` 查询。

---

## 可用效果 (17 种)

| 效果 | 描述 | 最佳场景 |
|------|------|---------|
| `plasma` | 等离子体干涉波纹 | 高能量情绪 |
| `flame` | Doom 风格火焰 | panic, anger |
| `wave` | 多频率正弦叠加 | 流动感 |
| `moire` | 径向莫尔干涉 | 神秘、迷幻 |
| `sdf_shapes` | 距离场几何形状 | 结构性、现代 |
| `noise_field` | Perlin 噪声场 | 有机、自然 |
| `cppn` | 神经网络图案 | 每个种子独特 |
| `ten_print` | C64 迷宫图案 (10 PRINT) | 复古、怀旧 |
| `game_of_life` | Conway 生命游戏 | 有机复杂性 |
| `donut` | 旋转 3D 甜甜圈 | 未来感、技术 |
| `mod_xor` | 位运算分形图案 | 数学、抽象 |
| `wireframe_cube` | 3D 旋转线框立方体 | 几何、科技 |
| `chroma_spiral` | 色差螺旋 | 迷幻、催眠 |
| `wobbly` | 域扭曲流体 | 梦幻、柔和 |
| `sand_game` | 落沙粒子模拟 | 冥想、平静 |
| `slime_dish` | 黏菌智能体模拟 | 生物、有机 |
| `dyna` | 动态吸引子干涉波 | 动感、活力 |

VIZ 会根据情绪自动选择效果，也可用 `effect` 字段强制指定。

---

## 布局算法 (5 种)

| 布局 | 描述 |
|------|------|
| `random_scatter` | 随机散布 |
| `grid_jitter` | 网格 + 随机偏移 |
| `spiral` | 螺旋排列 |
| `force_directed` | 力导向（互斥） |
| `preset` | 预设位置 |

---

## 装饰风格 (8 种)

`corners` / `edges` / `scattered` / `minimal` / `none` / `frame` / `grid_lines` / `circuit`

---

## ASCII 梯度 (73 种)

**经典 ASCII:** `classic` / `smooth` / `matrix` / `plasma` / `default`

**方块填充:** `blocks` / `blocks_fine` / `blocks_ultra` / `glitch` / `vbar` / `hbar` / `quadrant` / `halves`

**Box-Drawing 线框:** `box_density` / `box_vertical` / `box_cross` / `box_thin` / `box_thin_corner` / `box_thick` / `box_thick_corner` / `box_double` / `box_double_corner` / `box_rounded` / `box_mixed_dh` / `box_mixed_dv` / `box_mixed_a` / `box_mixed_b` / `box_complex_a` / `box_complex_b` / `box_complex_c` / `box_ends` / `box_weight` / `diagonal`

**几何/点阵:** `dots_density` / `geometric` / `braille_density` / `circles` / `circles_half` / `circles_arc` / `squares` / `diamonds` / `triangles` / `quarters_geo` / `squares_fill` / `arrows_sm` / `arrows_lg` / `geo_misc`

**文字/排版:** `punctuation` / `editorial` / `math` / `math_rel` / `brackets` / `greek` / `currency` / `symbols` / `superscript` / `quotes` / `ligature` / `diacritics` / `digits` / `alpha_lower` / `alpha_upper`

**星星/箭头:** `stars_density` / `sparkles` / `arrows_flow` / `arrows_double`

**CP437/杂项:** `cp437_retro` / `misc_symbols`

**混合表现力:** `tech` / `cyber` / `organic` / `noise` / `circuit`

---

## 混合模式 (叠加效果用)

`ADD` / `SCREEN` / `OVERLAY` / `MULTIPLY`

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
}' | python3 viz.py generate --output-dir ./runs/market
```

### 2. 艺术展览

```bash
echo '{
  "headline": "Venice Biennale 2026",
  "emotion": "awe",
  "body": "immersive digital installations"
}' | python3 viz.py generate --output-dir ./runs/art
```

### 3. 恐慌动画

```bash
echo '{
  "headline": "MARKET CRASH",
  "emotion": "panic",
  "video": true,
  "duration": 5,
  "fps": 20
}' | python3 viz.py generate --output-dir ./runs/panic
```

### 4. 直接指定 VAD

```bash
echo '{
  "vad": [0.8, -0.3, 0.5],
  "headline": "Custom Emotion"
}' | python3 viz.py generate --output-dir ./runs/custom-vad
```

### 5. 导演模式：精确控制合成维度

```bash
echo '{
  "emotion": "euphoria",
  "effect": "plasma",
  "variant": "warped",
  "transforms": [{"type": "kaleidoscope", "segments": 6}],
  "postfx": [{"type": "vignette", "strength": 0.5, "pulse_speed": 0.5, "pulse_amp": 0.2}, {"type": "color_shift", "hue_shift": 0.1, "drift_speed": 0.3}],
  "composition": "radial_masked",
  "seed": 100
}' | python3 viz.py generate --output-dir ./runs/director
```

### 8. 动画合成增强（GIF 模式）

```bash
echo '{
  "emotion": "euphoria",
  "video": true,
  "transforms": [{"type": "rotate", "angle": {"base": 0.0, "speed": 0.3, "mode": "linear"}}],
  "postfx": [{"type": "scanlines", "spacing": 4, "darkness": 0.3, "scroll_speed": 2.0}],
  "params": {"mask_anim_speed": 1.0}
}' | python3 viz.py generate --output-dir ./runs/animated-composition
```

### 6. 强制效果 + 叠加

```bash
echo '{
  "emotion": "calm",
  "effect": "noise_field",
  "overlay": {"effect": "wave", "blend": "SCREEN", "mix": 0.2},
  "gradient": "organic"
}' | python3 viz.py generate --output-dir ./runs/overlay
```

### 7. 多变体

```bash
echo '{"emotion": "joy", "variants": 5}' | python3 viz.py generate --output-dir ./runs/variants
# → 5 张不同种子的图片，同一情绪不同视觉组合
```

### 9. 自定义调色盘

```bash
echo '{
  "emotion": "joy",
  "palette": [[255, 0, 0], [255, 255, 0], [0, 255, 0]]
}' | python3 viz.py generate --output-dir ./runs/palette
# → 使用红→黄→绿渐变替代内置颜色方案
```

### 10. 可变分辨率

```bash
# 快速预览 (渲染快 4 倍)
echo '{"emotion": "calm", "width": 540, "height": 540}' | python3 viz.py generate --output-dir ./runs/preview

# 竖版社交媒体 (1080x1920)
echo '{"emotion": "euphoria", "width": 1080, "height": 1920}' | python3 viz.py generate --output-dir ./runs/portrait
```

---

## 输出规格

| 项 | 值 |
|----|------|
| 格式 | PNG (quality=95)、GIF 或 MP4 (via FFmpeg) |
| 尺寸 | 默认 1080 × 1080，可通过 `width`/`height` 调整（120-3840px，支持竖版/横版） |
| 内部渲染 | 自动缩放（~输出 ÷ 6.75，最近邻上采样），背景通过第二渲染通道生成纹理（~750k 种组合） |
| 颜色 | 7 种内置方案 + `palette` 自定义任意调色盘 |
| 输出目录 | 必须通过 CLI `--output-dir` 显式指定 |
| 文件命名 | `viz_{timestamp}_s{seed}.{png\|gif}`，同名 `.json` 保存重放这一张图所需的参数；同一秒内重名时加 `-2`、`-3` |

---

## stdout 输出格式

**成功**:
```json
{
  "status": "ok",
  "results": [
    {"path": "./runs/market/viz_20260203_120000_s42.png", "seed": 42, "format": "png"}
  ],
  "emotion": "euphoria",
  "resolution": [1080, 1080]
}
```

当输入值被截断或钳位时（如 `duration` 超出范围、文本超长），输出包含 `warnings` 列表：
```json
{
  "status": "ok",
  "results": [...],
  "emotion": "joy",
  "resolution": [1080, 1080],
  "warnings": ["duration clamped from 100.0 to 30.0 (range 0.1-30.0)", "headline truncated from 200 to 120 chars"]
}
```

**多变体**:
```json
{
  "status": "ok",
  "results": [
    {"path": "./runs/market/viz_20260203_120000_s42_v0.png", "seed": 42, "format": "png"},
    {"path": "./runs/market/viz_20260203_120000_s43_v1.png", "seed": 43, "format": "png"},
    {"path": "./runs/market/viz_20260203_120000_s44_v2.png", "seed": 44, "format": "png"}
  ],
  "emotion": "joy"
}
```

**错误**（exit code 1）:
```json
{"status": "error", "message": "Invalid seed: expected an integer, got 'abc'"}
```

所有错误路径（包括命令行参数写错）均以 exit code 1 退出，并在 stdout 输出结构化 JSON 错误。调用方应同时检查 exit code 和 `status` 字段。进度和 traceback 只写到 stderr，stdout 整个就是一个 JSON，可以直接解析。

---

## 能力查询

AI 可随时查询 VIZ 的完整能力：

```bash
python3 viz.py capabilities --format json
```

返回所有可用情绪、效果、颜文字情绪、颜色方案、布局、装饰、梯度、输入输出 schema。

---

## CLI 参数 (备选)

stdin JSON 是首选，但 CLI 参数也可用（会覆盖 stdin 同名值）：

```bash
python3 viz.py generate --emotion panic --headline "CRASH" --video --seed 42 --output-dir ./runs/panic
```

输入 JSON 的三种来源：

| 写法 | 行为 |
|------|------|
| 不加 `--input` | 自动检测 stdin。管道打开后最多等 3 秒，数据一旦开始到达就读到结束；一直没有数据则忽略 stdin，并在 `warnings` 里说明 |
| `--input -` | 一直等 stdin 读完，适合上游要跑很久的管道 |
| `--input file.json` | 从文件读，不碰 stdin |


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
├── README.md             # 安装说明
└── references/           # 详细参考（按需加载）
    ├── EMOTIONS.md       # 34 种情绪的 VAD 值
    ├── EFFECTS.md        # 17 种效果及参数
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
