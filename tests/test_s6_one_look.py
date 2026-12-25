# tests/test_s6_one_look.py
"""Stage 3, step S6: one look everywhere.

Colours, text sizes and spacing come from theme.py and nowhere else; one
button is filled on a screen at any moment; an empty table says what will
appear in it; a long name does not break a row; every dialog is laid out the
same way. No test here opens a window. Every name is invented.
"""
import ast
import inspect
import re
from pathlib import Path
from unittest import mock

import pytest

import dialogs
import theme
import widgets
from pdf_generator import BulkPDFGenerator
from tests._headless import Var, make_app

REPO = Path(__file__).resolve().parent.parent
SCREENS = ('pdf_generator.py', 'dialogs.py', 'widgets.py', 'markdown_renderer.py')


def _tree(name):
    return ast.parse((REPO / name).read_text(encoding='utf-8'))


# ── Only theme.py names a colour, a text size or a gap ───────────────────────

HEX_COLOUR = re.compile(r'#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6}|[0-9a-fA-F]{8})\b')


@pytest.mark.parametrize('name', SCREENS)
def test_no_colour_is_written_as_a_hex_literal(name):
    found = [f"{name}:{node.lineno}: {node.value[:30]!r}"
             for node in ast.walk(_tree(name))
             if isinstance(node, ast.Constant) and isinstance(node.value, str)
             and HEX_COLOUR.search(node.value)]
    assert found == [], "use a COLORS[...] name from theme.py"


def _called(node):
    func = node.func
    return func.id if isinstance(func, ast.Name) else getattr(func, 'attr', '')


@pytest.mark.parametrize('name', SCREENS)
def test_every_text_size_is_on_the_type_scale(name):
    """font(...) takes a FONT_SIZE_* name, or a number that is on the scale."""
    tree = _tree(name)
    # A widget may take its size as an argument, if that argument's default
    # is itself a FONT_SIZE_* name (LinkLabel's size=FONT_SIZE_SMALL).
    sized_arguments = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            with_defaults = node.args.args[len(node.args.args) - len(node.args.defaults):]
            for argument, default in zip(with_defaults, node.args.defaults):
                if isinstance(default, ast.Name) and default.id.startswith('FONT_SIZE_'):
                    sized_arguments.add(argument.arg)
    found = []
    for node in ast.walk(tree):
        if not (isinstance(node, ast.Call) and _called(node) in ('font', 'mono_font')
                and node.args):
            continue
        size = node.args[0]
        if isinstance(size, ast.Constant):
            if size.value not in theme.TYPE_SCALE:
                found.append(f"{name}:{node.lineno}: font({size.value})")
        elif not (isinstance(size, ast.Name)
                  and (size.id.startswith('FONT_SIZE_') or size.id in sized_arguments)):
            found.append(f"{name}:{node.lineno}: font(<worked out>)")
    assert found == [], f"the type scale is {theme.TYPE_SCALE}"


@pytest.mark.parametrize('name', SCREENS)
def test_no_font_is_built_from_a_bare_tuple(name):
    """font=('Helvetica', 12) goes round theme.font() and its scaling."""
    found = [f"{name}:{node.lineno}"
             for node in ast.walk(_tree(name))
             if isinstance(node, ast.keyword) and node.arg == 'font'
             and isinstance(node.value, ast.Tuple)]
    assert found == []


SPACE_OPTIONS = {'padx', 'pady', 'ipadx', 'ipady', 'padding', 'spacing1', 'spacing2',
                 'spacing3', 'lmargin1', 'lmargin2', 'rmargin'}
# 0 is no gap and 1 is a hairline rule; everything else is on the scale.
SPACE_ALLOWED = set(theme.SPACE_SCALE) | {0, 1}


def _numbers(node):
    if isinstance(node, ast.Constant):
        if isinstance(node.value, bool):
            return []
        if isinstance(node.value, int):
            return [node.value]
        if isinstance(node.value, str):
            return [int(n) for n in re.findall(r'\d+', node.value)]
        return []
    if isinstance(node, (ast.Tuple, ast.List)):
        return [n for element in node.elts for n in _numbers(element)]
    return []      # a SPACE_* name, SPACING[...], or worked out from them


@pytest.mark.parametrize('name', SCREENS)
def test_every_gap_is_on_the_spacing_scale(name):
    found = []
    for node in ast.walk(_tree(name)):
        if not isinstance(node, ast.Call):
            continue
        for keyword in node.keywords:
            if keyword.arg in SPACE_OPTIONS:
                off = [n for n in _numbers(keyword.value) if n not in SPACE_ALLOWED]
                if off:
                    found.append(f"{name}:{node.lineno}: {keyword.arg}={off}")
    assert found == [], f"the spacing scale is {theme.SPACE_SCALE}"


def test_styles_are_set_up_in_theme_and_not_on_a_screen():
    for name in SCREENS:
        source = (REPO / name).read_text(encoding='utf-8')
        assert 'Style().configure(' not in source, name
        assert 'style.configure(' not in source, name
    assert "style.configure('Page.TCheckbutton'" in inspect.getsource(theme.apply_dark_theme)


def test_new_colour_pairs_are_checked_for_contrast():
    """Links, the tooltip and the first-run card are in the checked pairs."""
    names = {name for name, _fg, _bg in theme.TEXT_PAIRS}
    for needed in ('info on paper', 'info on card', 'info on info tint', 'white on ink',
                   'ink on info tint', 'error on info tint', 'muted on hover'):
        assert needed in names, needed


# ── One filled button on a screen ────────────────────────────────────────────

def _styles(function):
    return re.findall(r"bootstyle='([a-z-]+)'", inspect.getsource(function))


class TestOneFilledButton:

    def _analyse_app(self, tmp_path):
        app = make_app()
        app.analyse_btn = mock.MagicMock()
        app.save_template_btn = mock.MagicMock()
        return app

    @staticmethod
    def _style(button):
        return button.configure.call_args.kwargs['bootstyle']

    def test_analyse_is_filled_until_the_form_has_been_analysed(self, tmp_path):
        app = self._analyse_app(tmp_path)
        app.pdf_template_path.set(str(tmp_path / 'Camp Form.pdf'))
        app._refresh_analyse_buttons()
        assert self._style(app.analyse_btn) == 'primary'
        assert self._style(app.save_template_btn) == 'outline-primary'

    def test_save_template_is_filled_once_it_has(self, tmp_path):
        app = self._analyse_app(tmp_path)
        form = tmp_path / 'Camp Form.pdf'
        form.write_bytes(b'%PDF-1.4')
        app.pdf_template_path.set(str(form))
        app._analyzed_pdf_path = str(form)
        app.analyzed_fields = [mock.MagicMock()]
        app._refresh_analyse_buttons()
        assert self._style(app.analyse_btn) == 'outline-primary'
        assert self._style(app.save_template_btn) == 'primary'

    def test_choosing_another_form_hands_it_back_to_analyse(self, tmp_path):
        app = self._analyse_app(tmp_path)
        form = tmp_path / 'Camp Form.pdf'
        form.write_bytes(b'%PDF-1.4')
        app._analyzed_pdf_path = str(form)
        app.analyzed_fields = [mock.MagicMock()]
        app.pdf_template_path.set(str(tmp_path / 'Another Form.pdf'))
        app._refresh_analyse_buttons()
        assert self._style(app.analyse_btn) == 'primary'
        assert self._style(app.save_template_btn) == 'outline-primary'

    def test_the_analyse_tab_is_built_with_one_filled_button(self):
        assert _styles(BulkPDFGenerator.setup_tab1_analyze).count('primary') == 1
        source = inspect.getsource(BulkPDFGenerator.setup_tab1_analyze)
        assert "self.pdf_template_path.trace_add('write'" in source
        assert 'self._refresh_analyse_buttons()' in inspect.getsource(
            BulkPDFGenerator.display_analyzed_fields)

    def test_the_map_tab_has_none_and_the_generate_tab_one_at_a_time(self):
        assert 'primary' not in _styles(BulkPDFGenerator.setup_tab2_mapping)
        # Load is filled until data is loaded, then Generate: both are built
        # filled and _set_load_button_primary swaps them.
        assert _styles(BulkPDFGenerator.setup_tab3_generate).count('primary') == 2
        assert 'outline-primary' in inspect.getsource(BulkPDFGenerator._set_load_button_primary)

    def test_home_fills_only_the_step_that_comes_next(self):
        source = inspect.getsource(BulkPDFGenerator._refresh_home)
        assert "bootstyle='primary' if key == next_key else 'outline-primary'" in source

    @pytest.mark.parametrize('function', [dialogs._dialog_buttons,
                                          BulkPDFGenerator._pick_excel_sheet])
    def test_a_dialog_has_one_filled_button_and_it_is_on_the_right(self, function):
        assert sorted(_styles(function)) == ['outline-primary', 'primary']

    def test_dialog_buttons_are_packed_from_the_right_filled_one_first(self):
        source = inspect.getsource(dialogs._dialog_buttons)
        main = source.index('main.pack(side=tk.RIGHT)')
        quiet = source.index('quiet.pack(side=tk.RIGHT')
        assert main < quiet         # packed first from the right: the right-most


# ── The strips say what they mean, in the right colour ──────────────────────

def _check_app(counts, notes=0, blanks=0):
    app = make_app()
    app._check_counts = counts
    app._validation_notes = notes
    app._blank_fields_noted = blanks
    return app


class TestTheCheckSummary:

    def test_a_clean_check_is_green(self):
        assert _check_app((9, 0, 0))._check_summary_tab3() == ('success', "9 rows ready.")

    def test_fields_with_no_column_are_information_not_a_warning(self):
        kind, text = _check_app((9, 0, 0), notes=1, blanks=2)._check_summary_tab3()
        assert kind == 'info'
        assert text == "9 rows ready. 2 fields have no column and stay blank."
        assert _check_app((9, 0, 0), notes=1, blanks=1)._check_summary_tab3() == (
            'info', "9 rows ready. 1 field has no column and stays blank.")

    def test_something_to_check_is_still_amber(self):
        kind, _text = _check_app((8, 0, 1), notes=1, blanks=2)._check_summary_tab3()
        assert kind == 'warning'

    def test_a_note_that_needs_reading_is_amber_and_says_where(self):
        # A changed form or a missing column: that does need the teacher.
        assert _check_app((9, 0, 0), notes=2, blanks=3)._check_summary_tab3() == (
            'warning', "9 rows ready. Read the note under Validation.")
        assert _check_app((9, 0, 0), notes=2)._check_summary_tab3() == (
            'warning', "9 rows ready. Read the 2 notes under Validation.")

    def test_a_problem_is_red_whatever_else_there_is(self):
        kind, _text = _check_app((7, 1, 1), notes=1, blanks=1)._check_summary_tab3()
        assert kind == 'error'

    def test_blank_fields_are_not_added_to_a_strip_that_already_has_rows_to_fix(self):
        # With rows to fix the strip is long enough; the fields are named in
        # the checks box below it.
        _kind, text = _check_app((204, 2, 3), notes=1, blanks=1)._check_summary_tab3()
        assert text == ("204 rows ready. 2 rows have problems that will change what is "
                        "printed. 3 rows have something to check.")


def _map_app(columns):
    app = make_app()
    app._notices = {}
    app.analyzed_fields = [mock.MagicMock(excel_column=column) for column in columns]
    return app


class TestTheMapTabSpeaksOnce:

    def test_the_old_banner_is_gone(self):
        assert not hasattr(BulkPDFGenerator, '_update_tab2_banner')
        source = inspect.getsource(BulkPDFGenerator.setup_tab2_mapping)
        assert '_tab2_banner_label = tk.Label' not in source

    def test_all_matched_is_green(self):
        app = _map_app(['Surname', 'Student ID'])
        app._say_mapping_state()
        assert app._notices['map'] == ('success', "All 2 fields are matched to a column.")

    def test_some_left_blank_is_information(self):
        app = _map_app(['Surname', None])
        app._say_mapping_state()
        kind, text = app._notices['map']
        assert kind == 'info'
        assert text.startswith("1 field has no column and will be left blank on the PDF.")

    def test_nothing_matched_is_amber(self):
        app = _map_app([None, None])
        app._say_mapping_state()
        assert app._notices['map'][0] == 'warning'

    def test_the_status_column_is_wide_enough_for_its_words(self):
        assert BulkPDFGenerator._MAP_STATUS_CHARS >= len("Not matched")
        source = inspect.getsource(BulkPDFGenerator._refresh_tab2_mappings)
        assert 'width=self._MAP_STATUS_CHARS' in source
        assert 'width=2,' not in source


def test_a_date_row_is_not_painted_as_a_warning():
    source = inspect.getsource(BulkPDFGenerator.setup_tab1_analyze)
    assert "tag_configure('date_field'" not in source


def test_the_result_names_the_folder_and_keeps_the_path_for_the_button():
    source = inspect.getsource(BulkPDFGenerator.generation_complete_tab3)
    assert 'f"Saved in the folder {elide(folder_name)}."' in source
    assert 'Saved to' not in source
    built = inspect.getsource(BulkPDFGenerator.setup_tab3_generate)
    assert 'Tooltip(self.results_open_btn_tab3,' in built


def test_the_status_bar_is_packed_before_the_content_and_has_no_fixed_height():
    source = inspect.getsource(BulkPDFGenerator.setup_ui)
    bar = source.index('status_frame.pack(fill=tk.X, side=tk.BOTTOM)')
    content = source.index("content_frame = ttk.Frame(main_frame")
    assert bar < content, "packed first, it is the content that gives way in a short window"
    assert 'height=32' not in source
    assert 'status_frame.pack_propagate(False)' not in source


# ── Empty states and long content ────────────────────────────────────────────

class TestEmptyStates:

    @pytest.mark.parametrize('function, attribute', [
        (BulkPDFGenerator.setup_tab1_analyze, 'self.fields_empty_note = EmptyNote('),
        (BulkPDFGenerator.setup_tab1_analyze, 'self.preview_empty_note = EmptyNote('),
        (BulkPDFGenerator._build_treeview_in, 'self.rows_empty_note = EmptyNote('),
    ])
    def test_each_empty_table_or_panel_has_a_line(self, function, attribute):
        assert attribute in inspect.getsource(function)

    def test_the_lines_say_what_will_appear_and_what_to_do(self):
        analyse = inspect.getsource(BulkPDFGenerator.setup_tab1_analyze)
        assert "The form's fields will be listed here." in analyse
        assert "Choose a PDF form above, then press Analyse Fields." in analyse
        rows = inspect.getsource(BulkPDFGenerator._build_treeview_in)
        assert "The rows of your spreadsheet will be listed here." in rows
        assert "then press Load & Preview Data." in rows
        assert "will be listed here" in BulkPDFGenerator._MAP_EMPTY_NO_FORM
        assert "will be listed here" in BulkPDFGenerator._MAP_EMPTY_NO_DATA
        generate = inspect.getsource(BulkPDFGenerator.setup_tab3_generate)
        assert "will be listed here" in generate        # the checks box

    def test_the_lines_go_away_when_there_is_something_to_show(self):
        assert 'self.fields_empty_note.show(not self.analyzed_fields)' in inspect.getsource(
            BulkPDFGenerator.display_analyzed_fields)
        assert 'self.rows_empty_note.show(total == 0)' in inspect.getsource(
            BulkPDFGenerator.show_preview_tab3)


class TestLongContent:

    def test_every_path_box_shows_the_end_of_a_long_path(self):
        for function in (BulkPDFGenerator.setup_tab1_analyze,
                         BulkPDFGenerator.setup_tab3_generate):
            source = inspect.getsource(function)
            for variable in ('pdf_template_path', 'excel_file_path', 'output_dir_path'):
                assert f'ttk.Entry(pdf_row, textvariable=self.{variable}' not in source
                assert not re.search(rf'ttk\.Entry\([a-z_]+, textvariable=self\.{variable}',
                                     source), variable
        generate = inspect.getsource(BulkPDFGenerator.setup_tab3_generate)
        assert generate.count('PathEntry(') == 3
        assert 'xview_moveto(1.0)' in inspect.getsource(widgets.PathEntry)

    def test_a_sixty_character_field_name_is_shortened_where_rows_are_narrow(self):
        name = 'Student_Declaration_Of_Previous_Special_Provision_Year_Eleven'
        assert len(name) > 60
        mapping = inspect.getsource(BulkPDFGenerator._refresh_tab2_mappings)
        assert 'elide(field.field_name, self._MAP_FIELD_CHARS + 4)' in mapping
        assert 'Tooltip(name_lbl, field.field_name)' in mapping
        audit = inspect.getsource(dialogs.FieldTypeAuditDialog.__init__)
        assert 'elide(field.field_name, 34)' in audit
        short = widgets.elide(name, 30)
        assert len(short) == 30 and short.startswith('Student_Decl') and short.endswith('Eleven')

    def test_a_long_file_name_is_shortened_on_the_home_tab(self):
        source = inspect.getsource(BulkPDFGenerator._refresh_home)
        assert 'elide(name, 48)' in source

    def test_wrapping_labels_follow_the_window_not_a_fixed_width(self):
        for function in (BulkPDFGenerator.setup_tab1_analyze, BulkPDFGenerator.setup_tab2_mapping,
                         BulkPDFGenerator.setup_tab3_generate, BulkPDFGenerator.setup_tab0_home):
            assert not re.search(r'wraplength=\d', inspect.getsource(function)), function.__name__


# ── Every dialog is laid out the same way ────────────────────────────────────

class TestDialogsLookAlike:

    @pytest.mark.parametrize('cls', [dialogs.SchoolSetupDialog, dialogs.TemplateNameDialog,
                                     dialogs.FieldTypeAuditDialog])
    def test_heading_and_buttons_come_from_the_shared_helpers(self, cls):
        source = inspect.getsource(cls.__init__)
        assert '_dialog_heading(self, ' in source
        assert '_dialog_buttons(self, ' in source
        assert "bg=COLORS['bg_elevated']" in source

    def test_the_sheet_picker_matches_them(self):
        source = inspect.getsource(BulkPDFGenerator._pick_excel_sheet)
        assert "dialog.configure(bg=C['bg_elevated'])" in source
        assert 'font=font(FONT_SIZE_TITLE, \'bold\')' in source
        cancel = source.index('text="Cancel"')
        load = source.index('text="Load this sheet"')
        assert cancel < load        # quiet choice, then the filled one on the right

    def test_cancelling_school_details_changes_nothing(self):
        dialog = dialogs.SchoolSetupDialog.__new__(dialogs.SchoolSetupDialog)
        dialog.destroy = mock.MagicMock()
        dialog.result_name, dialog.result_year = 'Fixture Valley College', '2026'
        dialog.on_cancel()
        assert (dialog.result_name, dialog.result_year) == (None, None)
        dialog.destroy.assert_called_once_with()

    def test_no_real_school_is_named_as_an_example(self):
        for name in SCREENS:
            assert 'Wangaratta' not in (REPO / name).read_text(encoding='utf-8'), name
