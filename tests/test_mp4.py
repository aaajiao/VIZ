"""test procedural/engine.py - MP4 output via FFmpeg subprocess"""

import json
import os
import shutil
import subprocess
import sys
import tempfile

import pytest
from PIL import Image, ImageChops, ImageStat

from procedural.engine import Engine, Mp4Writer
from procedural.types import Cell


class SimpleTestEffect:
    """Minimal effect for testing"""

    def pre(self, ctx, buffer):
        return {}

    def main(self, x, y, ctx, state):
        value = (x + y) / (ctx.width + ctx.height)
        intensity = int(value * 255)
        return Cell(
            char_idx=int(value * 9), fg=(intensity, intensity, intensity), bg=None
        )

    def post(self, ctx, buffer, state):
        pass


FFMPEG_AVAILABLE = shutil.which("ffmpeg") is not None


class TestSaveMp4:
    def test_returns_false_on_empty_frames(self):
        result = Engine.save_mp4([], "output.mp4")
        assert result is False

    @pytest.mark.skipif(not FFMPEG_AVAILABLE, reason="FFmpeg not installed")
    def test_saves_mp4_file(self):
        engine = Engine(internal_size=(16, 16), output_size=(64, 64))
        effect = SimpleTestEffect()
        frames = engine.render_video(effect, duration=0.3, fps=10, seed=42)

        with tempfile.NamedTemporaryFile(suffix=".mp4", delete=False) as f:
            output_path = f.name

        try:
            result = Engine.save_mp4(frames, output_path, fps=10)
            assert result is True
            assert os.path.exists(output_path)
            assert os.path.getsize(output_path) > 0
        finally:
            if os.path.exists(output_path):
                os.unlink(output_path)

    @pytest.mark.skipif(FFMPEG_AVAILABLE, reason="FFmpeg is installed")
    def test_returns_false_without_ffmpeg(self):
        img = Image.new("RGB", (64, 64), (0, 0, 0))
        frames = [img, img, img]

        with tempfile.NamedTemporaryFile(suffix=".mp4", delete=False) as f:
            output_path = f.name

        try:
            result = Engine.save_mp4(frames, output_path)
            assert result is False
        finally:
            if os.path.exists(output_path):
                os.unlink(output_path)


needs_ffmpeg = pytest.mark.skipif(not FFMPEG_AVAILABLE, reason="FFmpeg not installed")


def colorful_frames(count, size=(64, 48)):
    """每帧颜色都不同，且远超 256 色 - Every frame differs and has far more than 256 colors"""
    ramp = Image.merge(
        "RGB",
        (
            Image.linear_gradient("L").resize(size),
            Image.linear_gradient("L").rotate(90).resize(size),
            Image.new("L", size),
        ),
    )
    frames = []
    for i in range(count):
        frame = ramp.copy()
        frame.paste((255, 255, 255), (i % size[0], 0, i % size[0] + 1, size[1]))
        frames.append(frame)
    return frames


def decode(path, size):
    """用 FFmpeg 解出全部帧 - Decode every frame with FFmpeg"""
    raw = subprocess.run(
        ["ffmpeg", "-v", "error", "-i", str(path), "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
        stdin=subprocess.DEVNULL, capture_output=True, check=True,
    ).stdout
    step = size[0] * size[1] * 3
    assert len(raw) % step == 0
    return [Image.frombytes("RGB", size, raw[i : i + step]) for i in range(0, len(raw), step)]


@needs_ffmpeg
class TestMp4Writer:
    @pytest.mark.parametrize("fps", [15, 24, 60])
    def test_keeps_every_frame(self, tmp_path, fps):
        path = tmp_path / "a.mp4"
        assert Engine.save_mp4(iter(colorful_frames(30)), str(path), fps=fps)
        assert len(decode(path, (64, 48))) == 30

    def test_colors_do_not_pass_through_a_gif(self, tmp_path):
        frames = colorful_frames(3, (320, 240))
        assert Engine.save_mp4(frames, str(tmp_path / "a.mp4"))
        decoded = decode(tmp_path / "a.mp4", (320, 240))[0]
        assert len(decoded.getcolors(100000)) > 1000
        difference = ImageStat.Stat(ImageChops.difference(decoded, frames[0]))
        assert max(difference.mean) < 4

    def test_odd_sizes(self, tmp_path):
        assert Engine.save_mp4(colorful_frames(3, (65, 49)), str(tmp_path / "a.mp4"))
        assert len(decode(tmp_path / "a.mp4", (64, 48))) == 3

    def test_feeds_a_gif_at_the_same_time(self, tmp_path):
        with Mp4Writer(str(tmp_path / "a.mp4"), fps=60) as mp4:
            frames = mp4.tee(iter(colorful_frames(30)))
            Engine.save_gif(frames, str(tmp_path / "a.gif"), fps=60, count=30)
        assert mp4.error is None
        assert len(decode(tmp_path / "a.mp4", (64, 48))) == 30
        with Image.open(tmp_path / "a.gif") as gif:
            assert gif.n_frames == 25

    def test_interrupted_render_leaves_no_file(self, tmp_path):
        def frames():
            yield from colorful_frames(5)
            raise RuntimeError("render failed")

        with pytest.raises(RuntimeError, match="render failed"):
            Engine.save_mp4(frames(), str(tmp_path / "a.mp4"))
        assert list(tmp_path.iterdir()) == []

    def test_ffmpeg_error_is_reported(self, tmp_path):
        with Mp4Writer(str(tmp_path / "missing" / "a.mp4")) as mp4:
            for frame in colorful_frames(40, (640, 480)):
                mp4.write(frame)
        assert mp4.error.startswith("FFmpeg failed: ")
        assert "No such file" in mp4.error


class TestMp4Failure:
    @pytest.mark.skipif(sys.platform == "win32", reason="needs a shell script")
    @pytest.mark.parametrize("script", ["exit 0", "cat > /dev/null", "echo broken >&2; exit 3"])
    @pytest.mark.parametrize("size", [(16, 16), (320, 320)])
    @pytest.mark.parametrize("count", [1, 5])
    def test_an_encoder_that_writes_nothing_is_an_error(self, tmp_path, monkeypatch, script, size, count):
        ffmpeg = tmp_path / "ffmpeg"
        ffmpeg.write_text(f"#!/bin/sh\n{script}\n")
        ffmpeg.chmod(0o755)
        monkeypatch.setenv("FFMPEG_BIN", str(ffmpeg))
        with Mp4Writer(str(tmp_path / "a.mp4")) as mp4:
            for frame in colorful_frames(count, size):
                mp4.write(frame)
        assert mp4.error.startswith("FFmpeg failed: ")
        if "broken" in script:
            assert "broken" in mp4.error
        assert not (tmp_path / "a.mp4").exists()

    @pytest.mark.parametrize("binary", ["missing", "not_executable"])
    def test_cli_warns_and_keeps_the_gif(self, tmp_path, monkeypatch, binary):
        (tmp_path / "not_executable").write_text("")
        monkeypatch.setenv("FFMPEG_BIN", str(tmp_path / binary))
        result = subprocess.run(
            [sys.executable, "viz.py", "generate", "--emotion", "joy", "--mp4", "--seed", "1",
             "--duration", "0.2", "--fps", "10", "--width", "120", "--height", "120",
             "--output-dir", str(tmp_path / "out")],
            stdin=subprocess.DEVNULL, capture_output=True, text=True,
        )
        assert result.returncode == 0
        output = json.loads(result.stdout)
        assert os.path.exists(output["results"][0]["path"])
        assert "mp4_path" not in output["results"][0]
        assert any("no MP4 for seed 1: FFmpeg could not be started" in w for w in output["warnings"])
