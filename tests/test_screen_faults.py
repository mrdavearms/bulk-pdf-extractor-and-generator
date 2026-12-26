"""Screen faults found in the screenshot review of 26 December 2026.

Each is checked through the app's real methods with no window
(tests/_headless.py). Every name here is invented.
"""
from unittest import mock

from tests._headless import Var
from tests.test_s3_home import _home_app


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
