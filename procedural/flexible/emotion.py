"""
VAD 连续情感空间 - Valence-Arousal-Dominance Emotion Space

用三维连续向量取代离散情绪分类 (bull/bear/neutral)，
实现无限粒度的情感表达。

维度说明::

    Valence   [-1, +1]  消极 ←→ 积极 (不愉快到愉快)
    Arousal   [-1, +1]  平静 ←→ 激动 (低唤醒到高唤醒)
    Dominance [-1, +1]  顺从 ←→ 支配 (无力到掌控)

用法::

    from procedural.flexible.emotion import EmotionVector, text_to_emotion

    # 从文本自动推断
    ev = text_to_emotion("市场暴跌 恐慌蔓延")
    # → EmotionVector(valence=-0.79, arousal=0.85, dominance=-0.65)

    # 直接构造
    ev = EmotionVector(valence=0.5, arousal=0.3, dominance=0.1)

    # 插值两种情绪
    ev3 = ev1.lerp(ev2, t=0.5)

    # 转换为视觉参数
    params = ev.to_visual_params()
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from typing import Any

from procedural.core.mathx import clamp, mix


@dataclass
class EmotionVector:
    """
    VAD 情感向量 - 三维连续情感表示

    属性:
        valence: 效价 [-1, +1] (消极到积极)
        arousal: 唤醒度 [-1, +1] (平静到激动)
        dominance: 支配度 [-1, +1] (顺从到支配)
    """

    valence: float = 0.0
    arousal: float = 0.0
    dominance: float = 0.0

    def __post_init__(self):
        self.valence = clamp(self.valence, -1.0, 1.0)
        self.arousal = clamp(self.arousal, -1.0, 1.0)
        self.dominance = clamp(self.dominance, -1.0, 1.0)

    def as_tuple(self) -> tuple[float, float, float]:
        return (self.valence, self.arousal, self.dominance)

    def magnitude(self) -> float:
        """向量长度 (情感强度)"""
        return math.sqrt(
            self.valence ** 2 + self.arousal ** 2 + self.dominance ** 2
        )

    def normalized(self) -> EmotionVector:
        """归一化到单位球面"""
        m = self.magnitude()
        if m < 1e-10:
            return EmotionVector(0.0, 0.0, 0.0)
        return EmotionVector(
            self.valence / m, self.arousal / m, self.dominance / m
        )

    def lerp(self, other: EmotionVector, t: float) -> EmotionVector:
        """线性插值"""
        return EmotionVector(
            valence=mix(self.valence, other.valence, t),
            arousal=mix(self.arousal, other.arousal, t),
            dominance=mix(self.dominance, other.dominance, t),
        )

    def slerp(self, other: EmotionVector, t: float) -> EmotionVector:
        """
        球面线性插值：方向沿球面走，长度线性过渡；超出 [-1, 1] 的分量会被截断
        """
        length0, length1 = self.magnitude(), other.magnitude()
        if length0 < 1e-10 or length1 < 1e-10:
            return self.lerp(other, t)
        v0 = self.normalized().as_tuple()
        v1 = other.normalized().as_tuple()

        omega = math.acos(clamp(sum(a * b for a, b in zip(v0, v1)), -1.0, 1.0))
        so = math.sin(omega)
        if so < 1e-6:
            # 同向或正好相反，没有唯一的弧 - Parallel or opposite: no single arc
            return self.lerp(other, t)

        length = mix(length0, length1, t)
        s0 = length * math.sin((1 - t) * omega) / so
        s1 = length * math.sin(t * omega) / so
        return EmotionVector(*(s0 * a + s1 * b for a, b in zip(v0, v1)))

    def distance(self, other: EmotionVector) -> float:
        """欧几里得距离"""
        return math.sqrt(
            (self.valence - other.valence) ** 2
            + (self.arousal - other.arousal) ** 2
            + (self.dominance - other.dominance) ** 2
        )

    def to_visual_params(self) -> dict[str, Any]:
        """
        将情感向量映射到连续视觉参数空间

        返回连续参数字典。warmth、saturation、brightness、energy、structure、intensity
        在 0-1 之间，其余的范围见下面的代码；octaves 是整数，valence/arousal/dominance 原样返回。

        映射逻辑:
            - valence  → 色温 (冷色到暖色)
            - arousal  → 能量, 频率, 速度, 动画幅度
            - dominance → 结构性, 复杂度, 密度, 对比度 (取绝对值)
            - |valence| 为主, |arousal| 为辅 → 饱和度 (极端情绪更鲜艳)
            - 交叉项   → 亮度, 湍流度
        """
        v, a, d = self.valence, self.arousal, self.dominance

        # 基础映射 (全部映射到 0-1 范围)
        warmth = _remap(v, -1, 1, 0.0, 1.0)
        energy = _remap(a, -1, 1, 0.0, 1.0)
        structure = _remap(d, -1, 1, 0.0, 1.0)

        # 派生参数 (交叉项产生更丰富的变化)
        saturation = clamp(abs(v) * 0.7 + abs(a) * 0.3, 0.15, 1.0)
        turbulence = clamp(abs(v - 0.5) * 0.6 + a * 0.4, 0.0, 1.0)
        intensity = clamp(self.magnitude() / math.sqrt(3), 0.0, 1.0)

        # 具体视觉参数
        return {
            # 颜色空间
            "warmth": warmth,
            "saturation": saturation,
            "brightness": _remap(v * 0.3 + a * 0.5 + d * 0.2, -1, 1, 0.15, 1.0),

            # 效果参数
            "frequency": _remap(a, -1, 1, 0.005, 0.35),
            "speed": _remap(a, -1, 1, 0.1, 7.0),
            "complexity": _remap(d, -1, 1, 0.2, 0.9),
            "octaves": max(1, min(8, int(_remap(d, -1, 1, 1, 8)))),
            "turbulence": turbulence,

            # 动画参数
            "float_amp": _remap(a, -1, 1, 1.0, 8.0),
            "breath_amp": _remap(abs(a), 0, 1, 0.02, 0.15),
            "animation_speed": _remap(a, -1, 1, 0.5, 3.0),

            # 结构参数
            "density": _remap(d, -1, 1, 0.1, 0.8),
            "contrast": _remap(abs(d), 0, 1, 0.8, 1.8),
            "structure": structure,

            # 元参数 (用于文法选择)
            "energy": energy,
            "intensity": intensity,

            # 原始 VAD 值 (供下游使用)
            "valence": v,
            "arousal": a,
            "dominance": d,
        }


# === VAD 锚点 (基于心理学文献) ===

VAD_ANCHORS: dict[str, EmotionVector] = {
    # 基础情绪
    "joy":          EmotionVector(+0.76, +0.48, +0.35),
    "excitement":   EmotionVector(+0.62, +0.75, +0.38),
    "euphoria":     EmotionVector(+0.90, +0.85, +0.60),
    "love":         EmotionVector(+0.85, +0.35, +0.25),
    "calm":         EmotionVector(+0.30, -0.60, +0.20),
    "serenity":     EmotionVector(+0.50, -0.40, +0.30),
    "surprise":     EmotionVector(+0.40, +0.67, -0.13),
    "awe":          EmotionVector(+0.50, +0.55, -0.30),
    "hope":         EmotionVector(+0.55, +0.20, +0.15),
    "nostalgia":    EmotionVector(+0.20, -0.20, -0.10),
    "melancholy":   EmotionVector(-0.30, -0.30, -0.20),
    "anxiety":      EmotionVector(-0.51, +0.50, -0.33),
    "fear":         EmotionVector(-0.64, +0.72, -0.43),
    "panic":        EmotionVector(-0.80, +0.90, -0.60),
    "anger":        EmotionVector(-0.51, +0.42, +0.25),
    "rage":         EmotionVector(-0.70, +0.80, +0.40),
    "sadness":      EmotionVector(-0.63, -0.27, -0.33),
    "despair":      EmotionVector(-0.80, -0.40, -0.70),
    "boredom":      EmotionVector(-0.20, -0.60, -0.20),
    "contempt":     EmotionVector(-0.40, +0.10, +0.50),
    "disgust":      EmotionVector(-0.60, +0.35, +0.20),
    "trust":        EmotionVector(+0.60, -0.10, +0.40),

    # 正价低唤醒 — 填充空缺象限
    "contentment":  EmotionVector(+0.45, -0.35, +0.30),
    "gratitude":    EmotionVector(+0.65, -0.25, +0.15),
    "peace":        EmotionVector(+0.40, -0.55, +0.35),
    "satisfaction": EmotionVector(+0.55, -0.45, +0.45),

    # 负价低唤醒 — 填充空缺象限
    "resignation":  EmotionVector(-0.40, -0.50, -0.45),
    "apathy":       EmotionVector(-0.15, -0.70, -0.35),
    "loneliness":   EmotionVector(-0.55, -0.45, -0.50),
    "wistfulness":  EmotionVector(-0.20, -0.35, -0.15),

    # 市场情绪 (兼容旧系统)
    "bull":         EmotionVector(+0.70, +0.50, +0.40),
    "bear":         EmotionVector(-0.60, +0.40, -0.30),
    "neutral":      EmotionVector(+0.00, -0.10, +0.00),
    "volatile":     EmotionVector(-0.10, +0.80, -0.20),
}


# === 文本关键词到 VAD 偏移量 ===

_WORD_VAD: dict[str, tuple[float, float, float]] = {
    # 积极高唤醒 (V+, A+)
    "surge": (+0.6, +0.7, +0.3), "rally": (+0.6, +0.6, +0.3),
    "soar": (+0.7, +0.8, +0.4), "boom": (+0.5, +0.8, +0.3),
    "rocket": (+0.7, +0.9, +0.4), "moon": (+0.6, +0.7, +0.3),
    "bull": (+0.5, +0.4, +0.3), "bullish": (+0.5, +0.4, +0.3),
    "gain": (+0.4, +0.3, +0.2), "rise": (+0.3, +0.3, +0.1),
    "up": (+0.3, +0.2, +0.1), "high": (+0.3, +0.3, +0.2),
    "record": (+0.5, +0.5, +0.3), "breakthrough": (+0.6, +0.6, +0.4),
    "positive": (+0.4, +0.1, +0.2),

    # 积极低唤醒 (V+, A-)
    "stable": (+0.3, -0.3, +0.3), "steady": (+0.3, -0.3, +0.3),
    "calm": (+0.3, -0.6, +0.2), "safe": (+0.4, -0.3, +0.3),
    "recover": (+0.3, -0.1, +0.2),

    # 消极高唤醒 (V-, A+)
    "crash": (-0.8, +0.9, -0.5), "panic": (-0.7, +0.9, -0.6),
    "plunge": (-0.7, +0.8, -0.4), "collapse": (-0.8, +0.7, -0.5),
    "crisis": (-0.6, +0.7, -0.4), "fear": (-0.6, +0.6, -0.4),
    "volatile": (-0.1, +0.8, -0.2), "chaos": (-0.5, +0.9, -0.3),
    "shock": (-0.5, +0.8, -0.3), "turmoil": (-0.5, +0.7, -0.3),
    "sell": (-0.3, +0.4, -0.1), "dump": (-0.5, +0.6, -0.2),
    "bear": (-0.5, +0.3, -0.2), "bearish": (-0.5, +0.3, -0.2),

    # 消极低唤醒 (V-, A-)
    "decline": (-0.4, -0.1, -0.2), "fall": (-0.3, +0.1, -0.1),
    "drop": (-0.3, +0.2, -0.1), "loss": (-0.4, -0.1, -0.2),
    "down": (-0.3, +0.1, -0.1), "low": (-0.2, -0.2, -0.1),
    "weak": (-0.3, -0.3, -0.3), "stagnant": (-0.2, -0.5, -0.2),
    "negative": (-0.4, +0.1, -0.2), "sad": (-0.6, -0.3, -0.3),

    # 中文关键词
    "暴涨": (+0.7, +0.9, +0.4), "暴跌": (-0.8, +0.9, -0.5),
    "上涨": (+0.4, +0.3, +0.2), "下跌": (-0.4, +0.2, -0.2),
    "恐慌": (-0.7, +0.9, -0.6), "稳定": (+0.3, -0.3, +0.3),
    "牛市": (+0.6, +0.5, +0.4), "熊市": (-0.5, +0.3, -0.3),
    "崩盘": (-0.9, +0.9, -0.6), "狂热": (+0.5, +0.9, +0.3),
    "焦虑": (-0.5, +0.6, -0.3), "平静": (+0.3, -0.6, +0.2),
    "喜悦": (+0.7, +0.5, +0.3), "悲伤": (-0.6, -0.3, -0.3),
    "愤怒": (-0.5, +0.6, +0.3), "惊喜": (+0.5, +0.7, -0.1),
    "绝望": (-0.8, -0.4, -0.7), "希望": (+0.5, +0.2, +0.2),
    "美丽": (+0.6, +0.2, +0.2), "创新": (+0.5, +0.4, +0.3),
    "突破": (+0.6, +0.6, +0.4), "震撼": (+0.3, +0.8, -0.2),
}


# 情绪名本身也是关键词，neutral 除外 - The emotion names are keywords too, except neutral
for _name, _anchor in VAD_ANCHORS.items():
    if _name != "neutral":
        _WORD_VAD.setdefault(_name, _anchor.as_tuple())

# 日常说法 → 情绪锚点 - Everyday words for the anchors
for _name, _words in {
    "joy": "happy happier happiest happiness joyful glad delighted cheerful 高兴 开心 快乐 幸福 欢乐",
    "excitement": "excited exciting thrilled 兴奋 激动",
    "euphoria": "euphoric ecstatic 狂喜",
    "love": "loving adore 热爱 喜爱 喜欢 爱情",
    "surprise": "surprised surprising amazed 惊讶 意外",
    "awe": "awesome 敬畏",
    "hope": "hopeful optimistic optimism 乐观 期待",
    "gratitude": "grateful thankful thanks 感恩 感激 感谢",
    "satisfaction": "satisfied proud 满意 自豪",
    "contentment": "满足",
    "peace": "peaceful relaxed 宁静 安静 放松 和平",
    "nostalgia": "nostalgic 怀旧 怀念",
    "trust": "confident confidence 信任 信心",
    "sadness": "unhappy sorrow grief 难过 伤心 悲痛",
    "despair": "hopeless desperate",
    "anger": "angry mad 生气",
    "rage": "furious 暴怒",
    "fear": "afraid scared scary terrified 害怕 恐惧 可怕",
    "anxiety": "anxious worried worry nervous 担心 不安 紧张",
    "loneliness": "lonely 孤独 寂寞",
    "boredom": "bored boring 无聊",
    "disgust": "disgusted disgusting 厌恶 恶心",
    "melancholy": "depressed gloomy 忧郁 沮丧 失落 失望",
}.items():
    for _word in _words.split():
        _WORD_VAD.setdefault(_word, VAD_ANCHORS[_name].as_tuple())

# 市场和天气式说法，以及不规则变形 - More market words, and irregular forms
for _base, _words in {
    "surge": "飙升", "rally": "反弹", "boom": "繁荣", "上涨": "大涨", "下跌": "大跌",
    "plunge": "跳水 plummet tumble", "crisis": "crises 危机", "volatile": "volatility 动荡",
    "gain": "won win", "rise": "rose risen", "high": "higher highest", "stable": "stability",
    "fall": "fell fallen", "loss": "lose lost losing losses", "low": "lower lowest",
    "weak": "weaker weakest weakness", "sell": "sold selloff", "recover": "recovery",
    "chaos": "chaotic", "shock": "shocking",
}.items():
    for _word in _words.split():
        _WORD_VAD.setdefault(_word, _WORD_VAD[_base])

_EN_NEGATIONS = {"no", "not", "never", "without", "cannot"}
# 否定词后面最多隔几个词仍然有效 - How many words a negation reaches
_NEGATION_REACH = 3
# "no doubt"、"no 1"、"not only" 不是否定 - These are not negations
_EN_NOT_NEGATED = re.compile(r"\b(?:no (?=doubt\b|wonder\b|\d)|not (?=only\b|just\b))")
# 否定词和情绪词之间可以有程度词，例如 "不是很开心"。"特别"、"分别" 里的 "别" 不算否定。
# Degree words may stand between a negation and the emotion word. The last
# character of 特别 (especially) or 分别 (respectively) is not a negation.
_ZH_NEGATED = re.compile(
    r"(?:[不没无未]|(?<![特分个级区性差类识辨离永惜送道])别)"
    r"(?:有|是|再|要|会|能|用|必|需|太|很|那么|这么|怎么|什么|特别|非常|十分|任何|一点){0,3}$"
)
_ZH_KEYWORDS = re.compile(
    "|".join(sorted((w for w in _WORD_VAD if not w.isascii()), key=len, reverse=True))
)


def _lookup_word(word: str) -> tuple[float, float, float] | None:
    """查英文词，去掉常见词尾再试 - Look a word up, then again without common endings"""
    stems = [word]
    for ending, replacements in (
        ("ies", ("y",)), ("ied", ("y",)),
        ("s", ("",)), ("es", ("",)),
        ("ed", ("", "e")), ("ing", ("", "e")),
    ):
        if word.endswith(ending) and len(word) - len(ending) >= 2:
            stem = word[: -len(ending)]
            stems += [stem + r for r in replacements]
            if ending in ("ed", "ing"):
                if stem[-1] == stem[-2]:  # dropped → drop
                    stems.append(stem[:-1])
                if stem.endswith("ck"):  # panicked → panic
                    stems.append(stem[:-1])
    for stem in stems:
        if stem in _WORD_VAD:
            return _WORD_VAD[stem]
    return None


def find_emotion_words(text: str) -> list[tuple[float, float, float]]:
    """
    找出文本里的情绪词 - Find the emotion words in a text

    返回每个词的 VAD 偏移。被否定的词取相反方向的一半，例如 "no panic" 偏平静。
    Returns one VAD offset per word. A negated word counts as half of its
    opposite, so "no panic" leans calm.
    """
    found: list[tuple[float, float, float]] = []

    def add(vad: tuple[float, float, float], negated: bool) -> None:
        factor = -0.5 if negated else 1.0
        found.append((vad[0] * factor, vad[1] * factor, vad[2] * factor))

    text = text.lower().replace("\u2019", "'")

    # 英文按分句查词，否定不跨标点 - English goes clause by clause, so a negation
    # does not reach past punctuation
    for clause in re.split(r"[.,;:!?\n，。；：！？、]", text):
        reach = 0
        clause = _EN_NOT_NEGATED.sub("", clause)
        for word in re.findall(r"[a-z]+(?:'[a-z]+)?", clause):
            if word in _EN_NEGATIONS or word.endswith("n't"):
                reach = _NEGATION_REACH
                continue
            vad = _lookup_word(word.removesuffix("'s"))
            if vad is not None:
                add(vad, negated=reach > 0)
            reach -= 1

    # 中文没有空格，直接匹配子串 - Chinese has no spaces, so match substrings
    for match in _ZH_KEYWORDS.finditer(text):
        before = text[max(0, match.start() - 12) : match.start()]
        add(_WORD_VAD[match.group()], negated=bool(_ZH_NEGATED.search(before)))

    return found


def text_to_emotion(text: str, base: EmotionVector | None = None) -> EmotionVector:
    """
    从文本推断 VAD 情感向量

    把文本里所有情绪词 (见 find_emotion_words) 的 VAD 相加，除以词数的平方根，再用 tanh 压缩，
    支持中英文混合。
    一个词也没认出来时返回 (0, 0, 0)。

    参数:
        text: 输入文本
        base: 基础情感向量 (可选，用于偏置结果)

    返回:
        EmotionVector
    """
    if base is None:
        base = EmotionVector(0.0, 0.0, 0.0)

    words = find_emotion_words(text)
    if words:
        # 使用 tanh 压缩，避免极端值，同时保留方向
        scale = 1.0 / math.sqrt(len(words))  # 词越多，每个词的影响越小
        detected = EmotionVector(
            *(math.tanh(sum(axis) * scale) for axis in zip(*words))
        )
    else:
        detected = EmotionVector(0.0, 0.0, 0.0)

    # 与 base 混合 (detected 权重更高)
    if base.magnitude() > 0.01:
        return detected.lerp(base, 0.3)
    return detected


def emotion_from_name(name: str) -> EmotionVector:
    """
    从预定义情绪名称获取 VAD 向量

    支持旧系统的情绪名称 (bull/bear/euphoria/etc.)
    和新增的细粒度情绪名称。

    参数:
        name: 情绪名称 (如 'joy', 'fear', 'bull')

    返回:
        EmotionVector (如果名称未知，返回 neutral)
    """
    return VAD_ANCHORS.get(name.strip().lower(), VAD_ANCHORS["neutral"])


def blend_emotions(
    emotions: list[EmotionVector],
    weights: list[float] | None = None,
) -> EmotionVector:
    """
    多情感重心混合

    参数:
        emotions: 情感向量列表
        weights: 权重列表 (默认等权重)

    返回:
        混合后的 EmotionVector
    """
    if not emotions:
        return EmotionVector(0.0, 0.0, 0.0)

    if weights is None:
        weights = [1.0 / len(emotions)] * len(emotions)
    else:
        w_sum = sum(weights)
        if w_sum > 0:
            weights = [w / w_sum for w in weights]
        else:
            weights = [1.0 / len(emotions)] * len(emotions)

    v = sum(e.valence * w for e, w in zip(emotions, weights))
    a = sum(e.arousal * w for e, w in zip(emotions, weights))
    d = sum(e.dominance * w for e, w in zip(emotions, weights))

    return EmotionVector(v, a, d)


# === 内部工具 ===

def _remap(value: float, in_min: float, in_max: float,
           out_min: float, out_max: float) -> float:
    """线性范围映射"""
    t = (value - in_min) / (in_max - in_min)
    t = clamp(t, 0.0, 1.0)
    return out_min + t * (out_max - out_min)
