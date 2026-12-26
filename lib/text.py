"""
Text drawing shared by faces, words and decorations
文字绘制 - 颜文字、文字和装饰共用

所有坐标都是文字块的中心，字号是像素。
Every position is the centre of the text block, and sizes are in pixels.

用法::

    from lib.text import draw_text, fit_text

    text, size = fit_text("BTC BREAKS $100K", 64, max_width=1000, max_lines=3)
    draw_text(image, 540, 86, text, size, (255, 220, 120), outline_color=(20, 10, 0))
"""

import math
import re
from functools import lru_cache

from PIL import Image, ImageChops, ImageDraw, ImageFilter

from lib.fonts import get_font

# 行距、描边、加粗、发光都按字号取比例，任何画布尺寸下观感一致
# Everything scales with the font size, so every canvas size looks the same
_LINE_PITCH = 1.2
_OUTLINE = 0.07
_BOLD = 0.02
_GLOW_BLUR = 0.25
_GLOW_OPACITY = 0.55

_MIN_SIZE = 8

# 断行单位：空白、一个中日韩字符连同后面的标点、一个单词
# Units a line can break between: spaces, one CJK character with the punctuation after it, a word
_CJK = "\u2e80-\u9fff\uac00-\ud7af\uf900-\ufaff\uff00-\uffef"
_CLOSING = "，。、！？；：）」』】》〉”’…%"
_UNITS = re.compile(
    rf"\s+|[{_CJK}][{_CLOSING}]*|[^\s{_CJK}]+[{_CLOSING}]*"
)


def _dilate(mask, radius):
    """
    把字形向外扩 radius 像素 - Grow the glyphs by `radius` pixels

    和错开的自己取最亮，每次错开的距离翻倍，比逐像素的 MaxFilter 快十几倍。
    字形四周要有至少 radius 像素的空白。
    Takes the lighter of the mask and a shifted copy, doubling the shift each time.
    That is over ten times faster than MaxFilter. The glyphs need a blank border
    of at least `radius` pixels.
    """
    if radius <= 0:
        return mask
    for dx, dy in ((1, 0), (0, 1)):
        reach = 1
        while reach < 2 * radius + 1:
            step = min(reach, 2 * radius + 1 - reach)
            mask = ImageChops.lighter(mask, ImageChops.offset(mask, dx * step, dy * step))
            reach += step
    return ImageChops.offset(mask, -radius, -radius)


@lru_cache(maxsize=256)
def _layers(text, size, align, outlined, glowing):
    """
    生成文字的蒙版 - Build the masks of a text block

    返回:
        (文字蒙版, 描边蒙版, 发光蒙版, 左上角相对中心的 x, y)；没有墨迹时返回 None
    """
    font = get_font(size)
    lines = text.split("\n")
    widths = [font.getlength(line) for line in lines]
    pitch = round(size * _LINE_PITCH)
    bold = round(size * _BOLD)
    outline = max(1, round(size * _OUTLINE)) if outlined else 0
    blur = max(1, size * _GLOW_BLUR) if glowing else 0
    # 组合字符会伸出字格，多留一个字号 - Combining marks can leave the cell, so keep a spare em
    pad = size + bold + outline + math.ceil(blur * 3)
    width = math.ceil(max(widths)) + 2 * pad
    height = pitch * (len(lines) - 1) + size + 2 * pad

    fill = Image.new("L", (width, height), 0)
    draw = ImageDraw.Draw(fill)
    for i, line in enumerate(lines):
        x = pad + (round((max(widths) - widths[i]) / 2) if align == "center" else 0)
        draw.text((x, pad + size // 2 + i * pitch), line, fill=255, font=font, anchor="lm")
    if fill.getbbox() is None:
        return None

    fill = _dilate(fill, bold)
    edge = _dilate(fill, outline) if outlined else fill
    glow = None
    if glowing:
        glow = edge.filter(ImageFilter.GaussianBlur(blur)).point(
            lambda v: min(255, int(v * 2 * _GLOW_OPACITY))
        )
    return fill, edge, glow, -(width // 2), -(height // 2)


@lru_cache(maxsize=1024)
def text_box(text, size, align="center", outlined=True):
    """
    文字块的墨迹边界 - Ink box of a text block, relative to its centre

    返回:
        (left, top, right, bottom)；没有墨迹时为 (0, 0, 0, 0)
    """
    layers = _layers(text, size, align, outlined, False)
    if layers is None:
        return (0, 0, 0, 0)
    _, edge, _, ox, oy = layers
    left, top, right, bottom = edge.getbbox()
    return (left + ox, top + oy, right + ox, bottom + oy)


def keep_inside(x, y, box, width, height, margin=0):
    """
    平移中心点，让边界框留在画布内 - Move a centre so that its box stays on the canvas

    放不下的方向居中 - A box larger than the canvas is centred on that axis.
    """
    def shift(pos, low, high, extent):
        if high - low > extent - 2 * margin:
            return extent / 2 - (low + high) / 2
        return min(max(pos, margin - low), extent - margin - high)

    return shift(x, box[0], box[2], width), shift(y, box[1], box[3], height)


def placed_box(x, y, text, size, width, height, outlined=False, align="center", margin=None):
    """
    draw_text() 用同样的参数会画到的范围 - The area draw_text() covers for the same arguments

    返回:
        画布坐标 (left, top, right, bottom)；没有墨迹时为 None
    """
    size = max(1, round(size))
    if _layers(text, size, align, outlined, False) is None:
        return None
    box = text_box(text, size, align, outlined)
    if margin is not None:
        x, y = keep_inside(x, y, box, width, height, margin)
    x, y = round(x), round(y)
    return x + box[0], y + box[1], x + box[2], y + box[3]


def _wrap(text, font, max_width):
    """贪心断行 - Greedy line wrap; a unit wider than the line stays on its own line"""
    lines = []
    line = ""
    for unit in _UNITS.findall(text):
        if line and font.getlength((line + unit).rstrip()) > max_width:
            lines.append(line.rstrip())
            line = "" if unit.isspace() else unit
        else:
            line += unit
    if line.strip() or not lines:
        lines.append(line.rstrip())
    return lines


def _split_long(lines, font, max_width):
    """切开放不下的长单词 - Cut words that no line can hold"""
    result = []
    for line in lines:
        piece = ""
        for ch in line:
            if piece and font.getlength(piece + ch) > max_width:
                result.append(piece)
                piece = ch
            else:
                piece += ch
        result.append(piece)
    return result


def fit_text(text, size, max_width, max_lines=3, min_size=_MIN_SIZE):
    """
    断行并在需要时缩小字号 - Wrap text, and shrink it when it still does not fit

    参数:
        text: 单行文字
        size: 希望的字号 (像素)
        max_width: 一行的最大宽度 (像素)
        max_lines: 最多几行
        min_size: 字号下限，到下限还放不下就从单词中间切开

    返回:
        (带换行符的文字, 字号)
    """
    # getlength() 不接受换行符，这里按空格处理 - getlength() rejects line breaks, so they count as spaces
    text = re.sub(r"[^\S \u3000]+", " ", text)
    size = max(min_size, int(size))
    while True:
        font = get_font(size)
        lines = _wrap(text, font, max_width)
        fits = len(lines) <= max_lines and all(
            font.getlength(line) <= max_width for line in lines
        )
        if fits or size <= min_size:
            break
        size = max(min_size, int(size * 0.92))
    if not fits:
        lines = _split_long(lines, font, max_width)
    return "\n".join(lines), size


def fit_size(text, size, max_width, max_height):
    """
    不断行，只缩小字号 - Shrink a block that must keep its line breaks, such as a face

    返回:
        放得下的字号 (像素)
    """
    size = max(1, round(size))
    left, top, right, bottom = text_box(text, size, "left")
    ratio = min(1.0, max_width / max(1, right - left), max_height / max(1, bottom - top))
    return max(1, int(size * ratio))


def draw_text(image, x, y, text, size, color, outline_color=None, glow_color=None,
              align="center", margin=None):
    """
    以 (x, y) 为中心绘制文字 - Draw text centred on (x, y)

    参数:
        image: PIL Image 对象
        x, y: 文字块中心
        text: 文字，可以含换行符
        size: 字号 (像素)
        color: 文字颜色 (RGB)
        outline_color: 描边颜色 (RGB，可选)
        glow_color: 发光颜色 (RGB，可选)，画在描边外面，向外变淡
        align: 多行时的对齐方式 ("center" 或 "left")
        margin: 给定时把文字留在画布内，离边缘至少这么多像素
    """
    size = max(1, round(size))
    layers = _layers(text, size, align, outline_color is not None, glow_color is not None)
    if layers is None:
        return
    fill, edge, glow, ox, oy = layers
    if margin is not None:
        box = text_box(text, size, align, outline_color is not None)
        x, y = keep_inside(x, y, box, image.width, image.height, margin)

    corner = (round(x) + ox, round(y) + oy)
    if glow is not None:
        image.paste(glow_color, corner, glow)
    if outline_color is not None:
        image.paste(outline_color, corner, edge)
    image.paste(color, corner, fill)
