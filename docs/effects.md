# Effects System

程序化效果系统，通过 `pre() → main(x, y) → post()` 三阶段协议生成 ASCII 纹理。

这里讲每个效果怎么算出来。参数名、默认值和范围只写在一处：[EFFECTS.md](../skills/viz-ascii-art/references/EFFECTS.md)，测试会核对它和代码一致。

## Effect Protocol

所有效果继承 `BaseEffect`（`procedural/effects/base.py`），实现三个方法：

```python
class BaseEffect:
    def pre(self, ctx: Context, buffer: Buffer) -> dict:
        """预处理：初始化状态（噪声、热量图等），返回 state 字典"""

    def main(self, x: int, y: int, ctx: Context, state: dict) -> Cell:
        """逐像素渲染：返回 Cell(char_idx, fg, bg)"""

    def post(self, ctx: Context, buffer: Buffer, state: dict) -> None:
        """后处理：对整个 buffer 做全局操作（当前所有效果为空）"""
```

- `char_idx`：0-9 整数，渲染器通过 `char_idx / 9.0` 归一化后映射到 ASCII 字符梯度
- `fg`：前景色 `(r, g, b)` 元组，0-255
- `bg`：背景色，`None` 表示透明

## Effect Registry

`procedural/effects/__init__.py` 维护全局注册表：

```python
EFFECT_REGISTRY = {
    'plasma':          PlasmaEffect,
    'flame':           DoomFlameEffect,
    'sdf_shapes':      SDFShapesEffect,
    'noise_field':     NoiseFieldEffect,
    'wave':            WaveEffect,
    'moire':           MoireEffect,
    'cppn':            CPPNEffect,
    'ten_print':       TenPrintEffect,
    'game_of_life':    GameOfLifeEffect,
    'donut':           DonutEffect,
    'mod_xor':         ModXorEffect,
    'wireframe_cube':  WireframeCubeEffect,
    'chroma_spiral':   ChromaSpiralEffect,
    'wobbly':          WobblyEffect,
    'sand_game':       SandGameEffect,
    'slime_dish':      SlimeDishEffect,
    'dyna':            DynaEffect,
}

effect = get_effect('plasma')  # 工厂函数，返回实例
```

## 基础效果（1-7）

### 1. PlasmaEffect (`procedural/effects/plasma.py`)

等离子体干涉图案 — 四层正弦波叠加产生旋转、脉动的连续梯度。

**算法：**
1. 旋转波：`sin(dot(coord, direction) * freq + t)` — 方向随时间旋转
2. 径向波：`cos(distance_from_center * freq + t * 0.7)` — 同心环
3. 网格波：`(sin(u * freq + t) + sin(v * 1.3 * freq + t * 0.7)) / 2` — 正交干涉
4. 对角波：`sin(sqrt(u² + v²) * 1.5 * freq + t * 1.2)` — 距离场

坐标 `u`、`v` 从 0 到 1，`freq = frequency * 160`，所以图案与分辨率无关。最终值 = 四层之和 / 2.7，归一化并截断到 [0, 1]。

**参数：** [plasma](../skills/viz-ascii-art/references/EFFECTS.md#plasma)

**默认配色：** `"plasma"`（彩虹色系）

---

### 2. DoomFlameEffect (`procedural/effects/flame.py`)

经典 Doom 风格火焰 — 热量从底部生成，向上传播并随机衰减。

**算法：**
1. **底部生成：** `(10 + noise(x * 0.05, t) * 30 + noise(x * 0.4, time * 6) * 10) * intensity`，上限 50
2. **向上传播：** 从底到顶逐行计算，每格从下方一行取样（带 ±1 水平随机偏移）
3. **随机衰减：** 每行减去 `(0.5 到 2.5 的随机数) * 40 / height`，火焰占画面的比例与分辨率无关

每一帧都完整计算一遍，静态图就是一团完整的火。偏移和衰减用的随机行随时间向上滚动，每秒走画面高度的 3/8，所以动图里火舌往上窜，速度与 fps 无关。

**参数：** [flame](../skills/viz-ascii-art/references/EFFECTS.md#flame)

**默认配色：** `"heat"`（黑 → 深红 → 红 → 橙 → 黄 → 白）

---

### 3. WaveEffect (`procedural/effects/wave.py`)

多频率正弦波叠加 — 类似水面波纹或声波干涉。

**算法：**
- 对每个波 `i`：`freq_i = frequency * (1 + i * 0.4)`
- 叠加：`wave_sum = Σ sin(y * freq_i + t * speed_i) * amplitude`
- 按 `wave_count` 归一化到 [0, 1]，超出的部分截断

以 Y 轴为主方向，产生水平波纹效果。

**参数：** [wave](../skills/viz-ascii-art/references/EFFECTS.md#wave)

---

### 4. MoireEffect (`procedural/effects/moire.py`)

莫尔干涉图案 — 两个径向/角度波场的乘积产生拍频图案。

**算法：**
- 场 A：`cos(atan2(dy_a, dx_a) * freq_a + t * speed_a)`
- 场 B：`cos(atan2(dy_b, dx_b) * freq_b + t * speed_b)`
- 干涉：`value = (wave_a × wave_b + 1) / 2`

使用互质频率（如 8 和 13）避免周期性重复。

**参数：** [moire](../skills/viz-ascii-art/references/EFFECTS.md#moire)

**默认配色：** `"rainbow"`

---

### 5. SDFShapesEffect (`procedural/effects/sdf_shapes.py`)

SDF（有符号距离场）几何体 — 多个圆、方块、圆环或十字的平滑混合。

**算法：**
1. 随机生成形状位置和半径
2. 逐像素计算 SDF 距离（circle: `length(p - center) - radius`）
3. 平滑并集：`op_smooth_union(d, d_shape, smoothness)` 迭代混合
4. 映射：`value = clamp(1.0 - distance * 5.0, 0, 1)` — 内部亮，外部暗

**参数：** [sdf_shapes](../skills/viz-ascii-art/references/EFFECTS.md#sdf_shapes)

**默认配色：** `"plasma"`

---

### 6. NoiseFieldEffect (`procedural/effects/noise_field.py`)

噪声场可视化 — 支持 FBM（分形布朗运动）和湍流模式。

**三种模式：**
1. **单层噪声** (`octaves=1`)：`noise(nx, ny)` — 平滑斑块
2. **FBM 模式**：多层叠加，频率递增、振幅递减 — 分形细节
3. **湍流模式** (`turbulence=True`，`octaves` 至少为 2)：取绝对值 — 火焰/烟雾效果

**参数：** [noise_field](../skills/viz-ascii-art/references/EFFECTS.md#noise_field)

**默认配色：** 湍流时 `"fire"`，否则 `"plasma"`

---

### 7. CPPNEffect (`procedural/flexible/cppn.py`)

CPPN（组合模式生成网络）— 随机神经网络产生无限图案变化。

**网络架构：**
- 输入：`[x_norm, y_norm, radius, bias, time_sin, time_cos]`
- 隐藏层：2-5 层 × 4-16 神经元/层
- 输出：4 维 `[char_idx, color1, color2, color3]`
- 激活函数：sin, cos, tanh, abs, identity, gaussian, sigmoid, sin_abs（每层随机选择）

不需要训练，纯函数映射 `(x, y) → 图案`。不同种子产生完全不同的视觉效果。

**参数：** [cppn](../skills/viz-ascii-art/references/EFFECTS.md#cppn)

直接用 `Engine` 时，网络在构造时就定下来：用 `CPPNEffect.from_params(params, seed)`。`get_effect('cppn')` 总是同一个网络（种子 42），不看 `ctx.seed` 和 `ctx.params` 里的网络参数。

**默认配色：** 网络自己输出颜色。指定 `color_scheme` 或 `palette` 时从中取色。

---

## 扩展效果（8-17）

### 8. TenPrintEffect (`procedural/effects/ten_print.py`)

经典 Commodore 64 迷宫 — `10 PRINT CHR$(205.5+RND(1)); : GOTO 10` 的 ASCII 实现。

**算法：**
1. 屏幕分割为 `cell_size × cell_size` 网格
2. ValueNoise 为每个网格单元选择 `/` 或 `\` 对角线
3. 逐像素计算到对角线距离，映射为亮度
4. 列方向时间偏移实现滚动动画

**参数：** [ten_print](../skills/viz-ascii-art/references/EFFECTS.md#ten_print)

**默认配色：** `"matrix"`

---

### 9. GameOfLifeEffect (`procedural/effects/game_of_life.py`)

Conway 生命游戏 — B3/S23 规则细胞自动机，追踪存活年龄映射颜色亮度。

**算法：**
1. 随机撒下初始细胞，平均密度是 `density`，疏密由 ValueNoise 决定
2. 先推进两秒的代数（最多 30 代），第一帧就是演化后的图案；之后按时间推进（B3/S23 规则，环形拓扑）
3. 存活细胞年龄递增 → 年龄越大字符越亮
4. 死亡细胞周围有微弱辉光（基于邻居数）

**参数：** [game_of_life](../skills/viz-ascii-art/references/EFFECTS.md#game_of_life)

**默认配色：** `"matrix"`

---

### 10. DonutEffect (`procedural/effects/donut.py`)

旋转甜甜圈 — 经典 `donut.c` 算法的 ASCII 缓冲区实现。

**算法：**
1. pre() 遍历环面参数空间 (theta × phi)，采样密度随投影大小变化，近处的采样点画成小块，再补上剩下的小孔，任何分辨率和形状下表面都是实心的
2. 3D 旋转变换（绕 X、Z 轴）+ 透视投影到 2D
3. Z-buffer 去遮挡，表面法线点积光源方向 → 亮度
4. main() 查表输出字符和颜色

**参数：** [donut](../skills/viz-ascii-art/references/EFFECTS.md#donut)

**默认配色：** `"heat"`

---

### 11. ModXorEffect (`procedural/effects/mod_xor.py`)

模运算/异或分形 — 整数位运算产生自相似分形图案（如 Sierpinski 三角形）。

**算法：**
- 核心：`(x OP y) % modulus`，OP 为 XOR/AND/OR
- 多层叠加：每层不同模数偏移 `modulus + layer * 7`
- 时间偏移坐标实现滚动动画

**参数：** [mod_xor](../skills/viz-ascii-art/references/EFFECTS.md#mod_xor)

**默认配色：** `"rainbow"`

---

### 12. WireframeCubeEffect (`procedural/effects/wireframe_cube.py`)

3D 线框立方体 — 距离场渲染旋转线框几何体。

**算法：**
1. 8 个顶点经三轴旋转 → 透视投影到 2D
2. 逐像素计算到 12 条投影棱的最小 SDF 距离
3. 距离 < thickness 为全亮，之后按距离衰减

**参数：** [wireframe_cube](../skills/viz-ascii-art/references/EFFECTS.md#wireframe_cube)

**默认配色：** `"cool"`

---

### 13. ChromaSpiralEffect (`procedural/effects/chroma_spiral.py`)

色差螺旋 — 极坐标螺旋加 RGB 通道色差分离。

**算法：**
1. 坐标转极坐标 `(radius, angle)`
2. 螺旋值：`fract(angle/TAU * arms + radius * tightness * 10 + t)`，`radius` 以短边的一半为 1
3. RGB 三通道各施加不同半径/角度偏移 → 色差效果
4. Smoothstep 曲线锐化过渡

**参数：** [chroma_spiral](../skills/viz-ascii-art/references/EFFECTS.md#chroma_spiral)

**默认配色：** 三个通道各自计算，所以有色差。指定配色或调色板时，先取三个通道的平均值，再从中取一个颜色，没有色差

---

### 14. WobblyEffect (`procedural/effects/wobbly.py`)

域扭曲 — 迭代噪声位移产生有机流体扭曲（参考 Inigo Quilez warp 技术）。

**算法：**
1. 格子坐标（不归一化）乘以 `warp_freq`，所以图案随输出尺寸变化
2. 迭代 `iterations` 次：用两个独立噪声实例采样 (dx, dy) 位移
3. 累加位移 `px += dx * warp_amount`
4. 在扭曲后的坐标处采样 FBM 噪声（3 层）得到最终值

**参数：** [wobbly](../skills/viz-ascii-art/references/EFFECTS.md#wobbly)

**默认配色：** `"ocean"`

---

### 15. SandGameEffect (`procedural/effects/sand_game.py`)

落沙游戏 — 粒子下落与堆积模拟。

**算法：**
1. 开始时底部已有起伏的沙堆，空中有正在下落的沙粒，静态图也有内容
2. 每秒 15 步，每步在顶行随机生成粒子（合计 `spawn_rate` 概率）
3. 从底向上扫描，随机化水平顺序避免方向偏差
4. 物理规则：下方空 → 直落；下方占 → 尝试左下/右下滑落；全堵 → 静止
5. 顶部落下多少，底部就漏掉多少，沙堆不会填满画面
6. 粒子类型决定颜色（暖沙/红沙/蓝灰三种）

**参数：** [sand_game](../skills/viz-ascii-art/references/EFFECTS.md#sand_game)

**默认配色：** 固定三种沙色（暖沙/红沙/蓝灰）；有调色板时颜色随高度沿调色板变化，每种沙粒再错开 0.3

---

### 16. SlimeDishEffect (`procedural/effects/slime_dish.py`)

黏菌模拟 — Physarum 多头绒泡菌的代理模拟，产生有机分支网络。

**算法：**
1. N 个代理各有位置和朝向角
2. 每步：感知前方三方向（前、左前、右前）化学轨迹浓度 → 转向信号最强方向 → 前进 → 沉积
3. 轨迹地图：3×3 均值模糊扩散 + 衰减率衰减
4. 轨迹浓度映射到字符密度和颜色

先推进一秒让网络成形，之后每秒推进 15 次、每次 `speed` 步，速度与 fps 无关。

**参数：** [slime_dish](../skills/viz-ascii-art/references/EFFECTS.md#slime_dish)

**默认配色：** `"cool"`

---

### 17. DynaEffect (`procedural/effects/dyna.py`)

动态吸引子波干涉 — 多个运动吸引子产生正弦波叠加干涉图案。

**算法：**
1. N 个吸引子各有位置和速度，在画布内弹跳或环绕移动
2. 每像素：计算到所有吸引子的距离
3. 叠加 `sin(distance * frequency * 6 * TAU / 短边)` 得到干涉值
4. 归一化到 [0, 1] 映射字符和颜色

**参数：** [dyna](../skills/viz-ascii-art/references/EFFECTS.md#dyna)

**默认配色：** `"plasma"`

---

## 效果组合（CompositeEffect）

`procedural/compositor.py` 提供效果叠加：

```python
from procedural.compositor import BlendMode, CompositeEffect
from procedural.effects import PlasmaEffect, WaveEffect

composite = CompositeEffect(
    effect_a=PlasmaEffect(),
    effect_b=WaveEffect(),
    mode=BlendMode.SCREEN,
    mix=0.5
)
```

四种 `BlendMode` 的公式见 [composition.md](composition.md#blendmode)，`mix` 控制 effect_b 的不透明度（0.0-1.0）。

两个效果的参数互不影响：effect_a 读 `ctx.params`，effect_b 只读 `ctx.params["_overlay_params"]`。柔性管线总会设置这个键；自己用 `Engine` 时要传它（可以是 `{}`），没有这个键时两个效果共用 `ctx.params`。

### MaskedCompositeEffect（遮罩合成）

`procedural/compositor.py` 同时提供 `MaskedCompositeEffect`，使用空间遮罩（`procedural/masks.py`）在不同区域混合两个效果：

```python
from procedural.compositor import MaskedCompositeEffect
from procedural.effects import PlasmaEffect, WaveEffect
from procedural.masks import RadialMask

masked = MaskedCompositeEffect(
    effect_a=PlasmaEffect(),
    effect_b=WaveEffect(),
    mask=RadialMask(),
    threshold=0.5,
    softness=0.2,
)
```

遮罩的 `char_idx` 0-9 表示偏向哪个效果（0 = effect_a，9 = effect_b）。合成时再按 `threshold` 和 `softness` 做一次 smoothstep，得到最终的混合权重，所以过渡带比遮罩本身窄。详见 [composition.md](composition.md)。

---

## 颜色集成

`resolve_color()` 按这个顺序取色：

1. **调色板**：`ctx.params["_palette"]`。柔性管线总会设置它：默认是按 seed 生成的 16 色，`color_scheme` 指定的方案和用户的 `palette` 也以这种形式传入。背景填充有自己的一套按 seed 生成的颜色，`cppn` 默认用网络自己算出的颜色；指定了 `color_scheme` 或 `palette` 时，它们也跟着换。
2. **连续色温**：`value_to_color_continuous(value, warmth, saturation)`，`ctx.params` 有 `warmth` 时使用。
3. **命名方案**：`value_to_color(value, scheme_name)`，支持 `heat`, `rainbow`, `cool`, `matrix`, `plasma`, `ocean`, `fire`。

上面各效果的“默认配色”是第 3 种，只在直接用 `Engine` 渲染、没有传调色板时出现。

每个方案的渐变见 [VISUAL_OPTIONS.md](../skills/viz-ascii-art/references/VISUAL_OPTIONS.md#color-schemes-8)。

---

## See Also

- [composition.md](composition.md) — 域变换、空间遮罩、PostFX 链、背景填充的原理
- [flexible.md](flexible.md) — 柔性输出系统（文法、管线、SceneSpec）
