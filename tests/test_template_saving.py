"""Saving a template never leaves its folder and never replaces another one.

The name rules are plain functions in generation.py. The Save and Load
methods are the app's real ones, driven with no window (tests/_headless.py).
Every name here is invented.
"""
import inspect
import json
import os
from unittest import mock

import pytest

import generation
import pdf_generator
from models import AppSettings, PDFField, TemplateConfig
from tests._headless import build_text_form, make_app, patched_messagebox


# ── The name rules ───────────────────────────────────────────────────────────

class TestCleanTemplateName:

    @pytest.mark.parametrize('typed, cleaned', [
        ('SEA Form 2026', 'SEA Form 2026'),
        ('2026/27 SEA form', '2026-27 SEA form'),
        ('../../x', 'x'),
        ('..\\..\\x', 'x'),
        ('C:\\Temp\\x', 'C-Temp-x'),
        ('a\\b/c:d*e?f"g<h>i|j', 'a-b-cdefghij'),
        ('line\nbreak\x00', 'linebreak'),
        ('...hidden', 'hidden'),
        ('Form. . ', 'Form'),
        ('Form (A) v1.2', 'Form (A) v1.2'),
        ('Prüfung – Año', 'Prüfung – Año'),
        ('Console', 'Console'),
    ])
    def test_cleaned(self, typed, cleaned):
        assert generation.clean_template_name(typed) == cleaned

    @pytest.mark.parametrize('typed', ['', '   ', '...', '///', '. / .'])
    def test_never_empty(self, typed):
        assert generation.clean_template_name(typed) == 'Template'

    @pytest.mark.parametrize('typed', ['CON', 'nul', 'Aux', 'PRN', 'COM1', 'lpt9',
                                       'CON.old', 'NUL .x', 'C:ON'])
    def test_windows_device_names_are_never_used(self, typed):
        cleaned = generation.clean_template_name(typed)
        assert cleaned.startswith('Template ')

    def test_a_very_long_name_is_cut_and_still_tidy(self):
        cleaned = generation.clean_template_name('x' * 119 + ' ' + 'y' * 300)
        assert cleaned == 'x' * 119


class TestTemplateSaveTarget:

    def test_a_free_name_is_used_as_typed(self, tmp_path):
        assert generation.template_save_target(str(tmp_path), 'Camp') == (
            'Camp', str(tmp_path / 'Camp.json'))

    def test_a_taken_name_gets_the_next_free_number(self, tmp_path):
        (tmp_path / 'Camp.json').write_text('{}')
        assert generation.template_save_target(str(tmp_path), 'Camp') == (
            'Camp (2)', str(tmp_path / 'Camp (2).json'))
        (tmp_path / 'Camp (2).json').write_text('{}')
        assert generation.template_save_target(str(tmp_path), 'Camp')[0] == 'Camp (3)'

    def test_the_open_template_keeps_its_file(self, tmp_path):
        own = tmp_path / 'Renamed by hand.json'
        own.write_text('{}')
        (tmp_path / 'Camp.json').write_text('{}')
        assert generation.template_save_target(
            str(tmp_path), 'Camp', open_name='Camp', open_path=str(own)) == ('Camp', str(own))

    def test_a_template_opened_from_another_folder_does_not_replace_one_here(self, tmp_path):
        (tmp_path / 'Camp.json').write_text('{}')
        elsewhere = tmp_path / 'shared' / 'Camp.json'
        elsewhere.parent.mkdir()
        elsewhere.write_text('{}')
        assert generation.template_save_target(
            str(tmp_path), 'Camp', open_name='Camp', open_path=str(elsewhere)) == (
            'Camp (2)', str(tmp_path / 'Camp (2).json'))


# ── The app's own Save and Load ──────────────────────────────────────────────

def _app(tmp_path):
    app = make_app()
    app.settings = AppSettings(templates_directory=str(tmp_path / 'templates'))
    os.makedirs(app.settings.templates_directory, exist_ok=True)
    for name in ('populate_recent_templates', 'update_status', 'display_analyzed_fields',
                 '_refresh_tab2_mappings', 'notebook', 'header_status', 'status_template',
                 'preview_canvas'):
        setattr(app, name, mock.MagicMock())
    app._tab2_banner_label = None
    pdf = tmp_path / 'form.pdf'
    if not pdf.exists():
        build_text_form(str(pdf), ['Surname'])
    app.pdf_template_path.set(str(pdf))
    app.analyzed_fields = [PDFField(
        field_name='Surname', field_type='Text', page=1, length=None, is_combed=False,
        combed_fields=[], rect=(0, 0, 10, 10))]
    return app


def _save(app, name=None, column=None):
    if name is not None:
        app.template_name_var.set(name)
    if column is not None:
        app.analyzed_fields[0].excel_column = column
    with patched_messagebox() as boxes:
        app.save_template_config()
    assert not boxes.mock_calls
    return app._notices['analyse']


def _load(app, path):
    with patched_messagebox(), \
            mock.patch.object(pdf_generator, 'VisualPreviewGenerator'), \
            mock.patch.object(pdf_generator, 'PreviewRenderer'):
        app.load_template_config(str(path))
    assert app._notices['analyse'][0] == 'success', app._notices


def _columns(path):
    return json.loads(path.read_text(encoding='utf-8'))['field_excel_columns']


class TestSavingFromTheApp:

    @pytest.mark.parametrize('typed, filename', [
        ('2026/27 SEA form', '2026-27 SEA form.json'), ('../../x', 'x.json')])
    def test_the_file_is_always_in_the_templates_folder(self, tmp_path, typed, filename):
        app = _app(tmp_path)
        assert _save(app, typed) == ('success', f'The template was saved as {filename}.')
        assert os.listdir(app.settings.templates_directory) == [filename]
        assert sorted(os.listdir(tmp_path)) == ['form.pdf', 'templates']

    def test_another_template_with_that_name_is_kept(self, tmp_path):
        folder = tmp_path / 'templates'
        _save(_app(tmp_path), 'Camp', 'Family Name')
        before = (folder / 'Camp.json').read_bytes()

        app = _app(tmp_path)                    # the app is opened again
        kind, message = _save(app, 'Camp', 'Last Name')
        assert kind == 'success'
        assert message == ('The template was saved as Camp (2).json, with your column '
                           'mappings. There was already a template called Camp, and it '
                           'has not been changed.')
        assert (folder / 'Camp.json').read_bytes() == before
        assert _columns(folder / 'Camp (2).json') == {'Surname': 'Last Name'}
        assert app.template_name_var.get() == 'Camp (2)'

        # Pressing Save again updates that same new template.
        _save(app, column='Surname')
        assert sorted(os.listdir(folder)) == ['Camp (2).json', 'Camp.json']
        assert _columns(folder / 'Camp (2).json') == {'Surname': 'Surname'}

    @pytest.mark.parametrize('name', ['Camp', '2026/27 SEA form'])
    def test_a_loaded_template_is_updated_in_place(self, tmp_path, name):
        folder = tmp_path / 'templates'
        _save(_app(tmp_path), name, 'Family Name')
        [filename] = os.listdir(folder)

        app = _app(tmp_path)
        _load(app, folder / filename)
        kind, message = _save(app, column='Last Name')
        assert (kind, 'already a template' in message) == ('success', False)
        assert os.listdir(folder) == [filename]
        assert _columns(folder / filename) == {'Surname': 'Last Name'}
        assert TemplateConfig.from_file(str(folder / filename)).template_name == name

    def test_a_loaded_template_does_not_replace_a_different_one(self, tmp_path):
        folder = tmp_path / 'templates'
        _save(_app(tmp_path), 'Camp', 'Family Name')
        _save(_app(tmp_path), 'Sport', 'Last Name')
        app = _app(tmp_path)
        _load(app, folder / 'Sport.json')
        _save(app, 'Camp')
        assert _columns(folder / 'Camp.json') == {'Surname': 'Family Name'}
        assert sorted(os.listdir(folder)) == ['Camp (2).json', 'Camp.json', 'Sport.json']

    def test_a_save_that_fails_does_not_claim_the_file(self, tmp_path):
        app = _app(tmp_path)
        with mock.patch.object(TemplateConfig, 'save_to_file', side_effect=OSError('denied')):
            assert _save(app, 'Camp')[0] == 'error'
        assert app._open_template_path is None

    def test_save_goes_through_the_name_rules(self):
        source = inspect.getsource(pdf_generator.BulkPDFGenerator.save_template_config)
        assert 'generation.template_save_target(' in source
        assert 'os.path.join(' not in source
