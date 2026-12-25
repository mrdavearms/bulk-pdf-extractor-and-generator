"""What the app saves must load again: settings.json and template .json files.

Teachers' saved files outlive the version that wrote them, so these tests
assert every value, not only that a file loads. The files under
tests/fixtures/v2_19/ were written by the v2.19 release's own code (see
_make_fixtures.py there for the exact commands).

No Tk: the app's save/load methods are driven on an object built with
``__new__`` (tests/_headless.py).
"""
import json
import os
from pathlib import Path
from unittest import mock

import pytest

from models import AppSettings, PDFField, TemplateConfig
from tests._headless import build_seven_field_form, make_app, patched_messagebox

FIXTURES = Path(__file__).parent / 'fixtures' / 'v2_19'

V219_SETTINGS = {
    'templates_directory': 'C:/Users/teacher/Documents/BulkPDFGenerator/templates',
    'combed_field_padding': True,
    'combed_field_align': 'right',
    'school_name': 'Fixture Valley College',
    'school_year': '2026',
    'last_update_check': '2026-12-01',
}

V219_TEMPLATE = {
    'template_name': 'Sample Exam Form 2026',
    'pdf_filename': 'Sample Exam Form.pdf',
    'pdf_path': 'C:/Users/teacher/Forms/Sample Exam Form.pdf',
    'created_date': '2026-12-25T17:59:32.471246',
    'last_used': '2026-12-25T17:59:32.471263',
    'total_fields': 7,
    'field_types': {'text': 4, 'checkbox': 1, 'combobox': 1, 'text_combed': 1},
    'mapping_file': 'Sample Exam Form 2026_mapping.xlsx',
    'use_auto_matching': True,
    'critical_fields': ['Surname', 'Student_ID'],
    'field_data_types': {
        'Surname': 'text', 'Student_ID': 'text', 'Date_of_Birth': 'date',
        'Year_Level': 'number', 'Approved': 'text', 'State': 'text', 'Code': 'text',
    },
    'field_type_overrides': {'Code': {'field_type': 'Text-Combed', 'length': 6}},
    'field_excel_columns': {
        'Surname': 'Family Name', 'Student_ID': 'Student ID',
        'Date_of_Birth': 'Date of Birth', 'Year_Level': 'Year Level',
        'Approved': 'Approved', 'State': 'State',
    },
    'notes': '',
    'version': '2.0',
}


def _full_settings():
    return AppSettings(
        templates_directory='/invented/templates',
        combed_field_padding=True,
        combed_field_align='right',
        school_name='Fixture Valley College',
        school_year='2027',
        last_update_check='2026-12-24',
    )


def _full_template():
    return TemplateConfig(
        template_name='Camp Consent',
        pdf_filename='camp.pdf',
        pdf_path='/invented/forms/camp.pdf',
        created_date='2026-11-02T09:15:00',
        last_used='2026-12-01T16:40:30',
        total_fields=3,
        field_types={'text': 2, 'checkbox': 1},
        mapping_file='Camp Consent_mapping.xlsx',
        use_auto_matching=False,
        critical_fields=['Surname'],
        field_data_types={'Surname': 'text', 'DOB': 'date', 'Paid': 'text'},
        field_type_overrides={'Surname': {'field_type': 'Text-Combed', 'length': 12}},
        field_excel_columns={'Surname': 'Family Name', 'DOB': 'Date of Birth'},
        notes='Term 4 camp',
        version='2.0',
    )


# ── AppSettings ──────────────────────────────────────────────────────────────

class TestAppSettingsRoundTrip:

    def test_to_json_holds_every_field(self):
        assert json.loads(_full_settings().to_json()) == {
            'templates_directory': '/invented/templates',
            'combed_field_padding': True,
            'combed_field_align': 'right',
            'school_name': 'Fixture Valley College',
            'school_year': '2027',
            'last_update_check': '2026-12-24',
        }

    def test_json_round_trip_returns_an_equal_object(self):
        original = _full_settings()
        assert AppSettings.from_json(original.to_json()) == original

    def test_file_round_trip_returns_an_equal_object(self, tmp_path):
        path = tmp_path / 'data' / 'settings.json'      # folder does not exist yet
        original = _full_settings()
        original.save_to_file(str(path))
        assert AppSettings.from_file(str(path)) == original
        # written as UTF-8 JSON, and the temporary file is gone
        assert json.loads(path.read_text(encoding='utf-8'))['school_name'] == 'Fixture Valley College'
        assert [p.name for p in path.parent.iterdir()] == ['settings.json']

    def test_non_ascii_school_name_survives_the_file(self, tmp_path):
        path = tmp_path / 'settings.json'
        s = _full_settings()
        s.school_name = 'Collège Sainte-Fixture — Ōtāhuhu'
        s.save_to_file(str(path))
        assert AppSettings.from_file(str(path)).school_name == 'Collège Sainte-Fixture — Ōtāhuhu'

    def test_saving_over_an_existing_file_replaces_it(self, tmp_path):
        path = tmp_path / 'settings.json'
        _full_settings().save_to_file(str(path))
        changed = _full_settings()
        changed.school_year = '2028'
        changed.save_to_file(str(path))
        assert AppSettings.from_file(str(path)).school_year == '2028'

    def test_defaults(self):
        d = AppSettings.get_defaults()
        assert d.templates_directory == os.path.expanduser('~/Documents/BulkPDFGenerator/templates')
        assert d.combed_field_padding is False
        assert d.combed_field_align == 'left'
        assert d.school_name == ''
        assert d.school_year == ''
        assert d.last_update_check == ''
        assert d.school_configured is False

    def test_school_configured_ignores_whitespace(self):
        s = _full_settings()
        assert s.school_configured is True
        s.school_name = '   '
        assert s.school_configured is False

    def test_missing_keys_take_their_defaults(self):
        s = AppSettings.from_json('{"templates_directory": "/x"}')
        assert s == AppSettings(templates_directory='/x')

    def test_unknown_keys_are_ignored(self):
        s = AppSettings.from_json(
            '{"templates_directory": "/x", "school_name": "Fixture Valley College", '
            '"a_future_setting": 5}')
        assert s == AppSettings(templates_directory='/x', school_name='Fixture Valley College')

    def test_missing_file_gives_defaults(self, tmp_path):
        assert AppSettings.from_file(str(tmp_path / 'nope.json')) == AppSettings.get_defaults()

    def test_unparseable_file_gives_defaults(self, tmp_path):
        path = tmp_path / 'settings.json'
        path.write_text('{"templates_directory": ', encoding='utf-8')
        assert AppSettings.from_file(str(path)) == AppSettings.get_defaults()

    def test_file_without_the_required_key_gives_defaults(self, tmp_path):
        path = tmp_path / 'settings.json'
        path.write_text('{"school_name": "Fixture Valley College"}', encoding='utf-8')
        assert AppSettings.from_file(str(path)) == AppSettings.get_defaults()


class TestAppLoadsAndCreatesSettings:
    """BulkPDFGenerator.load_settings, the path the app takes at start-up."""

    def test_first_run_writes_a_defaults_file(self, tmp_path):
        app = make_app()
        app.settings_file = str(tmp_path / 'appdata' / 'settings.json')
        settings = app.load_settings()
        assert settings == AppSettings.get_defaults()
        assert json.loads(Path(app.settings_file).read_text(encoding='utf-8')) == \
            json.loads(AppSettings.get_defaults().to_json())

    def test_existing_file_is_loaded_not_overwritten(self, tmp_path):
        app = make_app()
        app.settings_file = str(tmp_path / 'settings.json')
        _full_settings().save_to_file(app.settings_file)
        before = Path(app.settings_file).read_bytes()
        assert app.load_settings() == _full_settings()
        assert Path(app.settings_file).read_bytes() == before


class TestV219SettingsFile:

    def test_fixture_is_what_v2_19_wrote(self):
        assert json.loads((FIXTURES / 'settings.json').read_text(encoding='utf-8')) == V219_SETTINGS

    def test_every_value_loads(self):
        s = AppSettings.from_file(str(FIXTURES / 'settings.json'))
        assert s.templates_directory == 'C:/Users/teacher/Documents/BulkPDFGenerator/templates'
        assert s.combed_field_padding is True
        assert s.combed_field_align == 'right'
        assert s.school_name == 'Fixture Valley College'
        assert s.school_year == '2026'
        assert s.last_update_check == '2026-12-01'
        assert s.school_configured is True

    def test_saving_it_again_keeps_every_value(self, tmp_path):
        s = AppSettings.from_file(str(FIXTURES / 'settings.json'))
        out = tmp_path / 'settings.json'
        s.save_to_file(str(out))
        resaved = json.loads(out.read_text(encoding='utf-8'))
        for key, value in V219_SETTINGS.items():
            assert resaved[key] == value, key


# ── TemplateConfig ───────────────────────────────────────────────────────────

class TestTemplateConfigRoundTrip:

    def test_to_json_holds_every_field(self):
        assert json.loads(_full_template().to_json()) == {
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

    def test_json_round_trip_returns_an_equal_object(self):
        original = _full_template()
        assert TemplateConfig.from_json(original.to_json()) == original

    def test_file_round_trip_returns_an_equal_object(self, tmp_path):
        path = tmp_path / 'templates' / 'Camp Consent.json'
        original = _full_template()
        original.save_to_file(str(path))
        assert TemplateConfig.from_file(str(path)) == original
        assert [p.name for p in path.parent.iterdir()] == ['Camp Consent.json']

    def test_non_ascii_names_survive_the_file(self, tmp_path):
        path = tmp_path / 't.json'
        t = _full_template()
        t.field_excel_columns = {'Surname': 'Nom de famille — élève'}
        t.save_to_file(str(path))
        assert TemplateConfig.from_file(str(path)).field_excel_columns == \
            {'Surname': 'Nom de famille — élève'}

    def test_optional_collections_default_to_empty(self):
        t = TemplateConfig(
            template_name='T', pdf_filename='t.pdf', pdf_path='/t.pdf',
            created_date='2026-01-01T00:00:00', last_used='2026-01-01T00:00:00',
            total_fields=0, field_types={}, mapping_file='T_mapping.xlsx')
        assert t.use_auto_matching is True
        assert t.critical_fields == []
        assert t.field_data_types == {}
        assert t.field_type_overrides == {}
        assert t.field_excel_columns == {}
        assert t.notes == ''
        assert t.version == '2.0'

    def test_older_file_without_the_newer_keys_loads(self):
        old = json.dumps({
            'template_name': 'T', 'pdf_filename': 't.pdf', 'pdf_path': '/t.pdf',
            'created_date': '2025-01-01T00:00:00', 'last_used': '2025-01-01T00:00:00',
            'total_fields': 2, 'field_types': {'text': 2}, 'mapping_file': 'T_mapping.xlsx',
            'field_data_types': None, 'field_excel_columns': None,
        })
        t = TemplateConfig.from_json(old)
        assert t.total_fields == 2
        assert t.field_data_types == {}
        assert t.field_type_overrides == {}
        assert t.field_excel_columns == {}

    def test_unknown_keys_are_ignored(self):
        data = json.loads(_full_template().to_json())
        data['a_future_key'] = {'x': 1}
        assert TemplateConfig.from_json(json.dumps(data)) == _full_template()

    def test_bad_files_raise_value_error(self, tmp_path):
        not_json = tmp_path / 'a.json'
        not_json.write_text('{"template_name": ', encoding='utf-8')
        with pytest.raises(ValueError, match='not valid JSON'):
            TemplateConfig.from_file(str(not_json))

        incomplete = tmp_path / 'b.json'
        incomplete.write_text('{"template_name": "T"}', encoding='utf-8')
        with pytest.raises(ValueError, match='missing or invalid fields'):
            TemplateConfig.from_file(str(incomplete))

        with pytest.raises(ValueError, match='Cannot read template file'):
            TemplateConfig.from_file(str(tmp_path / 'missing.json'))


class TestPDFFieldRoundTrip:

    def test_to_dict_from_dict_returns_an_equal_field(self):
        field = PDFField(
            field_name='Surname', field_type='Text-Combed', page=2, length=3,
            is_combed=True, combed_fields=['Surname[0]', 'Surname[1]', 'Surname[2]'],
            rect=(1.5, 2.0, 30.25, 40.0), current_value='abc', is_critical=True,
            excel_column='Family Name', data_type='text', on_states=['Yes'], options=['A', 'B'])
        data = field.to_dict()
        assert data == {
            'field_name': 'Surname', 'field_type': 'Text-Combed', 'page': 2, 'length': 3,
            'is_combed': True, 'combed_fields': ['Surname[0]', 'Surname[1]', 'Surname[2]'],
            'rect': [1.5, 2.0, 30.25, 40.0], 'current_value': 'abc', 'is_critical': True,
            'excel_column': 'Family Name', 'data_type': 'text', 'on_states': ['Yes'],
            'options': ['A', 'B'],
        }
        assert PDFField.from_dict(json.loads(json.dumps(data))) == field


class TestV219TemplateFile:

    def test_fixture_is_what_v2_19_wrote(self):
        assert json.loads((FIXTURES / 'template.json').read_text(encoding='utf-8')) == V219_TEMPLATE

    def test_every_value_loads(self):
        t = TemplateConfig.from_file(str(FIXTURES / 'template.json'))
        assert t.template_name == 'Sample Exam Form 2026'
        assert t.pdf_filename == 'Sample Exam Form.pdf'
        assert t.pdf_path == 'C:/Users/teacher/Forms/Sample Exam Form.pdf'
        assert t.created_date == '2026-12-25T17:59:32.471246'
        assert t.last_used == '2026-12-25T17:59:32.471263'
        assert t.total_fields == 7
        assert t.field_types == {'text': 4, 'checkbox': 1, 'combobox': 1, 'text_combed': 1}
        assert t.mapping_file == 'Sample Exam Form 2026_mapping.xlsx'
        assert t.use_auto_matching is True
        assert t.critical_fields == ['Surname', 'Student_ID']
        assert t.field_data_types == {
            'Surname': 'text', 'Student_ID': 'text', 'Date_of_Birth': 'date',
            'Year_Level': 'number', 'Approved': 'text', 'State': 'text', 'Code': 'text'}
        assert t.field_type_overrides == {'Code': {'field_type': 'Text-Combed', 'length': 6}}
        assert t.field_excel_columns == {
            'Surname': 'Family Name', 'Student_ID': 'Student ID',
            'Date_of_Birth': 'Date of Birth', 'Year_Level': 'Year Level',
            'Approved': 'Approved', 'State': 'State'}
        assert t.notes == ''
        assert t.version == '2.0'

    def test_saving_it_again_keeps_every_value(self, tmp_path):
        t = TemplateConfig.from_file(str(FIXTURES / 'template.json'))
        out = tmp_path / 'template.json'
        t.save_to_file(str(out))
        resaved = json.loads(out.read_text(encoding='utf-8'))
        for key, value in V219_TEMPLATE.items():
            assert resaved[key] == value, key


# ── The app's own Save Template / Load Template code ─────────────────────────

def _app_for_templates(tmp_path):
    app = make_app()
    app.settings = AppSettings(templates_directory=str(tmp_path / 'templates'))
    os.makedirs(app.settings.templates_directory)
    app.populate_recent_templates = mock.MagicMock()
    app.update_status = mock.MagicMock()
    app.display_analyzed_fields = mock.MagicMock()
    app._refresh_tab2_mappings = mock.MagicMock()
    app.notebook = mock.MagicMock()
    app.header_status = mock.MagicMock()
    app.status_template = mock.MagicMock()
    app.preview_canvas = mock.MagicMock()
    app._tab2_banner_label = None
    return app


def _load_v219_template_into_app(tmp_path):
    """Point a copy of the v2.19 template at a real (generated) form and load it."""
    import pdf_generator
    pdf = tmp_path / 'Sample Exam Form.pdf'
    build_seven_field_form(str(pdf))
    data = json.loads((FIXTURES / 'template.json').read_text(encoding='utf-8'))
    data['pdf_path'] = str(pdf)
    template_file = tmp_path / 'Sample Exam Form 2026.json'
    template_file.write_text(json.dumps(data, indent=2), encoding='utf-8')

    app = _app_for_templates(tmp_path)
    with patched_messagebox() as boxes, \
            mock.patch.object(pdf_generator, 'VisualPreviewGenerator'), \
            mock.patch.object(pdf_generator, 'PreviewRenderer'):
        app.load_template_config(str(template_file))
    return app, boxes, pdf


class TestAppLoadsAV219Template:

    def test_load_restores_every_saved_setting_onto_the_fields(self, tmp_path):
        app, boxes, pdf = _load_v219_template_into_app(tmp_path)

        assert not boxes.showerror.called, boxes.showerror.call_args
        assert not boxes.mock_calls
        assert app._notices['analyse'] == (
            'success', 'Loaded the template Sample Exam Form 2026. Choose your '
                       'spreadsheet, then press Load & Preview Data.')
        assert app.current_template.template_name == 'Sample Exam Form 2026'
        assert app.pdf_template_path.get() == str(pdf)
        assert app.template_name_var.get() == 'Sample Exam Form 2026'
        assert app._analyzed_pdf_path == str(pdf)

        fields = {f.field_name: f for f in app.analyzed_fields}
        assert list(fields) == ['Surname', 'Student_ID', 'Date_of_Birth', 'Year_Level',
                                'Approved', 'State', 'Code']
        assert {n: f.data_type for n, f in fields.items()} == V219_TEMPLATE['field_data_types']
        assert {n: f.excel_column for n, f in fields.items()} == {
            'Surname': 'Family Name', 'Student_ID': 'Student ID',
            'Date_of_Birth': 'Date of Birth', 'Year_Level': 'Year Level',
            'Approved': 'Approved', 'State': 'State', 'Code': None}
        assert sorted(n for n, f in fields.items() if f.is_critical) == ['Student_ID', 'Surname']
        assert fields['Code'].field_type == 'Text-Combed'
        assert fields['Code'].length == 6
        assert fields['Code'].is_combed is True
        assert fields['Code'].combed_fields == []
        assert fields['Approved'].field_type == 'CheckBox'
        assert fields['State'].options == ['VIC', 'NSW', 'QLD', 'WA']

        app.display_analyzed_fields.assert_called_once_with()
        app.notebook.tab.assert_called_once_with(2, state='normal')
        app.notebook.select.assert_called_once_with(3)

    def test_saving_from_the_app_writes_the_same_template_back(self, tmp_path):
        app, _boxes, pdf = _load_v219_template_into_app(tmp_path)
        with patched_messagebox() as boxes:
            app.save_template_config()
        assert not boxes.showerror.called, boxes.showerror.call_args

        saved_path = Path(app.settings.templates_directory) / 'Sample Exam Form 2026.json'
        saved = json.loads(saved_path.read_text(encoding='utf-8'))
        expected = dict(V219_TEMPLATE, pdf_path=str(pdf))
        for key in ('created_date', 'last_used'):       # stamped with the time of saving
            assert saved.pop(key)[:2] == '20'
            expected.pop(key)
        assert saved == expected
        assert not boxes.mock_calls
        assert app._notices['analyse'] == (
            'success',
            'The template was saved as Sample Exam Form 2026.json, with your column mappings.')
        app.populate_recent_templates.assert_called_once_with()
        assert app.current_template == TemplateConfig.from_file(str(saved_path))

    def test_a_template_whose_pdf_has_gone_is_an_error_and_loads_nothing(self, tmp_path):
        app = _app_for_templates(tmp_path)
        with patched_messagebox() as boxes:
            app.load_template_config(str(FIXTURES / 'template.json'))   # C:/Users/teacher/...
        assert not boxes.mock_calls
        kind, message = app._notices['analyse']
        assert kind == 'error'
        assert 'was not loaded: its PDF' in message and 'is no longer where it was' in message
        assert app.current_template is None
        assert app.analyzed_fields == []
        assert app.pdf_template_path.get() == ''

    def test_a_damaged_template_file_is_reported_not_raised(self, tmp_path):
        bad = tmp_path / 'bad.json'
        bad.write_text('{"template_name": ', encoding='utf-8')
        app = _app_for_templates(tmp_path)
        with patched_messagebox() as boxes:
            app.load_template_config(str(bad))
        assert not boxes.mock_calls
        kind, message = app._notices['analyse']
        assert kind == 'error' and message.startswith('The template was not loaded. ')
        assert app.current_template is None


class TestAppSaveTemplateGuards:

    def test_nothing_is_saved_before_analysis_or_without_a_name(self, tmp_path):
        app = _app_for_templates(tmp_path)
        with patched_messagebox() as boxes:
            app.save_template_config()
        assert not boxes.mock_calls
        assert app._notices['analyse'] == (
            'warning', 'There is nothing to save yet. Choose a PDF form and press '
                       'Analyze Fields first.')

        app.analyzed_fields = [PDFField(
            field_name='Surname', field_type='Text', page=1, length=None,
            is_combed=False, combed_fields=[], rect=(0, 0, 10, 10))]
        with patched_messagebox() as boxes:
            app.save_template_config()
        assert not boxes.mock_calls
        assert app._notices['analyse'] == (
            'warning', 'This template has no name. Press Analyze Fields again and '
                       'give it one, then save.')
        assert os.listdir(app.settings.templates_directory) == []
