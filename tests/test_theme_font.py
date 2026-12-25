"""Tests for theme.font() — regression guard for font() call patterns."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

import theme
from theme import font, SYSTEM_FONTS


class TestFont(unittest.TestCase):

    def setUp(self):
        self.family = SYSTEM_FONTS['family']
        self.size10 = round(10 * theme.FONT_SCALE)   # 13 on macOS with Tk 8.x

    def test_font_no_weight(self):
        """font(10) returns a 2-tuple (family, size)."""
        result = font(10)
        self.assertEqual(result, (self.family, self.size10))

    def test_font_bold(self):
        """font(10, 'bold') returns a 3-tuple (family, size, 'bold')."""
        result = font(10, 'bold')
        self.assertEqual(result, (self.family, self.size10, 'bold'))

    def test_font_italic(self):
        """font(10, 'italic') returns a 3-tuple (family, size, 'italic')."""
        result = font(10, 'italic')
        self.assertEqual(result, (self.family, self.size10, 'italic'))

    def test_font_bold_italic(self):
        """font(10, 'bold italic') returns a 3-tuple (family, size, 'bold italic')."""
        result = font(10, 'bold italic')
        self.assertEqual(result, (self.family, self.size10, 'bold italic'))

    def test_mac_tk8_scales_points_to_tk9_size(self):
        """Tk 8.x on macOS draws 1pt as 1px; scale so text matches Tk 9 and Windows."""
        import platform
        import tkinter as tk
        expected = 4 / 3 if platform.system() == 'Darwin' and tk.TkVersion < 9 else 1.0
        self.assertEqual(theme.FONT_SCALE, expected)
        from unittest.mock import patch
        with patch.object(theme, 'FONT_SCALE', 4 / 3):
            self.assertEqual(font(10), (self.family, 13))
            self.assertEqual(font(11, 'bold'), (self.family, 15, 'bold'))
            self.assertEqual(theme.mono_font(10), (SYSTEM_FONTS['mono'], 13))

    def test_no_font_sizes_bypass_font(self):
        """A literal (family, size) tuple would skip the macOS scale."""
        import ast
        from tests._shipped import shipped_sources
        offenders = []
        font_keywords = 0
        for name, source in shipped_sources():      # every module, wherever a widget lives
            for node in ast.walk(ast.parse(source)):
                if isinstance(node, ast.keyword) and node.arg == 'font':
                    font_keywords += 1
                    if isinstance(node.value, ast.Tuple):
                        offenders.append(f'{name}:{node.value.lineno}')
        self.assertGreater(font_keywords, 50, 'the scan must be finding font= arguments')
        self.assertEqual(offenders, [], 'use theme.font() for font sizes')

    def test_nothing_is_drawn_under_ten_points(self):
        """Sizes below the type scale's floor are raised to it, then scaled."""
        from unittest.mock import patch
        with patch.object(theme, 'FONT_SCALE', 1.0):
            self.assertEqual(font(9), (self.family, 10))
            self.assertEqual(font(8, 'bold'), (self.family, 10, 'bold'))
            self.assertEqual(theme.mono_font(9), (SYSTEM_FONTS['mono'], 10))
        with patch.object(theme, 'FONT_SCALE', 4 / 3):
            self.assertEqual(font(9, 'bold'), (self.family, 13, 'bold'))

    def test_named_fonts_use_the_app_family_and_scale(self):
        """Tk's named fonts get the one family and go through the macOS scale."""
        import inspect
        src = inspect.getsource(theme.apply_named_fonts)
        self.assertIn("family=SYSTEM_FONTS[key]", src)
        self.assertIn("size=_scaled(size)", src)
        for name in ('TkDefaultFont', 'TkTextFont', 'TkHeadingFont', 'TkMenuFont', 'TkFixedFont'):
            self.assertIn(name, theme._NAMED_FONTS)
        self.assertEqual(theme._NAMED_FONTS['TkFixedFont'][0], 'mono')
        for name, (key, size, _weight) in theme._NAMED_FONTS.items():
            if name != 'TkFixedFont':
                self.assertEqual(key, 'family', name)
            self.assertGreaterEqual(size, theme.MIN_FONT_SIZE, name)
        self.assertIn('apply_named_fonts(root)', inspect.getsource(theme.apply_dark_theme))
        self.assertNotIn("'scaling'", inspect.getsource(theme))

    def test_one_family_per_platform(self):
        from unittest.mock import patch
        for system, family, mono in (('Windows', 'Segoe UI', 'Consolas'),
                                     ('Darwin', 'Helvetica Neue', 'Menlo')):
            with patch.object(theme.platform, 'system', return_value=system):
                self.assertEqual(theme.get_system_fonts(), {'family': family, 'mono': mono})

    def test_font_underline(self):
        self.assertEqual(font(10, 'underline'), (self.family, self.size10, 'underline'))

    def test_font_invalid_weight_raises(self):
        """font(10, 'Bold') raises ValueError — wrong case is rejected."""
        with self.assertRaises(ValueError):
            font(10, 'Bold')

    def test_font_invalid_kwarg_raises(self):
        """font(9, bold=True) raises TypeError — documents the v2.7 crash pattern."""
        with self.assertRaises(TypeError):
            font(9, bold=True)  # type: ignore


if __name__ == '__main__':
    unittest.main()
