"""
Doom Flame 火焰效果 - Doom Flame Effect

实现经典 Doom 风格的火焰效果，通过热量传播和随机衰减产生动态火焰。

原理:
    1. 底部生成热量 (使用 ValueNoise)
    2. 从下往上逐行传播 (带随机水平偏移)
    3. 随机衰减 (产生火焰的不规则边缘)
    4. 映射到字符密度和热力颜色
    5. 随机偏移和衰减所在的行随时间向上滚动，火舌就跟着往上窜

算法:
    # 底部生成
    heat = (10 + noise(x * 0.05, t) * 30 + noise(x * 0.4, t * 6) * 10) * intensity

    # 向上传播，r 是一张随时间上移的随机表
    src_x = x + choice(r, [-1, 0, 1])
    src_heat = heat_map[src_x, y+1]
    heat_map[x, y] = max(0, src_heat - uniform(r, 0.5, 2.5) * 40 / height)

    # 映射到颜色
    黑 → 深红 → 红 → 橙 → 黄 → 白

参考:
    - play.core/src/programs/demos/doom_flame.js
    - viz/poc_playcore.py:260-343

用法::

    from procedural.effects import get_effect

    flame = get_effect('flame')
    ctx = Context(
        width=160, height=160, time=1.5, frame=90,
        seed=42, rng=random.Random(42),
        params={'intensity': 1.0}
    )

    state = flame.pre(ctx, buffer)
    cell = flame.main(80, 80, ctx, state)
"""

import random
from typing import Any

from procedural.types import Context, Cell, Buffer
from procedural.core.noise import ValueNoise
from procedural.core.mathx import clamp, map_range
from procedural.palette import value_to_color, value_to_color_continuous, resolve_color
from .base import BaseEffect

__all__ = ["DoomFlameEffect"]


class DoomFlameEffect(BaseEffect):
    """
    Doom 风格火焰效果

    通过热量传播和随机衰减产生动态火焰。

    参数 (从 ctx.params 读取):
        intensity: 火焰强度 (默认 1.0, 范围 0.5-3.0)

    参数范围说明:
        - intensity: 0.5 (弱火焰) 到 3.0 (强烈火焰)

    示例::

        ctx.params = {
            'intensity': 1.2,  # 更强的火焰
        }
    """

    def __init__(self):
        self._seed: int | None = None
        self._width = 0
        self._gusts: dict[int, list[float]] = {}

    def _gust(self, number: int) -> list[float]:
        """
        第 number 行随机数 - One row of random numbers, the same whenever it is asked for

        整数部分选左中右，小数部分决定衰减。
        The whole part picks left, middle or right, and the fraction sets the cooling.
        """
        if number not in self._gusts:
            rand = random.Random(f"{self._seed}:flame:{number}").random
            self._gusts[number] = [rand() * 3 for _ in range(self._width)]
        return self._gusts[number]

    def pre(self, ctx: Context, buffer: Buffer) -> dict[str, Any]:
        """
        预处理 - 计算这一刻的热量图

        Args:
            ctx: 渲染上下文
            buffer: 当前缓冲区

        Returns:
            状态字典，包含:
                - heat_map: 热量图 (list[list[float]])
        """
        w, h = ctx.width, ctx.height
        intensity = ctx.params.get("intensity", 1.0)
        if self._seed != ctx.seed or self._width != w:
            self._seed = ctx.seed
            self._width = w
            self._gusts = {}

        # === 底部生成热量 ===
        noise = ValueNoise(seed=ctx.seed)
        t = ctx.time * 0.5  # 时间缩放
        row = [
            min(
                50.0,
                (10 + noise(x * 0.05, t) * 30 + noise(x * 0.4, ctx.time * 6) * 10)
                * intensity,
            )
            for x in range(w)
        ]
        heat_map = [row]

        # === 向上传播 + 随机衰减 ===
        # 衰减按高度折算，火焰占画面的比例与分辨率无关
        # Cooling scales with the height, so the flame fills the same share of any canvas
        cooling = 40 / h
        # 随机行每秒上移画面高度的 3/8 - The random rows climb 3/8 of the height per second
        newest = int(ctx.time * h * 0.375 + 1e-6)
        for distance in range(1, h):
            if max(row) <= 0:
                heat_map.append(row)
                continue
            above = []
            for x, gust in enumerate(self._gust(newest - distance)):
                step = int(gust)
                src = min(w - 1, max(0, x + step - 1))
                above.append(max(0.0, row[src] - ((gust - step) * 2 + 0.5) * cooling))
            heat_map.append(above)
            row = above
        heat_map.reverse()
        # 已经滚出画面的行不会再用到 - Rows that left the canvas are never needed again
        self._gusts = {n: r for n, r in self._gusts.items() if n > newest - h}

        return {
            "heat_map": heat_map,
            "warmth": ctx.params.get("warmth", None),
            "saturation": ctx.params.get("saturation", None),
            "_palette": ctx.params.get("_palette"),
        }

    def main(self, x: int, y: int, ctx: Context, state: dict[str, Any]) -> Cell:
        """
        主渲染 - 为每个像素生成火焰 Cell

        算法:
            1. 从 heat_map 读取热量值
            2. 映射到字符索引 (密度字符)
            3. 映射到颜色 (热力图)

        Args:
            x: 像素 X 坐标
            y: 像素 Y 坐标
            ctx: 渲染上下文
            state: pre() 返回的状态字典

        Returns:
            该位置的 Cell (字符索引 + 颜色)
        """
        # 读取热量值
        heat = state["heat_map"][y][x]

        # 低热量 → 空白
        if heat < 1:
            return Cell(char_idx=0, fg=(0, 0, 0), bg=None)

        # === 映射到字符索引 ===
        # 统一使用 0-9 范围 (与渲染器 char_idx/9.0 归一化兼容)
        char_idx = int(map_range(heat, 0, 50, 0, 9))
        char_idx = int(clamp(char_idx, 0, 9))

        # === 映射到颜色 ===
        heat_norm = clamp(heat / 50, 0.0, 1.0)
        color = resolve_color(
            heat_norm,
            palette=state.get("_palette"),
            warmth=state.get("warmth"),
            saturation=state.get("saturation"),
            color_scheme=state.get("color_scheme", "heat"),
        )

        return Cell(
            char_idx=char_idx,
            fg=color,
            bg=None,
        )

    def post(self, ctx: Context, buffer: Buffer, state: dict[str, Any]) -> None:
        """
        后处理 - Flame 不需要后处理

        Args:
            ctx: 渲染上下文
            buffer: 渲染后的缓冲区
            state: pre() 返回的状态字典
        """
        pass  # Flame 效果不需要后处理
