"""Stream C2: app.log can be opened before settings load, and never stops start-up.

``_setup_app_logging`` needs only the data folder, may be called more than
once, and falls back to no file at all when the folder cannot be written.
Nothing a library logs can reach app.log (pypdf's font warning quotes the
cell value it could not draw).

No Tk, nothing outside tmp_path. The name below is invented.
"""
import logging
import os
from logging.handlers import RotatingFileHandler
from unittest import mock

import pytest

import app_paths
from app_paths import _setup_app_logging

SECRET = 'Zara Fixture-Quill'
APP_LOGGER = 'bulk_pdf_generator'


@pytest.fixture
def clean_app_logger():
    """Lend the test the app's logger with no handlers, then put them back."""
    logger = logging.getLogger(APP_LOGGER)
    saved = list(logger.handlers)
    for handler in saved:
        logger.removeHandler(handler)
    yield logger
    for handler in list(logger.handlers):
        logger.removeHandler(handler)
        handler.close()
    for handler in saved:
        logger.addHandler(handler)


def _file_handlers(logger):
    return [h for h in logger.handlers if isinstance(h, RotatingFileHandler)]


class TestLoggingStartsFirst:

    def test_it_needs_only_the_data_folder(self, tmp_path, clean_app_logger):
        logger = _setup_app_logging(str(tmp_path))
        logger.error("Settings could not be read: %s", "PermissionError")
        logger.handlers[0].flush()
        text = (tmp_path / 'app.log').read_text(encoding='utf-8')
        assert 'ERROR Settings could not be read: PermissionError' in text

    def test_location_and_rotation_are_unchanged(self, tmp_path, clean_app_logger):
        logger = _setup_app_logging(str(tmp_path))
        (handler,) = _file_handlers(logger)
        assert handler.baseFilename == os.path.join(str(tmp_path), 'app.log')
        assert handler.maxBytes == 1_000_000
        assert handler.backupCount == 3
        assert handler.encoding == 'utf-8'
        assert logger.name == APP_LOGGER
        assert logger.level == logging.INFO

    def test_calling_it_again_adds_nothing(self, tmp_path, clean_app_logger):
        first = _setup_app_logging(str(tmp_path))
        second = _setup_app_logging(str(tmp_path))
        third = _setup_app_logging(str(tmp_path / 'somewhere else'))
        assert first is second is third
        assert len(first.handlers) == 1
        assert not (tmp_path / 'somewhere else').exists()


class TestFolderThatCannotBeWritten:

    def _unwritable(self, tmp_path):
        blocker = tmp_path / 'not-a-folder'
        blocker.write_text('a file where the data folder should be')
        return {
            'missing folder': str(tmp_path / 'nope' / 'deeper'),
            'a file in its place': str(blocker),
            'null': None,
            'empty': '',
            'a number': 7,
            'NUL in the name': 'bad\x00folder',
        }

    def test_no_case_raises_and_logging_still_works(self, tmp_path, clean_app_logger, monkeypatch):
        monkeypatch.chdir(tmp_path)          # '' means "here": keep that inside tmp_path
        for case, data_dir in self._unwritable(tmp_path).items():
            logger = _setup_app_logging(data_dir)
            assert logger.name == APP_LOGGER, case
            logger.info("still running")     # must not raise
            logger.error("still running")
            assert _file_handlers(logger) == [], case
            for handler in list(logger.handlers):
                logger.removeHandler(handler)
                handler.close()
        assert sorted(p.name for p in tmp_path.iterdir()) == ['not-a-folder']   # no stray app.log

    def test_a_read_only_folder_falls_back_to_no_file(self, tmp_path, clean_app_logger):
        with mock.patch('logging.handlers.RotatingFileHandler.__init__',
                        side_effect=PermissionError(13, 'Permission denied')):
            logger = _setup_app_logging(str(tmp_path))
        logger.warning("still running")
        assert _file_handlers(logger) == []
        assert not (tmp_path / 'app.log').exists()

    def test_an_unexpected_failure_opening_the_file_does_not_stop_the_app(self, tmp_path, clean_app_logger):
        with mock.patch('logging.handlers.RotatingFileHandler.__init__',
                        side_effect=RuntimeError('unexpected')):
            logger = _setup_app_logging(str(tmp_path))
        logger.warning("still running")
        assert _file_handlers(logger) == []

    def test_repeated_failures_do_not_pile_up_handlers(self, tmp_path, clean_app_logger):
        missing = str(tmp_path / 'nope' / 'deeper')
        for _ in range(4):
            logger = _setup_app_logging(missing)
        assert len(logger.handlers) == 1
        assert isinstance(logger.handlers[0], logging.NullHandler)

    def test_a_later_call_can_still_open_the_file(self, tmp_path, clean_app_logger):
        _setup_app_logging(str(tmp_path / 'nope' / 'deeper'))
        logger = _setup_app_logging(str(tmp_path))
        assert len(_file_handlers(logger)) == 1
        logger.info("recovered")
        _file_handlers(logger)[0].flush()
        assert 'recovered' in (tmp_path / 'app.log').read_text(encoding='utf-8')


class TestLibraryLoggersStayOut:

    def test_nothing_is_attached_to_the_root_or_pypdf_loggers(self, tmp_path, clean_app_logger):
        root_before = list(logging.getLogger().handlers)
        pypdf_before = list(logging.getLogger('pypdf').handlers)
        _setup_app_logging(str(tmp_path))
        assert logging.getLogger().handlers == root_before
        assert logging.getLogger('pypdf').handlers == pypdf_before

    def test_a_library_warning_never_reaches_app_log(self, tmp_path, clean_app_logger, capsys):
        logger = _setup_app_logging(str(tmp_path))
        for name in ('pypdf', 'pypdf._writer', 'PIL', 'fitz', 'pandas', 'some.other.library'):
            logging.getLogger(name).warning(
                "Font dictionary for /Helv not found; text %s not drawn", SECRET)
        logging.getLogger().warning("root says %s", SECRET)
        logger.info("the app's own line")
        _file_handlers(logger)[0].flush()
        capsys.readouterr()                  # the library lines went to stderr, not the file
        text = (tmp_path / 'app.log').read_text(encoding='utf-8')
        assert "the app's own line" in text
        assert 'Zara' not in text and 'Quill' not in text
        assert len(text.splitlines()) == 1

    def test_the_handler_sits_on_the_app_logger_only(self, tmp_path, clean_app_logger):
        logger = _setup_app_logging(str(tmp_path))
        (handler,) = _file_handlers(logger)
        holders = [name for name, other in logging.root.manager.loggerDict.items()
                   if isinstance(other, logging.Logger) and handler in other.handlers]
        assert holders == [APP_LOGGER]
        assert handler not in logging.getLogger().handlers


def test_app_paths_still_offers_what_pdf_generator_imports():
    for name in ('get_resource_path', '_resolve_data_dir', '_setup_app_logging'):
        assert callable(getattr(app_paths, name))


def test_app_logger_is_the_logger_that_later_gets_the_file(tmp_path, clean_app_logger):
    early = app_paths.app_logger()
    assert early.name == APP_LOGGER
    assert _setup_app_logging(str(tmp_path)) is early
    assert len(_file_handlers(early)) == 1
