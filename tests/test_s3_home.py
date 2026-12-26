# tests/test_s3_home.py
"""Stage 3, step S3: first steps a teacher can follow.

The Home tab is three numbered steps, each with its own button and its state
in words; a first-run card for the school's name (not a pop-up); a button that
makes sample files; and last time's files, offered by name. These tests press
the app's real methods with no window, read the source for the things only a
window can show, and, where there is a display, build the real window on an
empty data folder. Every name is invented.
"""
import ast
import inspect
import logging
import os
import re
import subprocess
import sys
import tempfile
import tkinter as tk
import traceback
import unittest
from pathlib import Path
from unittest import mock

import pytest

import pdf_generator
import widgets
from models import AppSettings
from pdf_generator import BulkPDFGenerator
from tests._headless import Var, make_app

REPO = Path(__file__).resolve().parent.parent
SHIPPED = ('pdf_generator.py', 'dialogs.py', 'widgets.py', 'markdown_renderer.py')


# ── Words a teacher reads ────────────────────────────────────────────────────

def _strings(path):
    """Every string in a source file that is not a docstring, with its line."""
    tree = ast.parse(Path(path).read_text(encoding='utf-8'))
    docstrings = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            body = node.body
            if body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant) \
                    and isinstance(body[0].value.value, str):
                docstrings.add(id(body[0].value))
    return [(node.lineno, node.value) for node in ast.walk(tree)
            if isinstance(node, ast.Constant) and isinstance(node.value, str)
            and id(node) not in docstrings]


# What the teacher must no longer read, and what replaced it.
OLD_WORDS = [
    (re.compile(r'\bAnalyz'), '"Analyse", Australian spelling'),
    (re.compile(r'\bTab [0-9]\b'), "the tab's name"),
    (re.compile(r'Excel Data File'), '"Spreadsheet"'),
    (re.compile(r'PDF Template'), '"PDF form"'),
    (re.compile(r'Getting Started'), '"Home" and "How it works"'),
    (re.compile(r'[\u2713\u2717\u2715\u26a0\u2192\u2190\u25b6\u25bc\U0001F300-\U0001FAFF]'),
     'words, not a symbol or an emoji'),
]


@pytest.mark.parametrize('name', SHIPPED)
def test_no_old_word_is_left_in_what_the_app_says(name):
    found = [f"{name}:{line}: {text[:60]!r} (use {instead})"
             for line, text in _strings(REPO / name)
             for pattern, instead in OLD_WORDS if pattern.search(text)]
    assert found == []


def test_the_help_text_uses_the_same_words():
    text = (REPO / 'getting_started.md').read_text(encoding='utf-8')
    found = [f"{pattern.pattern} (use {instead})"
             for pattern, instead in OLD_WORDS if pattern.search(text)]
    assert found == []
    assert text.startswith('# How it works')


# Buttons, tabs and labels the help text names in bold. Each must be on a
# screen word for word, or the help sends the teacher looking for something
# that is not there.
NAMED_IN_HELP = [
    'Home', 'Analyse Form', 'Map Fields', 'Generate PDFs', 'About',
    'Try it with a sample form', 'Analyse Fields', 'Save Template',
    'Export Mapping File', 'Output folder', 'Open Output Folder',
    'Also make one combined PDF for printing', 'Go back and fix the rows', 'Cancel',
]


@pytest.mark.parametrize('name', NAMED_IN_HELP)
def test_the_help_text_names_things_that_exist(name):
    text = (REPO / 'getting_started.md').read_text(encoding='utf-8')
    source = (REPO / 'pdf_generator.py').read_text(encoding='utf-8')
    assert f'**{name}**' in text, "the help text no longer names this: update the list"
    assert name in source


def test_tab_labels():
    source = inspect.getsource(BulkPDFGenerator.setup_ui)
    labels = re.findall(r'self\.notebook\.add\([^)]*text="\s*([^"]*?)\s*"', source)
    assert labels == ['Home', '1  Analyse Form', '2  Map Fields', '3  Generate PDFs', 'About']


# ── The home screen ──────────────────────────────────────────────────────────

class TestHomeScreenSource:

    def test_three_numbered_steps_each_with_a_button(self):
        source = inspect.getsource(BulkPDFGenerator.setup_tab0_home)
        for key, heading in (('form', "Choose your PDF form"),
                             ('data', "Choose your spreadsheet"),
                             ('go', "Check and create the PDFs")):
            assert f"'{key}'" in source and heading in source, heading
        assert source.count('self._home_step(') == 3

    def test_sample_files_go_under_the_data_folder_on_the_main_thread(self):
        source = inspect.getsource(BulkPDFGenerator.home_try_sample)
        assert "os.path.join(self._data_dir, 'Sample'))" in source
        assert 'sample_files.create_sample(' in source
        assert 'Thread(' not in source
        assert 'invented' in source

    def test_the_school_card_is_not_a_window(self):
        source = inspect.getsource(BulkPDFGenerator._build_school_card)
        assert 'Toplevel' not in source and 'wait_window' not in source
        assert 'grab_set' not in source
        assert '"Not now"' in source and '"Save"' in source
        assert 'Used in the names of the PDF files' in source

    def test_nothing_at_start_up_opens_the_school_dialog(self):
        source = inspect.getsource(BulkPDFGenerator.__init__)
        assert 'prompt_school_setup' not in source
        assert 'SchoolSetupDialog' not in source

    def test_how_it_works_still_renders_the_help_file(self):
        source = inspect.getsource(BulkPDFGenerator._build_help_view)
        assert 'getting_started.md' in source or '_load_getting_started' in source \
            or 'render_markdown' in source


def _home_app(tmp_path, **settings):
    app = make_app()
    app.settings = AppSettings(templates_directory=str(tmp_path / 'templates'), **settings)
    app.settings_file = str(tmp_path / 'settings.json')
    app.update_status = mock.MagicMock()
    app._home_last = {}
    return app


class TestSchoolCard:

    def _card_app(self, tmp_path, name='', year=''):
        app = _home_app(tmp_path)
        app.home_school_name, app.home_school_year = Var(name), Var(year)
        app.home_school_problem = mock.MagicMock()
        app.home_school_name_entry = mock.MagicMock()
        app.header_school = mock.MagicMock()
        app.home_school_card = mock.MagicMock()
        app._home_school_slot = mock.MagicMock()
        app._focus_home = mock.MagicMock()
        app._refresh_home = mock.MagicMock()
        return app

    def test_not_now_is_remembered_and_changes_nothing_else(self, tmp_path):
        app = self._card_app(tmp_path)
        app.school_card_later()
        assert app.settings.school_prompt_shown is True
        assert app.settings.school_name == ''
        saved = AppSettings.from_file(app.settings_file)
        assert saved.school_prompt_shown is True and not saved.school_configured

    def test_save_keeps_the_name_and_year(self, tmp_path):
        app = self._card_app(tmp_path, name='  Fixture Valley College ', year='2027')
        app.school_card_save()
        saved = AppSettings.from_file(app.settings_file)
        assert (saved.school_name, saved.school_year) == ('Fixture Valley College', '2027')
        assert saved.school_prompt_shown is True and saved.school_configured

    def test_save_with_no_name_says_what_to_do_and_keeps_the_card(self, tmp_path):
        app = self._card_app(tmp_path, name='   ')
        app.school_card_save()
        text = app.home_school_problem.config.call_args.kwargs['text']
        assert text == "Enter your school's name, then press Save. Or press Not now."
        assert app.settings.school_prompt_shown is False
        assert not os.path.exists(app.settings_file)

    def test_a_session_that_may_not_save_writes_nothing(self, tmp_path):
        app = self._card_app(tmp_path)
        app.settings._save_blocked = True     # as load() sets it
        app.school_card_later()
        assert not os.path.exists(app.settings_file)


# ── Last time's files ────────────────────────────────────────────────────────

class TestLastTime:

    def test_paths_are_remembered_after_a_load_and_a_batch(self, tmp_path):
        app = _home_app(tmp_path)
        app.pdf_template_path.set(str(tmp_path / 'Camp Form.pdf'))
        app.excel_file_path.set(str(tmp_path / 'Year 9 camp.xlsx'))
        app._remember_paths()
        saved = AppSettings.from_file(app.settings_file)
        assert saved.last_pdf_path == str(tmp_path / 'Camp Form.pdf')
        assert saved.last_data_path == str(tmp_path / 'Year 9 camp.xlsx')
        assert saved.last_output_dir == ''
        app._remember_paths(output_dir=str(tmp_path / 'out'))
        assert AppSettings.from_file(app.settings_file).last_output_dir == str(tmp_path / 'out')

    def test_only_paths_are_stored(self, tmp_path):
        import json
        app = _home_app(tmp_path)
        app.pdf_template_path.set(str(tmp_path / 'Camp Form.pdf'))
        app.excel_file_path.set(str(tmp_path / 'Year 9 camp.xlsx'))
        app._remember_paths(output_dir=str(tmp_path / 'out'))
        written = json.loads(Path(app.settings_file).read_text(encoding='utf-8'))
        fresh = json.loads(AppSettings(templates_directory=str(tmp_path / 'templates')).to_json())
        assert set(written) - set(fresh) == {'last_pdf_path', 'last_data_path', 'last_output_dir'}

    def test_nothing_is_saved_when_the_session_may_not_save(self, tmp_path):
        app = _home_app(tmp_path)
        app.settings._save_blocked = True     # as load() sets it
        app.pdf_template_path.set(str(tmp_path / 'Camp Form.pdf'))
        app._remember_paths()
        assert not os.path.exists(app.settings_file)

    def test_remembering_logs_nothing(self):
        source = inspect.getsource(BulkPDFGenerator._remember_paths)
        assert 'logger' not in source and 'logging' not in source

    def test_a_file_that_has_gone_is_not_filled_in(self, tmp_path):
        form = tmp_path / 'Camp Form.pdf'
        form.write_bytes(b'%PDF-1.4')
        app = _home_app(tmp_path, last_pdf_path=str(form),
                        last_data_path=str(tmp_path / 'Moved away.xlsx'),
                        last_output_dir=str(tmp_path))
        app._read_last_time()
        assert app._home_last == {'form': (str(form), True),
                                  'data': (str(tmp_path / 'Moved away.xlsx'), False),
                                  'go': (str(tmp_path), True)}
        # Reading them fills nothing in: the teacher chooses.
        assert app.pdf_template_path.get() == '' and app.excel_file_path.get() == ''

        app._focus_home = mock.MagicMock()
        app._refresh_home = mock.MagicMock()
        app.home_use_last('data')           # not found: still nothing
        assert app.excel_file_path.get() == ''
        app.home_use_last('form')
        assert app.pdf_template_path.get() == str(form)

    def test_the_words_for_found_and_not_found(self):
        source = inspect.getsource(BulkPDFGenerator._refresh_home)
        assert '''f"Use last time's {what}: {name}"''' in source
        assert '''f"Last time's {what}, {name}, was not found."''' in source

    def test_a_load_and_a_finished_batch_both_remember(self):
        assert 'self._remember_paths()' in inspect.getsource(BulkPDFGenerator.load_data_tab3)
        assert 'self._remember_paths(output_dir=' in inspect.getsource(
            BulkPDFGenerator.generation_complete_tab3)


class TestElide:

    def test_short_text_is_left_alone(self):
        assert widgets.elide('Year 9 camp.xlsx') == 'Year 9 camp.xlsx'

    def test_long_text_keeps_both_ends(self):
        name = 'A very long spreadsheet file name for Year 10 special provision ' \
               'applications semester two final version.xlsx'
        short = widgets.elide(name, 40)
        assert len(short) <= 40 and '\u2026' in short
        assert short.startswith('A very long') and short.endswith('.xlsx')


NO_DISPLAY = 77     # the child's exit code when Tk cannot start


def _run_in_its_own_process(case_name):
    """Run one window-driving TestCase from this file in a fresh Python.

    ttkbootstrap keeps one Style for the life of the process, tied to the
    first Tk root it met, so a second app window in the same process fails.
    tests/test_verify_e2e.py runs its window in a subprocess for the same reason.
    The child also finds out whether there is a display (exit NO_DISPLAY), so
    this process never opens Tk for it.
    """
    env = dict(os.environ, PYTHONIOENCODING='utf-8', PYTHONPATH=str(REPO))
    return subprocess.run([sys.executable, str(Path(__file__).resolve()), case_name],
                          capture_output=True, text=True, encoding='utf-8',
                          timeout=180, env=env, cwd=str(REPO))


# ── The real window, where there is a display ────────────────────────────────

class TestFirstRunWindow(unittest.TestCase):
    """An empty data folder: the first thing a new teacher sees."""

    def test_first_run_shows_the_card_and_the_steps_and_no_window_opens(self):
        result = _run_in_its_own_process('FirstRunWindow')
        if result.returncode == NO_DISPLAY:
            self.skipTest("no display for Tk")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


class FirstRunWindow(unittest.TestCase):
    """The window itself. Run by the test above, in a process of its own."""

    __test__ = False        # not collected by pytest: see _run_in_its_own_process

    def setUp(self):
        try:
            self.root = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(f"no display for Tk: {exc}")
        self.errors = []
        self.root.report_callback_exception = (
            lambda *exc: self.errors.append(''.join(traceback.format_exception(*exc))))
        self.data_dir = tempfile.TemporaryDirectory()

    def tearDown(self):
        # The app closes the form it has open when its window is closed. The
        # test destroys the window directly, so it does that step itself:
        # Windows will not delete a folder that holds an open file.
        app = getattr(self, 'app', None)
        if app is not None:
            app._close_preview_generator()
        try:
            self.root.destroy()
        except tk.TclError:
            pass
        logger = logging.getLogger('bulk_pdf_generator')
        for handler in list(logger.handlers):
            if self.data_dir.name in getattr(handler, 'baseFilename', ''):
                logger.removeHandler(handler)
                handler.close()
        self.data_dir.cleanup()

    def test_first_run_shows_the_card_and_the_steps_and_no_window_opens(self):
        import pdf_generator as pg

        def no_modal(*_args, **_kwargs):
            raise AssertionError("a window opened and waited at start-up")

        with mock.patch.object(pg, '_resolve_data_dir', return_value=self.data_dir.name), \
             mock.patch.object(pg.BulkPDFGenerator, '_maybe_auto_check_update', lambda self: None), \
             mock.patch.object(tk.Misc, 'wait_window', no_modal):
            pg.resolve_font_family()
            pg.apply_dark_theme(self.root)
            app = self.app = pg.BulkPDFGenerator(self.root)
            self.root.geometry('1000x648')
            self.root.update()

            # The Home tab is in front, with the school card and three steps.
            self.assertEqual(app.notebook.index(app.notebook.select()), 0)
            self.assertTrue(app.home_school_save_btn.winfo_exists())
            self.assertEqual(sorted(app.home_steps), ['data', 'form', 'go'])
            self.assertEqual(str(app.home_steps['go']['button'].cget('state')), 'disabled')
            self.assertIn('Not ready yet', app.home_steps['go']['state'].cget('text'))
            self.assertIn('Choose your PDF form', app.home_steps['go']['help'].cget('text'))
            self.assertEqual(app.home_steps['form']['state'].cget('text'), 'Not chosen yet.')
            self.assertEqual(
                [w for w in self.root.winfo_children() if isinstance(w, tk.Toplevel)], [])

            # One filled button: the step that comes next.
            styles = {key: str(parts['button'].cget('style'))
                      for key, parts in app.home_steps.items()}
            self.assertFalse('Outline' in styles['form'], styles)
            self.assertTrue('Outline' in styles['data'] and 'Outline' in styles['go'], styles)

            # "Not now" takes the card away and is remembered.
            app.home_school_later_btn.invoke()
            self.root.update()
            self.assertTrue(app.settings.school_prompt_shown)
            self.assertFalse(app.home_school_save_btn.winfo_exists())

            # With the card gone the three steps fit a 1366x768 laptop's
            # window without scrolling. Measured on macOS only: the other
            # systems draw text at their own sizes, which this cannot see.
            if sys.platform == 'darwin':
                self.root.update()
                needed = app.home_view.scrollable_frame.winfo_reqheight()
                room = app.home_view.canvas.winfo_height()
                self.assertLessEqual(needed, room, "Home needs scrolling at 1000x648")

            # "How it works" opens the help text in the same tab, and comes back.
            app.home_help_link.invoke()
            self.root.update()
            self.assertTrue(app.help_view.winfo_ismapped())
            self.assertIn('How it works', app.help_text.get('1.0', '2.0'))
            self.assertEqual(app.notebook.index('end'), 5)      # no sixth tab
            app.help_back_btn.invoke()
            self.root.update()
            self.assertTrue(app.home_view.winfo_ismapped())

            # The sample: files appear, both steps are filled, step 3 is ready.
            app.home_sample_btn.invoke()
            self.root.update()
            sample = os.path.join(self.data_dir.name, 'Sample')
            self.assertTrue(os.path.isdir(sample))
            self.assertTrue(app.pdf_template_path.get().startswith(sample))
            self.assertTrue(app.excel_file_path.get().startswith(sample))
            self.assertEqual(str(app.home_steps['go']['button'].cget('state')), 'normal')
            self.assertEqual(app._home_note[0], 'info')
            self.assertIn('invented', app._home_note[1])
        self.assertEqual(self.errors, [], '\n'.join(self.errors))


if __name__ == '__main__':
    _case = globals()[sys.argv[1]]
    _suite = unittest.defaultTestLoader.loadTestsFromTestCase(_case)
    _result = unittest.TextTestRunner(verbosity=2).run(_suite)
    if _result.skipped and _result.wasSuccessful():
        sys.exit(NO_DISPLAY)
    sys.exit(0 if _result.wasSuccessful() else 1)
