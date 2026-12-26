# Effect Composition System（效果合成系统）

这里讲合成系统怎么工作。变换、后处理、遮罩、变体的名称、参数、默认值和范围只写在一处：[COMPOSITION.md](../skills/viz-ascii-art/references/COMPOSITION.md)，测试会核对它和代码一致。

效果合成系统为视觉输出提供四层可组合的结构变换，将基础效果从有限集合扩展到无限连续的视觉空间。

The composition system provides four composable layers of structural transformation, expanding the base effect set from a finite collection into an infinite continuous visual space.

```
                        ┌─────────────────────────┐
                        │   Base Effect (17 种)    │
                        │   procedural/effects/    │
                        └────────────┬────────────┘
                                     │
                   ┌─────────────────┼─────────────────┐
                   ▼                 ▼                   ▼
          ┌────────────────┐ ┌──────────────┐ ┌──────────────────┐
          │ Structural     │ │ Composition  │ │ Domain           │
          │ Variants       │ │ (Blend/Mask) │ │ Transforms       │
          │ variants.py    │ │ compositor.py│ │ transforms.py    │
          └────────────────┘ │ masks.py     │ └──────────────────┘
                             └──────────────┘
                                     │
                                     ▼
                        ┌─────────────────────────┐
                        │   PostFX Chain           │
                        │   postfx.py              │
                        └────────────┬────────────┘
                                     │
                                     ▼
                        ┌─────────────────────────┐
                        │   bg_fill 第二渲染通道    │
                        │   procedural/bg_fill.py  │
                        │   (~160k 纹理组合)       │
                        └────────────┬────────────┘
                                     │
                                     ▼
                        ┌─────────────────────────┐
                        │   160x160 Buffer         │
                        │   → buffer_to_image()    │
                        │   或 draw_characters()   │
                        └─────────────────────────┘
```

**Five-Layer Architecture:**

1. **Structural Variants** — 基础效果的命名参数预设，提供离散结构变化
2. **Composition** — 双效果混合（BlendMode）或空间遮罩合成（MaskedCompositeEffect）
3. **Domain Transforms** — UV 坐标变换链（镜像、平铺、万花筒等）
4. **PostFX Chain** — 缓冲区级后处理（暗角、扫描线、边缘检测等）
5. **Background Fill** — 第二渲染通道，填充 `bg=None` cell

每层独立概率启用，层间可自由组合。

---

## 1. Domain Transforms（域变换）

`procedural/transforms.py`

坐标变换函数将像素坐标归一化为 UV `[0,1]` 后做几何变换，再转回像素坐标传给内部效果的 `main()` 方法。坐标按列表顺序依次变换，所以画面上列表里的第一个变换在最外层：`[tile, kaleidoscope]` 是一格格的万花筒，`[kaleidoscope, tile]` 是把平铺图案放进一个万花筒。

注册表是 `TRANSFORM_REGISTRY`，共 9 种，[名称和参数](../skills/viz-ascii-art/references/COMPOSITION.md#domain-transforms-9-auto-selected)。

### Animated Kwargs

变换参数支持时间驱动动画（GIF/视频模式）。普通标量值原样传递；动画规格 dict 在每帧根据 `ctx.time` 求值。

三种模式 `linear` / `oscillate` / `ping_pong` 的[公式](../skills/viz-ascii-art/references/COMPOSITION.md#animated-params)。

`_resolve_animated_kwargs(kwargs, time)` 保证 time=0.0（静态 PNG）时输出与传统方式完全一致。

---

## 2. Spatial Masks（空间遮罩）

`procedural/masks.py`

空间遮罩决定双效果合成时每个像素偏向哪个效果。`char_idx` 0 = effect_a，9 = effect_b。`MaskedCompositeEffect` 再按 `threshold` 和 `softness` 做一次 smoothstep 得到最终的混合权重，所以过渡带比遮罩本身窄。

变换包在合成之后，所以会连遮罩的边界一起变形。

注册表是 `MASK_REGISTRY`，共 6 种，[名称、参数和默认值](../skills/viz-ascii-art/references/COMPOSITION.md#spatial-masks-6-auto-selected)。`mask` 字段和 `--mask` 里的参数名不带前缀，传到遮罩类时加上 `mask_`（`MASK_PARAMS`）。

明确指定 `mask` 时，没写的参数用默认值。`softness` 例外：遮罩本身用它的默认值，合成那一步用 0.2。只指定 `composition` 时，遮罩参数由文法按 seed 生成。

`mask_anim_speed > 0` 且 `ctx.time > 0` 时边界会动，写法是 `"mask": "radial:radius=0.4,anim_speed=1.0"`。

---

## 3. PostFX Chain（后处理特效链）

`procedural/postfx.py`

缓冲区级别的后处理效果，在 `effect.post()` 之后、`buffer_to_image()` 之前执行。操作 Cell 网格（不是像素图像）。

注册表是 `POSTFX_REGISTRY`，共 7 种，其中 4 种支持时间动画，[名称和参数](../skills/viz-ascii-art/references/COMPOSITION.md#postfx-chain-7-auto-selected)。链内顺序有意义。

### 输出滤镜

放大到输出尺寸后，还会加一次 `sharpen` / `blur` / `detail` / `none` 滤镜和对比度调整。滤镜由文法按 seed 选择，没有对应的输入字段。

---

## 4. Structural Variants（结构变体）

`procedural/effects/variants.py`

为基础效果提供命名参数预设。文法系统按权重选择变体，然后在范围内均匀采样具体参数值。共 17 个效果，合计 86 个命名变体。

[变体名称](../skills/viz-ascii-art/references/COMPOSITION.md#structural-variants-86-named-auto-selected)。变体只是一组参数范围，`params` 里给的值优先于变体的值。

---

## 5. Background Fill — 第二渲染通道

`procedural/bg_fill.py`

在主 buffer 渲染完成后（PostFX 链之后），对 `bg=None` 的 cell 执行第二渲染通道填充背景色。复用系统的全部组件：effects、variants、transforms、PostFX、masks、color schemes。

### bg_fill 流程

1. 从 13 个候选 effect 中选择（排除重量级：game_of_life / sand_game / slime_dish / dyna）
2. （可选）用 TransformedEffect 包装 0~2 个 transform
3. 创建临时 buffer + 临时 Context（seed ^ 0xBF11 确保与前景不同）
4. 跑 effect.pre() + 逐像素 main() 填充临时 buffer
5. （可选）施加 0~1 个 PostFX
6. （可选）mask 空间调制
7. char_idx → 归一化 → 从背景自己的调色板取色（指定了 `color_scheme` 或 `palette` 时用指定的颜色）→ 压暗到 10%-55%（按 seed）→ 与 fg 暗色按 8:2 混合 → cell.bg

### 组合空间

13 种效果共 64 个变体 x 46 种变换组合（0-2 个）x 8 种 PostFX 选择（含不用）x 7 种遮罩选择（含不用）≈ 16 万种离散组合。参数和配色都是连续的，配色每个 seed 单独生成。

---

## 6. Composition Modes（合成模式）

`procedural/compositor.py`

文法选了叠加效果（overlay）时，五种[合成模式](../skills/viz-ascii-art/references/COMPOSITION.md#composition-modes-5-auto-selected-or-via-composition-field)之一决定两个效果怎么合到一起：`blend` 用 `CompositeEffect`，其余四种用 `MaskedCompositeEffect`，各配自己的遮罩类型（`grammar.py` 的 `COMPOSITION_MASKS`）。

叠加效果有自己的参数，不会读到主效果的 `params`。`params` 只作用于主效果。

### BlendMode

| BlendMode | 公式 | 视觉效果 |
|-----------|------|----------|
| `ADD` | `min(255, c1 + c2)` | 叠亮 |
| `MULTIPLY` | `c1 * c2 / 255` | 叠暗 |
| `SCREEN` | `255 - (255-c1)(255-c2)/255` | 明亮混合 |
| `OVERLAY` | 按通道条件混合 | 对比增强 |

`mix` 参数 (0.0-1.0) 控制 effect_b 的不透明度。

---

## 7. Grammar Integration（文法集成）

`procedural/flexible/grammar.py`

v0.8.0 Grammar 采用近均匀随机生成。效果、变换、后处理、蒙版等离散选择全部接近等概率，情绪参数仅提供 ≤20% 的轻微偏移。

**v0.8.0 生成机制：**
- 效果选择：17 种效果近均匀随机（`_biased_choice`，情绪偏移 ≤20%）
- 域变换：随机 0-3 个，从 9 种中均匀选取
- PostFX 链：随机 0-3 个，从 7 种中均匀选取（允许空链）
- 叠加效果：`overlay_chance = 0.45 + energy * 0.35`，overlay_mix 范围 0.05-0.95
- 调色板：程序化生成，每个 seed 独特的 16 色调色板
- 后处理滤镜：sharpen / blur / detail / none 随机选择

---

## 8. Combinatorial Impact

### 综合估算

```
17 基础效果，共 86 个结构变体（含连续参数采样）
  x 64 种 PostFX 组合（7 种里取 0-3 个）
  x 9 域变换类型（含连续参数）
  x 5 合成模式
  x 6 空间遮罩类型（含连续参数）
  x 5 布局算法
  x 73 ASCII 梯度
  x 8 装饰风格
  x 13 bg_fill effect（含变体 + 连续参数）
  x 46 种 bg_fill 变换组合（0-2 个）
  x 8 种 bg_fill PostFX 选择（含不用）
  x 7 种 bg_fill 遮罩选择（含不用）
  x 程序化调色板（每 seed 独特 16 色）
≈ 连续无限的视觉空间
```

每个 seed 程序化生成独特调色板，加上所有层的连续参数采样，实际视觉变化空间是连续无限的。Grammar 使用近均匀随机选择，情绪仅提供方向性偏移。
