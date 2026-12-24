"""
SDF 形状效果 - SDF Shapes Effect

实现多个 SDF 形状的平滑混合，类似 play.core/balls.js 的效果。

原理:
    使用有符号距离场 (Signed Distance Functions) 定义多个几何形状，
    通过 smooth union 操作将它们平滑混合，产生有机的融合效果。
    距离值映射到字符密度和颜色，形成视觉层次。

算法:
    1. 预计算多个形状的位置和半径
    2. 对每个像素，计算到所有形状的 SDF 距离
    3. 使用 op_smooth_union 平滑合并所有距离
    4. 将距离值映射到 0-1 范围
    5. 根据距离值选择字符和颜色

参考:
    - play.core/sdf.js - SDF 基础函数
    - play.core/balls.js - 多球体融合效果

用法::

    from procedural.effects import get_effect

    sdf = get_effect('sdf_shapes')
    ctx = Context(
        width=160, height=160, time=1.5, frame=90,
        seed=42, rng=random.Random(42),
        params={
            'shape_count': 5,
            'shape_type': 'circle',  # 'circle', 'box', 'ring' or 'cross'
            'radius_min': 0.05,
            'radius_max': 0.15,
            'smoothness': 0.1,
            'animate': True,
        }
    )

    state = sdf.pre(ctx, buffer)
    cell = sdf.main(80, 80, ctx, state)
"""

import math
from typing import Any

from procedural.types import Context, Cell, Buffer
from procedural.core.vec import Vec2
from procedural.core.sdf import sd_box, sd_circle, sd_ring, op_smooth_union
from procedural.core.mathx import clamp, map_range
from procedural.palette import value_to_color, value_to_color_continuous, resolve_color
from .base import BaseEffect

__all__ = ["SDFShapesEffect"]

# 圆环线宽和十字臂宽，相对形状半径 - Ring stroke and cross arm width, relative to the radius
_STROKE = 0.25


def _shape_distance(shape_type: str, p: Vec2, center: Vec2, radius: float) -> float:
    """单个形状的有符号距离 - Signed distance to one shape"""
    if shape_type == "box":
        return sd_box(p, center, Vec2(radius, radius))
    if shape_type == "ring":
        return sd_ring(p, center, radius, radius * _STROKE)
    if shape_type == "cross":
        arm = radius * _STROKE
        return min(
            sd_box(p, center, Vec2(radius, arm)),
            sd_box(p, center, Vec2(arm, radius)),
        )
    return sd_circle(p, center, radius)


class SDFShapesEffect(BaseEffect):
    """
    SDF 形状效果 - 多个 SDF 形状平滑混合

    通过有符号距离场实现多个形状的有机融合。

    参数 (从 ctx.params 读取):
        shape_count: 形状数量 (默认 5, 范围 1-10)
        shape_type: 形状类型 'circle' / 'box' / 'ring' / 'cross' (默认 'circle')
        radius_min: 最小半径 (默认 0.05, 范围 0.02-0.1)
        radius_max: 最大半径 (默认 0.15, 范围 0.1-0.3)
        smoothness: 平滑系数 (默认 0.1, 范围 0.05-0.3，越大越圆滑)
        animate: 是否动画 (默认 True)
        speed: 动画速度 (默认 1.0, 范围 0.1-5.0)

    参数范围说明:
        - shape_count: 1 (单形状) 到 10 (复杂融合)
        - radius_min: 0.02 (微小) 到 0.1 (中等)
        - radius_max: 0.1 (中等) 到 0.3 (大型)
        - smoothness: 0.05 (尖锐) 到 0.3 (柔和)
        - speed: 0.1 (缓慢) 到 5.0 (快速)

    示例::

        ctx.params = {
            'shape_count': 8,
            'shape_type': 'circle',
            'radius_min': 0.08,
            'radius_max': 0.2,
            'smoothness': 0.15,
            'animate': True,
            'speed': 0.5,
        }
    """

    def pre(self, ctx: Context, buffer: Buffer) -> dict[str, Any]:
        """
        预处理 - 生成形状位置和属性

        Args:
            ctx: 渲染上下文
            buffer: 当前缓冲区

        Returns:
            状态字典，包含:
                - shapes: 形状列表 [{'center': Vec2, 'radius': float, 'phase': float}, ...]
                - shape_type: 形状类型
                - smoothness: 平滑系数
                - animate: 是否动画
                - speed: 动画速度
        """
        # 提取参数
        shape_count = max(0, int(ctx.params.get("shape_count", 5)))
        shape_type = ctx.params.get("shape_type", "circle")
        radius_min = ctx.params.get("radius_min", 0.05)
        radius_max = ctx.params.get("radius_max", 0.15)
        smoothness = ctx.params.get("smoothness", 0.1)
        animate = ctx.params.get("animate", True)
        speed = ctx.params.get("speed", 1.0)

        # 生成形状
        aspect = ctx.width / ctx.height if ctx.height > 0 else 1.0
        shapes = []
        for i in range(shape_count):
            # 使用 RNG 生成随机位置和半径。x 和 main() 里一样乘宽高比，否则横图里形状全挤在左半边
            # x is scaled by the aspect ratio as in main(), or shapes crowd the left half in landscape
            x = ctx.rng.uniform(0.2, 0.8) * aspect
            y = ctx.rng.uniform(0.2, 0.8)
            radius = ctx.rng.uniform(radius_min, radius_max)
            # 每个形状有独立的相位偏移（用于动画）
            phase = ctx.rng.uniform(0, math.pi * 2)

            shapes.append(
                {
                    "center": Vec2(x, y),
                    "radius": radius,
                    "phase": phase,
                }
            )

        # 连续颜色参数
        warmth = ctx.params.get("warmth", None)
        saturation = ctx.params.get("saturation", None)

        return {
            "shapes": shapes,
            "shape_type": shape_type,
            "smoothness": smoothness,
            "animate": animate,
            "speed": speed,
            "warmth": warmth,
            "saturation": saturation,
            "_palette": ctx.params.get("_palette"),
        }

    def main(self, x: int, y: int, ctx: Context, state: dict[str, Any]) -> Cell:
        """
        主渲染 - 计算 SDF 距离并映射到字符和颜色

        算法:
            1. 归一化坐标到 0-1
            2. 对每个形状计算 SDF 距离
            3. 使用 smooth union 合并所有距离
            4. 距离值映射到 0-1 (负值=内部, 正值=外部)
            5. 根据值选择字符和颜色

        Args:
            x: 像素 X 坐标
            y: 像素 Y 坐标
            ctx: 渲染上下文
            state: pre() 返回的状态字典

        Returns:
            该位置的 Cell (字符索引 + 颜色)
        """
        # 提取状态
        shapes = state["shapes"]
        shape_type = state["shape_type"]
        smoothness = state["smoothness"]
        animate = state["animate"]
        speed = state["speed"]

        # 归一化坐标 (0-1)
        u = x / ctx.width
        v = y / ctx.height

        # 宽高比校正
        aspect = ctx.width / ctx.height if ctx.height > 0 else 1.0
        u *= aspect

        # 当前采样点
        p = Vec2(u, v)

        # 时间参数
        t = ctx.time * speed if animate else 0.0

        # === SDF 核心算法 ===
        # 不能从无穷大开始合并：inf * 0 是 NaN，会让整个画面变成常数
        # Do not start the union at infinity: inf * 0 is NaN and flattens the picture
        d = None

        # 遍历所有形状，计算 smooth union
        for shape in shapes:
            # 动画：形状中心随时间移动
            if animate:
                # 使用正弦波产生循环运动
                offset_x = math.sin(t + shape["phase"]) * 0.1
                offset_y = math.cos(t * 0.7 + shape["phase"]) * 0.1
                center = Vec2(
                    shape["center"].x + offset_x, shape["center"].y + offset_y
                )
            else:
                center = shape["center"]

            # 计算形状的 SDF 距离
            d_shape = _shape_distance(shape_type, p, center, shape["radius"])

            # 平滑合并
            d = d_shape if d is None else op_smooth_union(d, d_shape, smoothness)

        # === 距离值映射 ===
        # 将距离映射到 0-1 范围
        # 负值 (内部) → 1.0, 正值 (外部) → 0.0
        # 使用缩放因子控制过渡区域宽度
        scale_factor = 5.0
        value = 0.0 if d is None else clamp(1.0 - d * scale_factor, 0.0, 1.0)

        # === 映射到字符 ===
        # 使用 10 级字符梯度 (0-9)
        char_idx = int(clamp(value * 9, 0, 9))

        # === 映射到颜色 ===
        color_value = (value + t * 0.05) % 1.0
        color = resolve_color(
            color_value,
            palette=state.get("_palette"),
            warmth=state.get("warmth"),
            saturation=state.get("saturation"),
            color_scheme=state.get("color_scheme", "plasma"),
        )

        # 返回 Cell
        return Cell(
            char_idx=char_idx,
            fg=color,
            bg=None,  # 透明背景
        )

    def post(self, ctx: Context, buffer: Buffer, state: dict[str, Any]) -> None:
        """
        后处理 - SDF 形状不需要后处理

        Args:
            ctx: 渲染上下文
            buffer: 渲染后的缓冲区
            state: pre() 返回的状态字典
        """
        pass  # 无需后处理
