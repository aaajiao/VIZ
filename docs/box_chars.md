# Box-Drawing & Semigraphic Character System（制图符号与半图形字符系统）

Unicode 制图符号和半图形字符库，穿透整个管线——从底层 ASCII 梯度到精灵装饰到粒子效果。

## 设计背景

传统 ASCII 艺术依赖有限的可打印字符（`" .:-=+*#%@"`），表现力受限。Unicode 提供了丰富的制图和几何字符：

| Unicode 区块 | 范围 | 用途 |
|---|---|---|
| Box Drawing | U+2500-U+257F | 线条、角落、交叉、T 形接头 |
| Block Elements | U+2580-U+259F | 半方块、阴影、填充 |
| Geometric Shapes | U+25A0-U+25FF | 圆、方、三角、菱形 |
| Braille Patterns | U+2800-U+28FF | 2x4 点阵（256 级密度） |
| Misc Symbols | 散布 | 箭头、星号、数学符号 |

参考资源：
- [Box-drawing characters (Wikipedia)](https://en.wikipedia.org/wiki/Box-drawing_characters)
- [play.ertdfgcvb.xyz](https://play.ertdfgcvb.xyz/abc.html) — character set philosophy
- CP437 / PETSCII semigraphics tradition

---

## 文件结构

| 文件 | 职责 |
|---|---|
| `lib/box_chars.py` | 中央字符库：字符集、梯度、边框（**唯一数据源**） |
| `procedural/palette.py` | 从 box_chars 导入 `GRADIENTS` 为 `ASCII_GRADIENTS`，提供颜色函数 |
| `procedural/flexible/grammar.py` | 从 box_chars 导入 `CHARSETS`/`BORDER_SETS`，文法规则中的字符选择 |
| `procedural/flexible/decorations.py` | 装饰精灵（frame、grid_lines、circuit 等） |

---

## 1. 字符集（CHARSETS）

`lib/box_chars.py` 定义 37 个命名字符集，按视觉语义分类。一个例子从每类：

| 类别 | 示例名称 | 字符示例 |
|---|---|---|
| Box Drawing 线条 | `box_light` | `─│┌┐└┘├┤┬┴┼` |
| Block Elements | `blocks_full` | `░▒▓█` |
| Geometric Shapes | `geometric_filled` | `■▪▮●▲▼◆` |
| Braille/Dots | `braille` | `⠀⠁⠂⠃⠄⠅⠆⠇⡀⡁...⣿` |
| Typography | `math_operators` | `±×÷∓∞≈≠≤≥≡∝∑∏∫` |
| Mixed | `cp437_box` | 完整 CP437 制图符号 |

```python
from lib.box_chars import CHARSETS
chars = CHARSETS["box_light"]   # -> "─│┌┐└┘├┤┬┴┼"
```

全部 37 个字符集见 `lib/box_chars.py`。

---

## 2. 密度梯度（GRADIENTS）

从空/稀疏到密/实的字符序列，用于 `char_at_value()` 映射。字符按随包字体里的实际墨量排序，所以值越大画面越亮。共 73 种梯度（含 default 别名），覆盖 450+ 个 Unicode 字符。

### char_idx 到字符的映射

渲染时，`renderer.py` 的 `char_at_value(value, gradient_name)` 将 0.0-1.0 的值映射到梯度中的字符：

```python
# value=0.0 -> 空格 (空)
# value=0.5 -> 中间字符
# value=1.0 -> 最密字符 (█ 或 ⣿)
char = gradient[int(value * (len(gradient) - 1))]
```

### 梯度分类示例

| 类别 | 数量 | 示例名称 | 示例梯度 |
|---|---|---|---|
| 经典 ASCII | 5 | `classic` | ` .-:=+*%#@` |
| 方块填充 | 8 | `blocks` | ` ░▒▓█` |
| Box-Drawing | 20 | `box_density` | ` ·┈┄─━░▒▓█` |
| 几何/点阵 | 14 | `braille_density` | ` ⠁⠃⠇⡇⣇⣧⣷⣿` |
| 文字/排版 | 15 | `punctuation` | ` .',:";¡!¿?*%‰&#@█` |
| 星星/箭头 | 4 | `arrows_flow` | ` ·←→↗↘↔↑↓↕█` |
| CP437/其他符号 | 2 | `cp437_retro` | ` ·►◄♪•☼♦♣♫♠♥◘█` |
| 混合表现力 | 5 | `cyber` | ` ·-=≡░▒▓█` |

全部名称见 [VISUAL_OPTIONS.md](../skills/viz-ascii-art/references/VISUAL_OPTIONS.md#ascii-gradients-73)。

### 在管线中的使用

梯度由 `grammar.py` 的 `_choose_gradient()` 从全部 73 种里均匀随机选择。

也可通过 Director Mode（CLI `--gradient` 或 JSON `gradient` 字段）精确指定。

### 看得清字符的画法

默认画法里每个字符只占一个像素，再放大成色块，梯度只影响明暗。给了 `char_size` 时改由 `renderer.py` 的 `draw_characters()` 画：

1. 场景照常渲染成 Buffer（1080 像素时是 160×160），再按面积平均到字符网格上，所以构图和默认画法一样。颜色按墨量加权，空白格的颜色不会混进来。
2. 半角字符的格子是 1:2。梯度里有全角字形时（`stars_density`、`sparkles`、`misc_symbols`、`geo_misc`）用正方形格子，半角字符写两遍填满。
3. 不用梯度末尾的实心块 `█`，因为它没有字形可看。
4. 每个字符都比自己的格子亮一截，很暗的画面里也看得见；整体明暗层次不变。
5. 脸、文字和装饰下面的格子不画字符。

取值和用法见 [VISUAL_OPTIONS.md](../skills/viz-ascii-art/references/VISUAL_OPTIONS.md#readable-characters)。

---

## 3. 边框字符集（BORDER_SETS）

完整的矩形边框绘制所需字符，含 11 个键位（tl, tr, bl, br, h, v, lt, rt, tt, bt, cross）。

### 6 种边框风格

| 风格 | 角 | 水平 | 垂直 | 交叉 |
|---|---|---|---|---|
| `light` | `┌┐└┘` | `─` | `│` | `┼` |
| `heavy` | `┏┓┗┛` | `━` | `┃` | `╋` |
| `double` | `╔╗╚╝` | `═` | `║` | `╬` |
| `round` | `╭╮╰╯` | `─` | `│` | `┼` |
| `dash_light` | `┌┐└┘` | `┄` | `┆` | `┼` |
| `dash_heavy` | `┏┓┗┛` | `┅` | `┇` | `╋` |

```python
from lib.box_chars import get_border_set
bs = get_border_set("double")
# -> {"h": "═", "v": "║", "tl": "╔", "tr": "╗", ...}
```

---

## 4. 装饰与粒子

Grammar 从 `CHARSETS`/`BORDER_SETS` 构建装饰字符池和粒子字符池：

- **装饰字符** (`_choose_decoration_chars()`): 8 个池共 51 种组合，energy 和 warmth 影响选到各个池的概率
- **粒子字符** (`_choose_particle_chars()`): 7 个池共 30 组字符（经典/几何/box/方块/盲文/星星/箭头），同样受 energy 和 warmth 影响
