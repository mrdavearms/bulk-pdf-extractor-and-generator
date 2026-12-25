"""School ledger design tokens (theme.py): contrast, type scale, spacing, style names.

No Tk instance is needed (CI is headless).
"""
import inspect
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

import theme

HEX = re.compile(r'^#[0-9A-Fa-f]{6}$')


def contrast(a: str, b: str) -> float:
    """WCAG 2.x contrast ratio of two #RRGGBB colours."""
    def lum(h):
        chans = [int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)]
        lin = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in chans]
        return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]
    hi, lo = sorted((lum(a), lum(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


class TestContrastMaths(unittest.TestCase):

    def test_known_ratios(self):
        self.assertAlmostEqual(contrast('#000000', '#FFFFFF'), 21.0, places=2)
        self.assertAlmostEqual(contrast('#FFFFFF', '#FFFFFF'), 1.0, places=2)
        self.assertAlmostEqual(contrast('#767676', '#FFFFFF'), 4.54, places=2)


class TestContrast(unittest.TestCase):

    def test_text_pairs_reach_4_5(self):
        self.assertGreater(len(theme.TEXT_PAIRS), 30)
        for name, fg, bg in theme.TEXT_PAIRS:
            with self.subTest(pair=name):
                self.assertGreaterEqual(contrast(fg, bg), 4.5, f'{name}: {fg} on {bg}')

    def test_control_borders_and_focus_ring_reach_3(self):
        for name, fg, bg in theme.CONTROL_PAIRS:
            with self.subTest(pair=name):
                self.assertGreaterEqual(contrast(fg, bg), 3.0, f'{name}: {fg} on {bg}')

    def test_control_border_clears_both_white_and_paper(self):
        """The agreed #8A94A3 is only 2.87:1 on paper, so the token is a darkened one."""
        self.assertLess(contrast('#8A94A3', theme.PAPER), 3.0)
        for bg in (theme.CARD, theme.PAPER):
            self.assertGreaterEqual(contrast(theme.CONTROL_BORDER, bg), 3.0)

    def test_disabled_text_is_exempt_but_still_legible(self):
        # WCAG 2.x 1.4.3 exempts text that is part of an inactive control, so
        # these pairs are NOT held to 4.5:1. They are held to 3:1 so a teacher
        # can still read what the greyed-out control is.
        for name, fg, bg in theme.DISABLED_PAIRS:
            with self.subTest(pair=name):
                self.assertGreaterEqual(contrast(fg, bg), 3.0, f'{name}: {fg} on {bg}')

    def test_status_strips_and_table_rows(self):
        for kind, (fg, bg) in theme.STATUS_COLORS.items():
            with self.subTest(strip=kind):
                self.assertGreaterEqual(contrast(fg, bg), 4.5)
        C = theme.COLORS
        row_fills = ('tree_row_even', 'tree_row_odd', 'tree_selected', 'bg_hover')
        for fg in ('text_primary', 'warning'):     # plain rows, and date rows drawn in 'warning'
            for bg in row_fills:
                with self.subTest(fg=fg, bg=bg):
                    self.assertGreaterEqual(contrast(C[fg], C[bg]), 4.5)
        for fg, bg in (('warning', 'warning_bg'), ('success', 'success_bg'), ('error', 'error_bg'),
                       ('tree_header_fg', 'tree_header_bg'),
                       ('tab_active_text', 'tab_active_bg'), ('tab_inactive_text', 'tab_inactive_bg'),
                       ('tab_inactive_text', 'tab_hover_bg'), ('text_primary', 'bg_input'),
                       ('text_secondary', 'bg_input')):
            with self.subTest(fg=fg, bg=bg):
                self.assertGreaterEqual(contrast(C[fg], C[bg]), 4.5)

    def test_every_pair_is_built_from_tokens(self):
        tokens = {v for k, v in vars(theme).items() if k.isupper() and isinstance(v, str)}
        for name, fg, bg in theme.TEXT_PAIRS + theme.CONTROL_PAIRS + theme.DISABLED_PAIRS:
            self.assertIn(fg, tokens, name)
            self.assertIn(bg, tokens, name)


class TestTokens(unittest.TestCase):

    def test_agreed_palette(self):
        agreed = {'INK': '#1B2A41', 'MUTED': '#55606E', 'PAPER': '#FAF7F2', 'CARD': '#FFFFFF',
                  'TEAL': '#0B6B63', 'TEAL_HOVER': '#095750',
                  'SUCCESS': '#1F6B3A', 'SUCCESS_TINT': '#E9F5EC',
                  'WARNING': '#9A4A00', 'WARNING_TINT': '#FFF4E0',
                  'ERROR': '#A61B1B', 'ERROR_TINT': '#FDECEC',
                  'DISABLED_TEXT': '#6B7480', 'DISABLED_BG': '#EEF0F2'}
        for name, value in agreed.items():
            self.assertEqual(getattr(theme, name), value, name)
        self.assertEqual(theme.FOCUS_RING, theme.INK)
        self.assertEqual(theme.FOCUS_RING_WIDTH, 2)

    def test_every_colour_is_a_hex_value(self):
        for key, value in theme.COLORS.items():
            self.assertRegex(value, HEX, key)
        for key, value in theme.LEDGER_COLORS.items():
            self.assertRegex(value, HEX, key)

    def test_colours_keep_every_key_the_screens_use(self):
        """pdf_generator.py and markdown_renderer.py index COLORS and SPACING by these names."""
        for key in ('bg_base', 'bg_surface', 'bg_elevated', 'bg_input', 'bg_hover',
                    'text_primary', 'text_secondary', 'text_tertiary', 'text_inverse', 'text_disabled',
                    'accent', 'accent_hover', 'accent_pressed', 'accent_subtle',
                    'border_subtle', 'border_default', 'border_focus',
                    'success', 'success_bg', 'success_hover', 'success_pressed',
                    'warning', 'warning_bg', 'error', 'error_bg', 'info',
                    'tab_inactive_bg', 'tab_inactive_text', 'tab_active_bg', 'tab_active_text',
                    'tab_hover_bg', 'tree_row_even', 'tree_row_odd', 'tree_selected',
                    'tree_header_bg', 'tree_header_fg', 'scroll_track', 'scroll_thumb',
                    'scroll_hover', 'progress_track', 'progress_fill', 'canvas_bg', 'canvas_border'):
            self.assertIn(key, theme.COLORS)
        for key in ('page_padding', 'section_gap', 'element_gap', 'inner_padding',
                    'button_gap', 'input_gap'):
            self.assertIn(key, theme.SPACING)
        for name in ('apply_dark_theme', 'resolve_font_family', 'setup_treeview_tags',
                     'bind_treeview_hover', 'fit_treeview_rows', 'font', 'mono_font',
                     'get_system_fonts'):
            self.assertTrue(callable(getattr(theme, name)), name)

    def test_colours_come_from_the_tokens(self):
        C = theme.COLORS
        self.assertEqual(C['bg_base'], theme.PAPER)
        self.assertEqual(C['bg_surface'], theme.CARD)
        self.assertEqual(C['text_primary'], theme.INK)
        self.assertEqual(C['text_secondary'], theme.MUTED)
        self.assertEqual(C['accent'], theme.TEAL)
        self.assertEqual(C['accent_hover'], theme.TEAL_HOVER)
        self.assertEqual(C['border_default'], theme.CONTROL_BORDER)
        self.assertEqual(C['border_focus'], theme.FOCUS_RING)
        self.assertEqual(C['text_disabled'], theme.DISABLED_TEXT)
        self.assertEqual(theme.LEDGER_COLORS['primary'], theme.TEAL)
        self.assertEqual(theme.LEDGER_COLORS['border'], theme.CONTROL_BORDER)

    def test_one_accent(self):
        """Teal is the only non-status colour; info reuses it."""
        self.assertEqual(theme.INFO, theme.TEAL)
        self.assertEqual(theme.COLORS['progress_fill'], theme.TEAL)

    def test_type_scale(self):
        self.assertEqual(theme.TYPE_SCALE, (10, 11, 13, 16, 22))
        self.assertEqual(theme.FONT_SIZE_BODY, 11)
        self.assertEqual(theme.MIN_FONT_SIZE, 10)
        self.assertEqual(min(theme.TYPE_SCALE), theme.MIN_FONT_SIZE)

    def test_spacing_scale(self):
        self.assertEqual(theme.SPACE_SCALE, (4, 8, 12, 16, 24, 32))
        for key, value in theme.SPACING.items():
            self.assertIn(value, theme.SPACE_SCALE, key)

    def test_rows_have_a_floor_and_still_grow_with_the_font(self):
        self.assertGreaterEqual(theme.ROW_HEIGHT_MIN, 32)
        src = inspect.getsource(theme.fit_treeview_rows)
        self.assertIn("max(ROW_HEIGHT_MIN, linespace + 10)", src)

        class FakeStyle:
            def __init__(self):
                self.rowheight = None

            def lookup(self, *_):
                return 'x'

            def configure(self, _name, rowheight):
                self.rowheight = rowheight

        import tkinter.font as tkfont
        from unittest import mock
        for linespace, expected in ((18, 32), (22, 32), (30, 40), (44, 54)):
            fake_font = mock.Mock()
            fake_font.metrics.return_value = linespace
            style = FakeStyle()
            with mock.patch.object(tkfont, 'Font', return_value=fake_font):
                theme.fit_treeview_rows(style)
            self.assertEqual(style.rowheight, expected)


class TestStyleNames(unittest.TestCase):

    def setUp(self):
        self.src = inspect.getsource(theme.apply_dark_theme)

    def test_button_styles_are_configured(self):
        for name in (theme.BUTTON_PRIMARY, theme.BUTTON_SECONDARY, theme.BUTTON_DANGER,
                     theme.BUTTON_SUCCESS):
            self.assertIn(f"'{name}'", self.src)
        self.assertEqual(len({theme.BUTTON_PRIMARY, theme.BUTTON_SECONDARY,
                              theme.BUTTON_DANGER, theme.BUTTON_SUCCESS}), 4)

    def test_status_strips_cover_the_four_kinds(self):
        kinds = {'success', 'warning', 'error', 'info'}
        self.assertEqual(set(theme.STRIP_FRAME), kinds)
        self.assertEqual(set(theme.STRIP_LABEL), kinds)
        self.assertEqual(set(theme.STATUS_COLORS), kinds)
        for kind in kinds:
            self.assertTrue(theme.STRIP_FRAME[kind].endswith('.TFrame'))
            self.assertTrue(theme.STRIP_LABEL[kind].endswith('.TLabel'))
        self.assertIn('style.configure(STRIP_FRAME[kind]', self.src)
        self.assertIn('style.configure(STRIP_LABEL[kind]', self.src)

    def test_every_focusable_widget_gets_the_ring(self):
        """Buttons, text boxes, dropdowns, tick boxes, radios, tabs and tables."""
        self.assertIn("ring = C['border_focus']", self.src)
        self.assertGreaterEqual(self.src.count("('focus !disabled', ring)"), 6)
        for name in ("'TEntry', 'TCombobox'", "'TCheckbutton', 'TRadiobutton'",
                     "'TNotebook.Tab'", "table_edge = [('focus', ring)]"):
            self.assertIn(name, self.src)
        self.assertGreaterEqual(self.src.count('focusthickness=FOCUS_RING_WIDTH'), 2)

    def test_disabled_states_use_the_disabled_tokens(self):
        self.assertEqual(theme.BUTTON_DISABLED_BG, theme.DISABLED_BG)
        self.assertEqual(theme.BUTTON_DISABLED_FG, theme.DISABLED_TEXT)
        self.assertIn("('disabled', BUTTON_DISABLED_BG)", self.src)
        self.assertIn("foreground=[('disabled', BUTTON_DISABLED_FG)]", self.src)

    def test_headings_follow_their_columns(self):
        """A heading sits over its column's text: left unless the column is centred."""
        calls = []

        class FakeTree:
            def __getitem__(self, key):
                assert key == 'columns'
                return ('name', 'row')

            def column(self, col, option):
                return {'name': 'w', 'row': 'center'}[col]

            def heading(self, col, anchor):
                calls.append((col, anchor))

            def tag_configure(self, *a, **k):
                pass

        theme.setup_treeview_tags(FakeTree())
        self.assertEqual(calls, [('name', 'w'), ('row', 'center')])

    def test_no_hex_values_inside_the_style_code(self):
        """Styles are built from tokens; a stray hex would dodge the contrast tests."""
        for fn in (theme.apply_dark_theme, theme.setup_treeview_tags):
            self.assertEqual(re.findall(r'#[0-9A-Fa-f]{6}\b', inspect.getsource(fn)), [], fn.__name__)


if __name__ == '__main__':
    unittest.main()
