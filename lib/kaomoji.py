"""
Kaomoji Selection Module
颜文字选取模块

按情绪选颜文字，数据在 kaomoji_data.py，绘制在 lib/text.py。

选取顺序::

    1. 精确匹配: mood 在 KAOMOJI_SINGLE 中有直接 key → 单行颜文字
    2. 父类兜底: 通过 MOOD_CATEGORIES 解析到 bull/bear/neutral

KAOMOJI_MULTILINE 里的每种情绪都有单行颜文字，所以多行版本不会被自动选中。
"""

import random

from lib.kaomoji_data import (
    KAOMOJI_SINGLE,
    KAOMOJI_MULTILINE,
    MOOD_CATEGORIES,
)


def pick_kaomoji(mood, rng=None):
    """
    选一个颜文字 - Pick one face for a mood

    选择策略:
        - 优先从 KAOMOJI_SINGLE 精确匹配 mood（品种最丰富）
        - 如果 mood 不在 KAOMOJI_SINGLE 中，尝试 KAOMOJI_MULTILINE（目前没有这样的 mood）
        - 最终 fallback 到父类

    参数:
        mood: 情绪类型 ('happy', 'love', 'sad', 'angry', 'bull', 'bear', ...)
        rng: random.Random 对象 (可选，用于可复现性)

    返回:
        单行颜文字为字符串，多行颜文字为字符串列表
    """
    _rng = rng or random
    mood_lower = str(mood).lower()

    for key in (mood_lower, _normalize_mood(mood_lower)):
        if key in KAOMOJI_SINGLE:
            return _rng.choice(KAOMOJI_SINGLE[key])
        if key in KAOMOJI_MULTILINE:
            return _rng.choice(KAOMOJI_MULTILINE[key])
    return ""


def _normalize_mood(mood):
    """
    将任意情绪名称规范化为标准父类

    精确匹配优先：如果 mood 本身就是 KAOMOJI_SINGLE 的 key，
    直接返回该 mood（不压缩到父类）。

    参数:
        mood: 情绪名称

    返回:
        标准情绪类别 ('bull', 'bear', 'neutral') 或精确 mood 名
    """
    mood_lower = str(mood).lower()

    # 精确匹配：mood 自身就是数据 key
    if mood_lower in KAOMOJI_SINGLE:
        return mood_lower

    # 父类映射
    for category, moods in MOOD_CATEGORIES.items():
        if mood_lower in moods:
            return category

    return "neutral"
