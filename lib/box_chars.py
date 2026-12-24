"""
Box-Drawing & Semigraphic Character Library
制图符号和半图形字符库

参考:
    - Unicode Box Drawing Block (U+2500–U+257F)
    - Unicode Block Elements (U+2580–U+259F)
    - Unicode Geometric Shapes (U+25A0–U+25FF)
    - play.ertdfgcvb.xyz character set philosophy
    - PETSCII / CP437 semigraphics tradition

设计原则:
    1. 按视觉语义分类，而非 Unicode 码位
    2. 每个分类提供 "密度梯度" (从稀疏到密集)
    3. 所有字符必须在随包的 Unifont JP 中有字形 (tests/test_box_chars.py 会检查)

用法::

    from lib.box_chars import BORDER_SETS, CHARSETS, GRADIENTS, get_border_set

    # 某类字符
    chars = CHARSETS["box_light"]  # "─│┌┐└┘├┤┬┴┼"

    # 密度梯度 (空→密)
    gradient = GRADIENTS["blocks_fine"]  # " ·░▒▓█"

    # 边框字符集 (名称不存在时用 light)
    border = get_border_set("double")
    # → {"h": "═", "v": "║", "tl": "╔", "tr": "╗", "bl": "╚", "br": "╝", ...}
"""

from __future__ import annotations

__all__ = [
    "CHARSETS",
    "GRADIENTS",
    "BORDER_SETS",
    "get_border_set",
]


# ═══════════════════════════════════════════════════════════════
# 1. Character Sets - 字符集分类
# ═══════════════════════════════════════════════════════════════

CHARSETS = {
    # --- Box Drawing: Light ---
    "box_light": "─│┌┐└┘├┤┬┴┼",
    "box_light_h": "─┄┈╌",          # horizontal variants
    "box_light_v": "│┆┊╎",          # vertical variants

    # --- Box Drawing: Heavy ---
    "box_heavy": "━┃┏┓┗┛┣┫┳┻╋",
    "box_heavy_h": "━┅┉╍",
    "box_heavy_v": "┃┇┋╏",

    # --- Box Drawing: Double ---
    "box_double": "═║╔╗╚╝╠╣╦╩╬",

    # --- Box Drawing: Rounded ---
    "box_round": "─│╭╮╰╯├┤┬┴┼",

    # --- Box Drawing: Mixed (light+heavy) ---
    "box_mixed": "┍┑┕┙┝┥┯┷┿╃╄╅╆╇╈╉╊",

    # --- Box Drawing: Dashes ---
    "box_dash_light": "┄┆┈┊",       # light dashes (triple, quadruple)
    "box_dash_heavy": "┅┇┉┋",       # heavy dashes

    # --- Box Drawing: Arc / Diagonal ---
    "box_arc": "╭╮╯╰",              # rounded corners
    "box_diagonal": "╱╲╳",          # diagonal lines

    # --- Block Elements ---
    "blocks_full": "░▒▓█",
    "blocks_half": "▀▄▌▐",          # half blocks
    "blocks_quarter": "▖▗▘▙▚▛▜▝",  # quadrant blocks
    "blocks_shade": "░▒▓",          # shade progression

    # --- Geometric Shapes ---
    "geometric_filled": "■▪▮●▲▼◆",
    "geometric_outline": "□▫▯○△▽◇",
    "geometric_small": "▪▫▸▹►◄▴▵▾▿",
    "geometric_circles": "●○◉◎◦◌◍◐◑",
    "geometric_triangles": "▲△▴▵▶▷▸▹►▻▼▽▾▿◀◁◂◃◄◅",

    # --- Mathematical & Technical ---
    "math_operators": "±×÷∓∞≈≠≤≥≡∝∑∏∫",
    "math_sets": "∈∉∪∩⊂⊃⊆⊇",
    "arrows": "←↑→↓↔↕↖↗↘↙⇐⇑⇒⇓",
    "arrows_thin": "↑↓←→↗↘↙↖",

    # --- Braille Patterns (density gradient) ---
    "braille": "⠀⠁⠂⠃⠄⠅⠆⠇⡀⡁⣀⣁⣂⣃⣄⣅⣆⣇⣈⣉⣊⣋⣌⣍⣎⣏⣿",

    # --- Miscellaneous Symbols ---
    "dots": "·∙•◦○◎◉●",
    "stars": "✦✧★☆✶✴✹✻✼✽",
    "sparkles": "⁺⁎∗✦✧✩✫✬✭✮✯✰",
    "lines_misc": "╱╲╳│─═║┃━",

    # --- Currency / Data ---
    "data": "0123456789ABCDEF",
    "hex_lower": "0123456789abcdef",
    "binary": "01",

    # --- CP437 / Retro ---
    "cp437_box": "┌┐└┘│─├┤┬┴┼═║╔╗╚╝╠╣╦╩╬",
    "cp437_shade": "░▒▓█",
    "cp437_misc": "♠♣♥♦•◘○◙♂♀♪♫☼►◄↕‼¶§▬↨↑↓→←∟↔▲▼",
}


# ═══════════════════════════════════════════════════════════════
# 2. Density Gradients - 密度梯度
# ═══════════════════════════════════════════════════════════════
# 每个梯度从空/稀疏到密/实，可直接用于 char_at_value 映射
# 顺序是随包字体里的实际墨量，tests/test_visuals.py 会检查
# Sorted by the ink each glyph has in the bundled font; tests/test_visuals.py checks this

GRADIENTS = {
    # --- Classic ASCII ---
    "classic": " .-:=+*%#@",
    "smooth": " .':;!>+*%#@█",
    "matrix": " .-:=+*#@",
    "plasma": "-.:><+?1ca0b$▄",

    # --- Block fill ---
    "blocks": " ░▒▓█",
    "blocks_fine": " ·░▒▓█",
    "blocks_ultra": " ·⠁░▒▓▓█",
    "glitch": " ·░▄▒▌▐▀▓█",
    "vbar": " ▏▎▍▌▋▊▉█",
    "hbar": " ▁▂▃▄▅▆▇█",
    "quadrant": " ▖▗▘▝▞▚▙▟█",
    "halves": " ▁▕▔▖▌▐▀▙▛▜█",

    # --- Box-drawing ---
    "box_density": " ·┈┄─━░▒▓█",
    "box_vertical": " ·┆┊│┃░▒▓█",
    "box_cross": " ·+┼░╬╋▒▓█",
    "box_thin": " ╶╴╌─│┬┴├┤┼█",
    "box_thin_corner": " ╷╵┌└┘┐│├┤█",
    "box_thick": " ╺╸╍━┳┻┃┣┫╋█",
    "box_thick_corner": " ╻╹┏┓┗┛┃┣┫█",
    "box_double": " ═╔╗╩╦║╠╣╬█",
    "box_double_corner": " ═╚╝╩╦║╠╣╬█",
    "box_rounded": " ·╰╭╯╮○◎●█",
    "box_mixed_dh": " ╘╒╛╕╞╧╤╡╪█",
    "box_mixed_dv": " ╙╓╜╖╨╥╟╢╫█",
    "box_mixed_a": " ┍┕┑┙┝┯┷┥┿█",
    "box_mixed_b": " ┖┚┎┒┸┰┠┨╂█",
    "box_complex_a": " ┾┽╀╁╅╆╃╄╇╈█",
    "box_complex_b": " ┞┦┟┧┢┪┡┩╉█",
    "box_complex_c": " ┮┶┭┵┱┲┹┺╊█",
    "box_ends": " ╌╼╾╍╎╽╿╏▒█",
    "box_weight": " ╎│╏┃║░▒▓█",
    "diagonal": " ╱╲╳░▞▚▒▓█",

    # --- Geometric ---
    "dots_density": " ·∙◦○◎•◉●█",
    "geometric": " ·▫▪□▮■▓█",
    "braille_density": " ⠁⠃⠇⡇⣇⣧⣷⣿",
    "circles": " ·◦○◎◉◕●█",
    "circles_half": " ◜◝◞◟◐◑◒◓●",
    "circles_arc": " ·◠◡◖◗◕◛◚◙█",
    "squares": " ▫▪▭▯▢□▬▮▣■█",
    "diamonds": " ·◇▪◊◆■▓█",
    "triangles": " ·▖◢◣◤◥▙▟█",
    "quarters_geo": " ◰◱◲◳◴◵◶◷◩◪◫◧◨█",
    "squares_fill": " ◽◻◾▧▨▤▥▩◼▦█",
    "arrows_sm": " ▵▹▿◃▴▸▾◂▱▰█",
    "arrows_lg": " ▻◅△▷▽◁►◄▲▶▼◀█",
    "geo_misc": " ◌◈◬◭◔◮◍◯◺◿◸◹◘█",

    # --- Typography ---
    "punctuation": " .',:\";¡!¿?*%‰&#@█",
    "editorial": " ·_−–¯…•†‡█",
    "math": " ·-×÷≈+∞∫±√█",
    "math_rel": " ·~<>¬≈=≤≥≠█",
    "brackets": " ·/⁄\\()|{}[]█",
    "greek": " ·π◊μ∂∑∆Ω∏█",
    "currency": " ▪¤€£¢¥$■▓█",
    "symbols": " ·¦°™§©¶®▓█",
    "superscript": " ·¹²³ºª½¼¾█",
    "quotes": " \u201a\u2018\u2019\u2039\u203a\u201e\u201c\u201d\u00ab\u00bb\u2588",
    "ligature": " ·əßﬁœﬂøæŒÆ█",
    "diacritics": " `·¨^°ƏəøØ█",
    "digits": " 7142395608",
    "alpha_lower": " rjitlcfvxsznukoyehapqwdbmg█",
    "alpha_upper": " LYTIJVFCZXKPSUEOADHGRNMWBQ█",

    # --- Stars / Sparkles ---
    "stars_density": " ·✧☆✶✻★✴✦✼✽✹█",
    "sparkles": " ·⁺∗⁎✧✩✬✭✰✮✫✯✦█",

    # --- Arrows / Flow ---
    "arrows_flow": " ·←→↗↘↔↑↓↕█",
    "arrows_double": " ·⇐⇒⇗⇘⇔⇑⇓⇕█",

    # --- CP437 Retro ---
    "cp437_retro": " ·►◄♪•☼♦♣♫♠♥◘█",

    # --- Dingbats / Misc Symbols ---
    "misc_symbols": " ·☁☂☄☎☀☏☆☃★█",

    # --- Mixed expressive ---
    "tech": " .·:;+*░▒▓█",
    "cyber": " ·-=≡░▒▓█",
    "organic": " ·∙○◎•●▒▓█",
    "noise": " ·⠁⠃░▒▓▓█",
    "circuit": " ·┄─├┼╋▒▓█",
}

# default 别名 - Default alias pointing to classic
GRADIENTS["default"] = GRADIENTS["classic"]


# ═══════════════════════════════════════════════════════════════
# 3. Border Sets - 边框字符集
# ═══════════════════════════════════════════════════════════════

BORDER_SETS = {
    "light": {
        "h": "─", "v": "│",
        "tl": "┌", "tr": "┐", "bl": "└", "br": "┘",
        "lt": "├", "rt": "┤", "tt": "┬", "bt": "┴",
        "cross": "┼",
    },
    "heavy": {
        "h": "━", "v": "┃",
        "tl": "┏", "tr": "┓", "bl": "┗", "br": "┛",
        "lt": "┣", "rt": "┫", "tt": "┳", "bt": "┻",
        "cross": "╋",
    },
    "double": {
        "h": "═", "v": "║",
        "tl": "╔", "tr": "╗", "bl": "╚", "br": "╝",
        "lt": "╠", "rt": "╣", "tt": "╦", "bt": "╩",
        "cross": "╬",
    },
    "round": {
        "h": "─", "v": "│",
        "tl": "╭", "tr": "╮", "bl": "╰", "br": "╯",
        "lt": "├", "rt": "┤", "tt": "┬", "bt": "┴",
        "cross": "┼",
    },
    "dash_light": {
        "h": "┄", "v": "┆",
        "tl": "┌", "tr": "┐", "bl": "└", "br": "┘",
        "lt": "├", "rt": "┤", "tt": "┬", "bt": "┴",
        "cross": "┼",
    },
    "dash_heavy": {
        "h": "┅", "v": "┇",
        "tl": "┏", "tr": "┓", "bl": "┗", "br": "┛",
        "lt": "┣", "rt": "┫", "tt": "┳", "bt": "┻",
        "cross": "╋",
    },
}


def get_border_set(name: str) -> dict[str, str]:
    """
    获取边框字符集

    Args:
        name: 边框风格名称

    Returns:
        dict: 包含 h, v, tl, tr, bl, br, lt, rt, tt, bt, cross 键的字典
    """
    return BORDER_SETS.get(name, BORDER_SETS["light"])
