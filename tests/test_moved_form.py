# tests/test_moved_form.py
"""Finding a PDF form that has been moved since it was last used.

app_paths.find_moved_file looks for a file of the same name in a short list
of folders and nowhere else: never inside sub-folders, never the whole disk.
Temporary folders only; every name is invented.
"""
import os

import pytest

import app_paths
from app_paths import find_moved_file, moved_file_folders


def _touch(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b'%PDF-1.4')
    return str(path)


class TestFolders:

    def test_the_four_places_in_order(self, tmp_path):
        folders = moved_file_folders(
            current_data=str(tmp_path / 'now' / 'Year 9 camp.xlsx'),
            last_data=str(tmp_path / 'before' / 'Year 8 camp.xlsx'),
            last_output_dir=str(tmp_path / 'term 4' / 'Completed Applications'),
            templates_dir=str(tmp_path / 'templates'))
        assert folders == [str(tmp_path / 'now'), str(tmp_path / 'before'),
                           str(tmp_path / 'term 4'), str(tmp_path / 'templates')]

    def test_the_output_folders_parent_is_used_not_the_folder_itself(self, tmp_path):
        out = str(tmp_path / 'term 4' / 'Completed Applications') + os.sep
        assert moved_file_folders(last_output_dir=out) == [str(tmp_path / 'term 4')]

    def test_blanks_and_repeats_are_left_out(self, tmp_path):
        same = str(tmp_path / 'Year 9 camp.xlsx')
        assert moved_file_folders(current_data=same, last_data=same, last_output_dir='',
                                  templates_dir='   ') == [str(tmp_path)]
        assert moved_file_folders() == []
        assert moved_file_folders(current_data=None, last_data=7) == []

    def test_a_path_that_is_not_a_full_path_is_left_out(self):
        # A bare file name would mean "the folder the app was started from".
        assert moved_file_folders(current_data='camp.xlsx', templates_dir='templates') == []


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
