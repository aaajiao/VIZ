#!/usr/bin/env python3
"""
VIZ - ASCII Art Visualization CLI
ASCII 艺术可视化命令行工具

AI 是大脑，VIZ 是画笔。

Usage:

    # Pure visual generation
    python3 viz.py generate --emotion euphoria --seed 42 --output-dir ./media

    # With content data via stdin JSON
    echo '{"headline":"DOW +600","emotion":"euphoria"}' | python3 viz.py generate --output-dir ./media

    # With CLI args
    python3 viz.py generate --emotion panic --title "CRASH" --output-dir ./media

    # Image to ASCII conversion
    python3 viz.py convert image.png --charset blocks --output-dir ./media

    # Replay an earlier image from the JSON saved next to it
    python3 viz.py generate --input ./media/viz_20260203_120000_s42.json --output-dir ./replay

    # Query available options
    python3 viz.py capabilities
"""

from __future__ import annotations

import argparse
import inspect
import itertools
import json
import math
import os
import sys
import threading
import time
import traceback
from typing import Any, cast

from viz_version import __version__

# Ensure project root on path
_script_dir = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, _script_dir)


_VALID_LAYOUTS = {"random_scatter", "grid_jitter", "spiral", "force_directed", "preset"}
_VALID_DECORATIONS = {
    "corners",
    "edges",
    "scattered",
    "minimal",
    "none",
    "frame",
    "grid_lines",
    "circuit",
}
_VALID_BLEND_MODES = {"ADD", "SCREEN", "OVERLAY", "MULTIPLY"}
_VALID_COMPOSITION_MODES = {"blend", "masked_split", "radial_masked", "noise_masked", "sdf_masked"}
_NAME_OVERRIDES = (
    "effect",
    "layout",
    "decoration",
    "gradient",
    "composition_mode",
    "mask_type",
    "style",
    "variant",
    "color_scheme",
)


# generate 的输入 JSON 字段 - Fields of the input JSON of generate
_INPUT_SCHEMA = {
    "headline": "string - main title text, up to 120 characters",
    "metrics": "list[string] - lines of data, drawn as text; the first 4 are drawn, up to 60 characters each",
    "body": "string - never drawn; read together with headline to infer the emotion, up to 500 "
    "characters (--text on the command line)",
    "emotion": "string - emotion name from emotions list; an unknown name is an error",
    "vad": "string 'V,A,D' or [V,A,D] - direct VAD vector, wins over emotion",
    "timestamp": "string|null - small date line, drawn whenever it is given; left out, the current time "
    "is drawn with headline/metrics/body; null hides it",
    "style": "string - visual style preset (geometric|organic|retro|psychedelic|minimal|brutal|ethereal|glitch)",
    "effect": "string - background effect name",
    "seed": "int - reproducibility seed (default: random, reported in results)",
    "params": "dict - effect parameters; names and defaults in effect_params, values of text "
    "parameters in effect_param_choices",
    "layout": "string - layout algorithm name",
    "decoration": "string - decoration style",
    "gradient": "string - ASCII gradient name",
    "char_size": "int - draw the background with readable characters this tall, in pixels at 1080 "
    "(8-120, try 24); without it every character is one flat block",
    "color_scheme": "string - color scheme name; default means the per-seed palette",
    "overlay": "dict {effect: name, blend: ADD|SCREEN|OVERLAY|MULTIPLY, mix: 0.0-1.0} or effect name - "
    "second effect; the seed picks what is left out",
    "vocabulary": "dict - override visual vocabulary {particles, kaomoji_moods, decoration_chars, ambient_words}",
    "video": "bool - output GIF instead of PNG (default false)",
    "mp4": "bool - also output MP4 (needs FFmpeg), implies video (default false)",
    "duration": "float - animation length in seconds (0.1-30, default 3.0), only with video or mp4",
    "fps": "int - frames per second (1-60, default 15), only with video or mp4",
    "variants": "int - number of images, with consecutive seeds (1-20, default 1)",
    "title": "string - title overlay text, up to 80 characters; not read for the emotion",
    "transforms": "list[str|dict] - domain transform chain, 'kaleidoscope:segments=6' or "
    "{type: 'kaleidoscope', segments: 6}; [] means none",
    "postfx": "list[str|dict] - post-FX chain, 'vignette:strength=0.5' or "
    "{type: 'vignette', strength: 0.5}; [] means none",
    "blend_mode": "string (ADD|SCREEN|OVERLAY|MULTIPLY) - blend mode for overlay",
    "overlay_mix": "float 0.0-1.0 - overlay mix ratio",
    "composition": "string (blend|masked_split|radial_masked|noise_masked|sdf_masked)",
    "mask": "string|dict - 'radial:center_x=0.5,radius=0.3' or {type: 'radial', radius: 0.3}",
    "variant": "string - force effect variant name, from variants of the effect",
    "palette": "list[[r,g,b], ...] - custom color palette (2+ RGB triplets, 0-255), overrides color_scheme",
    "width": "int - output width in pixels (120-3840, default 1080)",
    "height": "int - output height in pixels (120-3840, default 1080)",
}

# convert 的输入 JSON 字段和选项 - Fields of the input JSON of convert, and its options
_CONVERT_INPUT_SCHEMA = {
    "headline": "string - caption in a dark bar at the bottom",
    "metrics": "list[string] - drawn on one line under the headline",
    "timestamp": "string - drawn at the bottom right; without it no time is drawn",
}
_CONVERT_OPTIONS = {
    "image": "path - the picture to convert (positional)",
    "--charset": "name from charsets_convert (default classic); any other text is used as your own "
    "characters, sparse to dense, so a misspelt name is not an error",
    "--scale": "float - characters per source pixel (default 0.3); the output is 8 x scale times as "
    "wide as the source, so use less for large photos",
    "--emotion": "bull (green tint) | bear (red tint) | neutral (default)",
    "--output-dir": "path - required",
    "--input": "path - read the input JSON from a file, or - to wait for stdin",
}


# stdin 是打开但没有数据的管道时，最多等这么久 - Longest wait on an open but silent pipe
_STDIN_WAIT_SECONDS = 3.0


def _print_json(payload, indent=None):
    """输出 JSON 到 stdout - Print JSON to stdout"""
    try:
        print(json.dumps(payload, ensure_ascii=False, indent=indent))
    except UnicodeEncodeError:
        # stdout 编码放不下时改用 \uXXXX 转义 - Fall back to escapes the encoding can hold
        print(json.dumps(payload, indent=indent))


def _error_exit(message, errors=None):
    """输出结构化 JSON 错误并退出 - Print structured JSON error to stdout and exit 1"""
    result = {"status": "error", "message": message}
    if errors:
        result["errors"] = errors
    _print_json(result)
    sys.exit(1)


def _read_stdin(wait):
    """
    读取 stdin 直到 EOF - Read stdin to EOF

    有些沙箱会留下一个打开但永远没有数据的管道，所以只给第一个字节设时限；
    数据一旦开始到达，就一直读到 EOF。用线程而不是 select()，因为 Windows 的
    select() 不支持管道。
    Some sandboxes leave stdin as an open pipe that never sends anything, so
    only the first byte has a deadline. Once data arrives, read to EOF. A thread
    is used because select() does not accept pipes on Windows.

    Args:
        wait: 等待第一个字节的秒数，None 表示一直等 - seconds to wait for the first byte

    Returns:
        (bytes, problem): problem 是没读到时的原因，否则为 None
    """
    try:
        if wait is not None and sys.stdin.isatty():
            return b"", None
        fd = sys.stdin.fileno()
    except (AttributeError, OSError, ValueError):
        # 进程没有可用的 stdin - The process has no usable stdin
        return b"", None

    chunks = []
    failures = []
    first = threading.Event()

    def pump():
        try:
            while True:
                try:
                    chunk = os.read(fd, 65536)
                except BlockingIOError:
                    # 非阻塞管道暂时没有数据 - Nothing yet on a non-blocking pipe
                    time.sleep(0.02)
                    continue
                if not chunk:
                    break
                chunks.append(chunk)
                first.set()
        except OSError as e:
            failures.append(e)
        finally:
            first.set()

    reader = threading.Thread(target=pump, daemon=True)
    reader.start()
    if not first.wait(wait):
        return b"", (
            f"stdin ignored: the pipe is open but sent nothing within {wait:g}s; "
            "pass --input - to wait for it"
        )
    reader.join()
    if failures and chunks:
        _error_exit(f"Cannot read stdin to the end: {failures[0]}")
    if failures:
        return b"", f"stdin ignored: {failures[0]}"
    return b"".join(chunks), None


def _load_input(source, warnings):
    """
    读取输入 JSON 对象 - Load the input JSON object

    Args:
        source: --input 的值：文件路径、"-" (一直等 stdin) 或 None (自动检测 stdin)
        warnings: 警告列表，读不到 stdin 时追加

    Returns:
        dict: 没有输入时为空
    """
    if source is not None and source != "-":
        label = f"JSON in {source}"
        try:
            with open(source, "rb") as f:
                raw = f.read()
        except OSError as e:
            _error_exit(f"Cannot read --input: {e}")
    else:
        label = "stdin JSON"
        raw, problem = _read_stdin(None if source else _STDIN_WAIT_SECONDS)
        if problem and source:
            _error_exit(problem)
        if problem:
            warnings.append(problem)

    if not raw.strip():
        if source:
            _error_exit(f"Invalid {label}: it is empty")
        return {}
    try:
        data = json.loads(raw)
    except ValueError as e:
        _error_exit(f"Invalid {label}: {e}")
    if not isinstance(data, dict):
        _error_exit(f"Invalid {label}: expected an object, got {type(data).__name__}")
    return data


def _prepare_output_dir(output_dir):
    """创建输出目录 - Create the output directory"""
    try:
        os.makedirs(output_dir, exist_ok=True)
    except OSError as e:
        _error_exit(f"Cannot create output directory: {e}")


def _claim_name(output_dir, stem, claim_ext, sibling_exts=()):
    """
    占用一个没有被用过的输出文件名 - Claim an output name nothing else is using

    独占创建 `{stem}{claim_ext}`。同一秒内的另一次运行占用了它时，
    依次尝试 `{stem}-2`、`{stem}-3`……
    Creates `{stem}{claim_ext}` exclusively, so parallel runs in the same second
    get `{stem}-2`, `{stem}-3` and so on instead of overwriting each other.

    Returns:
        str: 不带扩展名的完整路径 - full path without extension
    """
    for n in itertools.count(1):
        base = os.path.join(output_dir, stem if n == 1 else f"{stem}-{n}")
        if any(os.path.exists(base + ext) for ext in sibling_exts):
            continue
        try:
            with open(base + claim_ext, "x"):
                return base
        except FileExistsError:
            continue
        except OSError as e:
            _error_exit(f"Cannot write to output directory: {e}")


def _save_input_json(json_path, record, warnings):
    """保存输入 JSON - Save input JSON alongside output for reproducibility"""
    try:
        # backslashreplace 把孤立代理字符写成合法的 JSON 转义
        # backslashreplace writes lone surrogates as valid JSON escapes
        with open(json_path, "w", encoding="utf-8", errors="backslashreplace") as f:
            json.dump(record, f, ensure_ascii=False, indent=2)
    except OSError as e:
        warnings.append(f"input parameters not saved: {e}")


def _parse_compound_arg(arg_str):
    """解析复合参数 - Parse 'name:key=val,key=val' into dict"""
    if not arg_str or not arg_str.strip():
        raise ValueError("Empty argument")
    arg_str = arg_str.strip()
    if ":" not in arg_str:
        return {"type": arg_str}
    name, rest = arg_str.split(":", 1)
    if not name:
        raise ValueError(f"Missing type name in '{arg_str}'")
    result = {"type": name}
    for pair in rest.split(","):
        if pair.strip() and "=" not in pair:
            raise ValueError(f"expected key=value, got '{pair.strip()}' in '{arg_str}'")
        if pair.strip():
            k, v = pair.split("=", 1)
            if v.lower() in ("true", "false"):
                result[k.strip()] = v.lower() == "true"
                continue
            try:
                v = int(v)
            except ValueError:
                try:
                    v = float(v)
                except ValueError:
                    pass
            result[k.strip()] = v
    return result


def _normalize_chain(value, field):
    """
    统一变换链/后处理链的写法 - Normalize a transform or post-FX chain

    'name:key=val' 字符串和 {"type": name, ...} 对象都转成字典列表。
    """
    if isinstance(value, (str, dict)):
        value = [value]
    if not isinstance(value, list):
        raise ValueError(f"{field} must be a list, got {type(value).__name__}")
    chain = []
    for item in value:
        if isinstance(item, str):
            item = _parse_compound_arg(item)
        elif not isinstance(item, dict) or not isinstance(item.get("type"), str):
            raise ValueError(
                f"{field} entries must be 'name:key=value' strings or objects "
                f"with a \"type\", got {item!r}"
            )
        chain.append(item)
    return chain


_ANIMATION_MODES = ("linear", "oscillate", "ping_pong")


def _is_number(value):
    """有限数字 - A finite number"""
    return isinstance(value, (int, float)) and math.isfinite(value)


def _is_animated(value):
    """动画参数规格 {"base", "speed", ...} - Animated kwarg spec"""
    return (
        isinstance(value, dict)
        and "base" in value
        and "speed" in value
        and set(value) <= {"base", "speed", "amp", "mode"}
        and value.get("mode", "oscillate") in _ANIMATION_MODES
        and all(_is_number(value.get(k, 0)) for k in ("base", "speed", "amp"))
    )


def _validate_overrides(overrides):
    """
    覆盖参数白名单校验 - Validate override values against known whitelists

    Returns list of error strings (empty = valid).
    """
    errors = []

    # 选项名必须是字符串 - Option names must be strings
    names = {k: overrides[k] for k in _NAME_OVERRIDES if k in overrides}
    if isinstance(overrides.get("overlay"), dict):
        for k in ("effect", "blend"):
            if _is_given(overrides["overlay"].get(k)):
                names[f"overlay.{k}"] = overrides["overlay"][k]
    for name, value in names.items():
        if not isinstance(value, str):
            errors.append(f"{name} must be a string, got {type(value).__name__}")
    if errors:
        return errors

    if "effect" in overrides:
        from procedural.effects import EFFECT_REGISTRY

        valid_effects = set(EFFECT_REGISTRY.keys()) | {"cppn"}
        if overrides["effect"] not in valid_effects:
            errors.append(
                f"Unknown effect '{overrides['effect']}', valid: {sorted(valid_effects)}"
            )

    if "layout" in overrides:
        if overrides["layout"] not in _VALID_LAYOUTS:
            errors.append(
                f"Unknown layout '{overrides['layout']}', valid: {sorted(_VALID_LAYOUTS)}"
            )

    if "decoration" in overrides:
        if overrides["decoration"] not in _VALID_DECORATIONS:
            errors.append(
                f"Unknown decoration '{overrides['decoration']}', valid: {sorted(_VALID_DECORATIONS)}"
            )

    if "gradient" in overrides:
        from procedural.palette import ASCII_GRADIENTS

        if overrides["gradient"] not in ASCII_GRADIENTS:
            errors.append(
                f"Unknown gradient '{overrides['gradient']}', valid: {sorted(ASCII_GRADIENTS.keys())}"
            )

    if "overlay" in overrides:
        ov = overrides["overlay"]
        if isinstance(ov, dict):
            if ov.get("effect"):
                from procedural.effects import EFFECT_REGISTRY

                valid_effects = set(EFFECT_REGISTRY.keys()) | {"cppn"}
                if ov["effect"] not in valid_effects:
                    errors.append(
                        f"Unknown overlay effect '{ov['effect']}', valid: {sorted(valid_effects)}"
                    )
            if ov.get("blend"):
                if ov["blend"] not in _VALID_BLEND_MODES:
                    errors.append(
                        f"Unknown blend mode '{ov['blend']}', valid: {sorted(_VALID_BLEND_MODES)}"
                    )
            if ov.get("mix") is not None:
                try:
                    mix = float(ov["mix"])
                    if not (0.0 <= mix <= 1.0):
                        errors.append(f"overlay.mix = {mix} out of range [0, 1]")
                except (TypeError, ValueError):
                    errors.append(f"overlay.mix must be a number, got '{ov['mix']}'")

    if "domain_transforms" in overrides:
        from procedural.transforms import TRANSFORM_REGISTRY

        for t in overrides["domain_transforms"]:
            t_type = t.get("type", "") if isinstance(t, dict) else str(t)
            if t_type not in TRANSFORM_REGISTRY:
                errors.append(
                    f"Unknown transform '{t_type}', valid: {sorted(TRANSFORM_REGISTRY.keys())}"
                )
                continue
            # 变换函数不接受未知参数 - Transform functions reject unknown kwargs
            accepted = list(inspect.signature(TRANSFORM_REGISTRY[t_type]).parameters)[2:]
            for key, val in t.items() if isinstance(t, dict) else ():
                if key == "type":
                    continue
                if key not in accepted:
                    errors.append(
                        f"Unknown parameter '{key}' for transform '{t_type}', valid: {accepted}"
                    )
                elif not (_is_number(val) or _is_animated(val)):
                    errors.append(
                        f"transform {t_type}.{key} must be a number, or an object with base, "
                        f"speed, optional amp and mode {list(_ANIMATION_MODES)}, got {val!r}"
                    )

    if "postfx_chain" in overrides:
        from procedural.postfx import POSTFX_REGISTRY

        for p in overrides["postfx_chain"]:
            p_type = p.get("type", "") if isinstance(p, dict) else str(p)
            if p_type not in POSTFX_REGISTRY:
                errors.append(
                    f"Unknown postfx '{p_type}', valid: {sorted(POSTFX_REGISTRY.keys())}"
                )
                continue
            accepted = [
                name
                for name in inspect.signature(POSTFX_REGISTRY[p_type]).parameters
                if name not in ("buffer", "_time", "_kw")
            ]
            for key, val in p.items() if isinstance(p, dict) else ():
                if key == "type":
                    continue
                if key not in accepted:
                    errors.append(
                        f"Unknown parameter '{key}' for postfx '{p_type}', valid: {accepted}"
                    )
                elif not _is_number(val):
                    errors.append(f"postfx {p_type}.{key} must be a number, got {val!r}")

    if "composition_mode" in overrides:
        if overrides["composition_mode"] not in _VALID_COMPOSITION_MODES:
            errors.append(
                f"Unknown composition mode '{overrides['composition_mode']}', valid: {sorted(_VALID_COMPOSITION_MODES)}"
            )

    if "mask_type" in overrides or "mask_params" in overrides:
        from procedural.flexible.grammar import COMPOSITION_MASKS
        from procedural.masks import MASK_PARAMS, MASK_REGISTRY, MASK_SHAPES

        mask_type = overrides.get("mask_type")
        composition = overrides.get("composition_mode")
        if mask_type is not None and mask_type not in MASK_REGISTRY:
            errors.append(f"Unknown mask '{mask_type}', valid: {sorted(MASK_REGISTRY.keys())}")
        else:
            if mask_type:
                owner = f"mask '{mask_type}'"
                accepted = MASK_PARAMS[mask_type]
            elif composition in COMPOSITION_MASKS:
                # 遮罩由种子选，只收每个候选都认识的参数
                # The seed picks the mask, so take only params that every candidate reads
                owner = f"composition '{composition}'"
                first, *others = (MASK_PARAMS[m] for m in COMPOSITION_MASKS[composition])
                accepted = [name for name in first if all(name in o for o in others)]
            else:
                owner = "any mask"
                accepted = list(dict.fromkeys(name for t in MASK_PARAMS.values() for name in t))
            for key, val in overrides.get("mask_params", {}).items():
                name = key.removeprefix("mask_")
                if name not in accepted:
                    errors.append(
                        f"Unknown parameter '{name}' for {owner}, valid: {list(accepted)}"
                    )
                elif name == "sdf_shape":
                    if val not in MASK_SHAPES:
                        errors.append(
                            f"mask_{name} must be one of {list(MASK_SHAPES)}, got {val!r}"
                        )
                elif not _is_number(val):
                    errors.append(f"mask_{name} must be a number, got {val!r}")

    if "params" in overrides:
        from procedural.effects.params import EFFECT_PARAMS, PARAM_CHOICES

        defaults = {k: v for table in EFFECT_PARAMS.values() for k, v in table.items()}
        for key, val in overrides["params"].items():
            if key not in defaults:
                continue  # 调用方会给出警告 - the caller warns about these
            if key in PARAM_CHOICES:
                if val not in PARAM_CHOICES[key]:
                    errors.append(
                        f"params.{key} must be one of {list(PARAM_CHOICES[key])}, got {val!r}"
                    )
            elif isinstance(defaults[key], bool):
                if not isinstance(val, bool):
                    errors.append(f"params.{key} must be true or false, got {val!r}")
            elif not _is_number(val):
                errors.append(f"params.{key} must be a number, got {val!r}")

    if overrides.get("color_scheme"):
        from procedural.palette import COLOR_SCHEMES

        valid_schemes = sorted([*COLOR_SCHEMES, "default"])
        if overrides["color_scheme"] not in valid_schemes:
            errors.append(
                f"Unknown color_scheme '{overrides['color_scheme']}', valid: {valid_schemes}"
            )

    if "variant" in overrides:
        from procedural.effects.params import matching_effects
        from procedural.effects.variants import VARIANT_REGISTRY

        variant = overrides["variant"]
        effect = overrides.get("effect")
        if effect in VARIANT_REGISTRY:
            valid_variants = [v["name"] for v in VARIANT_REGISTRY[effect]]
            if variant not in valid_variants:
                errors.append(
                    f"Unknown variant '{variant}' for effect '{effect}', valid: {valid_variants}"
                )
        elif not effect and not matching_effects(variant):
            valid_variants = sorted({v["name"] for vs in VARIANT_REGISTRY.values() for v in vs})
            errors.append(f"Unknown variant '{variant}', valid: {valid_variants}")

    return errors


# 名字相同、直接覆盖 JSON 的 CLI 参数 - CLI args that replace the JSON field of the same name
_SAME_NAME_ARGS = (
    "emotion", "title", "headline", "metrics", "vad", "effect", "seed", "layout",
    "decoration", "gradient", "char_size", "duration", "fps", "variants", "composition",
    "variant", "style", "color_scheme", "width", "height",
)


def _merge_cli_args(args, stdin_data, warnings):
    """
    把 CLI 参数合并到输入 JSON 上 - Merge CLI args over the input JSON

    写在命令行上的参数总是赢，包括和默认值相同的值。
    Whatever is on the command line wins, even when it equals the default.
    """
    data = dict(stdin_data)
    for name in _SAME_NAME_ARGS:
        if getattr(args, name) is not None:
            data[name] = getattr(args, name)
    if args.text is not None:
        data["body"] = args.text
    if args.video or args.mp4:
        data["video"] = True
    if args.mp4:
        data["mp4"] = True

    for option, field, parse in (
        ("transforms", "transforms", lambda items: [_parse_compound_arg(t) for t in items]),
        ("postfx", "postfx", lambda items: [_parse_compound_arg(t) for t in items]),
        ("mask", "mask", _parse_compound_arg),
    ):
        value = getattr(args, option)
        if value is not None:
            try:
                data[field] = parse(value)
            except ValueError as e:
                _error_exit(f"Invalid --{option} value: {e}")

    # 叠加层可以写成对象、效果名，或顶层的 blend_mode/overlay_mix；CLI 参数优先
    # The overlay may be an object, an effect name, or top-level blend_mode and
    # overlay_mix. CLI args win.
    overlay = data.get("overlay")
    if isinstance(overlay, str):
        overlay = {"effect": overlay}
    if overlay is None or isinstance(overlay, dict):
        overlay = dict(overlay or {})
        for field, key in (("blend_mode", "blend"), ("overlay_mix", "mix")):
            value = data.pop(field, None)
            if value is not None and overlay.setdefault(key, value) != value:
                warnings.append(f"{field} ignored: overlay.{key} is given and wins")
        for option, key in (("overlay_effect", "effect"), ("blend_mode", "blend"), ("overlay_mix", "mix")):
            if getattr(args, option) is not None:
                overlay[key] = getattr(args, option)
        if overlay:
            data["overlay"] = overlay

    if args.palette:
        palette = []
        for item in args.palette:
            try:
                rgb = [int(x) for x in item.split(",")]
            except ValueError:
                rgb = []
            if len(rgb) != 3:
                _error_exit(
                    f"Invalid palette value '{item}': expected 3 integers like '255,0,0'"
                )
            palette.append(rgb)
        if len(palette) < 2:
            _error_exit("Palette requires at least 2 RGB triplets (e.g. --palette 255,0,0 0,255,0)")
        data["palette"] = palette
    return data


def _parse_vad(vad):
    """解析 VAD 向量 - Parse 'V,A,D' or [V, A, D] into an EmotionVector"""
    from procedural.flexible import EmotionVector

    if isinstance(vad, str):
        vad = vad.split(",")
    if not isinstance(vad, (list, tuple)):
        raise ValueError(f"vad must be string 'V,A,D' or list [V,A,D], got {type(vad).__name__}")
    parts = [float(x) for x in vad]
    if len(parts) != 3:
        raise ValueError(f"vad requires exactly 3 values (V,A,D), got {len(parts)}")
    for i, v in enumerate(parts):
        if not (-1.0 <= v <= 1.0):
            raise ValueError(f"vad[{i}] = {v} out of range [-1, 1]")
    return EmotionVector(*parts)


def _resolve_emotion(content, warnings):
    """
    决定情绪 - Decide the emotion: vad, then emotion, then headline + body

    Returns:
        (emotion_name, EmotionVector): 没有按名字指定时 emotion_name 为 None
    """
    from procedural.flexible import EmotionVector, VAD_ANCHORS
    from procedural.flexible.emotion import find_emotion_words, text_to_emotion

    name = (content["emotion"] or "").strip().lower() or None
    if _is_given(content["vad"]):
        if name:
            warnings.append(f"emotion '{name}' ignored: vad is given and wins")
        try:
            return None, _parse_vad(content["vad"])
        except (TypeError, ValueError) as e:
            _error_exit(f"Invalid --vad: {e}")
    if name:
        if name not in VAD_ANCHORS:
            _error_exit(f"Unknown emotion '{name}', valid: {sorted(VAD_ANCHORS)}")
        return name, VAD_ANCHORS[name]

    text = "\n".join(t for t in (content["headline"], content["body"]) if t)
    if not text:
        return None, EmotionVector(0.0, 0.0, 0.0)
    if not find_emotion_words(text):
        warnings.append(
            "no emotion words found in headline/body, rendered as neutral; "
            "pass emotion or vad to set the mood"
        )
    return None, text_to_emotion(text)


def _is_given(value):
    """
    字段有没有给值 - Whether a field has a value

    只有 null 和空字符串算没给。0、[] 这些类型不对的值要走到类型检查那一步。
    Only null and "" count as not given, so that 0 or [] reach the type checks.
    """
    return value is not None and value != ""


def _build_overrides(content, warnings):
    """把内容字段转成管线的覆盖参数并校验 - Turn content fields into validated overrides"""
    from procedural.effects.params import EFFECT_PARAMS, matching_effects
    from procedural.flexible.decorations import CHAR_DECORATIONS
    from procedural.flexible.grammar import COMPOSITION_MASKS

    overrides = {
        name: content[name]
        for name in (
            "effect", "layout", "decoration", "gradient", "char_size", "overlay", "variant",
            "color_scheme", "palette",
        )
        if _is_given(content.get(name))
    }
    if _is_given(content.get("composition")):
        overrides["composition_mode"] = content["composition"]

    # 遮罩读取带 mask_ 前缀的参数，这里允许省略前缀
    # Masks read params with a mask_ prefix, which may be left out here
    params = content["params"]
    mask_params = {k: v for k, v in params.items() if k.startswith("mask_")}
    params = {k: v for k, v in params.items() if k not in mask_params}
    try:
        # 空列表表示不要，和不传不一样 - An empty list means none, unlike a missing field
        if content.get("transforms") is not None:
            overrides["domain_transforms"] = _normalize_chain(
                content["transforms"], "transforms"
            )
        if content.get("postfx") is not None:
            overrides["postfx_chain"] = _normalize_chain(content["postfx"], "postfx")
        mask = content.get("mask")
        if isinstance(mask, str):
            mask = _parse_compound_arg(mask) if mask.strip() else None
        if mask is not None and not isinstance(mask, dict):
            raise ValueError(f"mask must be a string or an object, got {type(mask).__name__}")
    except ValueError as e:
        _error_exit(f"Invalid override values: {e}")
    if mask:
        overrides["mask_type"] = mask.get("type", "radial")
        mask_params.update(
            (k if k.startswith("mask_") else f"mask_{k}", v)
            for k, v in mask.items()
            if k != "type"
        )
    if mask_params:
        overrides["mask_params"] = mask_params
    if params:
        overrides["params"] = params

    errors = _validate_overrides(overrides)
    if errors:
        _error_exit("Invalid override values", errors=errors)

    # === 会被忽略的写法 - Input that would be ignored ===
    composition = overrides.get("composition_mode")
    overlay = overrides.get("overlay") or {}
    unknown = sorted(overlay.keys() - {"effect", "blend", "mix"})
    if unknown:
        warnings.append(f"overlay {unknown} ignored, valid: ['blend', 'effect', 'mix']")
    if mask and composition == "blend":
        warnings.append("mask ignored: composition 'blend' does not use one")
    if mask_params and not mask and composition in (None, "blend"):
        del overrides["mask_params"]
        warnings.append(
            f"{sorted(mask_params)} only apply to an image with a mask; set mask or composition"
        )
    masks = COMPOSITION_MASKS.get(composition)
    if mask and masks and overrides["mask_type"] not in masks:
        warnings.append(
            f"composition '{composition}' ignored: mask '{overrides['mask_type']}' is given and wins"
        )
    color_scheme = overrides.get("color_scheme")
    palette = overrides.get("palette")
    if palette and color_scheme:
        warnings.append("color_scheme ignored: palette is given and wins")
    if "color_mode" in params and (palette or color_scheme not in (None, "default")):
        warnings.append("params ['color_mode'] ignored: palette or color_scheme sets the colors")
    if (
        content["vocabulary"].get("decoration_chars")
        and overrides.get("decoration", CHAR_DECORATIONS[0]) not in CHAR_DECORATIONS
    ):
        warnings.append(
            f"vocabulary.decoration_chars ignored: decoration '{overrides['decoration']}' "
            f"does not draw them, use one of {list(CHAR_DECORATIONS)}"
        )
    if (mask or composition) and composition != "blend":
        ignored = sorted({"blend", "mix"} & overlay.keys())
        if ignored:
            warnings.append(f"overlay {ignored} ignored: a masked composition does not use them")

    effect = overrides.get("effect")
    readers = [effect] if effect else sorted(EFFECT_PARAMS)
    known = {name for reader in readers for name in EFFECT_PARAMS[reader]}
    unknown = sorted(set(params) - known)
    if unknown:
        warnings.append(
            f"params {unknown} ignored: "
            + (f"{effect} reads {sorted(known)}" if effect else "no effect reads them")
        )
    variant = overrides.get("variant")
    if not effect and params and not matching_effects(variant, params):
        if variant:
            warnings.append(f"no effect with variant '{variant}' reads all of {sorted(params)}")
        else:
            warnings.append("no single effect reads all of the given params; set effect")
    return overrides


def cmd_generate(args):
    """
    生成可视化 - Generate visualization

    Accepts content via stdin JSON and/or CLI args.
    Outputs result JSON to stdout.
    """
    import random

    from procedural.engine import Engine, Mp4Writer, frame_count
    from procedural.flexible import FlexiblePipeline
    from procedural.flexible.grammar import MAX_DRAWN_METRICS
    from lib.content import make_content, content_has_data

    # === 1. Parse input ===
    content_warnings: list[str] = []
    stdin_data = _load_input(args.input, content_warnings)
    unknown = sorted(set(stdin_data) - set(_INPUT_SCHEMA) - {"viz_version"})
    if unknown:
        content_warnings.append(f"unknown input fields ignored: {unknown}")
    content_data = _merge_cli_args(args, stdin_data, content_warnings)
    content = make_content(content_data)
    content_warnings.extend(content.pop("_warnings", []))
    if len(content["metrics"]) > MAX_DRAWN_METRICS:
        content_warnings.append(
            f"only the first {MAX_DRAWN_METRICS} of {len(content['metrics'])} metrics are drawn"
        )

    # === 2. Resolve emotion and overrides ===
    emotion_name, emotion_vector = _resolve_emotion(content, content_warnings)
    overrides = _build_overrides(content, content_warnings)

    # === 3. Content to draw ===
    # 默认时间戳只配文字内容，纯视觉图不加；自己传的总是画
    # The default timestamp goes with text content only. An explicit one is always drawn.
    has_text = content_has_data(content)
    pipeline_content = {
        name: content[name]
        for name in ("headline", "metrics", "body", "timestamp", "vocabulary")
    }
    if not has_text and "timestamp" not in content_data:
        pipeline_content["timestamp"] = None

    # === 4. Determine seed ===
    raw_seed = content.get("seed")
    if raw_seed is not None:
        try:
            seed = int(raw_seed)
        except (TypeError, ValueError, OverflowError):
            _error_exit(f"Invalid seed: expected an integer, got {raw_seed!r}")
        if isinstance(raw_seed, float) and seed != raw_seed:
            content_warnings.append(f"seed changed from {raw_seed} to {seed}: expected an integer")
    else:
        seed = random.randint(0, 999999)

    # === 5. Generate ===
    output_dir = args.output_dir or os.path.join(_script_dir, "media")
    _prepare_output_dir(output_dir)
    timestamp_str = time.strftime("%Y%m%d_%H%M%S")

    # Compute output and internal resolution
    out_w = content.get("width") or 1080
    out_h = content.get("height") or 1080
    # Internal buffer: ~6.75x smaller, minimum 40px, keep aspect ratio
    _SCALE = 6.75
    buf_w = max(40, round(out_w / _SCALE))
    buf_h = max(40, round(out_h / _SCALE))

    pipe = FlexiblePipeline(
        seed=seed,
        internal_size=(buf_w, buf_h),
        output_size=(out_w, out_h),
    )

    from procedural.style_presets import resolve_style, VALID_STYLES

    style_name = content.get("style")
    if _is_given(style_name) and style_name not in VALID_STYLES:
        _error_exit(f"Unknown style '{style_name}', valid: {VALID_STYLES}")

    results: list[dict[str, Any]] = []

    variant_count = cast(int, content.get("variants") or 1)
    want_mp4 = bool(content.get("mp4"))
    is_video = bool(content.get("video")) or want_mp4  # MP4 由动画帧生成 - MP4 needs the frames
    duration = cast(float, content.get("duration") or 3.0)
    fps = cast(int, content.get("fps") or 15)
    if not is_video:
        unused = [name for name in ("duration", "fps") if content_data.get(name) is not None]
        if unused:
            content_warnings.append(f"{', '.join(unused)} ignored: set video to get an animation")
    if is_video and fps > 50:
        content_warnings.append(
            f"GIF cannot play more than 50 frames per second, so it skips some of the {fps}"
            + ("; the MP4 has them all" if want_mp4 else "")
        )

    title_text = str(content["title"]) if content.get("title") else None

    for variant_idx in range(variant_count):
        variant_seed = seed + variant_idx

        # 每个变体按自己的种子解析风格，单独重放时才能得到同一张图；显式覆盖优先
        # Each variant resolves the style from its own seed, so it can be replayed
        # alone. Explicit overrides win over the style.
        variant_overrides = dict(overrides)
        if style_name:
            variant_overrides.update(resolve_style(style_name, variant_seed, overrides))

        suffix = f"_v{variant_idx}" if variant_count > 1 else ""
        output_base = _claim_name(
            output_dir,
            f"viz_{timestamp_str}_s{variant_seed}{suffix}",
            ".json",
            (".png", ".gif", ".mp4"),
        )
        output_path = output_base + (".gif" if is_video else ".png")

        # 记录足以单独重放这张图的参数。渲染前就写好，中途被杀掉也不会留下空文件
        # Record what it takes to replay this one image. Written before rendering,
        # so a killed run does not leave an empty file behind.
        record = {k: v for k, v in content_data.items() if k != "variants"}
        record["seed"] = variant_seed
        if pipeline_content["timestamp"]:
            record["timestamp"] = pipeline_content["timestamp"]
        record["viz_version"] = __version__
        _save_input_json(output_base + ".json", record, content_warnings)

        render_args: dict[str, Any] = {
            "emotion_vector": emotion_vector,
            "seed": variant_seed,
            "title": title_text,
            "content": pipeline_content,
            "overrides": variant_overrides or None,
        }
        result_entry: dict[str, Any] = {
            "path": os.path.abspath(output_path),
            "seed": variant_seed,
            "format": "gif" if is_video else "png",
        }

        try:
            if is_video:
                result_entry["duration"] = duration
                result_entry["fps"] = fps

                # 边渲染边编码。GIF 写完之前，每帧还会留一份调色板图（1080×1080 时略多于 1 MB）
                # Encode while rendering. Until the GIF is written, a palette copy of
                # each frame stays in memory (a little over 1 MB at 1080x1080).
                frames = pipe.iter_video(duration=duration, fps=fps, **render_args)
                count = frame_count(duration, fps)
                if want_mp4:
                    mp4_path = output_base + ".mp4"
                    with Mp4Writer(mp4_path, fps=fps) as mp4:
                        Engine.save_gif(mp4.tee(frames), output_path, fps=fps, count=count)
                    if mp4.error:
                        content_warnings.append(f"no MP4 for seed {variant_seed}: {mp4.error}")
                    else:
                        result_entry["mp4_path"] = os.path.abspath(mp4_path)
                else:
                    Engine.save_gif(frames, output_path, fps=fps, count=count)
            else:
                pipe.generate(output_path=output_path, **render_args)
        except BaseException:
            for ext in (".json", ".png", ".gif", ".mp4"):
                if os.path.exists(output_base + ext):
                    os.remove(output_base + ext)
            raise

        results.append(result_entry)
        content_warnings.extend(w for w in pipe.warnings if w not in content_warnings)

    # === 6. Output JSON ===
    output = {
        "status": "ok",
        "results": results,
        "emotion": emotion_name,
        "vad": [round(v, 3) for v in emotion_vector.as_tuple()],
        "resolution": [out_w, out_h],
    }
    if content_warnings:
        output["warnings"] = content_warnings

    _print_json(output)


def cmd_convert(args):
    """
    图像转 ASCII - Convert image to ASCII art

    Wraps lib/ascii_convert module.
    """
    try:
        from lib.ascii_convert import image_to_ascii_art, add_market_overlay
    except ImportError:
        from viz.lib.ascii_convert import image_to_ascii_art, add_market_overlay  # pyright: ignore[reportMissingImports]

    if not os.path.exists(args.image):
        _error_exit(f"Image not found: {args.image}")

    # Parse options
    charset = args.charset or "classic"
    scale = args.scale or 0.3
    emotion = args.emotion or "neutral"

    # Emotion-based defaults
    if emotion == "bull":
        rgb_limit = (100, 255, 100)
        saturation = 1.5
        brightness = 1.2
        bg_color = "#001a00"
    elif emotion == "bear":
        rgb_limit = (255, 100, 100)
        saturation = 1.5
        brightness = 1.1
        bg_color = "#1a0000"
    else:
        rgb_limit = (255, 255, 255)
        saturation = 1.0
        brightness = 1.0
        bg_color = "#0a0a0a"

    try:
        ascii_image, _ = image_to_ascii_art(
            args.image,
            char_set=charset,
            scale=scale,
            rgb_limit=rgb_limit,
            saturation=saturation,
            brightness=brightness,
            bg_color=bg_color,
        )
    except Exception as e:
        _error_exit(f"Failed to process image: {e}")

    # Optional overlay from stdin or --input
    from lib.content import make_content

    warnings: list[str] = []
    overlay_input = _load_input(args.input, warnings)
    if overlay_input:
        fields = tuple(_CONVERT_INPUT_SCHEMA)
        unused = sorted(set(overlay_input) - set(fields))
        if unused:
            warnings.append(f"input fields ignored: {unused}, convert draws {list(fields)}")
        content = make_content({k: overlay_input[k] for k in fields if k in overlay_input})
        warnings.extend(content["_warnings"])
        overlay_data = {k: content[k] for k in fields if overlay_input.get(k)}
        lines = [overlay_data.get("headline"), overlay_data.get("timestamp"), *overlay_data.get("metrics", [])]
        if any(line and line.strip() for line in lines):
            ascii_image = add_market_overlay(ascii_image, overlay_data, warnings=warnings)

    # Save
    output_dir = args.output_dir or os.path.join(_script_dir, "media")
    _prepare_output_dir(output_dir)
    timestamp_str = time.strftime("%Y%m%d_%H%M%S")
    output_path = _claim_name(output_dir, f"convert_{timestamp_str}", ".png") + ".png"

    try:
        ascii_image.save(output_path, "PNG", quality=95)
    except BaseException:
        os.remove(output_path)
        raise

    result = {
        "status": "ok",
        "path": os.path.abspath(output_path),
        "size": list(ascii_image.size),
        "charset": charset,
    }
    if warnings:
        result["warnings"] = warnings
    _print_json(result)


def cmd_capabilities(args):
    """
    输出能力描述 - Output capabilities schema

    Returns JSON describing all available options for AI discovery.
    """
    from procedural.effects import EFFECT_REGISTRY
    from procedural.flexible.emotion import VAD_ANCHORS
    from procedural.transforms import TRANSFORM_REGISTRY
    from procedural.postfx import POSTFX_REGISTRY
    from procedural.masks import MASK_REGISTRY
    from procedural.effects.params import EFFECT_PARAMS, PARAM_CHOICES
    from procedural.effects.variants import VARIANT_REGISTRY
    from procedural.palette import ASCII_GRADIENTS, COLOR_SCHEMES
    from lib.ascii_convert import CHAR_SETS
    from procedural.style_presets import VALID_STYLES
    from lib.kaomoji_data import KAOMOJI_SINGLE

    capabilities = {
        "version": __version__,
        "description": "VIZ - ASCII Art Visualization CLI. AI is the brain, VIZ is the paintbrush.",
        "commands": {
            "generate": "Generate a PNG, GIF or MP4 visualization (default 1080x1080) from the fields "
            "in input_schema, read as JSON from stdin or --input",
            "convert": "Convert an image file to ASCII art, see options_convert and input_schema_convert",
            "capabilities": "This command - list all options",
        },
        "emotions": {
            name: {
                "valence": round(ev.valence, 2),
                "arousal": round(ev.arousal, 2),
                "dominance": round(ev.dominance, 2),
            }
            for name, ev in sorted(VAD_ANCHORS.items())
        },
        "styles": VALID_STYLES,
        "effects": sorted(EFFECT_REGISTRY.keys()),
        "effect_params": EFFECT_PARAMS,
        "effect_param_choices": PARAM_CHOICES,
        "kaomoji_moods": sorted(KAOMOJI_SINGLE.keys()),
        "color_schemes": sorted([*COLOR_SCHEMES, "default"]),
        "blend_modes": sorted(_VALID_BLEND_MODES),
        "layouts": sorted(_VALID_LAYOUTS),
        "decorations": sorted(_VALID_DECORATIONS),
        "gradients": sorted(ASCII_GRADIENTS.keys()),
        "transforms": sorted(TRANSFORM_REGISTRY.keys()),
        "postfx": sorted(POSTFX_REGISTRY.keys()),
        "masks": sorted(MASK_REGISTRY.keys()),
        "composition_modes": sorted(_VALID_COMPOSITION_MODES),
        "variants": {
            effect: [v["name"] for v in variants]
            for effect, variants in sorted(VARIANT_REGISTRY.items())
        },
        "charsets_convert": list(CHAR_SETS),
        "input_schema": _INPUT_SCHEMA,
        "input_schema_convert": _CONVERT_INPUT_SCHEMA,
        "options_convert": _CONVERT_OPTIONS,
        "output_schema": {
            "generate": {
                "status": "ok",
                "results": "list[{path, seed, format, duration, fps, mp4_path}] - always an array, even "
                "for single result; format is png or gif, paths are absolute; duration and fps only "
                "for GIF, mp4_path only when an MP4 was made",
                "emotion": "string|null - emotion name; null when vad or text set the mood, or nothing did",
                "vad": "[V, A, D] - the emotion vector used",
                "resolution": "[width, height] - actual output resolution",
                "warnings": "list[string]|absent - inputs that were changed or ignored",
            },
            "convert": {
                "status": "ok",
                "path": "string - absolute path to output PNG",
                "size": "[width, height] - output image dimensions",
                "charset": "string - character set used",
                "warnings": "list[string]|absent - inputs that were changed or ignored",
            },
            "error": {
                "status": "error",
                "message": "string - what went wrong; every command exits with code 1",
                "errors": "list[string]|absent - one entry per wrong option, with the valid names; "
                "message is then only 'Invalid override values'",
            },
        },
    }

    emotions_dict = cast(dict[str, dict[str, float]], capabilities["emotions"])
    effects_list = cast(list[str], capabilities["effects"])
    moods_list = cast(list[str], capabilities["kaomoji_moods"])
    schemes_list = cast(list[str], capabilities["color_schemes"])
    layouts_list = cast(list[str], capabilities["layouts"])
    decorations_list = cast(list[str], capabilities["decorations"])

    format_type = args.format if hasattr(args, "format") else "json"
    if format_type == "json":
        _print_json(capabilities, indent=2)
    else:
        # Human-readable
        print("=== VIZ Capabilities ===\n")
        print(f"Emotions ({len(emotions_dict)}):")
        for name in sorted(emotions_dict):
            ev: dict[str, float] = emotions_dict[name]
            print(
                f"  {name:<15} V={ev['valence']:+.2f} A={ev['arousal']:+.2f} D={ev['dominance']:+.2f}"
            )
        print(f"\nEffects ({len(effects_list)}): {', '.join(effects_list)}")
        print(f"Kaomoji Moods ({len(moods_list)}): {', '.join(moods_list)}")
        print(f"Color Schemes ({len(schemes_list)}): {', '.join(schemes_list)}")
        print(f"Layouts ({len(layouts_list)}): {', '.join(layouts_list)}")
        print(f"Decorations ({len(decorations_list)}): {', '.join(decorations_list)}")
        for title, key in (
            ("Styles", "styles"),
            ("Gradients", "gradients"),
            ("Transforms", "transforms"),
            ("PostFX", "postfx"),
            ("Masks", "masks"),
            ("Composition Modes", "composition_modes"),
            ("Blend Modes", "blend_modes"),
            ("Convert Charsets", "charsets_convert"),
        ):
            names = cast(list[str], capabilities[key])
            print(f"{title} ({len(names)}): {', '.join(names)}")
        print("\nVariants, parameters and input/output fields: --format json")


class _JsonArgumentParser(argparse.ArgumentParser):
    """参数错误也输出 JSON 的解析器 - Parser whose usage errors are JSON too"""

    def error(self, message):
        """用法提示写到 stderr，JSON 错误写到 stdout - Usage to stderr, JSON error to stdout"""
        self.print_usage(sys.stderr)
        print(f"{self.prog}: error: {message}", file=sys.stderr)
        _error_exit(message)


def build_parser():
    """构建 CLI 解析器 - Build CLI parser"""
    parser = _JsonArgumentParser(
        prog="viz",
        description="VIZ - ASCII Art Visualization CLI. AI is the brain, VIZ is the paintbrush.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    subparsers = parser.add_subparsers(dest="command", help="子命令 Subcommand")

    # === generate ===
    gen = subparsers.add_parser("generate", help="生成可视化 Generate visualization")
    gen.add_argument("--emotion", help="情绪名称 (如 joy, fear, euphoria)")
    gen.add_argument("--title", help="标题文字")
    gen.add_argument("--text", help="正文，就是 JSON 的 body：不画在图上，和 headline 一起用于情绪推断")
    gen.add_argument("--headline", help="主标题")
    gen.add_argument("--metrics", nargs="*", help="指标列表")
    gen.add_argument("--vad", help="VAD 向量 (如 0.8,0.9,0.7)")
    gen.add_argument("--effect", help="背景效果")
    gen.add_argument("--seed", type=int, default=None, help="随机种子")
    gen.add_argument("--video", action="store_true", help="输出 GIF")
    gen.add_argument("--duration", type=float, default=None, help="动画时长秒数 (0.1-30，默认 3.0)")
    gen.add_argument("--fps", type=int, default=None, help="动画帧率 (1-60，默认 15；GIF 每秒最多播 50 帧)")
    gen.add_argument("--variants", type=int, default=None, help="变体数量，种子依次加 1 (1-20，默认 1)")
    gen.add_argument("--layout", help="布局算法")
    gen.add_argument("--decoration", help="装饰风格")
    gen.add_argument("--gradient", help="ASCII 梯度")
    gen.add_argument("--char-size", type=int,
        help="用看得清的字符画背景，值是字符高度 (8-120，按 1080 px 画布算，建议 24)")
    gen.add_argument("--transforms", nargs="*", help="域变换链 (如 kaleidoscope:segments=6 tile:cols=3,rows=3)")
    gen.add_argument("--postfx", nargs="*", help="后处理链 (如 vignette:strength=0.5 scanlines:spacing=4)")
    gen.add_argument("--blend-mode", choices=["ADD", "SCREEN", "OVERLAY", "MULTIPLY"], help="混合模式")
    gen.add_argument("--overlay", help="叠加效果名", dest="overlay_effect")
    gen.add_argument("--overlay-mix", type=float, help="叠加混合比 0.0-1.0")
    gen.add_argument("--composition", choices=sorted(_VALID_COMPOSITION_MODES), help="合成模式")
    gen.add_argument("--mask", help="遮罩类型+参数 (如 radial:center_x=0.5,radius=0.3)")
    gen.add_argument("--variant", help="强制效果变体名")
    gen.add_argument("--style", type=str, default=None,
        help="视觉风格预设 (如 geometric, retro, glitch)")
    gen.add_argument("--color-scheme", help="配色方案 (heat|rainbow|cool|matrix|plasma|ocean|fire，default 为每个种子自己的配色)")
    gen.add_argument("--palette", nargs="*", help="自定义调色盘 (如 255,0,0 0,255,0 0,0,255)")
    gen.add_argument("--width", type=int, help="输出宽度 (120-3840, 默认 1080)")
    gen.add_argument("--height", type=int, help="输出高度 (120-3840, 默认 1080)")
    gen.add_argument("--output-dir", required=True, help="输出目录（必填）")
    gen.add_argument("--input", help="输入 JSON 文件，或 - 表示一直等 stdin (默认自动检测 stdin)")
    gen.add_argument("--mp4", action="store_true", help="同时输出 MP4，会按动画渲染 (需要 FFmpeg)")

    # === convert ===
    conv = subparsers.add_parser("convert", help="图像转 ASCII Convert image to ASCII")
    conv.add_argument("image", help="图像路径")
    conv.add_argument("--charset",
        help="字符集 (classic, simple, blocks, bull, bear, numbers, money，默认 classic)；"
        "其他文字当作自定义字符，从疏到密")
    conv.add_argument("--scale", type=float,
        help="每个原图像素对应几个字符 (默认 0.3)；输出宽度是原图的 8 x scale 倍，大照片要调小")
    conv.add_argument("--emotion", choices=["bull", "bear", "neutral"],
        help="色调：bull 偏绿，bear 偏红 (默认 neutral)")
    conv.add_argument("--output-dir", required=True, help="输出目录（必填）")
    conv.add_argument("--input",
        help="叠加文字的 JSON 文件，只读 headline、metrics、timestamp；- 表示一直等 stdin (默认自动检测 stdin)")

    # === capabilities ===
    cap = subparsers.add_parser("capabilities", help="列出所有可用选项")
    cap.add_argument(
        "--format",
        choices=["json", "text"],
        default="json",
        help="输出格式：json 是完整内容，text 只列名称 (默认 json)",
    )

    return parser


def main(argv=None):
    """CLI 入口 - CLI entry point; every failure prints a JSON error and exits 1"""
    # 流被调用方关闭时是 None：print() 会把进度写进 stdout，flush() 会报错
    # A stream the caller closed is None: print() would then send progress to
    # stdout, and flush() would raise
    if sys.stdout is None:
        sys.stdout = open(os.devnull, "w", encoding="utf-8")
    if sys.stderr is None:
        sys.stderr = open(os.devnull, "w", encoding="utf-8")

    parser = build_parser()
    args = parser.parse_args(argv)
    commands = {
        "generate": cmd_generate,
        "convert": cmd_convert,
        "capabilities": cmd_capabilities,
    }
    if args.command not in commands:
        parser.print_help(sys.stderr)
        _error_exit(f"No command given, valid: {sorted(commands)}")

    try:
        commands[args.command](args)
        sys.stdout.flush()
    except BrokenPipeError:
        # 读取方提前关闭了 stdout - The reader closed stdout early (e.g. `| head`)
        os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
        sys.exit(1)
    except Exception as e:
        traceback.print_exc(file=sys.stderr)
        _error_exit(f"{type(e).__name__}: {e}")


if __name__ == "__main__":
    main()
