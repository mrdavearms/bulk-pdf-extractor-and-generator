# tests/test_s4_run_files.py
"""Stage 3, steps S4b and S4c: the run summary and the combined PDF.

Every batch leaves a "Run summary" workbook beside its PDFs, and can also
leave one combined PDF for printing. Both are written by the generation
worker after the loop; neither can change the batch's own result. Driven
through the app's real methods with no window. Every name is invented.
"""
import logging
import os
from unittest import mock

import openpyxl
from pypdf import PdfReader

import pdf_generator
from pdf_generator import BulkPDFGenerator
from tests._headless import ImmediateRoot, patched_messagebox
from tests.test_s1_generate_safety import ROWS, _InlineThread, _batch_app, _out_dir, _pdfs

PRIVATE = ['Quill', 'Ada', 'Núñez', 'Mateo', 'Okafor', 'Zara', '00123', '00456', '00789']


class _Root(ImmediateRoot):
    def winfo_height(self):
        return 800


def _generate(app):
    with patched_messagebox() as boxes, \
            mock.patch.object(pdf_generator.threading, 'Thread', _InlineThread):
        app.start_generation_tab3()
    assert not boxes.mock_calls, boxes.mock_calls


def _summaries(folder):
    return sorted(n for n in os.listdir(folder) if n.startswith('Run summary'))


def _summary_rows(folder):
    """The Rows sheet of the one summary in folder, as dicts."""
    names = _summaries(folder)
    assert len(names) == 1, names
    book = openpyxl.load_workbook(os.path.join(folder, names[0]))
    rows = list(book['Rows'].iter_rows(values_only=True))
    book.close()
    assert rows[0] == ('Row', 'Student', 'Status', 'File', 'Note')
    return [dict(zip(('row', 'student', 'status', 'file', 'note'), r)) for r in rows[1:]]


def _logged(app, action):
    records = []
    handler = logging.Handler()
    handler.emit = lambda record: records.append(record.getMessage())
    app.logger.addHandler(handler)
    app.logger.setLevel(logging.INFO)
    try:
        action()
    finally:
        app.logger.removeHandler(handler)
    return records


def _shown_app(tmp_path):
    """_batch_app, but the real results panel writes to stand-in widgets."""
    app = _batch_app(tmp_path)
    del app.generation_complete_tab3
    app.root = _Root()
    for name in ('progress_label_tab3', 'results_detail_tab3', 'results_open_btn_tab3',
                 'results_summary_btn_tab3'):
        setattr(app, name, mock.MagicMock())
    return app


def _detail(app):
    return app.results_detail_tab3.insert.call_args[0][1]


# ── S4b: the run summary ─────────────────────────────────────────────────────

class TestRunSummary:

    def test_every_row_is_listed_with_its_real_file_name(self, tmp_path):
        app = _batch_app(tmp_path)
        _generate(app)
        folder = _out_dir(tmp_path)
        rows = _summary_rows(folder)
        assert [(r['row'], r['student'], r['status']) for r in rows] == [
            (2, 'Quill-Fixture_Ada', 'created'),
            (3, 'Núñez-Fixture_Mateo', 'created'),
            (4, 'Okafor-Fixture_Zara', 'created')]
        assert [r['file'] for r in rows] == _pdfs(folder) or \
            sorted(r['file'] for r in rows) == _pdfs(folder)

    def test_a_second_run_lists_the_numbered_file_names(self, tmp_path):
        app = _batch_app(tmp_path)
        _generate(app)
        folder = _out_dir(tmp_path)
        for name in _summaries(folder):
            os.remove(os.path.join(folder, name))
        _generate(app)
        files = [r['file'] for r in _summary_rows(folder)]
        assert all(name.endswith(' (1).pdf') for name in files), files
        assert set(files) <= set(_pdfs(folder))

    def test_checked_and_failed_rows_say_so(self, tmp_path):
        app = _batch_app(tmp_path)
        real = BulkPDFGenerator._generate_single_pdf

        def sometimes(ctx, row, output_path):
            if 'Quill' in output_path:
                raise OSError('the disk is full')
            warnings = real(app, ctx, row, output_path)
            return warnings + (['Class: something to check'] if 'Mateo' in output_path else [])
        app._generate_single_pdf = sometimes
        _generate(app)
        rows = _summary_rows(_out_dir(tmp_path))
        assert [(r['row'], r['status']) for r in rows] == [
            (2, 'failed'), (3, 'check'), (4, 'created')]
        assert rows[0]['file'] in (None, '')
        assert rows[0]['note'] == 'the disk is full'
        assert rows[1]['note'] == 'Class: something to check'
        assert rows[2]['note'] in (None, '')

    def test_rows_not_reached_after_cancel_are_skipped(self, tmp_path):
        app = _batch_app(tmp_path)
        real = BulkPDFGenerator._generate_single_pdf

        def fill_then_cancel(ctx, row, output_path):
            result = real(app, ctx, row, output_path)
            app.cancel_generation_tab3()
            return result
        app._generate_single_pdf = fill_then_cancel
        _generate(app)
        rows = _summary_rows(_out_dir(tmp_path))
        assert [(r['row'], r['student'], r['status']) for r in rows] == [
            (2, 'Quill-Fixture_Ada', 'created'),
            (3, 'Núñez-Fixture_Mateo', 'skipped'),
            (4, 'Okafor-Fixture_Zara', 'skipped')]
        assert [r['file'] for r in rows[1:]] in ([None, None], ['', ''])

    def test_it_is_written_when_the_window_closes_mid_batch(self, tmp_path):
        app = _batch_app(tmp_path)
        real = BulkPDFGenerator._generate_single_pdf

        def fill_then_close(ctx, row, output_path):
            result = real(app, ctx, row, output_path)
            app._closing = True             # "Stop and close" was confirmed
            return result
        app._generate_single_pdf = fill_then_close
        _generate(app)
        rows = _summary_rows(_out_dir(tmp_path))
        assert [r['status'] for r in rows] == ['created', 'skipped', 'skipped']
        app.generation_complete_tab3.assert_not_called()

    def test_a_summary_that_cannot_be_written_does_not_fail_the_batch(self, tmp_path):
        app = _batch_app(tmp_path)
        with mock.patch.object(pdf_generator.run_summary, 'write_summary',
                               side_effect=OSError('Quill-Fixture is locked')):
            records = _logged(app, lambda: _generate(app))
        app.generation_complete_tab3.assert_called_once()
        assert app.generation_complete_tab3.call_args[0][0] == len(ROWS)
        app._show_generation_error.assert_not_called()
        assert records == ['Run summary not written: OSError']
        assert app._run_files['summary'] is None

    def test_writing_it_logs_nothing(self, tmp_path):
        app = _batch_app(tmp_path)
        records = _logged(app, lambda: _generate(app))
        assert records == []

    def test_the_results_panel_names_the_summary_and_offers_to_open_it(self, tmp_path):
        app = _shown_app(tmp_path)
        _generate(app)
        name = _summaries(_out_dir(tmp_path))[0]
        assert f"A summary of this run was saved as {name}" in _detail(app)
        app.results_summary_btn_tab3.pack.assert_called()
        assert app._strip_state == ('success', '3 PDFs created.')

    def test_no_summary_no_button(self, tmp_path):
        app = _shown_app(tmp_path)
        with mock.patch.object(pdf_generator.run_summary, 'write_summary',
                               side_effect=OSError('no room')):
            _generate(app)
        assert 'A summary of this run' not in _detail(app)
        app.results_summary_btn_tab3.pack.assert_not_called()

    def test_open_summary_opens_the_file_that_was_written(self, tmp_path):
        app = _shown_app(tmp_path)
        _generate(app)
        with mock.patch.object(pdf_generator, '_open_in_system') as opened:
            app._open_last_summary()
        path = opened.call_args[0][0]
        assert os.path.basename(path) == _summaries(_out_dir(tmp_path))[0]


# ── S4c: one combined PDF for printing ───────────────────────────────────────

COMBINED = 'Camp Form - all for printing.pdf'


def _combine_app(tmp_path, shown=False):
    app = _shown_app(tmp_path) if shown else _batch_app(tmp_path)
    app.combine_var_tab3 = mock.MagicMock()
    app.combine_var_tab3.get.return_value = True
    return app


class TestCombinedPdf:

    def test_off_by_default(self, tmp_path):
        app = _batch_app(tmp_path)
        _generate(app)
        assert COMBINED not in os.listdir(_out_dir(tmp_path))
        assert app._run_files['combined'] is None

    def test_ticked_it_holds_every_student_in_order(self, tmp_path):
        app = _combine_app(tmp_path)
        _generate(app)
        folder = _out_dir(tmp_path)
        reader = PdfReader(os.path.join(folder, COMBINED))
        try:
            assert len(reader.pages) == len(ROWS)
            surnames = [reader.get_fields()[f's{n}.Surname'].get('/V') for n in range(len(ROWS))]
        finally:
            reader.close()
        assert surnames == ['Quill-Fixture', 'Núñez-Fixture', 'Okafor-Fixture']

    def test_it_is_not_counted_or_listed_as_a_student_s_pdf(self, tmp_path):
        app = _combine_app(tmp_path)
        _generate(app)
        folder = _out_dir(tmp_path)
        assert app.generation_complete_tab3.call_args[0][0] == len(ROWS)
        rows = _summary_rows(folder)
        assert len(rows) == len(ROWS)
        assert COMBINED not in [r['file'] for r in rows]
        assert len(_pdfs(folder)) == len(ROWS) + 1

    def test_the_teacher_is_told_while_it_is_made_and_where_it_is(self, tmp_path):
        app = _combine_app(tmp_path, shown=True)
        strips = []
        real = app._set_strip_tab3
        app._set_strip_tab3 = lambda kind, text, *a, **k: (strips.append(text), real(kind, text, *a, **k))
        _generate(app)
        assert "Making the combined PDF..." in strips
        assert f"One combined PDF for printing was saved as {COMBINED}" in _detail(app)
        assert app._strip_state == ('success', '3 PDFs created.')

    def test_a_cancelled_batch_makes_none(self, tmp_path):
        app = _combine_app(tmp_path)
        real = BulkPDFGenerator._generate_single_pdf

        def fill_then_cancel(ctx, row, output_path):
            result = real(app, ctx, row, output_path)
            app.cancel_generation_tab3()
            return result
        app._generate_single_pdf = fill_then_cancel
        with mock.patch.object(pdf_generator.combine_pdf, 'combine') as combine:
            _generate(app)
        combine.assert_not_called()
        assert _pdfs(_out_dir(tmp_path)) == [
            'Quill-Fixture_Ada_Camp Form Fixture Valley College 2026.pdf']

    def test_no_pdf_made_means_nothing_to_combine(self, tmp_path):
        app = _combine_app(tmp_path)
        app._generate_single_pdf = mock.MagicMock(side_effect=OSError('no'))
        with mock.patch.object(pdf_generator.combine_pdf, 'combine') as combine:
            _generate(app)
        combine.assert_not_called()

    def test_only_the_rows_that_succeeded_go_in(self, tmp_path):
        app = _combine_app(tmp_path)
        real = BulkPDFGenerator._generate_single_pdf

        def sometimes(ctx, row, output_path):
            if 'Quill' in output_path:
                raise OSError('no')
            return real(app, ctx, row, output_path)
        app._generate_single_pdf = sometimes
        with mock.patch.object(pdf_generator.combine_pdf, 'combine',
                               wraps=pdf_generator.combine_pdf.combine) as combine:
            _generate(app)
        paths, out_path = combine.call_args[0]
        folder = str(_out_dir(tmp_path))
        assert [os.path.basename(p) for p in paths] == [
            'Núñez-Fixture_Mateo_Camp Form Fixture Valley College 2026.pdf',
            'Okafor-Fixture_Zara_Camp Form Fixture Valley College 2026.pdf']
        assert out_path == os.path.join(folder, COMBINED)

    def test_a_failure_is_reported_inline_and_the_batch_still_counts(self, tmp_path):
        app = _combine_app(tmp_path, shown=True)
        with mock.patch.object(pdf_generator.combine_pdf, 'combine',
                               side_effect=RuntimeError('Quill-Fixture page broke')):
            records = _logged(app, lambda: _generate(app))
        assert records == ['Combined PDF not made: RuntimeError']
        assert app._strip_state == (
            'warning', "3 PDFs created. The combined PDF could not be made. "
                       "The individual PDFs are fine.")
        assert "The combined PDF could not be made. The individual PDFs are fine." in _detail(app)
        assert len(_summary_rows(_out_dir(tmp_path))) == len(ROWS)

    def test_the_tick_box_is_not_a_saved_setting(self):
        from models import AppSettings
        settings = AppSettings(templates_directory='templates')
        assert not [name for name in vars(settings) if 'combin' in name.lower()]


def test_nothing_private_reaches_the_log_from_either_file(tmp_path):
    app = _combine_app(tmp_path)
    with mock.patch.object(pdf_generator.run_summary, 'write_summary',
                           side_effect=OSError(f'{tmp_path}/Quill-Fixture_Ada.xlsx')), \
            mock.patch.object(pdf_generator.combine_pdf, 'combine',
                              side_effect=OSError(f'{tmp_path}/Quill-Fixture_Ada.pdf')):
        records = _logged(app, lambda: _generate(app))
    text = '\n'.join(records)
    assert not [value for value in PRIVATE + [str(tmp_path)] if value in text], text
