"""
生命游戏细胞自动机 - Conway's Game of Life Cellular Automaton

经典 B3/S23 规则的生命游戏，使用环形拓扑（边界环绕）。
通过 ValueNoise 生成有机分布的初始种子，追踪细胞存活年龄以映射颜色。

算法:
    1. 随机撒下初始细胞，疏密由 ValueNoise 决定
    2. 先推进两秒的代数，之后按时间推进，每代使用 B3/S23 规则:
       - 死亡细胞恰好有 3 个邻居时复活
       - 存活细胞有 2 或 3 个邻居时存活，否则死亡
    3. 存活细胞年龄递增，死亡细胞年龄归零
    4. 年龄映射到字符密度和颜色亮度

用法/Usage::

    from procedural.effects import get_effect

    gol = get_effect('game_of_life')
    ctx = Context(
        width=160, height=160, time=1.5, frame=90,
        seed=42, rng=random.Random(42),
        params={'density': 0.4, 'speed': 5.0, 'wrap': True}
    )

    state = gol.pre(ctx, buffer)
    cell = gol.main(80, 80, ctx, state)
"""

import random
from typing import Any

from procedural.types import Context, Cell, Buffer
from procedural.core.mathx import clamp
from procedural.core.noise import ValueNoise
from procedural.palette import value_to_color, value_to_color_continuous, resolve_color
from .base import BaseEffect, StepClock

__all__ = ["GameOfLifeEffect"]


class GameOfLifeEffect(BaseEffect):
    """
    生命游戏效果 - Conway's Game of Life Effect

    B3/S23 规则细胞自动机，支持环形拓扑和细胞年龄追踪。

    参数 (从 ctx.params 读取):
        density: 初始填充比例 (默认 0.4, 范围 0.3-0.7)
        speed: 每秒代数 (默认 5.0)
        wrap: 是否使用环形拓扑 (默认 True)
    """

    def __init__(self):
        self._grid = None
        self._age = None
        self._clock = StepClock()

    def _init_state(self, ctx: Context) -> None:
        """
        初始化网格 - Scatter the first cells, denser where the noise is high

        成片的实心色块一代就会因拥挤死光，所以细胞是随机撒的，噪声只决定疏密。
        Solid blobs die of overcrowding within a generation, so cells are scattered
        at random and the noise only sets how densely.
        """
        w, h = ctx.width, ctx.height
        density = ctx.params.get("density", 0.4)
        noise = ValueNoise(seed=ctx.seed)
        noise_scale = 0.08
        rng = random.Random(f"{ctx.seed}:life")

        self._grid = []
        self._age = []
        for y in range(h):
            row = []
            age_row = []
            for x in range(w):
                val = noise(x * noise_scale, y * noise_scale)
                alive = 1 if rng.random() < density * (0.4 + 1.2 * val) else 0
                row.append(alive)
                age_row.append(1 if alive else 0)
            self._grid.append(row)
            self._age.append(age_row)

    def _step(self, w: int, h: int, wrap: bool) -> None:
        """推进一代 - Advance one generation"""
        grid = self._grid
        empty = [0] * w
        new_grid = []
        new_age = []
        for y in range(h):
            above = grid[y - 1] if wrap or y > 0 else empty
            row = grid[y]
            below = grid[(y + 1) % h] if wrap or y < h - 1 else empty
            # 每列三格之和，再横向相加就是九宫格 - Column sums, added sideways, give the 3x3 block
            columns = [a + b + c for a, b, c in zip(above, row, below)]
            left = [columns[-1] if wrap else 0, *columns[:-1]]
            right = [*columns[1:], columns[0] if wrap else 0]
            alive = [
                1 if block == 3 or (block == 4 and cell) else 0
                for block, cell in zip(map(sum, zip(left, columns, right)), row)
            ]
            new_grid.append(alive)
            new_age.append([a + 1 if now else 0 for now, a in zip(alive, self._age[y])])
        self._grid = new_grid
        self._age = new_age

    def pre(self, ctx: Context, buffer: Buffer) -> dict[str, Any]:
        """
        预处理 - 推进生命游戏

        Args:
            ctx: 渲染上下文
            buffer: 当前缓冲区

        Returns:
            状态字典
        """
        speed = ctx.params.get("speed", 5.0)
        wrap = ctx.params.get("wrap", True)
        warmth = ctx.params.get("warmth", None)
        saturation = ctx.params.get("saturation", None)

        w, h = ctx.width, ctx.height
        steps = self._clock.advance(ctx.time, speed)
        if self._grid is None:
            self._init_state(ctx)
            # 初始噪声只是一片色块，先跑两秒，静态图也能看到演化后的图案
            # The starting noise is only blobs. Two seconds of play first, so that
            # a still image shows the patterns the rules make
            steps = min(30, round(speed * 2))
        for _ in range(steps):
            self._step(w, h, wrap)

        return {
            "grid": self._grid,
            "age": self._age,
            "warmth": warmth,
            "saturation": saturation,
            "_palette": ctx.params.get("_palette"),
        }

    def main(self, x: int, y: int, ctx: Context, state: dict[str, Any]) -> Cell:
        """
        主渲染 - 根据细胞状态和年龄生成 Cell

        Args:
            x: 像素 X 坐标
            y: 像素 Y 坐标
            ctx: 渲染上下文
            state: pre() 返回的状态字典

        Returns:
            该位置的 Cell
        """
        grid = state["grid"]
        age = state["age"]

        alive = grid[y][x]
        cell_age = age[y][x]

        if alive:
            # Age-based brightness: older cells are brighter
            age_val = clamp(cell_age / 20.0, 0.0, 1.0)
            value = 0.5 + 0.5 * age_val
            char_idx = int(clamp(value * 9, 0, 9))

            color = resolve_color(
                value,
                palette=state.get("_palette"),
                warmth=state.get("warmth"),
                saturation=state.get("saturation"),
                color_scheme=state.get("color_scheme", "matrix"),
            )
        else:
            # Dead cell: dim glow based on nearby alive cells
            glow = 0
            w, h = ctx.width, ctx.height
            for dy in (-1, 0, 1):
                for dx in (-1, 0, 1):
                    if dx == 0 and dy == 0:
                        continue
                    nx = (x + dx) % w
                    ny = (y + dy) % h
                    glow += grid[ny][nx]

            if glow > 0:
                glow_val = clamp(glow / 8.0, 0.0, 0.15)
                char_idx = 0
                color = resolve_color(
                    glow_val,
                    palette=state.get("_palette"),
                    warmth=state.get("warmth"),
                    saturation=state.get("saturation"),
                    color_scheme=state.get("color_scheme", "matrix"),
                )
            else:
                char_idx = 0
                color = (0, 0, 0)

        return Cell(char_idx=char_idx, fg=color, bg=None)

    def post(self, ctx: Context, buffer: Buffer, state: dict[str, Any]) -> None:
        """后处理 - 生命游戏不需要后处理"""
        pass
