"""The second round of faults from the screenshot review of 26 December 2026.

Checked with no window (tests/_headless.py). Every name here is invented.
"""
import inspect
from unittest import mock

import pytest

import pdf_generator
from pdf_generator import BulkPDFGenerator
from tests._headless import Var, make_app
from tests.test_s4_preflight import CLEAN, MIXED, _loaded_app, _toggle


class TestStoppedRun:

    def _ran(self, tmp_path, stopped_of):
        app = _loaded_app(tmp_path, CLEAN)
        del app.update_status
        app.status_label = mock.MagicMock()
        for name in ('results_frame_tab3', 'progress_var_tab3', 'progress_label_tab3'):
            setattr(app, name, mock.MagicMock())
        app._run_files = {'summary': None, 'combined': None, 'combine_failed': False}
        app._remember_paths = mock.MagicMock()

        def show(*_args, **_kwargs):
            app._results_showing = True
        app._show_results_panel_tab3 = show
        app.generation_complete_tab3(1, str(tmp_path), stopped_of=stopped_of)
        return app

    def _deselect_everything(self, app):
        for row in (2, 3, 4):
            _toggle(app, row)
        app._recheck_selection_tab3()

    def test_a_new_message_clears_the_stopped_run(self, tmp_path):
        app = self._ran(tmp_path, stopped_of=3)
        self._deselect_everything(app)
        assert app._strip_state[1] == "No rows are selected."
        app.results_frame_tab3.pack_forget.assert_called_once_with()
        assert app._results_showing is False
        assert app._status_text == 'Ready'

    def test_a_finished_run_stays_on_screen(self, tmp_path):
        app = self._ran(tmp_path, stopped_of=None)
        self._deselect_everything(app)
        app.results_frame_tab3.pack_forget.assert_not_called()


class TestOneNameForEachKindOfRow:
    """"A problem" changes what is printed; anything else is "to check"."""

    def test_a_blank_identifier_is_something_to_check(self):
        status = BulkPDFGenerator._row_status_text
        assert status(['Surname'], 'warning_row') == 'Check: blank Surname'

    def test_a_row_with_a_problem_too_is_called_a_problem(self):
        status = BulkPDFGenerator._row_status_text
        assert status(['Surname'], 'error_row') == (
            'Problem: see Validation above; blank Surname')

    def test_the_list_points_up_to_the_box(self):
        status = BulkPDFGenerator._row_status_text
        assert status([], 'error_row') == 'Problem: see Validation above'
        assert status([], 'warning_row') == 'Check: see Validation above'

    def test_the_box_and_the_line_under_the_list_match(self, tmp_path):
        app = _loaded_app(tmp_path, MIXED)
        box = app.validation_text_tab3.text
        assert 'To check: 1 row has a blank identifier:\n' in box
        assert ': blank Surname' in box
        assert 'record(s)' not in box and 'critical' not in box
        summary = app.summary_label_tab3.config.call_args.kwargs['text']
        assert summary.endswith('1 has a blank identifier, marked Check or Problem in the list.')


def _mapping_app(unmatched):
    app = make_app()
    names = [f'Field {n}' for n in range(1, 8)]
    app.analyzed_fields = [
        mock.MagicMock(field_name=name, excel_column=None if i < unmatched else 'x')
        for i, name in enumerate(names)]
    app._notices = {}
    return app


class TestUnmatchedFieldsAreNamed:

    def test_one_field(self):
        app = _mapping_app(1)
        app._say_mapping_state()
        assert app._notices['map'][1] == (
            "1 field has no column and will be left blank on the PDF. Not matched: "
            "Field 1. Choose a column beside it if that is not what you want.")

    def test_more_than_three(self):
        app = _mapping_app(5)
        app._say_mapping_state()
        assert 'Not matched: Field 1, Field 2, Field 3 and 2 more.' in app._notices['map'][1]

    @pytest.mark.parametrize('unmatched, ending', [
        (1, "Not matched: Field 1. Choose a column for it, or leave it blank on the PDF."),
        (2, "Not matched: Field 1, Field 2. Choose a column for them, or leave them "
            "blank on the PDF.")])
    def test_after_auto_map(self, unmatched, ending):
        app = _mapping_app(unmatched)
        app._auto_map_fields = app._mapping_edited = mock.MagicMock()
        app.auto_map_all_tab2()
        assert app._notices['map'][1] == (
            f"Matched {7 - unmatched} of 7 fields to a column by name. {ending}")


class TestStaleStatus:

    def _app(self):
        app = make_app()
        app.status_label = mock.MagicMock()
        app._generating = app._loading = False
        app.notebook = mock.MagicMock()
        app.notebook.select.return_value = 'generate'
        app.update_status('Finished: every PDF was created', 'success')
        return app

    def test_another_tab_clears_it(self):
        app = self._app()
        app.notebook.select.return_value = 'analyse'
        app._tab_changed()
        assert app._status_text == 'Ready'

    def test_it_stays_on_its_own_tab(self):
        app = self._app()
        app._tab_changed()
        assert app._status_text == 'Finished: every PDF was created'

    def test_work_still_running_stays(self):
        app = self._app()
        app._generating = True
        app.notebook.select.return_value = 'analyse'
        app._tab_changed()
        assert app._status_text == 'Finished: every PDF was created'

    def test_the_window_uses_it(self):
        source = inspect.getsource(pdf_generator)
        assert "'<<NotebookTabChanged>>', self._tab_changed" in source

    def test_no_old_count_on_the_button_while_another_file_is_read(self, tmp_path):
        app = _loaded_app(tmp_path, CLEAN)
        app.load_btn_tab3 = mock.MagicMock()
        with mock.patch.object(pdf_generator.threading, 'Thread'):
            app._read_in_background_tab3('form.pdf', 'other.csv')
        assert app.generate_btn_tab3.config.call_args.kwargs == {
            'text': 'Generate PDFs', 'state': 'disabled'}
        app._end_loading_tab3()             # the read came to nothing
        assert app.generate_btn_tab3.config.call_args.kwargs == {
            'text': 'Generate 3 PDFs', 'state': 'normal'}


class TestRowsLeftOut:

    def test_an_unticked_row_says_no(self, tmp_path):
        app = _loaded_app(tmp_path, CLEAN)
        _toggle(app, 2)
        included = [row['values'][0] for row in app.tree_tab3.items.values()]
        assert included == ['No', 'Yes', 'Yes']
        app.deselect_all_tab3()
        assert [row['values'][0] for row in app.tree_tab3.items.values()] == ['No'] * 3

    def test_a_failed_load_says_how_many_are_selected(self, tmp_path):
        app = _loaded_app(tmp_path, CLEAN)
        _toggle(app, 2)
        app._load_failed_tab3("The spreadsheet could not be found.")
        assert app._strip_state[1] == ("The spreadsheet could not be found. The rows "
                                       "loaded earlier are still listed: 2 of 3 selected.")

    def test_a_new_list_starts_with_no(self):
        source = inspect.getsource(BulkPDFGenerator.show_preview_tab3)
        assert "values = ('No', excel_row)" in source


def test_the_name_window_button_says_what_it_does():
    import dialogs
    source = inspect.getsource(dialogs.TemplateNameDialog)
    assert '"Cancel", self.on_cancel, "Use this name", self.on_save' in source
    assert '"Analyse"' not in source


class TestEachThingSaidOnce:

    @pytest.mark.parametrize('analysed', [[], ['a field']])
    def test_the_empty_map_tab(self, analysed):
        app = make_app()
        app.analyzed_fields = analysed
        for name in ('_tab2_status_label', '_tab2_file_label', '_clear_mapping_rows',
                     '_set_mapping_buttons', '_notify'):
            setattr(app, name, mock.MagicMock())
        app._refresh_tab2_mappings()
        assert app._tab2_status_label.config.call_args.kwargs['text'] == ''
        assert 'will be listed here' in app._notify.call_args[0][2]

    def test_the_count_line_is_not_under_validation_and_below_at_once(self, tmp_path):
        app = _loaded_app(tmp_path, MIXED)
        app.check_count_strip_tab3 = strip = mock.MagicMock()
        app._validation_scroll_tab3 = mock.MagicMock()
        strip.winfo_manager.return_value = 'pack'
        app._show_load_summary_tab3()
        strip.pack_forget.assert_called_once_with()
        strip.winfo_manager.return_value = ''
        app._set_strip_tab3('info', 'Creating 4 PDFs...')
        assert strip.pack.call_args.kwargs['before'] is app._validation_scroll_tab3

    def test_an_empty_app_says_no_form_in_one_place(self):
        app = make_app()
        for name in ('stats_label', 'header_status', 'status_template',
                     '_close_preview_generator', '_offer_field_type_review'):
            setattr(app, name, mock.MagicMock())
        app._clear_analysis()
        app.header_status.config.assert_called_with(text="No form analysed yet")
        app.status_template.config.assert_called_with(text="")
        app.stats_label.config.assert_called_with(text="")
        source = inspect.getsource(pdf_generator)
        assert source.count('text="No form analysed yet"') == 2    # header: new and cleared
        assert 'No form has been analysed' not in source

    def test_the_school_link_hides_while_the_card_is_open(self):
        assert 'self.header_school.pack_forget()' in inspect.getsource(
            BulkPDFGenerator._build_school_card)
        app = make_app()
        for name in ('settings', 'header_school', 'header_status', 'home_school_card',
                     '_home_school_slot', '_save_settings_quietly'):
            setattr(app, name, mock.MagicMock())
        app._school_card_done()
        app.header_school.pack.assert_called_once_with(anchor='e', before=app.header_status)


def test_a_file_not_found_says_what_to_do():
    app = make_app()
    app._home_sample = None
    app.home_steps = {key: {name: mock.MagicMock() for name in
                            ('state', 'help', 'button', 'last_link', 'last_note')}
                      for key in ('form', 'data', 'go')}
    for parts in app.home_steps.values():
        parts['help_text'] = ''
    app._home_last = {key: ('/gone/Old file', False) for key in ('form', 'data', 'go')}
    app._refresh_home()
    said = {key: parts['last_note'].config.call_args.kwargs['text']
            for key, parts in app.home_steps.items()}
    assert said['form'].endswith('was not found. Press the button on the right to choose it.')
    assert said['data'].endswith('was not found. Press the button on the right to choose it.')
    assert said['go'].endswith('was not found. Choose a folder on the Generate PDFs tab.')


class TestAbout:

    def test_a_local_build_says_dev_once(self):
        line = BulkPDFGenerator._version_line
        assert line(('dev', 'local build', 'dev')) == 'dev  ·  local build'
        assert line(('abc1234', '26 Dec 2026', 'v3.0')) == 'v3.0  ·  abc1234  ·  26 Dec 2026'

    def test_principal_developed_is_said_once_on_each_page(self):
        source = inspect.getsource(pdf_generator)
        assert source.count('Principal-developed') == 2     # About tab and About sheet
        assert 'For educators and school leaders' in source
        assert source.count('self._version_line(') == 2
