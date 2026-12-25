"""Stream C3: a crash is written to app.log with no student data in it.

What may be logged for an exception: the exception TYPE name and, for each
traceback frame, the file's base name, the line number and the function name.
Never the message, never arguments or local variables, never a full path.
Teachers send app.log with bug reports, and pypdf and pandas messages quote
cell values.

The student below is invented. No Tk: the Tk handler is a plain function and
is called directly.
"""
import importlib.util
import logging
import sys
import textwrap
import threading
from unittest import mock

import pytest

import diagnostics
from app_paths import _setup_app_logging

SECRET = 'Zara Fixture-Quill'
SECRET_PARTS = ('Zara', 'Fixture', 'Quill', 'zara', 'quill')

HELPER_SOURCE = textwrap.dedent('''
    class MarkSheetError(Exception):
        pass


    def read_cell(student_name, folder):
        cell_value = {'Family Name': student_name}
        return cell_value['Given Name ' + student_name]


    def fill_row(student_name, folder):
        output_path = folder + '/' + student_name + '.pdf'
        try:
            read_cell(student_name, folder)
        except KeyError as lookup_error:
            raise MarkSheetError(
                'could not write ' + student_name + ' to ' + output_path) from lookup_error


    def fill_row_without_from(student_name, folder):
        try:
            read_cell(student_name, folder)
        except KeyError:
            raise ValueError('bad value for ' + student_name)
''')


@pytest.fixture
def helper(tmp_path):
    """A module whose own PATH holds the student's name, as a teacher's folder can."""
    folder = tmp_path / SECRET / 'Year 12 forms'
    folder.mkdir(parents=True)
    path = folder / 'marks_helper.py'
    path.write_text(HELPER_SOURCE, encoding='utf-8')
    spec = importlib.util.spec_from_file_location('marks_helper', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.folder = str(folder)
    return module


@pytest.fixture
def app_log(tmp_path):
    """The real app.log set-up, pointed at tmp_path; returns a reader."""
    logger = logging.getLogger('bulk_pdf_generator')
    saved = list(logger.handlers)
    for handler in saved:
        logger.removeHandler(handler)
    data_dir = tmp_path / 'appdata'
    data_dir.mkdir()
    _setup_app_logging(str(data_dir))

    def read():
        for handler in logger.handlers:
            handler.flush()
        return (data_dir / 'app.log').read_text(encoding='utf-8')

    read.logger = logger
    yield read
    for handler in list(logger.handlers):
        logger.removeHandler(handler)
        handler.close()
    for handler in saved:
        logger.addHandler(handler)


@pytest.fixture
def hooks_restored():
    saved = (sys.excepthook, threading.excepthook)
    yield
    diagnostics.uninstall()
    sys.excepthook, threading.excepthook = saved


def _raised(function, *args):
    try:
        function(*args)
    except BaseException as error:      # noqa: BLE001 - the test wants whatever is raised
        return error
    raise AssertionError('nothing was raised')


def _assert_clean(text, tmp_path):
    for part in SECRET_PARTS:
        assert part not in text, text
    assert str(tmp_path) not in text
    assert 'Year 12 forms' not in text
    assert 'could not write' not in text and 'bad value' not in text
    assert 'Given Name' not in text


# ── safe_summary ─────────────────────────────────────────────────────────────

class TestSafeSummary:

    def test_it_names_the_type_and_each_frame(self, helper, tmp_path):
        error = _raised(helper.fill_row, SECRET, helper.folder)
        assert SECRET in str(error)                         # the message really holds the name
        summary = diagnostics.safe_summary(error)
        assert 'MarkSheetError' in summary
        assert 'marks_helper.py:16 in fill_row' in summary
        _assert_clean(summary, tmp_path)

    def test_an_explicit_cause_is_included(self, helper, tmp_path):
        summary = diagnostics.safe_summary(_raised(helper.fill_row, SECRET, helper.folder))
        assert 'caused by KeyError' in summary
        assert 'marks_helper.py:8 in read_cell' in summary
        assert summary.index('MarkSheetError') < summary.index('KeyError')
        _assert_clean(summary, tmp_path)

    def test_an_implicit_context_is_included(self, helper, tmp_path):
        summary = diagnostics.safe_summary(
            _raised(helper.fill_row_without_from, SECRET, helper.folder))
        assert summary.startswith('ValueError')
        assert 'while handling KeyError' in summary
        assert 'marks_helper.py:24 in fill_row_without_from' in summary
        assert 'marks_helper.py:8 in read_cell' in summary
        _assert_clean(summary, tmp_path)

    def test_a_suppressed_context_is_left_out(self):
        def raiser():
            try:
                raise KeyError(SECRET)
            except KeyError:
                raise ValueError(SECRET) from None
        summary = diagnostics.safe_summary(_raised(raiser))
        assert 'ValueError' in summary and 'KeyError' not in summary

    def test_the_frames_include_this_file_by_base_name_only(self, helper):
        summary = diagnostics.safe_summary(_raised(helper.fill_row, SECRET, helper.folder))
        assert 'test_stream_c_diagnostics.py:' in summary
        assert ' in _raised' in summary
        assert '/' not in summary and '\\' not in summary

    def test_library_exceptions_show_their_module(self):
        from pypdf.errors import PdfReadError
        summary = diagnostics.safe_summary(_raised(_raise, PdfReadError(SECRET)))
        assert summary.startswith('pypdf.errors.PdfReadError')
        assert 'Zara' not in summary

    def test_the_message_is_never_even_asked_for(self):
        class Loud(Exception):
            asked = False

            def __str__(self):
                type(self).asked = True
                return SECRET

            __repr__ = __str__

        summary = diagnostics.safe_summary(_raised(_raise, Loud()))
        assert Loud.asked is False
        assert 'Loud' in summary and 'Zara' not in summary

    def test_os_errors_do_not_show_their_file_name(self, tmp_path):
        missing = tmp_path / SECRET / 'results.xlsx'
        error = _raised(open, str(missing))
        assert SECRET in str(error)
        summary = diagnostics.safe_summary(error)
        assert summary.startswith('FileNotFoundError')
        _assert_clean(summary, tmp_path)

    def test_an_exception_that_was_never_raised_has_just_its_type(self):
        assert diagnostics.safe_summary(ValueError(SECRET)) == 'ValueError'

    def test_things_that_are_not_exceptions_do_not_raise(self):
        assert diagnostics.safe_summary(None) == 'no exception'
        assert diagnostics.safe_summary(SECRET) == 'no exception'

    def test_an_odd_class_name_is_cleaned(self):
        odd = type('Bad name: ' + SECRET, (Exception,), {'__module__': 'x/y ' + SECRET})
        summary = diagnostics.safe_summary(_raised(_raise, odd()))
        first_line = summary.splitlines()[0]
        assert ' ' not in first_line and ':' not in first_line and '/' not in first_line

    def test_a_cause_that_points_back_at_itself_stops(self):
        first, second = ValueError(SECRET), KeyError(SECRET)
        first.__cause__, second.__cause__ = second, first
        summary = diagnostics.safe_summary(first)
        assert summary.count('ValueError') == 1 and summary.count('KeyError') == 1

    def test_a_very_long_chain_and_a_very_deep_stack_are_cut_short(self):
        error = None
        for _ in range(50):
            new = ValueError(SECRET)
            new.__cause__ = error
            error = new
        assert len(diagnostics.safe_summary(error).splitlines()) <= diagnostics.MAX_CHAIN + 1

        def recurse(depth):
            if depth == 0:
                raise RuntimeError(SECRET)
            recurse(depth - 1)
        summary = diagnostics.safe_summary(_raised(recurse, 200))
        assert len(summary.splitlines()) <= diagnostics.MAX_FRAMES + 3
        assert 'more frames' in summary
        assert summary.rstrip().endswith('in recurse')      # the newest frames are the ones kept

    def test_an_exception_group_lists_its_members_by_type(self):
        group = ExceptionGroup(SECRET, [ValueError(SECRET), KeyError(SECRET)])
        summary = diagnostics.safe_summary(_raised(_raise, group))
        assert 'ExceptionGroup' in summary and 'ValueError' in summary and 'KeyError' in summary
        assert 'Zara' not in summary


def _raise(error):
    raise error


# ── The three hooks ──────────────────────────────────────────────────────────

class TestMainThreadHook:

    def test_an_uncaught_exception_is_logged_without_the_name(self, helper, app_log, hooks_restored, tmp_path):
        diagnostics.install(app_log.logger)
        error = _raised(helper.fill_row, SECRET, helper.folder)
        with mock.patch.object(sys, '__excepthook__'):      # keep the terminal copy out of the test run
            sys.excepthook(type(error), error, error.__traceback__)
        text = app_log()
        assert 'ERROR' in text
        assert 'MarkSheetError' in text and 'caused by KeyError' in text
        assert 'marks_helper.py:16 in fill_row' in text
        assert 'marks_helper.py:8 in read_cell' in text
        _assert_clean(text, tmp_path)

    def test_the_terminal_still_gets_the_usual_traceback(self, app_log, hooks_restored):
        diagnostics.install(app_log.logger)
        error = _raised(_raise, ValueError('x'))
        with mock.patch.object(sys, '__excepthook__') as usual:
            sys.excepthook(type(error), error, error.__traceback__)
        usual.assert_called_once_with(type(error), error, error.__traceback__)

    def test_ctrl_c_is_not_logged_as_a_crash(self, app_log, hooks_restored):
        diagnostics.install(app_log.logger)
        with mock.patch.object(sys, '__excepthook__'):
            sys.excepthook(KeyboardInterrupt, KeyboardInterrupt(), None)
        assert app_log() == ''

    def test_installing_twice_logs_once(self, app_log, hooks_restored):
        diagnostics.install(app_log.logger)
        diagnostics.install(app_log.logger)
        error = _raised(_raise, ValueError(SECRET))
        with mock.patch.object(sys, '__excepthook__'):
            sys.excepthook(type(error), error, error.__traceback__)
        assert app_log().count('ValueError') == 1

    def test_a_broken_log_cannot_make_the_hook_raise(self, hooks_restored):
        broken = mock.Mock()
        broken.error.side_effect = OSError('disk full')
        diagnostics.install(broken)
        error = _raised(_raise, ValueError(SECRET))
        with mock.patch.object(sys, '__excepthook__'):
            sys.excepthook(type(error), error, error.__traceback__)     # must not raise
        assert broken.error.called

    def test_uninstall_puts_the_old_hooks_back(self, app_log):
        before = (sys.excepthook, threading.excepthook)
        diagnostics.install(app_log.logger)
        assert (sys.excepthook, threading.excepthook) != before
        diagnostics.uninstall()
        assert (sys.excepthook, threading.excepthook) == before


class TestThreadHook:

    def test_an_exception_in_a_worker_thread_is_logged_without_the_name(self, helper, app_log, hooks_restored, tmp_path, capsys):
        diagnostics.install(app_log.logger)
        worker = threading.Thread(target=helper.fill_row, args=(SECRET, helper.folder))
        worker.start()
        worker.join(10)
        capsys.readouterr()
        text = app_log()
        assert 'ERROR' in text and 'thread' in text
        assert 'MarkSheetError' in text and 'caused by KeyError' in text
        assert 'marks_helper.py:16 in fill_row' in text
        _assert_clean(text, tmp_path)

    def test_a_thread_named_after_a_student_is_not_quoted(self, helper, app_log, hooks_restored, tmp_path, capsys):
        diagnostics.install(app_log.logger)
        worker = threading.Thread(target=helper.fill_row, args=(SECRET, helper.folder),
                                  name=f'row for {SECRET}')
        worker.start()
        worker.join(10)
        capsys.readouterr()
        _assert_clean(app_log(), tmp_path)

    def test_a_thread_that_exits_on_purpose_is_not_a_crash(self, app_log, hooks_restored):
        diagnostics.install(app_log.logger)
        worker = threading.Thread(target=_raise, args=(SystemExit(0),))
        worker.start()
        worker.join(10)
        assert app_log() == ''


class TestTkCallbackHandler:

    def test_a_callback_error_is_logged_without_the_name(self, helper, app_log, tmp_path):
        handler = diagnostics.tk_callback_handler(app_log.logger)
        error = _raised(helper.fill_row, SECRET, helper.folder)
        handler(type(error), error, error.__traceback__)     # how Tk calls it
        text = app_log()
        assert 'ERROR' in text and 'window' in text
        assert 'MarkSheetError' in text and 'caused by KeyError' in text
        assert 'marks_helper.py:16 in fill_row' in text
        _assert_clean(text, tmp_path)

    def test_the_app_can_be_told_with_only_the_type_name(self, helper, app_log):
        seen = []
        handler = diagnostics.tk_callback_handler(app_log.logger, on_error=seen.append)
        error = _raised(helper.fill_row, SECRET, helper.folder)
        handler(type(error), error, error.__traceback__)
        assert seen == ['MarkSheetError']

    def test_a_failing_notifier_or_log_cannot_make_it_raise(self, app_log):
        def notifier(_name):
            raise RuntimeError('the status label is gone')
        broken = mock.Mock()
        broken.error.side_effect = OSError('disk full')
        error = _raised(_raise, ValueError(SECRET))
        diagnostics.tk_callback_handler(app_log.logger, on_error=notifier)(
            type(error), error, error.__traceback__)
        diagnostics.tk_callback_handler(broken)(type(error), error, error.__traceback__)

    def test_it_does_not_need_the_hooks_installed(self, app_log):
        assert callable(diagnostics.tk_callback_handler(app_log.logger))


# ── Where the log lines can go ───────────────────────────────────────────────

class TestNoHandlersOnSharedLoggers:

    def test_install_touches_neither_the_root_nor_the_pypdf_logger(self, app_log, hooks_restored):
        root_before = list(logging.getLogger().handlers)
        pypdf_before = list(logging.getLogger('pypdf').handlers)
        diagnostics.install(app_log.logger)
        diagnostics.tk_callback_handler(app_log.logger)
        assert logging.getLogger().handlers == root_before
        assert logging.getLogger('pypdf').handlers == pypdf_before

    def test_the_module_never_asks_for_those_loggers(self):
        import inspect
        source = inspect.getsource(diagnostics)
        assert 'getLogger' not in source          # it only uses the logger it is handed
        assert 'basicConfig' not in source
        assert 'format_exc' not in source and 'print_exc' not in source
        assert 'exc_info' not in source


class TestLogException:

    def test_it_writes_one_line_with_the_place_and_the_summary(self, helper, app_log, tmp_path):
        error = _raised(helper.fill_row, SECRET, helper.folder)
        diagnostics.log_exception(app_log.logger, 'Generation batch failed', error)
        text = app_log()
        assert 'ERROR Generation batch failed: marks_helper.MarkSheetError' in text
        assert 'marks_helper.py:16 in fill_row' in text
        _assert_clean(text, tmp_path)

    def test_it_never_raises(self):
        broken = mock.Mock()
        broken.error.side_effect = OSError('disk full')
        diagnostics.log_exception(broken, 'Zoom render failed', ValueError(SECRET))
        diagnostics.log_exception(None, 'Zoom render failed', ValueError(SECRET))
