# tests/test_s5_keyboard.py
"""Stage 3, step S5: every action can be reached with the keyboard alone.

The first half needs no window: it reads the table of shortcuts, presses the
app's real methods and reads the source for the bindings. The last class
drives the real window with key presses only, from the Home tab to a folder
of PDFs made from the sample files; it skips where Tk has no display. Every
name is invented.
"""
import inspect
import logging
import os
import re
import subprocess
import sys
import tempfile
import time
import tkinter as tk
import traceback
import unittest
from pathlib import Path
from unittest import mock

import pytest

import dialogs
import pdf_generator
import widgets
from pdf_generator import BulkPDFGenerator
from tests._headless import make_app


# ── The table of shortcuts ───────────────────────────────────────────────────

class TestShortcutTable:

    def test_the_three_shortcuts(self):
        table = widgets.shortcut_table('win32')
        assert [(s.action, s.keys) for s in table] == [
            ('open_form', 'Ctrl+O'), ('load_data', 'Ctrl+L'), ('generate', 'Ctrl+G')]

    def test_command_on_macos_and_control_elsewhere(self):
        for platform, modifier, word in (('darwin', 'Command', 'Cmd'),
                                         ('win32', 'Control', 'Ctrl'),
                                         ('linux', 'Control', 'Ctrl')):
            for shortcut in widgets.shortcut_table(platform):
                assert shortcut.keys.startswith(word + '+'), (platform, shortcut)
                for sequence in shortcut.sequences:
                    assert sequence.startswith(f'<{modifier}-'), (platform, sequence)

    def test_no_plain_key_is_bound_so_typing_never_sets_one_off(self):
        for platform in ('darwin', 'win32', 'linux'):
            sequences = [s for shortcut in widgets.shortcut_table(platform)
                         for s in shortcut.sequences]
            sequences += list(widgets.select_all_sequences(platform))
            for sequence in sequences:
                assert re.fullmatch(r'<(Command|Control)-[A-Za-z_]+>', sequence), sequence

    def test_each_letter_is_bound_in_both_cases(self):
        # With Caps Lock on, Tk reports the capital letter.
        for shortcut in widgets.shortcut_table('win32'):
            letter = shortcut.keys[-1]
            assert f'<Control-{letter.lower()}>' in shortcut.sequences
            assert f'<Control-{letter.upper()}>' in shortcut.sequences

    def test_generate_also_has_return(self):
        generate = widgets.shortcut_table('darwin')[2]
        assert '<Command-Return>' in generate.sequences
        assert '<Command-KP_Enter>' in generate.sequences

    def test_every_shortcut_has_a_method_on_the_app(self):
        for shortcut in widgets.shortcut_table():
            assert callable(getattr(BulkPDFGenerator, f'shortcut_{shortcut.action}'))

    def test_the_words_shown_on_the_home_tab(self):
        assert widgets.shortcut_words('darwin') == (
            "Keyboard: Cmd+O to choose the PDF form, Cmd+L to load the spreadsheet, "
            "Cmd+G or Cmd+Return to create the PDFs.")
        assert widgets.shortcut_words('win32') == (
            "Keyboard: Ctrl+O to choose the PDF form, Ctrl+L to load the spreadsheet, "
            "Ctrl+G or Ctrl+Return to create the PDFs.")
        assert 'shortcut_words()' in inspect.getsource(BulkPDFGenerator.setup_tab0_home)

    def test_select_all_in_the_record_list(self):
        assert widgets.select_all_sequences('darwin') == ('<Command-a>', '<Command-A>')
        assert widgets.select_all_sequences('win32') == ('<Control-a>', '<Control-A>')


# ── Where the keys are wired ─────────────────────────────────────────────────

class TestBindingsInTheSource:

    def test_the_table_is_what_gets_bound(self):
        source = inspect.getsource(BulkPDFGenerator._install_keyboard)
        assert 'install_keyboard(self.root)' in source
        assert 'for shortcut in shortcut_table():' in source
        assert "getattr(self, f'shortcut_{shortcut.action}')" in source
        assert '_install_keyboard()' in inspect.getsource(BulkPDFGenerator.setup_ui)

    def test_return_presses_the_focused_button_tick_box_or_radio(self):
        source = inspect.getsource(widgets.install_keyboard)
        assert "for cls in ('TButton', 'TCheckbutton', 'TRadiobutton'):" in source
        assert "for sequence in ('<Return>', '<KP_Enter>'):" in source

    def test_the_wheel_does_not_change_a_dropdown(self):
        source = inspect.getsource(widgets.install_keyboard)
        assert "root.unbind_class('TCombobox', sequence)" in source

    def test_return_in_a_path_box_does_its_rows_main_action(self):
        analyse = inspect.getsource(BulkPDFGenerator.setup_tab1_analyze)
        assert "entry.bind(sequence, lambda e: self.analyze_pdf_fields() or 'break')" in analyse
        generate = inspect.getsource(BulkPDFGenerator.setup_tab3_generate)
        assert "entry.bind(sequence, lambda e: self.load_pressed_tab3() or 'break')" in generate

    def test_the_record_list_takes_space_and_select_all(self):
        source = inspect.getsource(BulkPDFGenerator._build_treeview_in)
        assert "self.tree_tab3.bind('<space>', self.toggle_focused_rows_tab3)" in source
        assert 'for sequence in select_all_sequences():' in source

    def test_the_field_list_can_be_edited_without_a_mouse(self):
        source = inspect.getsource(BulkPDFGenerator.setup_tab1_analyze)
        assert "for sequence in ('<Return>', '<KP_Enter>', '<F2>', '<space>'):" in source
        assert 'self.fields_tree.bind(sequence, self._edit_selected_field_type)' in source

    def test_escape_answers_an_inline_question_with_its_safe_choice(self):
        source = inspect.getsource(BulkPDFGenerator._escape_pressed)
        assert 'self.keep_going()' in source and 'strip.dismiss()' in source
        assert "self.root.bind('<Escape>', self._escape_pressed" in inspect.getsource(
            BulkPDFGenerator._install_keyboard)
        ask = inspect.getsource(BulkPDFGenerator._ask_generate_anyway_tab3)
        assert 'focus=1' in ask     # "Go back", the choice that writes nothing

    @pytest.mark.parametrize('cls', [dialogs.SchoolSetupDialog, dialogs.TemplateNameDialog,
                                     dialogs.FieldTypeAuditDialog])
    def test_each_dialog_has_return_escape_and_a_close_button(self, cls):
        assert '_dialog_buttons(self, ' in inspect.getsource(cls.__init__)
        buttons = inspect.getsource(dialogs._dialog_buttons)
        assert "dialog.bind('<Return>', on_return)" in buttons
        assert "dialog.bind('<Escape>', lambda e: quiet_command())" in buttons
        assert "dialog.protocol('WM_DELETE_WINDOW', quiet_command)" in buttons

    def test_the_sheet_picker_too(self):
        source = inspect.getsource(BulkPDFGenerator._pick_excel_sheet)
        assert "dialog.bind('<Escape>', lambda e: on_cancel())" in source
        assert "dialog.protocol('WM_DELETE_WINDOW', on_cancel)" in source

    def test_the_school_link_in_the_header_can_be_reached_with_tab(self):
        source = inspect.getsource(BulkPDFGenerator.setup_ui)
        assert 'self.header_school = LinkLabel(' in source
        link = inspect.getsource(widgets.LinkLabel)
        assert 'takefocus=1' in link
        assert "'<Return>'" in link and "'<space>'" in link

    def test_a_shortcut_does_nothing_while_a_dialog_is_open(self):
        source = inspect.getsource(BulkPDFGenerator._run_shortcut)
        assert 'grab_current() is not None' in source

    def test_tab_into_a_scrolled_page_brings_the_focus_into_view(self):
        source = inspect.getsource(widgets.ScrollableFrame._install_wheel_dispatcher)
        assert 'self.bind_all("<FocusIn>", ScrollableFrame._dispatch_focus' in source

    def test_the_wheel_is_bound_for_mice_and_tk9_trackpads(self):
        source = inspect.getsource(widgets.ScrollableFrame._install_wheel_dispatcher)
        for sequence in ('<MouseWheel>', '<TouchpadScroll>', '<Button-4>', '<Button-5>'):
            assert sequence in source


class _Event:
    def __init__(self, delta=0, num=None):
        self.delta, self.num = delta, num


class TestWheelArithmetic:

    def test_one_notch_on_each_system(self):
        assert widgets.wheel_units(_Event(delta=-120), 'win32') == 1
        assert widgets.wheel_units(_Event(delta=120), 'win32') == -1
        assert widgets.wheel_units(_Event(delta=-3), 'darwin') == 3
        assert widgets.wheel_units(_Event(delta=-240), 'darwin') == 2     # Tk 9
        assert widgets.wheel_units(_Event(num=4), 'linux') == -3
        assert widgets.wheel_units(_Event(num=5), 'linux') == 3

    def test_trackpad_distance_is_the_signed_low_sixteen_bits(self):
        assert widgets.touchpad_delta_y(_Event(delta=5)) == 5
        assert widgets.touchpad_delta_y(_Event(delta=0xFFFB)) == -5
        assert widgets.touchpad_delta_y(_Event(delta=(3 << 16) | 0xFFFE)) == -2
        assert widgets.touchpad_delta_y(_Event(delta='??')) == 0


# ── The app's own methods, with no window ────────────────────────────────────

class _Tree:
    """Enough of a Treeview for the record list's keyboard methods."""

    def __init__(self, rows):
        self.rows = {iid: ['Yes', n + 2, 'Sample'] for n, iid in enumerate(rows)}
        self._focus, self._selection = '', ()

    def get_children(self):
        return tuple(self.rows)

    def focus(self, item=None):
        if item is None:
            return self._focus
        self._focus = item

    def selection(self):
        return self._selection

    def selection_set(self, *items):
        self._selection = tuple(items)

    def item(self, iid, option=None, values=None):
        if values is not None:
            self.rows[iid] = list(values)
        return self.rows[iid]


def _list_app():
    app = make_app()
    app._generating = app._loading = False
    app.tree_tab3 = _Tree(['I001', 'I002', 'I003'])
    app.selected_rows = {iid: {'index': n, 'selected': True}
                         for n, iid in enumerate(app.tree_tab3.rows)}
    app.update_selection_count_tab3 = mock.MagicMock()
    app._schedule_recheck_tab3 = mock.MagicMock()
    return app


class TestRecordListKeys:

    def test_space_unticks_then_ticks_the_row_the_arrow_keys_are_on(self):
        app = _list_app()
        app.tree_tab3.focus('I002')
        assert app.toggle_focused_rows_tab3() == 'break'
        assert [r['selected'] for r in app.selected_rows.values()] == [True, False, True]
        assert app.tree_tab3.rows['I002'][0] == ''
        app.toggle_focused_rows_tab3()
        assert [r['selected'] for r in app.selected_rows.values()] == [True, True, True]
        assert app.tree_tab3.rows['I002'][0] == 'Yes'
        assert app._schedule_recheck_tab3.call_count == 2

    def test_space_on_several_highlighted_rows_moves_them_together(self):
        app = _list_app()
        app.selected_rows['I003']['selected'] = False
        app.tree_tab3.selection_set('I002', 'I003')
        app.toggle_focused_rows_tab3()
        # They follow the first one: it was ticked, so both are now unticked.
        assert [r['selected'] for r in app.selected_rows.values()] == [True, False, False]

    def test_space_with_no_row_does_nothing(self):
        app = _list_app()
        app.toggle_focused_rows_tab3()
        app.update_selection_count_tab3.assert_not_called()

    def test_tab_into_the_list_lands_on_its_first_row(self):
        app = _list_app()
        app._tree_focus_in_tab3()
        assert app.tree_tab3.focus() == 'I001'
        assert app.tree_tab3.selection() == ('I001',)
        app.tree_tab3.focus('I003')
        app._tree_focus_in_tab3()           # a row already has it: left alone
        assert app.tree_tab3.focus() == 'I003'


class TestShortcutMethods:

    def _app(self):
        app = make_app()
        app._generating = app._loading = False
        app.notebook = mock.MagicMock()
        app.tab1_page, app.tab3_page = 'tab1', 'tab3'
        app.select_pdf_tab1 = mock.MagicMock()
        app.select_pdf_tab3 = mock.MagicMock()
        app.select_excel_tab3 = mock.MagicMock()
        app.load_pressed_tab3 = mock.MagicMock()
        app.start_generation_tab3 = mock.MagicMock()
        app.generate_btn_tab3 = mock.MagicMock()
        app.load_btn_tab3 = mock.MagicMock()
        return app

    def test_open_form_uses_the_chooser_of_the_tab_in_front(self):
        app = self._app()
        app.notebook.select.return_value = 'tab1'
        app.shortcut_open_form()
        app.select_pdf_tab1.assert_called_once_with()
        app.notebook.select.return_value = 'tab0'
        app.shortcut_open_form()
        app.select_pdf_tab3.assert_called_once_with()

    def test_load_data_asks_for_a_spreadsheet_when_none_is_chosen(self):
        app = self._app()
        app.shortcut_load_data()            # the chooser was cancelled
        app.select_excel_tab3.assert_called_once_with()
        app.load_pressed_tab3.assert_not_called()

        app.excel_file_path.set('/invented/Year 9 camp.xlsx')
        app.shortcut_load_data()
        app.notebook.select.assert_called_with('tab3')
        app.load_pressed_tab3.assert_called_once_with()

    def test_generate_with_nothing_loaded_says_what_to_do(self):
        app = self._app()
        app.shortcut_generate()
        app.start_generation_tab3.assert_not_called()
        assert app._strip_state == (
            'warning', "There is nothing to create yet. Choose your PDF form and "
                       "spreadsheet, then press Load & Preview Data.")

    def test_generate_presses_the_generate_button(self):
        app = self._app()
        app.df = object()
        app.shortcut_generate()
        app.notebook.select.assert_called_with('tab3')
        app.start_generation_tab3.assert_called_once_with()

    def test_nothing_starts_twice_while_the_app_is_busy(self):
        app = self._app()
        app.df = object()
        app._generating = True
        app.shortcut_generate()
        app.shortcut_load_data()
        app.start_generation_tab3.assert_not_called()
        app.load_pressed_tab3.assert_not_called()

    def test_a_shortcut_waits_for_an_open_dialog(self):
        app = self._app()
        app.root = mock.MagicMock()
        handler = mock.MagicMock()
        app.root.grab_current.return_value = object()      # a dialog has the keyboard
        assert app._run_shortcut(handler) is None
        handler.assert_not_called()
        app.root.grab_current.return_value = None
        assert app._run_shortcut(handler) == 'break'
        handler.assert_called_once_with()


class TestEscape:

    def test_escape_on_a_strip_presses_its_safe_button(self):
        strip = widgets.StatusStrip.__new__(widgets.StatusStrip)
        strip.safe_button = None
        assert strip.dismiss() is False
        strip.safe_button = mock.MagicMock()
        assert strip.dismiss() is True
        strip.safe_button.invoke.assert_called_once_with()

    def test_escape_keeps_a_running_batch_going(self):
        app = make_app()
        app._close_confirm = mock.MagicMock()
        app._close_confirm.winfo_ismapped.return_value = True
        app._close_keep_btn = mock.MagicMock()
        app._close_keep_btn.cget.return_value = 'normal'
        app.keep_going = mock.MagicMock()
        assert app._escape_pressed() == 'break'
        app.keep_going.assert_called_once_with()


REPO = Path(__file__).resolve().parent.parent
NO_DISPLAY = 77     # the child's exit code when Tk cannot start


def _run_in_its_own_process(case_name):
    """Run one window-driving TestCase from this file in a fresh Python.

    ttkbootstrap keeps one Style for the life of the process, tied to the
    first Tk root it met, so a second app window in the same process fails.
    tests/test_verify_e2e.py runs its window in a subprocess for the same reason.
    The child also finds out whether there is a display (exit NO_DISPLAY), so
    this process never opens Tk for it.
    """
    env = dict(os.environ, PYTHONIOENCODING='utf-8', PYTHONPATH=str(REPO))
    return subprocess.run([sys.executable, str(Path(__file__).resolve()), case_name],
                          capture_output=True, text=True, encoding='utf-8',
                          timeout=180, env=env, cwd=str(REPO))


# ── The real window, keys only ───────────────────────────────────────────────

class TestKeyboardOnlyWalkThrough(unittest.TestCase):
    """Home to a folder of PDFs without the mouse, using the sample files."""

    def test_from_home_to_generated_pdfs(self):
        result = _run_in_its_own_process('KeyboardWalk')
        if result.returncode == NO_DISPLAY:
            self.skipTest("no display for Tk")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


class KeyboardWalk(unittest.TestCase):
    """The walk itself. Run by the test above, in a process of its own."""

    __test__ = False        # not collected by pytest: see _run_in_its_own_process

    def setUp(self):
        try:
            self.root = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(f"no display for Tk: {exc}")
        self.errors = []
        self.root.report_callback_exception = (
            lambda *exc: self.errors.append(''.join(traceback.format_exception(*exc))))
        self.data_dir = tempfile.TemporaryDirectory()

    def tearDown(self):
        # The app closes the form it has open when its window is closed. The
        # test destroys the window directly, so it does that step itself:
        # Windows will not delete a folder that holds an open file.
        app = getattr(self, 'app', None)
        if app is not None:
            app._close_preview_generator()
        try:
            self.root.destroy()
        except tk.TclError:
            pass
        logger = logging.getLogger('bulk_pdf_generator')
        for handler in list(logger.handlers):
            if self.data_dir.name in getattr(handler, 'baseFilename', ''):
                logger.removeHandler(handler)
                handler.close()
        self.data_dir.cleanup()

    # -- keys --

    def focused(self):
        """The widget the keyboard is on, whether or not the window is in front."""
        name = self.root.tk.call('focus', '-lastfor', '.')
        return self.root.nametowidget(str(name))

    def press(self, sequence):
        self.focused().event_generate(sequence)
        self.root.update()

    def tab_to(self, widget, limit=60):
        """Press Tab until the keyboard is on widget; the stops passed on the way."""
        seen = []
        for _ in range(limit):
            if self.focused() is widget:
                return seen
            seen.append(self.focused())
            self.press('<Tab>')
        self.fail(f"Tab never reached {widget}; it stopped at "
                  f"{[w.winfo_class() for w in seen[:12]]}...")

    def wait_until(self, condition, seconds=60):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            self.root.update()
            if condition():
                return
            time.sleep(0.02)
        self.fail(f"timed out waiting for the app: {self.app._strip_state}, "
                  f"errors {self.errors}")

    def run_in_mainloop(self, script):
        """Run script inside Tk's main loop, as the app runs.

        The batch's worker thread hands its progress back to the main thread,
        which only takes it while the main loop is running.
        """
        outcome = {}

        def go():
            try:
                script()
            except BaseException as exc:    # an assertion: report it after the loop
                outcome['error'] = exc
            finally:
                self.root.quit()

        self.root.after(50, go)
        self.root.mainloop()
        if 'error' in outcome:
            raise outcome['error']

    def walk(self, app, generate):
        self.root.update()
        # Bring the window to the front without moving the keyboard: key
        # presses only reach a window that has the system's focus.
        self.focused().focus_force()
        self.root.update()

        # First run: the school card has the keyboard. Escape is "Not now".
        self.assertIs(self.focused(), app.home_school_name_entry)
        self.press('<Escape>')
        self.assertTrue(app.settings.school_prompt_shown)
        self.assertIsNone(app.home_school_card)

        # Tab from the first step to the sample button, in reading order.
        self.assertIs(self.focused(), app.home_steps['form']['button'])
        stops = self.tab_to(app.home_sample_btn)
        self.assertEqual(stops, [app.home_steps['form']['button'],
                                 app.home_steps['data']['button']],
                         "step 3 is switched off, so Tab passes it by")

        # Return presses the focused button: the sample is made and loaded.
        self.press('<Return>')
        self.assertEqual(len(app.df), 5)
        self.assertIs(self.focused(), app.home_steps['go']['button'])
        self.press('<Return>')
        self.assertEqual(app.notebook.select(), str(app.tab3_page))
        self.assertIs(self.focused(), app.generate_btn_tab3)

        # Shift+Tab back to the record list; Space leaves a row out and
        # Ctrl/Cmd+A puts every row back in.
        self.root.update()
        for _ in range(40):
            if self.focused() is app.tree_tab3:
                break
            self.press('<Shift-Tab>')
        self.assertIs(self.focused(), app.tree_tab3)
        first = app.tree_tab3.get_children()[0]
        self.assertEqual(app.tree_tab3.focus(), first)
        self.press('<space>')
        self.assertFalse(app.selected_rows[first]['selected'])
        self.assertEqual(app.generate_btn_tab3.cget('text'), 'Generate 4 PDFs')
        self.press(widgets.select_all_sequences()[0])
        self.assertTrue(all(r['selected'] for r in app.selected_rows.values()))
        self.assertEqual(app.generate_btn_tab3.cget('text'), 'Generate 5 PDFs')

        # A plain letter typed in a path box is only a letter.
        app.output_entry_tab3.focus_set()
        self.root.update()
        self.press('<g>')
        self.assertFalse(app._generating)
        self.assertEqual(app.output_dir_path.get(), 'g')
        self.press('<BackSpace>')
        self.assertEqual(app.output_dir_path.get(), '')

        # Ctrl/Cmd+G from where the keyboard is: the batch runs.
        self.press(generate.sequences[0])
        self.wait_until(lambda: app._results_showing and not app._generating)
        self.assertEqual(app._strip_state, ('success', '5 PDFs created.'))
        out = os.path.join(self.data_dir.name, 'Sample', 'Completed Applications')
        made = sorted(name for name in os.listdir(out) if name.lower().endswith('.pdf'))
        self.assertEqual(len(made), 5, made)

        # Back to Home and into the help: Escape comes back again.
        app.notebook.select(app.tab0_frame)
        self.root.update()      # the Home tab is on screen before a key is aimed at it
        # focus_force: the tab that held the keyboard has just been hidden, and
        # on macOS with Tk 8.6 a window that is not in front then drops keys.
        app.home_help_link.focus_force()
        self.root.update()
        if self.root.tk.call('focus') == '':
            # Tk says no window of this app has the keyboard: the test window is
            # not the front window (GitHub's Mac with Tk 8.6, after a tab was
            # hidden). Tk then drops every key, so the link is pressed directly.
            print("help link: no keyboard focus in this app, pressed directly",
                  file=sys.stderr)
            app.home_help_link.invoke()
            self.assertTrue(app.help_view.winfo_ismapped())
            app.show_home()
            self.assertTrue(app.home_view.winfo_ismapped())
            return
        # Diagnosis for macOS with Tk 8.6: every key, focus and window event any
        # widget receives, in order, around one key press at a time.
        log = []

        def spy(widget):
            widget.bindtags(('KeySpy',) + widget.bindtags())
            for child in widget.winfo_children():
                spy(child)
        spy(self.root)
        for name in ('Key', 'FocusIn', 'FocusOut', 'Activate', 'Deactivate', 'Map', 'Unmap'):
            self.root.bind_class('KeySpy', f'<{name}>', lambda e, n=name: log.append(
                (n, str(e.keysym) if n == 'Key' else '', str(e.widget)[-28:])))
        for sequence in ('<Return>', '<Return>', '<KP_Enter>', '<space>'):
            if app.help_view is not None:
                break
            log.append(('PRESS', sequence, str(self.root.tk.call('focus'))[-28:]))
            self.press(sequence)
            log.append(('AFTER', app.help_view is not None,
                        str(self.root.tk.call('focus'))[-28:]))
        if len([x for x in log if x[0] == 'PRESS']) > 1:
            self.fail(f"Return did not open the help; probe {log}")
        self.assertIsNotNone(
            app.help_view,
            f"Return went to {self.focused()}; errors {self.errors}; "
            f"Tk focus {self.root.tk.call('focus')!r}; "
            f"link viewable {app.home_help_link.winfo_viewable()}; "
            f"bindtags {app.home_help_link.bindtags()}; "
            f"binding {app.home_help_link.bind('<Return>')!r}; "
            f"grab {self.root.grab_current()}; Tk {self.root.tk.call('info', 'patchlevel')}")
        self.assertTrue(app.help_view.winfo_ismapped())
        self.press('<Escape>')
        self.assertFalse(app.help_view.winfo_ismapped())
        self.assertTrue(app.home_view.winfo_ismapped())

    def test_from_home_to_generated_pdfs(self):
        import pdf_generator as pg

        def no_modal(*_args, **_kwargs):
            raise AssertionError("a window opened and waited for the mouse")

        def no_chooser(*_args, **_kwargs):
            raise AssertionError("a file chooser opened")

        generate = [s for s in widgets.shortcut_table() if s.action == 'generate'][0]
        with mock.patch.object(pg, '_resolve_data_dir', return_value=self.data_dir.name), \
             mock.patch.object(pg.BulkPDFGenerator, '_maybe_auto_check_update', lambda self: None), \
             mock.patch.object(tk.Misc, 'wait_window', no_modal), \
             mock.patch.object(pg.filedialog, 'askopenfilename', no_chooser), \
             mock.patch.object(pg.filedialog, 'askdirectory', no_chooser):
            pg.resolve_font_family()
            pg.apply_dark_theme(self.root)
            app = self.app = pg.BulkPDFGenerator(self.root)
            self.root.geometry('1000x648')
            self.run_in_mainloop(lambda: self.walk(app, generate))
        self.assertEqual(self.errors, [], '\n'.join(self.errors))


if __name__ == '__main__':
    _case = globals()[sys.argv[1]]
    _suite = unittest.defaultTestLoader.loadTestsFromTestCase(_case)
    _result = unittest.TextTestRunner(verbosity=2).run(_suite)
    if _result.skipped and _result.wasSuccessful():
        sys.exit(NO_DISPLAY)
    sys.exit(0 if _result.wasSuccessful() else 1)
