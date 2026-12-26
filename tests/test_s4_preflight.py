# tests/test_s4_preflight.py
"""Stage 3, step S4a: the check before generating is on the Generate tab.

The app's real load, validation, preview, selection and Generate methods are
driven with no window (tests/_headless.py). The form is the seven-field
fixture: a comb box with room for six letters and a tick box. Every name
here is invented.
"""
import logging
import tkinter as tk
from unittest import mock

import pdf_generator
from models import AppSettings
from pdf_analyzer import PDFAnalyzer
from pdf_generator import BulkPDFGenerator
from tests._headless import build_seven_field_form, make_app, patched_messagebox

HEADINGS = 'Surname,Student ID,Date of Birth,Year Level,Approved,State,Code\n'
CLEAN = (HEADINGS
         + 'Quill-Fixture,00123,21/04/2010,9,Yes,VIC,AB12CD\n'
         + 'Reed-Fixture,00456,01/01/2011,9,No,NSW,ZX98YW\n'
         + 'Marsh-Fixture,00789,31/12/2011,9,Yes,QLD,QQ11RR\n')
# Row 2 is fine. Row 3: the code is too long for its six boxes (an error) and
# the date cannot be read (a warning). Row 4: no surname (a warning) and a
# tick value the form will not understand (an error). Row 5: the State is
# not in the form's list (a warning).
MIXED = (HEADINGS
         + 'Quill-Fixture,00123,21/04/2010,9,Yes,VIC,AB12CD\n'
         + 'Reed-Fixture,00456,next Tuesday,9,No,NSW,TOOLONG99\n'
         + ',00789,31/12/2011,9,Perhaps,QLD,QQ11RR\n'
         + 'Okafor-Fixture,00999,02/02/2012,9,Yes,Tasmania,NN00AA\n')
PRIVATE = ['Quill-Fixture', 'Reed-Fixture', 'Okafor-Fixture', '00123', '00456',
           '00789', '00999', 'TOOLONG99', 'Perhaps', 'Tasmania', 'next Tuesday']


class Tree:
    """Stand-in for the record list: remembers values and tags per row."""

    def __init__(self):
        self.items = {}

    def get_children(self):
        return list(self.items)

    def delete(self, item):
        self.items.pop(item, None)

    def insert(self, _parent, _where, values=(), tags=()):
        item = f'I{len(self.items) + 1:03d}'
        self.items[item] = {'values': tuple(values), 'tags': tuple(tags)}
        return item

    def item(self, item, option=None, **changes):
        if changes:
            for key, value in changes.items():
                self.items[item][key] = tuple(value)
            return None
        return self.items[item][option]

    def pack_info(self):
        raise tk.TclError('not packed')

    def identify_row(self, y):
        return list(self.items)[y]

    def focus_set(self):
        pass

    def colour_tags(self):
        """{spreadsheet row: its colour tag or None}."""
        return {row['values'][1]: next((t for t in row['tags'] if t.endswith('_row')), None)
                for row in self.items.values()}

    def statuses(self):
        return {row['values'][1]: row['values'][-1] for row in self.items.values()}


class Text:
    """Stand-in for the Validation box: remembers each piece and its tag."""

    def __init__(self):
        self.pieces = []

    def config(self, **_options):
        pass

    def delete(self, *_range):
        self.pieces = []

    def insert(self, _where, text, *tags):
        self.pieces.append((text, tags[0] if tags else None))

    @property
    def text(self):
        return ''.join(piece for piece, _tag in self.pieces)

    def tag_of(self, words):
        return next(tag for piece, tag in self.pieces if words in piece)


class _HeldThread:
    made = []

    def __init__(self, target=None, args=(), kwargs=None, daemon=None):
        self._target, self._args = target, args
        self.daemon = daemon
        _HeldThread.made.append(self)

    def start(self):
        pass

    def is_alive(self):
        return False


def _loaded_app(tmp_path, csv_text):
    pdf = tmp_path / 'form.pdf'
    build_seven_field_form(str(pdf))
    data = tmp_path / 'students.csv'
    data.write_bytes(csv_text.encode('utf-8-sig'))

    app = make_app()
    with PDFAnalyzer(str(pdf)) as analyzer:
        app.analyzed_fields = analyzer.analyze_fields()
    for field in app.analyzed_fields:
        field.is_critical = field.field_name in ('Surname', 'Student_ID')
        if field.field_name == 'Date_of_Birth':
            field.data_type = 'date'
    app._analyzed_pdf_path = str(pdf)
    app.pdf_template_path.set(str(pdf))
    app.excel_file_path.set(str(data))
    app.template_name_var.set('Camp Form')
    app.settings = AppSettings(templates_directory=str(tmp_path / 'templates'),
                               school_name='Fixture Valley College', school_year='2026')
    app.selected_rows = {}
    app.tree_tab3 = Tree()
    app.validation_text_tab3 = Text()
    app._rebuild_preview_treeview = lambda: setattr(
        app, '_preview_columns', app._get_preview_fields())
    for name in ('summary_label_tab3', 'selection_count_label_tab3', 'generate_btn_tab3',
                 'results_frame_tab3', 'progress_var_tab3', 'progress_label_tab3',
                 '_refresh_tab2_mappings', 'update_status', '_pick_excel_sheet'):
        setattr(app, name, mock.MagicMock())
    with patched_messagebox() as boxes:
        app.load_data_tab3()
    assert not boxes.mock_calls, boxes.mock_calls
    return app


def _toggle(app, spreadsheet_row):
    """Click the record-list line for one spreadsheet row."""
    position = [row['values'][1] for row in app.tree_tab3.items.values()].index(spreadsheet_row)
    app.toggle_selection_tab3(mock.MagicMock(y=position))


# ── The count line ───────────────────────────────────────────────────────────

class TestTheCountLine:

    def test_wording(self):
        line = BulkPDFGenerator.check_count_line
        assert line(38, 1, 3) == ("38 rows ready. 1 row has a problem that will change "
                                  "what is printed. 3 rows have something to check.")
        assert line(1, 0, 0) == "1 row ready."
        assert line(0, 2, 1) == ("0 rows ready. 2 rows have problems that will change "
                                 "what is printed. 1 row has something to check.")
        assert line(0, 0, 0) == "No rows are selected."

    def test_a_clean_spreadsheet_is_all_ready_and_green(self, tmp_path):
        app = _loaded_app(tmp_path, CLEAN)
        assert app._check_counts == (3, 0, 0)
        kind, text = app._strip_state
        assert kind == 'success'
        assert text == "Loaded 3 rows from students.csv. 3 rows ready."
        assert app.validation_text_tab3.tag_of('ready') == 'ok'

    def test_problems_and_things_to_check_are_counted_by_row(self, tmp_path):
        app = _loaded_app(tmp_path, MIXED)
        assert app._check_counts == (1, 2, 1)
        kind, text = app._strip_state
        assert kind == 'error'
        assert text == ("Loaded 4 rows from students.csv. 1 row ready. 2 rows have problems "
                        "that will change what is printed. 1 row has something to check.")

    def test_only_things_to_check_is_a_warning(self, tmp_path):
        app = _loaded_app(tmp_path, CLEAN.replace('VIC', 'Tasmania'))
        assert app._check_counts == (2, 0, 1)
        assert app._strip_state[0] == 'warning'


# ── The list under Validation ────────────────────────────────────────────────

class TestTheList:

    def test_each_finding_is_a_line_that_starts_with_its_row(self, tmp_path):
        app = _loaded_app(tmp_path, MIXED)
        text = app.validation_text_tab3.text
        assert "Row 3, column 'Code': 'TOOLONG99' is 9 characters but the form has room for 6" in text
        assert "Row 3, column 'Date of Birth': 'next Tuesday' is not a date" in text
        assert "Row 4, column 'Approved': 'Perhaps' will not tick anything" in text
        assert "Row 5, column 'State': 'Tasmania' is not in the form's list" in text
        assert text.index('Row 3,') < text.index('Row 4,') < text.index('Row 5,')

    def test_problems_are_listed_before_things_to_check(self, tmp_path):
        """The box shows a few lines at a time: what changes the PDF goes first."""
        text = _loaded_app(tmp_path, MIXED).validation_text_tab3.text
        code, tick = text.index('TOOLONG99'), text.index('Perhaps')
        assert code < tick                         # problems stay in row order
        for to_check in ('To check:', 'next Tuesday', 'Tasmania'):
            assert tick < text.index(to_check), to_check
        assert text.index('next Tuesday') < text.index('Tasmania')

    def test_errors_and_warnings_have_their_own_colours(self, tmp_path):
        box = _loaded_app(tmp_path, MIXED).validation_text_tab3
        assert box.tag_of('TOOLONG99') == 'problem'
        assert box.tag_of('Perhaps') == 'problem'
        assert box.tag_of('next Tuesday') == 'check'
        assert box.tag_of('Tasmania') == 'check'

    def test_a_missing_identifier_is_listed_once(self, tmp_path):
        text = _loaded_app(tmp_path, MIXED).validation_text_tab3.text
        assert '• Row 4: blank Surname' in text
        assert 'there is no value to identify this student' not in text

    def test_missing_identifiers_past_the_first_ten_are_still_listed(self, tmp_path):
        rows = ''.join(f',{n:05d},21/04/2010,9,Yes,VIC,AB12CD\n' for n in range(1, 13))
        text = _loaded_app(tmp_path, HEADINGS + rows).validation_text_tab3.text
        assert text.count('blank Surname') == 10
        assert "Row 12, column 'Surname': there is no value" in text
        assert "Row 13, column 'Surname': there is no value" in text
        assert "Row 11, column 'Surname': there is no value" not in text


# ── The record list ──────────────────────────────────────────────────────────

class TestRowColours:

    def test_ready_rows_have_no_colour(self, tmp_path):
        app = _loaded_app(tmp_path, CLEAN)
        assert app.tree_tab3.colour_tags() == {2: None, 3: None, 4: None}
        assert set(app.tree_tab3.statuses().values()) == {'Ready'}

    def test_rows_with_findings_are_marked(self, tmp_path):
        app = _loaded_app(tmp_path, MIXED)
        assert app.tree_tab3.colour_tags() == {
            2: None, 3: 'error_row', 4: 'error_row', 5: 'warning_row'}
        statuses = app.tree_tab3.statuses()
        assert statuses[2] == 'Ready'
        assert statuses[3] == 'Problem: see Validation above'
        assert statuses[4] == 'Problem: see Validation above; blank Surname'
        assert statuses[5] == 'Check: see Validation above'


# ── Selection changes re-run the check ───────────────────────────────────────

class TestSelectionChanges:

    def test_unticking_the_rows_with_problems_leaves_a_clean_check(self, tmp_path):
        app = _loaded_app(tmp_path, MIXED)
        _toggle(app, 3)
        _toggle(app, 4)
        assert app._check_counts == (1, 0, 1)
        assert app._strip_state == (
            'warning', "1 row ready. 1 row has something to check.")
        assert 'TOOLONG99' not in app.validation_text_tab3.text
        # An unticked row is still coloured: it has not stopped having a problem.
        assert app.tree_tab3.colour_tags()[3] == 'error_row'

    def test_nothing_selected_says_so(self, tmp_path):
        app = _loaded_app(tmp_path, MIXED)
        app.deselect_all_tab3()
        assert app._check_counts == (0, 0, 0)
        assert app._strip_state == ('warning', "No rows are selected.")

    def test_a_changed_match_re_runs_the_check(self, tmp_path):
        app = _loaded_app(tmp_path, MIXED)
        code = next(f for f in app.analyzed_fields if f.field_name == 'Code')
        code.excel_column = None            # as the Map Fields dropdown does
        app._mapping_edited()
        assert 'TOOLONG99' not in app.validation_text_tab3.text
        assert app._check_counts == (1, 1, 2)
        assert app.tree_tab3.colour_tags()[3] == 'warning_row'

    def test_the_check_is_put_off_while_rows_are_being_clicked(self):
        """A full check of 500 rows by 60 fields takes over 150 ms."""
        app = make_app()
        app.root = mock.MagicMock()
        app.df = mock.MagicMock()
        app.validation_text_tab3 = mock.MagicMock()
        app._schedule_recheck_tab3()
        delay, callback = app.root.after.call_args[0][:2]
        assert delay >= 100
        assert callback == app._recheck_selection_tab3
        first = app.root.after.return_value
        app._schedule_recheck_tab3()
        app.root.after_cancel.assert_called_once_with(first)


# ── Generate with problems asks first, inline ────────────────────────────────

class TestGenerateAnyway:

    def _press_generate(self, app):
        _HeldThread.made = []
        return mock.patch.object(pdf_generator.threading, 'Thread', _HeldThread)

    def test_problems_ask_first_and_nothing_is_written(self, tmp_path):
        app = _loaded_app(tmp_path, MIXED)
        with patched_messagebox() as boxes, self._press_generate(app):
            app.start_generation_tab3()
            assert _HeldThread.made == []
        assert not boxes.mock_calls, "must ask inline: a message box can freeze macOS"
        assert app._strip_state == (
            'error', "2 rows have problems that will change what is printed. "
                     "Generate anyway?")
        assert [label for label, _command in app._strip_buttons] == [
            'Generate anyway', 'Go back and fix the rows']
        assert app._generating is False

    def test_one_problem_is_worded_for_one(self, tmp_path):
        app = _loaded_app(tmp_path, MIXED)
        _toggle(app, 4)
        with patched_messagebox(), self._press_generate(app):
            app.start_generation_tab3()
        assert app._strip_state[1] == ("1 row has a problem that will change what is "
                                       "printed. Generate anyway?")

    def test_generate_anyway_starts_the_batch(self, tmp_path):
        app = _loaded_app(tmp_path, MIXED)
        with patched_messagebox(), self._press_generate(app):
            app.start_generation_tab3()
            dict(app._strip_buttons)['Generate anyway']()
            assert len(_HeldThread.made) == 1
        assert app._generating is True
        assert app._strip_buttons == ()

    def test_go_back_writes_nothing_and_shows_the_check_again(self, tmp_path):
        app = _loaded_app(tmp_path, MIXED)
        with patched_messagebox(), self._press_generate(app):
            app.start_generation_tab3()
            dict(app._strip_buttons)['Go back and fix the rows']()
            assert _HeldThread.made == []
        assert app._strip_buttons == ()
        assert app._strip_state == (
            'error', "1 row ready. 2 rows have problems that will change what is "
                     "printed. 1 row has something to check.")

    def test_warnings_alone_do_not_ask(self, tmp_path):
        app = _loaded_app(tmp_path, CLEAN.replace('VIC', 'Tasmania'))
        with patched_messagebox(), self._press_generate(app):
            app.start_generation_tab3()
            assert len(_HeldThread.made) == 1

    def test_the_question_goes_when_the_selection_changes(self, tmp_path):
        app = _loaded_app(tmp_path, MIXED)
        with patched_messagebox(), self._press_generate(app):
            app.start_generation_tab3()
            _toggle(app, 3)
        assert app._strip_buttons == ()


# ── Privacy and speed ────────────────────────────────────────────────────────

class TestFindingsStayOnScreen:

    def test_nothing_from_the_spreadsheet_reaches_the_log(self, tmp_path):
        records = []
        handler = logging.Handler()
        handler.emit = lambda record: records.append(record.getMessage())
        logger = logging.getLogger('bulk_pdf_generator.tests')
        logger.addHandler(handler)
        logger.setLevel(logging.DEBUG)
        try:
            app = _loaded_app(tmp_path, MIXED)
            app.deselect_all_tab3()
            app.select_all_tab3()
            with patched_messagebox(), \
                    mock.patch.object(pdf_generator.threading, 'Thread', _HeldThread):
                app.start_generation_tab3()
        finally:
            logger.removeHandler(handler)
        logged = '\n'.join(records)
        assert not [value for value in PRIVATE if value in logged], logged

    def test_a_check_that_fails_does_not_stop_the_load_or_log_the_reason(self, tmp_path):
        records = []
        handler = logging.Handler()
        handler.emit = lambda record: records.append(record.getMessage())
        logger = logging.getLogger('bulk_pdf_generator.tests')
        logger.addHandler(handler)
        try:
            with mock.patch.object(pdf_generator.preflight, 'run_preflight',
                                   side_effect=RuntimeError('Quill-Fixture went wrong')):
                app = _loaded_app(tmp_path, CLEAN)
        finally:
            logger.removeHandler(handler)
        assert app.df is not None and len(app.df) == 3
        assert 'Quill-Fixture' not in '\n'.join(records)
        assert any('RuntimeError' in line for line in records)


# ── A check that could not run ───────────────────────────────────────────────

class TestACheckThatCouldNotRun:
    """It used to come back as an empty list, which reads as "all ready"."""

    def _failed_app(self, tmp_path, csv_text=CLEAN):
        with mock.patch.object(pdf_generator.preflight, 'run_preflight',
                               side_effect=RuntimeError('Quill-Fixture went wrong')):
            return _loaded_app(tmp_path, csv_text)

    def test_the_strip_and_the_list_say_so_and_nothing_is_called_ready(self, tmp_path):
        app = self._failed_app(tmp_path)
        kind, text = app._strip_state
        assert kind == 'warning'
        assert text == ("Loaded 3 rows from students.csv. "
                        "The check could not run, so no row has been checked.")
        box = app.validation_text_tab3
        assert 'The check could not run' in box.text
        assert 'nothing was found to fix' not in box.text
        assert box.tag_of('The check could not run') == 'problem'
        assert 'Quill-Fixture' not in box.text
        assert set(app.tree_tab3.statuses().values()) == {'Not checked'}

    def test_missing_identifiers_are_still_listed(self, tmp_path):
        app = self._failed_app(tmp_path, MIXED)
        assert 'blank Surname' in app.validation_text_tab3.text
        assert app.tree_tab3.statuses()[4].startswith('Check: blank ')

    def test_the_next_check_that_runs_clears_the_message(self, tmp_path):
        app = self._failed_app(tmp_path)
        app._recheck_selection_tab3(force=True)
        assert app._strip_state == ('success', '3 rows ready.')
        assert 'could not run' not in app.validation_text_tab3.text
        assert set(app.tree_tab3.statuses().values()) == {'Ready'}

    def test_unticked_rows_are_not_called_ready_when_only_their_check_failed(self, tmp_path):
        real = pdf_generator.preflight.run_preflight

        def fails_on_every_row(rows, *args, **options):
            if len(rows) == 3:
                raise RuntimeError('went wrong')
            return real(rows, *args, **options)

        with mock.patch.object(pdf_generator.preflight, 'run_preflight', fails_on_every_row):
            app = _loaded_app(tmp_path, CLEAN)
            _toggle(app, 2)
        assert app._check_counts == (2, 0, 0)
        assert app.tree_tab3.statuses() == {2: 'Not checked', 3: 'Ready', 4: 'Ready'}

    def test_infinity_in_a_date_column_is_a_finding_not_a_failure(self, tmp_path):
        for word in ('inf', 'Infinity', '-inf', '1e999'):
            app = _loaded_app(tmp_path, CLEAN.replace('01/01/2011', word))
            assert app._check_counts == (2, 0, 1)
            assert f"'{word}' is not a date the app can read" in app.validation_text_tab3.text


def test_the_app_passes_generation_s_own_rules_to_the_check(tmp_path):
    """run_preflight gets the selected rows with their index kept, the file
    names generation would use, the form font's can-draw test and the app's
    own value formatter."""
    import generation
    with mock.patch.object(pdf_generator.preflight, 'run_preflight',
                           return_value=[]) as run:
        app = _loaded_app(tmp_path, MIXED)
        _toggle(app, 2)
    df, checked_fields = run.call_args[0]
    assert list(df.index) == [1, 2, 3]                # row 2 (index 0) was unticked
    assert checked_fields is app.analyzed_fields
    options = run.call_args[1]
    assert options['encodable'] is generation.can_draw
    assert options['format_value'] == app.format_value_tab3
    assert options['output_names'] == [
        'Reed-Fixture_00456_Camp Form Fixture Valley College 2026.pdf',
        '00789_Camp Form Fixture Valley College 2026.pdf',
        'Okafor-Fixture_00999_Camp Form Fixture Valley College 2026.pdf']
