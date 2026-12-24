"""
图像转 ASCII 艺术 - Image to ASCII art converter

逐像素将真实图像转换为彩色 ASCII 字符画。
Converts real images to colored ASCII art pixel by pixel.

从 stock_pixel_ascii.py 提取的核心功能。
"""

import math

from PIL import Image, ImageColor, ImageDraw, ImageEnhance, ImageFont

from lib.fonts import get_font


# ========== 字符集（按笔画密度从疏到密，字形都在自带的 Unifont 里）==========
CHAR_SETS = {
    "classic": " .'`^\",:;Il!i><~+_-?][}{1)(|/tfjrxnuvczXYUJCLQ0OZmwqpdbkhao*#MW&8%B@$",
    "simple": " .:-=+*#%@",
    "blocks": " ░▒▓█",
    "bull": " .+*↑▲$■",
    "bear": " .+*↓▼$■",
    "numbers": " 0123456789",
    "money": " .,:;€£¥$₿",
}


def image_to_ascii_art(
    image_path_or_obj,
    char_set="classic",
    scale=0.25,
    char_width=8,
    char_height=16,
    font_size=16,
    rgb_limit=(255, 255, 255),
    saturation=1.0,
    brightness=1.0,
    bg_color="black",
    custom_font=None,
):
    """
    将图像转换为 ASCII 艺术 - Convert image to ASCII art

    Args:
        image_path_or_obj: 图像路径或 PIL Image 对象
        char_set: 字符集名称或自定义字符串
        scale: 缩放比例（越小越快）
        char_width/char_height: 每个字符的像素尺寸
        font_size: 字体大小（默认 16，自带字体正好填满 8x16 的格子）
        rgb_limit: RGB 上限 (r, g, b)
        saturation: 饱和度
        brightness: 亮度
        bg_color: 背景色
        custom_font: 自定义字体路径
    """
    # 加载图像
    if isinstance(image_path_or_obj, str):
        im = Image.open(image_path_or_obj).convert("RGB")
    else:
        im = image_path_or_obj.convert("RGB")

    # 获取字符集
    if char_set in CHAR_SETS:
        chars = CHAR_SETS[char_set]
    else:
        chars = char_set

    # 字用像素自己的颜色画，所以深色背景上越亮的像素用越密的字；浅色背景相反
    # Glyphs take the pixel's own color, so on a dark background brighter pixels
    # need denser glyphs. A light background is the other way round.
    bg_rgb = ImageColor.getrgb(bg_color) if isinstance(bg_color, str) else bg_color
    if sum(bg_rgb[:3]) > 382:
        chars = chars[::-1]
    char_array = list(chars)
    char_length = len(char_array)
    interval = char_length / 256

    # 缩放图像
    width, height = im.size
    im = im.resize(
        (int(scale * width), int(scale * height * (char_width / char_height))),
        Image.Resampling.NEAREST,
    )
    width, height = im.size
    pix = im.load()

    # 创建输出图像
    output_image = Image.new(
        "RGB", (char_width * width, char_height * height), color=bg_color
    )
    draw = ImageDraw.Draw(output_image)

    # 加载字体
    try:
        if custom_font:
            font = ImageFont.truetype(custom_font, font_size)
        else:
            font = get_font(font_size)
    except (IOError, OSError):
        font = get_font(font_size)

    # RGB 限制
    max_r, max_g, max_b = rgb_limit

    # 逐像素转换
    ascii_string = ""
    for i in range(height):
        for j in range(width):
            r, g, b = pix[j, i]  # pyright: ignore[reportOptionalSubscript,reportGeneralTypeIssues]

            # 限制 RGB
            r = min(r, max_r)
            g = min(g, max_g)
            b = min(b, max_b)

            # 计算灰度
            gray = int(r / 3 + g / 3 + b / 3)

            # 映射到字符
            char_index = math.floor(gray * interval)
            char_index = min(char_index, char_length - 1)
            char = char_array[char_index]

            # 绘制字符（保留原色）
            draw.text(
                (j * char_width, i * char_height), char, font=font, fill=(r, g, b)
            )

            ascii_string += char
        ascii_string += "\n"

    # 后期增强
    output_image = ImageEnhance.Color(output_image).enhance(saturation)
    output_image = ImageEnhance.Brightness(output_image).enhance(brightness)

    return output_image, ascii_string


def add_market_overlay(ascii_image, market_data, font_size=48):
    """
    在 ASCII 图像上叠加市场数据文字 - Overlay market data text on ASCII image

    Args:
        ascii_image: PIL Image 对象
        market_data: dict with 'headline', 'metrics', 'timestamp'
        font_size: 字体大小
    """
    draw = ImageDraw.Draw(ascii_image)
    width, height = ascii_image.size

    # 半透明黑色背景条
    overlay = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    overlay_draw = ImageDraw.Draw(overlay)
    overlay_draw.rectangle([(0, height - 120), (width, height)], fill=(0, 0, 0, 180))
    ascii_image.paste(
        Image.alpha_composite(ascii_image.convert("RGBA"), overlay).convert("RGB")
    )

    draw = ImageDraw.Draw(ascii_image)

    font_large = get_font(font_size)
    font_small = get_font(font_size // 2)

    # 标题
    headline = market_data.get("headline", "")
    if headline:
        draw.text((20, height - 110), headline, font=font_large, fill=(255, 255, 255))

    # 指标
    metrics = market_data.get("metrics", [])
    x_offset = 20
    for metric in metrics:
        draw.text(
            (x_offset, height - 50), metric, font=font_small, fill=(200, 200, 200)
        )
        x_offset += int(draw.textlength(metric, font=font_small)) + 20

    # 时间戳
    timestamp = market_data.get("timestamp", "")
    if timestamp:
        draw.text(
            (width - 200, height - 50),
            timestamp,
            font=font_small,
            fill=(150, 150, 150),
        )

    return ascii_image
