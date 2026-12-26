"""
渲染器 - ASCII Buffer to PIL Image Renderer

将 ASCII 字符缓冲区转换为 PIL 图像，支持字符绘制、颜色映射和图像上采样。

核心功能::

    buffer_to_image()  - 将 Buffer 渲染为 PIL Image
    upscale_image()    - 上采样图像到目标分辨率
    draw_characters()  - 用看得清的字符画出同一个 Buffer

用法示例::

    from procedural.types import Cell, Buffer
    from procedural.renderer import buffer_to_image, upscale_image
    from procedural.palette import char_at_value, value_to_color

    # 创建测试 buffer
    buffer: Buffer = []
    for y in range(10):
        row = []
        for x in range(10):
            value = (x + y) / 18.0
            char_idx = int(value * 9)
            fg = value_to_color(value, 'heat')
            row.append(Cell(char_idx, fg, None))
        buffer.append(row)

    # 渲染为 PIL Image
    img = buffer_to_image(
        buffer,
        char_size=10,
        gradient_name='classic',
        color_scheme='heat'
    )
    print(img.size)  # (100, 100)

    # 上采样到 Instagram 尺寸
    img_large = upscale_image(img, (1080, 1080))
    img_large.save('/workspace/media/test.png')
"""

from array import array
from collections.abc import Iterable
from functools import lru_cache
from itertools import chain

from PIL import Image, ImageDraw, ImageStat

from .types import Buffer
from .palette import ASCII_GRADIENTS, char_at_value, raise_contrast

try:
    from lib.fonts import get_font
except ImportError:
    from viz.lib.fonts import get_font

__all__ = [
    "buffer_to_image",
    "draw_characters",
    "lift_levels",
    "picture_level",
    "upscale_image",
]


def _color_plane(colors, size) -> Image.Image:
    """把一串 RGB 颜色排成图像 - Lay a run of RGB colors out as an image"""
    values = list(chain.from_iterable(colors))
    try:
        data = bytes(values)
    except ValueError:  # 超出 0-255 的分量截断 - Clip components outside 0-255
        data = bytes(min(255, max(0, v)) for v in values)
    return Image.frombytes("RGB", size, data)


def _back_plane(cells, size) -> Image.Image:
    """每格的背景色 - Background color of every cell"""
    # bg=None 时用 fg 的暗色填充，避免纯黑
    return _color_plane(
        (
            cell.bg if cell.bg is not None else (cell.fg[0] >> 3, cell.fg[1] >> 3, cell.fg[2] >> 3)
            for cell in cells
        ),
        size,
    )


def _cells_to_pixels(buffer: Buffer, gradient_name: str) -> Image.Image:
    """
    每个字符一个像素的快速路径 - The fast path for one pixel per character

    一个像素大的字形只剩覆盖率，所以画面就是前景色按覆盖率叠在背景色上，
    整张图一次合成，不用逐格画矩形和文字。
    A glyph one pixel big is just its coverage, so the picture is the foreground
    laid over the background by that much. One composite replaces a rectangle and
    a text call per cell.
    """
    size = (len(buffer[0]), len(buffer))
    cells = list(chain.from_iterable(buffer))
    coverage = {
        idx: _pixel_coverage(char_at_value(idx / 9.0, gradient_name))
        for idx in {cell.char_idx for cell in cells}
    }
    front = _color_plane((cell.fg for cell in cells), size)
    back = _back_plane(cells, size)
    mask = Image.frombytes("L", size, bytes(coverage[cell.char_idx] for cell in cells))
    return Image.composite(front, back, mask)


@lru_cache(maxsize=None)
def _pixel_coverage(char: str) -> int:
    """一个像素大的字形有多浓 (0-255) - How dense a glyph is when one pixel big"""
    pixel = Image.new("L", (1, 1))
    ImageDraw.Draw(pixel).text((0, 0), char, fill=255, font=get_font(1))
    return pixel.getpixel((0, 0))


def buffer_to_image(
    buffer: Buffer,
    char_size: int = 10,
    gradient_name: str = "default",
    color_scheme: str = "heat",
) -> Image.Image:
    """
    将 ASCII 字符缓冲区渲染为 PIL 图像

    Args:
        buffer: 2D 字符缓冲区 (list[list[Cell]])
        char_size: 每个字符的像素尺寸 (宽高相等)
        gradient_name: ASCII 梯度名称 (用于 char_idx → char 映射)
        color_scheme: 颜色方案名称 (当前未使用，颜色由 Cell.fg/bg 提供)

    Returns:
        PIL.Image.Image: 渲染后的图像

    示例::

        buffer = [[Cell(5, (255, 255, 255), (0, 0, 0)) for _ in range(10)] for _ in range(10)]
        img = buffer_to_image(buffer, char_size=10, gradient_name='classic')
        img.save('output.png')

    注意:
        - Cell.char_idx 通过 palette.char_at_value() 映射到实际字符
        - Cell.bg 为 None 时用前景色的 1/8 填充，不是纯黑
        - 使用随包的 Unifont JP (lib/fonts.py)
    """
    if not buffer or not buffer[0]:
        raise ValueError("Buffer is empty")

    if char_size == 1:
        return _cells_to_pixels(buffer, gradient_name)

    # 计算图像尺寸
    rows = len(buffer)
    cols = len(buffer[0])
    width = cols * char_size
    height = rows * char_size

    # 创建黑色背景图像
    img = Image.new("RGB", (width, height), (0, 0, 0))
    draw = ImageDraw.Draw(img)

    font = get_font(char_size)

    # 逐字符渲染
    for y in range(rows):
        for x in range(cols):
            cell = buffer[y][x]

            px = x * char_size
            py = y * char_size

            # 绘制背景色
            if cell.bg is not None:
                draw.rectangle(
                    [px, py, px + char_size, py + char_size],
                    fill=cell.bg,
                )
            else:
                # bg=None 时用 fg 的暗色填充，避免纯黑
                r, g, b = cell.fg
                if r + g + b > 0:
                    draw.rectangle(
                        [px, py, px + char_size, py + char_size],
                        fill=(r >> 3, g >> 3, b >> 3),
                    )

            # 将 char_idx 映射到实际字符
            # char_idx 是梯度索引 (0-9)，需要通过 gradient 转换
            # 使用归一化值 (char_idx / 9.0) 调用 char_at_value
            normalized_value = cell.char_idx / 9.0
            char = char_at_value(normalized_value, gradient_name)

            # 绘制字符 (跳过空格以提高性能)
            if char and char != " ":
                draw.text((px, py), char, fill=cell.fg, font=font)

    return img


def picture_level(image: Image.Image) -> float:
    """
    整幅画面有多亮 (0-1) - How bright the whole picture is

    取最亮通道的均方根：亮的部分占的比重大，所以一小块亮色配黑底不算太暗；
    按通道看，深蓝色的画面也不会因为蓝色对亮度贡献小而被当成黑的。
    The root mean square of the strongest channel. Bright parts weigh more, so a
    bright shape on black does not count as too dark, and looking at channels keeps
    a deep blue picture from counting as black.
    """
    return max(ImageStat.Stat(image).rms) / 255


# 画面明暗的最小标准差 (0-255)，和最多放大几倍
# Smallest standard deviation of the picture's brightness, and the most it is amplified
_MIN_SPREAD = 10.0
_MAX_GAIN = 8.0


def lift_levels(image: Image.Image, loss: float = 1.0) -> Image.Image:
    """
    拉开几乎全黑或全平的画面 - Stretch a picture that is almost flat until it can be seen

    好几道压暗叠在一起时，背景可能只剩几级亮度。这里按标准差放大，
    暗部保持不动，所以安静的画面仍然是暗的。倍数随标准差连续变化，动画不会闪。
    When several dimming steps add up, a background can be left with a few levels
    of brightness. The stretch follows the standard deviation and keeps the dark
    end in place, so quiet pictures stay dark. It changes smoothly with the
    picture, so animations do not flicker.

    Args:
        image: 低分辨率的背景图像，还没有精灵
        loss: 后处理会把对比度乘上这个系数 (0-1]，先补回来

    Returns:
        PIL.Image.Image: 原图，或拉开之后的图像
    """
    # 看变化最大的通道：蓝色对亮度的贡献很小，只看亮度会把清楚的蓝色画面当成全平的
    # Use the channel that varies most. Blue adds little to brightness, so a clear
    # blue picture would otherwise count as flat and be washed out
    stat = ImageStat.Stat(image)
    spread = max(stat.stddev)
    target = _MIN_SPREAD / max(0.1, loss)
    if spread >= target or spread < 0.05:
        return image
    gain = min(_MAX_GAIN, target / spread)
    # 每个通道守住自己的暗部：共用一个的话，单色画面里最强的通道会整体变亮，成为一片艳色
    # Each channel keeps its own dark end. With a shared one, the strongest channel of
    # a single-colored picture would rise as a whole and turn it into a loud field
    curves = []
    for mean, stddev in zip(stat.mean, stat.stddev):
        dark = max(0.0, mean - stddev)
        curves += [max(0, min(255, round(dark + (v - dark) * gain))) for v in range(256)]
    return image.point(curves)


def upscale_image(image: Image.Image, target_size: tuple[int, int]) -> Image.Image:
    """
    上采样图像到目标分辨率 (保持像素化效果)

    Args:
        image: 源 PIL 图像
        target_size: 目标尺寸 (width, height)

    Returns:
        PIL.Image.Image: 上采样后的图像

    示例::

        small_img = Image.new('RGB', (100, 100), (0, 0, 0))
        large_img = upscale_image(small_img, (1080, 1080))
        print(large_img.size)  # (1080, 1080)

    注意:
        - 使用 NEAREST 插值保持像素化/ASCII 艺术风格
        - 不使用 LANCZOS/BILINEAR 以避免模糊
    """
    return image.resize(target_size, Image.Resampling.NEAREST)


# 字符和它的格子之间至少多出这么多对比度 (相同的颜色是 1)
# Contrast that every character gains over its cell (equal colors have 1)
_CHAR_CONTRAST = 1.0


@lru_cache(maxsize=1024)
def _tile(char: str, width: int, height: int) -> Image.Image:
    """
    一个字符格的蒙版 - Mask of one character cell

    全角格里的半角字符重复一次，填满格子。
    A half-width character is typed twice to fill a full-width cell.
    """
    font = get_font(height)
    tile = Image.new("L", (width, height))
    draw = ImageDraw.Draw(tile)
    for x in range(0, width, max(1, round(font.getlength(char)))):
        draw.text((x, 0), char, fill=255, font=font)
    return tile


def draw_characters(
    buffer: Buffer,
    size: tuple[int, int],
    char_size: int,
    gradient_name: str = "default",
    covered: Iterable[tuple[float, ...]] = (),
    brightness: float = 1.0,
    contrast_loss: float = 1.0,
) -> Image.Image:
    """
    用看得清的字符画出 Buffer - Draw the buffer with characters big enough to read

    buffer_to_image() 每格只有一个像素，字形只剩浓淡。这里把 Buffer 按面积平均到
    字符网格上，所以构图不变，每格再画出真正的字符。
    buffer_to_image() gives a cell one pixel, which leaves only the density of its
    glyph. Here the buffer is averaged onto a grid of characters, so the scene
    stays the same, and every cell shows a real glyph.

    Args:
        buffer: 2D 字符缓冲区
        size: 图像尺寸 (宽, 高)
        char_size: 字符高度 (像素)，奇数会加 1。半角字符的宽度是它的一半
        gradient_name: ASCII 梯度名称
        covered: 会被脸和文字盖住的范围 (left, top, right, bottom)，那里不画字符
        brightness: 整个画面的亮度乘上这个系数
        contrast_loss: 后处理会把对比度乘上这个系数 (0-1]，先补回来

    Returns:
        PIL.Image.Image: size 大小的图像
    """
    # 实心块没有字形可看，最密的一级改用它前面的字符
    # A solid block has no shape to read, so the character before it is the densest
    gradient = ASCII_GRADIENTS.get(gradient_name, ASCII_GRADIENTS["default"]).rstrip("█")
    cell_h = max(2, char_size + char_size % 2)
    is_wide = max(map(get_font(16).getlength, gradient)) > 8
    cell_w = cell_h if is_wide else cell_h // 2
    cols, rows = -(-size[0] // cell_w), -(-size[1] // cell_h)
    # 放不下整数格时居中，两边各露出一部分 - Centre the grid when it does not fit exactly
    left, top = (cols * cell_w - size[0]) // 2, (rows * cell_h - size[1]) // 2

    cells = list(chain.from_iterable(buffer))
    source = (len(buffer[0]), len(buffer))
    # 颜色按墨量加权：空白格的前景色看不见，不该混进来
    # Weight colors by ink: the foreground of a blank cell is invisible and must not leak in
    inks = [min(9, max(0, cell.char_idx)) + 0.01 for cell in cells]

    def averaged(values):
        plane = Image.frombytes("F", source, array("f", values).tobytes())
        plane = plane.resize((cols, rows), Image.Resampling.BOX)
        return array("f", plane.tobytes())

    ink = averaged(inks)
    red, green, blue = (
        averaged(cell.fg[i] * k for cell, k in zip(cells, inks)) for i in range(3)
    )
    back = _back_plane(cells, source).resize((cols, rows), Image.Resampling.BOX)
    # 先调亮度再保证对比度，所以很暗的画面里字符也看得见
    # Brightness comes before contrast, so characters stay visible in a dark picture
    back = back.point([min(255, int(v * brightness)) for v in range(256)] * 3)
    behind = back.tobytes()

    hidden = set()
    for box in covered:
        first_col, last_col = (int(box[0] + left) // cell_w, int(box[2] + left - 1) // cell_w)
        first_row, last_row = (int(box[1] + top) // cell_h, int(box[3] + top - 1) // cell_h)
        for row in range(max(0, first_row), min(rows, last_row + 1)):
            hidden.update(
                row * cols + col for col in range(max(0, first_col), min(cols, last_col + 1))
            )

    grid = (cols * cell_w, rows * cell_h)
    mask = Image.new("L", grid)
    gain = _CHAR_CONTRAST / max(0.1, contrast_loss)
    colors = []
    for i, k in enumerate(ink):
        # 四舍五入，否则最密的字符几乎不出现；有墨的格子至少用第一个看得见的字符
        # Rounded, or the densest one would hardly appear. A cell with ink never comes out blank
        level = round(min(9.0, k) / 9 * (len(gradient) - 1))
        char = gradient[max(level, 1 if k >= 0.5 else 0)]
        if char == " " or i in hidden:
            colors.append((0, 0, 0))
            continue
        color = [min(255, max(0, int(plane[i] / k * brightness))) for plane in (red, green, blue)]
        colors.append(raise_contrast(color, behind[3 * i : 3 * i + 3], gain))
        mask.paste(_tile(char, cell_w, cell_h), (i % cols * cell_w, i // cols * cell_h))

    front = _color_plane(colors, (cols, rows)).resize(grid, Image.Resampling.NEAREST)
    image = Image.composite(front, back.resize(grid, Image.Resampling.NEAREST), mask)
    return image.crop((left, top, left + size[0], top + size[1]))
