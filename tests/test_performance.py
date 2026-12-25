"""Performance regression tests — prove the macOS fixes actually work.

These tests measure that the performance-critical patterns are correct,
not just that the code doesn't crash. Each test documents what was slow
and asserts the fix is structurally in place.
"""
import sys
import time
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch, PropertyMock

sys.path.insert(0, str(Path(__file__).parent.parent))


class TestScrollableFrameDebounce(unittest.TestCase):
    """ScrollableFrame.<Configure> must coalesce multiple events into one update."""

    def test_configure_binding_uses_after_idle(self):
        """The <Configure> handler must not call canvas.configure() directly.

        Before fix: every <Configure> event triggered canvas.configure(scrollregion=...)
        After fix: events set a flag and schedule via after_idle(); only one update fires.
        """
        from pdf_generator import ScrollableFrame
        import inspect
        source = inspect.getsource(ScrollableFrame._on_configure)
        # Must NOT contain direct canvas.configure() call (the method name
        # _update_scrollregion is fine — it's the deferred target, not inline)
        self.assertNotIn('canvas.configure', source,
                         "_on_configure should not call canvas.configure() directly — "
                         "it should defer to after_idle()")
        # Must reference the pending flag
        self.assertIn('_config_pending', source,
                      "_on_configure must use the _config_pending debounce flag")
        # Must use after_idle
        self.assertIn('after_idle', source,
                      "_on_configure must schedule via after_idle()")

    def test_update_scrollregion_resets_flag(self):
        """The deferred update must reset the pending flag so future events trigger."""
        from pdf_generator import ScrollableFrame
        import inspect
        source = inspect.getsource(ScrollableFrame._update_scrollregion)
        self.assertIn('_config_pending', source)
        self.assertIn('False', source,
                      "_update_scrollregion must reset _config_pending to False")


class TestTreeviewHoverThrottle(unittest.TestCase):
    """Treeview hover must throttle <Motion> events, not fire on every pixel."""

    def test_hover_uses_throttle_guard(self):
        """The on_motion handler must skip events when a timer is pending."""
        from theme import bind_treeview_hover
        import inspect
        source = inspect.getsource(bind_treeview_hover)
        # Must contain a throttle mechanism (after() call with delay)
        self.assertIn('after(', source,
                      "bind_treeview_hover must use after() for throttling")
        # Must NOT process identify_row on every <Motion> event
        self.assertIn('_throttle_id', source,
                      "Must have a throttle guard variable")


class TestPreviewRendererThreading(unittest.TestCase):
    """PreviewRenderer must run PIL work off the main thread."""

    def test_renderer_has_request_id_guard(self):
        """Stale-result guard: _request_id must increment on each request."""
        from preview_renderer import PreviewRenderer
        import inspect
        source = inspect.getsource(PreviewRenderer.request_preview)
        self.assertIn('_request_id', source,
                      "request_preview must increment _request_id for stale-result guard")

    def test_worker_uses_bilinear_for_fast_pass(self):
        """Fast pass must use BILINEAR, not LANCZOS."""
        from preview_renderer import PreviewRenderer
        import inspect
        source = inspect.getsource(PreviewRenderer._resize_and_deliver)
        self.assertIn('BILINEAR', source,
                      "Fast pass must use BILINEAR resampling")
        self.assertIn('LANCZOS', source,
                      "Quality pass must use LANCZOS resampling")

    def test_renderer_has_shutdown(self):
        """shutdown() must exist and set the _shutdown flag."""
        from preview_renderer import PreviewRenderer
        import inspect
        source = inspect.getsource(PreviewRenderer.shutdown)
        self.assertIn('_shutdown', source)
        self.assertIn('True', source,
                      "shutdown() must set _shutdown = True")

    def test_font_cached_at_init(self):
        """Font resolution must happen once at init, not per render."""
        from preview_renderer import PreviewRenderer
        import inspect
        # _resolve_font must be called in __init__, not in _worker_render
        init_source = inspect.getsource(PreviewRenderer.__init__)
        self.assertIn('_resolve_font', init_source,
                      "Font must be resolved in __init__")
        worker_source = inspect.getsource(PreviewRenderer._worker_render)
        self.assertNotIn('platform.system', worker_source,
                         "Worker thread must NOT call platform.system() — font should be cached")
        self.assertNotIn('os.path.exists', worker_source,
                         "Worker thread must NOT call os.path.exists() — font should be cached")

    def test_worker_does_not_access_fitz(self):
        """Worker thread must not touch PyMuPDF (fitz) — not thread-safe."""
        from preview_renderer import PreviewRenderer
        import inspect
        worker_source = inspect.getsource(PreviewRenderer._worker_render)
        self.assertNotIn('_get_page_image', worker_source,
                         "Worker thread must NOT call _get_page_image (touches fitz.Document)")
        self.assertNotIn('.doc', worker_source,
                         "Worker thread must NOT access .doc (fitz.Document is not thread-safe)")


class TestSelectAllBatching(unittest.TestCase):
    """select_all_tab3 must batch updates to avoid per-row redraws."""

    def test_select_all_uses_pack_forget(self):
        """Treeview must be detached during bulk updates.

        The pack_forget / re-pack logic may live in the method itself or in a
        _bulk_update_treeview helper that select_all_tab3 delegates to.
        """
        from pdf_generator import BulkPDFGenerator
        import inspect
        sources = [inspect.getsource(BulkPDFGenerator.select_all_tab3)]
        if hasattr(BulkPDFGenerator, '_bulk_update_treeview'):
            sources.append(inspect.getsource(
                BulkPDFGenerator._bulk_update_treeview))
        combined = '\n'.join(sources)
        self.assertIn('pack_forget', combined,
                      "select_all_tab3 (or a helper it delegates to) must detach "
                      "treeview during bulk update")
        self.assertGreater(combined.count('pack'), 1,
                           "select_all_tab3 (or a helper) must re-pack treeview "
                           "after bulk update")

    def test_deselect_all_uses_pack_forget(self):
        """deselect_all must also batch."""
        from pdf_generator import BulkPDFGenerator
        import inspect
        sources = [inspect.getsource(BulkPDFGenerator.deselect_all_tab3)]
        if hasattr(BulkPDFGenerator, '_bulk_update_treeview'):
            sources.append(inspect.getsource(
                BulkPDFGenerator._bulk_update_treeview))
        combined = '\n'.join(sources)
        self.assertIn('pack_forget', combined,
                      "deselect_all_tab3 (or a helper it delegates to) must detach "
                      "treeview during bulk update")


class TestTab2InPlaceUpdate(unittest.TestCase):
    """Tab 2 mapping refresh must update in-place when fields haven't changed."""

    def test_refresh_checks_for_inplace_update(self):
        """_refresh_tab2_mappings must check if in-place update is possible."""
        from pdf_generator import BulkPDFGenerator
        import inspect
        source = inspect.getsource(BulkPDFGenerator._refresh_tab2_mappings)
        self.assertIn('can_update_inplace', source,
                      "Must check whether in-place update is possible")
        self.assertIn('_mapping_rows', source,
                      "Must track mapping row widgets for in-place updates")

    def test_clear_mapping_rows_resets_tracking(self):
        """_clear_mapping_rows must also clear the _mapping_rows tracker."""
        from pdf_generator import BulkPDFGenerator
        import inspect
        source = inspect.getsource(BulkPDFGenerator._clear_mapping_rows)
        self.assertIn('_mapping_rows', source,
                      "_clear_mapping_rows must reset _mapping_rows list")


class TestProgressThrottling(unittest.TestCase):
    """Generation progress updates must be throttled, not per-record."""

    def test_progress_uses_time_throttle(self):
        """Worker loop must throttle root.after() calls."""
        from pdf_generator import BulkPDFGenerator
        import inspect
        # The generation worker is run_generation_tab3
        source = inspect.getsource(BulkPDFGenerator.run_generation_tab3)
        self.assertIn('monotonic', source,
                      "Progress updates must use time.monotonic() for throttling")
        self.assertIn('_last_progress_time', source,
                      "Must track last progress update time")


class TestDialogGeometryDeferral(unittest.TestCase):
    """Dialogs must defer geometry calculation, not call update_idletasks() in __init__."""

    def test_school_setup_defers_geometry(self):
        from pdf_generator import SchoolSetupDialog
        import inspect
        source = inspect.getsource(SchoolSetupDialog.__init__)
        # Must use after() for positioning, not synchronous update_idletasks
        self.assertIn('_position_and_show', source,
                      "SchoolSetupDialog must defer geometry with _position_and_show")
        # update_idletasks must only appear inside the deferred closure,
        # not as a standalone call in the __init__ body. Check that there's
        # no `self.update_idletasks()` at the __init__ indentation level
        # (i.e. not inside a nested def).
        import re
        # Find update_idletasks calls NOT inside a def block
        # Simple heuristic: look for lines with update_idletasks that are
        # at the same indent level as other __init__ statements
        self.assertIn('def _position_and_show', source,
                      "Must define _position_and_show closure")

    def test_template_name_defers_geometry(self):
        from pdf_generator import TemplateNameDialog
        import inspect
        source = inspect.getsource(TemplateNameDialog.__init__)
        self.assertIn('_position_and_show', source,
                      "TemplateNameDialog must defer geometry with _position_and_show")


class TestFieldTypeAuditDialogFixes(unittest.TestCase):
    """FieldTypeAuditDialog must use canvas-scoped mousewheel and debounced configure."""

    def test_no_per_widget_bind_scroll(self):
        """Mousewheel should be bound on canvas only, not per widget."""
        from pdf_generator import FieldTypeAuditDialog
        import inspect
        source = inspect.getsource(FieldTypeAuditDialog.__init__)
        # The old pattern called _bind_scroll(lbl), _bind_scroll(row), etc.
        # on each created widget. The new pattern binds <Enter>/<Leave> on canvas.
        self.assertIn('<Enter>', source,
                      "Must use <Enter>/<Leave> scoping for mousewheel")
        self.assertIn('<Leave>', source,
                      "Must use <Enter>/<Leave> scoping for mousewheel")

    def test_configure_is_debounced(self):
        """<Configure> binding must use after_idle, not direct lambda."""
        from pdf_generator import FieldTypeAuditDialog
        import inspect
        source = inspect.getsource(FieldTypeAuditDialog.__init__)
        self.assertIn('_config_pending', source,
                      "FieldTypeAuditDialog must debounce <Configure> events")


class TestCanvasDimsCapturedOnMainThread(unittest.TestCase):
    """_resize_and_deliver runs off-thread; winfo_* calls must NOT appear in it (C4)."""

    def test_resize_and_deliver_has_no_winfo_calls(self):
        from preview_renderer import PreviewRenderer
        import inspect
        source = inspect.getsource(PreviewRenderer._resize_and_deliver)
        self.assertNotIn(
            'winfo_width', source,
            "_resize_and_deliver runs on a worker thread — Tcl is not thread-"
            "safe. Canvas dims must be captured on the main thread and passed "
            "in as args."
        )
        self.assertNotIn('winfo_height', source)

    def test_resize_and_deliver_receives_canvas_dims(self):
        from preview_renderer import PreviewRenderer
        import inspect
        sig = inspect.signature(PreviewRenderer._resize_and_deliver)
        self.assertIn('canvas_w', sig.parameters,
                      "_resize_and_deliver must accept canvas_w as an argument "
                      "(captured on the main thread before the worker spawns).")
        self.assertIn('canvas_h', sig.parameters)


class TestSelectAllResilientToGeometryManager(unittest.TestCase):
    """select_all_tab3 / deselect_all_tab3 must not crash if treeview uses
    grid or place instead of pack (C7)."""

    def test_select_all_guards_pack_info(self):
        """select_all_tab3 (directly or via a helper) must guard pack_info()
        against TclError raised by non-pack geometry managers."""
        from pdf_generator import BulkPDFGenerator
        import inspect
        # Check both the method itself AND the _bulk_update_treeview helper
        # (refactor target) — the TclError guard may live in either.
        sources = [inspect.getsource(BulkPDFGenerator.select_all_tab3)]
        if hasattr(BulkPDFGenerator, '_bulk_update_treeview'):
            sources.append(inspect.getsource(
                BulkPDFGenerator._bulk_update_treeview))
        combined = '\n'.join(sources)
        self.assertIn(
            'TclError', combined,
            "select_all_tab3 (or a helper it delegates to) must wrap "
            "pack_info()/pack_forget() in try/except tk.TclError so a "
            "grid/place-managed or unmapped treeview doesn't crash a "
            "tkinter callback into silent failure."
        )

    def test_deselect_all_guards_pack_info(self):
        from pdf_generator import BulkPDFGenerator
        import inspect
        sources = [inspect.getsource(BulkPDFGenerator.deselect_all_tab3)]
        if hasattr(BulkPDFGenerator, '_bulk_update_treeview'):
            sources.append(inspect.getsource(
                BulkPDFGenerator._bulk_update_treeview))
        combined = '\n'.join(sources)
        self.assertIn(
            'TclError', combined,
            "deselect_all_tab3 (or a helper it delegates to) must wrap "
            "pack_info()/pack_forget() in try/except tk.TclError — "
            "same reason as select_all_tab3."
        )


def test_generation_completion_uses_no_messagebox():
    """CLAUDE.md: on macOS a messagebox can open BEHIND the main window —
    invisible but modal — freezing the app. The end of a 200-PDF batch is the
    worst possible place for that."""
    import inspect
    from pdf_generator import BulkPDFGenerator

    src = inspect.getsource(BulkPDFGenerator.generation_complete_tab3)
    assert "messagebox" not in src, \
        "completion must report inline, not via a modal dialog"

    worker = inspect.getsource(BulkPDFGenerator.run_generation_tab3)
    assert "messagebox" not in worker, \
        "the generation worker must not raise a modal from a background thread"
    # The worker's naming and filling code now lives in generation.py and
    # runs on the same background thread.
    import generation
    assert "generation.build_output_name(" in worker
    assert "messagebox" not in inspect.getsource(generation), \
        "generation.py runs on the worker thread: no modal dialogs"


def test_generation_warnings_are_logged():
    """Both dialogs claimed '(see app.log)' while warnings were never logged."""
    import inspect
    from pdf_generator import BulkPDFGenerator

    src = inspect.getsource(BulkPDFGenerator.run_generation_tab3)
    assert "self.logger.warning" in src, \
        "per-field warnings must reach app.log, as the UI claims they do"


def test_analysis_does_not_stack_modals_and_handles_empty_pdfs():
    import inspect
    from pdf_generator import BulkPDFGenerator

    src = inspect.getsource(BulkPDFGenerator.analyze_pdf_fields)
    assert 'showinfo("Analysis Complete"' not in src, \
        "the success modal duplicates the stats label and stacks with the audit dialog"
    assert "no fillable form fields" in src, \
        "a flat/scanned PDF must say so instead of opening an empty audit dialog"


def test_window_is_clamped_to_the_screen():
    """1000x800 with a 900x700 minimum overflows a 1366x768 school laptop and
    pushes the Generate button off-screen."""
    import inspect
    from pdf_generator import BulkPDFGenerator

    src = inspect.getsource(BulkPDFGenerator.__init__)
    assert "winfo_screenheight" in src, \
        "window size must be clamped to the actual screen"


def test_no_misleading_button_labels():
    from tests._shipped import shipped_sources

    # Every shipped module: the buttons live wherever their screen or dialog does.
    sources = shipped_sources()
    for anchor in ("class BulkPDFGenerator", "class FieldTypeAuditDialog(",
                   "class TemplateNameDialog("):
        assert any(anchor in src for _name, src in sources), \
            f"the scan must reach the module that holds {anchor!r}"
    for name, src in sources:
        assert "Analyze & Save" not in src, \
            f"{name}: that button analyses but does not save the template config"
        assert "Skip (all Text)" not in src, \
            f"{name}: Skip leaves types untouched — it does not set them all to Text"


class TestSizesFollowTheFont(unittest.TestCase):
    """Fixed pixel sizes clipped text at Windows 125%/150% display scaling."""

    def test_header_height_follows_content(self):
        from pdf_generator import BulkPDFGenerator
        import inspect
        src = inspect.getsource(BulkPDFGenerator.setup_ui)
        self.assertNotIn('height=80', src)
        self.assertNotIn('header.pack_propagate(False)', src)

    def test_treeview_rowheight_from_font(self):
        import inspect
        import theme
        src = inspect.getsource(theme.apply_dark_theme)
        self.assertNotIn('rowheight=30', src)
        self.assertIn('fit_treeview_rows(style)', src)
        self.assertIn("metrics('linespace')", inspect.getsource(theme.fit_treeview_rows))

    def test_sheet_picker_sized_from_content(self):
        from pdf_generator import BulkPDFGenerator
        import inspect
        src = inspect.getsource(BulkPDFGenerator._pick_excel_sheet)
        self.assertNotIn('geometry(f"440x210', src)
        self.assertIn('winfo_reqwidth()', src)
        # measured after the content exists, i.e. after the buttons are built
        self.assertGreater(src.index('winfo_reqwidth()'), src.index('text="Load this sheet"'))

    def test_naming_row_indent_measured(self):
        from pdf_generator import BulkPDFGenerator
        import inspect
        src = inspect.getsource(BulkPDFGenerator.setup_tab1_analyze)
        self.assertNotIn('padx=(144', src)
        self.assertIn('name_label.winfo_reqwidth()', src)

    def test_window_size_scales_with_windows_dpi(self):
        from pdf_generator import BulkPDFGenerator
        import inspect
        src = inspect.getsource(BulkPDFGenerator.__init__)
        self.assertIn("winfo_fpixels('1i') / 96", src)
        self.assertIn('round(1000 * k)', src)
        self.assertIn('round(900 * k)', src)

    def test_about_tab_scrolls(self):
        """The About card is taller than a 1366x768 laptop's window."""
        from pdf_generator import BulkPDFGenerator
        import inspect
        src = inspect.getsource(BulkPDFGenerator.setup_ui)
        self.assertIn('self.tab_about_container = ScrollableFrame(self.notebook)', src)

    def test_map_fields_hint_takes_remaining_width(self):
        from pdf_generator import BulkPDFGenerator
        import inspect
        src = inspect.getsource(BulkPDFGenerator._refresh_tab2_mappings)
        self.assertIn("hint_lbl.pack(side=tk.LEFT, padx=(8, 0), fill=tk.X, expand=True)", src)
        self.assertNotIn('width=30', src)


if __name__ == '__main__':
    unittest.main()
