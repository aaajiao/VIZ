"""test what ends up in the picture: readable text, whole faces, visible backgrounds, live effects"""

import colorsys
import random
import statistics

import pytest
from PIL import Image, ImageDraw, ImageStat

from lib.ascii_convert import add_market_overlay, image_to_ascii_art
from lib.box_chars import GRADIENTS
from lib.content import make_content
from lib.fonts import get_font
from lib.text import draw_text, fit_text, keep_inside, text_box
from procedural.effects import get_effect
from procedural.engine import Engine
from procedural.flexible import FlexiblePipeline
from procedural.flexible.color_space import ContinuousColorSpace, palette_from_colors
from procedural.flexible.emotion import VAD_ANCHORS
from procedural.layers import KaomojiSprite, TextSprite
from procedural.layouts import force_directed_layout
from procedural.palette import contrast_ratio, ensure_contrast, value_to_color
from procedural.renderer import lift_levels, picture_level
from procedural.types import Cell, Context

EMOTIONS = sorted(VAD_ANCHORS)
LAYOUTS = ["random_scatter", "grid_jitter", "spiral", "force_directed", "preset"]
LONG_LATIN = (
    "Global markets rally as central banks signal coordinated easing and investors "
    "rotate into risk assets worldwide again today"
)[:120]
LONG_CJK = ("威尼斯双年展开幕，全球市场在央行放水的预期下继续上涨。" * 5)[:120]
CONTENT = {
    "headline": "BTC BREAKS $100K",
    "metrics": ["BTC: $95,000", "ETH: $3,200", "情绪 +0.8", "Vol 1.2B"],
    "timestamp": "2026-12-24 10:00",
}


def sprites(emotion="joy", seed=1, size=(1080, 1080), content=None, title=None, **overrides):
    pipe = FlexiblePipeline(seed=seed, output_size=size, internal_size=(40, 40))
    return pipe._build_scene(None, emotion, None, seed, title, content, overrides)[1]["sprites"]


def ink_box(sprite, size):
    """文字在画布上占的范围 - Box of a text sprite on the canvas"""
    left, top, right, bottom = text_box(sprite.text, sprite.font_size)
    x, y = keep_inside(sprite.x, sprite.y, (left, top, right, bottom), *size, sprite.margin)
    return x + left, y + top, x + right, y + bottom


def ink(sprite, size, time=0.0):
    """画在空白画布上，返回有墨迹的范围 - Box of what the sprite draws on an empty canvas"""
    image = Image.new("RGB", size)
    sprite.glow_color = None
    sprite.render(image, time=time)
    return image.getbbox()


def context(size=(160, 160), time=0.0, frame=0, seed=7, **params):
    return Context(
        width=size[0], height=size[1], time=time, frame=frame, seed=seed,
        rng=random.Random(seed), params=params,
    )


def levels(effect, ctx):
    """整个画面的 char_idx - char_idx of every cell, row by row"""
    state = effect.pre(ctx, None)
    return [
        [effect.main(x, y, ctx, state).char_idx for x in range(ctx.width)]
        for y in range(ctx.height)
    ]


def lit(grid):
    cells = [c for row in grid for c in row]
    return sum(c > 0 for c in cells) / len(cells)


class TestText:
    @pytest.mark.parametrize("pair", ["你好", "€¥", "─│", "↑↓", "é₿"])
    def test_glyphs_are_not_all_the_same_box(self, pair):
        pictures = []
        for ch in pair:
            image = Image.new("L", (64, 64))
            draw_text(image, 32, 32, ch, 32, 255)
            pictures.append(image.tobytes())
        assert pictures[0] != pictures[1]

    def test_size_follows_the_role(self):
        texts = {s.text: s.font_size for s in sprites(content=CONTENT) if isinstance(s, TextSprite)}
        assert texts["BTC BREAKS $100K"] > texts["BTC: $95,000"] > texts["2026-12-24 10:00"]
        assert texts["BTC BREAKS $100K"] >= 48

    @pytest.mark.parametrize("text", [LONG_LATIN, LONG_CJK, "x" * 120])
    @pytest.mark.parametrize("width", [100, 460, 1000])
    def test_fit_text_keeps_every_character(self, text, width):
        fitted, size = fit_text(text, 60, width)
        font = get_font(size)
        assert all(font.getlength(line) <= width for line in fitted.split("\n"))
        assert "".join(fitted.split()) == "".join(text.split())
        if width == 1000:
            assert fitted.count("\n") <= 2

    def test_punctuation_never_starts_a_line(self):
        for width in range(300, 700, 20):
            fitted, _ = fit_text(LONG_CJK, 40, width, max_lines=20)
            assert not any(line[0] in "，。" for line in fitted.split("\n"))

    @pytest.mark.parametrize("size", [(1080, 1080), (540, 540), (160, 160), (1080, 1920), (1920, 1080)])
    @pytest.mark.parametrize("headline", [LONG_LATIN, LONG_CJK])
    def test_content_stays_on_the_canvas_and_apart(self, size, headline):
        for seed in range(8):
            content = {**CONTENT, "headline": headline}
            boxes = []
            for sprite in sprites(seed=seed, size=size, content=content, title="VIZ")[-7:]:
                sprite.animations = []
                box = ink(sprite, size)
                assert box[0] > 0 and box[1] > 0 and box[2] < size[0] and box[3] < size[1]
                boxes.append(box)
            if size[0] < 540:
                continue  # 这么多字放不下 - Too much text for the canvas
            for i, a in enumerate(boxes):
                for b in boxes[i + 1 :]:
                    assert a[2] <= b[0] or b[2] <= a[0] or a[3] <= b[1] or b[3] <= a[1]

    def test_too_much_content_shrinks_and_then_warns(self):
        pipe = FlexiblePipeline(output_size=(1080, 1080))
        content = {**CONTENT, "headline": LONG_LATIN, "metrics": ["x" * 55] * 4}
        for seed in range(12):
            pipe._build_scene(None, "joy", None, seed, LONG_LATIN[:80], content, None)
            assert pipe.warnings == []
        pipe = FlexiblePipeline(output_size=(120, 120))
        pipe._build_scene(None, "joy", None, 1, LONG_LATIN[:80], content, None)
        assert any("overlaps other text" in w for w in pipe.warnings)

    @pytest.mark.parametrize("side", [1080, 540])
    def test_content_is_readable(self, side):
        """在成品图上量文字和描边的对比度 - Measured in the finished picture, after every filter"""
        size = (side, side)
        for i, emotion in enumerate(EMOTIONS):
            pipe = FlexiblePipeline(output_size=size, internal_size=(40, 40))
            engine, args = pipe._build_scene(None, emotion, None, i, "VIZ", CONTENT, None)
            args["params"]["_postprocess_spec"].update(filter_mode="blur", blur_radius=2.0, contrast=0.7)
            image = engine.render_frame(**args)
            for sprite in args["sprites"][-7:]:
                assert contrast_ratio(sprite.color, sprite.outline_color) >= 4.5, (emotion, sprite.text)
                box = [int(edge) for edge in ink_box(sprite, size)]
                colors = [c for _, c in image.crop(box).getcolors(1 << 24)]
                for wanted in (sprite.color, sprite.outline_color):
                    nearest = min(max(abs(a - b) for a, b in zip(c, wanted)) for c in colors)
                    assert nearest <= 24, (emotion, sprite.text)

    @pytest.mark.parametrize("break_", ["\n", "\r\n", "\r", "\t", "\x1c", "\x85", "\u2028"])
    def test_line_breaks_become_spaces(self, break_):
        text = f"LINE{break_}TWO"
        cleaned = make_content(
            {
                "headline": text, "title": text, "metrics": [text], "timestamp": text,
                "vocabulary": {"decoration_chars": [break_], "ambient_words": {"positive": [text]}},
            }
        )
        assert cleaned["_warnings"] == []
        for value in (cleaned["headline"], cleaned["title"], *cleaned["metrics"], cleaned["timestamp"]):
            assert value == "LINE TWO"
        # 直接用管线的调用方也不会出错 - Direct callers of the pipeline are safe too
        assert fit_text(text, 40, 1000) == ("LINE TWO", 40)
        add_market_overlay(Image.new("RGB", (400, 200)), {"headline": text, "metrics": [text]})

    def test_ensure_contrast_keeps_a_color_that_is_already_clear(self):
        assert ensure_contrast((255, 200, 0), (10, 10, 10), 4.5) == (255, 200, 0)
        assert contrast_ratio(ensure_contrast((0, 0, 255), (0, 0, 40), 4.5), (0, 0, 40)) >= 4.5


class TestFaces:
    @pytest.mark.parametrize("layout", LAYOUTS)
    @pytest.mark.parametrize("size", [(1080, 1080), (270, 270), (540, 960)])
    def test_whole_face_is_visible(self, layout, size):
        for seed in range(6):
            faces = [
                s for s in sprites(EMOTIONS[seed * 5], seed, size, layout=layout)
                if isinstance(s, KaomojiSprite)
            ]
            assert faces
            for face in faces:
                for time in (0.0, 0.7):
                    box = ink(face, size, time)
                    assert box[0] > 0 and box[1] > 0 and box[2] < size[0] and box[3] < size[1]

    def test_faces_do_not_cover_the_central_one(self):
        checked = 0
        # 后几个的中心脸很宽，左右放不下小脸 - The last ones have a wide face with no room beside it
        wide = [("volatile", 32), ("contempt", 42), ("euphoria", 46), ("bull", 74)]
        spiral = [("calm", seed) for seed in range(30)]
        for emotion, seed in spiral + wide:
            layout = {"layout": "spiral"} if emotion == "calm" else {}
            faces = [s for s in sprites(emotion, seed, **layout) if isinstance(s, KaomojiSprite)]
            if (faces[-1].x, faces[-1].y) != (540, 540):
                continue  # 没有中心脸 - No central face
            checked += 1
            *others, center = [ink(face, (1080, 1080)) for face in faces]
            for box in others:
                assert (
                    box[2] <= center[0] or center[2] <= box[0]
                    or box[3] <= center[1] or center[3] <= box[1]
                )
        assert checked > len(wide)

    def test_position_is_the_centre(self):
        box = ink(KaomojiSprite("joy", x=300, y=200, scale=4, art="(^_^)"), (600, 400))
        assert abs((box[0] + box[2]) / 2 - 300) < 6
        assert abs((box[1] + box[3]) / 2 - 200) < 20

    def test_breathing_is_smooth(self):
        face = KaomojiSprite("joy", scale=5, art="(^_^)")
        face.animations = [{"type": "breathing", "amp": 0.1, "speed": 2.0}]
        sizes = [round(face.layout((1080, 1080), i / 15)[1]) for i in range(45)]
        assert len(set(sizes)) >= 8
        assert max(abs(a - b) for a, b in zip(sizes, sizes[1:])) <= 2

    def test_color_cycle_starts_from_the_sprite_color(self):
        face = KaomojiSprite("joy", color=(40, 90, 250))
        face.animations = [{"type": "color_cycle", "speed": 0.5}]
        start = face.apply_animations(0.0)["color"]
        assert max(abs(a - b) for a, b in zip(start, (40, 90, 250))) <= 1
        assert face.apply_animations(0.5)["color"] != start

    def test_preview_has_the_same_layout(self):
        for seed in range(40):
            big = sprites(seed=seed, size=(1080, 1080), content=CONTENT)
            small = sprites(seed=seed, size=(540, 540), content=CONTENT)
            assert len(big) == len(small)
            for a, b in zip(big, small):
                assert abs(a.x - 2 * b.x) <= 8 and abs(a.y - 2 * b.y) <= 8
                if isinstance(a, KaomojiSprite):
                    assert a.scale == pytest.approx(2 * b.scale)
                else:
                    assert abs(a.font_size - 2 * b.font_size) <= 2

    def test_overrides_leave_the_other_sprites_alone(self):
        def rest(seed, **overrides):
            particles = [
                (s.text, s.x, s.y) for s in sprites(seed=seed, **overrides)
                if isinstance(s, TextSprite) and s.outline_color is None
            ]
            faces = [(s.mood, s.art) for s in sprites(seed=seed, **overrides) if isinstance(s, KaomojiSprite)]
            return particles[-10:], faces[0]

        for seed in range(20):
            plain = rest(seed)
            assert rest(seed, decoration="none") == plain
            assert rest(seed, layout="spiral") == plain

    def test_force_directed_leaves_the_edges(self):
        for seed in range(40):
            rng = random.Random(seed)
            for x, y in force_directed_layout(1080, 1920, rng.randint(2, 12), rng, iterations=30):
                assert 54 < x < 1026 and 96 < y < 1824


class TestColor:
    def test_warm_end_stays_warm(self):
        space = ContinuousColorSpace()
        hues = [space.warmth_to_hue(0.8 + i / 100) for i in range(21)]
        assert all(hue <= 0.06 or hue >= 0.91 for hue in hues)

    def test_hue_has_no_jumps(self):
        space = ContinuousColorSpace()
        hues = [space.warmth_to_hue(i / 200) for i in range(201)]
        for a, b in zip(hues, hues[1:]):
            assert min(abs(a - b), 1 - abs(a - b)) < 0.02

    def test_custom_palette_reaches_faces_and_text(self):
        palette = [(0, 0, 40), (0, 80, 255), (200, 230, 255)]
        for sprite in sprites("joy", 9, content=CONTENT, palette=palette):
            hue, saturation, _ = colorsys.rgb_to_hsv(*(c / 255 for c in sprite.color))
            assert saturation < 0.05 or 0.5 < hue < 0.72, sprite.color

    @pytest.mark.parametrize("colors", [[(0, 0, 0)], [(255, 255, 255)], [(7, 7, 7), (90, 90, 90)]])
    def test_palette_without_color(self, colors):
        assert palette_from_colors(colors).keys() == ContinuousColorSpace().generate_palette().keys()

    @pytest.mark.parametrize("scheme", ["heat", "rainbow", "cool", "matrix", "plasma", "ocean", "fire"])
    def test_schemes_are_continuous(self, scheme):
        ramp = [value_to_color(i / 1000, scheme) for i in range(1001)]
        assert max(abs(a - b) for p, q in zip(ramp, ramp[1:]) for a, b in zip(p, q)) <= 4

    def test_gradients_run_from_sparse_to_dense(self):
        def coverage(ch):
            image = Image.new("L", (64, 64))
            ImageDraw.Draw(image).text((16, 16), ch, font=get_font(32), fill=255)
            return ImageStat.Stat(image).sum[0] / 255 / (32 * 16)

        for name, gradient in GRADIENTS.items():
            amounts = [coverage(ch) for ch in gradient]
            assert all(b >= a - 0.015 for a, b in zip(amounts, amounts[1:])), (
                name, "".join(sorted(gradient, key=coverage)),
            )


class TestBackground:
    def test_flat_dark_picture_becomes_visible(self):
        image = Image.new("RGB", (40, 40), (4, 4, 6))
        image.paste((8, 6, 9), (0, 0, 20, 40))
        lifted = ImageStat.Stat(lift_levels(image).convert("L"))
        assert lifted.stddev[0] > 4 * ImageStat.Stat(image.convert("L")).stddev[0]
        assert lifted.mean[0] < 40  # 仍然是暗的 - Still dark

    def test_blue_picture_is_not_washed_out(self):
        # 蓝色几乎不影响亮度，但看得很清楚 - Blue hardly adds brightness, yet it is easy to see
        image = Image.new("RGB", (40, 40), (0, 0, 50))
        image.paste((0, 0, 110), (0, 0, 20, 40))
        assert lift_levels(image) is image

    def test_flat_color_does_not_turn_loud(self):
        # 单色画面只拉开图案，整体不变亮 - The pattern is stretched, the color stays as dark as it was
        image = Image.new("RGB", (40, 40), (40, 5, 14))
        image.paste((42, 6, 15), (0, 0, 20, 40))
        before, after = ImageStat.Stat(image), ImageStat.Stat(lift_levels(image))
        assert after.stddev[0] > 4 * before.stddev[0]
        assert all(b < a + 10 for a, b in zip(before.mean, after.mean))

    def test_other_pictures_are_left_alone(self):
        clear = Image.linear_gradient("L").convert("RGB")
        flat = Image.new("RGB", (40, 40), (30, 30, 30))
        assert lift_levels(clear) is clear
        assert lift_levels(flat) is flat

    def test_default_pictures_are_not_black(self):
        flat = []
        for i, emotion in enumerate(EMOTIONS):
            pipe = FlexiblePipeline(output_size=(270, 270), internal_size=(60, 60))
            engine, args = pipe._build_scene(None, emotion, None, i, None, None, None)
            image = engine.render_frame(**{**args, "sprites": []}).convert("L")
            if ImageStat.Stat(image).stddev[0] < 6:
                flat.append(emotion)
        assert len(flat) <= 2, flat

    def test_level_counts_deep_blue_and_small_bright_shapes(self):
        black, blue = Image.new("RGB", (40, 40)), Image.new("RGB", (40, 40), (0, 0, 70))
        shape = Image.new("RGB", (40, 40))
        shape.paste((200, 200, 200), (0, 0, 10, 10))
        assert picture_level(black) == 0
        assert picture_level(blue) == pytest.approx(70 / 255)
        assert picture_level(shape) > 0.14 > ImageStat.Stat(shape.convert("L")).mean[0] / 255

    @pytest.mark.parametrize("scene, adjust, expected", [
        (200, 1.0, 60),  # 场景够亮，照常压暗 - A bright scene is dimmed as before
        (60, 1.0, 36),  # 压到下限为止 - Dimmed down to the floor
        (60, 0.8, 36),  # brightness_adjust 压暗的部分已经补上 - brightness_adjust is made up for
        (20, 1.0, 36),  # 场景本身太暗，提亮 - A scene darker than the floor is brightened
        (5, 1.0, 15),  # 最多三倍 - Three times at most
    ])
    def test_dimming_stops_at_the_floor(self, scene, adjust, expected):
        class Flat:
            def pre(self, ctx, buffer):
                return {}

            def main(self, x, y, ctx, state):
                return Cell(9, (scene,) * 3, (scene,) * 3)

            def post(self, ctx, buffer, state):
                pass

        engine = Engine((20, 20), (20, 20), sharpen=False, contrast=1.0)
        params = {
            "brightness": 0.3,
            "_brightness_floor": 36 / 255,
            "_postprocess_spec": {"filter_mode": "none", "contrast": 1.0, "brightness_adjust": adjust},
        }
        # 这个 seed 的亮度抖动是 0 - The brightness jitter of this seed is 0
        pixel = engine.render_frame(Flat(), seed=23, params=params).getpixel((10, 10))
        assert pixel[0] == pytest.approx(expected, abs=2)

    def test_quiet_pictures_are_dim_but_visible(self):
        def backgrounds(emotion):
            for seed in range(8):
                pipe = FlexiblePipeline(output_size=(270, 270), internal_size=(40, 40))
                engine, args = pipe._build_scene(None, emotion, None, seed, None, None, None)
                yield picture_level(engine.render_frame(**{**args, "sprites": []}))

        # 高能量的负面情绪也比安静的亮 - Lively negative emotions are brighter than quiet ones too
        lively = min(statistics.mean(backgrounds(emotion)) for emotion in ("euphoria", "panic"))
        for emotion in ("calm", "sadness", "despair", "apathy"):
            found = list(backgrounds(emotion))
            assert min(found) > 0.08, (emotion, found)
            assert statistics.mean(found) < lively, emotion


class TestEffects:
    @pytest.mark.parametrize(
        "name, least",
        [("sand_game", 0.3), ("slime_dish", 0.15), ("game_of_life", 0.05), ("flame", 0.2), ("donut", 0.3)],
    )
    @pytest.mark.parametrize("side", [80, 200])
    def test_a_still_image_shows_the_effect(self, name, least, side):
        assert lit(levels(get_effect(name), context((side, side)))) > least

    @pytest.mark.parametrize("name", ["sand_game", "slime_dish", "game_of_life", "dyna", "flame"])
    def test_speed_does_not_depend_on_the_frame_rate(self, name):
        def last(fps):
            effect = get_effect(name)
            for i in range(fps + 1):
                ctx = context((60, 60), time=i / fps, frame=i)
                state = effect.pre(ctx, None)
            return [
                effect.main(x, y, ctx, state).char_idx for y in range(60) for x in range(60)
            ]

        assert last(10) == last(30)

    def test_sand_falls_in_every_column(self):
        effect = get_effect("sand_game")
        seen = set()
        for i in range(30):
            grid = levels(effect, context((60, 60), time=i / 15, frame=i))
            seen.update(x for x, c in enumerate(grid[2]) if c)
        assert len(seen) > 50

    def test_falling_sand_has_no_stripes(self):
        effect = get_effect("sand_game")
        for i in range(16):
            grid = levels(effect, context((80, 80), time=i / 15, frame=i, gravity_speed=4))
        rows = [sum(c > 0 for c in row) for row in grid[1:21]]
        assert min(rows) > 0

    def test_sand_neither_fills_the_picture_nor_runs_out(self):
        for side, spawn_rate in ((80, 0.8), (40, 0.3)):
            effect = get_effect("sand_game")
            fill = [
                lit(levels(effect, context((side, side), time=i / 5, spawn_rate=spawn_rate)))
                for i in range(40)
            ]
            assert max(fill) - min(fill) < 0.1

    def test_flame_rises(self):
        effect = get_effect("flame")
        a, b = (levels(effect, context((80, 80), time=t)) for t in (0.0, 0.1))
        changed = sum(p != q for ra, rb in zip(a, b) for p, q in zip(ra, rb))
        assert changed > 0.05 * 80 * 80

    def test_flame_is_equally_tall_at_every_size(self):
        heights = []
        for side in (40, 80, 160, 240):
            heights.append(statistics.mean(
                lit(levels(get_effect("flame"), context((side, side), seed=s))) for s in range(4)
            ))
        assert max(heights) < 1.35 * min(heights)

    @pytest.mark.parametrize("name", ["plasma", "dyna"])
    def test_waves_use_the_whole_range(self, name):
        cells = [c for row in levels(get_effect(name), context()) for c in row]
        assert sum(cells.count(level) > 0.01 * len(cells) for level in range(10)) >= 8

    @pytest.mark.parametrize(
        "side, params",
        [
            (80, {}), (160, {}), (320, {}),
            (160, {"R1": 3.0, "R2": 1.0}),
            (160, {"R1": 2.2, "R2": 0.3}),
            (160, {"asymmetry_x": 2.0, "asymmetry_y": 2.0}),
        ],
    )
    def test_donut_is_solid(self, side, params):
        effect = get_effect("donut")
        depth = effect.pre(context((side, side), time=1.0, **params), None)["z_buffer"]
        holes = sum(
            depth[y][x] < 0.9 * min(depth[y][x - 1], depth[y][x + 1], depth[y - 1][x], depth[y + 1][x])
            for y in range(1, side - 1) for x in range(1, side - 1)
        )
        assert holes == 0

    @pytest.mark.parametrize("size", [(160, 90), (90, 160)])
    @pytest.mark.parametrize("name", ["wireframe_cube", "donut"])
    def test_objects_keep_their_shape(self, name, size):
        def extent(size):
            grid = levels(get_effect(name), context(size, time=0.6))
            rows = [y for y, row in enumerate(grid) if any(row)]
            cols = [x for x in range(size[0]) if any(row[x] for row in grid)]
            return cols[-1] - cols[0], rows[-1] - rows[0]

        square, oblong = extent((90, 90)), extent(size)
        assert all(abs(a - b) <= 2 for a, b in zip(square, oblong))

    @pytest.mark.parametrize("size", [(160, 90), (90, 160)])
    def test_shapes_spread_over_oblong_canvases(self, size):
        aspect = size[0] / size[1]
        xs = [
            shape["center"].x / aspect
            for seed in range(20)
            for shape in get_effect("sdf_shapes").pre(context(size, seed=seed), None)["shapes"]
        ]
        assert min(xs) >= 0.2 and max(xs) <= 0.8
        assert 0.4 < statistics.mean(xs) < 0.6


class TestConvert:
    def test_phone_photo_is_turned_upright(self, tmp_path):
        photo = Image.new("RGB", (120, 60), (200, 40, 40))
        exif = photo.getexif()
        exif[0x0112] = 6  # 顺时针转 90 度后观看 - Shown rotated by 90 degrees
        path = tmp_path / "phone.jpg"
        photo.save(path, exif=exif)
        picture, _ = image_to_ascii_art(str(path), scale=0.5)
        assert picture.height > picture.width

    def test_caption_fits(self):
        base = Image.new("RGB", (900, 400), (0, 0, 0))
        data = {"headline": LONG_LATIN, "metrics": ["BTC: $95,000"] * 10, "timestamp": "2026-12-24 09:00"}
        box = add_market_overlay(base, data).getbbox()
        assert box[0] >= 15 and box[2] <= 885

    def test_caption_reports_what_does_not_fit(self):
        warnings = []
        data = {"headline": LONG_LATIN, "metrics": ["BTC: 95,000", "ETH: 3,200", "SOL: 180"],
                "timestamp": "2026-12-24 10:00"}
        add_market_overlay(Image.new("RGB", (384, 288)), data, warnings=warnings)
        assert any("headline cut" in w for w in warnings)
        assert any("metrics left out: ['SOL: 180']" in w for w in warnings) or any(
            "'SOL: 180'" in w for w in warnings
        )
        warnings.clear()
        add_market_overlay(Image.new("RGB", (1600, 800)), {**data, "headline": "x"}, warnings=warnings)
        assert warnings == []

    def test_timestamp_is_complete(self):
        def right_part(timestamp):
            image = add_market_overlay(Image.new("RGB", (900, 400)), {"timestamp": timestamp})
            return image.crop((600, 340, 900, 400)).tobytes()

        assert right_part("2026-12-24 09:00") != right_part("2026-12-24 09:01")
