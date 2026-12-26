"""
ASCII 梯度和颜色映射 - ASCII gradients and color mapping

提供多种 ASCII 字符密度梯度和颜色方案，用于将数值映射到字符和颜色。

用法::

    from viz.procedural.palette import char_at_value, value_to_color

    # 获取 ASCII 字符
    char = char_at_value(0.5, 'classic')  # 返回中等密度字符

    # 获取 RGB 颜色
    color = value_to_color(0.5, 'heat')   # 返回 (r, g, b) 元组
"""

import colorsys
import math
import random
from .core.mathx import clamp

__all__ = [
    "ASCII_GRADIENTS",
    "COLOR_SCHEMES",
    "char_at_value",
    "generate_palette",
    "resolve_color",
    "value_to_color",
    "value_to_color_continuous",
    "value_to_color_from_palette",
]

# ==================== ASCII 梯度定义 ====================
# 统一数据源: lib/box_chars.py 是字符/梯度的唯一真相来源
try:
    from lib.box_chars import GRADIENTS as ASCII_GRADIENTS
except ImportError:
    from viz.lib.box_chars import GRADIENTS as ASCII_GRADIENTS

# ==================== 颜色方案定义 ====================

COLOR_SCHEMES = {
    "heat": "heat",
    "rainbow": "rainbow",
    "cool": "cool",
    "matrix": "matrix",
    "plasma": "plasma",
    "ocean": "ocean",
    "fire": "fire",
}


# ==================== 核心函数 ====================


def char_at_value(value, gradient_name="default"):
    """
    将 0-1 范围的值映射到 ASCII 字符

    Args:
        value: 0.0 到 1.0 之间的浮点数
        gradient_name: 梯度名称 ('classic', 'blocks', 'smooth', 'matrix', 'plasma', 'default')

    Returns:
        str: 单个 ASCII 字符

    示例::

        char_at_value(0.0, 'classic')   # ' ' (最稀疏)
        char_at_value(0.5, 'classic')   # '*' (中等)
        char_at_value(1.0, 'classic')   # '@' (最密集)
    """
    # 获取梯度字符串
    gradient = ASCII_GRADIENTS.get(gradient_name, ASCII_GRADIENTS["default"])

    # 将值限制在 0-1 范围内
    value = clamp(value, 0.0, 1.0)

    # 映射到字符索引
    char_idx = int(value * (len(gradient) - 1))
    char_idx = int(clamp(char_idx, 0, len(gradient) - 1))

    return gradient[char_idx]


def value_to_color(value, color_scheme="heat"):
    """
    将 0-1 范围的值映射到 RGB 颜色元组

    Args:
        value: 0.0 到 1.0 之间的浮点数
        color_scheme: 颜色方案名称 ('heat', 'rainbow', 'cool', 'matrix', 'plasma')

    Returns:
        tuple: (r, g, b) 元组，每个分量 0-255

    示例::

        value_to_color(0.0, 'heat')     # (0, 0, 0) 黑色
        value_to_color(0.5, 'heat')     # (255, 0, 0) 红色
        value_to_color(1.0, 'heat')     # (255, 255, 255) 白色
    """
    value = clamp(value, 0.0, 1.0)

    if color_scheme == "heat":
        return _heat_to_color(value)
    elif color_scheme == "rainbow":
        return _rainbow_to_color(value)
    elif color_scheme == "cool":
        return _cool_to_color(value)
    elif color_scheme == "matrix":
        return _matrix_to_color(value)
    elif color_scheme == "plasma":
        return _plasma_to_color(value)
    elif color_scheme == "ocean":
        return _ocean_to_color(value)
    elif color_scheme == "fire":
        return _fire_to_color(value)
    else:
        return _heat_to_color(value)  # 默认热力图


def value_to_color_from_palette(value, palette):
    """
    自定义调色盘映射 - Map value to color using custom palette

    对 0-1 值在用户提供的 RGB 色板之间线性插值。

    Args:
        value: 0.0 到 1.0 之间的浮点数
        palette: RGB 元组列表，至少 2 个颜色，如 [(255,0,0), (0,255,0), (0,0,255)]

    Returns:
        tuple: (r, g, b) 元组，每个分量 0-255
    """
    value = clamp(value, 0.0, 1.0)

    n = len(palette)
    if n == 0:
        return (0, 0, 0)
    if n == 1:
        return tuple(palette[0])

    # Map value to segment index
    pos = value * (n - 1)
    idx = int(pos)
    if idx >= n - 1:
        return tuple(palette[-1])

    t = pos - idx
    r0, g0, b0 = palette[idx]
    r1, g1, b1 = palette[idx + 1]
    return (
        int(r0 + (r1 - r0) * t),
        int(g0 + (g1 - g0) * t),
        int(b0 + (b1 - b0) * t),
    )


def _to_linear(c):
    """0-255 的 sRGB 分量 → 0-1 的线性光强 - sRGB component to linear light"""
    c = c / 255
    return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4


def _relative_luminance(color):
    """WCAG 相对亮度 - WCAG relative luminance of an RGB color, 0 to 1"""
    linear = [_to_linear(c) for c in color]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def contrast_ratio(a, b):
    """
    两种颜色的对比度 - WCAG contrast ratio of two colors

    Returns:
        1.0 (相同) 到 21.0 (黑与白)；正文至少 4.5，大图形至少 3
    """
    la, lb = _relative_luminance(a), _relative_luminance(b)
    return (max(la, lb) + 0.05) / (min(la, lb) + 0.05)


def ensure_contrast(color, against, ratio):
    """
    把颜色向白色提亮到够清楚为止 - Lighten a color until it stands out from a dark one

    Args:
        color: 要提亮的 RGB 颜色
        against: 它旁边的深色 RGB 颜色
        ratio: 最低对比度
    """
    for step in range(21):
        t = step / 20
        lighter = tuple(int(c + (255 - c) * t) for c in color)
        if contrast_ratio(lighter, against) >= ratio:
            return lighter
    return (255, 255, 255)


# 查表比每次算幂快好几倍 - Several times faster than taking the power each time
_LINEAR = [_to_linear(c) for c in range(256)]


def raise_contrast(color, against, amount):
    """
    把颜色调亮，让它和深色背景的对比度增加 amount - Brighten a color so that its contrast grows by `amount`

    结果的对比度至少是 1 + amount。所有颜色加的一样多，所以明暗层次还在。放大的是颜色
    本身的亮度，到顶就停；只有还不够清楚时才掺白，所以颜色不会变灰。
    The result has a contrast of at least 1 + amount. Every color gains the same,
    so differences in brightness survive. The color's own light is scaled until a
    component is full, and white is added only when that is not clear enough, so
    colors do not turn gray.

    Args:
        color: 要调亮的 RGB 颜色 (0-255 的整数)
        against: 它背后的深色 RGB 颜色 (0-255 的整数)
        amount: 对比度增加多少
    """
    light = [_LINEAR[c] for c in color]
    now = 0.2126 * light[0] + 0.7152 * light[1] + 0.0722 * light[2]
    r, g, b = (_LINEAR[c] for c in against)
    behind = 0.2126 * r + 0.7152 * g + 0.0722 * b
    extra = amount * (behind + 0.05)

    if now > 0:
        gain = min((max(now, behind) + extra) / now, 1 / max(light))
        light = [c * gain for c in light]
        now *= gain
    least = min(1.0, behind + extra)
    if now < least:
        white = (least - now) / (1 - now)
        light = [c + (1 - c) * white for c in light]
    # 向上取整，保证不低于要求 - Round up, so the result never falls short
    return tuple(
        min(255, math.ceil(255 * (12.92 * c if c <= 0.00304 else 1.055 * c ** (1 / 2.4) - 0.055)))
        for c in light
    )


def value_to_color_continuous(value, warmth=0.5, saturation=1.0):
    """
    连续颜色映射 - 使用 warmth/saturation 连续参数生成颜色

    当 effects 从 ctx.params 获取 warmth/saturation 时，
    用此函数替代固定 color_scheme 映射，实现无级色温过渡。

    Args:
        value: 0.0 到 1.0 的像素值
        warmth: 色温 (0=冷蓝, 1=暖红)
        saturation: 饱和度 (0=灰, 1=纯色)

    Returns:
        tuple: (r, g, b) 元组，0-255
    """
    import colorsys

    value = clamp(value, 0.0, 1.0)

    # 色温 → 基础色相 (0=冷蓝 0.6, 1=暖红 0.0)
    # 使用分段线性映射
    _WARMTH_HUE = [
        (0.0, 0.60), (0.15, 0.55), (0.3, 0.50), (0.45, 0.40),
        (0.55, 0.30), (0.7, 0.15), (0.8, 0.10), (0.9, 0.03), (1.0, 0.00),
    ]

    w = clamp(warmth, 0.0, 1.0)
    base_hue = _WARMTH_HUE[-1][1]
    for i in range(len(_WARMTH_HUE) - 1):
        w0, h0 = _WARMTH_HUE[i]
        w1, h1 = _WARMTH_HUE[i + 1]
        if w <= w1:
            t = (w - w0) / (w1 - w0) if w1 > w0 else 0.0
            base_hue = h0 + (h1 - h0) * t
            break

    # value 越高色相略偏移
    hue = (base_hue + value * 0.1) % 1.0

    # 饱和度随 value 极端值降低 (纯黑纯白趋无彩)
    value_sat_factor = 1.0 - (2.0 * value - 1.0) ** 4
    eff_sat = clamp(saturation * value_sat_factor, 0.0, 1.0)

    r, g, b = colorsys.hsv_to_rgb(hue, eff_sat, value)
    return (int(r * 255), int(g * 255), int(b * 255))


def generate_palette(seed, warmth=0.5, energy=0.5, saturation=0.8):
    """生成程序化调色板 - Generate procedural palette

    从种子生成唯一的 16 色调色板，色温/能量/饱和度驱动色相分布和明度曲线。
    每个种子产生视觉上独特但内部和谐的调色板。

    Args:
        seed: 随机种子
        warmth: 色温偏向 (0=冷色蓝青紫, 0.5=全光谱, 1=暖色红橙黄)
        energy: 能量 (影响饱和度抖动)
        saturation: 基础饱和度 (0-1)

    Returns:
        list: 16 个 (r, g, b) 元组 (0-255)，从暗到亮单调递增
    """
    rng = random.Random(seed ^ 0x7A1E77E)

    # --- 生成 4-6 个色相锚点，受 warmth 偏向 ---
    num_anchors = rng.randint(4, 6)
    hue_center = (1.0 - warmth) * 0.6
    hue_spread = 0.15 + (1 - abs(warmth - 0.5) * 2) * 0.35
    anchors = sorted(
        (hue_center + rng.gauss(0, hue_spread)) % 1.0
        for _ in range(num_anchors)
    )

    # --- 为每个 t 位置插值色相 ---
    def _interp_hue(t):
        """在锚点之间按 t 位置线性插值色相"""
        n = len(anchors)
        # 每个锚点均匀分布在 [0, 1] 的 t 空间
        pos = t * (n - 1)
        idx = int(pos)
        if idx >= n - 1:
            return anchors[-1]
        frac = pos - idx
        h0 = anchors[idx]
        h1 = anchors[idx + 1]
        # 取最短路径插值 (色相是环形的)
        diff = h1 - h0
        if diff > 0.5:
            diff -= 1.0
        elif diff < -0.5:
            diff += 1.0
        return (h0 + frac * diff) % 1.0

    # --- 生成 16 色 ---
    palette = []
    for i in range(16):
        t = i / 15.0
        lightness = 0.05 + t * 0.90
        hue = _interp_hue(t)
        sat_var = rng.uniform(-0.08, 0.08) * energy
        sat = clamp(saturation + sat_var, 0.0, 1.0)
        r, g, b = colorsys.hls_to_rgb(hue, lightness, sat)
        palette.append((int(r * 255), int(g * 255), int(b * 255)))

    return palette


def resolve_color(value, palette=None, warmth=None, saturation=None,
                  color_scheme=None):
    """统一颜色入口 - Unified color resolution with three-level fallback

    三级回退: 自定义调色盘 → 连续色温 → 命名方案。

    Args:
        value: 0.0 到 1.0 的像素值
        palette: 自定义 RGB 调色盘 (优先级最高)
        warmth: 连续色温 (优先级次之)
        saturation: 饱和度 (配合 warmth 使用)
        color_scheme: 命名方案 (回退)

    Returns:
        tuple: (r, g, b) 元组，0-255
    """
    value = clamp(value, 0.0, 1.0)
    if palette:
        return value_to_color_from_palette(value, palette)
    if warmth is not None:
        return value_to_color_continuous(value, warmth, saturation or 1.0)
    return value_to_color(value, color_scheme or "heat")


# ==================== 颜色映射实现 ====================


def _heat_to_color(t):
    """
    热力图颜色映射：黑 → 深红 → 红 → 橙 → 黄 → 白

    Args:
        t: 0.0 到 1.0 的值

    Returns:
        tuple: (r, g, b)
    """
    if t < 0.25:
        # 黑 → 深红
        r = int(t * 4 * 180)
        return (r, 0, 0)
    elif t < 0.5:
        # 深红 → 红
        r = 180 + int((t - 0.25) * 4 * 75)
        return (r, 0, 0)
    elif t < 0.75:
        # 红 → 橙
        g = int((t - 0.5) * 4 * 165)
        return (255, g, 0)
    elif t < 0.875:
        # 橙 → 黄
        g = 165 + int((t - 0.75) * 8 * 90)
        return (255, g, 0)
    else:
        # 黄 → 白
        b = int((t - 0.875) * 8 * 255)
        return (255, 255, b)


def _rainbow_to_color(t):
    """
    彩虹色映射：HSV 色相循环 (S=1, V=1)

    Args:
        t: 0.0 到 1.0 的值

    Returns:
        tuple: (r, g, b)
    """
    h = t % 1.0
    i = int(h * 6)
    f = h * 6 - i

    r, g, b = 0, 0, 0

    if i == 0:
        r, g, b = 1, f, 0
    elif i == 1:
        r, g, b = 1 - f, 1, 0
    elif i == 2:
        r, g, b = 0, 1, f
    elif i == 3:
        r, g, b = 0, 1 - f, 1
    elif i == 4:
        r, g, b = f, 0, 1
    else:
        r, g, b = 1, 0, 1 - f

    return (int(r * 255), int(g * 255), int(b * 255))


def _cool_to_color(t):
    """
    冷色映射：蓝 → 青 → 白

    Args:
        t: 0.0 到 1.0 的值

    Returns:
        tuple: (r, g, b)
    """
    if t < 0.5:
        # 蓝 → 青
        g = int(t * 2 * 255)
        return (0, g, 255)
    else:
        # 青 → 白
        r = int((t - 0.5) * 2 * 255)
        return (r, 255, 255)


def _matrix_to_color(t):
    """
    矩阵绿色映射：黑 → 深绿 → 亮绿

    Args:
        t: 0.0 到 1.0 的值

    Returns:
        tuple: (r, g, b)
    """
    if t < 0.5:
        # 黑 → 深绿
        g = int(t * 2 * 128)
        return (0, g, 0)
    else:
        # 深绿 → 亮绿
        g = 128 + int((t - 0.5) * 2 * 127)
        return (0, g, 0)


def _plasma_to_color(t):
    """
    等离子体彩虹映射：多彩渐变

    结合热力图和彩虹色的混合效果

    Args:
        t: 0.0 到 1.0 的值

    Returns:
        tuple: (r, g, b)
    """
    # 使用 HSV 色相但增加饱和度变化
    h = t % 1.0
    s = 1.0
    v = 0.5 + 0.5 * math.sin(t * math.pi)  # 亮度脉动

    i = int(h * 6)
    f = h * 6 - i

    p = v * (1 - s)
    q = v * (1 - f * s)
    t_hsv = v * (1 - (1 - f) * s)

    if i == 0:
        r, g, b = v, t_hsv, p
    elif i == 1:
        r, g, b = q, v, p
    elif i == 2:
        r, g, b = p, v, t_hsv
    elif i == 3:
        r, g, b = p, q, v
    elif i == 4:
        r, g, b = t_hsv, p, v
    else:
        r, g, b = v, p, q

    return (int(r * 255), int(g * 255), int(b * 255))


def _ocean_to_color(t):
    """
    海洋色映射：深海蓝 → 青 → 海面白

    Args:
        t: 0.0 到 1.0 的值

    Returns:
        tuple: (r, g, b)
    """
    if t < 0.3:
        # 深海蓝 → 海蓝
        f = t / 0.3
        r = int(f * 30)
        g = int(20 + f * 80)
        b = int(80 + f * 100)
        return (r, g, b)
    elif t < 0.6:
        # 海蓝 → 青
        f = (t - 0.3) / 0.3
        r = int(30 + f * 50)
        g = int(100 + f * 130)
        b = int(180 + f * 55)
        return (r, g, b)
    else:
        # 青 → 白
        f = (t - 0.6) / 0.4
        r = int(80 + f * 175)
        g = int(230 + f * 25)
        b = int(235 + f * 20)
        return (r, g, b)


def _fire_to_color(t):
    """
    火焰色映射：黑 → 暗红 → 橙红 → 亮黄 → 白黄

    比 heat 更偏橙红，模拟真实火焰光谱。

    Args:
        t: 0.0 到 1.0 的值

    Returns:
        tuple: (r, g, b)
    """
    if t < 0.2:
        # 黑 → 暗红
        f = t / 0.2
        return (int(f * 150), 0, 0)
    elif t < 0.45:
        # 暗红 → 橙红
        f = (t - 0.2) / 0.25
        return (150 + int(f * 105), int(f * 80), 0)
    elif t < 0.7:
        # 橙红 → 亮黄
        f = (t - 0.45) / 0.25
        return (255, 80 + int(f * 175), int(f * 30))
    else:
        # 亮黄 → 白黄
        f = (t - 0.7) / 0.3
        return (255, 255, 30 + int(f * 225))
