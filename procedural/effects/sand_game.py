"""
落沙游戏粒子模拟 - Falling Sand Particle Simulation

模拟沙粒在重力作用下的下落和堆积行为。
粒子从顶部随机生成，向下掉落并在底部或其他粒子上堆积。

算法:
    0. 开始时底部已有起伏的沙堆，空中有正在下落的沙粒
    1. 每步在顶部随机生成新粒子 (每秒 15 步)
    2. 物理更新（从底部向上扫描）:
       - 下方为空 → 直接下落
       - 下方被占 → 尝试左下或右下滑落
       - 全部被占 → 静止
    3. 粒子类型决定颜色方案

用法/Usage::

    from procedural.effects import get_effect

    sand = get_effect('sand_game')
    ctx = Context(
        width=160, height=160, time=1.5, frame=90,
        seed=42, rng=random.Random(42),
        params={'spawn_rate': 0.3, 'gravity_speed': 2, 'particle_types': 2}
    )

    state = sand.pre(ctx, buffer)
    cell = sand.main(80, 80, ctx, state)
"""

import random
from typing import Any

from procedural.types import Context, Cell, Buffer
from procedural.core.mathx import clamp
from procedural.core.noise import ValueNoise
from procedural.palette import value_to_color, value_to_color_continuous, resolve_color
from .base import BaseEffect, StepClock

__all__ = ["SandGameEffect"]

_STEPS_PER_SECOND = 15

# Color palettes per particle type
_SAND_COLORS = [
    # Type 1: warm sand
    [(194, 178, 128), (210, 190, 140), (220, 200, 150)],
    # Type 2: reddish sand
    [(180, 100, 60), (200, 120, 70), (220, 140, 80)],
    # Type 3: blue-grey
    [(100, 120, 160), (120, 140, 180), (140, 160, 200)],
]


class SandGameEffect(BaseEffect):
    """
    落沙游戏效果 - Falling Sand Game Effect

    粒子下落与堆积模拟，支持多种粒子类型。

    参数 (从 ctx.params 读取):
        spawn_rate: 每步顶部每格生成粒子的概率 (默认 0.3, 范围 0.1-0.8)
        gravity_speed: 每步下落的格数 (默认 2)
        particle_types: 颜色类型数量 (默认 2, 范围 1-3)
    """

    def __init__(self):
        self._grid = None

    def _init_state(
        self, ctx: Context, spawn_rate: float, gravity_speed: int, particle_types: int
    ) -> None:
        """
        铺好沙堆和正在下落的沙粒 - Start with dunes at the bottom and grains in the air

        静态图只渲染时间 0，从空网格开始就什么也看不到。
        A still image only shows time 0, and an empty grid would show nothing.
        """
        w, h = ctx.width, ctx.height
        # 自己的随机流：ctx.rng 每帧都从头开始，沙粒会永远落在同几列
        # Its own stream: ctx.rng restarts every frame, and grains would fall in the same columns
        self._rng = rng = random.Random(f"{ctx.seed}:sand")
        self._clock = StepClock()

        noise = ValueNoise(seed=ctx.seed)
        # 出沙越多堆得越高 - The more sand falls, the higher the dunes
        fill = 0.25 + 0.4 * clamp(spawn_rate, 0.0, 1.0)
        dunes = [
            h - int(h * fill * (0.3 + 1.2 * noise(x / w * 4.0, 0.5))) for x in range(w)
        ]
        falling = spawn_rate / max(1, gravity_speed)
        self._grid = [
            [
                rng.randint(1, particle_types)
                if y >= dunes[x] or rng.random() < falling
                else 0
                for x in range(w)
            ]
            for y in range(h)
        ]
        # 走几步，让陡坡塌下来 - A few steps let the steep slopes slide
        for _ in range(6):
            self._physics_step(ctx)

    def _spawn_particles(self, ctx: Context, spawn_rate: float, particle_types: int) -> None:
        """
        在顶部生成粒子，底部漏掉同样多 - Spawn grains at the top, drain as many at the bottom

        不漏的话，沙堆会填满整个画面然后静止。
        Without the drain the sand fills the picture and then stops moving.
        """
        rng = self._rng
        grid = self._grid
        spawned = 0
        for x in range(ctx.width):
            if rng.random() < spawn_rate and grid[0][x] == 0:
                grid[0][x] = rng.randint(1, particle_types)
                spawned += 1

        # 漏沙时整列下沉一格，沙堆里不会留洞 - The whole column sinks, so the pile keeps no holes
        piled = [x for x in range(ctx.width) if grid[-1][x] and grid[-2][x]]
        for x in rng.sample(piled, min(spawned, len(piled))):
            y = ctx.height - 1
            while y > 0 and grid[y][x]:
                grid[y][x] = grid[y - 1][x]
                y -= 1
            grid[y][x] = 0

    def _physics_step(self, ctx: Context) -> None:
        """物理更新（从底向上扫描）- Physics update bottom-to-top"""
        w, h = ctx.width, ctx.height
        rng = self._rng

        # Scan bottom-to-top, randomize horizontal order
        for y in range(h - 2, -1, -1):
            # 空行和下面全满的行没有可动的沙 - Nothing moves in an empty row or above a full one
            if not any(self._grid[y]) or all(self._grid[y + 1]):
                continue
            # Randomize x scan order to avoid directional bias
            xs = list(range(w))
            rng.shuffle(xs)
            for x in xs:
                if self._grid[y][x] == 0:
                    continue

                particle = self._grid[y][x]

                # Try falling straight down
                if self._grid[y + 1][x] == 0:
                    self._grid[y + 1][x] = particle
                    self._grid[y][x] = 0
                else:
                    # Try diagonal: randomly choose left or right first
                    if rng.random() < 0.5:
                        dirs = [(-1, 1), (1, 1)]
                    else:
                        dirs = [(1, 1), (-1, 1)]

                    for dx, dy in dirs:
                        nx = x + dx
                        ny = y + dy
                        if 0 <= nx < w and ny < h and self._grid[ny][nx] == 0:
                            self._grid[ny][nx] = particle
                            self._grid[y][x] = 0
                            break

    def pre(self, ctx: Context, buffer: Buffer) -> dict[str, Any]:
        """
        预处理 - 生成粒子并更新物理

        Args:
            ctx: 渲染上下文
            buffer: 当前缓冲区

        Returns:
            状态字典
        """
        spawn_rate = ctx.params.get("spawn_rate", 0.3)
        gravity_speed = max(0, int(ctx.params.get("gravity_speed", 2)))
        particle_types = max(1, int(ctx.params.get("particle_types", 2)))
        warmth = ctx.params.get("warmth", None)
        saturation = ctx.params.get("saturation", None)

        if self._grid is None:
            self._init_state(ctx, spawn_rate, gravity_speed, particle_types)

        # 每走一格就撒一点沙，否则同一批沙粒会排成横条
        # Sow a little on every row the sand falls, or each batch would show as a stripe
        moves = max(1, gravity_speed)
        for _ in range(self._clock.advance(ctx.time, _STEPS_PER_SECOND) * moves):
            self._spawn_particles(ctx, spawn_rate / moves, particle_types)
            if gravity_speed:
                self._physics_step(ctx)

        return {
            "grid": self._grid,
            "warmth": warmth,
            "saturation": saturation,
            "_palette": ctx.params.get("_palette"),
            "height": ctx.height,
        }

    def main(self, x: int, y: int, ctx: Context, state: dict[str, Any]) -> Cell:
        """
        主渲染 - 根据粒子类型和位置生成 Cell

        Args:
            x: 像素 X 坐标
            y: 像素 Y 坐标
            ctx: 渲染上下文
            state: pre() 返回的状态字典

        Returns:
            该位置的 Cell
        """
        grid = state["grid"]
        particle = grid[y][x]

        if particle == 0:
            # Empty cell
            return Cell(char_idx=0, fg=(10, 10, 15), bg=None)

        # Particle present: map type and height to visual
        height_ratio = y / state["height"]
        value = 0.5 + 0.5 * height_ratio

        char_idx = int(clamp(value * 9, 0, 9))

        if state.get("_palette") or state.get("warmth") is not None:
            # Use resolve_color with type-based hue shift
            shifted_value = (value + (particle - 1) * 0.3) % 1.0
            color = resolve_color(
                shifted_value,
                palette=state.get("_palette"),
                warmth=state.get("warmth"),
                saturation=state.get("saturation"),
                color_scheme=state.get("color_scheme"),
            )
        else:
            # Use predefined sand colors
            type_idx = (particle - 1) % len(_SAND_COLORS)
            sand_palette = _SAND_COLORS[type_idx]
            brightness_idx = int(clamp(height_ratio * (len(sand_palette) - 1), 0, len(sand_palette) - 1))
            color = sand_palette[brightness_idx]

        return Cell(char_idx=char_idx, fg=color, bg=None)

    def post(self, ctx: Context, buffer: Buffer, state: dict[str, Any]) -> None:
        """后处理 - 落沙游戏不需要后处理"""
        pass
