"""
内容数据结构 - Content Data Structure

统一的内容结构，由 AI 通过 stdin JSON 传入，供渲染层使用。
Unified content structure passed by AI via stdin JSON for rendering layer.
"""

import re
from datetime import datetime

from lib.kaomoji_data import KAOMOJI_MULTILINE, KAOMOJI_SINGLE, MOOD_CATEGORIES

_MAX_HEADLINE = 120
_MAX_TITLE = 80
_MAX_BODY = 500
_MAX_METRIC_LEN = 60
_MAX_METRICS = 10

# 换行一类的空白变成空格，其余控制字符去掉；字体画不了它们
# Line breaks and tabs become spaces, other control characters go: no font can draw them
_BREAKS = re.compile(r"[\t-\r\x1c-\x1f\x85\u2028\u2029]+")
_CONTROLS = re.compile(r"[\x00-\x1f\x7f-\x9f]")
_VOCABULARY_FIELDS = ("particles", "kaomoji_moods", "decoration_chars", "ambient_words")
_KNOWN_MOODS = {*KAOMOJI_SINGLE, *KAOMOJI_MULTILINE}.union(*MOOD_CATEGORIES.values())


def _clean_text(value, field, warnings, max_len=None, one_line=True):
    """
    转成可绘制的字符串 - Coerce to a drawable string

    数字转成字符串；列表、字典等丢弃并记警告；孤立代理字符换成 "?"。
    Numbers become strings, other types are dropped with a warning, and lone
    surrogates (which no font or encoder accepts) become "?". With one_line,
    line breaks become spaces and other control characters are removed.
    """
    if value is None:
        return None
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        value = str(value)
    if not isinstance(value, str):
        warnings.append(f"{field} ignored: expected a string, got {type(value).__name__}")
        return None
    value = value.encode("utf-8", "replace").decode("utf-8")
    if one_line:
        value = _CONTROLS.sub("", _BREAKS.sub(" ", value))
    if max_len is not None and len(value) > max_len:
        warnings.append(f"{field} truncated from {len(value)} to {max_len} chars")
        value = value[:max_len] + "..."
    return value


def _clean_metrics(metrics, warnings):
    """清理指标列表 - Sanitize the metrics list"""
    if not metrics:
        return []
    if isinstance(metrics, str):
        metrics = [metrics]
    if not isinstance(metrics, (list, tuple)):
        warnings.append(
            f"metrics ignored: expected a list of strings, got {type(metrics).__name__}"
        )
        return []
    if len(metrics) > _MAX_METRICS:
        warnings.append(f"metrics trimmed from {len(metrics)} to {_MAX_METRICS} items")
    cleaned = []
    for m in metrics[:_MAX_METRICS]:
        if not isinstance(m, str):
            warnings.append(f"non-string metric dropped: {m!r}")
            continue
        cleaned.append(_clean_text(m, "metric", warnings, _MAX_METRIC_LEN))
    return cleaned


def _clean_vocabulary(vocabulary, warnings):
    """清理词汇覆盖 - Sanitize vocabulary overrides, dropping values of the wrong type"""
    if vocabulary is None:
        return {}
    if not isinstance(vocabulary, dict):
        warnings.append(
            f"vocabulary ignored: expected an object, got {type(vocabulary).__name__}"
        )
        return {}

    def strings(value, field):
        if isinstance(value, str):
            value = [value] if field == "kaomoji_moods" else list(value)
        if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
            warnings.append(f"vocabulary.{field} ignored: expected a list of strings")
            return []
        return [_clean_text(v, field, warnings) for v in value]

    unknown = sorted(set(vocabulary) - set(_VOCABULARY_FIELDS))
    if unknown:
        warnings.append(
            f"vocabulary {unknown} ignored, valid: {sorted(_VOCABULARY_FIELDS)}"
        )
    cleaned = {k: v for k, v in vocabulary.items() if k in _VOCABULARY_FIELDS}
    for field in ("particles", "kaomoji_moods", "decoration_chars"):
        if cleaned.get(field) is not None:
            cleaned[field] = strings(cleaned[field], field)
    unknown = sorted(
        {m for m in cleaned.get("kaomoji_moods") or () if m.lower() not in _KNOWN_MOODS}
    )
    if unknown:
        warnings.append(f"unknown kaomoji_moods {unknown} are drawn with neutral faces")
    words = cleaned.get("ambient_words")
    if words is not None:
        if isinstance(words, dict):
            cleaned["ambient_words"] = {
                tone: strings(pool, f"ambient_words.{tone}") for tone, pool in words.items()
            }
        else:
            warnings.append("vocabulary.ambient_words ignored: expected an object")
            cleaned["ambient_words"] = {}
    return cleaned


def _clean_flag(data, field, warnings):
    """清理开关 - Accept only real booleans, because the string "false" is truthy"""
    raw = data.get(field)
    if raw is None or isinstance(raw, bool):
        return bool(raw)
    warnings.append(f"{field} ignored: expected true or false, got {raw!r}")
    return False


def _clean_number(data, field, default, low, high, cast, warnings):
    """清理数值参数 - Convert a numeric param and clamp it to a safe range"""
    raw = data.get(field)
    if raw is None:
        return default
    try:
        value = cast(raw)
        if value != value:
            raise ValueError("NaN")
        if isinstance(raw, float) and value != raw:
            warnings.append(f"{field} changed from {raw} to {value}: expected an integer")
    except (TypeError, ValueError, OverflowError):
        suffix = "" if default is None else f", using default {default}"
        warnings.append(f"{field} ignored: invalid value {raw!r}{suffix}")
        return default
    if value < low or value > high:
        clamped = max(low, min(value, high))
        warnings.append(f"{field} clamped from {value} to {clamped} (range {low}-{high})")
        value = clamped
    return value


def make_content(data=None):
    """
    创建标准化的 Content 字典 - Create standardized Content dict

    不修改传入的 data。类型不对的字段会被转换或丢弃，并记入 `_warnings`。
    The input is left untouched. Fields of the wrong type are converted or
    dropped, and each case adds an entry to `_warnings`.

    Args:
        data: raw dict from JSON input (optional)

    Returns:
        normalized Content dict with all fields populated
    """
    if data is None:
        data = {}

    warnings = []

    headline = _clean_text(data.get("headline"), "headline", warnings, _MAX_HEADLINE)
    title = _clean_text(data.get("title"), "title", warnings, _MAX_TITLE)
    body = _clean_text(data.get("body"), "body", warnings, _MAX_BODY, one_line=False)
    emotion = _clean_text(data.get("emotion"), "emotion", warnings)
    if "timestamp" in data:
        timestamp = _clean_text(data["timestamp"], "timestamp", warnings)
    else:
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M")
    metrics = _clean_metrics(data.get("metrics"), warnings)
    vocabulary = _clean_vocabulary(data.get("vocabulary"), warnings)

    params = data.get("params")
    if params is None:
        params = {}
    elif not isinstance(params, dict):
        warnings.append(f"params ignored: expected an object, got {type(params).__name__}")
        params = {}

    overlay = data.get("overlay")
    if overlay is not None and not isinstance(overlay, dict):
        warnings.append(
            f"overlay ignored: expected an object, got {type(overlay).__name__}"
        )
        overlay = None

    # Clamp numeric params to safe ranges
    duration = _clean_number(data, "duration", 3.0, 0.1, 30.0, float, warnings)
    fps = _clean_number(data, "fps", 15, 1, 60, int, warnings)
    variants = _clean_number(data, "variants", 1, 1, 20, int, warnings)
    width = _clean_number(data, "width", None, 120, 3840, int, warnings)
    height = _clean_number(data, "height", None, 120, 3840, int, warnings)
    char_size = _clean_number(data, "char_size", None, 8, 120, int, warnings)

    # Validate palette if provided
    palette = data.get("palette", None)
    if palette is not None:
        if isinstance(palette, list) and len(palette) >= 2:
            validated = []
            for color in palette:
                try:
                    r, g, b = (max(0, min(255, int(c))) for c in color)
                except (TypeError, ValueError, OverflowError):
                    warnings.append(f"palette color dropped: {color!r}")
                    continue
                if [r, g, b] != list(color):
                    warnings.append(f"palette color {color!r} changed to {[r, g, b]}")
                validated.append((r, g, b))
            palette = validated if len(validated) >= 2 else None
            if palette is None:
                warnings.append("palette dropped: fewer than 2 valid RGB triplets after validation")
        else:
            warnings.append("palette dropped: need list of 2+ RGB triplets")
            palette = None

    return {
        "headline": headline,
        "metrics": metrics,
        "body": body,
        "emotion": emotion,
        "vad": data.get("vad", None),
        "timestamp": timestamp,
        "vocabulary": vocabulary,
        "effect": data.get("effect", None),
        "seed": data.get("seed", None),
        "params": params,
        "layout": data.get("layout", None),
        "decoration": data.get("decoration", None),
        "gradient": data.get("gradient", None),
        "char_size": char_size,
        "overlay": overlay,
        "video": _clean_flag(data, "video", warnings),
        "mp4": _clean_flag(data, "mp4", warnings),
        "duration": duration,
        "fps": fps,
        "variants": variants,
        "title": title,
        # Style preset (middle layer between emotion-only and Director Mode)
        "style": data.get("style", None),
        # Director mode fields (Path A)
        "transforms": data.get("transforms", None),
        "postfx": data.get("postfx", None),
        "composition": data.get("composition", None),
        "mask": data.get("mask", None),
        "variant": data.get("variant", None),
        "color_scheme": data.get("color_scheme", None),
        # Custom palette and resolution
        "palette": palette,
        "width": width,
        "height": height,
        # Sanitization metadata
        "_warnings": warnings,
    }


def content_has_data(content):
    """
    检查 content 是否包含实际数据 - Check if content has actual data

    Returns True if headline, metrics, or body is present.
    """
    return bool(
        content.get("headline") or content.get("metrics") or content.get("body")
    )
