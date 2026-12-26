"""Screen faults found in the screenshot review of 26 December 2026.

Each is checked through the app's real methods with no window
(tests/_headless.py). Every name here is invented.
"""
import inspect
from unittest import mock

import fitz
import pandas as pd
import pytest

import pdf_generator
import widgets
from pdf_generator import BulkPDFGenerator
from theme import COLORS
from tests._headless import build_seven_field_form, make_app
from tests.test_s2_inline_messages import _app, _with_fields
from tests.test_s3_home import _home_app
from tests.test_s4_preflight import CLEAN, MIXED, _loaded_app, _toggle


def _sample_home_app(tmp_path):
    """The Home tab just after "Try it with a sample form"."""
    app = _home_app(tmp_path)
    app._data_dir = str(tmp_path)
    app._generating = app._loading = False
    app.home_steps = {key: {name: mock.MagicMock() for name in
                            ('state', 'help', 'button', 'last_link', 'last_note')}
                      for key in ('form', 'data', 'go')}
    for parts in app.home_steps.values():
        parts['help_text'] = ''
    app.status_strip_home = mock.MagicMock()
    app.home_shortcuts_label = mock.MagicMock()

    def load():
        app.df = [None] * 5
        app._loaded_key = (app.pdf_template_path.get(), app.excel_file_path.get())
    app.load_data_tab3 = load
    app.home_try_sample()
    app._refresh_home()
    return app


class TestSampleNote:

    def test_it_stays_while_the_sample_files_are_chosen(self, tmp_path):
        app = _sample_home_app(tmp_path)
        assert 'invented' in app._home_note[1]
        app.status_strip_home.pack_forget.assert_not_called()

    def test_another_form_clears_it(self, tmp_path):
        app = _sample_home_app(tmp_path)
        app.pdf_template_path.set(str(tmp_path / 'Real form.pdf'))
        app._refresh_home()
        assert app._home_note == ('info', '')
        assert 'home' not in app._notices
        app.status_strip_home.pack_forget.assert_called_once_with()

    def test_another_spreadsheet_clears_it(self, tmp_path):
        app = _sample_home_app(tmp_path)
        app.excel_file_path.set(str(tmp_path / 'Real students.xlsx'))
        app._refresh_home()
        assert app._home_note == ('info', '')
        app.status_strip_home.pack_forget.assert_called_once_with()


def _analysed_app(tmp_path):
    """The Analyse tab after a good form, about to be given a bad one."""
    app = _app(tmp_path)
    _with_fields(app, tmp_path)
    app.fields_tree = mock.MagicMock()
    return app


def _assert_cleared(app):
    assert app.analyzed_fields == []
    assert app._analyzed_pdf_path is None
    assert app.current_template is None
    app.display_analyzed_fields.assert_called()
    app.stats_label.config.assert_called_with(text="No form has been analysed yet.")
    for label in (app.header_status, app.status_template):
        label.config.assert_called_with(text="No form analysed yet")


class TestFailedAnalysis:

    def test_a_missing_pdf_clears_the_old_form(self, tmp_path):
        app = _analysed_app(tmp_path)
        app.pdf_template_path.set(str(tmp_path / 'gone.pdf'))
        app.analyze_pdf_fields()
        _assert_cleared(app)
        app.update_status.assert_called_with("The PDF form could not be found", 'error')

    def test_an_unreadable_pdf_clears_the_old_form(self, tmp_path):
        app = _analysed_app(tmp_path)
        bad = tmp_path / 'bad.pdf'
        bad.write_bytes(b'not a pdf')
        app.pdf_template_path.set(str(bad))
        app.analyze_pdf_fields()
        _assert_cleared(app)
        assert app.update_status.call_args[0][1] == 'error'

    def test_a_form_with_no_fields_clears_the_old_header(self, tmp_path):
        app = _analysed_app(tmp_path)
        flat = tmp_path / 'flat.pdf'
        doc = fitz.open()
        doc.new_page()
        doc.save(str(flat))
        doc.close()
        app.pdf_template_path.set(str(flat))
        app.analyze_pdf_fields()
        assert app.analyzed_fields == []
        app.status_template.config.assert_called_with(text="No form analysed yet")
        assert app.update_status.call_args[0][1] == 'error'

    def test_the_generate_tab_clears_it_too(self, tmp_path):
        app = _analysed_app(tmp_path)
        app.generate_btn_tab3 = mock.MagicMock()
        app._form_unusable_tab3("This PDF could not be read.", "The PDF could not be read")
        _assert_cleared(app)
        assert app._notices['analyse'] == ('error', "This PDF could not be read.")


class TestAnalyseBanner:

    def test_reading_the_form_from_home_or_generate_updates_it(self, tmp_path):
        app = _app(tmp_path)
        app._notices = {'analyse': ('info', 'Choose a PDF form, then press Analyse Fields.')}
        pdf = tmp_path / 'Camp Form.pdf'
        build_seven_field_form(str(pdf))
        app.pdf_template_path.set(str(pdf))
        app.generate_btn_tab3 = mock.MagicMock()
        with mock.patch.object(pdf_generator, 'PreviewRenderer'), \
                mock.patch.object(pdf_generator, 'VisualPreviewGenerator'):
            assert app._analyse_for_generate(str(pdf))
        assert app._notices['analyse'] == (
            'success', "Found 7 fields in Camp Form.pdf. Check them below, then go to "
                       "Map Fields or Generate PDFs.")

    def test_loading_a_saved_template_updates_it_too(self):
        source = inspect.getsource(BulkPDFGenerator.load_template_config)
        assert 'self._say_analysed(' in source


class TestConfirmStep:

    # One row with a value cut off, one with no surname (a critical field).
    ROWS = (MIXED.split('\n')[0] + '\n'
            + 'Reed-Fixture,00456,01/01/2011,9,No,NSW,TOOLONG99\n'
            + ',00789,31/12/2011,9,Yes,QLD,QQ11RR\n'
            + 'Quill-Fixture,00123,21/04/2010,9,Yes,VIC,AB12CD\n')

    def _asked(self, tmp_path):
        app = _loaded_app(tmp_path, self.ROWS)
        app.generate_btn_tab3.reset_mock()
        app.start_generation_tab3()
        return app

    def test_every_problem_row_is_counted(self, tmp_path):
        app = self._asked(tmp_path)
        assert app._strip_state[1] == (
            "2 rows have problems that will change what is printed. Generate anyway?")

    def test_go_back_is_the_one_filled_button(self, tmp_path):
        app = self._asked(tmp_path)
        assert [label for label, _ in app._strip_buttons] == [
            'Generate anyway', 'Go back and fix the rows']
        assert app._strip_primary == 1
        app.generate_btn_tab3.config.assert_called_with(
            state='disabled', bootstyle='outline-primary')
        # Clicking a row must not bring the button back while asking.
        app.update_selection_count_tab3()
        assert app.generate_btn_tab3.config.call_args.kwargs['state'] == 'disabled'

    def test_going_back_restores_the_generate_button(self, tmp_path):
        app = self._asked(tmp_path)
        app.generate_btn_tab3.reset_mock()
        dict(app._strip_buttons)['Go back and fix the rows']()
        assert app._strip_primary is None
        calls = [c.kwargs for c in app.generate_btn_tab3.config.call_args_list]
        assert any(c.get('bootstyle') == 'primary' for c in calls)
        assert calls[-1].get('state') == 'normal'

    def test_the_rows_generated_are_unchanged(self, tmp_path):
        app = self._asked(tmp_path)
        with mock.patch.object(pdf_generator.threading, 'Thread') as thread:
            app.generate_anyway_tab3()
        assert len(thread.call_args.kwargs['args'][0]['selected_indices']) == 3

    def test_the_strip_can_fill_one_of_its_buttons(self):
        source = inspect.getsource(widgets.StatusStrip.show)
        assert "if i == primary:\n                button.configure(bootstyle='primary')" in source


def _status_app(tmp_path, csv_text):
    """A loaded app whose status bar is a stand-in the real code writes to."""
    app = _loaded_app(tmp_path, csv_text)
    del app.update_status          # use the real one
    app.status_label = mock.MagicMock()
    return app


def _bar(app):
    return app.status_label.config.call_args.kwargs['fg']


class TestStatusBarColours:

    @pytest.mark.parametrize('level, colour', [
        ('info', 'text_secondary'), ('success', 'text_secondary'),
        ('warning', 'warning'), ('error', 'error')])
    def test_one_colour_for_each_kind_of_news(self, level, colour):
        app = make_app()
        app.status_label = mock.MagicMock()
        app.update_status('x', level)
        assert _bar(app) == COLORS[colour]

    def test_a_clean_load_is_neutral(self, tmp_path):
        app = _status_app(tmp_path, CLEAN)
        app._show_load_summary_tab3()
        assert _bar(app) == COLORS['text_secondary']

    def test_a_load_with_rows_to_fix_is_a_warning_not_an_error(self, tmp_path):
        app = _status_app(tmp_path, MIXED)
        app._show_load_summary_tab3()
        assert _bar(app) == COLORS['warning']

    def test_the_load_line_follows_a_later_check(self, tmp_path):
        app = _status_app(tmp_path, CLEAN.replace('VIC', 'Tasmania'))
        app._show_load_summary_tab3()
        assert _bar(app) == COLORS['warning']
        _toggle(app, 2)                      # the row with something to check
        app._recheck_selection_tab3()
        assert app.status_label.config.call_args.kwargs['text'].startswith('Loaded 3 rows')
        assert _bar(app) == COLORS['text_secondary']

    def test_some_fields_left_blank_is_information_on_the_map_tab(self, tmp_path):
        app = _app(tmp_path)
        _with_fields(app, tmp_path)
        app.df = pd.DataFrame({'Surname': ['Quill-Fixture'], 'Student ID': ['00123']})
        app._mapping_edited = mock.MagicMock()
        app.auto_map_all_tab2()
        assert app._notices['map'][0] == 'info'
