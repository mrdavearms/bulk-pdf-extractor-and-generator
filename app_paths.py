"""Where the app keeps its files: bundled resources, the data folder, app.log.

Moved from pdf_generator.py, which still re-exports every name.
BulkPDFGenerator calls _resolve_data_dir through pdf_generator's own module
global, because the start-up smoke test and scripts/verify_e2e.py patch it
there to stay out of the real Documents folder.

Nothing here may stop the app starting: every function returns something
usable when a folder is missing, read-only or on a drive that is not there.
"""

import logging
import os
import sys
import tempfile
from typing import NamedTuple


def get_resource_path(filename: str) -> str:
    """Return the absolute path to a bundled resource file.

    Works correctly in both normal Python execution and when frozen as a
    PyInstaller single-file executable (where files are extracted to a
    temporary directory referenced by sys._MEIPASS at runtime).
    """
    if getattr(sys, 'frozen', False) and hasattr(sys, '_MEIPASS'):
        return os.path.join(sys._MEIPASS, filename)
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), filename)


def _resolve_data_dir() -> str:
    """Return the app data directory, creating it if needed.

    Tries ~/Documents/BulkPDFGenerator first. If that fails (common on school
    networks where Documents is a network-redirected folder that isn't mounted
    at login time), falls back to %LOCALAPPDATA%/BulkPDFGenerator on Windows,
    or ~/BulkPDFGenerator on other platforms. LOCALAPPDATA is always a local
    path and cannot be redirected by Group Policy.
    """
    primary = os.path.expanduser("~/Documents/BulkPDFGenerator")
    try:
        os.makedirs(primary, exist_ok=True)
        return primary
    except OSError:
        fallback = os.path.join(
            os.environ.get('LOCALAPPDATA', os.path.expanduser('~')),
            'BulkPDFGenerator'
        )
        try:
            os.makedirs(fallback, exist_ok=True)
            return fallback
        except OSError:
            # Last resort: use a temp directory so the app can still launch
            return tempfile.mkdtemp(prefix='BulkPDFGenerator_')


def _is_full_local_path(path: str, pathmod=os.path) -> bool:
    """True if ``path`` is a complete path on this kind of computer.

    A settings file synced between a teacher's two computers carries the
    other one's folder. On a Mac, ``C:/Users/...`` is a RELATIVE path, and
    os.makedirs would quietly build a ``C:`` folder inside whatever folder the
    app was started from. On Windows a path must name its drive or server.
    """
    if not pathmod.isabs(path):
        return False
    if pathmod.sep == '\\':
        return bool(pathmod.splitdrive(path)[0])
    return True


class TemplatesDir(NamedTuple):
    """What usable_templates_dir chose."""
    path: str
    # 'configured' the saved folder | 'default' the saved folder was the
    # Documents default, which lives in the data folder | 'fallback' the saved
    # folder could not be used | 'temporary' nor could the data folder
    reason: str


def usable_templates_dir(configured, data_dir) -> TemplatesDir:
    """Return a templates folder that exists, and why it was chosen. Never raises.

    ``configured`` is ``settings.templates_directory`` and may be anything a
    damaged or borrowed settings file can hold: null, empty, a number, a
    network path that is not there, a path from another computer. When it
    cannot be used, the folder is ``<data_dir>/templates``.

    The Documents default always follows ``data_dir``: when Documents is a
    network folder that is not mounted, ``_resolve_data_dir`` has already
    fallen back, and trying Documents again would only wait for the same
    time-out a second time.

    ``reason`` 'fallback' or 'temporary' means the saved folder was not used
    and is worth a line in app.log (the reason word only, never the path).
    """
    try:
        fallback = os.path.join(data_dir, 'templates')
    except (TypeError, ValueError):
        fallback = ''

    candidates = []
    docs_default = os.path.expanduser("~/Documents/BulkPDFGenerator/templates")
    is_default = configured == docs_default
    if (isinstance(configured, str) and configured.strip() and '\x00' not in configured
            and not is_default and _is_full_local_path(configured)):
        candidates.append((configured, 'configured'))
    if fallback and '\x00' not in fallback:
        candidates.append((fallback, 'default' if is_default else 'fallback'))
    for candidate, reason in candidates:
        try:
            os.makedirs(candidate, exist_ok=True)
            return TemplatesDir(candidate, reason)
        except (OSError, ValueError):
            continue        # dead drive, no permission, a file in the way

    # Neither could be made. A temporary folder lets the app open; templates
    # saved there are not kept, and the caller can see that from the path.
    last_resort = os.path.join(tempfile.gettempdir(), 'BulkPDFGenerator_templates')
    try:
        os.makedirs(last_resort, exist_ok=True)
    except (OSError, ValueError):
        pass
    return TemplatesDir(last_resort, 'temporary')


def app_logger() -> logging.Logger:
    """The app's own logger, whether or not app.log has been opened yet.

    For installing the crash hooks at the very start of main(): the same
    object later gets its file from _setup_app_logging.
    """
    return logging.getLogger('bulk_pdf_generator')


def _setup_app_logging(data_dir: str) -> logging.Logger:
    """Configure a rotating file logger for production diagnostics.

    Logs go to {data_dir}/app.log with a 1MB cap and 3 rotated backups.
    Tkinter callbacks swallow tracebacks silently in a windowed .exe;
    this is the only way a teacher's bug report can include context.

    Needs only the data folder, so it is the first thing start-up does after
    resolving that folder: a failure while loading settings is then on record.
    Never raises. If the folder cannot be written, log calls go nowhere.

    The handler is attached to the app's own logger and nowhere else. Never
    attach one to the root logger or a library's: pypdf's "font not found"
    warning quotes the cell value it could not draw, and app.log holds no
    student data.
    """
    from logging.handlers import RotatingFileHandler
    logger = app_logger()
    # Idempotent — skip if a real file handler is already attached.
    # A NullHandler (installed on failure) is intentionally not treated
    # as "done" so a second call can succeed if the data dir becomes writable.
    if any(isinstance(h, RotatingFileHandler) for h in logger.handlers):
        return logger
    logger.setLevel(logging.INFO)
    try:
        if not isinstance(data_dir, str) or not data_dir.strip():
            raise OSError('no data folder')     # '' would mean "the current folder"
        log_path = os.path.join(data_dir, 'app.log')
        handler = RotatingFileHandler(
            log_path, maxBytes=1_000_000, backupCount=3, encoding='utf-8'
        )
        handler.setFormatter(logging.Formatter(
            '%(asctime)s %(levelname)s %(message)s',
            datefmt='%Y-%m-%d %H:%M:%S',
        ))
        for stale in [h for h in logger.handlers if type(h) is logging.NullHandler]:
            logger.removeHandler(stale)
        logger.addHandler(handler)
    except Exception:
        # Data dir unwritable — fall back to null handler so log calls
        # don't raise, but we lose diagnostics. Non-fatal. Any failure at all
        # is caught: logging must never be the reason the app does not open.
        if not any(type(h) is logging.NullHandler for h in logger.handlers):
            logger.addHandler(logging.NullHandler())
    return logger
