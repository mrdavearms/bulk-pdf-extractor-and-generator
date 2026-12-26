"""Faults found by the independent window review of 26 December 2026.

Each is checked by calling the app's real methods with no window
(tests/_headless.py). Every name here is invented.
"""
import inspect
import json
import os
from pathlib import Path
from unittest import mock

import pytest

import pdf_generator
import widgets
from pdf_generator import BulkPDFGenerator
from tests._headless import build_text_form, make_app
from tests.test_s2_inline_messages import _app, _with_fields
from tests.test_s4_preflight import CLEAN, MIXED, _HeldThread, _loaded_app, _toggle


class _TracedVar:
    """A tk.StringVar stand-in that calls its write traces, as Tk does."""

    def __init__(self, value=''):
        self._value, self._traces = value, []

    def get(self):
        return self._value

    def set(self, value):
        self._value = value
        for callback in self._traces:
            callback('name', '', 'write')

    def trace_add(self, _mode, callback):
        self._traces.append(callback)


def _ui(app):
    """The widgets of the other tabs that these methods touch."""
    for name in ('header_status', 'status_template', 'notebook', 'stats_label',
                 'preview_canvas', 'fields_tree', 'populate_recent_templates',
                 '_close_preview_generator'):
        setattr(app, name, mock.MagicMock())
    app.fields_tree.get_children.return_value = []
    app.naming_option_var = _TracedVar('auto')
    return app


def _generate_state(app):
    """The Generate button's state after the last change to it."""
    states = [call.kwargs['state'] for call in app.generate_btn_tab3.config.call_args_list
              if 'state' in call.kwargs]
    return str(states[-1])


def _batches_started(app, **options):
    """Press Generate; how many batches began."""
    _HeldThread.made = []
    with mock.patch.object(pdf_generator.threading, 'Thread', _HeldThread):
        app.start_generation_tab3(**options)
    return len(_HeldThread.made)


def _template_file(folder, pdf, columns):
    """A saved template for pdf, with these field-to-column matches."""
    saved = json.loads((Path(__file__).parent / 'fixtures/v2_19/template.json').read_text())
    saved.update(pdf_path=str(pdf), field_excel_columns=columns, field_type_overrides={})
    path = folder / f"{saved['template_name']}.json"
    path.write_text(json.dumps(saved))
    return path


def _no_preview(action, *args):
    """Run action without opening the PDF preview."""
    with mock.patch.object(pdf_generator, 'VisualPreviewGenerator'), \
            mock.patch.object(pdf_generator, 'PreviewRenderer'):
        action(*args)


# ── 1. Another spreadsheet chosen, but not loaded ────────────────────────────

class TestAnotherSpreadsheetChosen:

    def _app(self, tmp_path):
        app = _ui(_loaded_app(tmp_path, CLEAN))
        app.excel_file_path = _TracedVar(app.excel_file_path.get())
        app._watch_spreadsheet_path_tab3()
        folder = tmp_path / 'new'
        folder.mkdir()
        self.new = folder / '9B.csv'
        self.new.write_text(CLEAN.replace('Quill', 'Newkid'))
        return app

    def _browse_to(self, app, path):
        with mock.patch.object(pdf_generator.filedialog, 'askopenfilename',
                               return_value=str(path)):
            app.select_excel_tab3()

    def test_generate_goes_off_and_the_strip_says_what_to_press(self, tmp_path):
        app = self._app(tmp_path)
        self._browse_to(app, self.new)
        assert _generate_state(app) == 'disabled'
        kind, text = app._strip_state
        assert kind == 'warning'
        assert '9B.csv' in text and 'Load & Preview Data' in text

    def test_ticking_a_row_does_not_switch_it_back_on(self, tmp_path):
        app = self._app(tmp_path)
        self._browse_to(app, self.new)
        app.select_all_tab3()
        assert _generate_state(app) == 'disabled'

    def test_the_old_rows_are_never_generated(self, tmp_path):
        app = self._app(tmp_path)
        self._browse_to(app, self.new)
        assert _batches_started(app) == 0
        assert _batches_started(app, confirmed=True) == 0
        assert app._strip_state[0] == 'warning'
        assert 'Load & Preview Data' in app._strip_state[1]

    def test_loading_it_brings_generate_back(self, tmp_path):
        app = self._app(tmp_path)
        self._browse_to(app, self.new)
        app.load_data_tab3()
        assert _generate_state(app) == 'normal'
        assert _batches_started(app) == 1

    def test_choosing_the_loaded_file_again_brings_generate_back(self, tmp_path):
        app = self._app(tmp_path)
        self._browse_to(app, self.new)
        self._browse_to(app, tmp_path / 'students.csv')
        assert _generate_state(app) == 'normal'
        assert app._strip_state == ('success', '3 rows ready.')

    def test_a_running_batch_keeps_its_message(self, tmp_path):
        app = self._app(tmp_path)
        assert _batches_started(app) == 1
        running = app._strip_state
        self._browse_to(app, self.new)
        assert app._strip_state == running

    def test_when_that_batch_ends_the_button_says_why_it_is_off(self, tmp_path):
        app = self._app(tmp_path)
        assert _batches_started(app) == 1
        self._browse_to(app, self.new)
        app._generating = False
        app.update_selection_count_tab3()
        assert app.generate_btn_tab3.config.call_args == mock.call(
            text="Generate PDFs (load the spreadsheet first)", state='disabled')

    def test_the_window_watches_the_path(self):
        source = inspect.getsource(BulkPDFGenerator.setup_tab3_generate)
        assert 'self._watch_spreadsheet_path_tab3()' in source


# ── 2. A template loaded, or another form analysed, with rows on screen ──────

class TestTheFormIsReplaced:

    # A surname is too long for the Code boxes and is no answer for a tick box.
    BAD_MATCHES = {'Code': 'Surname', 'State': 'Surname', 'Approved': 'Surname'}

    def _load_template(self, app, tmp_path):
        path = _template_file(tmp_path, tmp_path / 'form.pdf', self.BAD_MATCHES)
        _no_preview(app.load_template_config, str(path))

    def test_a_template_load_checks_the_rows_again(self, tmp_path):
        app = _ui(_loaded_app(tmp_path, CLEAN))
        assert app._check_counts == (3, 0, 0)
        self._load_template(app, tmp_path)
        assert app._check_counts[1] == 3
        kind, text = app._strip_state
        assert kind == 'error'
        assert text.startswith('Loaded the template') and '3 rows have problems' in text
        assert all(status.startswith('Problem') for status in app.tree_tab3.statuses().values())

    def test_generate_then_asks_before_it_starts(self, tmp_path):
        app = _ui(_loaded_app(tmp_path, CLEAN))
        self._load_template(app, tmp_path)
        assert _batches_started(app) == 0
        assert 'Generate anyway?' in app._strip_state[1]

    def test_a_row_left_out_stays_out(self, tmp_path):
        app = _ui(_loaded_app(tmp_path, CLEAN))
        _toggle(app, 2)
        self._load_template(app, tmp_path)
        included = [row['values'][0] for row in app.tree_tab3.items.values()]
        assert included == ['No', 'Yes', 'Yes']
        assert app._check_counts[1] == 2

    def test_analysing_another_form_lists_its_columns(self, tmp_path):
        app = _ui(_loaded_app(tmp_path, CLEAN))
        other = tmp_path / 'other.pdf'
        build_text_form(str(other), ['Surname', 'Nickname'])
        app.pdf_template_path.set(str(other))
        app._review_field_types = mock.MagicMock()
        _no_preview(app.analyze_pdf_fields)
        assert [f.field_name for f in app._preview_columns] == ['Surname']
        assert 'Nickname' in app.validation_text_tab3.text

    def test_with_nothing_loaded_the_next_step_is_the_spreadsheet(self, tmp_path):
        app = _ui(_loaded_app(tmp_path, CLEAN))
        app.df = None
        self._load_template(app, tmp_path)
        assert app._strip_state[1].endswith(
            'Choose your spreadsheet, then press Load & Preview Data.')


# ── 3. Return with Num Lock on ───────────────────────────────────────────────

class TestReturnPressesButtons:

    def _bound(self, platform):
        """{(class, sequence): handler} after installing for one platform."""
        root = mock.MagicMock()
        with mock.patch.object(widgets.sys, 'platform', platform):
            widgets.install_keyboard(root)
        return {call.args[:2]: call.args[2] for call in root.bind_class.call_args_list}

    @pytest.mark.parametrize('platform', ['win32', 'linux'])
    def test_num_lock_does_not_take_return_away(self, platform):
        # Tk reads Command as Mod1, and Mod1 is Num Lock on Windows.
        bound = self._bound(platform)
        for cls in ('TButton', 'TCheckbutton', 'TRadiobutton'):
            sequences = [sequence for name, sequence in bound if name == cls]
            assert sorted(sequences) == ['<Control-Return>', '<KP_Enter>', '<Return>']

    def test_command_return_is_still_left_to_generate_on_a_mac(self):
        bound = self._bound('darwin')
        button = mock.MagicMock()
        for sequence in ('<Command-Return>', '<Control-Return>'):
            assert bound['TButton', sequence](mock.MagicMock(widget=button)) is None
        button.invoke.assert_not_called()
        assert bound['TButton', '<Return>'](mock.MagicMock(widget=button)) == 'break'
        button.invoke.assert_called_once_with()


# ── 4. Quitting a Mac app during a batch ─────────────────────────────────────

class TestQuitOnAMac:

    def _quit_command(self, platform):
        """The app, and what Command+Q runs (None: Tk's own, which just exits)."""
        app = make_app()
        app.root = mock.MagicMock()
        app._show_close_confirm = mock.MagicMock()
        app._close_preview_generator = mock.MagicMock()
        with mock.patch.object(pdf_generator.sys, 'platform', platform):
            app._ask_before_closing()
        commands = {call.args[0]: call.args[1]
                    for call in app.root.createcommand.call_args_list}
        return app, commands.get('::tk::mac::Quit')

    def test_during_a_batch_it_asks_first(self):
        app, quit_app = self._quit_command('darwin')
        app._generating = True
        quit_app()
        app._show_close_confirm.assert_called_once_with()
        app.root.destroy.assert_not_called()

    def test_with_nothing_running_it_closes(self):
        app, quit_app = self._quit_command('darwin')
        quit_app()
        app._show_close_confirm.assert_not_called()
        app.root.destroy.assert_called_once_with()

    def test_other_computers_have_no_such_command(self):
        app, quit_app = self._quit_command('win32')
        assert quit_app is None
        assert app.root.protocol.call_args.args == ('WM_DELETE_WINDOW', app.on_closing)

    def test_the_app_sets_it_up_when_it_starts(self):
        assert 'self._ask_before_closing()' in inspect.getsource(BulkPDFGenerator.__init__)


# ── 5. Home blank when its tab is shown again ────────────────────────────────

class TestContentIsDrawnAgain:

    def _frame(self):
        """A ScrollableFrame built on stand-ins for Tk's own widgets."""
        with mock.patch.object(widgets.ttk.Frame, '__init__', return_value=None), \
                mock.patch.object(widgets.ttk.Frame, 'bind'), \
                mock.patch.object(widgets.ttk, 'Scrollbar'), \
                mock.patch.object(widgets.tk, 'Frame'), \
                mock.patch.object(widgets.tk, 'Canvas'), \
                mock.patch.object(widgets.ScrollableFrame, '_install_wheel_dispatcher'):
            return widgets.ScrollableFrame(None)

    def test_showing_the_page_redraws_its_content_once_idle(self):
        frame = self._frame()
        handlers = {call.args[0]: call.args[1] for call in frame.canvas.bind.call_args_list}
        handlers['<Map>'](mock.MagicMock())
        frame.canvas.itemconfigure.assert_not_called()      # not while it is being shown
        frame.canvas.after_idle.call_args.args[0]()
        (item,), options = frame.canvas.itemconfigure.call_args
        assert item == frame.canvas.create_window.return_value
        assert options, "with no option Tk only reads the settings: nothing is redrawn"

    def test_a_page_closed_meanwhile_is_no_error(self):
        frame = self._frame()
        frame.canvas.itemconfigure.side_effect = widgets.tk.TclError
        frame._redraw_content()


# ── 6. A template whose PDF cannot be read ───────────────────────────────────

class TestTemplateWithADamagedPdf:

    def _loaded_over_a_good_form(self, tmp_path):
        app = _app(tmp_path)
        good = _with_fields(app, tmp_path)
        app.template_name_var.set('Camp Form')
        damaged = tmp_path / 'damaged.pdf'
        damaged.write_text('not a PDF')
        template = _template_file(tmp_path / 'templates', damaged, {'Nickname': 'Known as'})
        before = template.read_text()
        app.load_template_config(str(template))
        assert app._notices['analyse'][0] == 'error'
        return app, good, template, before

    def test_the_form_on_screen_stays_as_it_was(self, tmp_path):
        app, good, _template, _before = self._loaded_over_a_good_form(tmp_path)
        assert app.current_template is None
        assert app.pdf_template_path.get() == str(good)
        assert app.template_name_var.get() == 'Camp Form'
        assert 'Surname' in [f.field_name for f in app.analyzed_fields]

    def test_saving_next_leaves_that_template_alone(self, tmp_path):
        app, good, template, before = self._loaded_over_a_good_form(tmp_path)
        app.save_template_config()
        assert template.read_text() == before
        saved = json.loads((template.parent / 'Camp Form.json').read_text())
        assert saved['pdf_path'] == str(good)


# ── 7. Saving after another form is chosen but not analysed ──────────────────

class TestSaveAfterChoosingAnotherForm:

    def _app(self, tmp_path):
        app = _app(tmp_path)
        _with_fields(app, tmp_path)
        app.template_name_var.set('Camp')
        self.other = tmp_path / 'Other.pdf'
        build_text_form(str(self.other), ['Nickname'])
        with mock.patch.object(pdf_generator.filedialog, 'askopenfilename',
                               return_value=str(self.other)):
            app.select_pdf_tab1()
        return app

    def test_nothing_is_saved_and_the_tab_says_why(self, tmp_path):
        app = self._app(tmp_path)
        app.save_template_config()
        assert list((tmp_path / 'templates').glob('*.json')) == []
        assert app._notices['analyse'] == (
            'warning', "The template was not saved: the fields below are from "
                       "Camp Form.pdf, not from Other.pdf. Press Analyse Fields, then save.")

    def test_once_analysed_it_saves_that_form(self, tmp_path):
        app = _ui(self._app(tmp_path))
        app._review_field_types = mock.MagicMock()
        _no_preview(app.analyze_pdf_fields)
        app.save_template_config()
        (path,) = (tmp_path / 'templates').glob('*.json')
        saved = json.loads(path.read_text())
        assert saved['pdf_path'] == str(self.other)
        assert list(saved['field_data_types']) == ['Nickname']


# ── 8. Home step 3 after the spreadsheet was corrected ───────────────────────

class TestHomeReadsAnEditedSpreadsheet:

    def _app(self, tmp_path, csv_text):
        app = _ui(_loaded_app(tmp_path, csv_text))
        app.tab3_page = 'the Generate tab'
        app.load_btn_tab3 = mock.MagicMock()
        app.load_pressed_tab3 = mock.MagicMock(side_effect=app.load_data_tab3)
        return app

    def test_corrected_rows_are_used(self, tmp_path):
        app = self._app(tmp_path, MIXED)
        assert app._check_counts[1]
        (tmp_path / 'students.csv').write_text(CLEAN)
        app.home_continue()
        assert app._check_counts == (3, 0, 0)
        assert _generate_state(app) == 'normal'
        assert _batches_started(app) == 1

    def test_an_edit_that_keeps_the_size_is_seen(self, tmp_path):
        app = self._app(tmp_path, CLEAN)
        data = tmp_path / 'students.csv'
        data.write_bytes(data.read_bytes().replace(b'Quill', b'Quilt'))
        later = os.stat(data).st_mtime_ns + 2_000_000_000
        os.utime(data, ns=(later, later))
        app.home_continue()
        assert app.df['Surname'].iloc[0] == 'Quilt-Fixture'

    def test_an_unchanged_file_is_not_read_again(self, tmp_path):
        app = self._app(tmp_path, CLEAN)
        app.home_continue()
        app.load_pressed_tab3.assert_not_called()


# ── 9. What the last form left on screen ─────────────────────────────────────

class TestTheLastFormIsTakenOffTheScreen:

    def _with_picture(self, tmp_path):
        """A form analysed, with one of its fields shown in the preview."""
        app = _ui(_loaded_app(tmp_path, CLEAN))
        app.preview_image = 'a picture of form.pdf'
        app.preview_empty_note = mock.MagicMock()
        app._review_field_types = mock.MagicMock()
        self.other = tmp_path / 'other.pdf'
        build_text_form(str(self.other), ['Surname', 'Student_ID', 'Nickname'])
        return app

    def _assert_no_picture(self, app):
        app.preview_canvas.delete.assert_called_with('all')
        app.preview_empty_note.show.assert_called_with(True)
        assert app.preview_image is None

    def test_analysing_another_form_clears_the_picture(self, tmp_path):
        app = self._with_picture(tmp_path)
        app.pdf_template_path.set(str(self.other))
        _no_preview(app.analyze_pdf_fields)
        self._assert_no_picture(app)

    def test_loading_a_template_for_another_form_clears_it_too(self, tmp_path):
        app = self._with_picture(tmp_path)
        _no_preview(app.load_template_config, str(_template_file(tmp_path, self.other, {})))
        self._assert_no_picture(app)
        assert 'no longer exist' not in app.validation_text_tab3.text

    def test_new_fields_are_not_called_missing(self, tmp_path):
        app = self._with_picture(tmp_path)
        app.pdf_template_path.set(str(self.other))
        _no_preview(app.start_generation_tab3)
        assert 'Nickname' in app.validation_text_tab3.text      # it has no column
        assert 'no longer exist' not in app.validation_text_tab3.text
