# tests/test_moved_form.py
"""Finding a PDF form that has been moved since it was last used.

app_paths.find_moved_file looks for a file of the same name in a short list
of folders and nowhere else: never inside sub-folders, never the whole disk.
Temporary folders only; every name is invented.
"""
import json
import os
from unittest import mock

import pytest

import app_paths
from app_paths import find_moved_file, moved_file_folders
from tests._headless import build_seven_field_form
from tests.test_s2_inline_messages import _app
from tests.test_window_review import _no_preview, _template_file
from widgets import elide

# Kept before tests/conftest.py swaps it out.
REAL_HOME_FOLDERS = app_paths.home_folders


def _touch(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b'%PDF-1.4')
    return str(path)


class TestFolders:

    def test_the_places_in_order(self, tmp_path, monkeypatch):
        monkeypatch.setattr(app_paths, 'home_folders', lambda: [str(tmp_path / 'Documents')])
        folders = moved_file_folders(
            template_path=str(tmp_path / 'templates' / 'Camp.json'),
            last_pdf=str(tmp_path / 'forms' / 'Other.pdf'),
            last_data=str(tmp_path / 'before' / 'Year 8 camp.xlsx'),
            last_output_dir=str(tmp_path / 'term 4' / 'Completed Applications'))
        assert folders == [str(tmp_path / name) for name in (
            'templates', 'forms', 'before', 'term 4', 'Documents')]

    def test_the_output_folder_itself_is_not_searched(self, tmp_path):
        # A filled PDF in it can have the blank form's name.
        out = str(tmp_path / 'term 4' / 'Completed Applications') + os.sep
        assert moved_file_folders(last_output_dir=out) == [str(tmp_path / 'term 4')]

    def test_documents_downloads_and_desktop(self, tmp_path, monkeypatch):
        monkeypatch.setattr(app_paths.os.path, 'expanduser', lambda _p: str(tmp_path))
        monkeypatch.delenv('OneDrive', raising=False)
        monkeypatch.delenv('OneDriveCommercial', raising=False)
        home = [str(tmp_path / name) for name in ('Documents', 'Downloads', 'Desktop')]
        assert REAL_HOME_FOLDERS() == home
        drive = tmp_path / 'OneDrive - Invented School'
        monkeypatch.setenv('OneDrive', str(drive))
        assert REAL_HOME_FOLDERS() == home + [str(drive / 'Documents'), str(drive / 'Desktop')]

    def test_blanks_and_repeats_are_left_out(self, tmp_path):
        same = str(tmp_path / 'Year 9 camp.xlsx')
        assert moved_file_folders(template_path=same, last_data=same) == [str(tmp_path)]
        assert moved_file_folders() == []
        assert moved_file_folders(template_path=None, last_data=7) == []

    def test_a_path_that_is_not_a_full_path_is_left_out(self):
        # A bare file name would mean "the folder the app was started from".
        assert moved_file_folders(template_path='camp.json', last_data='camp.xlsx') == []

    @pytest.mark.parametrize('server', [
        '\\\\server\\share\\Camp Form.pdf', '//server/share/Camp Form.pdf',
        ' //server/share/Camp Form.pdf', '\\\\?\\UNC\\server\\share\\Camp Form.pdf'])
    def test_a_servers_path_is_never_touched(self, server, monkeypatch):
        monkeypatch.setattr(app_paths, 'home_folders', lambda: [server])
        assert moved_file_folders(server, server, server, server) == []
        for name in ('scandir', 'stat'):
            monkeypatch.setattr(app_paths.os, name,
                                lambda *a, **k: pytest.fail('the server was asked'))
        monkeypatch.setattr(app_paths.os.path, 'realpath',
                            lambda *a, **k: pytest.fail('the server was asked'))
        assert find_moved_file(server, [server, os.path.dirname(server)]).matches == ()


class TestFind:

    def test_one_match_is_found(self, tmp_path):
        found = _touch(tmp_path / 'now' / 'Camp Form.pdf')
        result = find_moved_file(str(tmp_path / 'gone' / 'Camp Form.pdf'),
                                 [str(tmp_path / 'now'), str(tmp_path / 'empty')])
        assert result.name == 'Camp Form.pdf'
        assert result.matches == (found,)
        assert result.found == found

    def test_the_folders_are_searched_in_the_order_given(self, tmp_path):
        first = _touch(tmp_path / 'a' / 'Camp Form.pdf')
        second = _touch(tmp_path / 'b' / 'Camp Form.pdf')
        result = find_moved_file('/invented/Camp Form.pdf',
                                 [str(tmp_path / 'b'), str(tmp_path / 'a')])
        assert result.matches == (second, first)

    def test_more_than_one_match_is_not_a_find(self, tmp_path):
        _touch(tmp_path / 'a' / 'Camp Form.pdf')
        _touch(tmp_path / 'b' / 'Camp Form.pdf')
        result = find_moved_file('/invented/Camp Form.pdf',
                                 [str(tmp_path / 'a'), str(tmp_path / 'b')])
        assert len(result.matches) == 2
        assert result.found == ''

    def test_no_match(self, tmp_path):
        _touch(tmp_path / 'a' / 'Another Form.pdf')
        result = find_moved_file('/invented/Camp Form.pdf', [str(tmp_path / 'a')])
        assert result.matches == () and result.found == ''
        assert result.name == 'Camp Form.pdf'

    def test_sub_folders_are_never_searched(self, tmp_path):
        _touch(tmp_path / 'a' / 'deeper' / 'Camp Form.pdf')
        _touch(tmp_path / 'a' / 'deeper' / 'still deeper' / 'Camp Form.pdf')
        assert find_moved_file('/invented/Camp Form.pdf', [str(tmp_path / 'a')]).matches == ()

    def test_parent_folders_are_never_searched(self, tmp_path):
        _touch(tmp_path / 'Camp Form.pdf')
        (tmp_path / 'a').mkdir()
        assert find_moved_file('/invented/Camp Form.pdf', [str(tmp_path / 'a')]).matches == ()

    def test_only_the_listed_folders_are_read(self, tmp_path, monkeypatch):
        _touch(tmp_path / 'a' / 'Camp Form.pdf')
        (tmp_path / 'b').mkdir()
        read = []
        real_scandir = os.scandir

        def recording(path='.'):
            read.append(str(path))
            return real_scandir(path)
        monkeypatch.setattr(app_paths.os, 'scandir', recording)
        monkeypatch.setattr(app_paths.os, 'walk',
                            lambda *a, **k: pytest.fail('a folder tree was walked'))
        monkeypatch.setattr(app_paths.os, 'listdir',
                            lambda *a, **k: pytest.fail('listdir was used'))
        find_moved_file('/invented/Camp Form.pdf', [str(tmp_path / 'a'), str(tmp_path / 'b')])
        assert read == [str(tmp_path / 'a'), str(tmp_path / 'b')]

    def test_a_folder_with_that_name_is_not_a_match(self, tmp_path):
        (tmp_path / 'a' / 'Camp Form.pdf').mkdir(parents=True)
        assert find_moved_file('/invented/Camp Form.pdf', [str(tmp_path / 'a')]).matches == ()

    def test_the_name_matches_whatever_its_case(self, tmp_path):
        found = _touch(tmp_path / 'a' / 'camp form.PDF')
        assert find_moved_file('/invented/Camp Form.pdf', [str(tmp_path / 'a')]).found == found

    def test_a_similar_name_is_not_a_match(self, tmp_path):
        _touch(tmp_path / 'a' / 'Camp Form (1).pdf')
        _touch(tmp_path / 'a' / 'Camp Form.pdf.bak')
        _touch(tmp_path / 'a' / 'My Camp Form.pdf')
        assert find_moved_file('/invented/Camp Form.pdf', [str(tmp_path / 'a')]).matches == ()

    def test_a_path_saved_on_windows_is_understood_on_any_computer(self, tmp_path):
        found = _touch(tmp_path / 'a' / 'Camp Form.pdf')
        result = find_moved_file('C:\\Users\\teacher\\Forms\\Camp Form.pdf',
                                 [str(tmp_path / 'a')])
        assert result.name == 'Camp Form.pdf' and result.found == found

    def test_the_same_folder_listed_twice_is_one_match(self, tmp_path):
        found = _touch(tmp_path / 'a' / 'Camp Form.pdf')
        result = find_moved_file('/invented/Camp Form.pdf',
                                 [str(tmp_path / 'a'), str(tmp_path / 'a') + os.sep,
                                  str(tmp_path / 'b' / '..' / 'a')])
        assert result.matches == (found,)

    def test_the_place_it_was_is_not_offered_back(self, tmp_path):
        # Asked about a file that is in fact still there: it is not "found elsewhere".
        still = _touch(tmp_path / 'a' / 'Camp Form.pdf')
        assert find_moved_file(still, [str(tmp_path / 'a')]).matches == ()

    def test_folders_that_are_missing_or_unreadable_are_skipped(self, tmp_path, monkeypatch):
        found = _touch(tmp_path / 'a' / 'Camp Form.pdf')
        (tmp_path / 'locked').mkdir()
        real_scandir = os.scandir

        def refusing(path='.'):
            if str(path).endswith('locked'):
                raise PermissionError(13, 'not allowed')
            return real_scandir(path)
        monkeypatch.setattr(app_paths.os, 'scandir', refusing)
        result = find_moved_file('/invented/Camp Form.pdf', [
            str(tmp_path / 'not there'), str(tmp_path / 'locked'), '', None, 7,
            'relative folder', str(tmp_path / 'a' / 'Camp Form.pdf'), str(tmp_path / 'a')])
        assert result.found == found

    def test_nothing_to_look_for_finds_nothing(self, tmp_path):
        _touch(tmp_path / 'a' / 'Camp Form.pdf')
        for old in ('', None, '/', 'C:\\', 7):
            result = find_moved_file(old, [str(tmp_path / 'a')])
            assert result.matches == () and result.found == ''

    def test_it_never_raises_and_never_logs(self):
        import inspect
        source = inspect.getsource(find_moved_file) + inspect.getsource(moved_file_folders)
        assert 'logger' not in source and 'logging' not in source
        assert 'os.walk' not in source and 'rglob' not in source and '**' not in source


# ── The question on screen ───────────────────────────────────────────────────

def _template(tmp_path, columns=None):
    """A saved template whose PDF, Camp Form.pdf, is not where it says."""
    path = _template_file(tmp_path, tmp_path / 'gone' / 'Camp Form.pdf',
                          columns or {'Surname': 'Surname'})
    return path


def _form_app(tmp_path):
    app = _app(tmp_path)
    app.tab1_page = '.tab1'
    app.shown = []
    real = app._set_strip_tab3

    def recording(kind, text, buttons=(), focus=None, primary=None):
        app.shown.append((kind, text, list(buttons), focus))
        real(kind, text, buttons, focus, primary)
    app._set_strip_tab3 = recording
    return app


def _load(app, template):
    _no_preview(app.load_template_config, str(template))
    return app.shown[-1]


class TestTheQuestion:

    def test_one_match_is_offered_and_not_opened(self, tmp_path):
        app, template = _form_app(tmp_path), _template(tmp_path)
        build_seven_field_form(str(tmp_path / 'Camp Form.pdf'))
        before = template.read_bytes()
        kind, text, buttons, focus = _load(app, template)
        assert kind == 'warning'
        assert text.endswith("Camp Form.pdf, is no longer where it was. Found a form with the "
                             f"same name in {elide(tmp_path.name, 30)}. Use it?")
        assert [label for label, _ in buttons] == ['Use this form', 'Not now']
        assert focus == 1                           # Escape and Return change nothing
        assert app._notices['analyse'] == (kind, text)
        assert app.current_template is None and app.analyzed_fields == []
        assert app.pdf_template_path.get() == ''
        assert template.read_bytes() == before

    def test_use_this_form_loads_it_and_leaves_the_template_file_alone(self, tmp_path):
        app, template = _form_app(tmp_path), _template(tmp_path)
        found = tmp_path / 'Camp Form.pdf'
        build_seven_field_form(str(found))
        before = template.read_bytes()
        _kind, _text, buttons, _focus = _load(app, template)
        _no_preview(buttons[0][1])
        assert app.pdf_template_path.get() == str(found)
        assert app.current_template.pdf_path == str(found)
        assert next(f for f in app.analyzed_fields
                    if f.field_name == 'Surname').excel_column == 'Surname'
        kind, text, buttons, _focus = app.shown[-1]
        assert (kind, buttons) == ('success', [])
        assert f"It is using the form in {elide(tmp_path.name, 30)}. Press Save Template" in text
        assert template.read_bytes() == before
        # Saving keeps the new place, in the same file.
        app.settings.templates_directory = str(tmp_path)
        app.save_template_config()
        assert json.loads(template.read_text())['pdf_path'] == str(found)

    def test_a_different_form_of_the_same_name_is_said_to_be(self, tmp_path):
        app = _form_app(tmp_path)
        template = _template(tmp_path, {'Surname': 'Surname', 'House': 'House', 'Bus': 'Bus'})
        build_seven_field_form(str(tmp_path / 'Camp Form.pdf'))
        _no_preview(_load(app, template)[2][0][1])
        kind, text, _buttons, _focus = app.shown[-1]
        assert kind == 'warning'
        assert "2 matched fields are not in this form, so check it is the right one." in text

    def test_not_now_says_what_to_do_instead(self, tmp_path):
        app, template = _form_app(tmp_path), _template(tmp_path)
        build_seven_field_form(str(tmp_path / 'Camp Form.pdf'))
        _load(app, template)[2][1][1]()
        kind, text, buttons, _focus = app.shown[-1]
        assert (kind, buttons) == ('error', [])
        assert text.endswith("is no longer where it was. Choose the PDF with Browse on the "
                             "Analyse Form tab and press Analyse Fields.")
        assert app.current_template is None

    def test_several_matches_are_listed_to_choose_from(self, tmp_path, monkeypatch):
        app, template = _form_app(tmp_path), _template(tmp_path)
        folders = [tmp_path / 'a' / 'Forms', tmp_path / 'b' / 'Forms']
        for folder in folders:
            folder.mkdir(parents=True)
            build_seven_field_form(str(folder / 'Camp Form.pdf'))
        monkeypatch.setattr(app_paths, 'home_folders', lambda: [str(f) for f in folders])
        _kind, text, buttons, focus = _load(app, template)
        assert "Found forms with the same name in 2 folders." in text
        assert [label for label, _ in buttons] == ['a/Forms', 'b/Forms', 'None of these']
        assert focus == 2
        assert app.current_template is None
        _no_preview(buttons[1][1])
        assert app.pdf_template_path.get() == str(folders[1] / 'Camp Form.pdf')

    def test_no_more_than_three_are_listed_and_the_rest_are_counted(self, tmp_path, monkeypatch):
        app, template = _form_app(tmp_path), _template(tmp_path)
        folders = [tmp_path / name for name in 'abcde']
        for folder in folders:
            _touch(folder / 'Camp Form.pdf')
        monkeypatch.setattr(app_paths, 'home_folders', lambda: [str(f) for f in folders])
        _kind, text, buttons, _focus = _load(app, template)
        assert "in 5 folders. Here are the first 3." in text
        assert len(buttons) == 4

    def test_the_strip_in_view_takes_the_keyboard(self, tmp_path):
        app, template = _form_app(tmp_path), _template(tmp_path)
        build_seven_field_form(str(tmp_path / 'Camp Form.pdf'))
        order = []
        app.status_strip_analyse = mock.MagicMock()
        app.status_strip_analyse.show.side_effect = lambda *a: order.append('analyse')
        app.status_strip_tab3 = mock.MagicMock()
        app.status_strip_tab3.show.side_effect = lambda *a: order.append('generate')
        for page, last in (('.tab1', 'analyse'), ('.tab3', 'generate')):
            app.notebook.select.return_value = page
            order.clear()
            _load(app, template)
            assert order[-1] == last

    def test_no_folder_or_file_name_goes_to_the_log(self, tmp_path, caplog):
        app, template = _form_app(tmp_path), _template(tmp_path)
        app.logger.propagate = True
        build_seven_field_form(str(tmp_path / 'Camp Form.pdf'))
        with caplog.at_level('DEBUG'):
            _no_preview(_load(app, template)[2][0][1])
        assert 'Camp Form' not in caplog.text and tmp_path.name not in caplog.text
