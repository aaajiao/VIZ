"""test 看得清的字符 - the background drawn with readable characters (char_size)"""

import random
import statistics

import pytest
from PIL import Image, ImageChops, ImageDraw

from lib.box_chars import GRADIENTS
from lib.fonts import get_font
from procedural.engine import Engine
from procedural.flexible import VAD_ANCHORS, FlexiblePipeline
from procedural.palette import contrast_ratio, raise_contrast
from procedural.renderer import draw_characters, picture_level
from procedural.types import Cell

EMOTIONS = sorted(VAD_ANCHORS)


def grid(level, fg=(255, 255, 255), bg=(0, 0, 0), size=(40, 40)):
    """每格都一样的 buffer - A buffer of equal cells"""
    return [[Cell(level, fg, bg) for _ in range(size[0])] for _ in range(size[1])]


def glyph(char, size):
    """字体画出来的一个半角字符 - One half-width character as the font draws it"""
    image = Image.new("L", (size // 2, size))
    ImageDraw.Draw(image).text((0, 0), char, fill=255, font=get_font(size))
    return image


def scene(seed, char_size=24, size=(540, 540), content=None):
    pipe = FlexiblePipeline(internal_size=(80, 80), output_size=size)
    emotion = EMOTIONS[seed % len(EMOTIONS)]
    engine, args = pipe._build_scene(
        None, emotion, None, seed, None, content, {"char_size": char_size}
    )
    return pipe, engine, args


class TestDrawCharacters:
    @pytest.mark.parametrize("size", [8, 16, 24, 48])
    def test_a_cell_shows_the_real_glyph(self, size):
        image = draw_characters(grid(9), (size * 5, size * 5), size, "classic").convert("L")
        cell = image.crop((size, size, size + size // 2, size * 2))
        assert cell.tobytes() == glyph("@", size).tobytes()

    @pytest.mark.parametrize("gradient", sorted(GRADIENTS))
    def test_dense_cells_are_never_a_solid_block(self, gradient):
        image = draw_characters(grid(9), (96, 96), 24, gradient).convert("L")
        assert image.getextrema()[0] < 128 < image.getextrema()[1]

    @pytest.mark.parametrize("gradient", ["default", "blocks", "stars_density", "alpha_lower"])
    def test_cells_with_ink_are_never_blank(self, gradient):
        image = draw_characters(grid(1), (96, 96), 24, gradient)
        for x in range(0, 96, 24):
            assert image.crop((x, 24, x + 24, 48)).getbbox()
        assert draw_characters(grid(0), (96, 96), 24, gradient).getbbox() is None

    def test_full_width_glyphs_are_whole(self):
        # 格子随最宽的字形变成正方形 - Cells become square for the widest glyph
        star = Image.new("L", (32, 32))
        char = GRADIENTS["stars_density"][-2]
        ImageDraw.Draw(star).text((0, 0), char, fill=255, font=get_font(32))
        image = draw_characters(grid(9), (96, 96), 32, "stars_density").convert("L")
        assert image.crop((32, 32, 64, 64)).tobytes() == star.tobytes()

    @pytest.mark.parametrize("size", [(100, 60), (61, 97), (120, 213)])
    @pytest.mark.parametrize("char_size", [9, 24, 50])
    def test_any_canvas_is_filled(self, size, char_size):
        image = draw_characters(grid(5, bg=(40, 0, 0)), size, char_size, "digits")
        assert image.size == size
        assert min(image.getchannel("R").tobytes()) >= 40

    def test_scene_keeps_its_place(self):
        buffer = grid(0)
        for row in buffer:
            row[:20] = [Cell(9, (255, 255, 255), (0, 0, 0)) for _ in range(20)]
        image = draw_characters(buffer, (240, 240), 24)
        assert image.crop((120, 0, 240, 240)).getbbox() is None
        assert image.crop((96, 0, 120, 240)).getbbox()

    def test_color_of_blank_cells_does_not_leak_in(self):
        # 一格字符盖住几格 buffer，空白格的红色看不见，不能把绿色染黄
        # One character covers several cells; the red of the blank ones is invisible
        buffer = grid(0, fg=(255, 0, 0))
        for row in buffer:
            row[::2] = [Cell(9, (0, 255, 0), (0, 0, 0)) for _ in row[::2]]
        red, green, _ = draw_characters(buffer, (240, 240), 24).split()
        assert max(red.tobytes()) < 30 and max(green.tobytes()) > 250

    def test_covered_cells_have_no_characters(self):
        image = draw_characters(grid(9), (240, 240), 24, covered=[(50, 50, 100, 70), (-9, 230, 999, 999)])
        assert image.crop((48, 48, 108, 72)).getbbox() is None
        assert image.crop((0, 216, 240, 240)).getbbox() is None
        assert image.crop((36, 48, 48, 72)).getbbox()
        assert image.crop((108, 48, 120, 72)).getbbox()


class TestContrast:
    def test_every_character_stands_out(self):
        rng = random.Random(1)
        for _ in range(500):
            against = tuple(rng.randrange(62) for _ in range(3))
            color = tuple(rng.randrange(rng.choice((8, 60, 256))) for _ in range(3))
            assert contrast_ratio(raise_contrast(color, against, 1.0), against) >= 2 - 1e-6

    def test_order_of_brightness_survives(self):
        ramp = [raise_contrast((v, v // 2, 0), (4, 4, 4), 1.0) for v in range(20, 200, 10)]
        light = [contrast_ratio(color, (0, 0, 0)) for color in ramp]
        assert light == sorted(light) and len(set(ramp)) == len(ramp)

    def test_dark_color_keeps_its_hue(self):
        r, g, b = raise_contrast((20, 2, 2), (0, 0, 0), 1.0)
        assert r > 3 * max(g, b)
        # 已经够亮的颜色不掺白 - A color that is already clear gets no white
        assert raise_contrast((0, 255, 0), (0, 0, 0), 1.0) == (0, 255, 0)

    def test_dark_scene_is_readable(self):
        image = draw_characters(grid(9, fg=(3, 5, 9), bg=(6, 6, 6)), (96, 96), 24)
        brightest = max(contrast_ratio(color, (6, 6, 6)) for _, color in image.getcolors())
        assert brightest >= 2


    @pytest.mark.parametrize("brightness", [0.3, 1.0, 2.0])
    def test_brightness_moves_everything_and_keeps_characters_clear(self, brightness):
        buffer = grid(9, (60, 50, 40), (30, 40, 50))
        image = draw_characters(buffer, (96, 96), 24, "classic", brightness=brightness)
        colors = [color for _, color in image.getcolors(9999)]
        back = tuple(int(c * brightness) for c in (30, 40, 50))
        assert min(colors, key=sum) == back
        assert contrast_ratio(max(colors, key=sum), back) >= 2

    def test_later_contrast_loss_is_made_up_for(self):
        def ratio(loss):
            image = draw_characters(grid(9, (9, 9, 9)), (96, 96), 24, "classic", contrast_loss=loss)
            return contrast_ratio(max(c for _, c in image.getcolors(9999)), (0, 0, 0))

        assert ratio(0.7) > ratio(1.0) + 0.3


class TestScene:
    def test_quiet_pictures_are_dim_but_visible(self):
        def backgrounds(emotion):
            for seed in range(8):
                pipe = FlexiblePipeline(output_size=(270, 270), internal_size=(40, 40))
                engine, args = pipe._build_scene(
                    None, emotion, None, seed, None, None, {"char_size": 48}
                )
                yield picture_level(engine.render_frame(**{**args, "sprites": []}))

        lively = min(statistics.mean(backgrounds(emotion)) for emotion in ("euphoria", "panic"))
        for emotion in ("calm", "sadness", "despair", "apathy"):
            found = list(backgrounds(emotion))
            assert min(found) > 0.08, (emotion, found)
            assert statistics.mean(found) < lively, emotion

    def test_brightness_floor_applies(self):
        # 情绪再暗，字符画面也不低于下限；情绪亮时更亮
        # However dim the emotion, characters keep to the floor, and a bright one is brighter
        def level(brightness, floor):
            _, engine, args = scene(3)
            params = {**args["params"], "brightness": brightness, "_brightness_floor": floor}
            return picture_level(engine.render_frame(**{**args, "params": params, "sprites": []}))

        assert level(0.0, 0.05) < level(0.0, 0.12) < level(1.0, 0.12)

    @pytest.mark.parametrize("seed", range(12))
    def test_boxes_match_what_sprites_draw(self, seed):
        content = {"headline": "BTC BREAKS $100K 市场大涨", "metrics": ["ETH +4%"]}
        _, engine, args = scene(seed, content=content)
        for time in (0.0, 1.7):
            for sprite in args["sprites"]:
                # 画在两种底色上比较，黑色的描边也算 - On two colors, so dark outlines count too
                sprite.glow_color = None  # 光晕不算 - The glow does not count
                diff = None
                for color in ((0, 0, 0), (255, 255, 255)):
                    plain = Image.new("RGB", engine.output_size, color)
                    image = plain.copy()
                    sprite.render(image, time)
                    changed = ImageChops.difference(image, plain).convert("L")
                    diff = ImageChops.lighter(diff, changed) if diff else changed
                left, top, right, bottom = sprite.box(engine.output_size, time)
                w, h = engine.output_size
                assert diff.getbbox() == (max(0, left), max(0, top), min(w, right), min(h, bottom))

    def test_invisible_sprite_has_no_box(self):
        _, engine, args = scene(3)
        for sprite in args["sprites"]:
            sprite.visible = False
            assert sprite.box(engine.output_size) is None

    def test_blank_effect_shows_the_texture(self):
        class Blank:
            def pre(self, ctx, buffer):
                return {}

            def main(self, x, y, ctx, state):
                return Cell(0, (0, 0, 0), None)

            def post(self, ctx, buffer, state):
                pass

        def render(char_size):
            engine = Engine((40, 40), (240, 240), char_size=char_size, sharpen=False, contrast=1.0)
            return engine.render_frame(Blank(), seed=5)

        # 字符有笔画，一格里不止一种颜色 - A glyph has strokes, so a cell holds more than one color
        image = render(24)
        cells = [
            image.crop((x, y, x + 12, y + 24)).getcolors() for x in range(0, 240, 12) for y in range(0, 240, 24)
        ]
        assert sum(len(colors) > 1 for colors in cells) > len(cells) / 2

    def test_characters_are_not_blurred(self):
        _, engine, args = scene(4)
        images = []
        for mode in ("blur", "none"):
            args["params"]["_postprocess_spec"] = {"filter_mode": mode, "contrast": 1.0}
            images.append(engine.render_frame(**args).tobytes())
        assert images[0] == images[1]

    def test_preview_has_the_same_characters(self):
        assert scene(1, 48, (1080, 1080))[1].char_size == 48
        assert scene(1, 48, (540, 960))[1].char_size == 24

    def test_too_small_is_raised_and_reported(self):
        pipe, engine, _ = scene(1, 24, (270, 270))
        assert engine.char_size == 8
        assert "raised to 32" in pipe.warnings[0]
        pipe, engine, _ = scene(1, 32, (270, 270))
        assert engine.char_size == 8 and pipe.warnings == []

    def test_only_the_background_changes(self):
        def sprites(**overrides):
            pipe = FlexiblePipeline(output_size=(540, 540))
            _, args = pipe._build_scene(None, "joy", None, 9, "T", None, overrides or None)
            return args["sprites"], args["params"]

        assert sprites() == sprites(char_size=24)

    def test_first_gif_frame_is_the_png(self):
        pipe = FlexiblePipeline(internal_size=(40, 40), output_size=(270, 270))
        args = {"emotion": "joy", "seed": 8, "overrides": {"char_size": 40}}
        frames = pipe.generate_video(duration=0.2, fps=10, **args)
        assert frames[0].tobytes() == pipe.generate(**args).tobytes()
        assert frames[1].tobytes() != frames[0].tobytes()
