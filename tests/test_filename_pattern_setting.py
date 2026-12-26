# tests/test_filename_pattern_setting.py
"""The saved file name pattern: one more optional key in settings.json.

Written only once a teacher has set a pattern, so a file saved with the
standard names has exactly the keys it had before, and a settings.json
written by v2.19 still loads. Every value is invented.
"""
import json
from pathlib import Path

from models import AppSettings

V219 = Path(__file__).parent / 'fixtures' / 'v2_19' / 'settings.json'
GOOD = {
    'templates_directory': '/invented/templates',
    'combed_field_padding': True,
    'combed_field_align': 'right',
    'school_name': 'Fixture Valley College',
    'school_year': '2026',
    'last_update_check': '2026-12-25',
}


class TestTheDefault:

    def test_the_default_is_no_pattern(self):
        assert AppSettings(templates_directory='/x').filename_pattern == ''

    def test_a_file_saved_with_the_default_has_no_filename_pattern_key(self, tmp_path):
        path = tmp_path / 'settings.json'
        assert AppSettings(**GOOD).save_to_file(str(path)) is True
        written = json.loads(path.read_text(encoding='utf-8'))
        assert 'filename_pattern' not in written
        assert written == GOOD                      # the same six keys as v2.19

    def test_going_back_to_the_standard_names_takes_the_key_out_again(self, tmp_path):
        path = tmp_path / 'settings.json'
        settings = AppSettings(**GOOD, filename_pattern='{Surname} {row}')
        settings.save_to_file(str(path))
        assert json.loads(path.read_text(encoding='utf-8'))['filename_pattern'] == '{Surname} {row}'
        settings.filename_pattern = ''
        settings.save_to_file(str(path))
        assert json.loads(path.read_text(encoding='utf-8')) == GOOD


class TestOlderFiles:

    def test_the_v2_19_fixture_still_loads_with_every_value(self):
        before = json.loads(V219.read_text(encoding='utf-8'))
        outcome = AppSettings.load(str(V219))
        assert outcome.status == 'ok'
        assert outcome.dropped == []
        settings = outcome.settings
        for key, value in before.items():
            assert getattr(settings, key) == value, key
        assert settings.filename_pattern == ''
        assert json.loads(settings.to_json()) == before     # and saves back unchanged
        assert AppSettings.from_file(str(V219)) == settings

    def test_no_existing_key_changed(self):
        assert list(json.loads(AppSettings(**GOOD).to_json())) == list(GOOD)


class TestRoundTrip:

    def test_a_pattern_survives_a_save_and_a_load(self, tmp_path):
        path = tmp_path / 'settings.json'
        original = AppSettings(**GOOD, filename_pattern='{Class} - {Surname}, {First Name}')
        original.save_to_file(str(path))
        outcome = AppSettings.load(str(path))
        assert outcome.status == 'ok'
        assert outcome.settings == original
        assert AppSettings.from_json(original.to_json()) == original

    def test_a_pattern_of_the_wrong_kind_falls_back_to_none(self, tmp_path):
        for bad in (7, None, ['{Surname}'], {'a': 1}, True):
            path = tmp_path / 'settings.json'
            path.write_text(json.dumps(dict(GOOD, filename_pattern=bad)), encoding='utf-8')
            outcome = AppSettings.load(str(path))
            assert outcome.status == 'repaired', bad
            assert outcome.dropped == ['filename_pattern']
            assert outcome.settings == AppSettings(**GOOD)
            (tmp_path / 'settings.json.bad').unlink()

    def test_a_blocked_session_does_not_write_the_pattern(self, tmp_path):
        path = tmp_path / 'settings.json'
        settings = AppSettings(**GOOD, filename_pattern='{Surname}')
        settings._save_blocked = True          # as load() sets it
        assert settings.save_to_file(str(path)) is False
        assert not path.exists()
