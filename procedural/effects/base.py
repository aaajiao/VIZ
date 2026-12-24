"""
效果基类和辅助函数 - Effect Base Classes and Utilities

提供效果实现的通用工具和基类。

用法::

    from procedural.effects.base import BaseEffect

    class MyEffect(BaseEffect):
        def main(self, x, y, ctx, state):
            # 实现主渲染逻辑
            return Cell(...)
"""

from typing import Any

from procedural.types import Context, Cell, Buffer

__all__ = [
    "BaseEffect",
    "StepClock",
]


class StepClock:
    """
    模拟步数时钟 - Turns elapsed time into simulation steps

    模拟类效果按时间推进而不是按帧推进，这样速度与 fps 无关，时间 0 也总是同一个画面。
    Simulations advance by time, not by frame, so their speed does not depend on
    the fps and time 0 is always the same picture.
    """

    def __init__(self):
        self._last = None
        self._due = 0.0

    def advance(self, time, rate, limit=60):
        """
        距离上一帧该走几步 - Steps to run since the previous frame

        Args:
            time: 当前时间 (秒)
            rate: 每秒步数
            limit: 一帧最多几步，时间跳得再远也不会卡住
        """
        elapsed = 0.0 if self._last is None else max(0.0, time - self._last)
        self._last = time
        self._due += elapsed * rate
        steps = int(self._due + 1e-6)
        self._due -= steps
        return min(steps, limit)


class BaseEffect:
    """
    效果基类 - Base Effect Class

    提供 pre() 和 post() 的默认实现，子类只需实现 main() 方法。

    适用于不需要预处理或后处理的简单效果。

    示例::

        class SimpleEffect(BaseEffect):
            def main(self, x, y, ctx, state):
                value = (x + y) / (ctx.width + ctx.height)
                char_idx = int(value * 9)
                return Cell(char_idx=char_idx, fg=(255, 255, 255), bg=None)
    """

    def pre(self, ctx: Context, buffer: Buffer) -> dict[str, Any]:
        """
        默认预处理 - 返回空状态字典

        子类可覆盖此方法以添加预处理逻辑。

        Args:
            ctx: 渲染上下文
            buffer: 当前缓冲区

        Returns:
            空字典 {}
        """
        return {}

    def main(self, x: int, y: int, ctx: Context, state: dict[str, Any]) -> Cell:
        """
        主渲染方法 - 必须由子类实现

        Args:
            x: 像素 X 坐标
            y: 像素 Y 坐标
            ctx: 渲染上下文
            state: pre() 返回的状态字典

        Returns:
            该位置的 Cell

        Raises:
            NotImplementedError: 如果子类未实现
        """
        raise NotImplementedError("Subclass must implement main() method")

    def post(self, ctx: Context, buffer: Buffer, state: dict[str, Any]) -> None:
        """
        默认后处理 - 无操作

        子类可覆盖此方法以添加后处理逻辑。

        Args:
            ctx: 渲染上下文
            buffer: 渲染后的缓冲区
            state: pre() 返回的状态字典
        """
        pass
