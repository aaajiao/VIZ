"""test 输出可靠性 - reproducible bytes, input handling, JSON errors, small canvases"""

import importlib.util
import inspect
import json
import os
import random
import re
import shutil
import subprocess
import sys
import time

import pytest
from PIL import Image

from lib.kaomoji import pick_kaomoji
from procedural.effects import EFFECT_REGISTRY, get_effect
from procedural.engine import Engine, frame_count
from procedural.flexible import FlexiblePipeline
from procedural.flexible.modulator import modulate_visual_params
from procedural.layers import KaomojiSprite
from procedural.masks import MASK_PARAMS, MASK_REGISTRY
from procedural.palette import ASCII_GRADIENTS
from procedural.style_presets import STYLE_PRESETS

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_SMALL = ["--width", "160", "--height", "160"]

_spec = importlib.util.spec_from_file_location("viz_cli", os.path.join(_ROOT, "viz.py"))
viz_cli = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(viz_cli)


def run_cli(args, stdin="", env=None):
    return subprocess.run(
        [sys.executable, "viz.py", *args],
        cwd=_ROOT,
        capture_output=True,
        text=True,
        input=stdin,
        timeout=60,
        env={**os.environ, **(env or {})},
    )


def generate(out_dir, *args, stdin="", env=None):
    """跑一次 generate，要求成功且 stdout 只有 JSON"""
    result = run_cli(["generate", *args, "--output-dir", str(out_dir)], stdin, env)
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)


def read_bytes(path):
    with open(path, "rb") as f:
        return f.read()


class TestReproducible:
    @pytest.mark.parametrize(
        "extra",
        [[], ["--video", "--duration", "0.4", "--fps", "5"]],
        ids=["png", "gif"],
    )
    def test_same_command_gives_same_bytes(self, tmp_path, extra):
        args = ["--emotion", "joy", "--seed", "7", *_SMALL, *extra]
        first, second = (
            generate(tmp_path / hash_seed, *args, env={"PYTHONHASHSEED": hash_seed})
            for hash_seed in ("1", "2")
        )
        assert read_bytes(first["results"][0]["path"]) == read_bytes(
            second["results"][0]["path"]
        )

    def test_each_companion_json_replays_its_own_image(self, tmp_path):
        payload = {
            "emotion": "euphoria",
            "headline": "DOW +600",
            "style": "psychedelic",
            "composition": "radial_masked",
            "seed": 10,
            "variants": 3,
            "width": 160,
            "height": 160,
        }
        original = generate(tmp_path / "a", stdin=json.dumps(payload))
        assert len(original["results"]) == 3
        for i, entry in enumerate(original["results"]):
            companion = os.path.splitext(entry["path"])[0] + ".json"
            record = json.loads(read_bytes(companion))
            assert record["seed"] == entry["seed"]
            assert record["timestamp"]
            assert record["viz_version"] == viz_cli.__version__

            replay = generate(tmp_path / f"replay{i}", "--input", companion)
            assert [r["seed"] for r in replay["results"]] == [entry["seed"]]
            assert read_bytes(replay["results"][0]["path"]) == read_bytes(entry["path"])

    def test_face_does_not_change_between_frames(self):
        def frame(sprite, t):
            img = Image.new("RGB", (400, 120))
            sprite.render(img, time=t)
            return img.tobytes()

        sprite = KaomojiSprite("joy", x=20, y=20, scale=3)
        assert len({frame(sprite, t / 5) for t in range(8)}) == 1

    def test_animated_mask_params_stay_as_given(self):
        given = {"mask_invert": False, "mask_softness": 0, "mask_radius": 0.3}
        assert modulate_visual_params(given, t=1.0) == given

    def test_faces_vary_with_the_seed(self):
        def faces(seed):
            pipe = FlexiblePipeline(seed=seed, internal_size=(40, 40), output_size=(160, 160))
            spec_faces = []
            build = pipe._build_sprites

            def spy(*args, **kwargs):
                sprites = build(*args, **kwargs)
                spec_faces.extend(s.art for s in sprites if isinstance(s, KaomojiSprite))
                return sprites

            pipe._build_sprites = spy
            pipe.generate(emotion="joy", seed=seed)
            return spec_faces

        assert faces(1) == faces(1)
        assert len({str(faces(seed)) for seed in range(1, 6)}) > 1

    def test_pick_kaomoji_uses_the_given_rng(self):
        picks = [pick_kaomoji("happy", random.Random(3)) for _ in range(5)]
        assert len(set(picks)) == 1


class TestOutputNames:
    def test_claimed_names_never_repeat(self, tmp_path):
        out = str(tmp_path)
        names = [
            os.path.basename(viz_cli._claim_name(out, "viz_x_s1", ".json", (".png",)))
            for _ in range(3)
        ]
        assert names == ["viz_x_s1", "viz_x_s1-2", "viz_x_s1-3"]

    def test_existing_image_without_companion_is_kept(self, tmp_path):
        (tmp_path / "viz_x_s1.png").write_bytes(b"old")
        base = viz_cli._claim_name(str(tmp_path), "viz_x_s1", ".json", (".png",))
        assert base.endswith("viz_x_s1-2")

    def test_parallel_runs_keep_both_images(self, tmp_path):
        procs = [
            subprocess.Popen(
                [sys.executable, "viz.py", "generate", "--seed", "5", "--effect", effect]
                + [*_SMALL, "--output-dir", str(tmp_path)],
                cwd=_ROOT,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
            )
            for effect in ("plasma", "wave", "moire")
        ]
        paths = {json.loads(p.communicate(timeout=60)[0])["results"][0]["path"] for p in procs}
        assert len(paths) == 3
        assert all(os.path.getsize(p) > 0 for p in paths)

    @pytest.mark.skipif(sys.platform == "win32", reason="POSIX signals")
    def test_killed_run_leaves_no_empty_json(self, tmp_path):
        proc = subprocess.Popen(
            [sys.executable, "viz.py", "generate", *_SMALL, "--seed", "4"]
            + ["--video", "--duration", "30", "--fps", "60", "--output-dir", str(tmp_path)],
            cwd=_ROOT,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        try:
            deadline = time.monotonic() + 30
            while not list(tmp_path.glob("*.json")) and time.monotonic() < deadline:
                time.sleep(0.05)
            time.sleep(0.5)
        finally:
            proc.kill()
            proc.wait(timeout=30)
        (record,) = tmp_path.glob("*.json")
        assert json.loads(record.read_text(encoding="utf-8"))["seed"] == 4

    def test_interrupted_run_leaves_no_files(self, tmp_path, monkeypatch):
        def interrupted(self, output_path, **kwargs):
            with open(output_path, "wb") as f:
                f.write(b"GIF89a")
            raise KeyboardInterrupt

        monkeypatch.setattr(FlexiblePipeline, "generate_video", interrupted)
        source = tmp_path / "in.json"
        source.write_text("{}")
        out = tmp_path / "out"
        with pytest.raises(KeyboardInterrupt):
            viz_cli.main(["generate", "--input", str(source), "--video", "--output-dir", str(out)])
        assert os.listdir(out) == []

    def test_failed_render_leaves_no_files(self, tmp_path):
        payload = {"seed": 1, "effect": "wave", "params": {"wave_count": "many"}}
        result = run_cli(
            ["generate", *_SMALL, "--output-dir", str(tmp_path)], json.dumps(payload)
        )
        assert result.returncode == 1
        assert json.loads(result.stdout)["status"] == "error"
        assert os.listdir(tmp_path) == []


class TestInput:
    def test_slow_producer_is_read(self, tmp_path):
        proc = subprocess.Popen(
            [sys.executable, "viz.py", "generate", *_SMALL, "--output-dir", str(tmp_path)],
            cwd=_ROOT,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
        )
        time.sleep(1.0)
        out, _ = proc.communicate(b'{"emotion": "panic", "seed": 3}', timeout=60)
        output = json.loads(out)
        assert output["emotion"] == "panic"
        assert output["results"][0]["seed"] == 3
        assert "warnings" not in output

    def _with_pipe(self, monkeypatch, write):
        """把 sys.stdin 换成一个管道，write 决定往里写什么"""
        read_fd, write_fd = os.pipe()
        monkeypatch.setattr(sys, "stdin", os.fdopen(read_fd))
        write(write_fd)
        return write_fd

    def test_silent_open_pipe_does_not_hang(self, monkeypatch):
        write_fd = self._with_pipe(monkeypatch, lambda fd: None)
        try:
            warnings = []
            monkeypatch.setattr(viz_cli, "_STDIN_WAIT_SECONDS", 0.2)
            assert viz_cli._load_input(None, warnings) == {}
            assert len(warnings) == 1 and "--input -" in warnings[0]
        finally:
            os.close(write_fd)

    def test_waits_for_eof_once_data_starts(self, monkeypatch):
        write_fd = self._with_pipe(monkeypatch, lambda fd: os.write(fd, b'{"seed":'))
        import threading

        def finish():
            os.write(write_fd, b" 9}")
            os.close(write_fd)

        timer = threading.Timer(0.5, finish)
        timer.start()
        monkeypatch.setattr(viz_cli, "_STDIN_WAIT_SECONDS", 0.2)
        assert viz_cli._load_input(None, []) == {"seed": 9}
        timer.join()

    @pytest.mark.skipif(sys.platform == "win32", reason="no non-blocking pipes")
    def test_non_blocking_pipe_is_read_to_the_end(self, monkeypatch):
        import threading

        write_fd = self._with_pipe(monkeypatch, lambda fd: os.write(fd, b'{"seed":'))
        os.set_blocking(sys.stdin.fileno(), False)

        def finish():
            os.write(write_fd, b" 9}")
            os.close(write_fd)

        timer = threading.Timer(0.3, finish)
        timer.start()
        warnings = []
        assert viz_cli._load_input(None, warnings) == {"seed": 9}
        assert warnings == []
        timer.join()

    def test_input_file_with_bom(self, tmp_path):
        path = tmp_path / "in.json"
        path.write_bytes(b'\xef\xbb\xbf{"emotion": "calm", "seed": 4}')
        output = generate(tmp_path / "out", "--input", str(path), *_SMALL)
        assert output["emotion"] == "calm"

    @pytest.mark.parametrize("source", ["file", "-"])
    def test_empty_explicit_input_is_an_error(self, tmp_path, source):
        if source == "file":
            source = str(tmp_path / "empty.json")
            open(source, "w").close()
        result = run_cli(["generate", "--input", source, "--output-dir", str(tmp_path / "o")])
        assert result.returncode == 1
        assert "empty" in json.loads(result.stdout)["message"]

    @pytest.mark.parametrize("name", ["nope.json", None])
    def test_missing_input_file_is_an_error(self, tmp_path, name):
        source = str(tmp_path / name) if name else ""
        result = run_cli(["generate", "--input", source, "--output-dir", str(tmp_path)])
        assert result.returncode == 1
        assert "--input" in json.loads(result.stdout)["message"]


class TestStdoutIsJson:
    def test_video_progress_goes_to_stderr(self, tmp_path):
        result = run_cli(
            ["generate", "--seed", "2", "--mp4", "--duration", "0.2", "--fps", "5", *_SMALL]
            + ["--output-dir", str(tmp_path)]
        )
        assert result.returncode == 0
        assert json.loads(result.stdout)["results"][0]["format"] == "gif"
        assert "GIF" in result.stderr

    @pytest.mark.parametrize("closed", ["stdout", "stderr"])
    def test_closed_stream(self, tmp_path, capfd, monkeypatch, closed):
        args = ["generate", "--seed", "2", *_SMALL, "--output-dir", str(tmp_path)]
        source = tmp_path / "in.json"
        source.write_text("{}")
        monkeypatch.setattr(sys, closed, None)
        viz_cli.main([*args, "--input", str(source)])
        out = capfd.readouterr().out
        if closed == "stderr":
            assert json.loads(out)["status"] == "ok"
        assert len(list(tmp_path.glob("*.png"))) == 1

    @pytest.mark.skipif(not shutil.which("ffmpeg"), reason="FFmpeg not installed")
    def test_mp4_leaves_the_callers_stdin_alone(self, tmp_path):
        source = tmp_path / "in.json"
        source.write_text("{}")
        args = ["--input", str(source), "--mp4", "--duration", "0.2", "--fps", "5", *_SMALL]
        output = generate(tmp_path / "o", *args, stdin="q\n" * 400)
        assert "mp4_path" in output["results"][0]

    @pytest.mark.parametrize(
        "raw",
        [
            "[1, 2]",
            "5",
            "null",
            '{"seed": "abc"}',
            '{"seed": NaN}',
            '{"vad": [null, 0, 0]}',
            '{"effect": ["plasma"]}',
            '{"overlay": {"effect": ["plasma"]}}',
            '{"transforms": [{"type": "rotate", "degrees": 45}]}',
            '{"transforms": [{"type": "rotate", "angle": "x"}]}',
            '{"transforms": [3]}',
            '{"postfx": [{"type": "scanlines", "spacing": null}]}',
            '{"postfx": 7}',
            '{"mask": [1]}',
            '{"mask": ":radius=1"}',
            '{"mask": "radial:raduis=1"}',
            '{"mask": {"type": "radial", "radius": "big"}}',
        ],
    )
    def test_invalid_input_is_a_json_error(self, tmp_path, raw):
        result = run_cli(["generate", *_SMALL, "--output-dir", str(tmp_path)], raw)
        assert result.returncode == 1
        output = json.loads(result.stdout)
        assert output["status"] == "error"
        assert output["message"]
        assert "Traceback" not in result.stderr

    @pytest.mark.parametrize(
        "payload, warns",
        [
            ({"headline": 123, "title": 5, "body": 7}, False),
            ({"headline": "a", "timestamp": 123}, False),
            ({"headline": "a", "vocabulary": None}, False),
            ({"headline": "\ud800"}, False),
            ({"note": "\ud800"}, False),
            ({"metrics": {"BTC": "1"}}, True),
            ({"headline": ["a"]}, True),
            ({"fps": float("inf"), "duration": float("nan")}, True),
            ({"width": float("inf")}, True),
            ({"palette": [["a", "b", "c"], [1, 2, 3]]}, True),
            ({"palette": [5, [1, 2, 3], [4, 5, 6]]}, True),
            ({"overlay": "wave", "params": 3}, True),
            ({"video": "false", "mp4": "false"}, True),
            ({"headline": "a", "vocabulary": {"particles": [1], "ambient_words": []}}, True),
            ({"transforms": ["kaleidoscope:segments=0"], "postfx": "scanlines:spacing=0"}, False),
            ({"composition": "radial_masked", "mask": "radial:radius=0.4,invert=true"}, False),
        ],
        ids=lambda v: None if isinstance(v, bool) else ",".join(v),
    )
    def test_repairable_input_still_renders(self, tmp_path, payload, warns):
        payload = {"seed": 3, "width": 120, "height": 120, **payload}
        output = generate(tmp_path, stdin=json.dumps(payload))
        assert bool(output.get("warnings")) == warns, output

    @pytest.mark.parametrize(
        "args",
        [
            [],
            ["generate"],
            ["generate", "--output-dir", "x", "--seed", "abc"],
            ["generate", "--output-dir", "x", "--composition", "nope"],
            ["generate", "--output-dir", os.path.join(_ROOT, "viz.py")],
            ["convert", "missing.png", "--output-dir", "x"],
        ],
        ids=["none", "no-output-dir", "seed", "choice", "dir-is-a-file", "no-image"],
    )
    def test_usage_errors_are_json(self, args):
        result = run_cli(args)
        assert result.returncode == 1
        assert json.loads(result.stdout)["status"] == "error"

    @pytest.mark.parametrize("raw, code", [("[1]", 1), ('{"headline": 5, "metrics": [2]}', 0)])
    def test_convert_overlay_types(self, tmp_path, raw, code):
        source = tmp_path / "in.png"
        Image.new("RGB", (300, 300), (200, 80, 40)).save(source)
        result = run_cli(["convert", str(source), "--output-dir", str(tmp_path / "o")], raw)
        assert result.returncode == code
        assert json.loads(result.stdout)["status"] == ("error" if code else "ok")

    def test_convert_names_only_the_fields_it_ignores(self, tmp_path):
        source = tmp_path / "in.png"
        Image.new("RGB", (300, 300), (200, 80, 40)).save(source)
        raw = '{"headline": "x", "headlin": "y", "width": 5}'
        result = run_cli(["convert", str(source), "--output-dir", str(tmp_path / "o")], raw)
        warnings = json.loads(result.stdout)["warnings"]
        assert len(warnings) == 1 and "['headlin', 'width']" in warnings[0]


class TestValidInputNeverCrashes:
    def test_style_presets_only_name_things_that_exist(self):
        for name, preset in STYLE_PRESETS.items():
            overrides = [{"effect": e} for e in preset["effects"]]
            overrides += [{"gradient": g} for g in preset["gradients"]]
            overrides += [{"domain_transforms": t} for t in preset["transforms"]]
            overrides += [{"postfx_chain": p} for p in preset["postfx"]]
            for override in overrides:
                assert viz_cli._validate_overrides(override) == [], name
            assert set(preset["gradients"]) <= set(ASCII_GRADIENTS), name

    @pytest.mark.parametrize("size", [(120, 120), (1080, 120), (120, 1080)])
    def test_every_layout_and_decoration_fits_small_canvases(self, size):
        for option, names in (
            ("layout", viz_cli._VALID_LAYOUTS),
            ("decoration", viz_cli._VALID_DECORATIONS),
        ):
            for name in sorted(names):
                for seed in range(3):
                    pipe = FlexiblePipeline(seed=seed, internal_size=(40, 40), output_size=size)
                    pipe.generate(
                        emotion="joy", seed=seed, overrides={option: name, "effect": "plasma"}
                    )

    @pytest.mark.parametrize(
        "duration, fps, expected", [(0.1, 1, 1), (0.5, 1, 1), (3.0, 15, 45), (0.29, 100, 29)]
    )
    def test_frame_count(self, duration, fps, expected):
        assert frame_count(duration, fps) == expected

    @pytest.mark.parametrize(
        "effect, param",
        [
            ("sdf_shapes", "shape_count"),
            ("noise_field", "octaves"),
            ("noise_field", "scale"),
            ("wave", "wave_count"),
            ("wave", "amplitude"),
            ("ten_print", "cell_size"),
            ("mod_xor", "zoom"),
            ("wireframe_cube", "edge_thickness"),
            ("sand_game", "gravity_speed"),
            ("sand_game", "particle_types"),
            ("slime_dish", "agent_count"),
            ("dyna", "attractor_count"),
            ("donut", "R2"),
        ],
    )
    def test_effect_params_accept_zero_negative_and_fractions(self, effect, param):
        assert effect in EFFECT_REGISTRY
        engine = Engine(internal_size=(24, 24), output_size=(120, 120))
        for value in (0, -1, 0.3, 2.5):
            engine.render_frame(get_effect(effect), params={param: value}, seed=5)

    @pytest.mark.parametrize("param", ["num_hidden", "layer_size"])
    def test_cppn_sizes_accept_zero_and_fractions(self, param):
        pipe = FlexiblePipeline(seed=1, internal_size=(24, 24), output_size=(120, 120))
        for value in (0, 2.5):
            pipe.generate(seed=1, overrides={"effect": "cppn", "params": {param: value}})

    def test_mask_param_lists_match_what_masks_read(self):
        for name, cls in MASK_REGISTRY.items():
            read = re.findall(r'params\.get\("mask_(\w+)"', inspect.getsource(cls))
            assert sorted(read) == sorted(MASK_PARAMS[name])

    def test_documented_mask_string_changes_the_image(self, tmp_path):
        def render(mask):
            args = ["--seed", "3", "--composition", "radial_masked", "--mask", mask, *_SMALL]
            return read_bytes(generate(tmp_path, *args)["results"][0]["path"])

        assert render("radial:center_x=0.5,radius=0.1") != render(
            "radial:center_x=0.5,radius=0.45"
        )

    def test_postfx_and_mask_params_accept_zero_and_fractions(self):
        engine = Engine(internal_size=(24, 24), output_size=(120, 120))
        for value in (0, 0.3, 2.5):
            chain = [
                {"type": "scanlines", "spacing": value},
                {"type": "pixelate", "block_size": value},
            ]
            engine.render_frame(get_effect("plasma"), params={"_postfx_chain": chain})
            engine.render_frame(
                MASK_REGISTRY["noise"](), params={"mask_noise_octaves": value}
            )
