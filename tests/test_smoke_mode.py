"""Smoke mode (smoke_mode.py): what the build check runs inside the built app.

The pure parts are tested without Tk. The tests that open a window skip where
Tk cannot start (the headless Linux `test` job), like test_startup_smoke.py,
and run on the Windows and macOS CI runners.
"""
import os
import re
import subprocess
import sys
import tempfile
import tkinter as tk
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent.parent))

import smoke_mode  # noqa: E402

SOURCE = (Path(__file__).parent.parent / 'smoke_mode.py').read_text(encoding='utf-8')


class TestRequested(unittest.TestCase):

    def test_off_when_the_variable_is_unset_or_blank(self):
        self.assertFalse(smoke_mode.requested({}))
        self.assertFalse(smoke_mode.requested({smoke_mode.ENV_VAR: ''}))
        self.assertFalse(smoke_mode.requested({smoke_mode.ENV_VAR: '   '}))

    def test_off_when_the_folder_does_not_exist(self):
        with tempfile.TemporaryDirectory() as tmp:
            missing = os.path.join(tmp, 'nope')
            self.assertFalse(smoke_mode.requested({smoke_mode.ENV_VAR: missing}))

    def test_off_when_it_names_a_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            a_file = os.path.join(tmp, 'file.txt')
            Path(a_file).write_text('x')
            self.assertFalse(smoke_mode.requested({smoke_mode.ENV_VAR: a_file}))

    def test_on_for_an_existing_folder(self):
        with tempfile.TemporaryDirectory() as tmp:
            env = {smoke_mode.ENV_VAR: tmp}
            self.assertTrue(smoke_mode.requested(env))
            self.assertEqual(smoke_mode.smoke_dir(env), os.path.abspath(tmp))

    def test_reads_the_real_environment_by_default(self):
        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.dict(os.environ, {smoke_mode.ENV_VAR: tmp}):
                self.assertTrue(smoke_mode.requested())
            with mock.patch.dict(os.environ):
                os.environ.pop(smoke_mode.ENV_VAR, None)
                self.assertFalse(smoke_mode.requested())


class TestMarker(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.ok = Path(self.tmp.name) / 'smoke-ok.txt'
        self.failed = Path(self.tmp.name) / 'smoke-failed.txt'

    def test_success_marker(self):
        path = smoke_mode.write_marker(self.tmp.name)
        self.assertEqual(Path(path), self.ok)
        self.assertEqual(self.ok.read_text(), 'ok\n')
        self.assertFalse(self.failed.exists())

    def test_failure_marker_holds_the_type_name_and_nothing_else(self):
        error = ValueError('Zara Fixture-One 00123 /Users/someone/secret.xlsx')
        smoke_mode.write_marker(self.tmp.name, error)
        self.assertEqual(self.failed.read_text(), 'ValueError\n')
        self.assertFalse(self.ok.exists())

    def test_failure_marker_accepts_a_class(self):
        smoke_mode.write_marker(self.tmp.name, smoke_mode.SmokeTimedOut)
        self.assertEqual(self.failed.read_text(), 'SmokeTimedOut\n')

    def test_a_stale_marker_from_an_earlier_run_is_removed(self):
        smoke_mode.write_marker(self.tmp.name)
        smoke_mode.write_marker(self.tmp.name, RuntimeError('x'))
        self.assertFalse(self.ok.exists())
        smoke_mode.write_marker(self.tmp.name)
        self.assertFalse(self.failed.exists())


class TestFixturesAndChecks(unittest.TestCase):

    def test_invented_form_and_workbook(self):
        from pypdf import PdfReader
        import openpyxl
        with tempfile.TemporaryDirectory() as tmp:
            form = os.path.join(tmp, 'form.pdf')
            book = os.path.join(tmp, 'book.xlsx')
            smoke_mode.build_form(form)
            smoke_mode.build_workbook(book)
            reader = PdfReader(form)
            try:
                self.assertEqual(sorted(reader.get_fields()),
                                 ['Approved', 'Name', 'Student_ID'])
            finally:
                reader.close()
            workbook = openpyxl.load_workbook(book)
            rows = list(workbook.active.iter_rows(values_only=True))
            workbook.close()
            self.assertEqual(list(rows[0]), smoke_mode.HEADERS)
            self.assertEqual(len(rows), 4)
            self.assertEqual(rows[1][1], '00123')   # leading zeros kept as text

    def test_an_empty_output_folder_is_the_wrong_count(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(smoke_mode.SmokeWrongPdfCount):
                smoke_mode.check_outputs(tmp)

    def test_right_count_with_wrong_values_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            for n in range(3):   # three unfilled copies of the form
                smoke_mode.build_form(os.path.join(tmp, f'{n}.pdf'))
            with self.assertRaises(smoke_mode.SmokeWrongPdfValues):
                smoke_mode.check_outputs(tmp)

    def test_expected_values(self):
        self.assertEqual(smoke_mode.expected_values(), [
            ('Ada Fixture-Three', '00789', True),
            ('Mateo Fixture-Two', '00456', False),
            ('Zara Fixture-One', '00123', True),
        ])


class TestRunExits(unittest.TestCase):
    """run() with the window part replaced: markers and exit codes."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        env = mock.patch.dict(os.environ, {smoke_mode.ENV_VAR: self.tmp.name})
        env.start()
        self.addCleanup(env.stop)
        self.codes = []

    def _run(self, outcome):
        with mock.patch.object(smoke_mode, 'execute', outcome), \
             mock.patch.object(smoke_mode.traceback, 'print_exception'):
            smoke_mode.run(object(), object(), exit_process=self.codes.append)

    def test_success_writes_ok_and_exits_0(self):
        self._run(lambda root, app_class, folder: None)
        self.assertEqual(self.codes, [0])
        self.assertEqual(os.listdir(self.tmp.name), ['smoke-ok.txt'])

    def test_a_returned_failure_exits_1(self):
        self._run(lambda root, app_class, folder: smoke_mode.SmokeWrongPdfValues('x'))
        self.assertEqual(self.codes, [1])
        marker = Path(self.tmp.name) / 'smoke-failed.txt'
        self.assertEqual(marker.read_text(), 'SmokeWrongPdfValues\n')

    def test_a_crash_exits_1_with_the_type_only(self):
        def crash(root, app_class, folder):
            raise KeyError('Zara Fixture-One')
        self._run(crash)
        self.assertEqual(self.codes, [1])
        marker = Path(self.tmp.name) / 'smoke-failed.txt'
        self.assertEqual(marker.read_text(), 'KeyError\n')

    def test_without_a_folder_it_exits_1(self):
        with mock.patch.dict(os.environ):
            os.environ.pop(smoke_mode.ENV_VAR, None)
            smoke_mode.run(object(), object(), exit_process=self.codes.append)
        self.assertEqual(self.codes, [1])


class TestSourceRules(unittest.TestCase):

    def test_it_never_imports_pdf_generator(self):
        # In the packaged app pdf_generator.py is __main__; importing it by
        # name would run a second copy of the app module.
        self.assertIsNone(re.search(r'^\s*(import|from)\s+pdf_generator\b', SOURCE, re.M))

    def test_it_has_no_network_code(self):
        for banned in ('urllib', 'http.client', 'socket', 'requests', 'webbrowser', 'ssl'):
            self.assertIsNone(re.search(rf'^\s*(import|from)\s+{re.escape(banned)}\b', SOURCE, re.M),
                              banned)

    def test_it_switches_the_update_check_off(self):
        self.assertIn("_set(patches, app_class, '_maybe_auto_check_update'", SOURCE)

    def test_it_writes_nothing_to_the_log(self):
        self.assertNotIn('.info(', SOURCE)
        self.assertNotIn('.warning(', SOURCE)
        self.assertNotIn('.error(', SOURCE)

    def test_it_has_a_watchdog_within_about_a_minute(self):
        self.assertLessEqual(smoke_mode.WATCHDOG_MS, 60_000)
        self.assertLessEqual(smoke_mode.HARD_LIMIT_S, 90)
        self.assertGreater(smoke_mode.HARD_LIMIT_S * 1000, smoke_mode.WATCHDOG_MS)


# A stand-in app for the failure paths. execute() finds _resolve_data_dir on
# the module the app class lives in, which is this test module.
def _resolve_data_dir():
    raise AssertionError('the real data folder must never be asked for in smoke mode')


class _StuckApp:
    """Builds, then never finishes generating."""

    def __init__(self, root):
        data_dir = _resolve_data_dir()
        self.settings_file = os.path.join(data_dir, 'settings.json')
        self.pdf_template_path = tk.StringVar(root)
        self.excel_file_path = tk.StringVar(root)
        self.output_dir_path = tk.StringVar(root)

    def analyze_pdf_fields(self):
        pass

    def load_data_tab3(self):
        pass

    def start_generation_tab3(self):
        pass

    def generation_complete_tab3(self, *args, **kwargs):
        pass

    def _close_preview_generator(self):
        pass

    def _maybe_auto_check_update(self):
        raise AssertionError('update check ran in smoke mode')


class _BoxApp(_StuckApp):
    """Asks for a message box while loading."""

    def load_data_tab3(self):
        from tkinter import messagebox
        messagebox.showerror('Error', 'never shown')


class _BoxAtStartApp(_StuckApp):

    def __init__(self, root):
        super().__init__(root)
        from tkinter import messagebox
        messagebox.showwarning('Warning', 'never shown')


class _WrongFolderApp(_StuckApp):

    def __init__(self, root):
        super().__init__(root)
        self.settings_file = os.path.expanduser('~/Documents/BulkPDFGenerator/settings.json')


class TestWithAWindow(unittest.TestCase):

    def setUp(self):
        try:
            self.root = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(f"no display for Tk: {exc}")
        self.root.withdraw()
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def tearDown(self):
        try:
            self.root.destroy()
        except tk.TclError:
            pass

    def test_everything_replaced_is_put_back(self):
        import tkinter.messagebox as messagebox
        this_module = sys.modules[__name__]
        before = (this_module._resolve_data_dir, _StuckApp._maybe_auto_check_update,
                  messagebox.showerror, messagebox.askyesno, tk.Misc.wait_window)
        smoke_mode.execute(self.root, _StuckApp, self.tmp.name, watchdog_ms=300)
        after = (this_module._resolve_data_dir, _StuckApp._maybe_auto_check_update,
                 messagebox.showerror, messagebox.askyesno, tk.Misc.wait_window)
        self.assertEqual(before, after)

    def test_a_message_box_fails_the_run_without_showing(self):
        failure = smoke_mode.execute(self.root, _BoxApp, self.tmp.name, watchdog_ms=20_000)
        self.assertIsInstance(failure, smoke_mode.SmokeMessageBoxShown)

    def test_a_message_box_during_start_up_fails_at_once(self):
        failure = smoke_mode.execute(self.root, _BoxAtStartApp, self.tmp.name,
                                     watchdog_ms=20_000)
        self.assertIsInstance(failure, smoke_mode.SmokeMessageBoxShown)

    def test_the_watchdog_ends_a_run_that_never_finishes(self):
        failure = smoke_mode.execute(self.root, _StuckApp, self.tmp.name, watchdog_ms=1500)
        self.assertIsInstance(failure, smoke_mode.SmokeTimedOut)

    def test_data_outside_the_scratch_folder_fails(self):
        failure = smoke_mode.execute(self.root, _WrongFolderApp, self.tmp.name,
                                     watchdog_ms=20_000)
        self.assertIsInstance(failure, smoke_mode.SmokeDataDirNotRedirected)


if __name__ == '__main__':
    unittest.main()


# What main() does once wired (docs/excellence/wiring/D.md), as a script.
MAIN_LIKE = """
import sys, tkinter as tk
sys.path.insert(0, sys.argv[1])
import pdf_generator as pg
import smoke_mode
root = tk.Tk()
pg.resolve_font_family()
pg.apply_dark_theme(root)
if smoke_mode.requested():
    smoke_mode.run(root, pg.BulkPDFGenerator)
sys.exit(7)   # smoke mode was not requested: main() would open the normal window
"""


class TestRealAppInItsOwnProcess(unittest.TestCase):
    """The whole path, exit code included. A subprocess, like test_verify_e2e.py,
    so its themed Tk root and app.log never mix with other tests."""

    def setUp(self):
        try:
            tk.Tk().destroy()
        except tk.TclError as exc:
            self.skipTest(f"no display for Tk: {exc}")
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def _launch(self, env_changes):
        env = dict(os.environ, PYTHONIOENCODING='utf-8')
        env.pop(smoke_mode.ENV_VAR, None)
        env.update(env_changes)
        root_dir = str(Path(__file__).parent.parent)
        return subprocess.run([sys.executable, '-c', MAIN_LIKE, root_dir],
                              capture_output=True, text=True, encoding='utf-8',
                              timeout=150, env=env, cwd=root_dir)

    def test_smoke_run_fills_three_forms_writes_the_marker_and_exits_0(self):
        result = self._launch({smoke_mode.ENV_VAR: self.tmp.name})
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        folder = Path(self.tmp.name)
        self.assertEqual((folder / 'smoke-ok.txt').read_text(), 'ok\n')
        self.assertFalse((folder / 'smoke-failed.txt').exists())
        self.assertEqual(smoke_mode.read_outputs(str(folder / 'output')),
                         smoke_mode.expected_values())
        # The app's own files went to the scratch folder, not ~/Documents.
        self.assertTrue((folder / 'appdata' / 'settings.json').is_file())
        log = (folder / 'appdata' / 'app.log').read_text(encoding='utf-8', errors='replace')
        self.assertIn('BulkPDFGenerator started', log)
        for name, student_id, _approved in smoke_mode.STUDENTS:
            self.assertNotIn(name, log)
            self.assertNotIn(student_id, log)

    def test_without_the_variable_smoke_mode_stays_out_of_the_way(self):
        result = self._launch({})
        self.assertEqual(result.returncode, 7, result.stdout + result.stderr)
        self.assertEqual(os.listdir(self.tmp.name), [])
