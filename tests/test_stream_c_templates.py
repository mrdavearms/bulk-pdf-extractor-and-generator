"""Stream C1: template files and the templates folder never stop the app.

A damaged template gives a plain message the app can show, never a bare
AttributeError, and the file is left exactly as it was. A template whose PDF
has moved is reported as that, separately from a damaged file. A templates
folder that cannot be used today falls back without raising.

All names and paths are invented. No Tk, nothing outside tmp_path.
"""
import json
import ntpath
import os
import posixpath
from pathlib import Path
from unittest import mock

import pytest

import app_paths
from models import TemplateConfig, TemplateLoadError, TemplateLoadOutcome

FIXTURE = Path(__file__).parent / 'fixtures' / 'v2_19' / 'template.json'

GOOD = {
    'template_name': 'Camp Consent',
    'pdf_filename': 'camp.pdf',
    'pdf_path': '/invented/forms/camp.pdf',
    'created_date': '2026-11-02T09:15:00',
    'last_used': '2026-12-01T16:40:30',
    'total_fields': 3,
    'field_types': {'text': 2, 'checkbox': 1},
    'mapping_file': 'Camp Consent_mapping.xlsx',
    'use_auto_matching': False,
    'critical_fields': ['Surname'],
    'field_data_types': {'Surname': 'text', 'DOB': 'date', 'Paid': 'text'},
    'field_type_overrides': {'Surname': {'field_type': 'Text-Combed', 'length': 12}},
    'field_excel_columns': {'Surname': 'Family Name', 'DOB': 'Date of Birth'},
    'notes': 'Term 4 camp',
    'version': '2.0',
}

SECRET = 'Zara Fixture-Quill'


def _write(tmp_path, raw, name='Camp Consent.json') -> Path:
    path = tmp_path / name
    path.write_bytes(raw if isinstance(raw, bytes) else json.dumps(raw).encode('utf-8'))
    return path


# ── from_file: the entry point the app uses today ────────────────────────────

DAMAGED = {
    'a list': b'[]',
    'null': b'null',
    'a number': b'7',
    'a string': b'"Camp Consent"',
    'empty file': b'',
    'truncated': b'{"template_name": "Camp Consent", "pdf_fil',
    'NUL bytes': b'\x00' * 40,
    'missing keys': b'{"template_name": "Camp Consent"}',
    'an empty object': b'{}',
}


class TestFromFileGivesAPlainError:

    @pytest.mark.parametrize('case', sorted(DAMAGED))
    def test_damaged_file_raises_template_load_error_only(self, tmp_path, case):
        path = _write(tmp_path, DAMAGED[case])
        with pytest.raises(TemplateLoadError) as caught:
            TemplateConfig.from_file(str(path))
        error = caught.value
        assert isinstance(error, ValueError)            # existing callers catch ValueError
        assert error.kind == 'damaged'
        assert error.user_message
        assert str(tmp_path) not in error.user_message  # a path can hold a user name
        assert path.read_bytes() == DAMAGED[case]       # never rewritten or renamed
        assert [p.name for p in tmp_path.iterdir()] == ['Camp Consent.json']

    @pytest.mark.parametrize('key, value', [
        ('template_name', None), ('template_name', 5), ('pdf_path', None), ('pdf_path', ['x']),
        ('pdf_filename', 3), ('total_fields', 'seven'), ('total_fields', True),
        ('field_types', ['text']), ('field_types', None), ('mapping_file', None),
        ('critical_fields', 'Surname'), ('critical_fields', [1, 2]),
        ('field_data_types', ['Surname']), ('field_data_types', {'Surname': 3}),
        ('field_type_overrides', {'Surname': 'Text-Combed'}), ('field_type_overrides', 'x'),
        ('field_excel_columns', [['Surname', 'Family Name']]), ('field_excel_columns', {'Surname': 9}),
        ('use_auto_matching', 'yes'), ('notes', 4), ('version', 2.0),
    ])
    def test_wrong_value_types_are_a_plain_error(self, tmp_path, key, value):
        """Each of these used to load and then fail later with an AttributeError
        or TypeError somewhere in the screen code."""
        path = _write(tmp_path, dict(GOOD, **{key: value}))
        with pytest.raises(TemplateLoadError) as caught:
            TemplateConfig.from_file(str(path))
        assert caught.value.kind == 'damaged'
        assert key in caught.value.detail

    def test_the_messages_existing_callers_match_on_are_unchanged(self, tmp_path):
        with pytest.raises(ValueError, match='not valid JSON'):
            TemplateConfig.from_file(str(_write(tmp_path, DAMAGED['truncated'])))
        with pytest.raises(ValueError, match='missing or invalid fields'):
            TemplateConfig.from_file(str(_write(tmp_path, DAMAGED['a list'])))
        with pytest.raises(ValueError, match='missing or invalid fields'):
            TemplateConfig.from_file(str(_write(tmp_path, DAMAGED['null'])))
        with pytest.raises(ValueError, match='Cannot read template file'):
            TemplateConfig.from_file(str(tmp_path / 'nope.json'))

    def test_a_file_that_cannot_be_opened_right_now_is_unreadable_not_damaged(self, tmp_path):
        path = _write(tmp_path, GOOD)
        with mock.patch('models.open', side_effect=PermissionError(13, 'denied'), create=True):
            with pytest.raises(TemplateLoadError, match='Cannot read template file') as caught:
                TemplateConfig.from_file(str(path))
        assert caught.value.kind == 'unreadable'
        assert path.read_bytes() == json.dumps(GOOD).encode('utf-8')

    def test_a_missing_file_says_so(self, tmp_path):
        with pytest.raises(TemplateLoadError) as caught:
            TemplateConfig.from_file(str(tmp_path / 'nope.json'))
        assert caught.value.kind == 'missing'

    def test_the_safe_detail_never_quotes_the_file(self, tmp_path):
        """detail is what goes to app.log: key names only."""
        data = dict(GOOD, template_name=SECRET, notes=7,
                    field_excel_columns={'Surname': SECRET})
        path = _write(tmp_path, data, name=f'{SECRET}.json')
        with pytest.raises(TemplateLoadError) as caught:
            TemplateConfig.from_file(str(path))
        assert 'notes' in caught.value.detail
        for text in (caught.value.detail, caught.value.user_message):
            assert 'Zara' not in text and 'Quill' not in text
            assert str(tmp_path) not in text

    def test_other_encodings_still_load(self, tmp_path):
        data = dict(GOOD, notes='Collège – O’Quill')
        for encoding in ('utf-8-sig', 'utf-16', 'cp1252'):
            path = _write(tmp_path, json.dumps(data, ensure_ascii=False).encode(encoding))
            assert TemplateConfig.from_file(str(path)) == TemplateConfig(**data), encoding

    def test_good_files_still_load(self, tmp_path):
        assert TemplateConfig.from_file(str(_write(tmp_path, GOOD))) == TemplateConfig(**GOOD)
        assert TemplateConfig.from_file(str(FIXTURE)).template_name == 'Sample Exam Form 2026'

    def test_null_collections_and_unknown_keys_still_load(self, tmp_path):
        data = dict(GOOD, critical_fields=None, field_data_types=None,
                    field_type_overrides=None, field_excel_columns=None, a_future_key=[1])
        t = TemplateConfig.from_file(str(_write(tmp_path, data)))
        assert t.critical_fields == [] and t.field_excel_columns == {}

    def test_an_override_without_a_length_still_loads(self, tmp_path):
        data = dict(GOOD, field_type_overrides={'Code': {'field_type': 'Text-Combed', 'length': None}})
        assert TemplateConfig.from_file(str(_write(tmp_path, data))).field_type_overrides == \
            data['field_type_overrides']


# ── load(): never raises, and says when the PDF has moved ────────────────────

class TestLoadOutcome:

    def _template_beside_pdf(self, tmp_path, **changes):
        pdf = tmp_path / 'forms' / 'camp.pdf'
        pdf.parent.mkdir()
        pdf.write_bytes(b'%PDF-1.7 invented')
        data = dict(GOOD, pdf_path=str(pdf), **changes)
        return _write(tmp_path, data), pdf, data

    def test_ok_when_the_pdf_is_where_the_template_says(self, tmp_path):
        path, pdf, data = self._template_beside_pdf(tmp_path)
        outcome = TemplateConfig.load(str(path))
        assert isinstance(outcome, TemplateLoadOutcome)
        assert outcome.status == 'ok'
        assert outcome.template == TemplateConfig(**data)
        assert outcome.pdf_path == str(pdf)

    def test_pdf_moved_is_its_own_status_and_the_template_is_still_returned(self, tmp_path):
        path = _write(tmp_path, GOOD)                    # /invented/forms/camp.pdf
        outcome = TemplateConfig.load(str(path))
        assert outcome.status == 'pdf_moved'
        assert outcome.template == TemplateConfig(**GOOD)
        assert outcome.pdf_path == ''
        assert 'moved' in outcome.message
        assert '/invented' not in outcome.detail

    def test_a_template_from_another_computer_is_pdf_moved(self, tmp_path):
        outcome = TemplateConfig.load(str(FIXTURE))      # C:/Users/teacher/Forms/...
        assert outcome.status == 'pdf_moved'
        assert outcome.template.template_name == 'Sample Exam Form 2026'

    def test_a_moved_pdf_is_found_beside_the_template(self, tmp_path):
        path = _write(tmp_path, GOOD)
        (tmp_path / 'camp.pdf').write_bytes(b'%PDF-1.7 invented')
        outcome = TemplateConfig.load(str(path))
        assert outcome.status == 'pdf_moved'
        assert outcome.pdf_path == str(tmp_path / 'camp.pdf')
        # the stored format is not changed and the file is not rewritten
        assert outcome.template.pdf_path == '/invented/forms/camp.pdf'
        assert json.loads(path.read_text(encoding='utf-8')) == GOOD

    def test_a_moved_pdf_is_found_in_a_folder_the_caller_names(self, tmp_path):
        path = _write(tmp_path, GOOD)
        other = tmp_path / 'this year'
        other.mkdir()
        (other / 'camp.pdf').write_bytes(b'%PDF-1.7 invented')
        outcome = TemplateConfig.load(str(path), look_in=[str(tmp_path / 'nope'), str(other)])
        assert outcome.pdf_path == str(other / 'camp.pdf')

    def test_the_stored_file_name_cannot_point_outside_those_folders(self, tmp_path):
        (tmp_path / 'secret.pdf').write_bytes(b'%PDF-1.7 invented')
        inner = tmp_path / 'templates'
        inner.mkdir()
        for name in ('../secret.pdf', '..\\secret.pdf', str(tmp_path / 'secret.pdf')):
            path = _write(inner, dict(GOOD, pdf_filename=name))
            outcome = TemplateConfig.load(str(path))
            assert outcome.status == 'pdf_moved'
            assert outcome.pdf_path == '', name

    def test_an_empty_pdf_path_is_pdf_moved(self, tmp_path):
        outcome = TemplateConfig.load(str(_write(tmp_path, dict(GOOD, pdf_path=''))))
        assert outcome.status == 'pdf_moved'

    @pytest.mark.parametrize('case', sorted(DAMAGED))
    def test_damaged_files_do_not_raise(self, tmp_path, case):
        path = _write(tmp_path, DAMAGED[case])
        outcome = TemplateConfig.load(str(path))
        assert outcome.status == 'damaged'
        assert outcome.template is None
        assert outcome.message
        assert path.read_bytes() == DAMAGED[case]

    def test_missing_and_unreadable_do_not_raise(self, tmp_path):
        assert TemplateConfig.load(str(tmp_path / 'nope.json')).status == 'missing'
        path = _write(tmp_path, GOOD)
        with mock.patch('models.open', side_effect=PermissionError(13, 'denied'), create=True):
            outcome = TemplateConfig.load(str(path))
        assert outcome.status == 'unreadable'
        assert outcome.template is None

    def test_pdf_located_reports_only_what_is_on_disk(self, tmp_path):
        path, pdf, data = self._template_beside_pdf(tmp_path)
        template = TemplateConfig(**data)
        assert template.pdf_exists() is True
        pdf.unlink()
        assert template.pdf_exists() is False
        assert TemplateConfig(**dict(GOOD, pdf_path='bad\x00path')).pdf_exists() is False


# ── The templates folder ─────────────────────────────────────────────────────

DOCS_DEFAULT = os.path.expanduser('~/Documents/BulkPDFGenerator/templates')


class TestUsableTemplatesDir:

    def test_a_folder_that_exists_is_used(self, tmp_path):
        chosen = tmp_path / 'my templates'
        chosen.mkdir()
        assert app_paths.usable_templates_dir(str(chosen), str(tmp_path / 'data')) == (str(chosen), 'configured')
        assert not (tmp_path / 'data').exists()

    def test_a_folder_that_can_be_made_is_made(self, tmp_path):
        chosen = tmp_path / 'a' / 'b'
        result = app_paths.usable_templates_dir(str(chosen), str(tmp_path / 'data'))
        assert result.path == str(chosen) and result.reason == 'configured'
        assert chosen.is_dir()

    @pytest.mark.parametrize('configured', [None, '', '   ', 5, ['x'], 'bad\x00name'],
                             ids=['null', 'empty', 'spaces', 'number', 'list', 'nul'])
    def test_an_unusable_value_falls_back_to_the_data_folder(self, tmp_path, configured):
        data = tmp_path / 'data'
        result = app_paths.usable_templates_dir(configured, str(data))
        assert result == (str(data / 'templates'), 'fallback')
        assert (data / 'templates').is_dir()

    def test_the_documents_default_follows_the_data_folder(self, tmp_path):
        """The data folder is already the fallback when Documents is a network
        folder that is not there; the default templates folder goes with it
        and Documents is not tried a second time."""
        data = tmp_path / 'data'
        with mock.patch('app_paths.os.makedirs', wraps=os.makedirs) as made:
            assert app_paths.usable_templates_dir(DOCS_DEFAULT, str(data)) == (str(data / 'templates'), 'default')
        asked_for = [str(call.args[0]) for call in made.call_args_list]
        assert asked_for[0] == str(data / 'templates')
        assert all(path.startswith(str(tmp_path)) for path in asked_for), asked_for

    def test_a_dead_network_path_falls_back(self, tmp_path):
        data = tmp_path / 'data'
        real_makedirs = os.makedirs

        def makedirs(path, *args, **kwargs):
            if 'deadserver' in str(path):
                raise OSError(53, 'The network path was not found')
            return real_makedirs(path, *args, **kwargs)

        with mock.patch('app_paths.os.makedirs', side_effect=makedirs):
            result = app_paths.usable_templates_dir('/deadserver/staff/templates', str(data))
        assert result == (str(data / 'templates'), 'fallback')

    def test_a_file_where_the_folder_should_be_falls_back(self, tmp_path):
        blocker = tmp_path / 'templates.txt'
        blocker.write_text('not a folder')
        data = tmp_path / 'data'
        assert app_paths.usable_templates_dir(str(blocker), str(data)) == (str(data / 'templates'), 'fallback')
        assert blocker.read_text() == 'not a folder'

    def test_a_path_from_another_computer_makes_no_stray_folder(self, tmp_path, monkeypatch):
        """On a Mac, 'C:/Users/teacher/...' is a RELATIVE path: os.makedirs
        would quietly build a 'C:' folder inside whatever folder the app was
        started from."""
        monkeypatch.chdir(tmp_path)
        data = tmp_path / 'data'
        windows_path = 'C:/Users/teacher/Documents/BulkPDFGenerator/templates'
        if os.name == 'nt':
            windows_path = 'Users/teacher/templates'       # relative on Windows
        assert app_paths.usable_templates_dir(windows_path, str(data)) == (str(data / 'templates'), 'fallback')
        assert sorted(p.name for p in tmp_path.iterdir()) == ['data']

    def test_which_paths_count_as_this_computers(self):
        local = app_paths._is_full_local_path
        assert local('/Users/teacher/templates', posixpath)
        assert not local('C:/Users/teacher/templates', posixpath)
        assert not local('templates', posixpath)
        assert local('C:\\Users\\teacher\\templates', ntpath)
        assert local('C:/Users/teacher/templates', ntpath)
        assert local('\\\\server\\share\\templates', ntpath)
        assert not local('/Users/teacher/templates', ntpath)     # a Mac path: no drive
        assert not local('templates', ntpath)
        assert not local('C:templates', ntpath)

    def test_nothing_usable_anywhere_still_returns_without_raising(self, tmp_path):
        with mock.patch('app_paths.os.makedirs', side_effect=OSError(30, 'Read-only file system')):
            result = app_paths.usable_templates_dir(str(tmp_path / 'x'), str(tmp_path / 'data'))
        assert result.reason == 'temporary' and result.path

    def test_a_missing_data_folder_argument_does_not_raise(self, tmp_path):
        with mock.patch('app_paths.tempfile.gettempdir', return_value=str(tmp_path)):
            result = app_paths.usable_templates_dir(None, None)
        assert result.reason == 'temporary'
        assert os.path.isdir(result.path)
        assert os.path.dirname(result.path) == str(tmp_path)
