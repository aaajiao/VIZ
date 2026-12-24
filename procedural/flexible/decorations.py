"""
装饰风格生成器 - Decoration Style Builders

将装饰风格生成逻辑从 pipeline.py 中解耦，每种风格独立函数，
通过 dispatcher 统一调用。

支持的风格::

    - corners: 四角装饰
    - edges: 边缘装饰
    - scattered: 随机散布
    - minimal: 极简对角
    - frame: Box-drawing 边框
    - grid_lines: 网格线
    - circuit: 电路板风格
    - none: 无装饰

添加新风格::

    1. 定义 def deco_xxx(ctx: DecoContext) -> list[TextSprite]: ...
    2. 注册到 DECO_BUILDERS["xxx"] = deco_xxx
    3. 在 grammar.py 的 _choose_decoration_style() 中添加 "xxx"

用法::

    from procedural.flexible.decorations import build_decoration_sprites

    sprites = build_decoration_sprites(
        style="frame",
        spec=scene_spec,
        palette=palette_dict,
        width=1080,
        height=1080,
        rng=random.Random(42),
    )
"""

from __future__ import annotations

import random
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Callable

from procedural.layers import TextSprite

if TYPE_CHECKING:
    from .grammar import SceneSpec


@dataclass
class DecoContext:
    """
    装饰生成上下文 - Decoration Builder Context

    封装所有装饰生成器需要的输入参数，避免长参数列表。
    """

    spec: SceneSpec
    palette: dict[str, Any]
    width: int
    height: int
    rng: random.Random
    margin: int = 40
    font_size: int = 32

    def sprite(
        self,
        text: str,
        x: float,
        y: float,
        color: tuple[int, ...] | None = None,
        animations: list[dict[str, Any]] | None = None,
    ) -> TextSprite:
        """一个装饰字符，中心在 (x, y) - One decoration centred on (x, y)"""
        return TextSprite(
            text=text,
            x=x,
            y=y,
            color=color or self.color,
            font_size=self.font_size,
            margin=0,
            animations=animations,
        )

    @property
    def chars(self) -> list[str]:
        """装饰字符列表"""
        return list(self.spec.decoration_chars)

    @property
    def color(self) -> tuple[int, int, int]:
        """装饰颜色"""
        c = self.palette.get("dim", self.palette.get("outline", (80, 80, 80)))
        return tuple(c)  # type: ignore[return-value]

    @property
    def w(self) -> int:
        return self.width

    @property
    def h(self) -> int:
        return self.height


def deco_none(ctx: DecoContext) -> list[TextSprite]:
    """无装饰 - No decoration"""
    return []


def deco_corners(ctx: DecoContext) -> list[TextSprite]:
    """
    四角装饰 - Corner decorations

    在画面四个角落放置装饰字符，带呼吸动画。
    """
    m = ctx.margin
    positions = [
        (m, m),
        (ctx.w - m, m),
        (m, ctx.h - m),
        (ctx.w - m, ctx.h - m),
    ]
    return [
        ctx.sprite(
            ctx.chars[i % len(ctx.chars)],
            x,
            y,
            animations=[{"type": "breathing", "amp": 0.02, "speed": 0.5}],
        )
        for i, (x, y) in enumerate(positions)
    ]


def deco_edges(ctx: DecoContext) -> list[TextSprite]:
    """
    边缘装饰 - Edge decorations

    在画面四条边上等距放置装饰字符。
    """
    decos: list[TextSprite] = []
    m = ctx.margin

    for i in range(4):
        ch = ctx.chars[i % len(ctx.chars)]
        for j in range(3):
            t = (j + 1) / 4
            if i == 0:
                x, y = t * ctx.w, m
            elif i == 1:
                x, y = t * ctx.w, ctx.h - m
            elif i == 2:
                x, y = m, t * ctx.h
            else:
                x, y = ctx.w - m, t * ctx.h
            decos.append(ctx.sprite(ch, x, y))

    return decos


def deco_scattered(ctx: DecoContext) -> list[TextSprite]:
    """
    随机散布 - Scattered decorations

    在画面随机位置散布装饰字符，带浮动动画。
    """
    m = ctx.margin
    rng = ctx.rng
    return [
        ctx.sprite(
            rng.choice(ctx.chars),
            rng.uniform(m, ctx.w - m),
            rng.uniform(m, ctx.h - m),
            animations=[
                {
                    "type": "floating",
                    "amp": rng.uniform(1, 4) * ctx.font_size / 32,
                    "speed": rng.uniform(0.3, 1.0),
                    "phase": rng.uniform(0, 6.28),
                }
            ],
        )
        for _ in range(rng.randint(8, 16))
    ]


def deco_minimal(ctx: DecoContext) -> list[TextSprite]:
    """
    极简装饰 - Minimal decorations

    只在左上和右下对角放置装饰字符。
    """
    m = ctx.margin
    return [
        ctx.sprite(ctx.chars[0], m, m),
        ctx.sprite(ctx.chars[-1], ctx.w - m, ctx.h - m),
    ]


# 每段虚线占间隔的比例 - Share of each interval that a dash covers
_DASH = 0.6


def _h_line(ctx: DecoContext, ch: str, x: float, y: float, length: float) -> TextSprite:
    """一段横线：半宽字符首尾相接 - A horizontal run of half-width glyphs"""
    return ctx.sprite(ch * max(1, round(length / (ctx.font_size / 2))), x, y)


def _v_line(
    ctx: DecoContext, ch: str, x: float, y: float, length: float
) -> list[TextSprite]:
    """一段竖线：每个字符高一个字号 - A vertical run, one glyph per font size"""
    count = max(1, round(length / ctx.font_size))
    top = y - (count - 1) / 2 * ctx.font_size
    return [ctx.sprite(ch, x, top + i * ctx.font_size) for i in range(count)]


def deco_frame(ctx: DecoContext) -> list[TextSprite]:
    """
    边框装饰 - Box-drawing frame

    使用 box-drawing 字符绘制虚线矩形边框，根据色温选择粗细。
    """
    from lib.box_chars import get_border_set

    decos: list[TextSprite] = []
    m = ctx.margin
    rng = ctx.rng
    left, right, top, bottom = m, ctx.w - m, m, ctx.h - m

    warmth = ctx.spec.warmth
    if warmth > 0.6:
        bs = get_border_set("heavy")
    elif warmth > 0.3:
        bs = get_border_set(rng.choice(["light", "round"]))
    else:
        bs = get_border_set(rng.choice(["dash_light", "round"]))

    for ch, x, y in (
        (bs["tl"], left, top),
        (bs["tr"], right, top),
        (bs["bl"], left, bottom),
        (bs["br"], right, bottom),
    ):
        decos.append(
            ctx.sprite(
                ch, x, y, animations=[{"type": "breathing", "amp": 0.02, "speed": 0.4}]
            )
        )

    h_count = rng.randint(5, 12)
    h_step = (right - left) / (h_count + 1)
    for i in range(h_count):
        x = left + (i + 1) * h_step
        for y in (top, bottom):
            decos.append(_h_line(ctx, bs["h"], x, y, h_step * _DASH))

    v_count = rng.randint(4, 10)
    v_step = (bottom - top) / (v_count + 1)
    for i in range(v_count):
        y = top + (i + 1) * v_step
        for x in (left, right):
            decos.extend(_v_line(ctx, bs["v"], x, y, v_step * _DASH))

    if rng.random() < 0.5:
        for _ in range(rng.randint(1, 3)):
            t = rng.uniform(0.2, 0.8)
            along_x = left + t * (right - left)
            along_y = top + t * (bottom - top)
            ch, x, y = rng.choice(
                [
                    (bs["tt"], along_x, top),
                    (bs["bt"], along_x, bottom),
                    (bs["lt"], left, along_y),
                    (bs["rt"], right, along_y),
                ]
            )
            decos.append(ctx.sprite(ch, x, y))

    return decos


def deco_grid_lines(ctx: DecoContext) -> list[TextSprite]:
    """
    网格线装饰 - Grid line decorations

    在画面中绘制交叉网格。
    """
    from lib.box_chars import get_border_set

    decos: list[TextSprite] = []
    m = ctx.margin
    rng = ctx.rng

    bs = get_border_set(rng.choice(["light", "heavy", "dash_light"]))

    columns = rng.randint(2, 5)
    rows = rng.randint(2, 5)
    xs = [(c + 1) / (columns + 1) * ctx.w for c in range(columns)]
    ys = [(r + 1) / (rows + 1) * ctx.h for r in range(rows)]
    line_color = tuple(int(c * 0.8) for c in ctx.color)

    for x in xs:
        for _ in range(rng.randint(3, 8)):
            decos.append(ctx.sprite(bs["v"], x, rng.uniform(m, ctx.h - m), line_color))

    for y in ys:
        for _ in range(rng.randint(3, 8)):
            # 横线字符只有半宽，两个才和竖线一样长
            # A horizontal glyph is half as long as a vertical one, so use two
            x = rng.uniform(m, ctx.w - m)
            decos.append(ctx.sprite(bs["h"] * 2, x, y, line_color))

    for x in xs:
        for y in ys:
            if rng.random() < 0.6:
                decos.append(
                    ctx.sprite(
                        bs["cross"],
                        x,
                        y,
                        animations=[{"type": "breathing", "amp": 0.03, "speed": 0.3}],
                    )
                )

    return decos


def deco_circuit(ctx: DecoContext) -> list[TextSprite]:
    """
    电路板装饰 - Circuit board style

    随机生成节点，每个节点向一个方向伸出一条走线，末端是焊点。
    """
    from lib.box_chars import get_border_set

    decos: list[TextSprite] = []
    m = ctx.margin
    rng = ctx.rng
    cell = ctx.font_size

    bs = get_border_set(rng.choice(["light", "heavy"]))
    trace_color = tuple(int(c * 0.85) for c in ctx.color)

    for _ in range(rng.randint(4, 10)):
        nx = rng.uniform(2 * m, ctx.w - 2 * m)
        ny = rng.uniform(2 * m, ctx.h - 2 * m)
        node = rng.choice([bs["cross"], bs["lt"], bs["rt"], bs["tt"], bs["bt"]])
        decos.append(
            ctx.sprite(
                node,
                nx,
                ny,
                animations=[{"type": "breathing", "amp": 0.02, "speed": 0.6}],
            )
        )

        horizontal = rng.random() < 0.5
        sign = rng.choice([-1, 1])
        length = rng.randint(2, 6)
        end = rng.choice(["·", "•", "◦", "○", bs["tl"], bs["tr"], bs["bl"], bs["br"]])

        # 走线从节点边缘开始首尾相接；字符高一个字号、宽半个字号
        # The trace starts at the node's edge. A glyph is one font size tall and half as wide
        pieces = [(bs["h"] * 2 if horizontal else bs["v"], t) for t in range(1, length + 1)]
        for text, t in [*pieces, (end, length + 1)]:
            if horizontal:
                offset = (t - 0.25) if text != end else (t - 0.5)
                x, y = nx + sign * offset * cell, ny
            else:
                x, y = nx, ny + sign * t * cell
            if m < x < ctx.w - m and m < y < ctx.h - m:
                decos.append(ctx.sprite(text, x, y, trace_color))

    return decos


DECO_BUILDERS: dict[str, Callable[[DecoContext], list[TextSprite]]] = {
    "none": deco_none,
    "corners": deco_corners,
    "edges": deco_edges,
    "scattered": deco_scattered,
    "minimal": deco_minimal,
    "frame": deco_frame,
    "grid_lines": deco_grid_lines,
    "circuit": deco_circuit,
}


# 会画 spec.decoration_chars 的样式，其余样式用自己的字符
# Styles that draw spec.decoration_chars; the others bring their own characters
CHAR_DECORATIONS = ("corners", "edges", "scattered", "minimal")


def build_decoration_sprites(
    style: str,
    spec: SceneSpec,
    palette: dict[str, Any],
    width: int,
    height: int,
    rng: random.Random,
    margin: int = 40,
    font_size: int = 32,
) -> list[TextSprite]:
    """
    构建装饰精灵 - Build decoration sprites

    根据指定的装饰风格生成对应的精灵列表。

    Args:
        style: 装饰风格名称 (corners, edges, scattered, minimal, frame, grid_lines, circuit, none)
        spec: 场景规格
        palette: 调色板
        width: 画面宽度
        height: 画面高度
        rng: 随机数生成器
        margin: 边距 (默认 40)
        font_size: 装饰字符的字号，像素 (默认 32)

    Returns:
        TextSprite 列表

    Raises:
        ValueError: 如果风格名称未知

    示例::

        sprites = build_decoration_sprites(
            style="frame",
            spec=scene_spec,
            palette={"dim": (80, 80, 80)},
            width=1080,
            height=1080,
            rng=random.Random(42),
        )
    """
    builder = DECO_BUILDERS.get(style)
    if builder is None:
        raise ValueError(
            f"Unknown decoration style '{style}'. "
            f"Available: {sorted(DECO_BUILDERS.keys())}"
        )

    ctx = DecoContext(
        spec=spec,
        palette=palette,
        width=width,
        height=height,
        rng=rng,
        margin=margin,
        font_size=font_size,
    )

    return builder(ctx)


DECORATION_STYLES = list(DECO_BUILDERS.keys())
