"""
旋转甜甜圈效果 - Rotating Donut (Torus) Effect

经典 donut.c 算法适配 ASCII 艺术缓冲区渲染。
通过预计算 z-buffer 和光照缓冲区实现高效逐像素输出。

算法:
    1. pre() 阶段遍历环面参数 (theta, phi)
    2. 计算 3D 表面点并施加旋转变换
    3. 投影到 2D 屏幕空间，维护 z-buffer
    4. 计算表面法线与光源方向的点积得到亮度
    5. main() 阶段查表输出字符和颜色

参数:
    R1: 小半径 (截面半径, 默认 1.0)
    R2: 大半径 (环心距, 默认 2.0)
    rotation_speed: 旋转速度 (默认 1.0)
    light_x, light_y, light_z: 光源方向 (默认 0, 1, -1)
    surface_noise: 表面噪声变形量 (默认 0.0, 范围 0.0-1.0)
    asymmetry_x, asymmetry_y: 非均匀缩放 (默认 1.0, 范围 0.3-2.0)
    twist: 沿环面扭曲截面 (默认 0.0, 范围 0.0-2.0)
    count: 环面数量 (默认 1, 范围 1-3)
    ring_offset: 多环面轨道偏移 (默认 0.3)

用法::

    from procedural.effects import get_effect

    donut = get_effect('donut')
    state = donut.pre(ctx, buffer)
    cell = donut.main(80, 80, ctx, state)
"""

import math
from typing import Any

from procedural.types import Context, Cell, Buffer
from procedural.core.mathx import clamp
from procedural.core.noise import ValueNoise
from procedural.palette import value_to_color, value_to_color_continuous, resolve_color
from .base import BaseEffect

try:
    from procedural.core.projection import Vec3, rotate_x, rotate_z, dot3, normalize3
except ImportError:
    from viz.procedural.core.projection import Vec3, rotate_x, rotate_z, dot3, normalize3

__all__ = ["DonutEffect"]

# 观察距离：眼睛到环面中心 - Distance from the eye to the centre of the torus
_VIEW_DISTANCE = 5.0

# 每个环面最多采样几倍于画布格数的点，近处的大环面不会拖慢渲染
# Surface samples per torus, as a multiple of the canvas cells: a cap for huge or very near ones
_MAX_SAMPLES_PER_CELL = 16

# 近处的采样点最大画成几格见方 - Largest block a near sample is drawn as, in cells
_MAX_BLOCK = 8

# 表面噪声沿大圆取这么多点，其余线性插值 - Noise samples along the ring; the rest are interpolated
_NOISE_STEPS = 128


def _steps_around(radius, scale):
    """
    一圈要采多少点，相邻两点才不超过一格 - Samples a circle needs so that neighbours are less than a cell apart

    步数固定时，表面会变成稀疏的网，背面从洞里透出来。
    With a fixed count the surface turns into a sparse mesh with the far side
    showing through the holes.
    """
    # 朝向眼睛的一侧被透视放大 - Perspective enlarges the side that faces the eye
    nearest = max(1.0, _VIEW_DISTANCE - radius)
    return max(24, math.ceil(1.4 * 2.0 * math.pi * radius * scale / nearest))


def _close_pinholes(z_buffer, lum_buffer):
    """
    补上采样漏掉的单个格子 - Fill single cells that the surface samples missed

    取整会漏掉零星的格子。左右或上下两侧都明显更近的格子就是漏点，取两侧的平均。
    Rounding skips a few cells. A cell with a clearly nearer surface on two
    opposite sides is one of them, and takes the average of the two.
    """
    height, width = len(z_buffer), len(z_buffer[0])
    for y in range(1, height - 1):
        above, row, below = z_buffer[y - 1 : y + 2]
        for x in range(1, width - 1):
            side = min(row[x - 1], row[x + 1])
            stack = min(above[x], below[x])
            if row[x] >= 0.95 * max(side, stack):
                continue
            if side >= stack:
                pair = ((y, x - 1), (y, x + 1))
            else:
                pair = ((y - 1, x), (y + 1, x))
            for grid in (z_buffer, lum_buffer):
                grid[y][x] = sum(grid[j][i] for j, i in pair) / 2


class DonutEffect(BaseEffect):
    """
    旋转甜甜圈效果 - Rotating Donut (Torus) Effect

    经典 donut.c 算法的 ASCII 缓冲区实现。

    参数 (从 ctx.params 读取):
        R1: 小半径 (默认 1.0, 范围 0.5-3.0)
        R2: 大半径 (默认 2.0, 范围 1.0-5.0)
        rotation_speed: 旋转速度 (默认 1.0, 范围 0.1-5.0)
        light_x, light_y, light_z: 光源方向分量
        surface_noise: 表面噪声量 (默认 0.0)
        asymmetry_x, asymmetry_y: 非均匀缩放 (默认 1.0)
        twist: 截面扭曲 (默认 0.0)
        count: 环面数量 (默认 1)
        ring_offset: 多环面轨道偏移 (默认 0.3)
    """

    def pre(self, ctx: Context, buffer: Buffer) -> dict[str, Any]:
        """
        预处理 - 预计算 z-buffer 和亮度缓冲区

        遍历环面参数空间，投影到屏幕并记录每个像素的深度和亮度。
        """
        R1 = ctx.params.get("R1", 1.0)
        R2 = ctx.params.get("R2", 2.0)
        speed = ctx.params.get("rotation_speed", 1.0)

        # 光源方向 (归一化)
        lx = ctx.params.get("light_x", 0.0)
        ly = ctx.params.get("light_y", 1.0)
        lz = ctx.params.get("light_z", -1.0)
        light_dir = normalize3(Vec3(lx, ly, lz))

        # 连续颜色参数
        warmth = ctx.params.get("warmth", None)
        saturation = ctx.params.get("saturation", None)

        # 变形参数 - Deformation params
        surface_noise_amt = ctx.params.get("surface_noise", 0.0)
        asymmetry_x = ctx.params.get("asymmetry_x", 1.0)
        asymmetry_y = ctx.params.get("asymmetry_y", 1.0)
        twist = ctx.params.get("twist", 0.0)
        count = max(1, int(ctx.params.get("count", 1)))
        ring_offset = ctx.params.get("ring_offset", 0.3)

        # 噪声源 (用于表面变形)
        noise_fn = None
        if surface_noise_amt > 0:
            noise_fn = ValueNoise(seed=ctx.seed + 99)

        w = ctx.width
        h = ctx.height

        # 初始化缓冲区
        z_buffer = [[0.0] * w for _ in range(h)]
        lum_buffer = [[0.0] * w for _ in range(h)]

        # 旋转角度 (随时间变化)
        A = ctx.time * speed * 0.8
        B = ctx.time * speed * 0.6

        # 屏幕缩放因子：按短边取，横竖画布上都放得下
        # Screen scale from the short side, so the torus fits portrait and landscape canvases
        K2 = _VIEW_DISTANCE
        K1 = min(w, h) * K2 * 3.0 / (8.0 * max(0.1, R1 + R2))
        # 拉伸和噪声让相邻采样点离得更远 - Stretching and noise move neighbouring samples apart
        stretch = max(1.0, abs(asymmetry_x), abs(asymmetry_y)) * (1.0 + max(0.0, surface_noise_amt))

        # 先绕 X 转 A 再绕 Z 转 B，合成一个矩阵 - Rotate by A about X, then by B about Z
        def rotate(v):
            return rotate_z(rotate_x(v, A), B)

        ax, bx, cx = rotate(Vec3(1.0, 0.0, 0.0)), rotate(Vec3(0.0, 1.0, 0.0)), rotate(Vec3(0.0, 0.0, 1.0))
        # 光照只需要法线与光源的点积，把光源转到环面坐标系即可
        # Lighting only needs normal · light, so turn the light into the torus frame instead
        light_x, light_y, light_z = (dot3(axis, light_dir) for axis in (ax, bx, cx))

        phi_steps = _steps_around((R1 + R2) * stretch, K1)
        theta_steps = _steps_around(R1 * stretch, K1)
        excess = phi_steps * theta_steps / (_MAX_SAMPLES_PER_CELL * w * h)
        if excess > 1:
            phi_steps = math.ceil(phi_steps / math.sqrt(excess))
            theta_steps = math.ceil(theta_steps / math.sqrt(excess))
        # 深度为 1 的地方相邻采样点隔几格；离得越近隔得越开，超过一格时每个点就画成一小块
        # Cells between neighbouring samples at depth 1. Nearer parts are spaced wider,
        # and once the gap passes one cell each sample is drawn as a small block
        spacing = 2.0 * math.pi * K1 * stretch * max(R1 / theta_steps, (R1 + R2) / phi_steps)
        phi_table = [
            (phi, math.cos(phi), math.sin(phi))
            for phi in (i * 2.0 * math.pi / phi_steps for i in range(phi_steps))
        ]

        noise_step = 3.0 * 2.0 * math.pi / _NOISE_STEPS

        for torus_idx in range(count):
            # 多环面轨道偏移
            if torus_idx > 0:
                torus_angle = torus_idx * (2.0 * math.pi / count) + ctx.time * 0.3
                offset_x = ring_offset * math.cos(torus_angle)
                offset_y = ring_offset * math.sin(torus_angle)
            else:
                offset_x = 0.0
                offset_y = 0.0

            for j in range(theta_steps):
                theta = j * 2.0 * math.pi / theta_steps
                cos_theta = math.cos(theta)
                sin_theta = math.sin(theta)
                if noise_fn is not None:
                    # 表面噪声变形：这一圈上每个点的小半径 - The tube radius along this circle
                    radii = [
                        R1 * (1.0 + (noise_fn(theta * 3.0, k * noise_step) - 0.5) * 2.0 * surface_noise_amt)
                        for k in range(_NOISE_STEPS + 1)
                    ]

                for i, (phi, cos_phi, sin_phi) in enumerate(phi_table):
                    local_R1 = R1
                    if noise_fn is not None:
                        at = i * _NOISE_STEPS / phi_steps
                        k = int(at)
                        local_R1 = radii[k] + (radii[k + 1] - radii[k]) * (at - k)

                    # 截面扭曲: 根据 phi 旋转截面
                    if twist > 0:
                        ct = math.cos(phi * twist)
                        st = math.sin(phi * twist)
                        deformed_cos = cos_theta * ct - sin_theta * st
                        deformed_sin = cos_theta * st + sin_theta * ct
                    else:
                        deformed_cos = cos_theta
                        deformed_sin = sin_theta

                    # 环面上的圆，绕 Y 轴转 phi 角得到 3D 点 + 非均匀缩放
                    circle_x = R2 + local_R1 * deformed_cos
                    px = circle_x * cos_phi * asymmetry_x + offset_x
                    py = local_R1 * deformed_sin * asymmetry_y + offset_y
                    pz = -circle_x * sin_phi

                    # 旋转并平移到视点前方，深度倒数用于 z-buffer
                    depth = px * ax.z + py * bx.z + pz * cx.z + K2
                    if depth <= 0.1:
                        continue
                    ooz = 1.0 / depth

                    # 投影到屏幕
                    xp = int(w / 2.0 + K1 * ooz * (px * ax.x + py * bx.x + pz * cx.x))
                    yp = int(h / 2.0 - K1 * ooz * (px * ax.y + py * bx.y + pz * cx.y))

                    block = min(_MAX_BLOCK, math.ceil(spacing * ooz))
                    if block > 1:
                        left, top = xp - block // 2, yp - block // 2
                        cells = [
                            (row, col)
                            for row in range(max(0, top), min(h, top + block))
                            for col in range(max(0, left), min(w, left + block))
                            if ooz > z_buffer[row][col]
                        ]
                    elif 0 <= xp < w and 0 <= yp < h and ooz > z_buffer[yp][xp]:
                        cells = ((yp, xp),)
                    else:
                        continue
                    if cells:
                        # 光照：法线 (环面上的法线方向) 点积光源方向
                        lum = (
                            deformed_cos * cos_phi * light_x
                            + deformed_sin * light_y
                            - deformed_cos * sin_phi * light_z
                        )
                        for row, col in cells:
                            z_buffer[row][col] = ooz
                            lum_buffer[row][col] = lum

        _close_pinholes(z_buffer, lum_buffer)

        return {
            "z_buffer": z_buffer,
            "lum_buffer": lum_buffer,
            "warmth": warmth,
            "saturation": saturation,
            "_palette": ctx.params.get("_palette"),
        }

    def main(self, x: int, y: int, ctx: Context, state: dict[str, Any]) -> Cell:
        """
        主渲染 - 查表输出每个像素的字符和颜色
        """
        z_val = state["z_buffer"][y][x]
        lum = state["lum_buffer"][y][x]

        if z_val <= 0.0:
            # 背景 (无环面覆盖)
            return Cell(char_idx=0, fg=(20, 20, 30), bg=None)

        # 亮度映射到 0-1
        value = clamp((lum + 1.0) * 0.5, 0.0, 1.0)

        # 字符索引
        char_idx = int(clamp(value * 9, 0, 9))

        # 颜色映射
        color = resolve_color(
            value,
            palette=state.get("_palette"),
            warmth=state.get("warmth"),
            saturation=state.get("saturation"),
            color_scheme=state.get("color_scheme", "heat"),
        )

        return Cell(char_idx=char_idx, fg=color, bg=None)
