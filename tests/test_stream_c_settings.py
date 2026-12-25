"""Stream C1 and C4: settings.json always loads, and a good file is never lost.

Two different failures are kept apart:

* DAMAGED - the bytes are there but not usable. Keep every field that is
  valid, default the rest, and copy the original bytes to ``settings.json.bad``
  before anything can save over them.
* UNREADABLE RIGHT NOW - the file could not be opened (a synced folder holding
  a lock). Use defaults for this session and never save, copy or rename.

All names, schools and paths are invented. No Tk, nothing outside tmp_path.
"""
import importlib.util
import json
import subprocess
import sys
from pathlib import Path
from unittest import mock

import pytest

from models import AppSettings, LoadOutcome

REPO = Path(__file__).parent.parent

GOOD = {
    'templates_directory': '/invented/templates',
    'combed_field_padding': True,
    'combed_field_align': 'right',
    'school_name': 'Fixture Valley College',
    'school_year': '2027',
    'last_update_check': '2026-12-24',
}


def _write(tmp_path, raw: bytes) -> Path:
    path = tmp_path / 'settings.json'
    path.write_bytes(raw)
    return path


def _bad_files(path: Path):
    return sorted(p.name for p in path.parent.iterdir() if '.bad' in p.name)


def _only_files(path: Path):
    return sorted(p.name for p in path.parent.iterdir())


# ── A good file ──────────────────────────────────────────────────────────────

class TestGoodFile:

    def test_good_file_is_ok_and_untouched(self, tmp_path):
        raw = json.dumps(GOOD, indent=2).encode('utf-8')
        path = _write(tmp_path, raw)
        outcome = AppSettings.load(str(path))
        assert isinstance(outcome, LoadOutcome)
        assert outcome.status == 'ok'
        assert outcome.may_save is True
        assert outcome.settings == AppSettings(**GOOD)
        assert path.read_bytes() == raw
        assert _only_files(path) == ['settings.json']

    def test_missing_file_is_missing_and_may_be_created(self, tmp_path):
        outcome = AppSettings.load(str(tmp_path / 'settings.json'))
        assert outcome.status == 'missing'
        assert outcome.may_save is True
        assert outcome.settings == AppSettings.get_defaults()
        assert list(tmp_path.iterdir()) == []

    def test_unknown_keys_alone_are_not_damage(self, tmp_path):
        """A newer version's file opened by an older one must load quietly.
        So must an old file: v2.x once wrote last_template and show_welcome."""
        data = dict(GOOD, a_future_setting={'x': 1}, last_template=None, show_welcome=True)
        raw = json.dumps(data).encode('utf-8')
        path = _write(tmp_path, raw)
        outcome = AppSettings.load(str(path))
        assert outcome.status == 'ok'
        assert outcome.settings == AppSettings(**GOOD)
        assert path.read_bytes() == raw
        assert _bad_files(path) == []

    def test_utf8_file_with_a_byte_order_mark_is_ok(self, tmp_path):
        """Notepad's "UTF-8 with BOM" loses nothing, so it is not damage."""
        raw = b'\xef\xbb\xbf' + json.dumps(GOOD).encode('utf-8')
        path = _write(tmp_path, raw)
        outcome = AppSettings.load(str(path))
        assert outcome.status == 'ok'
        assert outcome.settings == AppSettings(**GOOD)
        assert _bad_files(path) == []


# ── Damaged: nothing usable ──────────────────────────────────────────────────

NOTHING_USABLE = {
    'empty file': b'',
    'only spaces': b'  \n ',
    'a list': b'[]',
    'null': b'null',
    'a number': b'42',
    'truncated JSON': b'{"templates_directory": "/invented/templates", "school_na',
    'all NUL bytes': b'\x00' * 64,
    'NUL bytes inside': b'{"templates_directory": "/invented\x00/templates", "school_name": "X"}',
    'not JSON at all': b'school_name = Fixture Valley College',
}


class TestDamagedBeyondUse:

    @pytest.mark.parametrize('case', sorted(NOTHING_USABLE))
    def test_defaults_are_used_and_the_bytes_are_kept(self, tmp_path, case):
        raw = NOTHING_USABLE[case]
        path = _write(tmp_path, raw)
        outcome = AppSettings.load(str(path))
        assert outcome.status == 'repaired', case
        assert outcome.settings == AppSettings.get_defaults(), case
        assert outcome.may_save is True, case
        # The original bytes survive twice: in place, and in the .bad copy.
        assert path.read_bytes() == raw, case
        assert _bad_files(path) == ['settings.json.bad'], case
        assert (tmp_path / 'settings.json.bad').read_bytes() == raw, case
        assert outcome.bad_copy == str(tmp_path / 'settings.json.bad')

    def test_saving_afterwards_cannot_destroy_the_original(self, tmp_path):
        raw = NOTHING_USABLE['truncated JSON']
        path = _write(tmp_path, raw)
        outcome = AppSettings.load(str(path))
        outcome.settings.school_name = 'Fixture Valley College'
        assert outcome.settings.save_to_file(str(path)) is True
        assert json.loads(path.read_text(encoding='utf-8'))['school_name'] == 'Fixture Valley College'
        assert (tmp_path / 'settings.json.bad').read_bytes() == raw

    def test_from_file_still_gives_plain_defaults(self, tmp_path):
        """The older entry point keeps its contract and writes nothing."""
        for case, raw in NOTHING_USABLE.items():
            path = _write(tmp_path, raw)
            assert AppSettings.from_file(str(path)) == AppSettings.get_defaults(), case
            assert _only_files(path) == ['settings.json'], case


# ── Damaged: some fields usable ──────────────────────────────────────────────

class TestDamagedInPart:

    def _load(self, tmp_path, data):
        raw = json.dumps(data).encode('utf-8')
        path = _write(tmp_path, raw)
        outcome = AppSettings.load(str(path))
        assert path.read_bytes() == raw
        assert (tmp_path / 'settings.json.bad').read_bytes() == raw
        return outcome

    def test_school_name_null_keeps_everything_else(self, tmp_path):
        outcome = self._load(tmp_path, dict(GOOD, school_name=None))
        assert outcome.status == 'repaired'
        assert outcome.settings == AppSettings(**dict(GOOD, school_name=''))
        assert outcome.dropped == ['school_name']
        assert outcome.settings.school_configured is False     # used to raise AttributeError

    def test_templates_directory_null_keeps_the_school(self, tmp_path):
        outcome = self._load(tmp_path, dict(GOOD, templates_directory=None))
        assert outcome.status == 'repaired'
        default_dir = AppSettings.get_defaults().templates_directory
        assert outcome.settings == AppSettings(**dict(GOOD, templates_directory=default_dir))
        assert outcome.dropped == ['templates_directory']

    def test_templates_directory_missing_keeps_the_school(self, tmp_path):
        data = {k: v for k, v in GOOD.items() if k != 'templates_directory'}
        outcome = self._load(tmp_path, data)
        assert outcome.status == 'repaired'
        assert outcome.settings.school_name == 'Fixture Valley College'
        assert outcome.settings.templates_directory == AppSettings.get_defaults().templates_directory
        assert outcome.dropped == ['templates_directory']

    def test_templates_directory_empty_is_dropped(self, tmp_path):
        outcome = self._load(tmp_path, dict(GOOD, templates_directory='   '))
        assert outcome.dropped == ['templates_directory']
        assert outcome.settings.templates_directory == AppSettings.get_defaults().templates_directory

    def test_a_number_where_text_belongs(self, tmp_path):
        outcome = self._load(tmp_path, dict(GOOD, school_year=2027, last_update_check=20261224))
        assert outcome.status == 'repaired'
        assert outcome.settings == AppSettings(**dict(GOOD, school_year='', last_update_check=''))
        assert outcome.dropped == ['last_update_check', 'school_year']

    def test_text_where_a_switch_belongs(self, tmp_path):
        outcome = self._load(tmp_path, dict(GOOD, combed_field_padding='yes', update_check_enabled=0))
        assert outcome.settings.combed_field_padding is False
        assert outcome.settings.update_check_enabled is True
        assert outcome.dropped == ['combed_field_padding', 'update_check_enabled']

    def test_alignment_must_be_left_or_right(self, tmp_path):
        outcome = self._load(tmp_path, dict(GOOD, combed_field_align='sideways'))
        assert outcome.settings.combed_field_align == 'left'
        assert outcome.dropped == ['combed_field_align']

    def test_lists_and_objects_where_text_belongs(self, tmp_path):
        outcome = self._load(tmp_path, dict(GOOD, school_name=['a'], templates_directory={'x': 1}))
        assert outcome.settings.school_name == ''
        assert outcome.dropped == ['school_name', 'templates_directory']
        assert outcome.settings.school_year == '2027'

    def test_the_detail_names_fields_but_never_their_values(self, tmp_path):
        """The detail line is written to app.log, which teachers send to us."""
        data = dict(GOOD, school_name=['Zara Fixture-Quill'],
                    templates_directory='/Users/zara.fixture-quill/templates', school_year=5)
        outcome = self._load(tmp_path, data)
        assert 'school_name' in outcome.detail
        for secret in ('Zara', 'zara', 'Fixture', '/Users', 'templates/'):
            assert secret not in outcome.detail, outcome.detail
        assert str(tmp_path) not in outcome.detail


class TestOtherEncodings:
    """A file saved by another program in the wrong encoding still holds
    every setting, so they are all kept; the odd bytes go to .bad."""

    def test_utf16_with_a_byte_order_mark(self, tmp_path):
        data = dict(GOOD, school_name='Collège Sainte-Fixture')
        raw = json.dumps(data, ensure_ascii=False).encode('utf-16')
        path = _write(tmp_path, raw)
        outcome = AppSettings.load(str(path))
        assert outcome.status == 'repaired'
        assert outcome.settings == AppSettings(**data)
        assert outcome.dropped == []
        assert path.read_bytes() == raw
        assert (tmp_path / 'settings.json.bad').read_bytes() == raw

    def test_utf16_without_a_byte_order_mark(self, tmp_path):
        raw = json.dumps(GOOD).encode('utf-16-le')
        path = _write(tmp_path, raw)
        outcome = AppSettings.load(str(path))
        assert outcome.status == 'repaired'
        assert outcome.settings == AppSettings(**GOOD)
        assert (tmp_path / 'settings.json.bad').read_bytes() == raw

    def test_cp1252_bytes_that_are_not_utf8(self, tmp_path):
        data = dict(GOOD, school_name='Collège Sainte-Fixture – O’Quill')
        raw = json.dumps(data, ensure_ascii=False).encode('cp1252')
        with pytest.raises(UnicodeDecodeError):
            raw.decode('utf-8')
        path = _write(tmp_path, raw)
        outcome = AppSettings.load(str(path))
        assert outcome.status == 'repaired'
        assert outcome.settings.school_name == 'Collège Sainte-Fixture – O’Quill'
        assert outcome.settings == AppSettings(**data)
        assert path.read_bytes() == raw
        assert (tmp_path / 'settings.json.bad').read_bytes() == raw

    def test_from_file_reads_them_too(self, tmp_path):
        path = _write(tmp_path, json.dumps(GOOD).encode('utf-16'))
        assert AppSettings.from_file(str(path)) == AppSettings(**GOOD)
        assert _only_files(path) == ['settings.json']


class TestBadCopies:

    def test_an_older_bad_copy_is_never_overwritten(self, tmp_path):
        path = _write(tmp_path, b'[]')
        (tmp_path / 'settings.json.bad').write_bytes(b'an earlier damaged file')
        outcome = AppSettings.load(str(path))
        assert (tmp_path / 'settings.json.bad').read_bytes() == b'an earlier damaged file'
        assert (tmp_path / 'settings.json.bad.1').read_bytes() == b'[]'
        assert outcome.bad_copy == str(tmp_path / 'settings.json.bad.1')

        path.write_bytes(b'null')
        outcome = AppSettings.load(str(path))
        assert (tmp_path / 'settings.json.bad.1').read_bytes() == b'[]'
        assert (tmp_path / 'settings.json.bad.2').read_bytes() == b'null'
        assert outcome.bad_copy == str(tmp_path / 'settings.json.bad.2')

    def test_the_same_damage_is_copied_once_however_often_the_app_starts(self, tmp_path):
        path = _write(tmp_path, b'[]')
        first = AppSettings.load(str(path))
        for _ in range(3):
            again = AppSettings.load(str(path))
            assert again.status == 'repaired'
            assert again.bad_copy == first.bad_copy
        assert _bad_files(path) == ['settings.json.bad']

    def test_if_the_copy_cannot_be_made_the_damaged_file_is_not_saved_over(self, tmp_path):
        raw = b'{"school_name": "Fixture Valley College", "school_year": 7}'
        path = _write(tmp_path, raw)
        with mock.patch('models._write_new_file', side_effect=PermissionError('locked')):
            outcome = AppSettings.load(str(path))
        assert outcome.status == 'repaired'
        assert outcome.bad_copy == ''
        assert outcome.settings.school_name == 'Fixture Valley College'
        assert outcome.may_save is False
        assert outcome.settings.save_blocked is True
        assert outcome.settings.save_to_file(str(path)) is False
        assert path.read_bytes() == raw


# ── Unreadable right now ─────────────────────────────────────────────────────

def _open_raises(error):
    """Patch models' open() so reading the settings file raises ``error``."""
    return mock.patch('models.open', side_effect=error, create=True)


class TestUnreadableRightNow:

    @pytest.mark.parametrize('error', [
        PermissionError(13, 'Permission denied'),
        OSError(5, 'Input/output error'),
        TimeoutError('the cloud file provider is not running'),
    ], ids=['permission', 'oserror', 'timeout'])
    def test_defaults_for_this_session_and_nothing_is_touched(self, tmp_path, error):
        raw = json.dumps(GOOD).encode('utf-8')
        path = _write(tmp_path, raw)
        with _open_raises(error):
            outcome = AppSettings.load(str(path))
        assert outcome.status == 'unreadable'
        assert outcome.settings == AppSettings.get_defaults()
        assert outcome.may_save is False
        assert outcome.bad_copy == ''
        assert path.read_bytes() == raw
        assert _only_files(path) == ['settings.json']

    def test_a_later_save_cannot_replace_the_good_file(self, tmp_path):
        """pdf_generator saves settings after the daily update check. With a
        locked file that save would write defaults over the teacher's school."""
        raw = json.dumps(GOOD).encode('utf-8')
        path = _write(tmp_path, raw)
        with _open_raises(PermissionError(13, 'Permission denied')):
            outcome = AppSettings.load(str(path))
        settings = outcome.settings
        assert settings.save_blocked is True
        settings.last_update_check = '2026-12-25'
        assert settings.save_to_file(str(path)) is False
        assert path.read_bytes() == raw
        assert _only_files(path) == ['settings.json']

    def test_a_folder_in_place_of_the_file_is_unreadable_not_damaged(self, tmp_path):
        (tmp_path / 'settings.json').mkdir()
        outcome = AppSettings.load(str(tmp_path / 'settings.json'))
        assert outcome.status == 'unreadable'
        assert outcome.may_save is False
        assert _only_files(tmp_path / 'settings.json') == ['settings.json']

    def test_from_file_still_gives_defaults(self, tmp_path):
        path = _write(tmp_path, json.dumps(GOOD).encode('utf-8'))
        with _open_raises(PermissionError(13, 'Permission denied')):
            assert AppSettings.from_file(str(path)) == AppSettings.get_defaults()

    def test_settings_that_loaded_normally_are_not_blocked(self, tmp_path):
        path = _write(tmp_path, json.dumps(GOOD).encode('utf-8'))
        assert AppSettings.load(str(path)).settings.save_blocked is False
        assert AppSettings.get_defaults().save_blocked is False
        assert AppSettings(templates_directory='/x').save_to_file(str(tmp_path / 'new.json')) is True


# ── A templates folder used for this session only ────────────────────────────

class TestSessionTemplatesDirectory:
    """When the saved folder cannot be used today (a network drive that is
    off, or a path from the teacher's other computer) the app works from a
    fallback, but a save must not replace the saved folder with it."""

    def test_the_fallback_is_used_but_the_saved_folder_is_what_gets_written(self, tmp_path):
        s = AppSettings(**GOOD)
        s.use_templates_directory_for_session(str(tmp_path / 'fallback'))
        assert s.templates_directory == str(tmp_path / 'fallback')
        s.last_update_check = '2026-12-25'
        s.save_to_file(str(tmp_path / 'settings.json'))
        saved = json.loads((tmp_path / 'settings.json').read_text(encoding='utf-8'))
        assert saved['templates_directory'] == '/invented/templates'
        assert saved['last_update_check'] == '2026-12-25'

    def test_a_folder_the_teacher_then_chooses_is_saved(self, tmp_path):
        s = AppSettings(**GOOD)
        s.use_templates_directory_for_session(str(tmp_path / 'fallback'))
        s.templates_directory = '/invented/chosen'
        assert json.loads(s.to_json())['templates_directory'] == '/invented/chosen'


# ── C4: the new optional fields ──────────────────────────────────────────────

NEW_FIELDS = {
    'update_check_enabled': False,
    'last_pdf_path': '/invented/forms/camp.pdf',
    'last_data_path': '/invented/data/camp.xlsx',
    'last_output_dir': '/invented/output',
    'school_prompt_shown': True,
}


class TestNewFields:

    def test_defaults(self):
        s = AppSettings(templates_directory='/x')
        assert s.update_check_enabled is True
        assert s.last_pdf_path == ''
        assert s.last_data_path == ''
        assert s.last_output_dir == ''
        assert s.school_prompt_shown is False

    def test_an_old_file_takes_the_defaults(self, tmp_path):
        path = _write(tmp_path, json.dumps(GOOD).encode('utf-8'))
        outcome = AppSettings.load(str(path))
        assert outcome.status == 'ok'
        assert outcome.settings.update_check_enabled is True
        assert outcome.settings.school_prompt_shown is False
        assert outcome.settings.last_pdf_path == ''

    def test_round_trip_through_a_file(self, tmp_path):
        original = AppSettings(**GOOD, **NEW_FIELDS)
        path = tmp_path / 'settings.json'
        assert original.save_to_file(str(path)) is True
        assert json.loads(path.read_text(encoding='utf-8')) == dict(GOOD, **NEW_FIELDS)
        outcome = AppSettings.load(str(path))
        assert outcome.status == 'ok'
        assert outcome.settings == original
        assert AppSettings.from_file(str(path)) == original
        assert AppSettings.from_json(original.to_json()) == original

    def test_a_new_field_is_written_only_once_it_is_used(self):
        """Until a teacher uses a new setting, the file is exactly what v2.19
        wrote: the same six keys."""
        assert json.loads(AppSettings(**GOOD).to_json()) == GOOD
        one = AppSettings(**GOOD, update_check_enabled=False)
        assert json.loads(one.to_json()) == dict(GOOD, update_check_enabled=False)

    def test_wrong_types_in_new_fields_fall_back(self, tmp_path):
        data = dict(GOOD, update_check_enabled='no', last_pdf_path=None,
                    last_data_path=7, last_output_dir=[], school_prompt_shown='true')
        outcome = AppSettings.load(str(_write(tmp_path, json.dumps(data).encode())))
        assert outcome.status == 'repaired'
        assert outcome.settings == AppSettings(**GOOD)
        assert outcome.dropped == sorted(NEW_FIELDS)


# The AppSettings class exactly as released in v2.19, with the imports it needs.
# CI checks out without tags, so `git show v2.19:models.py` is not available
# there; test_the_copy_above_is_what_v2_19_shipped proves this text against
# the tag wherever the tag exists.
V219_IMPORTS = (
    'from dataclasses import dataclass, asdict\n'
    'import json\n'
    'import os\n'
    'import tempfile\n\n\n'
)
V219_APPSETTINGS = '''\
@dataclass
class AppSettings:
    """Application settings."""
    templates_directory: str
    combed_field_padding: bool = False
    combed_field_align: str = "left"  # "left" or "right"
    school_name: str = ""
    school_year: str = ""
    last_update_check: str = ""  # ISO date (YYYY-MM-DD) of last auto update check

    @property
    def school_configured(self) -> bool:
        """True if school name has been set by the user."""
        return bool(self.school_name.strip())

    def to_json(self) -> str:
        """Serialize to JSON string."""
        data = asdict(self)
        return json.dumps(data, indent=2)

    @classmethod
    def from_json(cls, json_str: str) -> 'AppSettings':
        """Deserialize from JSON string.

        Handles missing keys gracefully so that older settings files
        (saved before new fields were added) still load without error.
        """
        data = json.loads(json_str)
        # Build kwargs using only keys the dataclass actually accepts,
        # letting missing keys fall back to their field defaults.
        import dataclasses
        valid_keys = {f.name for f in dataclasses.fields(cls)}
        filtered = {k: v for k, v in data.items() if k in valid_keys}
        return cls(**filtered)

    @classmethod
    def from_file(cls, filepath: str) -> 'AppSettings':
        """Load from JSON file."""
        try:
            with open(filepath, 'r', encoding='utf-8') as f:
                return cls.from_json(f.read())
        except (FileNotFoundError, PermissionError, OSError,
                json.JSONDecodeError, TypeError, KeyError):
            return cls.get_defaults()

    def save_to_file(self, filepath: str):
        """Save to JSON file atomically to prevent corruption on crash."""
        dir_name = os.path.dirname(os.path.abspath(filepath))
        os.makedirs(dir_name, exist_ok=True)
        with tempfile.NamedTemporaryFile('w', dir=dir_name,
                                         suffix='.tmp', delete=False,
                                         encoding='utf-8') as tmp:
            tmp.write(self.to_json())
            tmp_path = tmp.name
        try:
            os.replace(tmp_path, filepath)
        except OSError:
            try:
                os.unlink(tmp_path)
            except OSError:
                pass
            raise

    @classmethod
    def get_defaults(cls) -> 'AppSettings':
        """Get default settings."""
        import os
        default_dir = os.path.expanduser("~/Documents/BulkPDFGenerator/templates")
        return cls(templates_directory=default_dir)
'''


def _v219_models(tmp_path):
    """v2.19's AppSettings, loaded as its own module (never this branch's)."""
    module_path = tmp_path / 'models_v2_19.py'
    module_path.write_text(V219_IMPORTS + V219_APPSETTINGS, encoding='utf-8')
    spec = importlib.util.spec_from_file_location('models_v2_19', module_path)
    module = importlib.util.module_from_spec(spec)
    sys.modules['models_v2_19'] = module       # dataclasses looks the module up by name
    try:
        spec.loader.exec_module(module)
    finally:
        sys.modules.pop('models_v2_19', None)
    return module


def test_the_copy_above_is_what_v2_19_shipped():
    shown = subprocess.run(
        ['git', 'show', 'v2.19:models.py'], cwd=str(REPO),
        capture_output=True, text=True, encoding='utf-8')
    if shown.returncode != 0:
        pytest.skip('the v2.19 tag is not in this checkout (CI clones without tags)')
    released = shown.stdout.replace('\r\n', '\n')
    assert V219_APPSETTINGS.strip() in released
    assert released.rstrip().endswith(V219_APPSETTINGS.strip())   # nothing of the class is left out


class TestV219CanReadANewFile:
    """A teacher who goes back to v2.19 must not lose their settings."""

    def test_v2_19_ignores_unknown_keys(self, tmp_path):
        old = _v219_models(tmp_path)
        assert [f for f in old.AppSettings.__dataclass_fields__] == list(GOOD)
        s = old.AppSettings.from_json(json.dumps(dict(GOOD, a_future_setting=1)))
        assert s == old.AppSettings(**GOOD)

    def test_a_file_saved_by_the_new_code_loads_under_v2_19(self, tmp_path):
        old = _v219_models(tmp_path)
        path = tmp_path / 'settings.json'
        AppSettings(**GOOD, **NEW_FIELDS).save_to_file(str(path))
        written = json.loads(path.read_text(encoding='utf-8'))
        assert set(NEW_FIELDS) <= set(written)          # the new keys really are in the file
        loaded = old.AppSettings.from_file(str(path))
        assert loaded != old.AppSettings.get_defaults()
        assert loaded == old.AppSettings(**GOOD)

    def test_and_v2_19_saving_it_again_still_loads_here(self, tmp_path):
        old = _v219_models(tmp_path)
        path = tmp_path / 'settings.json'
        AppSettings(**GOOD, **NEW_FIELDS).save_to_file(str(path))
        old.AppSettings.from_file(str(path)).save_to_file(str(path))
        outcome = AppSettings.load(str(path))
        assert outcome.status == 'ok'
        assert outcome.settings == AppSettings(**GOOD)   # new fields back at their defaults
