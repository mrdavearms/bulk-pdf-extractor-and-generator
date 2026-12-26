# tests/test_names_panel.py
"""The Generate tab's file name box, with no window.

The app's real methods are driven on an app object built without Tk (see
tests/_headless.py). Every name is invented.
"""
import inspect
import json
import os
from unittest import mock

import pytest

import pdf_generator
from models import AppSettings
from pdf_generator import BulkPDFGenerator
from tests.test_output_naming import ADA, MATEO, _app, _generate, _pdf_names

TWIN = ['Quill-Fixture', 'Ada', '00999', '9C']
STANDARD_ADA = 'Quill-Fixture_Ada_Camp Form Fixture Valley College 2026.pdf'
STANDARD_MATEO = 'Núñez-Fixture_Mateo_Camp Form Fixture Valley College 2026.pdf'


def _names_app(tmp_path, rows=(ADA, MATEO), pattern='', **kwargs):
    app = _app(tmp_path, [list(r) for r in rows], **kwargs)
    app.settings.filename_pattern = app._pattern_kept = pattern
    app.settings_file = str(tmp_path / 'settings.json')
    app.status_label = mock.MagicMock()
    return app


def _type(app, text):
    """What a key press in the box does."""
    app.names_pattern_var = mock.Mock(get=lambda: text)
    app._file_names_typed()


# ── The preview line ─────────────────────────────────────────────────────────

class TestThePreviewLine:

    def _words(self, app, pattern):
        app.settings.filename_pattern = pattern
        return app.names_preview_words()

    def test_an_example_from_the_first_loaded_row(self, tmp_path):
        app = _names_app(tmp_path)
        assert self._words(app, '{Class} {Surname}') == ('info', 'Example: 9A Quill-Fixture.pdf')

    def test_the_standard_name_when_the_box_is_empty(self, tmp_path):
        assert _names_app(tmp_path).names_preview_words() == (
            'info', f'Standard name, for example: {STANDARD_ADA}')

    @pytest.mark.parametrize('pattern, reason', [
        ('{Hosue} {Surname}', 'Your spreadsheet has no heading for {Hosue}'),
        ('{Surname', 'A curly bracket has no partner in your pattern'),
        ('Camp 2026', 'Your pattern gives every row the same name'),
    ])
    def test_a_pattern_that_cannot_be_used_says_why_and_what_happens(
            self, tmp_path, pattern, reason):
        assert self._words(_names_app(tmp_path), pattern) == (
            'warning', f'{reason}, so the standard names will be used: {STANDARD_ADA}')

    def test_rows_that_share_a_name_get_a_number(self, tmp_path):
        app = _names_app(tmp_path, rows=(ADA, MATEO, TWIN))
        assert self._words(app, '{Surname}') == (
            'warning', 'Example: Quill-Fixture.pdf. Some rows share a name, so a number such '
                       'as (1) will be added to tell them apart.')

    def test_before_a_spreadsheet_is_loaded(self, tmp_path):
        app = _names_app(tmp_path)
        app.df, app.selected_rows = None, {}
        assert self._words(app, '')[1].startswith('Leave empty for the standard names')
        assert self._words(app, '{Surname}') == (
            'info', 'Load a spreadsheet to see an example.')
        assert self._words(app, '{Surname')[0] == 'warning'

    def test_a_long_name_is_shortened_on_screen(self, tmp_path):
        app = _names_app(tmp_path, rows=(['Q' * 100, 'Ada', '1', '9A'], MATEO))
        assert len(self._words(app, '{Surname} {First Name}')[1]) < 85

    def test_the_list_offers_the_headings_then_the_fixed_four(self, tmp_path):
        app = _names_app(tmp_path)
        app.df = app.df.rename(columns={'Class': 'Year'})
        assert app.file_name_choices() == [
            '{Surname}', '{First Name}', '{Student ID}', '{column:Year}',
            '{form}', '{school}', '{year}', '{row}']


# ── Keeping it ───────────────────────────────────────────────────────────────

class TestKeepingThePattern:

    def test_it_is_saved_when_the_box_is_left_and_not_on_every_key(self, tmp_path):
        app = _names_app(tmp_path)
        _type(app, '  {Surname} {row}  ')
        assert app.settings.filename_pattern == '{Surname} {row}'
        assert not os.path.exists(app.settings_file)
        app._recheck_selection_tab3 = mock.MagicMock()
        app.file_names_done()
        assert AppSettings.from_file(app.settings_file).filename_pattern == '{Surname} {row}'
        app._recheck_selection_tab3.assert_called_once_with(force=True)
        app.file_names_done()                       # nothing new: no second check
        app._recheck_selection_tab3.assert_called_once_with(force=True)

    def test_emptying_the_box_takes_the_key_out_of_the_file(self, tmp_path):
        app = _names_app(tmp_path, pattern='{Surname}')
        _type(app, ' ')
        app.file_names_done()
        assert 'filename_pattern' not in json.loads(open(app.settings_file).read())

    def test_a_teacher_who_never_types_writes_nothing(self, tmp_path):
        app = _names_app(tmp_path)
        app.file_names_done()
        assert not os.path.exists(app.settings_file)

    def test_a_session_that_may_not_save_says_so(self, tmp_path):
        app = _names_app(tmp_path)
        app.settings._save_blocked = True           # as load() sets it
        _type(app, '{Surname}')
        app.file_names_done()
        assert app.settings.filename_pattern == '{Surname}'
        assert not os.path.exists(app.settings_file)
        app.update_status.assert_called_with(
            'File names set for this session only (settings could not be saved)', 'warning')

    def test_closing_the_window_keeps_what_was_typed(self, tmp_path):
        app = _names_app(tmp_path)
        app.root = mock.MagicMock()
        _type(app, '{Surname}')
        app.on_closing()
        assert AppSettings.from_file(app.settings_file).filename_pattern == '{Surname}'


# ── A batch ──────────────────────────────────────────────────────────────────

class TestABatch:

    def test_the_files_carry_the_patterns_names(self, tmp_path):
        app = _names_app(tmp_path)
        _type(app, '{Class} - {Surname}, {First Name}')     # then straight to Generate
        success, folder, errors, warnings = _generate(app)
        assert (success, errors, warnings) == (2, [], [])
        assert _pdf_names(folder) == ['9A - Quill-Fixture Ada.pdf', '9B - Núñez-Fixture Mateo.pdf']
        assert app._names_note == ''
        assert AppSettings.from_file(app.settings_file).filename_pattern.startswith('{Class}')

    @pytest.mark.parametrize('pattern', ['', '{Hosue}', '{Surname', 'Camp 2026', '{form}'])
    def test_no_pattern_or_a_bad_one_gives_the_standard_names(self, tmp_path, pattern):
        app = _names_app(tmp_path, pattern=pattern)
        _success, folder, _errors, _warnings = _generate(app)
        assert _pdf_names(folder) == [STANDARD_MATEO, STANDARD_ADA]
        assert bool(app._names_note) is bool(pattern)
        if pattern:
            assert app._names_note.endswith(', so the standard names were used.')

    def test_the_result_says_the_standard_names_were_used(self, tmp_path):
        app = _names_app(tmp_path)
        del app.generation_complete_tab3            # the real one
        app._names_note = 'Your pattern gives every row the same name, so the standard names were used.'
        for name in ('progress_label_tab3', 'update_selection_count_tab3', '_remember_paths',
                     '_show_results_panel_tab3'):
            setattr(app, name, mock.MagicMock())
        app.generation_complete_tab3(2, str(tmp_path))
        assert app._names_note in app._show_results_panel_tab3.call_args.args[0]

    def test_nothing_is_overwritten(self, tmp_path):
        app = _names_app(tmp_path, rows=(ADA, MATEO, TWIN), pattern='{Surname}')
        folder = tmp_path / 'data' / 'Completed Applications'
        folder.mkdir()
        (folder / 'Quill-Fixture.pdf').write_bytes(b'kept')
        _generate(app)
        assert (folder / 'Quill-Fixture.pdf').read_bytes() == b'kept'
        assert _pdf_names(folder) == ['Núñez-Fixture.pdf', 'Quill-Fixture (1).pdf',
                                      'Quill-Fixture (2).pdf', 'Quill-Fixture.pdf']

    def test_hostile_text_stays_in_the_output_folder(self, tmp_path):
        rows = (['../../escape', '..\\up', '/etc/x', 'C:\\x'], ['CON', '...', ' ', 'a\nb'],
                ['A' * 400, '{school}/../x', '1', '2'])
        app = _names_app(tmp_path, rows=rows, critical=(),
                         pattern='../{Surname}/../{First Name}\\..')
        before = set(tmp_path.rglob('*'))
        success, folder, errors, _warnings = _generate(app)
        assert (success, errors) == (3, [])
        made = {p for p in set(tmp_path.rglob('*')) - before if p != tmp_path / 'settings.json'}
        inside = tmp_path / 'data' / 'Completed Applications'
        assert os.path.samefile(folder, inside)
        assert all(p == inside or p.parent == inside for p in made), made
        assert all(len(name) <= 124 for name in _pdf_names(folder))

    def test_the_check_before_generating_uses_the_same_names(self, tmp_path):
        app = _names_app(tmp_path, rows=(ADA, MATEO, TWIN))

        def duplicates(pattern):
            app.settings.filename_pattern = pattern
            return [f.row for f in app._run_preflight_tab3(list(app.df.index))
                    if f.code == 'duplicate_filename']
        assert duplicates('') == [2, 4]
        assert duplicates('{Surname} {Student ID}') == []
        assert duplicates('{form}') == [2, 4]       # refused, so the standard names again

    def test_app_log_holds_no_pattern_name_or_cell(self, tmp_path, caplog):
        app = _names_app(tmp_path, rows=(ADA, TWIN))
        app.logger.propagate = True
        with caplog.at_level('DEBUG'):
            _type(app, 'Zebra {Surname} {Student ID}')
            app.names_preview_words()
            _generate(app)
        for private in ('Zebra', 'Surname', 'Quill', 'Ada', '00123', str(tmp_path)):
            assert private not in caplog.text, private


# ── How it is built ──────────────────────────────────────────────────────────

class TestInTheSource:

    def test_it_is_inline_and_uses_no_second_window(self):
        source = inspect.getsource(BulkPDFGenerator._build_names_row_tab3)
        assert 'messagebox' not in source and 'Toplevel' not in source
        assert 'autostyle' not in source
        assert 'self._build_names_row_tab3(file_inner)' in inspect.getsource(
            BulkPDFGenerator.setup_tab3_generate)

    def test_leaving_the_box_and_return_both_keep_the_pattern(self):
        source = inspect.getsource(BulkPDFGenerator._build_names_row_tab3)
        assert "bind('<FocusOut>', lambda e: self.file_names_done()" in source
        assert "self.file_names_done() or 'break'" in source

    def test_the_box_is_off_while_a_batch_runs(self):
        app = BulkPDFGenerator.__new__(BulkPDFGenerator)
        for name in ('progress_frame_tab3', 'cancel_btn_tab3', 'generate_btn_tab3',
                     'names_entry_tab3', 'names_add_btn_tab3'):
            setattr(app, name, mock.MagicMock())
        app._show_run_controls_tab3(True)
        app.names_entry_tab3.configure.assert_called_with(state=pdf_generator.tk.DISABLED)
        app._show_run_controls_tab3(False)
        app.names_entry_tab3.configure.assert_called_with(state=pdf_generator.tk.NORMAL)

    def test_add_to_name_types_at_the_cursor(self):
        app = BulkPDFGenerator.__new__(BulkPDFGenerator)
        app.names_entry_tab3 = mock.MagicMock()
        app.names_combo_tab3 = mock.Mock(get=lambda: '{Surname}')
        app.add_to_file_name()
        app.names_entry_tab3.insert.assert_called_once_with(pdf_generator.tk.INSERT, '{Surname}')
