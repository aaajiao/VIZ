# Kaomoji System（颜文字系统）

330 颜文字库，22 种情绪分类，支持情感驱动的自动选取和动画渲染。

## 文件结构

| 文件 | 职责 |
|------|------|
| `lib/kaomoji_data.py` | 数据源：22 类 × 15 面孔 + 多行版本 |
| `lib/kaomoji.py` | 按情绪选脸：`pick_kaomoji()` |
| `lib/text.py` | 绘制：描边、发光、缩放 |
| `procedural/layers.py` | 精灵动画：KaomojiSprite 类 |
| `procedural/flexible/pipeline.py` | 情绪选取：VAD → mood |

---

## 情绪分类（22 类）

### 正面情绪（6 类，各 15 面孔）

| 类别 | 示例 |
|------|------|
| `happy` | `(^o^)` `(◠‿◠)` `(^_^)` |
| `euphoria` | `\(^o^)/` `(≧▽≦)` `\(≧∇≦)/` |
| `excitement` | `(*^_^*)` `(^_^)v` `` (๑´ڡ`๑) `` |
| `love` | `(♡˙︶˙♡)` `(´,,•ω•,,)♡` `(◕‿◕)♡` |
| `proud` | `(•̀ᴗ•́)و` `(ง •̀_•́)ง` `` (`・ω・´) `` |
| `relaxed` | `` (´ー`) `` `(￣▽￣)` `( ˘ω˘ )` |

### 负面情绪（7 类，各 15 面孔）

| 类别 | 示例 |
|------|------|
| `sad` | `(;_;)` `(T_T)` `(╥﹏╥)` |
| `angry` | `(╬ Ò﹏Ó)` `(ノಠ益ಠ)ノ` `(╬▔皿▔)╯` |
| `anxiety` | `` (´；ω；`) `` `(・_・;)` `(⊙_⊙;)` |
| `fear` | `(>_<)` `(ʘᗩʘ')` `((((；゜Д゜)))` |
| `panic` | `(x_x)` `(×_×;）` `(✖╭╮✖)` |
| `disappointed` | `(；￣Д￣)` `(＞﹏＜)` `(¯―¯٥)` |
| `lonely` | `(ぼっち)` `(ノω・、)` `` (´;ω;`) `` |

### 中性情绪（7 类，各 15 面孔）

| 类别 | 示例 |
|------|------|
| `neutral` | `(o.o)` `(-_-)` `(o_o)` |
| `confused` | `(？_？)` `(⊙_⊙)` `(?_?)` |
| `surprised` | `(ﾟoﾟ)` `(⊙ω⊙)` `Σ(ﾟДﾟ)` |
| `sleepy` | `(=_=) zzZ` `(-.-)Zzz・・・` `` (´〜`)ゞ `` |
| `thinking` | `` (´-ω-`) `` `( ˘_˘ )` `(¬‿¬)` |
| `embarrassed` | `(⁄ ⁄>⁄ ▽ ⁄<⁄ ⁄)` `(*/ω＼*)` `(///ˊㅿˋ///)` |
| `bored` | `(￢_￢)` `` ( ´_ゝ`) `` `(ノ_<。)` |

### 特殊分类（2 类，各 15 面孔）

从正面/负面情绪精选组成的独立分类，用于经典 bull/bear 场景：

| 类别 | 来源 | 示例 |
|------|------|------|
| `bull` | 正面情绪精选 | `(^o^)` `(≧▽≦)` `\(^o^)/` `(◠‿◠)` `(^_^)` |
| `bear` | 负面情绪精选 | `(;_;)` `(x_x)` `(╥﹏╥)` `(T_T)` `(>_<)` |

---

## 类别归属映射

`MOOD_CATEGORIES` 定义别名归属：

```python
MOOD_CATEGORIES = {
    "bull": ["bull", "happy", "euphoria", "excitement",
             "love", "proud", "relaxed", "excited"],
    "bear": ["bear", "sad", "angry", "fear", "panic",
             "disappointed", "lonely", "anxious"],
    "neutral": ["neutral", "confused", "surprised", "sleepy",
                "thinking", "embarrassed", "bored", "calm",
                "uncertain", "anxiety"],
}
```

---

## 选取流程

### 两级回退策略（`lib/kaomoji.py`）

```
1. 精确匹配 → KAOMOJI_SINGLE[mood]        （15 面孔随机选一）
       ↓ 失败
2. 父类归属 → _normalize_mood(mood) → bull/bear/neutral
              → KAOMOJI_SINGLE[parent]     （15 面孔随机选一）
```

`KAOMOJI_MULTILINE` 里的 3 行版本不会被自动选中，因为它的每种情绪都有单行面孔。要用就自己传：`KaomojiSprite(mood="happy", art=KAOMOJI_MULTILINE["happy"][0])`。

### VAD → Mood 映射（`pipeline.py::_mood_from_valence_arousal`）

按 valence 分段，再看 arousal 是高（> 0.3）、低（< -0.3）还是中等，得到一组候选情绪。每张脸从中随机选一种：

| Valence | 高 Arousal | 其他 |
|---------|-----------|------|
| > 0.7 | euphoria, excitement, proud | love, relaxed, happy, proud |
| 0.3 ~ 0.7 | excitement, happy, euphoria | relaxed, love, happy |
| 0 ~ 0.3 | surprised, excited, happy | 中：neutral, thinking, relaxed；低：sleepy, relaxed, bored |
| -0.3 ~ 0 | confused, surprised, anxiety | 中：confused, thinking, disappointed；低：bored, sleepy, disappointed |
| -0.6 ~ -0.3 | anxiety, fear, angry | sad, lonely, disappointed |
| < -0.6 | panic, fear, angry | sad, lonely, disappointed, fear |

`vocabulary.kaomoji_moods` 会替换整个候选列表。

---

## 渲染细节

### 字体

- 主字体：自带的 Unifont-JP（`lib/fonts.py::get_font`）
- 字号：`10 * scale` 像素，绘制时四舍五入到整数。`scale` 可以是小数，但画出来的字号按整像素变化：脸大、呼吸幅度大时，相邻两帧可以差 2 到 3 个像素（1080 画布、15 fps）
- `x`、`y` 是脸的中心
- 给了 `margin` 时（管线总是给），放不下的脸会缩小（`lib/text.py::fit_size`），连同动画幅度在内整张脸始终在画布里；默认 `margin=None` 不限制，脸可能画到画布外
- 回退：系统里的 Unifont、IPA、DejaVu 等字体，再回退到 `ImageFont.load_default()`

### 描边效果

`lib/text.py::draw_text` 画颜文字、文字和装饰，由下到上分三层，尺寸都按字号取比例：

1. **发光层**：模糊半径为字号的 25%（没有 `glow_color` 时省略）
2. **轮廓层**：字形向外扩 7%，颜色是 `outline_color`，没给时用主色的 1/3 亮度
3. **字形层**：加粗 2%，颜色是主色。情感管线会先保证它与轮廓的对比度至少 4.5

### 多行渲染

行高是字号的 1.2 倍。脸的各行左对齐，保持字符画的形状；文字各行居中。

---

## KaomojiSprite 动画

`procedural/layers.py` 中的 `KaomojiSprite` 支持三种动画：

### breathing（呼吸）

```python
scale = 1.0 + amplitude * sin(time * speed)
# 默认: amplitude=0.05, speed=2.0
# 效果: ±5% 大小脉动
```

### floating（浮动）

```python
y_offset = amplitude * sin(time * speed + phase)
# 默认: amplitude=20px, speed=1.0
# 效果: 上下 ±20px 正弦浮动
```

### color_cycle（色彩循环）

```python
hue = (base_hue + time * speed) % 1.0
color = hsv_to_rgb(hue, saturation, value)
# 没给的 base_hue、saturation、value 取自精灵自己的颜色
# 效果: 从自己的颜色出发，色相随时间旋转
```

### 动画组合

精灵可同时应用多个动画（在 `apply_animations(time)` 中依次计算），结果叠加：

```python
anim = sprite.apply_animations(time)
# → {"scale": 1.03, "y_offset": -12.5, "color": (255, 128, 64)}
```

---

## 完整调用链示例

```
输入: text="市场暴跌 恐慌蔓延"

1. text_to_emotion()
   → VAD = (-0.79, +0.85, -0.65)

2. _mood_from_valence_arousal(-0.79, +0.85)
   → 候选: panic, fear, angry
   → 随机选中 mood = "panic"

3. KAOMOJI_SINGLE["panic"]
   → 15 面孔中随机选一
   → "(×_×;）"

4. KaomojiSprite(x=540, y=540, mood="panic",
                 color=palette["primary"],
                 animations=[floating, breathing])

5. sprite.render(image, time=1.5)
   → 描边 + 加粗 + 浮动偏移
   → 绘制到输出分辨率画布（默认 1080×1080）
```
