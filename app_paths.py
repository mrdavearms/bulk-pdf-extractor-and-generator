"""Where the app keeps its files: bundled resources, the data folder, app.log.

Moved unchanged from pdf_generator.py, which still re-exports every name.
BulkPDFGenerator calls _resolve_data_dir through pdf_generator's own module
global, because the start-up smoke test and scripts/verify_e2e.py patch it
there to stay out of the real Documents folder.
"""

import logging
import os
import sys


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
            import tempfile
            return tempfile.mkdtemp(prefix='BulkPDFGenerator_')


def _setup_app_logging(data_dir: str) -> logging.Logger:
    """Configure a rotating file logger for production diagnostics.

    Logs go to {data_dir}/app.log with a 1MB cap and 3 rotated backups.
    Tkinter callbacks swallow tracebacks silently in a windowed .exe;
    this is the only way a teacher's bug report can include context.
    """
    from logging.handlers import RotatingFileHandler
    log_path = os.path.join(data_dir, 'app.log')
    logger = logging.getLogger('bulk_pdf_generator')
    # Idempotent — skip if a real file handler is already attached.
    # A NullHandler (installed on OSError) is intentionally not treated
    # as "done" so a second call can succeed if the data dir becomes writable.
    if any(isinstance(h, RotatingFileHandler) for h in logger.handlers):
        return logger
    logger.setLevel(logging.INFO)
    try:
        handler = RotatingFileHandler(
            log_path, maxBytes=1_000_000, backupCount=3, encoding='utf-8'
        )
        handler.setFormatter(logging.Formatter(
            '%(asctime)s %(levelname)s %(message)s',
            datefmt='%Y-%m-%d %H:%M:%S',
        ))
        logger.addHandler(handler)
    except OSError:
        # Data dir unwritable — fall back to null handler so log calls
        # don't raise, but we lose diagnostics. Non-fatal.
        logger.addHandler(logging.NullHandler())
    return logger
