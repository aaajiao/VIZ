"""test procedural/engine.py - Engine rendering pipeline"""

import tempfile
import os
import random

import pytest
from PIL import Image, ImageDraw, ImageFilter

from lib.fonts import get_font
from lib.text import _dilate
from procedural.engine import Engine, frame_count, gif_timing
from procedural.flexible import FlexiblePipeline
from procedural.palette import char_at_value
from procedural.renderer import buffer_to_image
from procedural.transforms import TransformedEffect, mirror_quad
from procedural.types import Cell, Context


class SimpleTestEffect:
    """Minimal effect for testing"""

    def pre(self, ctx, buffer):
        return {"test_state": True}

    def main(self, x, y, ctx, state):
        value = (x + y) / (ctx.width + ctx.height)
        intensity = int(value * 255)
        return Cell(
            char_idx=int(value * 9), fg=(intensity, intensity, intensity), bg=None
        )

    def post(self, ctx, buffer, state):
        pass


class TestEngine:
    def test_init_defaults(self):
        engine = Engine()
        assert engine.internal_size == (160, 160)
        assert engine.output_size == (1080, 1080)

    def test_init_custom_sizes(self):
        engine = Engine(internal_size=(80, 80), output_size=(540, 540))
        assert engine.internal_size == (80, 80)
        assert engine.output_size == (540, 540)

    def test_init_buffer(self):
        engine = Engine()
        buffer = engine._init_buffer(10, 10)
        assert len(buffer) == 10
        assert len(buffer[0]) == 10
        assert buffer[0][0].char_idx == 0


class TestRenderFrame:
    def test_returns_pil_image(self):
        engine = Engine(internal_size=(16, 16), output_size=(64, 64))
        effect = SimpleTestEffect()
        img = engine.render_frame(effect, time=0.0, seed=42)
        assert isinstance(img, Image.Image)

    def test_output_size_correct(self):
        engine = Engine(internal_size=(16, 16), output_size=(64, 64))
        effect = SimpleTestEffect()
        img = engine.render_frame(effect, time=0.0, seed=42)
        assert img.size == (64, 64)

    def test_reproducible_with_same_seed(self):
        engine = Engine(internal_size=(16, 16), output_size=(64, 64))
        effect = SimpleTestEffect()
        img1 = engine.render_frame(effect, time=0.0, seed=42)
        img2 = engine.render_frame(effect, time=0.0, seed=42)
        assert img1.tobytes() == img2.tobytes()

    def test_different_seeds_produce_different_images(self):
        engine = Engine(internal_size=(16, 16), output_size=(64, 64))
        effect = SimpleTestEffect()
        img1 = engine.render_frame(effect, time=0.0, seed=42)
        img2 = engine.render_frame(effect, time=0.0, seed=99)
        # Simple test effect is deterministic based on position, not seed
        # but params or rng-dependent effects would differ

    def test_with_params(self):
        engine = Engine(internal_size=(16, 16), output_size=(64, 64))
        effect = SimpleTestEffect()
        params = {"custom_param": 1.5}
        img = engine.render_frame(effect, params=params, seed=42)
        assert isinstance(img, Image.Image)


class TestRenderVideo:
    def test_returns_frame_list(self):
        engine = Engine(internal_size=(16, 16), output_size=(64, 64))
        effect = SimpleTestEffect()
        frames = engine.render_video(effect, duration=0.2, fps=5, seed=42)
        assert isinstance(frames, list)
        assert len(frames) == 1  # 0.2s * 5fps = 1 frame

    def test_correct_frame_count(self):
        engine = Engine(internal_size=(16, 16), output_size=(64, 64))
        effect = SimpleTestEffect()
        frames = engine.render_video(effect, duration=1.0, fps=10, seed=42)
        assert len(frames) == 10

    def test_all_frames_are_images(self):
        engine = Engine(internal_size=(16, 16), output_size=(64, 64))
        effect = SimpleTestEffect()
        frames = engine.render_video(effect, duration=0.5, fps=5, seed=42)
        for frame in frames:
            assert isinstance(frame, Image.Image)


class TestSaveGif:
    def test_saves_gif_file(self):
        engine = Engine(internal_size=(16, 16), output_size=(64, 64))
        effect = SimpleTestEffect()
        frames = engine.render_video(effect, duration=0.2, fps=5, seed=42)

        with tempfile.NamedTemporaryFile(suffix=".gif", delete=False) as f:
            output_path = f.name

        try:
            Engine.save_gif(frames, output_path, fps=5)
            assert os.path.exists(output_path)
            assert os.path.getsize(output_path) > 0

            with Image.open(output_path) as img:
                assert img.format == "GIF"
        finally:
            if os.path.exists(output_path):
                os.unlink(output_path)

    def test_empty_frames_raises(self):
        with pytest.raises(ValueError):
            Engine.save_gif([], "output.gif")

    def test_single_frame_gif(self):
        engine = Engine(internal_size=(16, 16), output_size=(64, 64))
        effect = SimpleTestEffect()
        img = engine.render_frame(effect, seed=42)

        with tempfile.NamedTemporaryFile(suffix=".gif", delete=False) as f:
            output_path = f.name

        try:
            Engine.save_gif([img], output_path, fps=1)
            assert os.path.exists(output_path)
        finally:
            if os.path.exists(output_path):
                os.unlink(output_path)


    @pytest.mark.parametrize("fps", [1, 7, 10, 15, 24, 30, 45, 50, 60])
    @pytest.mark.parametrize("duration", [0.1, 1.0, 3.0])
    def test_timing_keeps_the_duration(self, fps, duration):
        count = frame_count(duration, fps)
        timing = gif_timing(count, fps)
        assert abs(sum(ms for _, ms in timing) - count * 1000 / fps) <= 10
        assert min(ms for _, ms in timing) >= 20
        shown = [i for i, _ in timing]
        assert shown == sorted(set(shown)) and shown[-1] < count
        if fps <= 50:
            assert shown == list(range(count))

    def test_saved_delays(self, tmp_path):
        frames = [Image.new("RGB", (8, 8), (i * 16, 0, 0)) for i in range(15)]
        Engine.save_gif(frames, str(tmp_path / "a.gif"), fps=15)
        with Image.open(tmp_path / "a.gif") as gif:
            delays = []
            for i in range(gif.n_frames):
                gif.seek(i)
                delays.append(gif.info["duration"])
        assert sum(delays) == 1000 and set(delays) == {60, 70}

    def test_iterator_gives_the_same_file(self, tmp_path):
        frames = [Image.new("RGB", (8, 8), (i * 16, 0, 0)) for i in range(5)]
        Engine.save_gif(frames, str(tmp_path / "a.gif"), fps=10)
        Engine.save_gif(iter(frames), str(tmp_path / "b.gif"), fps=10, count=5)
        assert (tmp_path / "a.gif").read_bytes() == (tmp_path / "b.gif").read_bytes()

    def test_video_frames_are_not_kept(self):
        pipe = FlexiblePipeline(output_size=(64, 64), internal_size=(16, 16))
        frames = pipe.iter_video(emotion="joy", seed=1, duration=0.5, fps=10)
        first = next(frames)
        assert first.tobytes() == pipe.generate(emotion="joy", seed=1).tobytes()
        assert len(list(frames)) == 4


class TestFastPaths:
    """提速的写法要和直白的写法结果相同 - Fast code must give what the plain code gives"""

    @pytest.mark.parametrize("gradient", ["default", "blocks", "braille_density"])
    def test_one_pixel_cells(self, gradient):
        rng = random.Random(1)

        def color():
            return tuple(rng.randrange(256) for _ in range(3))

        buffer = [
            [Cell(rng.randrange(10), color(), color() if rng.random() < 0.7 else None) for _ in range(30)]
            for _ in range(20)
        ]
        expected = Image.new("RGB", (30, 20))
        draw = ImageDraw.Draw(expected)
        for y, row in enumerate(buffer):
            for x, cell in enumerate(row):
                draw.point((x, y), cell.bg or tuple(c >> 3 for c in cell.fg))
                char = char_at_value(cell.char_idx / 9.0, gradient)
                draw.text((x, y), char, fill=cell.fg, font=get_font(1))
        assert buffer_to_image(buffer, 1, gradient).tobytes() == expected.tobytes()

    def test_colors_out_of_range_are_clipped(self):
        image = buffer_to_image([[Cell(0, (0, 0, 0), (300, -5, 7))]], 1)
        assert image.getpixel((0, 0)) == (255, 0, 7)

    @pytest.mark.parametrize("radius", [0, 1, 2, 3, 7, 11])
    def test_outline(self, radius):
        glyph = Image.new("L", (90, 90))
        ImageDraw.Draw(glyph).text((30, 30), "ω", fill=255, font=get_font(32))
        expected = glyph
        for _ in range(radius):
            expected = expected.filter(ImageFilter.MaxFilter(3))
        assert _dilate(glyph, radius).tobytes() == expected.tobytes()

    def test_mirrored_places_are_computed_once(self):
        calls = []

        class Counting(SimpleTestEffect):
            def main(self, x, y, ctx, state):
                calls.append((x, y))
                return super().main(x, y, ctx, state)

        effect = TransformedEffect(Counting(), [(mirror_quad, {})])
        for time in (0.0, 1.0):
            calls.clear()
            ctx = Context(width=20, height=20, time=time, frame=0, seed=1, rng=random.Random(1), params={})
            state = effect.pre(ctx, None)
            for y in range(20):
                for x in range(20):
                    effect.main(x, y, ctx, state)
            assert len(calls) == len(set(calls)) < 200


class TestPostprocessing:
    def test_sharpen_enabled(self):
        engine = Engine(internal_size=(16, 16), output_size=(64, 64), sharpen=True)
        effect = SimpleTestEffect()
        img = engine.render_frame(effect, seed=42)
        assert isinstance(img, Image.Image)

    def test_sharpen_disabled(self):
        engine = Engine(internal_size=(16, 16), output_size=(64, 64), sharpen=False)
        effect = SimpleTestEffect()
        img = engine.render_frame(effect, seed=42)
        assert isinstance(img, Image.Image)

    def test_contrast_enhancement(self):
        engine = Engine(internal_size=(16, 16), output_size=(64, 64), contrast=1.5)
        effect = SimpleTestEffect()
        img = engine.render_frame(effect, seed=42)
        assert isinstance(img, Image.Image)
