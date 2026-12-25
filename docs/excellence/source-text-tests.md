# Source-text tests after the Stage 1 split

Stage 1 moved code out of `pdf_generator.py` into `updates.py`, `app_paths.py`,
`widgets.py`, `dialogs.py`, `data_loading.py` and `generation.py`. Many tests
guard a rule by reading source text (`inspect.getsource`, or reading the
`.py` files), so a move can leave such a test passing while it reads nothing.
This table lists every one of them and shows it still reads the real code.

No test was deleted, skipped or weakened.

## Counts

| Status | Tests |
| --- | --- |
| unchanged | 70 |
| retargeted | 10 |
| replaced | 2 |
| **Total** | **82** |

- **unchanged**: the test's text is the same as before Stage 1.
- **retargeted**: the test was edited so it also reads the code's new home.
  Each was proved by breaking the rule in the new location, running the test,
  recording the failing line, and restoring the file.
- **replaced**: two, during the Stage 2.5 wiring of stream B (decision 8). The
  spreadsheet read moved from `load_data_tab3` to `data_loading.load_table`, so
  a test reading `load_data_tab3` for `read_csv` text read nothing. Each now
  loads a real file through `load_data_tab3` and checks what the app holds.

## Why most tests needed no change

The methods that moved (`_generate_single_pdf`, `format_value_tab3`,
`find_missing_fields`, `find_duplicate_headers`, `row_is_blank`,
`field_allowed_values`, `assign_export_columns`) are still attributes of
`BulkPDFGenerator`, bound to the same function objects that now live in
`generation.py` and `data_loading.py`. `inspect.getsource` follows the
function object, so `inspect.getsource(BulkPDFGenerator._generate_single_pdf)`
returns the body in `generation.py`. The same holds for the classes
re-exported from `widgets.py` and `dialogs.py`.

The one change that was not a cut and paste is the file-naming code. It sat
inline in the `run_generation_tab3` loop and is now
`generation.build_output_name` and `generation.unique_output_path`. Tests
that read `run_generation_tab3` for text which stayed there
(`test_generation_flags_rows_with_blank_critical_fields`, `test_generation_logs_row_numbers_not_names_or_values`, `test_generation_loop_checks_closing_flag`, `test_generation_warnings_are_logged`, `test_progress_uses_time_throttle`, `test_run_generation_collects_error_details`, `test_run_generation_opens_reader_once`, `test_uses_loc_not_iloc_for_row_lookup`)
are unchanged; the three that read the naming statements were retargeted.

## The table

| Test | Rule it guards | Status | Evidence |
| --- | --- | --- | --- |
| `test_audit_2026_11.py::TestNoStudentDataInAppLog::test_generation_logs_row_numbers_not_names_or_values` | Generation log messages carry spreadsheet row numbers only. | unchanged | Reads `run_generation_tab3`, which still holds all 3 of its log calls (the regex in the test finds them), so the check is not empty. |
| `test_audit_2026_11.py::TestNoStudentDataInAppLog::test_no_log_call_in_any_module_passes_names_or_values` | No log call in any shipped module passes a name, a cell value, a file name or exception text to app.log. | retargeted (T1.2a, new) | Broke the rule (added `self.logger.info('filling %s', row_data)` to `generation._generate_single_pdf`), ran the test, restored the file. It failed with: `AssertionError: 'row_data' unexpectedly found in {'row_data'} : generation.py:235 logger call passes row_data: self.logger.info('filling %s', row_data)` |
| `test_audit_2026_11.py::TestOutputFilenameLength::test_filename_stem_is_capped` | Output file names are cut to 120 characters so deep OneDrive folders stay under the Windows path limit. | retargeted (T1.2b) | Broke the rule (changed `stem[:120]` to `stem[:200]` in `generation.build_output_name`), ran the test, restored the file. It failed with: `AssertionError: 'stem[:120]' not found in 'def build_output_name(ctx, row, idx, critical):\n    """Name the PDF for one spreadsheet row.\n\n    The statements are the one …` |
| `test_auto_update.py::test_startup_update_path_is_nonmodal` | The start-up update check reports its result inline, never in a message box. | unchanged | Reads `pdf_generator.py: BulkPDFGenerator._maybe_auto_check_update`, `pdf_generator.py: BulkPDFGenerator._show_startup_update_result`, which did not move. |
| `test_auto_update.py::test_startup_update_check_is_backgrounded` | The start-up update check runs on a background thread. | unchanged | Reads `pdf_generator.py: BulkPDFGenerator._maybe_auto_check_update`, which did not move. |
| `test_auto_update.py::test_startup_update_respects_daily_throttle` | The start-up update check runs at most once a day. | unchanged | Reads `pdf_generator.py: BulkPDFGenerator._maybe_auto_check_update`, which did not move. |
| `test_data_fidelity.py::TestCsvLeadingZeroPreservation::test_csv_load_matches_excel_dtype_str` | Every CSV cell loads as text (was: the CSV branch of load_data_tab3 must pass dtype=str to pd.read_csv). | replaced (Stage 2.5, stream B wiring) | Now a behaviour test: loads a CSV through `load_data_tab3` and checks every cell is a `str`, with leading zeros, a date and `10.50` as typed. Broke the rule (removed `dtype=str` from `pd.read_csv` in `data_loading.read_csv_table`), ran the test, restored the file. It failed with: `AssertionError: Lists differ: [123, 45] != ['00123', '00045']` |
| `test_data_fidelity.py::TestPdfReaderClosedInLoadData::test_load_data_closes_reader_in_finally` | The PdfReader opened in load_data_tab3 must be closed in a finally block. | unchanged | Reads `pdf_generator.py: BulkPDFGenerator.load_data_tab3`, which did not move. |
| `test_data_fidelity.py::TestFallbackPathDateConversion::test_fallback_path_passes_data_type` | The else-branch in _generate_single_pdf must resolve a data_type. | unchanged | Test text untouched. It now reads `generation.py: _generate_single_pdf` through the old name. Broke the rule (split the `format_value_tab3(...)` call so `data_type` fell on the next line, in `generation.py`), ran the test, restored the file. It failed with: `AssertionError: 'data_type' not found in 'value = self.format_value_tab3(' : format_value_tab3 must receive a data_type arg so Excel-serial dates convert in the fallback …` |
| `test_data_fidelity.py::TestGenerationRowLookupByLabel::test_uses_loc_not_iloc_for_row_lookup` | Generation looks rows up by index label (.loc), not position (.iloc), so it can never fill the wrong row. | unchanged | Reads `pdf_generator.py: BulkPDFGenerator.run_generation_tab3`. The text this test looks for stayed in `run_generation_tab3` when the naming statements were taken out; the test passes. |
| `test_field_types.py::test_push_button_is_never_filled` | A 'Print Form' push button is not a data field. | unchanged | Test text untouched. It now reads `generation.py: _generate_single_pdf` through the old name. Broke the rule (changed the `'Button'` skip to `'PushB'` in `generation.py`), ran the test, restored the file. It failed with: `AssertionError: _generate_single_pdf must explicitly skip push-button fields` |
| `test_generation_perf.py::TestReaderHoistedOutOfLoop::test_single_pdf_does_not_reopen_reader` | _generate_single_pdf never reopens the template PDF. | unchanged | Test text untouched. It now reads `generation.py: _generate_single_pdf` through the old name. Broke the rule (added `PdfReader(ctx['pdf_path'])` to `generation._generate_single_pdf`), ran the test, restored the file. It failed with: `AssertionError: 'PdfReader(' unexpectedly found in 'def _generate_single_pdf(self, ctx, row_data, output_path):\n    """Generate a single PDF with combed field support.\n …` |
| `test_generation_perf.py::TestReaderHoistedOutOfLoop::test_run_generation_opens_reader_once` | The template PDF is opened once per batch, in run_generation_tab3. | unchanged | Reads `pdf_generator.py: BulkPDFGenerator.run_generation_tab3`. The text this test looks for stayed in `run_generation_tab3` when the naming statements were taken out; the test passes. |
| `test_generation_perf.py::TestErrorSurfacing::test_run_generation_collects_error_details` | Per-row errors are collected during generation. | unchanged | Reads `pdf_generator.py: BulkPDFGenerator.run_generation_tab3`. The text this test looks for stayed in `run_generation_tab3` when the naming statements were taken out; the test passes. |
| `test_generation_perf.py::TestErrorSurfacing::test_completion_dialog_shows_error_details` | Per-row errors are shown to the teacher when generation finishes. | unchanged | Reads `pdf_generator.py: BulkPDFGenerator.generation_complete_tab3`, which did not move. |
| `test_gui_audit_fixes.py::TestWindowsCsvEncoding::test_csv_fallback_is_cp1252_everywhere` | Excel on Windows writes cp1252, not latin-1, for the data and the headings. | replaced (Stage 2.5, stream B wiring) | Now a behaviour test: loads a cp1252 CSV through `load_data_tab3` and checks the curly quotes and dash in the cells, in the column names and in the duplicate-heading warning. Broke the rule (changed the fallback in `data_loading._csv_text` from `cp1252` to `latin-1`), ran the test, restored the file. It failed with: `AssertionError: Lists differ: ['Surname', 'Carer\x92s name', 'carer\x92s name'] != ['Surname', 'Carer’s name', 'carer’s name']` |
| `test_gui_audit_fixes.py::TestTemplateDoesNotBleedOntoAnotherPdf::test_analyze_drops_template_for_a_different_pdf` | A saved template's settings are only applied to the PDF they were made for (analysis). | unchanged | Reads `pdf_generator.py: BulkPDFGenerator.analyze_pdf_fields`, which did not move. |
| `test_gui_audit_fixes.py::TestTemplateDoesNotBleedOntoAnotherPdf::test_template_load_reanalyses_when_fields_are_for_another_pdf` | A saved template's settings are only applied to the PDF they were made for (template load). | unchanged | Reads `pdf_generator.py: BulkPDFGenerator.load_template_config`, which did not move. |
| `test_gui_audit_fixes.py::TestTemplateLoadWithMissingPdf::test_missing_pdf_is_an_error_not_a_success` | Loading a template whose PDF is missing reports an error, not success. | unchanged in Stage 1; markers changed in step S2 (see below) | Reads `pdf_generator.py: BulkPDFGenerator.load_template_config`, which did not move. |
| `test_gui_audit_fixes.py::TestOutputFilenameUsesTemplateName::test_ctx_template_name_comes_from_tab1_name` | The output file name uses the template name from Tab 1. | unchanged | Reads `pdf_generator.py: BulkPDFGenerator.start_generation_tab3`, which did not move. |
| `test_gui_audit_fixes.py::TestScrollableFrameFollowsWindowWidth::test_canvas_configure_resizes_the_embedded_frame` | Scrollable content follows the window width. | unchanged | Test text untouched. `inspect.getsourcefile` shows it now reads `widgets.py: ScrollableFrame.__init__`, `widgets.py: ScrollableFrame._fit_content_width`, the moved code itself (text-identical to before the move), not a stub. |
| `test_gui_audit_fixes.py::TestScrollableFrameFollowsWindowWidth::test_tab3_status_text_is_not_on_the_template_row` | Tab 3's status text does not share a row with the template picker (it pushed Browse off screen). | unchanged | Reads `pdf_generator.py: BulkPDFGenerator.setup_tab3_generate`, which did not move. |
| `test_gui_audit_fixes.py::TestMouseWheelWorksOverContent::test_dispatcher_uses_pointer_position` | The mouse wheel scrolls the frame under the pointer. | unchanged | Test text untouched. It now reads `widgets.py: ScrollableFrame._dispatch_mousewheel` through the old name. Broke the rule (replaced `winfo_containing(...)` with `event.widget` in `widgets.py`), ran the test, restored the file. It failed with: `AssertionError: 'winfo_containing(event.x_root, event.y_root)' not found in '    @staticmethod\n    def _dispatch_mousewheel(event):\n        """Scroll the ScrollableFram …` |
| `test_gui_audit_fixes.py::TestMouseWheelWorksOverContent::test_binding_is_global_not_per_canvas` | The mouse wheel binding is interpreter-wide, not on one canvas. | unchanged | Test text untouched. `inspect.getsourcefile` shows it now reads `widgets.py: ScrollableFrame.__init__`, `widgets.py: ScrollableFrame._install_wheel_dispatcher`, the moved code itself (text-identical to before the move), not a stub. |
| `test_gui_audit_fixes.py::TestPrimaryActionsArePinned::test_pages_have_action_bars` | Each page has a pinned action bar. | unchanged | Reads `pdf_generator.py: BulkPDFGenerator._make_page_with_action_bar`, `pdf_generator.py: BulkPDFGenerator.setup_ui`, which did not move. |
| `test_gui_audit_fixes.py::TestPrimaryActionsArePinned::test_generate_button_lives_in_the_bar` | Generate sits in the pinned action bar. | unchanged | Reads `pdf_generator.py: BulkPDFGenerator.setup_tab3_generate`, which did not move. |
| `test_gui_audit_fixes.py::TestPrimaryActionsArePinned::test_save_template_lives_in_the_bar` | Save Template sits in the pinned action bar. | unchanged | Reads `pdf_generator.py: BulkPDFGenerator.setup_tab1_analyze`, which did not move. |
| `test_gui_audit_fixes.py::TestUnmappedFieldsAreLeftBlank::test_no_by_name_fallback_remains_in_generation` | Unmapped fields stay blank: generation never falls back to matching a column by the field name. | retargeted (T1.2b) | Broke the rule (changed `(cf.excel_column or '')` to `(cf.excel_column or cf.field_name)` in `generation.build_output_name`), ran the test, restored the file. It failed with: `AssertionError: <re.Match object; span=(702, 731), match='excel_column or cf.field_name'> is not None : build_output_name` |
| `test_gui_audit_fixes.py::TestUnmappedFieldsAreLeftBlank::test_auto_map_runs_before_validation_on_load` | Auto-mapping runs before validation when data or a template loads. | unchanged | Reads `pdf_generator.py: BulkPDFGenerator.load_data_tab3`, `pdf_generator.py: BulkPDFGenerator.load_template_config`, which did not move. |
| `test_gui_audit_fixes.py::TestBlankIdentifiersAreReported::test_generation_flags_rows_with_blank_critical_fields` | A row with a blank identifier (no name) is reported, not passed off as generated cleanly. | unchanged | Reads `pdf_generator.py: BulkPDFGenerator.run_generation_tab3`. The text this test looks for stayed in `run_generation_tab3` when the naming statements were taken out; the test passes. |
| `test_lifecycle_robustness.py::TestCloseDuringGeneration::test_on_closing_sets_closing_flag` | Closing the window sets the flag that stops the worker. | unchanged | Reads `pdf_generator.py: BulkPDFGenerator.on_closing`, which did not move. |
| `test_lifecycle_robustness.py::TestCloseDuringGeneration::test_generation_loop_checks_closing_flag` | The generation loop stops when the window is closing. | unchanged | Reads `pdf_generator.py: BulkPDFGenerator.run_generation_tab3`. The text this test looks for stayed in `run_generation_tab3` when the naming statements were taken out; the test passes. |
| `test_lifecycle_robustness.py::TestCloseDuringGeneration::test_closing_flag_initialised` | The closing flag exists from start-up. | unchanged | Reads `pdf_generator.py: BulkPDFGenerator.__init__`, which did not move. |
| `test_lifecycle_robustness.py::TestTemplateLoadRefreshesTable::test_display_called_outside_saved_types_gate` | The fields table fills on template load even when the template has no saved data types. | unchanged | Reads `pdf_generator.py: BulkPDFGenerator.load_template_config`, which did not move. |
| `test_mapping_integrity.py::test_sheet_picker_prefers_the_data_entry_sheet` | The sheet picker prefers the data-entry sheet over the first sheet. | unchanged | Reads `pdf_generator.py: BulkPDFGenerator._pick_excel_sheet`, which did not move. |
| `test_performance.py::TestScrollableFrameDebounce::test_configure_binding_uses_after_idle` | The &lt;Configure> handler must not call canvas.configure() directly. | unchanged | Test text untouched. It now reads `widgets.py: ScrollableFrame._on_configure` through the old name. Broke the rule (replaced `after_idle` with a direct `canvas.configure` in `widgets.py`), ran the test, restored the file. It failed with: `AssertionError: 'canvas.configure' unexpectedly found in '    def _on_configure(self, event):\n        """Debounced configure handler — coalesces multiple events."""\n …` |
| `test_performance.py::TestScrollableFrameDebounce::test_update_scrollregion_resets_flag` | The deferred update must reset the pending flag so future events trigger. | unchanged | Test text untouched. `inspect.getsourcefile` shows it now reads `widgets.py: ScrollableFrame._update_scrollregion`, the moved code itself (text-identical to before the move), not a stub. |
| `test_performance.py::TestTreeviewHoverThrottle::test_hover_uses_throttle_guard` | The on_motion handler must skip events when a timer is pending. | unchanged | Reads `theme.py: bind_treeview_hover`, which did not move. |
| `test_performance.py::TestPreviewRendererThreading::test_renderer_has_request_id_guard` | Stale-result guard: _request_id must increment on each request. | unchanged | Reads `preview_renderer.py: PreviewRenderer.request_preview`, which did not move. |
| `test_performance.py::TestPreviewRendererThreading::test_worker_uses_bilinear_for_fast_pass` | Fast pass must use BILINEAR, not LANCZOS. | unchanged | Reads `preview_renderer.py: PreviewRenderer._resize_and_deliver`, which did not move. |
| `test_performance.py::TestPreviewRendererThreading::test_renderer_has_shutdown` | shutdown() must exist and set the _shutdown flag. | unchanged | Reads `preview_renderer.py: PreviewRenderer.shutdown`, which did not move. |
| `test_performance.py::TestPreviewRendererThreading::test_font_cached_at_init` | Font resolution must happen once at init, not per render. | unchanged | Reads `preview_renderer.py: PreviewRenderer.__init__`, `preview_renderer.py: PreviewRenderer._worker_render`, which did not move. |
| `test_performance.py::TestPreviewRendererThreading::test_worker_does_not_access_fitz` | The preview worker thread never touches PyMuPDF, which is not thread-safe. | unchanged | Reads `preview_renderer.py: PreviewRenderer._worker_render`, which did not move. |
| `test_performance.py::TestSelectAllBatching::test_select_all_uses_pack_forget` | Treeview must be detached during bulk updates. | unchanged | Reads `pdf_generator.py: BulkPDFGenerator._bulk_update_treeview`, `pdf_generator.py: BulkPDFGenerator.select_all_tab3`, which did not move. |
| `test_performance.py::TestSelectAllBatching::test_deselect_all_uses_pack_forget` | deselect_all must also batch. | unchanged | Reads `pdf_generator.py: BulkPDFGenerator._bulk_update_treeview`, `pdf_generator.py: BulkPDFGenerator.deselect_all_tab3`, which did not move. |
| `test_performance.py::TestTab2InPlaceUpdate::test_refresh_checks_for_inplace_update` | _refresh_tab2_mappings must check if in-place update is possible. | unchanged | Reads `pdf_generator.py: BulkPDFGenerator._refresh_tab2_mappings`, which did not move. |
| `test_performance.py::TestTab2InPlaceUpdate::test_clear_mapping_rows_resets_tracking` | _clear_mapping_rows must also clear the _mapping_rows tracker. | unchanged | Reads `pdf_generator.py: BulkPDFGenerator._clear_mapping_rows`, which did not move. |
| `test_performance.py::TestProgressThrottling::test_progress_uses_time_throttle` | Worker loop must throttle root.after() calls. | unchanged | Reads `pdf_generator.py: BulkPDFGenerator.run_generation_tab3`. The text this test looks for stayed in `run_generation_tab3` when the naming statements were taken out; the test passes. |
| `test_performance.py::TestDialogGeometryDeferral::test_school_setup_defers_geometry` | SchoolSetupDialog works out its position after it is drawn, not in __init__. | unchanged | Test text untouched. It now reads `dialogs.py: SchoolSetupDialog.__init__` through the old name. Broke the rule (renamed `_position_and_show` in `dialogs.py`), ran the test, restored the file. It failed with: `AssertionError: '_position_and_show' not found in '    def __init__(self, parent, current_name: str = "", current_year: str = ""):\n        super().__init__(parent)\n …` |
| `test_performance.py::TestDialogGeometryDeferral::test_template_name_defers_geometry` | TemplateNameDialog works out its position after it is drawn, not in __init__. | unchanged | Test text untouched. `inspect.getsourcefile` shows it now reads `dialogs.py: TemplateNameDialog.__init__`, the moved code itself (text-identical to before the move), not a stub. |
| `test_performance.py::TestFieldTypeAuditDialogFixes::test_no_per_widget_bind_scroll` | Mousewheel should be bound on canvas only, not per widget. | unchanged | Test text untouched. `inspect.getsourcefile` shows it now reads `dialogs.py: FieldTypeAuditDialog.__init__`, the moved code itself (text-identical to before the move), not a stub. |
| `test_performance.py::TestFieldTypeAuditDialogFixes::test_configure_is_debounced` | &lt;Configure> binding must use after_idle, not direct lambda. | unchanged | Test text untouched. `inspect.getsourcefile` shows it now reads `dialogs.py: FieldTypeAuditDialog.__init__`, the moved code itself (text-identical to before the move), not a stub. |
| `test_performance.py::TestCanvasDimsCapturedOnMainThread::test_resize_and_deliver_has_no_winfo_calls` | _resize_and_deliver runs off-thread; winfo_* calls must NOT appear in it (C4). | unchanged | Reads `preview_renderer.py: PreviewRenderer._resize_and_deliver`, which did not move. |
| `test_performance.py::TestSelectAllResilientToGeometryManager::test_select_all_guards_pack_info` | Select All copes when the table is not managed by pack. | unchanged | Reads `pdf_generator.py: BulkPDFGenerator._bulk_update_treeview`, `pdf_generator.py: BulkPDFGenerator.select_all_tab3`, which did not move. |
| `test_performance.py::TestSelectAllResilientToGeometryManager::test_deselect_all_guards_pack_info` | Deselect All copes when the table is not managed by pack. | unchanged | Reads `pdf_generator.py: BulkPDFGenerator._bulk_update_treeview`, `pdf_generator.py: BulkPDFGenerator.deselect_all_tab3`, which did not move. |
| `test_performance.py::test_generation_completion_uses_no_messagebox` | Generation reports its result inline: no message box from the worker or the completion step (on macOS one can open behind the window and freeze the app). | retargeted (T1.2b) | Broke the rule (added a `messagebox.showinfo` call inside `generation._generate_single_pdf`), ran the test, restored the file. It failed with: `AssertionError: generation.py runs on the worker thread: no modal dialogs` |
| `test_performance.py::test_generation_warnings_are_logged` | Generation warnings are written to app.log, as the screen says they are. | unchanged | Reads `pdf_generator.py: BulkPDFGenerator.run_generation_tab3`. The text this test looks for stayed in `run_generation_tab3` when the naming statements were taken out; the test passes. |
| `test_performance.py::test_analysis_does_not_stack_modals_and_handles_empty_pdfs` | Analysis shows no stacked dialogs and copes with a PDF that has no fields. | unchanged | Reads `pdf_generator.py: BulkPDFGenerator.analyze_pdf_fields`, which did not move. |
| `test_performance.py::test_window_is_clamped_to_the_screen` | The window is clamped to the screen so Generate stays visible on a 1366x768 laptop. | unchanged | Reads `pdf_generator.py: BulkPDFGenerator.__init__`, which did not move. |
| `test_performance.py::test_no_misleading_button_labels` | No button says "Analyze & Save" or "Skip (all Text)": the labels must say what the button does. | retargeted (T1.2a) | Broke the rule (changed the label to `"Skip (all Text)"` in `dialogs.py`), ran the test, restored the file. It failed with: `AssertionError: dialogs.py: Skip leaves types untouched — it does not set them all to Text` |
| `test_performance.py::TestSizesFollowTheFont::test_header_height_follows_content` | The header height comes from its content, not fixed pixels. | unchanged | Reads `pdf_generator.py: BulkPDFGenerator.setup_ui`, which did not move. |
| `test_performance.py::TestSizesFollowTheFont::test_treeview_rowheight_from_font` | Table row height comes from the font. | unchanged | Reads `theme.py: apply_dark_theme`, `theme.py: fit_treeview_rows`, which did not move. |
| `test_performance.py::TestSizesFollowTheFont::test_sheet_picker_sized_from_content` | The sheet picker is sized from its content. | unchanged | Reads `pdf_generator.py: BulkPDFGenerator._pick_excel_sheet`, which did not move. |
| `test_performance.py::TestSizesFollowTheFont::test_naming_row_indent_measured` | The naming row indent is measured, not a fixed pixel count. | unchanged | Reads `pdf_generator.py: BulkPDFGenerator.setup_tab1_analyze`, which did not move. |
| `test_performance.py::TestSizesFollowTheFont::test_window_size_scales_with_windows_dpi` | The window size scales with Windows display scaling. | unchanged | Reads `pdf_generator.py: BulkPDFGenerator.__init__`, which did not move. |
| `test_performance.py::TestSizesFollowTheFont::test_about_tab_scrolls` | The About tab scrolls (its card is taller than a 1366x768 laptop window). | unchanged | Reads `pdf_generator.py: BulkPDFGenerator.setup_ui`, which did not move. |
| `test_performance.py::TestSizesFollowTheFont::test_map_fields_hint_takes_remaining_width` | The Map Fields hint takes the remaining width. | unchanged | Reads `pdf_generator.py: BulkPDFGenerator._refresh_tab2_mappings`, which did not move. |
| `test_preview_rows.py::test_preview_does_not_skip_on_the_first_column_alone` | The preview keeps a row whose first column is blank if other columns have values. | unchanged | Reads `pdf_generator.py: BulkPDFGenerator.show_preview_tab3`, which did not move. |
| `test_preview_rows.py::test_validation_uses_the_same_blank_rule_as_the_preview` | Validation and the preview use the same rule for a blank row. | unchanged | Reads `pdf_generator.py: BulkPDFGenerator.validate_data_tab3`, which did not move. |
| `test_release_guard_hook.py::TestReleaseGuardHook::test_settings_wire_up_the_hook` | The release-guard hook is wired up in .claude/settings.json. | unchanged | Reads a file this stage did not change. |
| `test_release_template.py::TestReleaseInstallInstructions::test_install_instructions_present` | release.yml keeps the teacher install instructions ("Run anyway", "Open Anyway"). | unchanged | Reads a file this stage did not change. |
| `test_theme_colours.py::TestTkWidgetsKeepTheirColours::test_no_autostyle_keyword` | Stock tkinter widgets reject autostyle=; it crashed v2.15-v2.17 at start-up. | retargeted (T1.2a) | Broke the rule (added `autostyle=False` to the `tk.Canvas` in `widgets.py`), ran the test, restored the file. It failed with: `AssertionError: Lists differ: ['widgets.py:28'] != []` |
| `test_theme_colours.py::TestTkWidgetsKeepTheirColours::test_global_api_stays_off` | enable_global_api() would make ttkbootstrap repaint every plain tk widget. | retargeted (T1.2a) | Broke the rule (added `ttk.utility.enable_global_api()` to `dialogs.py`), ran the test, restored the file. It failed with: `AssertionError: Lists differ: ['dialogs.py:16'] != []` |
| `test_theme_colours.py::TestTkWidgetsKeepTheirColours::test_tk_widgets_come_from_stock_tkinter` | ttk.&lt;Canvas\|Text\|TkLabel\|...> are ttkbootstrap's themed tk classes; use tk.&lt;...>. | retargeted (T1.2a) | Broke the rule (changed `tk.Canvas(` to `ttk.Canvas(` in `widgets.py`), ran the test, restored the file. It failed with: `AssertionError: Lists differ: ['widgets.py:28 ttk.Canvas'] != []` |
| `test_theme_colours.py::TestTextContrast::test_selected_treeview_row_is_readable` | The selected table row has readable contrast (the stock theme gives 2.1:1). | unchanged | Reads `theme.py: apply_dark_theme`, which did not move. |
| `test_theme_colours.py::TestTextContrast::test_solid_buttons_readable_in_every_state` | White button text must pass at rest, hover and press (litera fails all three). | unchanged | Reads `theme.py: apply_dark_theme`, which did not move. |
| `test_theme_colours.py::TestTextContrast::test_outline_buttons_readable_in_every_state` | Accent text at rest, white on a darkened fill when hovered/pressed. | unchanged | Reads `theme.py: apply_dark_theme`, which did not move. |
| `test_theme_colours.py::TestTextContrast::test_buttons_are_solid_primary_or_one_outline_style` | Two button kinds only: solid primary/success, or outline-primary. | retargeted (T1.2a) | Broke the rule (changed the Skip button to `bootstyle='danger'` in `dialogs.py`), ran the test, restored the file. It failed with: `AssertionError: {'outline-primary', 'danger', 'primary', 'success'} not less than or equal to {'outline-primary', 'primary', 'success'} : every ttk.Button needs an explic …` |
| `test_theme_colours.py::TestTextContrast::test_disabled_notebook_tab_is_greyed` | A disabled notebook tab is drawn greyed out. | unchanged | Reads `theme.py: apply_dark_theme`, which did not move. |
| `test_theme_colours.py::TestTextContrast::test_page_frames_use_page_colour` | litera paints ttk.Frame white; the page must be bg_base so cards stand out. | unchanged | Reads `theme.py: apply_dark_theme`, which did not move. |
| `test_theme_font.py::TestFont::test_no_font_sizes_bypass_font` | A literal (family, size) tuple would skip the macOS scale. | retargeted (T1.2a) | Broke the rule (changed `font=font(10)` to `font=('Arial', 10)` in `dialogs.py`), ran the test, restored the file. It failed with: `AssertionError: Lists differ: ['dialogs.py:43', 'dialogs.py:162', 'dialogs.py:305'] != []` |
| `test_update_check.py::TestUpdateResultIsInline::test_show_update_result_uses_no_messagebox` | The update-check result must be reported INLINE, never via a modal dialog. | unchanged | Reads `pdf_generator.py: BulkPDFGenerator._show_update_result`, which did not move. |

## Left out of the table

`tests/test_saved_files.py` and `tests/test_generate_version.py` call
`read_text`, but on data files (the v2.19 JSON fixtures, a settings file in a
temporary folder, a generated `_version.py`), not on source code.

## Behaviour tests that also cover the moved code

These do not read source text, so they are not in the table, but the same
break-and-restore check was run on them:

- `test_output_naming.py::TestNameLengthCap::test_a_long_name_is_cut_to_120_characters_before_the_extension`: changed `stem[:120]` to `stem[:200]` in `generation.build_output_name`. Failed with: `AssertionError: assert ['AAAAAAAAAAA...ege 2026.pdf'] == ['AAAAAAAAAAA...AAAAAAAA.pdf']`
- `test_update_check.py::TestCertificateFallback::test_windows_tries_system_store_first`: removed the Windows branch of the trust-store order in `updates._ssl_contexts`. Failed with: `AssertionError: Lists differ: ['/Users/davidarmstrong/Antigravity/VCAA_P[62 chars]None] != [None, '/Users/davidarmstrong/Antigravity/[62 chars]pem']`
- `test_mapping_integrity.py::test_find_duplicate_headers`: disabled the duplicate check in `data_loading.find_duplicate_headers`. Failed with: `AssertionError: assert [] == ['Name']`
- `test_audit_2026_11.py::TestUpdateLinkStaysOnThisRepo::test_foreign_manifest_url_is_replaced`: removed the repository check on the manifest link in `updates.check_for_update`. Failed with: `AssertionError: 'file:///C:/Windows/System32/calc.exe' != 'https://github.com/mrdavearms/bulk-pdf-extractor-and-generator/releases/latest'`

## Stage 2.5 wiring (25 December 2026)

### Source-text tests added

These are new, so they are not in the counts above. Each was seen failing
before the wiring it guards was written.

| Test | Rule it guards | Reads |
| --- | --- | --- |
| `test_wiring_c.py::TestCallbackErrors::test_main_installs_the_hooks_before_the_build_check_takes_over` | `main()` installs the crash hooks before the window exists, and sets the Tk callback handler before `smoke_mode.run` swaps in its own. | `pdf_generator.py: main` |
| `test_wiring_c.py::TestCaughtErrorsAreLoggedSafely::test_every_handler_logs_the_safe_summary` (7 cases) | Each `except` that ends a button press logs `diagnostics.safe_summary`, never the error. Five of the seven also have a behaviour test beside it. | `pdf_generator.py`: `load_template_config`, `analyze_pdf_fields`, `_render_preview_at_zoom`, `export_mapping_file`, `save_template_config`, `load_data_tab3`, `run_generation_tab3` |
| `test_wiring_c.py::TestCaughtErrorsAreLoggedSafely::test_nothing_hands_a_caught_error_to_the_logger` | No `logger.exception(` and no `exc_info=` in `pdf_generator.py`. | `pdf_generator.py` (whole file) |
| `test_wiring_b.py::TestAStudentCalledNan::test_no_blank_test_compares_with_the_word_nan` | No blank test in `pdf_generator.py` compares a cell with the word "nan" (a student can be called Nan). Two behaviour tests beside it check the preview and the validation list. | `pdf_generator.py` (whole module) |

### Source-text tests replaced

The two rows marked "replaced" in the table above. Both replacements keep the
old test's name and were written by the wiring builder, so under decision 8 a
reviewer that did not write them still needs to confirm each guards the same
rule.

## Step S2 (no message boxes)

One source-text test asserted message-box text and was changed under the S2
rule (an assertion that a box was shown becomes an assertion that the same
message is shown inline, and nothing else). The full list of tests changed in
that step, with old and new assertions, is in
[s2-changed-tests.md](s2-changed-tests.md).

| Test | Rule it guards | Old markers | New markers | Proof |
| --- | --- | --- | --- | --- |
| `test_gui_audit_fixes.py::TestTemplateLoadWithMissingPdf::test_missing_pdf_is_an_error_not_a_success` | Loading a template whose PDF is missing reports an error, not success. | `messagebox.showinfo("Template Loaded"` after the existence check, with `showerror` between | `f"Loaded the template {self.current_template.template_name}. "` after the existence check, with `self._notify_template(` + `'error',` between | Broke the rule (the missing-PDF message's kind set to `'success'`), ran the test, restored the file. It failed with: `AssertionError: "self._notify_template(\n                    'error'," not found in 'os.path.exists(pdf_path): …` |

New source-text tests added in steps S2 and S4 (each sits beside behaviour
tests of the same rule):

| Test | Rule it guards | Reads |
| --- | --- | --- |
| `test_s2_inline_messages.py::test_no_message_box_call_is_left` (2 cases) | No `messagebox.<name>(...)` call in `pdf_generator.py` or `dialogs.py` (read as a syntax tree, so a comment that mentions one does not count). | `pdf_generator.py`, `dialogs.py` (whole files) |
| `test_s2_inline_messages.py::test_the_dialogs_no_longer_import_the_message_box` | `dialogs.py` does not mention `messagebox`. | `dialogs.py` (whole module) |
| `test_s2_inline_messages.py::TestTheStrips::test_each_tab_has_one_in_its_pinned_bar` | Each of the three working tabs builds a `StatusStrip` in its pinned bar; the Analyse one sits above its buttons. | `pdf_generator.py`: `setup_tab1_analyze`, `setup_tab2_mapping`, `setup_tab3_generate` |
| `test_s2_inline_messages.py::TestTheStrips::test_the_map_tab_has_a_pinned_bar_like_the_other_two` | The Map tab is a page with a pinned action bar. | `pdf_generator.py: setup_ui` |
| `test_s2_inline_messages.py::TestTheStrips::test_a_question_puts_the_keyboard_on_its_button` | A question asked in a strip moves keyboard focus to its button, and its buttons use the quiet outline style. | `widgets.py: StatusStrip.show` |
| `test_s2_inline_messages.py::TestDialogs::test_each_dialog_has_a_line_for_the_message` (3 cases) | Each dialog builds an error-coloured line for its own messages. | `dialogs.py`: the three dialogs' `__init__` |
| `test_s7_background_load.py::TestTheLoadButton::test_it_is_wired_to_the_background_read` | The Load button calls `load_pressed_tab3`, the path that reads on a worker thread. Behaviour tests beside it press that method. | `pdf_generator.py: setup_tab3_generate` |
| `test_s7_background_load.py::TestTheLoadButton::test_the_worker_touches_no_window_and_no_pymupdf` | The worker that reads the spreadsheet uses `data_loading.load_table` and `_post_to_ui` only: no Tk, no PyMuPDF. A behaviour test beside it checks the read runs off the main thread and the checks run on it. | `pdf_generator.py: _read_spreadsheet_tab3` |

## Stage 3, steps S3, S5 and S6

These steps rebuilt the Home tab, the Map tab's top, the Generate tab's
wording and the four dialogs. Every source-text test in the table above still
passes unchanged and still reads the real code: none was retargeted, replaced,
deleted or skipped. Three are worth naming because the code they read was
rewritten around them.

| Test | What it reads | Why it still means what it says |
| --- | --- | --- |
| `test_performance.py::TestFieldTypeAuditDialogFixes::test_no_per_widget_bind_scroll` | `'<Enter>'` and `'<Leave>'` in `FieldTypeAuditDialog.__init__` | The wheel is still switched on and off by the pointer entering and leaving the list's canvas, and is still one binding, now on the dialog so it also works over the rows. |
| `test_performance.py::TestFieldTypeAuditDialogFixes::test_configure_is_debounced` | `'_config_pending'` in the same method | The list keeps its own canvas and the same debounced `<Configure>` handler. |
| `test_s2_inline_messages.py::TestTheStrips::test_a_question_puts_the_keyboard_on_its_button` | `'self.buttons[focus].focus_set()'` in `StatusStrip.show` | The line is unchanged; the same button is also remembered as the one Escape presses. |

The only edits to existing tests were eight expected strings ("Analyze" to
"Analyse", and the tab's new name), listed in `s3-changed-tests.md`.

New source-text tests are in `tests/test_s3_home.py`,
`tests/test_s5_keyboard.py` and `tests/test_s6_one_look.py`. They read the
functions through `inspect.getsource` on the app's own classes, so they follow
the code if it moves. `test_s6_one_look.py` also parses the four screen
modules (`pdf_generator.py`, `dialogs.py`, `widgets.py`,
`markdown_renderer.py`) to refuse a hex colour, a text size off the type
scale or a gap off the spacing scale.
