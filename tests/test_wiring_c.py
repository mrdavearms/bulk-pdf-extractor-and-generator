# tests/test_wiring_c.py
"""Stage 2.5 wiring of stream C (start-up, settings, crash capture) and D2.

The modules these call (models, app_paths, diagnostics, updates) have their
own tests. These check that pdf_generator.py really uses them: the app's own
__init__ runs here, with a stand-in for the Tk root and the window building
skipped, so no display is needed.

Every name in this file is invented.
"""
import inspect
import json
import logging
import tkinter as tk
from pathlib import Path
from unittest import mock

import pytest

import diagnostics
import pdf_generator as pg
from models import AppSettings
from tests._headless import Var, make_app, patched_messagebox

INVENTED_NAME = 'Zelda Fixture-Person'


class FakeRoot:
    """What BulkPDFGenerator.__init__ asks of the Tk root, and nothing else."""

    def title(self, _text):
        pass

    def winfo_screenwidth(self):
        return 1440

    def winfo_screenheight(self):
        return 900

    def winfo_fpixels(self, _distance):
        return 96.0

    def geometry(self, _size):
        pass

    def minsize(self, _w, _h):
        pass

    def protocol(self, _name, _callback):
        pass

    def createcommand(self, _name, _callback):
        pass

    def after(self, _delay, _callback=None, *_args):
        pass


def _fake_setup_ui(self):
    """Stands in for the window: just the status bar label."""
    self.status_label = mock.MagicMock()


@pytest.fixture
def start_app(tmp_path):
    """Run the app's real __init__ against a data folder in tmp_path."""
    data_dir = tmp_path / 'appdata'
    data_dir.mkdir()
    patches = [
        mock.patch.object(pg, '_resolve_data_dir', return_value=str(data_dir)),
        mock.patch.object(pg.BulkPDFGenerator, 'setup_ui', _fake_setup_ui),
        mock.patch.object(pg.BulkPDFGenerator, '_load_app_icon', lambda self: None),
        mock.patch.object(tk, 'StringVar', Var),
    ]
    for p in patches:
        p.start()

    def _start():
        return pg.BulkPDFGenerator(FakeRoot())

    _start.data_dir = data_dir
    try:
        yield _start
    finally:
        for p in patches:
            p.stop()
        logger = logging.getLogger('bulk_pdf_generator')
        for handler in list(logger.handlers):
            if str(data_dir) in getattr(handler, 'baseFilename', ''):
                logger.removeHandler(handler)
                handler.close()


def _status_texts(app):
    return [call.kwargs.get('text', '') for call in app.status_label.config.call_args_list]


def _log_text(data_dir):
    for handler in logging.getLogger('bulk_pdf_generator').handlers:
        handler.flush()
    return (Path(data_dir) / 'app.log').read_text(encoding='utf-8')


# ── Start-up with a settings file that is damaged or cannot be opened ────────

class TestStartUpWithADamagedSettingsFile:

    DAMAGED = b'{"templates_directory": "/nowhere", "school_name": "Fixture Valley Coll'

    def test_the_app_still_starts_and_the_original_is_kept(self, start_app):
        settings_file = start_app.data_dir / 'settings.json'
        settings_file.write_bytes(self.DAMAGED)
        app = start_app()
        assert app.settings_load_status == 'repaired'
        assert (start_app.data_dir / 'settings.json.bad').read_bytes() == self.DAMAGED
        # The repaired values were written back as a file that loads cleanly.
        assert AppSettings.load(str(settings_file)).status == 'ok'
        assert Path(app.settings.templates_directory).is_dir()

    def test_the_teacher_is_told_inline_not_in_a_dialog(self, start_app):
        (start_app.data_dir / 'settings.json').write_bytes(self.DAMAGED)
        with patched_messagebox() as boxes:
            app = start_app()
        assert not boxes.mock_calls
        assert _status_texts(app) == [
            "Your settings file was damaged. A copy was kept as settings.json.bad "
            "and the readable settings were restored."]

    def test_logging_starts_before_settings_load(self, start_app):
        (start_app.data_dir / 'settings.json').write_bytes(self.DAMAGED)
        start_app()
        text = _log_text(start_app.data_dir)
        assert 'BulkPDFGenerator started' in text
        assert 'Settings repaired' in text
        assert text.index('BulkPDFGenerator started') < text.index('Settings repaired')
        assert 'Fixture Valley' not in text
        assert str(start_app.data_dir) not in text

    def test_a_good_file_says_nothing(self, start_app):
        good = AppSettings.get_defaults()
        good.school_name = 'Fixture Valley College'
        good.save_to_file(str(start_app.data_dir / 'settings.json'))
        before = (start_app.data_dir / 'settings.json').read_bytes()
        app = start_app()
        assert app.settings_load_status == 'ok'
        assert app.settings.school_name == 'Fixture Valley College'
        assert _status_texts(app) == []
        assert (start_app.data_dir / 'settings.json').read_bytes() == before
        assert 'Settings' not in _log_text(start_app.data_dir)

    @pytest.mark.parametrize('saved', [None, '', 12, 'relative/folder'])
    def test_a_templates_folder_that_cannot_be_used_does_not_stop_start_up(
            self, start_app, saved):
        (start_app.data_dir / 'settings.json').write_text(
            json.dumps({'templates_directory': saved, 'school_name': 'Fixture Valley College'}),
            encoding='utf-8')
        app = start_app()
        assert app.settings.templates_directory == str(start_app.data_dir / 'templates')
        assert Path(app.settings.templates_directory).is_dir()
        assert app.settings.school_name == 'Fixture Valley College'

    def test_a_dead_saved_folder_stays_saved(self, start_app, tmp_path):
        """A network drive that is off today must still be the saved folder."""
        in_the_way = tmp_path / 'a file, not a folder'
        in_the_way.write_text('x', encoding='utf-8')
        dead = str(in_the_way / 'templates')
        settings_file = start_app.data_dir / 'settings.json'
        settings_file.write_text(json.dumps({'templates_directory': dead}), encoding='utf-8')
        app = start_app()
        assert app.settings.templates_directory == str(start_app.data_dir / 'templates')
        assert app.settings.save_to_file(str(settings_file)) is True
        assert json.loads(settings_file.read_text(encoding='utf-8'))['templates_directory'] == dead
        text = _log_text(start_app.data_dir)
        assert 'Saved templates folder could not be used' in text
        assert 'a file, not a folder' not in text


class TestStartUpWithAnUnreadableSettingsFile:

    @pytest.fixture
    def unreadable(self, start_app):
        # A folder where the file should be cannot be opened on any system.
        (start_app.data_dir / 'settings.json').mkdir()
        return start_app

    def test_no_save_is_attempted_at_start_up(self, unreadable):
        with mock.patch.object(AppSettings, 'save_to_file', autospec=True) as save:
            app = unreadable()
        assert app.settings_load_status == 'unreadable'
        assert save.call_count == 0
        assert sorted(p.name for p in unreadable.data_dir.iterdir()) == [
            'app.log', 'settings.json', 'templates']
        assert (unreadable.data_dir / 'settings.json').is_dir()

    def test_the_teacher_is_told_inline(self, unreadable):
        with patched_messagebox() as boxes:
            app = unreadable()
        assert not boxes.mock_calls
        assert _status_texts(app) == [
            "Your settings could not be read just now, so defaults are in use "
            "and nothing will be saved this session."]
        assert 'Settings unreadable' in _log_text(unreadable.data_dir)

    def test_the_daily_update_check_writes_nothing(self, unreadable):
        app = unreadable()
        app._show_startup_update_result({'status': 'up_to_date'})
        assert (unreadable.data_dir / 'settings.json').is_dir()
        assert not list(unreadable.data_dir.glob('*.tmp'))

    def test_the_school_prompt_says_it_was_not_saved(self, unreadable):
        app = unreadable()
        app.root.wait_window = lambda _dialog: None
        dialog = mock.MagicMock(result_name='Fixture Valley College', result_year='2026')
        with mock.patch.object(pg, 'SchoolSetupDialog', return_value=dialog):
            app.prompt_school_setup()
        assert app.settings.school_name == 'Fixture Valley College'
        assert _status_texts(app)[-1] == (
            "School set for this session only (settings could not be saved)")
        assert (unreadable.data_dir / 'settings.json').is_dir()


class TestSchoolPromptSave:

    def test_a_save_that_fails_is_reported_not_raised(self, start_app):
        app = start_app()
        app.root.wait_window = lambda _dialog: None
        dialog = mock.MagicMock(result_name='Fixture Valley College', result_year='2026')
        with mock.patch.object(pg, 'SchoolSetupDialog', return_value=dialog), \
                mock.patch.object(AppSettings, 'save_to_file', side_effect=OSError('disk full')):
            app.prompt_school_setup()
        assert _status_texts(app)[-1] == (
            "School set for this session only (settings could not be saved)")

    def test_a_save_that_works_says_so(self, start_app):
        app = start_app()
        app.root.wait_window = lambda _dialog: None
        dialog = mock.MagicMock(result_name='Fixture Valley College', result_year='2026')
        with mock.patch.object(pg, 'SchoolSetupDialog', return_value=dialog):
            app.prompt_school_setup()
        assert _status_texts(app)[-1] == "School set: Fixture Valley College (2026)"
        saved = json.loads((start_app.data_dir / 'settings.json').read_text(encoding='utf-8'))
        assert saved['school_name'] == 'Fixture Valley College'


# ── D2: the automatic update check can be switched off ───────────────────────

class TestUpdateCheckSwitch:

    def _app(self, enabled):
        app = make_app()
        app._build_info = ('abc1234', '2026-12-25', 'v2.19')
        app.settings = AppSettings.get_defaults()
        app.settings.update_check_enabled = enabled
        return app

    @pytest.mark.parametrize('enabled, started', [(True, 1), (False, 0)])
    def test_the_setting_decides_whether_the_check_runs(self, enabled, started, monkeypatch):
        monkeypatch.delenv('BULKPDF_SMOKE_DIR', raising=False)
        app = self._app(enabled)
        with mock.patch.object(pg.threading, 'Thread') as thread, \
                mock.patch.object(pg, 'check_for_update') as check:
            app._maybe_auto_check_update()
        assert thread.call_count == started
        assert check.call_count == 0     # only ever called on the worker thread


# ── C3: caught errors reach app.log as type names only ───────────────────────

@pytest.fixture
def logged(tmp_path):
    """An app with no window whose logger writes to a file; returns (app, read)."""
    app = make_app()
    logger = logging.getLogger('bulk_pdf_generator.tests.wiring_c')
    logger.propagate = False
    logger.setLevel(logging.INFO)
    handler = logging.FileHandler(tmp_path / 'test.log', encoding='utf-8')
    logger.addHandler(handler)
    app.logger = logger
    app.status_label = mock.MagicMock()

    def read():
        handler.flush()
        return (tmp_path / 'test.log').read_text(encoding='utf-8')

    try:
        yield app, read
    finally:
        logger.removeHandler(handler)
        handler.close()


class TestCallbackErrors:

    def _raise_in_a_callback(self, handler):
        try:
            raise ValueError(f"could not fill the form for {INVENTED_NAME}")
        except ValueError as error:
            handler(type(error), error, error.__traceback__)

    def test_type_name_is_logged_and_the_message_is_not(self, logged):
        app, read = logged
        self._raise_in_a_callback(
            diagnostics.tk_callback_handler(app.logger, on_error=app._callback_failed))
        text = read()
        assert 'Unhandled error in a window callback: ValueError' in text
        assert 'test_wiring_c.py' in text
        assert INVENTED_NAME not in text
        assert 'Zelda' not in text and 'could not fill' not in text

    def test_the_teacher_gets_one_plain_line_and_no_dialog(self, logged):
        app, _read = logged
        with patched_messagebox() as boxes:
            self._raise_in_a_callback(
                diagnostics.tk_callback_handler(app.logger, on_error=app._callback_failed))
        assert not boxes.mock_calls
        assert _status_texts(app) == ["Something went wrong. The details are in app.log."]

    def test_main_installs_the_hooks_before_the_build_check_takes_over(self):
        """smoke_mode.run swaps in its own Tk handler, so ours must be set first."""
        source = inspect.getsource(pg.main)
        install = source.index('diagnostics.install(app_logger())')
        window = source.index('root = tk.Tk()')
        first_handler = source.index(
            'root.report_callback_exception = diagnostics.tk_callback_handler(')
        smoke = source.index('smoke_mode.run(root, BulkPDFGenerator)')
        with_notice = source.index('on_error=app._callback_failed')
        assert install < window < first_handler < smoke < with_notice


class TestCaughtErrorsAreLoggedSafely:

    def test_a_failed_batch(self, logged, tmp_path):
        app, read = logged
        missing = tmp_path / INVENTED_NAME / 'form.pdf'    # the path is in the error text
        posted = []
        app._post_to_ui = lambda *args: posted.append(args)
        app.run_generation_tab3({'output_dir': str(tmp_path), 'excel_path': '',
                                 'pdf_path': str(missing), 'selected_indices': []})
        text = read()
        assert 'Generation batch failed: FileNotFoundError' in text
        assert 'in run_generation_tab3' in text
        assert INVENTED_NAME not in text
        assert posted and posted[0][1] == app._show_generation_error

    def test_a_damaged_template_file(self, logged, tmp_path):
        app, read = logged
        folder = tmp_path / INVENTED_NAME
        folder.mkdir()
        template = folder / 'template.json'
        template.write_text('{"template_name": "Fixture form", "fields": [', encoding='utf-8')
        with patched_messagebox() as boxes:
            app.load_template_config(str(template))
        text = read()
        assert 'Template not loaded (damaged)' in text
        assert INVENTED_NAME not in text
        assert not boxes.mock_calls
        kind, message = app._notices['analyse']
        assert kind == 'error' and message.startswith('The template was not loaded. ')
        assert INVENTED_NAME not in message      # plain words, no path

    def test_any_other_template_failure(self, logged, tmp_path):
        app, read = logged
        with patched_messagebox(), mock.patch.object(
                pg.TemplateConfig, 'from_file',
                side_effect=RuntimeError(f"bad value for {INVENTED_NAME}")):
            app.load_template_config(str(tmp_path / 'template.json'))
        text = read()
        assert 'Load template failed: RuntimeError' in text
        assert INVENTED_NAME not in text

    def test_a_failed_analysis(self, logged, tmp_path):
        app, read = logged
        pdf = tmp_path / 'form.pdf'
        pdf.write_bytes(b'%PDF-1.4')
        app.pdf_template_path.set(str(pdf))
        app.naming_option_var = Var('auto')
        app._close_preview_generator = lambda: None
        with patched_messagebox(), mock.patch.object(
                pg.BulkPDFGenerator, '_compute_analysis',
                side_effect=RuntimeError(f"bad value for {INVENTED_NAME}")):
            app.analyze_pdf_fields()
        text = read()
        assert 'Analyse PDF failed: RuntimeError' in text
        assert INVENTED_NAME not in text

    def test_a_failed_template_save(self, logged):
        app, read = logged

        class Exploding:
            @property
            def field_type(self):
                raise RuntimeError(f"bad value for {INVENTED_NAME}")

        app.analyzed_fields = [Exploding()]
        app.template_name_var.set('Fixture form')
        with patched_messagebox() as boxes:
            app.save_template_config()
        assert not boxes.mock_calls
        assert app._notices['analyse'] == (
            'error', 'The template could not be saved. Check that the templates folder '
                     'can be written to, then try again.')
        text = read()
        assert 'Save template failed: RuntimeError' in text
        assert INVENTED_NAME not in text

    # The except blocks that end a button press. Each must put the safe
    # summary in app.log and must not hand the error itself to the logger.
    HANDLERS = {
        'load_template_config': 'Load template failed: %s',
        'analyze_pdf_fields': 'Analyse PDF failed: %s',
        '_render_preview_at_zoom': 'Zoom render failed: %s',
        'export_mapping_file': 'Export mapping failed: %s',
        'save_template_config': 'Save template failed: %s',
        'load_data_tab3': 'Load data failed: %s',
        'run_generation_tab3': 'Generation batch failed: %s',
    }

    @pytest.mark.parametrize('method', sorted(HANDLERS))
    def test_every_handler_logs_the_safe_summary(self, method):
        source = inspect.getsource(getattr(pg.BulkPDFGenerator, method))
        assert 'crash_summary = diagnostics.safe_summary(' in source
        assert f'"{self.HANDLERS[method]}", crash_summary)' in source

    def test_nothing_hands_a_caught_error_to_the_logger(self):
        source = Path(pg.__file__).read_text(encoding='utf-8')
        assert 'logger.exception(' not in source
        assert 'exc_info=' not in source
