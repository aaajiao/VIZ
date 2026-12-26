"""
Sprite Layer Animation System - 精灵层动画系统

提供文字和颜文字的精灵层，支持呼吸、浮动、颜色循环等动画效果。
每个精灵 (Sprite) 封装位置、缩放、颜色、旋转等属性，
可通过动画函数随时间变化产生动态视觉效果。

核心类型::

    Sprite         - 精灵基类 (position, scale, color, rotation)
    TextSprite     - 文字精灵
    KaomojiSprite  - 颜文字精灵

坐标都是精灵的中心，用随包的 Unifont 绘制 (lib/text.py)。
Positions are sprite centres; both kinds draw with the bundled Unifont.

动画函数::

    breathing(time, amp, speed)    - 呼吸缩放效果
    floating(time, amp, speed)     - 上下浮动效果
    color_cycle(time, base_hue, speed) - HSV 色相循环

用法示例::

    from procedural.layers import TextSprite, KaomojiSprite

    # 文字精灵
    text = TextSprite('MARKET', x=540, y=100, color=(0, 255, 0), font_size=64)
    text.render(image, time=1.5)

    # 颜文字精灵
    face = KaomojiSprite('bull', x=200, y=200)
    face.render(image, time=2.0)
"""

import colorsys
import math
from dataclasses import dataclass, field
from typing import Any


try:
    from lib.kaomoji import pick_kaomoji
    from lib.text import draw_text, fit_size, placed_box
except ImportError:
    from viz.lib.kaomoji import pick_kaomoji  # pyright: ignore[reportMissingImports]
    from viz.lib.text import draw_text, fit_size, placed_box  # pyright: ignore[reportMissingImports]

# === 动画函数 (Animation Functions) ===


def breathing(time, amp=0.05, speed=2.0):
    """
    呼吸缩放动画 - Breathing Scale Animation

    返回随时间正弦变化的缩放系数，模拟呼吸节奏。
    以 1.0 为中心，在 [1-amp, 1+amp] 范围内振荡。

    参数:
        time: 当前时间 (秒)
        amp: 缩放幅度 (默认 0.05，即 ±5%)
        speed: 速度因子 (默认 2.0)

    返回:
        float - 缩放值，如 1.03

    公式::

        scale = 1.0 + amp * sin(time * speed)

    示例::

        breathing(0.0)  # → 1.0  (起始)
        breathing(0.785, amp=0.1, speed=2.0)  # → ~1.1  (峰值附近)
    """
    return 1.0 + amp * math.sin(time * speed)


def floating(time, amp=20.0, speed=1.0, phase=0.0):
    """
    浮动位移动画 - Floating Y-Offset Animation

    返回随时间正弦变化的 Y 轴偏移量，模拟上下浮动。

    参数:
        time: 当前时间 (秒)
        amp: 浮动幅度，像素 (默认 20.0)
        speed: 速度因子 (默认 1.0)
        phase: 相位偏移，弧度 (默认 0.0，可为不同精灵错开相位)

    返回:
        float - Y 轴偏移量 (像素)

    公式::

        y_offset = amp * sin(time * speed + phase)

    示例::

        floating(0.0)  # → 0.0
        floating(1.57)  # → ~20.0 (向下偏移最大)
    """
    return amp * math.sin(time * speed + phase)


def color_cycle(time, base_hue=0.0, speed=1.0, saturation=1.0, value=1.0):
    """
    颜色循环动画 - HSV Hue Cycle Animation

    返回随时间循环变化的 RGB 颜色，通过 HSV 色相旋转实现。

    参数:
        time: 当前时间 (秒)
        base_hue: 基础色相 (0.0-1.0，默认 0.0 = 红色)
        speed: 循环速度 (默认 1.0，每秒旋转一圈为 1.0)
        saturation: 饱和度 (0.0-1.0，默认 1.0)
        value: 明度 (0.0-1.0，默认 1.0)

    返回:
        tuple - (r, g, b)，范围 0-255

    公式::

        hue = (base_hue + time * speed) % 1.0
        rgb = hsv_to_rgb(hue, saturation, value)

    示例::

        color_cycle(0.0, base_hue=0.0)    # → (255, 0, 0)   红色
        color_cycle(0.33, base_hue=0.0)   # → 色相偏移后的颜色
    """
    hue = (base_hue + time * speed) % 1.0
    r, g, b = colorsys.hsv_to_rgb(hue, saturation, value)
    return (int(r * 255), int(g * 255), int(b * 255))


# === 颜色工具 (Color Utilities) ===


def _hex_to_rgb(hex_color):
    """
    将十六进制颜色转换为 RGB 元组

    参数:
        hex_color: 十六进制颜色字符串 (如 '#FF0000')

    返回:
        RGB 元组 (如 (255, 0, 0))
    """
    hex_color = hex_color.lstrip("#")
    return tuple(int(hex_color[i : i + 2], 16) for i in (0, 2, 4))


def _resolve_color(color):
    """
    统一颜色格式为 RGB 元组

    接受十六进制字符串或 RGB 元组，返回 (r, g, b) 元组。

    参数:
        color: '#FF0000' 或 (255, 0, 0)

    返回:
        (r, g, b) 元组
    """
    if isinstance(color, str):
        return _hex_to_rgb(color)
    return tuple(color)


# === 精灵基类 (Sprite Base) ===


@dataclass
class Sprite:
    """
    精灵基类 - Sprite Base Class

    所有可渲染精灵的基础，封装位置、缩放、颜色、旋转属性。
    支持通过 animations 列表挂载动画效果。

    属性:
        x: 中心 X 坐标 (像素)
        y: 中心 Y 坐标 (像素)
        scale: 缩放系数 (1.0 = 原始大小)
        color: 颜色 (十六进制字符串或 RGB 元组)
        rotation: 旋转角度 (弧度，当前保留，渲染时未使用)
        visible: 是否可见 (False 时跳过渲染)
        animations: 动画效果配置列表
        margin: 给定时把精灵留在画布内，离边缘至少这么多像素 (None = 不限制)
        on_top: 在滤镜和对比度调整之后再画，用于必须读得清的文字

    animations 格式 (color_cycle 不给 base_hue 时从精灵自己的颜色开始转)::

        [
            {'type': 'breathing', 'amp': 0.1, 'speed': 2.0},
            {'type': 'floating', 'amp': 15, 'speed': 1.5, 'phase': 0.0},
            {'type': 'color_cycle', 'base_hue': 0.3, 'speed': 0.5},
        ]

    示例::

        sprite = Sprite(x=100, y=200, color='#00ff00')
        sprite.animations = [{'type': 'breathing', 'amp': 0.1}]
    """

    x: float = 0.0
    y: float = 0.0
    scale: float = 1.0
    color: object = (255, 255, 255)  # hex str or RGB tuple
    rotation: float = 0.0
    visible: bool = True
    animations: list[dict[str, Any]] = field(default_factory=list)
    margin: int | None = None
    on_top: bool = False

    @property
    def position(self):
        """返回 (x, y) 元组"""
        return (self.x, self.y)

    @position.setter
    def position(self, pos):
        """设置 (x, y) 位置"""
        self.x, self.y = pos

    def apply_animations(self, time):
        """
        应用所有挂载的动画效果 - Apply Animations

        根据 self.animations 列表，计算当前时间下的动画变换值。
        返回一个包含变换结果的字典。

        参数:
            time: 当前时间 (秒)

        返回:
            dict - 动画变换结果::

                {
                    'scale': float,       # 缩放系数 (所有呼吸效果叠乘)
                    'y_offset': float,     # Y 偏移 (所有浮动效果叠加)
                    'color': tuple | None, # RGB 颜色 (最后一个颜色循环的值)
                }
        """
        result: dict[str, Any] = {
            "scale": self.scale,
            "y_offset": 0.0,
            "color": None,
        }

        for anim in self.animations:
            anim_type = anim.get("type", "")

            if anim_type == "breathing":
                breath_scale = breathing(
                    time,
                    amp=anim.get("amp", 0.05),
                    speed=anim.get("speed", 2.0),
                )
                result["scale"] *= breath_scale

            elif anim_type == "floating":
                y_off = floating(
                    time,
                    amp=anim.get("amp", 20.0),
                    speed=anim.get("speed", 1.0),
                    phase=anim.get("phase", 0.0),
                )
                result["y_offset"] += y_off

            elif anim_type == "color_cycle":
                # 从精灵自己的颜色开始，第 0 秒就是原色
                # Start from the sprite's own color, so time 0 shows that color
                own = _resolve_color(self.color)
                hue, sat, val = colorsys.rgb_to_hsv(*(c / 255 for c in own))
                result["color"] = color_cycle(
                    time,
                    base_hue=anim.get("base_hue", hue),
                    speed=anim.get("speed", 1.0),
                    saturation=anim.get("saturation", sat),
                    value=anim.get("value", val),
                )

        return result

    @property
    def peak_scale(self):
        """呼吸到最大时的缩放倍数 - Largest factor the breathing animations reach"""
        peak = 1.0
        for anim in self.animations:
            if anim.get("type") == "breathing":
                peak *= 1.0 + abs(anim.get("amp", 0.05))
        return peak

    def render(self, image, time=0.0):
        """
        将精灵渲染到 PIL Image - Render Sprite to Image

        子类必须重写此方法以实现具体的绘制逻辑。

        参数:
            image: PIL Image 对象
            time: 当前时间 (秒)
        """
        raise NotImplementedError("Subclass must implement render()")

    def box(self, image_size, time=0.0):
        """
        render() 会画到的范围 - The area render() covers at this moment

        参数:
            image_size: 画布 (宽, 高)
            time: 当前时间 (秒)

        返回:
            (left, top, right, bottom)；什么都不画时为 None
        """
        return None


# === 文字精灵 (Text Sprite) ===


class TextSprite(Sprite):
    """
    文字精灵 - Text Sprite

    以 (x, y) 为中心绘制文字，支持呼吸/浮动/颜色循环动画。

    属性 (继承自 Sprite):
        x, y, scale, color, rotation, visible, animations, margin, on_top

    附加属性:
        text: 要显示的文字，可以含换行符
        font_size: 字号 (像素)，实际字号是 font_size × scale
        outline_color: 描边颜色 (十六进制或 RGB 元组，可选)
        glow_color: 描边外的发光颜色 (十六进制或 RGB 元组，可选)

    示例::

        sprite = TextSprite('BULL MARKET', x=540, y=100, color=(0, 255, 0), font_size=64)
        sprite.animations = [
            {'type': 'breathing', 'amp': 0.08, 'speed': 3.0},
            {'type': 'floating', 'amp': 10, 'speed': 1.2},
        ]
        sprite.render(image, time=2.5)
    """

    def __init__(
        self,
        text,
        x=0.0,
        y=0.0,
        color=(255, 255, 255),
        glow_color=None,
        scale=1.0,
        rotation=0.0,
        visible=True,
        animations=None,
        font_size=32,
        outline_color=None,
        margin=None,
        on_top=False,
    ):
        super().__init__(
            x=x,
            y=y,
            scale=scale,
            color=color,
            rotation=rotation,
            visible=visible,
            animations=animations or [],
            margin=margin,
            on_top=on_top,
        )
        self.text = text
        self.font_size = font_size
        self.outline_color = outline_color
        self.glow_color = glow_color

    def render(self, image, time=0.0):
        """
        将文字精灵渲染到图像 - Render Text to Image

        参数:
            image: PIL Image 对象
            time: 当前时间 (秒)
        """
        if not self.visible:
            return

        anim = self.apply_animations(time)
        draw_text(
            image,
            self.x,
            self.y + anim["y_offset"],
            self.text,
            self.font_size * anim["scale"],
            anim["color"] or _resolve_color(self.color),
            outline_color=self.outline_color and _resolve_color(self.outline_color),
            glow_color=self.glow_color and _resolve_color(self.glow_color),
            margin=self.margin,
        )

    def box(self, image_size, time=0.0):
        """文字这一刻占的范围 - The area the text covers at this moment"""
        if not self.visible:
            return None
        anim = self.apply_animations(time)
        return placed_box(
            self.x,
            self.y + anim["y_offset"],
            self.text,
            self.font_size * anim["scale"],
            *image_size,
            outlined=self.outline_color is not None,
            margin=self.margin,
        )


# === 颜文字精灵 (Kaomoji Sprite) ===


class KaomojiSprite(Sprite):
    """
    颜文字精灵 - Kaomoji Sprite

    以 (x, y) 为中心绘制颜文字，支持呼吸/浮动/颜色循环动画。

    属性 (继承自 Sprite):
        x, y, scale, color, rotation, visible, animations, margin

    附加属性:
        mood: 情绪类型 ('bull', 'bear', 'neutral', 'euphoria', 'panic' 等)
        outline_color: 轮廓颜色 (十六进制或 RGB 元组)
        art: 选定的颜文字，每一帧都画同一个 (默认首次渲染时按 mood 随机选)

    字号是 10 × scale 像素。给定 margin 时，放不下的脸会缩小，动画也不会让它出界。
    The font size is 10 × scale pixels. With a margin, a face that does not fit
    shrinks, and animations never push it off the canvas.

    示例::

        sprite = KaomojiSprite('bull', x=200, y=200, color=(0, 255, 0), scale=6)
        sprite.animations = [
            {'type': 'floating', 'amp': 15, 'speed': 0.8},
            {'type': 'color_cycle', 'speed': 0.2},
        ]
        sprite.render(image, time=3.0)
    """

    def __init__(
        self,
        mood="neutral",
        x=0.0,
        y=0.0,
        color=(255, 255, 255),
        outline_color=None,
        scale=1.0,
        rotation=0.0,
        visible=True,
        animations=None,
        art=None,
        margin=None,
    ):
        super().__init__(
            x=x,
            y=y,
            scale=scale,
            color=color,
            rotation=rotation,
            visible=visible,
            animations=animations or [],
            margin=margin,
        )
        self.mood = mood
        self.outline_color = outline_color
        self.art = art

    def layout(self, image_size, time=0.0):
        """
        这一刻要画的内容和字号 - What to draw at this moment, and how large

        参数:
            image_size: 画布 (宽, 高)
            time: 当前时间 (秒)

        返回:
            (文字, 字号)
        """
        # 只选一次，否则动画每帧换脸 - Pick once, or animations change face every frame
        if self.art is None:
            self.art = pick_kaomoji(self.mood)
        text = self.art if isinstance(self.art, str) else "\n".join(self.art)

        size = 10 * self.scale
        if self.margin is not None:
            room = [(side - 2 * self.margin) / self.peak_scale for side in image_size]
            size = fit_size(text, size, *room)
        return text, size * self.apply_animations(time)["scale"] / self.scale

    def render(self, image, time=0.0):
        """
        将颜文字精灵渲染到图像 - Render Kaomoji to Image

        参数:
            image: PIL Image 对象
            time: 当前时间 (秒)
        """
        if not self.visible:
            return

        text, size = self.layout(image.size, time)
        anim = self.apply_animations(time)
        color = anim["color"] or _resolve_color(self.color)

        # 轮廓颜色 (默认为主颜色的暗色版本)
        if self.outline_color is not None:
            outline = _resolve_color(self.outline_color)
        else:
            outline = tuple(c // 3 for c in color)

        draw_text(
            image,
            self.x,
            self.y + anim["y_offset"],
            text,
            size,
            color,
            outline_color=outline,
            align="left",
            margin=self.margin,
        )

    def box(self, image_size, time=0.0):
        """颜文字这一刻占的范围 - The area the face covers at this moment"""
        if not self.visible:
            return None
        text, size = self.layout(image_size, time)
        return placed_box(
            self.x,
            self.y + self.apply_animations(time)["y_offset"],
            text,
            size,
            *image_size,
            outlined=True,
            align="left",
            margin=self.margin,
        )
