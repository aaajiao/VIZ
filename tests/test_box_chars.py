"""test lib/box_chars.py - CHARSETS, GRADIENTS, BORDER_SETS"""

from lib.box_chars import CHARSETS, GRADIENTS, BORDER_SETS, get_border_set
from lib.fonts import get_font


class TestCharsets:
    def test_box_light_exists(self):
        assert "box_light" in CHARSETS

    def test_box_heavy_exists(self):
        assert "box_heavy" in CHARSETS

    def test_blocks_full_exists(self):
        assert "blocks_full" in CHARSETS

    def test_all_charsets_non_empty(self):
        for name, chars in CHARSETS.items():
            assert len(chars) > 0, f"{name} is empty"


class TestGradients:
    def test_classic_exists(self):
        assert "classic" in GRADIENTS

    def test_blocks_exists(self):
        assert "blocks" in GRADIENTS

    def test_most_gradients_start_with_space(self):
        exceptions = {"plasma"}  # plasma starts with '$' by design
        for name, gradient in GRADIENTS.items():
            if name not in exceptions:
                assert gradient[0] == " ", f"{name} should start with space"


class TestBorderSets:
    def test_light_exists(self):
        assert "light" in BORDER_SETS

    def test_heavy_exists(self):
        assert "heavy" in BORDER_SETS

    def test_double_exists(self):
        assert "double" in BORDER_SETS

    def test_border_sets_have_required_keys(self):
        required = ["h", "v", "tl", "tr", "bl", "br"]
        for name, border in BORDER_SETS.items():
            for key in required:
                assert key in border, f"{name} missing {key}"


class TestGetBorderSet:
    def test_returns_border_set(self):
        result = get_border_set("light")
        assert result == BORDER_SETS["light"]

    def test_returns_default_for_unknown(self):
        result = get_border_set("nonexistent_border")
        assert result == BORDER_SETS["light"]


class TestGlyphs:
    def test_bundled_font_draws_every_character(self):
        font = get_font(16)
        missing = bytes(font.getmask("\U000F0000"))
        tables = [CHARSETS, GRADIENTS, *BORDER_SETS.values()]
        chars = set("".join("".join(t.values()) for t in tables)) - set(" \u2800")
        assert [c for c in sorted(chars) if bytes(font.getmask(c)) == missing] == []
        assert [c for c in sorted(chars) if font.getmask(c).getbbox() is None] == []


class TestDefaultAlias:
    def test_default_equals_classic(self):
        assert GRADIENTS["default"] == GRADIENTS["classic"]

    def test_default_in_gradients(self):
        assert "default" in GRADIENTS


class TestNewGradients:
    NEW_GRADIENT_NAMES = [
        "stars_density", "sparkles",
        "arrows_flow", "arrows_double",
        "cp437_retro", "misc_symbols",
    ]

    def test_new_gradients_exist(self):
        for name in self.NEW_GRADIENT_NAMES:
            assert name in GRADIENTS, f"missing gradient: {name}"

    def test_new_gradients_non_empty(self):
        for name in self.NEW_GRADIENT_NAMES:
            assert len(GRADIENTS[name]) > 0, f"{name} is empty"

    def test_new_gradients_start_with_space(self):
        for name in self.NEW_GRADIENT_NAMES:
            assert GRADIENTS[name][0] == " ", f"{name} should start with space"


class TestPaletteUnification:
    def test_palette_gradients_is_box_chars_gradients(self):
        """palette.ASCII_GRADIENTS should be the same object as box_chars.GRADIENTS"""
        from procedural.palette import ASCII_GRADIENTS
        assert ASCII_GRADIENTS is GRADIENTS

    def test_palette_has_default(self):
        from procedural.palette import ASCII_GRADIENTS
        assert "default" in ASCII_GRADIENTS


class TestGrammarGradientKeysValid:
    def test_all_gradient_weights_are_valid_keys(self):
        """Every key in _choose_gradient() weights must exist in GRADIENTS"""
        from procedural.flexible.grammar import VisualGrammar
        from procedural.palette import ASCII_GRADIENTS

        # Exercise the method at various parameter combos to collect all keys
        all_keys = set()
        for e in [0.0, 0.5, 1.0]:
            for s in [0.0, 0.5, 1.0]:
                # Access the weights dict via a test-friendly approach:
                # Call the method many times and collect returned values
                for seed in range(200):
                    g = VisualGrammar(seed=seed)
                    key = g._choose_gradient(e, s)
                    all_keys.add(key)

        for key in all_keys:
            assert key in ASCII_GRADIENTS, f"gradient '{key}' selected by grammar but not in ASCII_GRADIENTS"
