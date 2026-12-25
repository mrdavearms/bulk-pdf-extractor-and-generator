"""Crash capture for app.log, with no student data.

A windowed .exe or .app has no console, so an unhandled error leaves no trace
unless it is written to app.log. Teachers send that file with bug reports and
it often sits in a synced Documents folder, so what is written is limited to:

* the exception's TYPE name, for the error and for each error it was raised
  from or raised while handling;
* for each traceback frame: the file's base name, the line number and the
  function name.

Never the exception's message, never arguments or local variables, never a
full path. A message can quote a cell value (pypdf and pandas both do) or an
output file name built from a student's name; a path can hold a user name or
a folder named after a student.

The functions here write only to the logger they are handed. This module must
never look a logger up by name or attach a handler to one: anything attached
to the root logger or to a library's logger would let that library's own
messages into app.log.

Use ``log_exception`` (or ``safe_summary``) wherever the app catches an error
and wants it on record. Do not hand a caught error to the logger directly.
"""

import re
import sys
import threading

MAX_FRAMES = 30     # newest frames kept per error
MAX_CHAIN = 6       # errors followed through "caused by" / "while handling"
MAX_GROUP = 5       # members listed for an exception group

_NOT_NAME = re.compile(r'[^A-Za-z0-9_.<>]')
_PATH_SEPARATORS = re.compile(r'[\\/]')

_installed = None   # (previous sys hook, previous threading hook) while installed


def _clean(text, limit=80) -> str:
    """Letters, digits and ``_ . < >`` only: what a Python name can hold."""
    return _NOT_NAME.sub('_', str(text))[:limit]


def _type_name(error_type) -> str:
    """'ValueError', or 'pypdf.errors.PdfReadError' for a library's error."""
    try:
        name = error_type.__qualname__
        module = error_type.__module__
    except Exception:
        return 'UnknownError'
    if module in (None, 'builtins', '__main__'):
        return _clean(name)
    return _clean(f'{module}.{name}', 120)


def _frame_lines(traceback) -> list:
    """One line per frame, oldest first: '  at file.py:12 in function'."""
    frames = []
    seen = 0
    while traceback is not None and seen < 10_000:
        code = traceback.tb_frame.f_code
        base_name = _PATH_SEPARATORS.split(str(code.co_filename))[-1]
        frames.append(f'  at {_clean(base_name)}:{int(traceback.tb_lineno or 0)}'
                      f' in {_clean(code.co_name)}')
        traceback = traceback.tb_next
        seen += 1
    if len(frames) > MAX_FRAMES:
        hidden = len(frames) - MAX_FRAMES
        frames = [f'  ... {hidden} more frames above'] + frames[-MAX_FRAMES:]
    return frames


def safe_summary(error) -> str:
    """Describe an error for app.log: type names and code locations only.

    Example::

        pypdf.errors.PdfReadError
          at pdf_generator.py:3050 in run_generation_tab3
          at generation.py:231 in _generate_single_pdf
        caused by KeyError
          at generation.py:118 in _field_value

    The error's message is never read, so nothing it quotes can be logged.
    Never raises.
    """
    try:
        if not isinstance(error, BaseException):
            return 'no exception'
        lines = []
        seen = set()
        label = ''
        while error is not None:
            if id(error) in seen or len(seen) >= MAX_CHAIN:
                if id(error) not in seen:
                    lines.append('... earlier errors not shown')
                break
            seen.add(id(error))
            lines.append(label + _type_name(type(error)))
            lines.extend(_frame_lines(error.__traceback__))
            members = getattr(error, 'exceptions', None)
            if isinstance(error, BaseExceptionGroup) and isinstance(members, (list, tuple)):
                listed = [_type_name(type(member)) for member in members[:MAX_GROUP]]
                if len(members) > MAX_GROUP:
                    listed.append(f'and {len(members) - MAX_GROUP} more')
                lines.append('  holding ' + ', '.join(listed))
            if error.__cause__ is not None:
                error, label = error.__cause__, 'caused by '
            elif error.__context__ is not None and not error.__suppress_context__:
                error, label = error.__context__, 'while handling '
            else:
                error = None
        return '\n'.join(lines)
    except Exception:
        return 'error (could not be described)'


def log_exception(logger, where: str, error) -> None:
    """Write ``where`` and the safe summary of ``error`` as one ERROR entry.

    ``where`` is fixed wording from the code ("Generation batch failed"),
    never text built from data. Never raises: a full disk must not turn one
    error into two.
    """
    try:
        logger.error("%s: %s", where, safe_summary(error))
    except Exception:
        pass


def _on_main_thread_error(error_type, error, traceback):
    if not issubclass(error_type, (KeyboardInterrupt, SystemExit)):
        log_exception(_installed_logger(), "Unhandled error", _with_traceback(error, traceback))
    # The usual report to stderr still happens: useful in a terminal, and it
    # goes nowhere in a windowed app. It is not app.log.
    try:
        sys.__excepthook__(error_type, error, traceback)
    except Exception:
        pass


def _on_thread_error(args):
    if not issubclass(args.exc_type, SystemExit):
        log_exception(_installed_logger(), "Unhandled error in a background thread",
                      _with_traceback(args.exc_value, args.exc_traceback))
    try:
        threading.__excepthook__(args)
    except Exception:
        pass


def _with_traceback(error, traceback):
    """The error carrying the traceback the hook was given (they can differ)."""
    try:
        if error is not None and traceback is not None and error.__traceback__ is not traceback:
            return error.with_traceback(traceback)
    except Exception:
        pass
    return error


_logger_for_hooks = None


def _installed_logger():
    return _logger_for_hooks


def install(logger) -> None:
    """Send unhandled errors on any thread to ``logger``, safely summarised.

    Sets ``sys.excepthook`` and ``threading.excepthook``. Call it once, as
    soon as the app's logger exists and before the window is built. Tk does
    not use either hook for errors inside its callbacks: also assign
    ``root.report_callback_exception = tk_callback_handler(logger)``.
    Calling it again only changes the logger.
    """
    global _installed, _logger_for_hooks
    _logger_for_hooks = logger
    if _installed is None:
        _installed = (sys.excepthook, threading.excepthook)
        sys.excepthook = _on_main_thread_error
        threading.excepthook = _on_thread_error


def uninstall() -> None:
    """Put back the hooks that were there before install(). For tests."""
    global _installed, _logger_for_hooks
    if _installed is not None:
        sys.excepthook, threading.excepthook = _installed
        _installed = None
    _logger_for_hooks = None


def tk_callback_handler(logger, on_error=None):
    """Return a function for ``root.report_callback_exception``.

    Tk calls it with (type, error, traceback) when a button command, an
    ``after`` callback or an event binding raises. The error is logged with
    the safe summary. ``on_error``, if given, is then called with the bare
    type name ('KeyError') so the app can show a plain inline message; it
    gets nothing else. The returned function never raises.
    """
    def report_callback_exception(error_type, error, traceback):
        log_exception(logger, "Unhandled error in a window callback",
                      _with_traceback(error, traceback))
        if on_error is not None:
            try:
                on_error(_clean(getattr(error_type, '__name__', 'UnknownError')))
            except Exception:
                pass

    return report_callback_exception
