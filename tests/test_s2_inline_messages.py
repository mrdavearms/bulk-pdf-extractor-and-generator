# tests/test_s2_inline_messages.py
"""Stage 3, step S2: no message boxes.

On macOS a message box can open behind the window, invisible but still modal,
and freeze the app. Every message the app used to put in a box is now shown
inline: in the status strip of the tab the teacher is on, or in a line inside
the dialog that is open. These tests press the app's real methods with no
window and read what the strip was told to say. Every name is invented.
"""
import ast
import inspect
import json
from pathlib import Path
from unittest import mock

import pytest

import dialogs
import pdf_generator
import widgets
from models import AppSettings
from pdf_analyzer import PDFAnalyzer, PDFPasswordProtected
from pdf_generator import BulkPDFGenerator
from tests._headless import Var, build_seven_field_form, make_app, patched_messagebox

REPO = Path(__file__).resolve().parent.parent
INVENTED = 'Zelda Fixture-Person'


@pytest.fixture(autouse=True)
def no_real_box():
    """A real box would stop the test run and wait for a click: fail instead."""
    import tkinter.messagebox as real

    def refuse(*args, **_kwargs):
        raise AssertionError(f"a message box was opened: {args[:2]}")
    names = ('showinfo', 'showwarning', 'showerror', 'askyesno', 'askokcancel',
             'askquestion', 'askretrycancel', 'askyesnocancel')
    with mock.patch.multiple(real, **{name: refuse for name in names}):
        yield


def _box_calls(path):
    """Every messagebox.<something>(...) call in a source file."""
    tree = ast.parse(Path(path).read_text(encoding='utf-8'))
    return [f"{path.name}:{node.lineno} messagebox.{node.func.attr}"
            for node in ast.walk(tree)
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
            and isinstance(node.func.value, ast.Name) and node.func.value.id == 'messagebox']


@pytest.mark.parametrize('name', ['pdf_generator.py', 'dialogs.py'])
def test_no_message_box_call_is_left(name):
    assert _box_calls(REPO / name) == []


def test_the_dialogs_no_longer_import_the_message_box():
    assert 'messagebox' not in inspect.getsource(dialogs)


def _app(tmp_path):
    app = make_app()
    app.settings = AppSettings(templates_directory=str(tmp_path / 'templates'))
    (tmp_path / 'templates').mkdir()
    app.update_status = mock.MagicMock()
    app.populate_recent_templates = mock.MagicMock()
    app.display_analyzed_fields = mock.MagicMock()
    app._refresh_tab2_mappings = mock.MagicMock()
    app._close_preview_generator = mock.MagicMock()
    app.notebook = mock.MagicMock()
    app.header_status = mock.MagicMock()
    app.status_template = mock.MagicMock()
    app.stats_label = mock.MagicMock()
    app.preview_canvas = mock.MagicMock()
    app._tab2_banner_label = None
    app.naming_option_var = Var('auto')
    app._build_info = ('abc1234', '2026-12-25', 'v0.0')
    return app


def _with_fields(app, tmp_path):
    pdf = tmp_path / 'Camp Form.pdf'
    build_seven_field_form(str(pdf))
    with PDFAnalyzer(str(pdf)) as analyzer:
        app.analyzed_fields = analyzer.analyze_fields()
    app.pdf_template_path.set(str(pdf))
    app._analyzed_pdf_path = str(pdf)
    return pdf


def _press(action):
    with patched_messagebox() as boxes:
        action()
    assert not boxes.mock_calls, boxes.mock_calls


# ── The Analyse tab ──────────────────────────────────────────────────────────

class TestAnalyseTab:

    def test_no_pdf_chosen(self, tmp_path):
        app = _app(tmp_path)
        app.pdf_template_path.set(str(tmp_path / 'gone.pdf'))
        _press(app.analyze_pdf_fields)
        assert app._notices['analyse'] == (
            'error', "The PDF form could not be found. Choose it with Browse, "
                     "then press Analyse Fields.")

    def test_a_pdf_with_no_form_fields(self, tmp_path):
        app = _app(tmp_path)
        pdf = tmp_path / 'flat.pdf'
        pdf.write_bytes(b'%PDF-1.4')
        app.pdf_template_path.set(str(pdf))
        with mock.patch.object(BulkPDFGenerator, '_compute_analysis', return_value=0):
            _press(app.analyze_pdf_fields)
        assert app._notices['analyse'] == (
            'warning', "This PDF has no fillable form fields. It may be a scanned or "
                       "'flattened' form. Ask whoever issued it for a fillable copy.")

    def test_a_password_protected_pdf(self, tmp_path):
        app = _app(tmp_path)
        pdf = tmp_path / 'locked.pdf'
        pdf.write_bytes(b'%PDF-1.4')
        app.pdf_template_path.set(str(pdf))
        with mock.patch.object(BulkPDFGenerator, '_compute_analysis',
                               side_effect=PDFPasswordProtected('locked')):
            _press(app.analyze_pdf_fields)
        assert app._notices['analyse'] == (
            'error', "This PDF is protected with a password and can't be opened. "
                     "Open it in Acrobat, save an unprotected copy, and try again.")

    def test_a_pdf_that_cannot_be_read_shows_no_library_text(self, tmp_path):
        app = _app(tmp_path)
        pdf = tmp_path / 'broken.pdf'
        pdf.write_bytes(b'%PDF-1.4')
        app.pdf_template_path.set(str(pdf))
        with mock.patch.object(BulkPDFGenerator, '_compute_analysis',
                               side_effect=RuntimeError(f"xref broken in /Users/{INVENTED}/x.pdf")):
            _press(app.analyze_pdf_fields)
        assert app._notices['analyse'] == (
            'error', "This PDF could not be read. Check that it opens in a PDF "
                     "viewer, then choose it again.")
        shown = ' '.join(str(c) for c in app.update_status.call_args_list)
        assert INVENTED not in shown and 'xref' not in shown

    def test_a_good_analysis_clears_an_old_error(self, tmp_path):
        app = _app(tmp_path)
        pdf = tmp_path / 'form.pdf'
        build_seven_field_form(str(pdf))
        app.pdf_template_path.set(str(pdf))
        app._notify('analyse', 'error', 'an older problem')
        app._review_field_types = mock.MagicMock(return_value=False)
        app._offer_field_type_review = mock.MagicMock()
        app._auto_map_fields = mock.MagicMock()
        with mock.patch.object(BulkPDFGenerator, '_compute_analysis', return_value=7):
            _press(app.analyze_pdf_fields)
        assert app._notices['analyse'] == (
            'success', "Found 7 fields in form.pdf. Check them below, then go to "
                       "Map Fields or Generate PDFs.")

    def test_export_before_analysis(self, tmp_path):
        app = _app(tmp_path)
        _press(app.export_mapping_file)
        assert app._notices['analyse'] == (
            'warning', "There is nothing to export yet. Choose a PDF form and press "
                       "Analyse Fields first.")

    def test_export_names_the_file_and_not_its_folder(self, tmp_path):
        app = _app(tmp_path)
        _with_fields(app, tmp_path)
        folder = tmp_path / INVENTED
        folder.mkdir()
        target = folder / 'Camp Form_mapping.xlsx'
        with mock.patch.object(pdf_generator.filedialog, 'asksaveasfilename',
                               return_value=str(target)):
            _press(app.export_mapping_file)
        assert target.exists()
        assert app._notices['analyse'] == (
            'success', "The mapping file was saved as Camp Form_mapping.xlsx.")

    def test_export_that_fails(self, tmp_path):
        app = _app(tmp_path)
        _with_fields(app, tmp_path)
        with mock.patch.object(pdf_generator.filedialog, 'asksaveasfilename',
                               return_value=str(tmp_path / INVENTED / 'no-folder' / 'm.xlsx')):
            _press(app.export_mapping_file)
        assert app._notices['analyse'] == (
            'error', "The mapping file could not be saved. If a file with that name is "
                     "open in Excel, close it and try again, or save it somewhere else.")

    def test_save_before_analysis_and_without_a_name(self, tmp_path):
        app = _app(tmp_path)
        _press(app.save_template_config)
        assert app._notices['analyse'] == (
            'warning', "There is nothing to save yet. Choose a PDF form and press "
                       "Analyse Fields first.")
        _with_fields(app, tmp_path)
        _press(app.save_template_config)
        assert app._notices['analyse'] == (
            'warning', "This template has no name. Press Analyse Fields again and "
                       "give it one, then save.")

    def test_save_names_the_file_and_says_the_mappings_went_too(self, tmp_path):
        app = _app(tmp_path)
        _with_fields(app, tmp_path)
        app.template_name_var.set('Camp Form')
        _press(app.save_template_config)
        assert app._notices['analyse'] == ('success', "The template was saved as Camp Form.json.")
        app.analyzed_fields[0].excel_column = 'Family Name'
        _press(app.save_template_config)
        assert app._notices['analyse'] == (
            'success', "The template was saved as Camp Form.json, with your column mappings.")
        assert str(tmp_path) not in app._notices['analyse'][1]

    def test_save_that_fails(self, tmp_path):
        app = _app(tmp_path)
        _with_fields(app, tmp_path)
        app.template_name_var.set('Camp Form')
        with mock.patch.object(pdf_generator.TemplateConfig, 'save_to_file',
                               side_effect=OSError(f"denied: /Users/{INVENTED}")):
            _press(app.save_template_config)
        assert app._notices['analyse'] == (
            'error', "The template could not be saved. Check that the templates folder "
                     "can be written to, then try again.")


# ── Loading a saved template (from the Analyse tab or the Generate tab) ──────

class TestLoadingATemplate:

    def _template(self, tmp_path, pdf_path):
        data = json.loads((REPO / 'tests' / 'fixtures' / 'v2_19' / 'template.json')
                          .read_text(encoding='utf-8'))
        data['pdf_path'] = str(pdf_path)
        path = tmp_path / 'Sample Exam Form 2026.json'
        path.write_text(json.dumps(data), encoding='utf-8')
        return path

    def test_loaded_is_said_on_both_tabs(self, tmp_path):
        app = _app(tmp_path)
        pdf = tmp_path / 'Sample Exam Form.pdf'
        build_seven_field_form(str(pdf))
        with mock.patch.object(pdf_generator, 'VisualPreviewGenerator'), \
                mock.patch.object(pdf_generator, 'PreviewRenderer'):
            _press(lambda: app.load_template_config(str(self._template(tmp_path, pdf))))
        message = ("Loaded the template Sample Exam Form 2026. Choose your spreadsheet, "
                   "then press Load & Preview Data.")
        assert app._notices['analyse'] == ('success', message)
        assert app._strip_state == ('success', message)

    def test_a_moved_pdf_is_named_without_its_folder(self, tmp_path):
        app = _app(tmp_path)
        gone = tmp_path / INVENTED / 'Sample Exam Form.pdf'
        _press(lambda: app.load_template_config(str(self._template(tmp_path, gone))))
        message = ("The template Sample Exam Form 2026 was not loaded: its PDF, "
                   "Sample Exam Form.pdf, is no longer where it was. Choose the PDF with "
                   "Browse on the Analyse Form tab and press Analyse Fields.")
        assert app._notices['analyse'] == ('error', message)
        assert app._strip_state == ('error', message)
        assert app.current_template is None

    def test_a_damaged_file_uses_the_plain_words_from_the_loader(self, tmp_path):
        app = _app(tmp_path)
        bad = tmp_path / INVENTED
        bad.mkdir()
        (bad / 'bad.json').write_text('{"template_name": ', encoding='utf-8')
        _press(lambda: app.load_template_config(str(bad / 'bad.json')))
        kind, message = app._notices['analyse']
        assert kind == 'error'
        assert message == ("The template was not loaded. That file is not a template this "
                           "app can read. It may be damaged or cut short. Analyse the PDF "
                           "again and save a new template.")
        assert app._strip_state == ('error', message)

    def test_any_other_failure_shows_no_error_text(self, tmp_path):
        app = _app(tmp_path)
        with mock.patch.object(pdf_generator.TemplateConfig, 'from_file',
                               side_effect=RuntimeError(f"bad value for {INVENTED}")):
            _press(lambda: app.load_template_config(str(tmp_path / 't.json')))
        assert app._notices['analyse'] == (
            'error', "The template was not loaded. Something went wrong while reading it. "
                     "The details are in app.log.")

    def test_the_generate_strip_is_left_alone_while_a_batch_runs(self, tmp_path):
        app = _app(tmp_path)
        app._generating = True
        app._strip_state = ('info', 'Creating PDF 2 of 9')
        with mock.patch.object(pdf_generator.TemplateConfig, 'from_file',
                               side_effect=RuntimeError('no')):
            _press(lambda: app.load_template_config(str(tmp_path / 't.json')))
        assert app._strip_state == ('info', 'Creating PDF 2 of 9')
        assert app._notices['analyse'][0] == 'error'


# ── The Map tab ──────────────────────────────────────────────────────────────

class TestMapTab:

    def _mapped_app(self, tmp_path):
        import pandas as pd
        app = _app(tmp_path)
        _with_fields(app, tmp_path)
        app.df = pd.DataFrame({'Surname': ['Quill-Fixture'], 'Student ID': ['00123']})
        app._mapping_edited = mock.MagicMock()
        return app

    def test_auto_map_says_how_many_matched(self, tmp_path):
        app = self._mapped_app(tmp_path)
        _press(app.auto_map_all_tab2)
        assert app._notices['map'] == (
            'info', "Matched 2 of 7 fields to a column by name. Not matched: Date_of_Birth, "
            "Year_Level, Approved and 2 more. Choose a column for them, or leave them "
            "blank on the PDF.")

    def test_auto_map_with_everything_matched(self, tmp_path):
        app = self._mapped_app(tmp_path)
        app.analyzed_fields = app.analyzed_fields[:2]
        _press(app.auto_map_all_tab2)
        assert app._notices['map'] == ('success', "Matched all 2 fields to a column by name.")

    def test_clear_says_what_it_did(self, tmp_path):
        app = self._mapped_app(tmp_path)
        _press(app._clear_all_mappings)
        assert app._notices['map'] == (
            'info', "All mappings were cleared. Press Auto-Map All to match them "
                    "again by name.")


# ── The Generate tab ─────────────────────────────────────────────────────────

class TestGenerateTab:

    def test_nothing_selected(self, tmp_path):
        app = _app(tmp_path)
        app._generating = False
        app.selected_rows = {'I000': {'selected': False}}
        _press(app.start_generation_tab3)
        assert app._strip_state == (
            'warning', "No rows are selected. Click a row to select it, or press "
                       "Select All, then press Generate.")


# ── Where the strips are, and that they take the keyboard ────────────────────

class TestTheStrips:

    def test_each_tab_has_one_in_its_pinned_bar(self):
        analyse = inspect.getsource(BulkPDFGenerator.setup_tab1_analyze)
        assert 'self.status_strip_analyse = StatusStrip(self.tab1_actions)' in analyse
        assert analyse.index('StatusStrip(self.tab1_actions)') < analyse.index(
            'action_frame = tk.Frame(self.tab1_actions')
        mapping = inspect.getsource(BulkPDFGenerator.setup_tab2_mapping)
        assert 'self.status_strip_map = StatusStrip(self.tab2_actions)' in mapping
        generate = inspect.getsource(BulkPDFGenerator.setup_tab3_generate)
        assert 'self.status_strip_tab3 = StatusStrip(self.tab3_actions)' in generate

    def test_the_map_tab_has_a_pinned_bar_like_the_other_two(self):
        source = inspect.getsource(BulkPDFGenerator.setup_ui)
        assert ('self.tab2_page, self.tab2_container, self.tab2_actions = '
                'self._make_page_with_action_bar()') in source

    def test_notify_reaches_the_strip_of_the_tab_named(self, tmp_path):
        app = _app(tmp_path)
        app.status_strip_analyse = mock.MagicMock()
        app.status_strip_map = mock.MagicMock()
        app._notify('analyse', 'error', 'one')
        app._notify('map', 'info', 'two')
        app.status_strip_analyse.show.assert_called_once_with('error', 'one', (), None)
        app.status_strip_map.show.assert_called_once_with('info', 'two', (), None)
        assert app._notices == {'analyse': ('error', 'one'), 'map': ('info', 'two')}

    def test_one_app_s_notices_are_not_another_s(self, tmp_path):
        first, second = make_app(), make_app()
        first._notify('analyse', 'error', 'one')
        assert second._notices == {}

    def test_a_question_puts_the_keyboard_on_its_button(self):
        source = inspect.getsource(widgets.StatusStrip.show)
        assert 'self.buttons[focus].focus_set()' in source
        assert "bootstyle='outline-primary'" in source


# ── Dialogs say it inside themselves ─────────────────────────────────────────

def _dialog(cls, **attrs):
    dialog = cls.__new__(cls)
    dialog.destroy = mock.MagicMock()
    for name, value in attrs.items():
        setattr(dialog, name, value)
    return dialog


class TestDialogs:

    def test_school_setup_needs_a_name_then_a_year(self):
        dialog = _dialog(dialogs.SchoolSetupDialog, name_var=Var('  '), year_var=Var('2026'))
        dialog.on_save()
        assert dialog.problem_text == "Enter your school name, then press Save."
        dialog.destroy.assert_not_called()

        dialog.name_var.set('Fixture Valley College')
        dialog.year_var.set('')
        dialog.on_save()
        assert dialog.problem_text == "Enter the academic year, then press Save."
        dialog.destroy.assert_not_called()

        dialog.year_var.set('2026')
        dialog.on_save()
        assert (dialog.result_name, dialog.result_year) == ('Fixture Valley College', '2026')
        dialog.destroy.assert_called_once_with()

    def test_template_name_cannot_be_blank(self):
        dialog = _dialog(dialogs.TemplateNameDialog, name_var=Var('   '))
        dialog.on_save()
        assert dialog.problem_text == "Enter a name for this template, then press Use this name."
        dialog.destroy.assert_not_called()
        dialog.name_var.set('Camp Form')
        dialog.on_save()
        assert dialog.result == 'Camp Form'
        dialog.destroy.assert_called_once_with()

    def test_a_combed_field_needs_a_length(self):
        field = mock.MagicMock(field_name='Student_Number')
        entry = mock.MagicMock()
        dialog = _dialog(dialogs.FieldTypeAuditDialog, fields=[field],
                         ftype_vars=[Var('Text-Combed')], combo_vars=[Var('Text')],
                         length_entries=[(entry, Var('abc'))], result=None)
        dialog.on_apply()
        assert dialog.problem_text == (
            "Student_Number is set to Text-Combed but has no length. Type how many "
            "boxes it has, as a number, then press Apply.")
        entry.focus_set.assert_called_once_with()
        dialog.destroy.assert_not_called()
        assert dialog.result is None

        dialog.length_entries[0][1].set('9')
        dialog.on_apply()
        assert dialog.result == [{'data_type': 'text', 'field_type': 'Text-Combed', 'length': 9}]
        dialog.destroy.assert_called_once_with()

    @pytest.mark.parametrize('cls', [dialogs.SchoolSetupDialog, dialogs.TemplateNameDialog,
                                     dialogs.FieldTypeAuditDialog])
    def test_each_dialog_has_a_line_for_the_message(self, cls):
        source = inspect.getsource(cls.__init__)
        assert 'self.problem_label = tk.Label(' in source
        assert "fg=C['error']" in source
