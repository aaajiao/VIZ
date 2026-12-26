# VIZ Emotion Reference

Complete VAD (Valence-Arousal-Dominance) values for all 34 emotions.

| Emotion | 中文 | Valence | Arousal | Dominance | Category |
|---------|------|---------|---------|-----------|----------|
| **euphoria** | 狂喜 | 0.9 | 0.85 | 0.6 | High-energy positive |
| **excitement** | 兴奋 | 0.62 | 0.75 | 0.38 | High-energy positive |
| **joy** | 喜悦 | 0.76 | 0.48 | 0.35 | High-energy positive |
| **surprise** | 惊喜 | 0.4 | 0.67 | -0.13 | High-energy positive |
| **awe** | 敬畏 | 0.5 | 0.55 | -0.3 | High-energy positive |
| **calm** | 平静 | 0.3 | -0.6 | 0.2 | Low-energy positive |
| **serenity** | 安详 | 0.5 | -0.4 | 0.3 | Low-energy positive |
| **love** | 爱 | 0.85 | 0.35 | 0.25 | Low-energy positive |
| **hope** | 希望 | 0.55 | 0.2 | 0.15 | Low-energy positive |
| **trust** | 信任 | 0.6 | -0.1 | 0.4 | Low-energy positive |
| **nostalgia** | 怀旧 | 0.2 | -0.2 | -0.1 | Low-energy positive |
| **contentment** | 满足 | 0.45 | -0.35 | 0.30 | Low-energy positive |
| **gratitude** | 感恩 | 0.65 | -0.25 | 0.15 | Low-energy positive |
| **peace** | 和平 | 0.40 | -0.55 | 0.35 | Low-energy positive |
| **satisfaction** | 满意 | 0.55 | -0.45 | 0.45 | Low-energy positive |
| **panic** | 恐慌 | -0.8 | 0.9 | -0.6 | High-energy negative |
| **fear** | 恐惧 | -0.64 | 0.72 | -0.43 | High-energy negative |
| **anxiety** | 焦虑 | -0.51 | 0.50 | -0.33 | High-energy negative |
| **anger** | 愤怒 | -0.51 | 0.42 | 0.25 | High-energy negative |
| **rage** | 狂怒 | -0.70 | 0.80 | 0.40 | High-energy negative |
| **volatile** | 动荡 | -0.1 | 0.8 | -0.2 | High-energy negative |
| **sadness** | 悲伤 | -0.63 | -0.27 | -0.33 | Low-energy negative |
| **despair** | 绝望 | -0.8 | -0.4 | -0.7 | Low-energy negative |
| **melancholy** | 忧郁 | -0.3 | -0.3 | -0.2 | Low-energy negative |
| **boredom** | 无聊 | -0.2 | -0.6 | -0.2 | Low-energy negative |
| **resignation** | 认命 | -0.40 | -0.50 | -0.45 | Low-energy negative |
| **apathy** | 冷漠 | -0.15 | -0.70 | -0.35 | Low-energy negative |
| **loneliness** | 孤独 | -0.55 | -0.45 | -0.50 | Low-energy negative |
| **wistfulness** | 惆怅 | -0.20 | -0.35 | -0.15 | Low-energy negative |
| **bull** | 牛市 | 0.7 | 0.5 | 0.4 | Special (market) |
| **bear** | 熊市 | -0.6 | 0.4 | -0.3 | Special (market) |
| **neutral** | 中性 | 0.0 | -0.1 | 0.0 | Special |
| **contempt** | 蔑视 | -0.4 | 0.1 | 0.5 | Special |
| **disgust** | 厌恶 | -0.6 | 0.35 | 0.2 | Special |

## VAD Dimensions

- **Valence** (-1 to +1): Negative ↔ Positive. Colors go from cold to warm
- **Arousal** (-1 to +1): Calm ↔ Excited. The picture gets brighter and the animation faster
- **Dominance** (-1 to +1): Submissive ↔ Dominant. A large face in the centre gets more likely, and the parameters of the patterns vary more widely

These are tendencies. The seed picks the effect, the layout and the palette. The emotion slightly tilts the odds of the effect and shifts the colors, but makes no layout more likely than another. Still, do not expect the same seed to keep its scene when the emotion changes: with a clearly different arousal, such as `joy` instead of `calm`, it usually draws a different picture.

Quiet emotions such as `calm`, `sadness` and `apathy` are drawn darker than lively ones, but never so dark that the pattern is lost. No field sets the brightness directly. For a brighter calm picture, set `char_size`: it draws the background with characters instead of flat blocks, keeps the rest of the scene of that seed, and makes most pictures brighter. Or raise arousal and valence with `vad`, for example `[0.7, 0.2, 0.4]`. That usually draws a different picture even with the same seed, and not every seed gets brighter, so try a few.

## Custom VAD

Give the three values directly, as a list or as a string:

```json
{"vad": [0.8, -0.3, 0.5]}
```

```json
{"vad": "0.8,-0.3,0.5"}
```
