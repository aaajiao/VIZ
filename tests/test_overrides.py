"""test 参数生效 - every option that is accepted must change the picture, or say why not"""

import importlib
import importlib.util
import inspect
import json
import os
import random
import re
import shlex
import subprocess
import sys

import pytest
from PIL import Image, ImageChops, ImageSequence, ImageStat

from lib.ascii_convert import CHAR_SETS, add_market_overlay, image_to_ascii_art
from lib.box_chars import GRADIENTS
from lib.content import _VOCABULARY_FIELDS, make_content
from lib.fonts import get_font
from lib.kaomoji_data import KAOMOJI_SINGLE
from procedural.compositor import BlendMode, CompositeEffect, MaskedCompositeEffect
from procedural.effects import EFFECT_REGISTRY, get_effect
from procedural.effects.params import EFFECT_PARAMS, PARAM_CHOICES, matching_effects
from procedural.effects.variants import VARIANT_REGISTRY
from procedural.flexible import FlexiblePipeline
from procedural.flexible.cppn import CPPNEffect
from procedural.flexible.emotion import VAD_ANCHORS, find_emotion_words, text_to_emotion
from procedural.flexible.grammar import COMPOSITION_MASKS, MAX_DRAWN_METRICS, VisualGrammar
from procedural.flexible.modulator import modulate_visual_params
from procedural.masks import MASK_PARAMS, MASK_REGISTRY
from procedural.palette import COLOR_SCHEMES
from procedural.postfx import POSTFX_REGISTRY
from procedural.style_presets import STYLE_PRESETS, resolve_style
from procedural.transforms import TRANSFORM_REGISTRY
from procedural.types import Cell, Context
from viz_version import __version__

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

_spec = importlib.util.spec_from_file_location("viz_cli", os.path.join(_ROOT, "viz.py"))
viz_cli = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(viz_cli)


def cli(capsys, tmp_path, payload, *args):
    """在本进程里跑 generate，返回输出 JSON - Run generate in-process"""
    source = tmp_path / "input.json"
    source.write_text(json.dumps({"width": 160, "height": 160, **payload}))
    argv = ["generate", "--input", str(source), "--output-dir", str(tmp_path / "out"), *args]
    try:
        viz_cli.main(argv)
    except SystemExit as e:
        assert e.code == 1
    return json.loads(capsys.readouterr().out)


def pixels(output, index=0):
    assert output["status"] == "ok", output
    with Image.open(output["results"][index]["path"]) as img:
        return img.convert("RGB").tobytes()


# 选项 → 两个不同的取值 - Option → two different values
_OPTIONS = {
    "emotion": ("calm", "despair"),
    "vad": ([0.9, 0.9, 0.9], [-0.9, -0.9, -0.9]),
    "body": ("market crash", "a calm evening"),
    "headline": ("CRASH", "RALLY"),
    "title": ("AAA", "BBB"),
    "metrics": (["BTC 1"], ["ETH 2"]),
    "timestamp": ("2026-01-01", "1999-12-31"),
    "style": ("geometric", "organic"),
    "effect": ("plasma", "donut"),
    "layout": ("spiral", "grid_jitter"),
    "decoration": ("frame", "grid_lines"),
    "gradient": ("blocks", "digits"),
    "char_size": (60, 120),
    "color_scheme": ("ocean", "fire"),
    "palette": ([[255, 0, 0], [255, 255, 0]], [[0, 0, 255], [0, 255, 0]]),
    "params": ({"speed": 1.0, "frequency": 0.02}, {"speed": 1.0, "frequency": 0.3}),
    "overlay": ({"effect": "wave", "mix": 0.9}, {"effect": "mod_xor", "mix": 0.9}),
    "blend_mode": ("ADD", "MULTIPLY"),
    "overlay_mix": (0.1, 0.9),
    "transforms": (["mirror_x"], ["kaleidoscope:segments=6"]),
    "postfx": (["invert"], ["pixelate:block_size=6"]),
    "composition": ("masked_split", "radial_masked"),
    "mask": ("radial:radius=0.1", "radial:radius=0.7"),
    "variant": ("warped", "noisy"),
    "seed": (11, 12),
    "width": (200, 240),
    "height": (200, 240),
}
_NOT_IN_A_PNG = {"video", "mp4", "duration", "fps", "variants", "vocabulary"}


class TestOptionsChangePixels:
    def test_every_input_field_is_covered(self):
        assert set(_OPTIONS) | _NOT_IN_A_PNG == set(viz_cli._INPUT_SCHEMA)

    @pytest.mark.parametrize("option", sorted(_OPTIONS))
    @pytest.mark.parametrize("seed", [5, 6])
    def test_option_changes_the_image(self, tmp_path, capsys, option, seed):
        # 只比较两个取值：语法自己也可能抽中其中一个
        # Compare the two values only, as the grammar may pick one of them by itself
        base = {} if option in ("vad", "body", "headline") else {"emotion": "joy"}
        base["seed"] = seed
        images = []
        for value in _OPTIONS[option]:
            output = cli(capsys, tmp_path, {**base, option: value})
            assert "warnings" not in output, output
            images.append(pixels(output))
        assert images[0] != images[1]

    @pytest.mark.parametrize(
        "vocabulary",
        [
            {"particles": "$€¥₿"},
            {"kaomoji_moods": ["sleepy"]},
            {"decoration_chars": ["Q", "Q", "Q", "Q"]},
        ],
        ids=lambda v: next(iter(v)),
    )
    def test_vocabulary_needs_no_text(self, tmp_path, capsys, vocabulary):
        base = {"emotion": "joy", "seed": 5, "decoration": "corners"}
        plain = cli(capsys, tmp_path, base)
        output = cli(capsys, tmp_path, {**base, "vocabulary": vocabulary})
        assert "warnings" not in output
        assert pixels(output) != pixels(plain)

    @pytest.mark.parametrize("seed", range(4))
    def test_decoration_chars_get_a_style_that_draws_them(self, tmp_path, capsys, seed):
        images = []
        for char in "QZ":
            payload = {"emotion": "joy", "seed": seed, "vocabulary": {"decoration_chars": [char]}}
            output = cli(capsys, tmp_path, payload)
            assert "warnings" not in output
            images.append(pixels(output))
        assert images[0] != images[1]

    def test_default_timestamp_stays_off_pure_visuals(self, tmp_path, capsys):
        output = cli(capsys, tmp_path, {"emotion": "joy", "vocabulary": {"particles": "$"}})
        with open(output["results"][0]["path"].replace(".png", ".json")) as f:
            assert "timestamp" not in json.load(f)


class TestColors:
    @pytest.mark.parametrize("effect", sorted(EFFECT_REGISTRY))
    def test_every_effect_follows_the_scheme(self, effect):
        pipe = FlexiblePipeline(internal_size=(40, 40), output_size=(120, 120))

        def render(**overrides):
            return pipe.generate(
                emotion="joy", seed=3, overrides={"effect": effect, **overrides}
            ).tobytes()

        images = {scheme: render(color_scheme=scheme) for scheme in COLOR_SCHEMES}
        assert len(set(images.values())) == len(COLOR_SCHEMES)
        assert render(color_scheme="default") == render()
        # palette 优先于 color_scheme - palette wins over color_scheme
        palette = [(255, 0, 0), (0, 0, 255)]
        assert render(palette=palette, color_scheme="ocean") == render(palette=palette)


def scene(seed=1, emotion="joy", **overrides):
    """返回覆盖后的 SceneSpec - The scene spec after overrides"""
    params = VAD_ANCHORS[emotion].to_visual_params()
    spec = VisualGrammar(seed=seed).generate(
        **{k: params[k] for k in ("energy", "warmth", "structure", "intensity")}
    )
    pipe = FlexiblePipeline(seed=seed)
    pipe._apply_overrides(spec, overrides, seed, params)
    return spec, pipe._build_effect(spec, seed)


def unwrap(effect):
    return getattr(effect, "inner", effect)


class TestComposition:
    @pytest.mark.parametrize("mode", sorted(COMPOSITION_MASKS))
    def test_mode_brings_its_own_mask(self, mode):
        for seed in range(60):
            spec, effect = scene(seed, composition_mode=mode)
            assert spec.mask_type in COMPOSITION_MASKS[mode]
            assert isinstance(unwrap(effect), MaskedCompositeEffect)

    @pytest.mark.parametrize("mask", sorted(MASK_REGISTRY))
    def test_mask_alone_is_enough(self, mask):
        for seed in range(60):
            spec, effect = scene(seed, mask_type=mask, mask_params={"mask_softness": 0.3})
            assert isinstance(unwrap(effect).mask, MASK_REGISTRY[mask])
            # 没写的参数用默认值，不掺随机值 - No random values for what was left out
            assert spec.mask_params == {"mask_softness": 0.3}

    def test_blend_mode_alone_gets_an_overlay(self):
        for seed in range(60):
            _, effect = scene(seed, composition_mode="blend")
            assert isinstance(unwrap(effect), CompositeEffect)

    def test_mask_leaves_the_overlay_params_alone(self):
        for seed in range(60):
            plain, _ = scene(seed, overlay={"effect": "wave"})
            masked, _ = scene(seed, overlay={"effect": "wave"}, mask_type="radial")
            assert plain.overlay_params == masked.overlay_params

    def test_blend_options_get_a_blend(self):
        for seed in range(60):
            spec, effect = scene(seed, overlay={"blend": "SCREEN", "mix": 0.7})
            assert isinstance(unwrap(effect), CompositeEffect)
            assert (unwrap(effect).mode, unwrap(effect).mix) == (BlendMode.SCREEN, 0.7)

    def test_grammar_masks_use_names_that_masks_read(self):
        shapes = set()
        for seed in range(300):
            grammar = VisualGrammar(seed=seed)
            params = grammar._generate_composition("sdf_masked", 0.5)["mask_params"]
            assert all(name.startswith("mask_") for name in params)
            shapes.add(params["mask_sdf_shape"])
        assert shapes == {"circle", "box", "ring"}

    def test_empty_chain_means_none(self):
        for seed in range(20):
            spec, _ = scene(seed, domain_transforms=[], postfx_chain=[])
            assert spec.domain_transforms == [] and spec.postfx_chain == []


class RecordingParams(dict):
    """记下被读取的键和默认值 - Remember which keys are read, with their defaults"""

    def __init__(self, values=()):
        super().__init__(values)
        self.read = {}

    def get(self, key, default=None):
        self.read[key] = default
        return super().get(key, default)


_NOT_USER_PARAMS = {"warmth", "saturation", "color_scheme", "_palette", "_palette_forced"}


def run_effect(name, params, times=(0.0, 1.3), size=24):
    """渲染几帧，返回所有格子 - Render a few frames and return every cell"""
    if name == "cppn":
        effect = CPPNEffect.from_params(params, 9)
    else:
        effect = get_effect(name)
    cells = []
    for frame, time in enumerate(times):
        ctx = Context(size, size, time, frame, 9, random.Random(9), params)
        buffer = [[Cell(0, (0, 0, 0), None) for _ in range(size)] for _ in range(size)]
        state = effect.pre(ctx, buffer)
        for y in range(size):
            for x in range(size):
                buffer[y][x] = effect.main(x, y, ctx, state)
        effect.post(ctx, buffer, state)
        cells += [(c.char_idx, c.fg) for row in buffer for c in row]
    return cells


# 基准值不方便看出差别的参数 - Params whose default needs another value to show
_OTHER_VALUES = {
    "operation": "or",
    "color_mode": "rgb",
    "shape_type": "box",
    "seed": 4,
    "ring_offset": 0.9,
    "agent_count": 50,
    "gravity_speed": 5,
    "light_z": 1.0,
    "color_phase": 0.3,
    "decay_rate": 0.5,
}
# 这些参数要配合另一个参数才有作用 - Params that act only together with another one
_NEEDS = {
    ("donut", "ring_offset"): {"count": 3},
    ("game_of_life", "wrap"): {"density": 0.6},
    ("dyna", "bounce"): {"speed": 60.0},
    # 默认 2000 个代理会把测试用的小画布填满 - 2000 agents saturate the small test canvas
    ("slime_dish", "sensor_distance"): {"agent_count": 60},
    ("slime_dish", "sensor_angle"): {"agent_count": 60},
    ("slime_dish", "decay_rate"): {"agent_count": 60},
    ("slime_dish", "speed"): {"agent_count": 60},
}


class TestEffectParams:
    def test_table_matches_the_effects(self):
        assert set(EFFECT_PARAMS) == set(EFFECT_REGISTRY)
        for name in set(EFFECT_PARAMS) - {"cppn"}:
            params = RecordingParams()
            run_effect(name, params)
            read = {k: v for k, v in params.read.items() if k not in _NOT_USER_PARAMS}
            assert read == EFFECT_PARAMS[name], name

    def test_variants_only_set_known_params(self):
        for name, variants in VARIANT_REGISTRY.items():
            for variant in variants:
                assert variant["params"].keys() <= EFFECT_PARAMS[name].keys()

    @pytest.mark.parametrize(
        "effect,param",
        [(effect, param) for effect, table in EFFECT_PARAMS.items() for param in table],
    )
    def test_param_changes_the_effect(self, effect, param):
        default = EFFECT_PARAMS[effect][param]
        if param in _OTHER_VALUES:
            other = _OTHER_VALUES[param]
        elif isinstance(default, bool):
            other = not default
        else:
            other = default * 2 + 1
        base = _NEEDS.get((effect, param), {})
        assert run_effect(effect, {**base, param: other}) != run_effect(effect, dict(base))

    def test_forced_effect_gets_its_own_params(self):
        for effect in ("flame", "donut", "wireframe_cube"):
            for seed in range(40):
                spec, _ = scene(seed, effect=effect)
                assert spec.bg_params
                assert spec.bg_params.keys() <= EFFECT_PARAMS[effect].keys()

    def test_overlay_reads_only_its_own_params(self):
        seen = {}

        class Probe:
            def __init__(self, name):
                self.name = name

            def pre(self, ctx, buffer):
                seen[self.name] = ctx.params["speed"]

            def main(self, x, y, ctx, state):
                assert ctx.params["speed"] == seen[self.name]
                return Cell(0, (0, 0, 0), None)

        effect = CompositeEffect(Probe("main"), Probe("overlay"), BlendMode.ADD)
        params = {"speed": 1, "_overlay_params": {"speed": 2}}
        ctx = Context(4, 4, 0.0, 0, 1, random.Random(1), params)
        effect.main(0, 0, ctx, effect.pre(ctx, []))
        assert seen == {"main": 1, "overlay": 2}

    def test_user_params_win_over_the_variant(self):
        spec, _ = scene(effect="plasma", variant="warped", params={"self_warp": 0.123})
        assert spec.bg_params["self_warp"] == 0.123

    def test_variant_replaces_the_one_the_grammar_picked(self):
        for seed in range(40):
            spec, _ = scene(seed, effect="plasma", variant="classic")
            assert "self_warp" not in spec.bg_params

    def test_variant_or_params_alone_pick_a_matching_effect(self):
        for seed in range(40):
            assert scene(seed, variant="alien")[0].bg_effect == "donut"
            assert scene(seed, variant="alien", params={"arms": 5})[0].bg_effect == "donut"
            assert scene(seed, params={"attractor_count": 3})[0].bg_effect == "dyna"
            spec, _ = scene(seed, variant="warped")
            assert spec.bg_effect in matching_effects("warped")

    def test_cppn_variant_reaches_the_network(self):
        _, effect = scene(effect="cppn", variant="chaotic", domain_transforms=[],
                          composition_mode="blend")
        cppn = getattr(effect, "effect_a", effect)
        assert (cppn.use_radial, cppn.color_mode, cppn.layer_size) == (False, "rgb", 16)

    @pytest.mark.parametrize(
        "module", ["procedural.effects", "procedural.flexible", "procedural.flexible.cppn"]
    )
    def test_all_effects_register_whatever_loads_first(self, module):
        code = f"import {module}; from procedural.effects import EFFECT_REGISTRY as r; print(len(r))"
        result = subprocess.run(
            [sys.executable, "-c", code], cwd=_ROOT, capture_output=True, text=True, timeout=30
        )
        assert result.stdout.strip() == str(len(EFFECT_PARAMS)), result.stderr


class TestStyles:
    @pytest.mark.parametrize("style", sorted(STYLE_PRESETS))
    def test_style_renders(self, style):
        pipe = FlexiblePipeline(internal_size=(40, 40), output_size=(120, 120))
        images = {
            pipe.generate(
                emotion="joy", seed=seed, overrides=resolve_style(style, seed)
            ).tobytes()
            for seed in range(3)
        }
        assert len(images) == 3

    def test_empty_pool_entry_means_no_transform(self):
        chains = [resolve_style("minimal", seed)["domain_transforms"] for seed in range(30)]
        assert [] in chains

    def test_style_respects_an_explicit_variant(self):
        for seed in range(30):
            overrides = resolve_style("psychedelic", seed, {"variant": "dense"})
            assert overrides["effect"] == "moire"
            assert "effect" not in resolve_style("psychedelic", seed, {"variant": "alien"})


class TestAnimation:
    def test_first_gif_frame_is_the_png(self):
        pipe = FlexiblePipeline(internal_size=(60, 60), output_size=(200, 200))
        for seed in range(6):
            png = pipe.generate(emotion="joy", seed=seed)
            frames = pipe.generate_video(emotion="joy", seed=seed, duration=0.2, fps=10)
            assert frames[0].tobytes() == png.tobytes()

    def test_switches_and_counts_do_not_drift(self):
        params = {"wrap": False, "bounce": True, "modulus": 64, "count": 0, "speed": 2.0}
        speeds = set()
        for step in range(40):
            drifted = modulate_visual_params(params, t=step / 4, drift_amount=1.0, origin=0.0)
            speeds.add(drifted.pop("speed"))
            assert drifted == {"wrap": False, "bounce": True, "modulus": 64, "count": 0}
            assert drifted["wrap"] is False
        assert len(speeds) > 10

    def test_explicit_params_do_not_drift(self):
        pipe = FlexiblePipeline(drift_amount=1.0)
        params = {"speed": 2.0, "zoom": 2.0, "_overlay_params": {"speed": 2.0}}
        drifted = pipe._drift_params(params, 9.0, 1, frozenset({"speed"}))
        assert drifted["speed"] == 2.0
        assert drifted["zoom"] != 2.0
        assert drifted["_overlay_params"]["speed"] != 2.0


class TestIgnoredInputIsReported:
    @pytest.mark.parametrize(
        "payload,expected",
        [
            ({"emotion": "hapy"}, "Unknown emotion 'hapy'"),
            ({"effect": "plasma", "variant": "alien"}, "Invalid override values"),
            ({"variant": "nope"}, "Invalid override values"),
            ({"color_scheme": "nope"}, "Invalid override values"),
            ({"style": "nope"}, "Unknown style 'nope'"),
            ({"mask": 3}, "mask must be a string or an object"),
            ({"mask": "sdf:sdf_shape=star"}, "Invalid override values"),
            ({"postfx": ["vignette:stength=0.5"]}, "Invalid override values"),
            ({"params": {"operation": "nand"}}, "Invalid override values"),
            ({"params": {"speed": "fast"}}, "Invalid override values"),
            ({"params": {"count": None}}, "Invalid override values"),
            ({"params": {"bounce": "no"}}, "Invalid override values"),
            ({"params": {"mask_softness": "abc"}}, "Invalid override values"),
            ({"composition": "noise_masked", "params": {"mask_radius": 1}}, "Invalid override"),
            ({"composition": "masked_split", "params": {"mask_angle": 1}}, "Invalid override"),
            ({"transforms": ["kaleidoscope:3"]}, "expected key=value, got '3'"),
            ({"mask": "radial:0.1"}, "expected key=value, got '0.1'"),
            (
                {"transforms": [{"type": "rotate", "angle": {"base": 0, "speed": 1, "mode": "sine"}}]},
                "Invalid override values",
            ),
            (
                {"transforms": [{"type": "rotate", "angle": {"base": 0, "speed": 1, "ampp": 3}}]},
                "Invalid override values",
            ),
            ({"vad": []}, "vad requires exactly 3 values"),
            ({"effect": []}, "Invalid override values"),
            ({"layout": 0}, "Invalid override values"),
            ({"mask": []}, "mask must be a string or an object"),
            ({"style": 0}, "Unknown style '0'"),
        ],
        ids=lambda v: json.dumps(v) if isinstance(v, dict) else None,
    )
    def test_unknown_names_are_errors(self, tmp_path, capsys, payload, expected):
        output = cli(capsys, tmp_path, payload)
        assert output["status"] == "error"
        assert expected in output["message"]

    @pytest.mark.parametrize(
        "payload,expected",
        [
            ({"foo": 1}, "unknown input fields ignored: ['foo']"),
            ({"output_dir": "x"}, "unknown input fields ignored: ['output_dir']"),
            ({"metrics": list("abcdef")}, "only the first 4 of 6 metrics"),
            ({"vad": [0, 0, 0]}, "emotion 'joy' ignored: vad"),
            ({"effect": "flame", "params": {"cooling": 1}}, "params ['cooling'] ignored: flame reads"),
            ({"params": {"cooling": 1}}, "params ['cooling'] ignored: no effect reads"),
            ({"params": {"twist": 1, "modulus": 8}}, "no single effect reads all"),
            ({"composition": "blend", "mask": "radial"}, "mask ignored"),
            ({"mask": "radial", "blend_mode": "ADD"}, "overlay ['blend'] ignored"),
            ({"params": {"mask_anim_speed": 1.0}}, "['mask_anim_speed'] only apply"),
            ({"overlay": {"effect": "wave", "opacity": 1}}, "overlay ['opacity'] ignored"),
            ({"vocabulary": {"particle": "x"}}, "vocabulary ['particle'] ignored"),
            ({"palette": [[0, 0, 0], [9, 9, 9]], "color_scheme": "fire"}, "color_scheme ignored"),
            (
                {"effect": "cppn", "color_scheme": "fire", "params": {"color_mode": "rgb"}},
                "['color_mode'] ignored",
            ),
            ({"variant": "alien", "params": {"arms": 5}}, "no effect with variant 'alien' reads"),
            ({"mask": "radial", "composition": "sdf_masked"}, "composition 'sdf_masked' ignored"),
            ({"overlay": {"blend": "ADD"}, "blend_mode": "MULTIPLY"}, "blend_mode ignored"),
            ({"overlay": {"mix": 0.5}, "overlay_mix": 0.1}, "overlay_mix ignored"),
            ({"duration": 2, "fps": 9}, "duration, fps ignored"),
            ({"seed": 3.9}, "seed changed from 3.9 to 3"),
            ({"width": 160.5}, "width changed from 160.5 to 160"),
            ({"palette": [[300, 0, 0], [0, 0, 90]]}, "palette color [300, 0, 0] changed to [255, 0, 0]"),
            (
                {"decoration": "frame", "vocabulary": {"decoration_chars": ["Q"]}},
                "decoration_chars ignored: decoration 'frame'",
            ),
            ({"vocabulary": {"kaomoji_moods": ["hapy"]}}, "unknown kaomoji_moods ['hapy']"),
        ],
        ids=lambda v: json.dumps(v) if isinstance(v, dict) else None,
    )
    def test_ignored_input_warns(self, tmp_path, capsys, payload, expected):
        output = cli(capsys, tmp_path, {"emotion": "joy", "seed": 3, **payload})
        assert output["status"] == "ok"
        assert any(expected in w for w in output.get("warnings", [])), output

    def test_text_without_emotion_words_warns(self, tmp_path, capsys):
        output = cli(capsys, tmp_path, {"headline": "BTC $95,000", "seed": 3})
        assert output["vad"] == [0.0, 0.0, 0.0]
        assert any("no emotion words" in w for w in output["warnings"])


class TestInputPriority:
    def test_cli_value_equal_to_the_default_still_wins(self, tmp_path, capsys):
        stdin = {"emotion": "joy", "seed": 3, "fps": 30, "duration": 0.2, "video": True, "variants": 2}
        output = cli(capsys, tmp_path, stdin, "--fps", "15", "--variants", "1")
        assert len(output["results"]) == 1
        assert output["results"][0]["fps"] == 15

    def test_mp4_implies_video(self, tmp_path, capsys):
        payload = {"emotion": "joy", "seed": 3, "duration": 0.2, "fps": 5, "mp4": True}
        output = cli(capsys, tmp_path, payload)
        assert output["results"][0]["format"] == "gif"

    def test_emotion_name_is_normalized(self, tmp_path, capsys):
        output = cli(capsys, tmp_path, {"emotion": " Joy ", "seed": 3})
        assert output["emotion"] == "joy"
        assert output["vad"] == list(VAD_ANCHORS["joy"].as_tuple())

    def test_headline_sets_the_mood(self, tmp_path, capsys):
        output = cli(capsys, tmp_path, {"headline": "MARKET CRASH PANIC", "seed": 3})
        assert output["emotion"] is None
        assert output["vad"][0] < -0.5 < 0.5 < output["vad"][1]

    @pytest.mark.parametrize(
        "payload",
        [
            {"overlay": {"effect": "wave", "blend": "SCREEN", "mix": 0.8}},
            {"overlay": "wave", "blend_mode": "SCREEN", "overlay_mix": 0.8},
        ],
        ids=["nested", "flat"],
    )
    def test_overlay_spellings_are_equal(self, tmp_path, capsys, payload):
        base = {"emotion": "joy", "seed": 3}
        args = ("--overlay", "wave", "--blend-mode", "SCREEN", "--overlay-mix", "0.8")
        from_cli = cli(capsys, tmp_path, base, *args)
        assert pixels(cli(capsys, tmp_path, {**base, **payload})) == pixels(from_cli)

    def test_capabilities_lists_what_validation_accepts(self, capsys, tmp_path):
        viz_cli.main(["capabilities"])
        capabilities = json.loads(capsys.readouterr().out)
        assert capabilities["effect_params"] == EFFECT_PARAMS
        assert "default" in capabilities["color_schemes"]
        assert set(capabilities["charsets_convert"]) == set(CHAR_SETS)


class TestTextToEmotion:
    @pytest.mark.parametrize("name", sorted(set(VAD_ANCHORS) - {"neutral"}))
    def test_every_emotion_name_is_a_keyword(self, name):
        detected, anchor = text_to_emotion(name), VAD_ANCHORS[name]
        assert detected.valence * anchor.valence > 0
        assert detected.arousal * anchor.arousal > 0

    @pytest.mark.parametrize(
        "text",
        [
            "Markets crashed, stocks plunged, investors panicked",
            "prices falling, losses mounting",
            "the index dropped and fell again",
            "I am furious",
            "很难过",
            "市场大跌",
            "I am not happy",
            "一点也不开心",
            "市场特别恐慌",
            "分别下跌",
            "我不是很开心",
            "不怎么开心",
            "没有任何希望",
        ],
    )
    def test_negative_text(self, text):
        assert text_to_emotion(text).valence < 0

    @pytest.mark.parametrize(
        "text",
        [
            "I am so happy, full of joy and love",
            "hope rising",
            "tech stocks rallied",
            "很高兴",
            "市场大涨",
            "no crash, no panic, no fear",
            "Don’t panic",
            "没有恐慌",
            "今天特别开心",
            "个别上涨",
            "不用担心",
            "不那么可怕",
            "别太担心",
            "No doubt the rally continues",
            "No 1 record high",
            "not only happy but proud",
        ],
    )
    def test_positive_text(self, text):
        assert text_to_emotion(text).valence > 0

    def test_negation_stops_at_punctuation(self):
        assert text_to_emotion("no, crash").valence < 0

    def test_other_words_match_nothing(self):
        assert find_emotion_words("the king sent this thing during spring") == []


class TestConvert:
    @pytest.mark.parametrize("name", sorted(CHAR_SETS))
    def test_brighter_input_gives_brighter_output(self, name):
        ramp = Image.linear_gradient("L").rotate(90).resize((256, 64)).convert("RGB")
        art, _ = image_to_ascii_art(ramp, char_set=name, bg_color="#0a0a0a")
        third = art.width // 3
        luma = [
            ImageStat.Stat(art.convert("L").crop((i * third, 0, (i + 1) * third, art.height))).mean[0]
            for i in range(3)
        ]
        assert luma == sorted(luma) and luma[2] > luma[0] + 20

    def test_light_background_uses_the_reverse_ramp(self):
        white = Image.new("RGB", (32, 32), "white")
        assert set(image_to_ascii_art(white, bg_color="white")[1]) == {" ", "\n"}
        assert " " not in image_to_ascii_art(white, bg_color="black")[1]

    @pytest.mark.parametrize("name", sorted(CHAR_SETS))
    def test_every_character_has_its_own_glyph(self, name):
        font = get_font(16)

        def glyph(char):
            mask = font.getmask(char)
            return mask.size, bytes(mask)

        glyphs = {char: glyph(char) for char in CHAR_SETS[name] if char != " "}
        assert glyph("\U0001f680") not in glyphs.values()  # 缺字方块 - missing-glyph box
        assert len(set(glyphs.values())) == len(glyphs)

    def test_ignored_input_leaves_the_picture_alone(self, tmp_path, capsys):
        source = tmp_path / "in.png"
        Image.linear_gradient("L").save(source)
        ignored = tmp_path / "ignored.json"
        ignored.write_text(json.dumps({"emotion": "joy", "headline": ""}))
        blank = tmp_path / "blank.json"
        blank.write_text(json.dumps({"headline": " ", "metrics": ["", " "], "timestamp": " "}))
        images = []
        for args in ([], ["--input", str(blank)], ["--input", str(ignored)]):
            viz_cli.main(["convert", str(source), "--output-dir", str(tmp_path), *args])
            output = json.loads(capsys.readouterr().out)
            with Image.open(output["path"]) as img:
                images.append(img.tobytes())
        assert "['emotion']" in output["warnings"][0]
        assert images[0] == images[1] == images[2]

    def test_overlay_draws_text(self):
        plain = add_market_overlay(Image.new("RGB", (400, 200)), {})
        text = {"headline": "大盘", "metrics": ["BTC ₿1"], "timestamp": "2026"}
        assert add_market_overlay(Image.new("RGB", (400, 200)), text).tobytes() != plain.tobytes()

    def test_cli(self, tmp_path, capsys):
        source = tmp_path / "in.png"
        Image.linear_gradient("L").save(source)
        overlay = tmp_path / "overlay.json"
        overlay.write_text(json.dumps({"headline": "DOW"}))
        viz_cli.main([
            "convert", str(source), "--charset", "blocks", "--emotion", "bull",
            "--output-dir", str(tmp_path), "--input", str(overlay),
        ])
        output = json.loads(capsys.readouterr().out)
        assert output["status"] == "ok"
        with Image.open(output["path"]) as img:
            assert list(img.size) == output["size"]


def doc(path):
    with open(os.path.join(_ROOT, path), encoding="utf-8") as f:
        return f.read()


def reference(name):
    return doc(f"skills/viz-ascii-art/references/{name}.md")


def section(text, title):
    """取一节，到下一个同级标题为止 - One section, up to the next heading of its level"""
    return re.split(r"^## ", text.split(f"\n## {title}")[1], flags=re.M)[0]


def table(text):
    """表格各行，去掉表头 - Table rows without the header"""
    lines = re.findall(r"^\|(.+)\|$", text, flags=re.M)
    rows = [[cell.strip() for cell in line.split(" | ")] for line in lines]
    return [row for row, line in zip(rows, lines) if set(line) - set("-| ")][1:]


def names(text):
    return re.findall(r"`(\w+)`", text)


def names_with_dashes(text):
    return re.findall(r"`(--[\w-]+)`", text)


def parser_options(command):
    """一个子命令的长选项 - The long options of one subcommand"""
    commands = next(a for a in viz_cli.build_parser()._actions if a.dest == "command")
    actions = commands.choices[command]._actions
    return {o for a in actions for o in a.option_strings if o.startswith("--")} - {"--help"}


def viz_cli_capabilities(capsys):
    viz_cli.main(["capabilities"])
    return json.loads(capsys.readouterr().out)


def params_with_defaults(cell):
    """`segments=6` (3-12), `cx=0.5` → {"segments": (6, (3, 12)), "cx": (0.5, None)}"""
    found = {}
    pattern = r"`(\w+)=([^`]+)`(?: \((-?[\d.]+)-(-?[\d.]+)\))?"
    for name, default, low, high in re.findall(pattern, cell):
        try:
            default = json.loads(default)
        except json.JSONDecodeError:
            pass  # 名字，如 circle - a name such as circle
        found[name] = (default, (float(low), float(high)) if low else None)
    return found


class TestDocs:
    """选项的名称、默认值和范围只写在 skill 的参考文件里 - One written copy, checked against the code"""

    def test_effect_tables_match_the_code(self):
        parts = re.split(r"^### (\w+)$", reference("EFFECTS"), flags=re.M)
        ranges = {}
        for name, text in zip(parts[1::2], parts[2::2]):
            rows = table(re.split(r"^## ", text, flags=re.M)[0])
            defaults = {
                row[0]: None if row[1] == "image seed" else json.loads(row[1]) for row in rows
            }
            assert defaults == EFFECT_PARAMS[name], name
            for param, _, span, _ in rows:
                numbers = re.fullmatch(r"(-?[\d.]+)-(-?[\d.]+)", span)
                if numbers:
                    ranges[name, param] = tuple(map(float, numbers.groups()))
                elif span not in ("bool", "int"):
                    assert span.split("/") == list(PARAM_CHOICES[param]), (name, param)
        assert set(parts[1::2]) == set(EFFECT_PARAMS)

        used = [
            (effect, param, value)
            for effect, variants in VARIANT_REGISTRY.items()
            for variant in variants
            for param, span in variant["params"].items()
            if isinstance(span, tuple)
            for value in span
        ]
        for seed in range(400):
            rng = random.Random(seed)
            spec = VisualGrammar(seed=seed).generate(
                energy=rng.random(), structure=rng.random(), intensity=rng.random()
            )
            used += [(spec.bg_effect, *item) for item in spec.bg_params.items()]
        for effect, param, value in used:
            low, high = ranges.get((effect, param), (float("-inf"), float("inf")))
            if isinstance(value, (int, float)):
                assert low <= value <= high, (effect, param, value)

    def test_kaomoji_examples_exist(self):
        with open(os.path.join(_ROOT, "docs/kaomoji.md"), encoding="utf-8") as f:
            rows = re.findall(r"^\| `(\w+)` \|(.*)\|$", f.read(), flags=re.M)
        rows = [(category, text) for category, text in rows if category in KAOMOJI_SINGLE]
        assert {category for category, _ in rows} == set(KAOMOJI_SINGLE)
        for category, text in rows:
            faces = [face.strip() for _, face in re.findall(r"(?<!`)(`+)(?!`)(.+?)(?<!`)\1(?!`)", text)]
            assert len(faces) >= 3
            assert set(faces) <= set(KAOMOJI_SINGLE[category]), category

    @pytest.mark.parametrize(
        "title,registry,skip,generate",
        [
            ("Domain Transforms", TRANSFORM_REGISTRY, ("u", "v"), "_generate_transform_params"),
            ("PostFX Chain", POSTFX_REGISTRY, ("buffer", "_time", "_kw"), "_generate_postfx_params"),
        ],
    )
    def test_chain_tables_match_the_code(self, title, registry, skip, generate):
        rows = table(section(reference("COMPOSITION"), title).split("\n###")[0])
        assert {names(row[0])[0] for row in rows} == set(registry)
        for row in rows:
            name = names(row[0])[0]
            written = params_with_defaults(" ".join(row[1:]))
            signature = inspect.signature(registry[name]).parameters
            assert {k: v[0] for k, v in written.items()} == {
                k: p.default for k, p in signature.items() if k not in skip
            }, name
            for seed in range(200):
                grammar = VisualGrammar(seed=seed)
                for param, value in getattr(grammar, generate)(name, seed / 199).items():
                    if param != "type":
                        value = value["base"] if isinstance(value, dict) else value
                        low, high = written[param][1]
                        assert low <= value <= high, (name, param, value)

    def test_mask_table_matches_the_code(self):
        rows = table(section(reference("COMPOSITION"), "Spatial Masks"))
        assert {names(row[0])[0] for row in rows} == set(MASK_REGISTRY)

        def weights(name, params):
            mask = MASK_REGISTRY[name]()
            ctx = Context(40, 40, 0.0, 0, 5, random.Random(5), params)
            state = mask.pre(ctx, None)
            return [mask.main(x, y, ctx, state).char_idx for y in range(40) for x in range(40)]

        for row in rows:
            name = names(row[0])[0]
            written = {k: v[0] for k, v in params_with_defaults(row[2]).items()}
            assert set(written) == set(MASK_PARAMS[name]), name
            assert weights(name, {f"mask_{k}": v for k, v in written.items()}) == weights(name, {})
            ring = {"mask_sdf_shape": "ring"} if name == "sdf" else {}
            assert weights(name, {f"mask_{k}": v for k, v in written.items()} | ring) == weights(
                name, ring
            )

    def test_variant_and_mode_tables_match_the_code(self):
        text = reference("COMPOSITION")
        variants = {
            row[0].split()[0]: row[1].split(", ") for row in table(section(text, "Structural Variants"))
        }
        assert variants == {k: [v["name"] for v in vs] for k, vs in VARIANT_REGISTRY.items()}
        modes = {names(row[0])[0]: names(row[1]) for row in table(section(text, "Composition Modes"))}
        assert modes.pop("blend") == ["mix"]
        assert {k: set(v) for k, v in modes.items()} == {
            k: set(v) for k, v in COMPOSITION_MASKS.items()
        }

    def test_emotion_table_matches_the_code(self):
        rows = table(reference("EMOTIONS"))
        written = {row[0].strip("*"): tuple(map(float, row[2:5])) for row in rows}
        assert written == {name: ev.as_tuple() for name, ev in VAD_ANCHORS.items()}

    def test_visual_option_lists_match_the_code(self):
        text = reference("VISUAL_OPTIONS")

        def first_column(title):
            return {names(row[0])[0] for row in table(section(text, title))}

        assert first_column("Layouts") == viz_cli._VALID_LAYOUTS
        assert first_column("Color Schemes") == {*COLOR_SCHEMES, "default"}
        assert set(names(section(text, "Decorations"))) == viz_cli._VALID_DECORATIONS
        assert set(names(section(text, "Blend Modes"))) - {"overlay"} == viz_cli._VALID_BLEND_MODES
        listed = []
        for category, gradients in table(section(text, "ASCII Gradients")):
            assert category.endswith(f"({len(names(gradients))})"), category
            listed += names(gradients)
        assert sorted(listed) == sorted(GRADIENTS)

    def test_style_lists_match_the_code(self):
        parts = re.split(r"^### `(\w+)`.*$", reference("STYLES"), flags=re.M)
        assert parts[1::2] == list(STYLE_PRESETS)
        for name, text in zip(parts[1::2], parts[2::2]):
            fields = dict(re.findall(r"^- \*\*(\w+)\*\*: (.+)$", text, flags=re.M))
            preset = STYLE_PRESETS[name]
            assert fields["Effects"].split(", ") == preset["effects"], name
            assert fields["Gradients"].split(", ") == preset["gradients"], name
            for field, key in (("Transforms", "transforms"), ("PostFX", "postfx")):
                written = [
                    [] if chain == "none" else re.findall(r"[a-z]+(?:_[a-z]+)*(?![^(]*\))", chain)
                    for chain in fields[field].split(", ")
                ]
                assert written == [[fx["type"] for fx in chain] for chain in preset[key]], name

    @pytest.mark.parametrize(
        "path",
        [
            "README.md",
            "docs/ai-integration.md",
            "skills/viz-ascii-art/SKILL.md",
            *sorted(
                f"skills/viz-ascii-art/references/{name}"
                for name in os.listdir(os.path.join(_ROOT, "skills/viz-ascii-art/references"))
            ),
        ],
    )
    def test_json_examples_work_as_written(self, tmp_path, capsys, path):
        """文档里的每个输入示例都能用，且没有被忽略的部分 - Doc examples run without warnings"""
        text = doc(path)
        examples = 0
        for start in re.finditer(r"^(?:echo ')?(?=\{)", text, flags=re.M):
            if text.startswith(('{"status"', '{\n  "status"'), start.end()):
                continue  # 输出示例 - an output example
            example, _ = json.JSONDecoder().raw_decode(text, start.end())
            examples += 1
            payload = {"emotion": "joy", **example}
            if "vad" in payload:
                payload.pop("emotion")
            # 小画布跑得快；要看清字符的例子需要大一点的，否则字符会太小而有警告
            # A small canvas is fast. Readable characters need a larger one, or they are too small
            side = 360 if "char_size" in payload else 160
            payload.update(width=side, height=side, variants=1)
            for name in ("video", "mp4", "duration", "fps"):
                payload.pop(name, None)
            output = cli(capsys, tmp_path, payload)
            assert output["status"] == "ok" and "warnings" not in output, (example, output)
        assert examples or path.endswith("STYLES.md")

    @pytest.mark.parametrize(
        "path,sentence",
        [
            ("README.md", "with VIZ {}:"),
            ("docs/ai-integration.md", "本文对应 VIZ {}，"),
            ("skills/viz-ascii-art/SKILL.md", "This skill describes VIZ {}."),
        ],
    )
    def test_docs_describe_this_version(self, path, sentence):
        """每次发版都要更新 README、API 说明和 skill - Part of every release, see AGENTS.md

        失败时先照 AGENTS.md 的发版步骤核对这个文件，再改里面的版本号。
        When this fails, check the file as the release steps in AGENTS.md say, then set its version.
        """
        assert sentence.format(__version__) in doc(path)

    def test_every_input_field_is_documented(self):
        fields = set(viz_cli._INPUT_SCHEMA)
        text = doc("docs/ai-integration.md").split("## 输入协议")[1].split("## 情绪系统")[0]
        assert fields <= {name for row in table(text) for name in names(row[0])}
        assert fields <= set(names(doc("skills/viz-ascii-art/SKILL.md")))
        vocabulary = section(doc("docs/ai-integration.md"), "视觉词汇覆盖")
        assert [names(row[0])[0] for row in table(vocabulary)] == list(_VOCABULARY_FIELDS)

    def test_output_settings_match_the_code(self):
        text = section(reference("VISUAL_OPTIONS"), "Output Settings")
        rows = {tuple(names(row[0])): row[1:3] for row in table(text)}
        assert rows.pop(("seed",)) == ["random", "any integer"]
        assert rows.pop(("video",))[0] == rows.pop(("mp4",))[0] == "false"
        assert set(rows) == {("width", "height"), ("duration",), ("fps",), ("variants",)}
        for fields, (default, span) in rows.items():
            low, high = map(float, span.split("-"))
            for field in fields:
                # 尺寸不给时由画布决定，是 None - Sizes are None until the canvas is chosen
                assert (make_content({})[field] or 1080) == float(default), field
                assert make_content({field: 0})[field] == low, field
                assert make_content({field: 10**6})[field] == high, field
                assert f"({span}, default {default})" in viz_cli._INPUT_SCHEMA[field], field
        span = table(section(reference("VISUAL_OPTIONS"), "Readable Characters"))[0][1]
        assert [make_content({"char_size": n})["char_size"] for n in (0, 10**6)] == [*map(int, span.split("-"))]
        assert f"({span}, " in viz_cli._INPUT_SCHEMA["char_size"]
        assert f"the first {MAX_DRAWN_METRICS} are drawn" in text
        assert f"the first {MAX_DRAWN_METRICS} are drawn" in viz_cli._INPUT_SCHEMA["metrics"]
        limits = re.findall(r"(\d+) (?:characters )?for (?:each of the )?`(\w+)`", text)
        assert {name for _, name in limits} == {"headline", "title", "body", "metrics"}
        for limit, name in limits:
            long = "x" * 1000
            kept = make_content({name: [long] if name == "metrics" else long})[name]
            kept = kept[0] if name == "metrics" else kept
            assert len(kept.removesuffix("...")) == int(limit), name
            assert f"up to {limit}" in viz_cli._INPUT_SCHEMA[name], name

    def test_command_line_table_matches_the_parser(self):
        """文档说清哪些字段没有对应的选项 - The docs say which fields have no option"""
        options = parser_options("generate")
        fields = {name: "--" + name.replace("_", "-") for name in viz_cli._INPUT_SCHEMA}
        without = {name for name, option in fields.items() if option not in options}
        assert options - set(fields.values()) == {"--text", "--input", "--output-dir"}
        text = doc("docs/ai-integration.md").split("| JSON 字段 | CLI |")[1].split("\n\n")[0]
        rows = dict(line.strip("| ").split(" | ") for line in text.splitlines()[2:])
        assert rows.pop("`body`") == "`--text`" and "--text" in options
        json_only = next(names(k) for k, v in rows.items() if v.startswith("没有对应选项"))
        assert set(json_only) == without - {"body"}

    def test_convert_options_match_the_code(self, tmp_path, capsys):
        options = parser_options("convert")
        assert set(viz_cli._CONVERT_OPTIONS) == options | {"image"}
        text = section(reference("VISUAL_OPTIONS"), "Image Conversion")
        rows = {names_with_dashes(row[0])[0]: row[1:] for row in table(text)}
        assert set(rows) == options - {"--output-dir", "--input"}
        assert set(names(rows["--charset"][1])) == set(CHAR_SETS)

        source = tmp_path / "in.png"
        Image.linear_gradient("L").save(source)
        images = []
        for args in ([], [x for name, row in rows.items() for x in (name, row[0].strip("`"))]):
            viz_cli.main(["convert", str(source), *args, "--output-dir", str(tmp_path)])
            output = json.loads(capsys.readouterr().out)
            assert set(output) <= set(viz_cli_capabilities(capsys)["output_schema"]["convert"])
            with Image.open(output["path"]) as img:
                assert img.width == int(256 * float(rows["--scale"][0])) * 8
                images.append(img.tobytes())
        assert images[0] == images[1]

    def test_output_schema_names_every_key(self, tmp_path, capsys):
        schema = viz_cli_capabilities(capsys)["output_schema"]
        fine = cli(capsys, tmp_path, {"emotion": "joy", "colour": 1})
        wrong = cli(capsys, tmp_path, {"layout": "nope"})
        assert set(fine) == set(schema["generate"])
        assert set(wrong) == set(schema["error"])
        listed = re.search(r"\{(.*?)\}", schema["generate"]["results"])[1].split(", ")
        assert set(fine["results"][0]) <= set(listed)
        for path in ("docs/ai-integration.md", "skills/viz-ascii-art/SKILL.md"):
            assert {"warnings", "errors", "message"} <= set(names(doc(path))), path

    @pytest.mark.skipif(
        not (sys.platform.startswith("linux") and os.path.isdir(os.path.join(_ROOT, "assets"))),
        reason="one platform is enough, and the sdist has no assets",
    )
    def test_readme_pictures_are_what_their_commands_render(self, tmp_path, capsys):
        """画面变了就要重出 README 的图 - Render assets/example-* again when pictures change"""
        assets = {
            "joy": "example-joy.png",
            "panic": "example-panic.gif",
            "love": "example-love-blocks.png",
            "love-chars": "example-love-characters.png",
        }
        readme = doc("README.md")
        shown = {n for n in os.listdir(os.path.join(_ROOT, "assets")) if n.startswith("example-")}
        assert shown == set(assets.values()) == set(re.findall(r"/assets/([\w.-]+)", readme))
        for folder, asset in assets.items():
            command = re.search(rf"^viz (generate .*) --output-dir \./runs/{folder}$", readme, re.M)
            viz_cli.main([*shlex.split(command[1]), "--output-dir", str(tmp_path)])
            path = json.loads(capsys.readouterr().out)["results"][0]["path"]
            with Image.open(path) as new, Image.open(os.path.join(_ROOT, "assets", asset)) as old:
                assert (new.size, new.n_frames) == (old.size, old.n_frames), asset
                for a, b in zip(ImageSequence.Iterator(new), ImageSequence.Iterator(old)):
                    difference = ImageChops.difference(a.convert("RGB"), b.convert("RGB"))
                    assert max(ImageStat.Stat(difference).mean) < 1, asset

    def test_documented_imports_work(self):
        """文档和 docstring 里的 import 都能用 - Imports in the docs and docstrings resolve"""
        paths = [f"docs/{n}" for n in sorted(os.listdir(os.path.join(_ROOT, "docs"))) if n.endswith(".md")]
        for package in ("procedural", "lib"):
            for folder, _, files in os.walk(os.path.join(_ROOT, package)):
                paths += [os.path.relpath(os.path.join(folder, n), _ROOT) for n in files if n.endswith(".py")]
        found = 0
        for path in paths:
            pattern = r"^ *from ((?:viz\.)?(?:procedural|lib)[\w.]*) import (\w+(?:, \w+)*)$"
            for module, imported in re.findall(pattern, doc(path), flags=re.M):
                if path.endswith(".py") and module.startswith("viz."):
                    # 真正的回退导入在 except 里 - Real fallback imports stand in an except block
                    assert re.search(rf"except ImportError:\n(?: +.*\n)*? +from {re.escape(module)} ", doc(path)), path
                    continue
                for name in imported.split(", "):
                    found += 1
                    if not hasattr(importlib.import_module(module), name):
                        importlib.import_module(f"{module}.{name}")
        assert found > 50

    def test_face_count(self):
        faces = sum(len(v) for v in KAOMOJI_SINGLE.values())
        assert f"{faces} kaomoji" in doc("README.md") or f"{faces} faces" in doc("README.md")

    def test_relative_links_resolve(self):
        def anchor(title):
            title = re.sub(r"[^\w\- ]", "", title.strip().lower())
            return title.replace(" ", "-")

        for folder in ("docs", "skills/viz-ascii-art", "skills/viz-ascii-art/references"):
            for name in sorted(os.listdir(os.path.join(_ROOT, folder))):
                if not name.endswith(".md"):
                    continue
                for link in re.findall(r"\]\(([^)\s]+)\)", doc(f"{folder}/{name}")):
                    if "://" in link:
                        continue
                    target, _, fragment = link.partition("#")
                    path = f"{folder}/{target or name}"
                    assert os.path.exists(os.path.join(_ROOT, path)), f"{name}: {link}"
                    if fragment:
                        titles = re.findall(r"^#+ (.+)$", doc(path), flags=re.M)
                        assert fragment in map(anchor, titles), f"{name}: {link}"
