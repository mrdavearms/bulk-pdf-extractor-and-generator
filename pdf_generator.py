#!/usr/bin/env python3
"""
Bulk PDF Generator v2.5
A GUI application to analyze PDF templates, map fields, and batch-fill forms.

Features:
- Multi-stage tabbed interface with modern dark theme
- PDF template analysis with visual field preview
- Combed field detection and smart filling
- Field mapping configuration
- Template library management
- Batch PDF generation from Excel data
"""

import os
import subprocess
import sys
import webbrowser
import tkinter as tk
import ttkbootstrap as ttk
from tkinter import filedialog, messagebox
import tkinter.font as tkfont
from datetime import datetime
import pandas as pd
from pypdf import PdfReader
import copy
import threading
import time
import re
from pathlib import Path
from typing import List, Optional, Dict
from PIL import Image, ImageTk

# Moved to their own modules; imported here so every old name still works
# (pdf_generator.check_for_update, pdf_generator._resolve_data_dir, ...).
# BulkPDFGenerator must keep calling _resolve_data_dir through THIS module's
# global: tests/test_startup_smoke.py and scripts/verify_e2e.py patch it here.
from app_paths import (
    get_resource_path, _resolve_data_dir, _setup_app_logging, app_logger,
    usable_templates_dir, find_moved_file, moved_file_folders,
)
from updates import (
    _get_build_info, _ssl_contexts, check_for_update, _should_check_for_update,
)

# Import our new modules
from models import PDFField, TemplateConfig, TemplateLoadError, AppSettings
from pdf_analyzer import PDFAnalyzer, auto_name_template, PDFPasswordProtected
from visual_preview import VisualPreviewGenerator, default_cache_dir
from preview_renderer import PreviewRenderer
from theme import (
    COLORS, SPACING, font,
    apply_dark_theme, resolve_font_family, setup_treeview_tags,
    bind_treeview_hover, STRIP_FRAME, STRIP_LABEL,
    FONT_SIZE_SMALL, FONT_SIZE_BODY, FONT_SIZE_HEADING, FONT_SIZE_TITLE,
    FONT_SIZE_DISPLAY, SPACE_XS, SPACE_SM, SPACE_MD, SPACE_LG, SPACE_XL, SPACE_XXL,
    FOCUS_RING_WIDTH,
)
from markdown_renderer import load_and_render
import combine_pdf
import data_loading
import diagnostics
import generation
import preflight
import run_summary
import smoke_mode
from generation import (
    _DATE_KEYWORDS, MIN_EXCEL_DATE_SERIAL, MAX_EXCEL_DATE_SERIAL, _guess_data_type,
)
import sample_files
from widgets import (
    ScrollableFrame, StatusStrip, PathEntry, LinkLabel, Tooltip, EmptyNote,
    elide, wrap_to_width, wheel_units, shortcut_table, shortcut_words,
    select_all_sequences,
    install_keyboard,
)
from dialogs import (
    SchoolSetupDialog, TemplateNameDialog, FieldTypeAuditDialog, _field_type_detail,
)

# Common identifier-like field name patterns (normalised: lowercase, underscores→spaces).
# Fields matching these are auto-marked as critical (used for preview columns,
# validation, and output filenames).
IDENTIFIER_PATTERNS = {
    'surname', 'last name', 'family name',
    'first name', 'given name', 'forename',
    'full name', 'name',
    'student number', 'student id',
    'employee number', 'employee id',
    'applicant name', 'id number',
}

# Regex for cryptic auto-generated PDF field names (e.g. Text47, Field_3)
CRYPTIC_FIELD_RE = re.compile(r'^(Text|Field|Box|Untitled)\d+$', re.IGNORECASE)


def _open_in_system(path):
    """Open a folder or file with whatever the computer uses for it."""
    try:
        if sys.platform == 'darwin':
            subprocess.run(['open', path], check=False)
        elif sys.platform == 'win32':
            os.startfile(path)
        else:
            subprocess.run(['xdg-open', path], check=False)
    except Exception:
        pass  # failing to open it is non-critical


def _same_path(a, b) -> bool:
    """True when two path strings name the same file (case/separator tolerant)."""
    if not a or not b:
        return False
    return os.path.normcase(os.path.abspath(a)) == os.path.normcase(os.path.abspath(b))


def _file_stamp(path):
    """When a file was last saved, and its size; None if it cannot be read."""
    try:
        info = os.stat(path)
    except OSError:
        return None
    return info.st_mtime_ns, info.st_size


class BulkPDFGenerator:
    """Main application class with tabbed interface."""

    # Generate-tab run state. Class-level defaults so an app object built
    # without __init__ (the window-less tests) reads the same idle state.
    _generating = False          # True from Generate until the batch has ended
    _cancel_requested = False    # set by Cancel / "Stop and close"; the worker checks it between rows
    _generation_thread = None
    _loading = False             # True while the Load button's worker reads the spreadsheet
    _load_token = 0              # goes up with every read begun or abandoned; a late result is dropped
    _strip_state = ('info', '')  # (kind, text) last shown in the Generate tab's status strip
    _load_counts = None          # (rows, ready, to check) from the last preview
    _validation_notes = 0        # notes under Validation beyond the per-row ones
    _blank_fields_noted = 0      # of those, fields with no column (not a fault)
    _review_offer_tab3 = False   # the "Review field types" line is showing
    _strip_buttons = ()          # (label, command) pairs shown in the strip for a question
    _check_counts = None         # (ready, with a problem, to check) among the rows last checked
    _checked_key = None          # the rows that check covered
    _missing_critical_rows = frozenset()   # spreadsheet rows missing a critical field
    _status_text = None          # what the status bar last said
    _status_tab = None           # ... and the tab that was open when it did
    _load_line = None            # the "Loaded N rows from ..." line of the last load
    _confirming_tab3 = False     # "Generate anyway?" is showing
    _check_error_rows = frozenset()   # spreadsheet rows whose PDF would lose something
    _row_marks = {}              # {spreadsheet row: 'error_row' | 'warning_row'} for the record list
    _all_row_marks = None        # the same, from the last check of every row
    _open_template_path = None   # the file current_template was loaded from or saved to
    _check_failed = False        # the last check of the selected rows could not run
    _recheck_after = None        # id of the pending re-check, while rows are being clicked
    _results_showing = False     # the last batch's result is still on screen
    _stopped_showing = False     # ... and that batch was stopped early
    _other_chosen_shown = False  # the strip says another spreadsheet needs loading
    # What the Analyse and Map tabs' strips last said, by tab: (kind, text).
    # Replaced, never changed in place, so apps do not share it.
    _notices = {}
    # (form, spreadsheet) of the sample while the Home tab's line is about them.
    _home_sample = None
    # What the last batch left beside its PDFs: the summary workbook's path,
    # the combined PDF's path, and whether a combined PDF was asked for but
    # could not be made. None until a batch has run.
    _run_files = {'summary': None, 'combined': None, 'combine_failed': False}
    _preconfigured_fields = frozenset()
    _pattern_kept = ''           # the file name pattern last written to settings.json
    _names_preview_after = None  # id of the pending refresh of the file name preview
    _names_note = ''             # why the last batch did not use the teacher's pattern

    # How long "Stop and close" waits for the PDF being written to finish.
    CLOSE_WAIT_SECONDS = 5

    def __init__(self, root):
        self.root = root
        self._build_info = _get_build_info()   # (commit, date, version) — cached once
        _commit, _date, _version_tag = self._build_info
        self.root.title(f"Bulk PDF Generator {_version_tag}")
        # Clamp to the actual screen — a 1366x768 school laptop cannot show an
        # 800px-tall window plus chrome, and the Generate button ends up below
        # the bottom edge.
        # Windows draws text 1.25x/1.5x larger at 125%/150% display scaling
        # but these sizes are pixels, so scale them by the screen's DPI too.
        screen_w = self.root.winfo_screenwidth()
        screen_h = self.root.winfo_screenheight()
        k = max(1.0, self.root.winfo_fpixels('1i') / 96) if sys.platform == 'win32' else 1.0
        win_w = min(round(1000 * k), screen_w - 40)
        win_h = min(round(800 * k), screen_h - 120)
        self.root.geometry(f"{win_w}x{win_h}")
        self.root.minsize(min(round(900 * k), win_w), min(round(700 * k), win_h))

        # Icon references — must live on self to prevent garbage collection
        self._icon_refs = {}
        self._load_app_icon()

        # Settings — resolve data dir with fallback for network-redirected Documents
        _data_dir = _resolve_data_dir()
        self._data_dir = _data_dir   # the Sample folder lives here

        # Logging first, so a failure in anything below is on record.
        self.logger = _setup_app_logging(_data_dir)
        self.logger.info("BulkPDFGenerator started (build %s)", _version_tag)

        self.settings_file = os.path.join(_data_dir, 'settings.json')
        self.settings = self.load_settings()

        # A templates folder that exists: the saved one, or <data dir>/templates
        # when the saved one is the Documents default or cannot be used today.
        # Never raises. The saved folder stays what is written to settings.json.
        _templates = usable_templates_dir(self.settings.templates_directory, _data_dir)
        if _templates.path != self.settings.templates_directory:
            self.settings.use_templates_directory_for_session(_templates.path)
        if _templates.reason in ('fallback', 'temporary'):
            self.logger.warning(
                "Saved templates folder could not be used; using a %s folder this session",
                _templates.reason)

        # Current state
        self.current_template: Optional[TemplateConfig] = None
        self.analyzed_fields: List[PDFField] = []
        self._analyzed_pdf_path = None
        self._duplicate_headers = []
        self.pdf_template_path = tk.StringVar()
        self.excel_file_path = tk.StringVar()
        self.pdf_fields: List[str] = []

        # Tab 2 (Map Fields) state
        self._tab2_combos: Dict[str, tuple] = {}   # {field_name: (combobox, status_label)}
        self._tab2_mapping_frame = None             # rebuilt on each refresh
        self._tab2_status_label = None              # "X of Y fields mapped" label
        self._tab2_file_label = None                # shows current Excel file path
        self._tab2_auto_btn = None                  # "Auto-Map All" button
        self._tab2_clear_btn = None                 # "Clear All Mappings" button
        self._tab2_banner_frame = None              # the old banner: gone, the strip speaks
        self._tab2_banner_label = None

        # Tab 3 (Generate) state - from original app
        self.df = None
        self.selected_rows = {}
        self.output_dir_path = tk.StringVar()  # Optional custom output directory

        # Set True in on_closing so a running generation worker stops cleanly
        # instead of writing more files / calling root.after() on a destroyed
        # window. Bool read/write is atomic under the GIL — safe cross-thread.
        self._closing = False

        # Register cleanup on close
        self._ask_before_closing()

        self.setup_ui()

        # A settings file that was damaged or could not be opened: one plain
        # line in the status bar. Never a message box at start-up.
        if self._settings_notice:
            self._set_status_bar(self._settings_notice, 'warning')

        # The keyboard starts where a teacher starts: the first-run card if
        # it is showing, otherwise the step that comes next.
        self.root.after(1, self._initial_focus)

        # Non-intrusive once-per-day update check, deferred so the window paints
        # first. Result surfaces as an inline banner (never a modal pop-up).
        self.root.after(2000, self._maybe_auto_check_update)


    @property
    def critical_fields_list(self) -> list:
        """Return field names marked as critical (used for preview, validation, filenames)."""
        return [f.field_name for f in self.analyzed_fields if f.is_critical]

    def _load_app_icon(self):
        """Load icon.png once and derive all sizes from the single PIL Image.

        Pre-scaled ImageTk.PhotoImage objects are stored in self._icon_refs so
        they are never garbage-collected while the app is running:
          'window' → 64×64  used for macOS/Linux title-bar icon
          'header' → 32×32  used in the header bar
          'about'  → 72×72  used in the About tab card
        """
        png_path = get_resource_path('icon.png')
        if not os.path.exists(png_path):
            return

        try:
            _img = Image.open(png_path).convert('RGBA')

            # macOS/Linux title-bar icon (Windows .ico already set in main())
            if sys.platform != 'win32':
                _photo = ImageTk.PhotoImage(_img.resize((64, 64), Image.LANCZOS))
                self.root.iconphoto(True, _photo)
                self._icon_refs['window'] = _photo

            # Pre-scale for UI use
            for size, key in [(32, 'header'), (72, 'about')]:
                _scaled = _img.resize((size, size), Image.LANCZOS)
                self._icon_refs[key] = ImageTk.PhotoImage(_scaled)
        except Exception:
            pass  # Fall back to default tkinter icon / diamond glyph

    def _close_preview_generator(self):
        """Safely close the preview generator if open."""
        # Shut down threaded renderer first (cancels pending work)
        if hasattr(self, '_preview_renderer') and self._preview_renderer:
            self._preview_renderer.shutdown()
        if hasattr(self, 'preview_generator') and self.preview_generator:
            try:
                self.preview_generator.__exit__(None, None, None)
            except Exception:
                pass
            self.preview_generator = None

    def _ask_before_closing(self):
        """Send every way of closing the app through on_closing."""
        self.root.protocol("WM_DELETE_WINDOW", self.on_closing)
        if sys.platform == 'darwin':
            # Command+Q, the app menu's Quit and Quit in the Dock do not
            # close the window: left alone, Tk exits at once, mid-batch.
            self.root.createcommand('::tk::mac::Quit', self.on_closing)

    def on_closing(self, confirmed=False):
        """Clean up resources before closing.

        While a batch runs the teacher is asked first, in a strip at the top
        of the window. Never a message box: on macOS one can open behind the
        window and freeze the app.
        """
        if self._generating and not confirmed:
            self._show_close_confirm()
            return
        # Signal the generation worker (if any) to stop before we tear down
        # the window, so it doesn't write more PDFs or touch a destroyed root.
        self._closing = True
        self._keep_filename_pattern()
        self._close_preview_generator()
        self.root.destroy()

    def _show_close_confirm(self):
        """Show "PDFs are still being created. Stop and close?" above the tabs."""
        self._close_confirm_label.config(
            text="PDFs are still being created. Stop and close?")
        self._close_stop_btn.config(state=tk.NORMAL)
        self._close_keep_btn.config(state=tk.NORMAL)
        self._close_confirm.pack(fill=tk.X, before=self._content_frame)
        self._close_keep_btn.focus_set()

    def _hide_close_confirm(self):
        if hasattr(self, '_close_confirm'):
            self._close_confirm.pack_forget()

    def keep_going(self):
        """"Keep going": the batch carries on and the window stays open."""
        self._hide_close_confirm()

    def stop_and_close(self):
        """"Stop and close": let the PDF being written finish, then close.

        The worker checks the flag between rows, so the file in hand is
        completed (or cleaned up) rather than cut off. The wait is polled
        with root.after so the window never freezes, and is bounded.
        """
        self._cancel_requested = True
        if hasattr(self, '_close_confirm'):
            self._close_confirm_label.config(
                text="Finishing the PDF being written, then closing...")
            self._close_stop_btn.config(state=tk.DISABLED)
            self._close_keep_btn.config(state=tk.DISABLED)
        self._close_when_worker_done(time.monotonic() + self.CLOSE_WAIT_SECONDS)

    def _close_when_worker_done(self, deadline):
        thread = self._generation_thread
        still_writing = thread is not None and thread.is_alive()
        if still_writing and time.monotonic() < deadline:
            self.root.after(100, self._close_when_worker_done, deadline)
            return
        self.on_closing(confirmed=True)

    def _post_to_ui(self, callback, *args):
        """Hand a callback from the generation worker to the main thread.

        Nothing is posted once the window is closing, and a window that has
        already gone must not raise inside the worker.
        """
        if self._closing:
            return
        try:
            self.root.after(0, callback, *args)
        except (RuntimeError, tk.TclError):
            pass

    def load_settings(self) -> AppSettings:
        """Load app settings or create defaults. Never raises.

        A damaged file keeps its valid values and is copied to settings.json.bad
        first; a file that cannot be opened right now gives defaults that refuse
        to save, so the real file is not replaced (see AppSettings.load).
        """
        outcome = AppSettings.load(self.settings_file)
        self.settings_load_status = outcome.status   # 'ok' | 'missing' | 'repaired' | 'unreadable'
        self._settings_notice = self._settings_notice_for(outcome)
        if outcome.status in ('repaired', 'unreadable'):
            # outcome.detail holds key names only; never log bad_copy (a path).
            self.logger.warning("Settings %s: %s", outcome.status, outcome.detail)
        if outcome.status in ('missing', 'repaired') and outcome.may_save:
            # First run, or write the repaired values back (the original is in .bad).
            try:
                outcome.settings.save_to_file(self.settings_file)
            except OSError:
                pass  # read-only data folder: carry on with what is in memory
        return outcome.settings

    @staticmethod
    def _settings_notice_for(outcome) -> str:
        """The line shown in the status bar after start-up, or '' for none."""
        if outcome.status == 'unreadable':
            return ("Your settings could not be read just now, so defaults are in "
                    "use and nothing will be saved this session.")
        if outcome.status == 'repaired' and outcome.bad_copy:
            return (f"Your settings file was damaged. A copy was kept as "
                    f"{os.path.basename(outcome.bad_copy)} and the readable settings "
                    f"were restored.")
        if outcome.status == 'repaired':
            return ("Your settings file was damaged and a copy could not be kept, "
                    "so nothing will be saved this session.")
        return ''

    def _callback_failed(self, _error_name=None):
        """A button press or timer raised: one plain line, never a message box.

        Called by the Tk error handler set in main(), after it has written
        the error's type and code location to app.log.
        """
        self._set_status_bar("Something went wrong. The details are in app.log.", 'error')

    def prompt_school_setup(self):
        """Show school setup dialog (first launch only)."""
        dialog = SchoolSetupDialog(
            self.root,
            current_name=self.settings.school_name,
            current_year=self.settings.school_year,
        )
        self.root.wait_window(dialog)

        if dialog.result_name:
            self.settings.school_name = dialog.result_name
            self.settings.school_year = dialog.result_year
            try:
                saved = self.settings.save_to_file(self.settings_file)
            except OSError:
                saved = False
            if saved:
                self.update_status(
                    f"School set: {dialog.result_name} ({dialog.result_year})", 'success'
                )
            else:
                self.update_status(
                    "School set for this session only (settings could not be saved)", 'warning'
                )
            self._schedule_names_preview_tab3()
            # Update header if it's showing
            if hasattr(self, 'header_school'):
                self.header_school.config(
                    text=f"{self.settings.school_name}  |  {self.settings.school_year}"
                )



    def setup_ui(self):
        """Create the main UI with tabbed interface."""
        C = COLORS

        # Main container
        main_frame = ttk.Frame(self.root, padding="0")
        main_frame.pack(fill=tk.BOTH, expand=True)

        # ── Header Bar ──
        # Height follows the text: a fixed 80px cut off the subtitle at
        # Windows 125%/150% scaling and under Tk 9 on macOS.
        header = tk.Frame(main_frame, bg=C['bg_surface'])
        header.pack(fill=tk.X)

        title_area = tk.Frame(header, bg=C['bg_surface'])
        title_area.pack(side=tk.LEFT, padx=24, pady=12)

        # Title row with app icon
        title_row = tk.Frame(title_area, bg=C['bg_surface'])
        title_row.pack(anchor=tk.W)
        if 'header' in self._icon_refs:
            tk.Label(title_row,
                image=self._icon_refs['header'],
                bg=C['bg_surface'],
            ).pack(side=tk.LEFT, padx=(0, 8))
        else:
            tk.Label(title_row,
                text="\u25c6",
                font=font(16),
                fg=C['accent'],
                bg=C['bg_surface'],
            ).pack(side=tk.LEFT, padx=(0, 8))
        tk.Label(title_row,
            text="Bulk PDF Generator",
            font=font(22, 'bold'),
            fg=C['text_primary'],
            bg=C['bg_surface'],
        ).pack(side=tk.LEFT)

        tk.Label(title_area,
            text="Fills in a PDF form for every row of your spreadsheet",
            font=font(10),
            fg=C['text_secondary'],
            bg=C['bg_surface'],
        ).pack(anchor=tk.W, padx=(32, 0))

        # Fills the space beside the title so a long template name wraps
        # instead of being cut off (150% scaling, 1000px window).
        info_area = tk.Frame(header, bg=C['bg_surface'])
        info_area.pack(side=tk.RIGHT, padx=24, pady=12, fill=tk.X, expand=True)

        # School name (clickable to edit)
        if self.settings.school_configured:
            school_text = f"{self.settings.school_name}  |  {self.settings.school_year}"
        else:
            school_text = "Add your school"
        # A link the keyboard can reach: Tab to it, then Return or Space.
        self.header_school = LinkLabel(info_area, school_text, self.prompt_school_setup,
                                       bg=C['bg_surface'])
        self.header_school.pack(anchor=tk.E)

        self.header_status = tk.Label(info_area,
            text="No form analysed yet",
            font=font(10),
            fg=C['text_secondary'],
            bg=C['bg_surface'],
            width=1,
            anchor=tk.E,
            justify=tk.RIGHT,
        )
        self.header_status.pack(fill=tk.X)
        self.header_status.bind('<Configure>', lambda e: e.widget.configure(wraplength=e.width)
                                if str(e.widget.cget('wraplength')) != str(e.width) else None)

        # Accent stripe divider
        tk.Frame(main_frame, bg=C['accent'], height=3).pack(fill=tk.X)

        # ── Update banner (hidden until a startup check finds a newer version) ──
        # Inline and non-modal by design: on macOS a messagebox can open behind
        # the main window and silently freeze the app, so update news is shown
        # here, never via a pop-up. Revealed by _show_startup_update_result.
        self._update_banner = tk.Frame(main_frame, bg=C['bg_surface'])
        self._update_banner_lbl = tk.Label(
            self._update_banner, text="", font=font(10, 'bold'),
            fg=C['accent'], bg=C['bg_surface'],
        )
        self._update_banner_lbl.pack(side=tk.LEFT, padx=(16, 8), pady=8)
        ttk.Button(
            self._update_banner, text="Download", bootstyle='success',
            width=12, command=self._open_update_url,
        ).pack(side=tk.LEFT, padx=4, pady=8)
        self._update_dismiss = LinkLabel(
            self._update_banner, "Not now", self._update_banner.pack_forget,
            bg=C['bg_surface'])
        self._update_dismiss.pack(side=tk.RIGHT, padx=SPACE_MD)

        # ── Close-while-generating strip (hidden until the window is closed
        # mid-batch). Above the tabs so it shows whichever tab is open. ──
        self._close_confirm = ttk.Frame(main_frame, style=STRIP_FRAME['warning'])
        self._close_confirm_label = ttk.Label(
            self._close_confirm, text="", style=STRIP_LABEL['warning'])
        self._close_confirm_label.pack(side=tk.LEFT, padx=(8, 8), pady=4)
        self._close_keep_btn = ttk.Button(
            self._close_confirm, text="Keep going", bootstyle='outline-primary',
            command=self.keep_going)
        self._close_keep_btn.pack(side=tk.RIGHT, padx=(4, 16), pady=8)
        self._close_stop_btn = ttk.Button(
            self._close_confirm, text="Stop and close", bootstyle='outline-danger',
            command=self.stop_and_close)
        self._close_stop_btn.pack(side=tk.RIGHT, padx=4, pady=8)

        # ── Status Bar ──
        # Packed before the content, so when the window is short it is the
        # scrolling content that gives way and never this line. Its height
        # follows the text: a fixed 32px clipped it at 150% text size.
        status_frame = tk.Frame(main_frame, bg=C['bg_surface'])
        status_frame.pack(fill=tk.X, side=tk.BOTTOM)
        tk.Frame(main_frame, bg=C['border_subtle'], height=1).pack(fill=tk.X, side=tk.BOTTOM)

        self.status_template = tk.Label(status_frame,
            text="",
            font=font(FONT_SIZE_SMALL),
            fg=C['text_tertiary'],
            bg=C['bg_surface'],
            anchor=tk.E,
        )
        self.status_template.pack(side=tk.RIGHT, padx=SPACE_MD, pady=SPACE_SM)

        # Takes the room that is left and shortens with "..." if it must:
        # the whole sentence is also in the strip of the tab it belongs to.
        self.status_label = tk.Label(status_frame,
            text="Ready",
            font=font(FONT_SIZE_SMALL),
            fg=C['text_secondary'],
            bg=C['bg_surface'],
            anchor=tk.W,
            width=1,
        )
        self.status_label.pack(side=tk.LEFT, padx=SPACE_MD, pady=SPACE_SM, fill=tk.X, expand=True)

        # ── Content area ──
        content_frame = ttk.Frame(main_frame, padding=str(SPACING['page_padding']))
        content_frame.pack(fill=tk.BOTH, expand=True)
        self._content_frame = content_frame  # banner packs above this when shown

        # Notebook (tabs)
        self.notebook = ttk.Notebook(content_frame)
        self.notebook.pack(fill=tk.BOTH, expand=True)

        # Tab 0 uses a plain frame (Text widget has its own scrollbar)
        self.tab0_frame = ttk.Frame(self.notebook)
        self.notebook.add(self.tab0_frame, text="  Home  ")

        # Tabs 1-3 use ScrollableFrame, each in a page with an action bar
        # pinned to the bottom, so the status strip and Save Template /
        # Generate are always on screen instead of 400px+ down a scrolling page.
        self.tab1_page, self.tab1_container, self.tab1_actions = self._make_page_with_action_bar()
        self.tab2_page, self.tab2_container, self.tab2_actions = self._make_page_with_action_bar()
        self.tab3_page, self.tab3_container, self.tab3_actions = self._make_page_with_action_bar()

        self.notebook.add(self.tab1_page, text="  1  Analyse Form  ")
        self.notebook.add(self.tab2_page, text="  2  Map Fields  ")
        self.notebook.add(self.tab3_page, text="  3  Generate PDFs  ")

        # About tab scrolls too: on a 1366x768 laptop its card is taller
        # than the window and the contact details fell off the bottom.
        self.tab_about_container = ScrollableFrame(self.notebook)
        self.notebook.add(self.tab_about_container, text="  About  ")
        self.tab_about_frame = self.tab_about_container.scrollable_frame

        # Shorthand for actual UI frames
        self.tab1 = self.tab1_container.scrollable_frame
        self.tab2 = self.tab2_container.scrollable_frame
        # The Map tab is one list: it takes the whole height of the tab.
        self.tab2_container.fill_height()
        self.tab3 = self.tab3_container.scrollable_frame

        # Setup each tab
        self.setup_tab0_home()
        self.setup_tab1_analyze()
        self.setup_tab2_mapping()
        self.setup_tab3_generate()
        self.setup_tab_about()

        # Tab 2 starts disabled; enabled once a PDF template is analyzed
        self.notebook.tab(2, state='disabled')

        self._install_keyboard()

    # ========== KEYBOARD ==========

    def _install_keyboard(self):
        """Wire the app-wide keyboard behaviour (widgets.install_keyboard) and
        the shortcuts in widgets.shortcut_table to their shortcut_* methods."""
        install_keyboard(self.root)
        for shortcut in shortcut_table():
            handler = getattr(self, f'shortcut_{shortcut.action}')
            for sequence in shortcut.sequences:
                try:
                    self.root.bind_all(sequence, lambda e, h=handler: self._run_shortcut(h))
                except tk.TclError:
                    pass   # a key name this Tk does not know
        self.root.bind('<Escape>', self._escape_pressed, add='+')
        # A click on a tab selects it; the focus ring is for the keyboard, so
        # after a click the focus moves on to the page that was opened.
        self.notebook.bind('<ButtonRelease-1>', self._tab_clicked, add='+')
        self.notebook.bind('<<NotebookTabChanged>>', self._tab_changed, add='+')
        try:
            ttk.Notebook.enable_traversal(self.notebook)   # Ctrl+Tab between tabs
        except tk.TclError:
            pass

    def _escape_pressed(self, _event=None):
        """Escape answers an inline question with the choice that changes nothing.

        "Keep going" for the close question, "Go back and fix the rows" for
        "Generate anyway?".
        A dialog has its own Escape; this is only the main window's.
        """
        confirm = getattr(self, '_close_confirm', None)
        if confirm is not None and confirm.winfo_ismapped():
            if str(self._close_keep_btn.cget('state')) != tk.DISABLED:
                self.keep_going()
            return 'break'
        for name in ('status_strip_tab3', 'status_strip_analyse', 'status_strip_map',
                     'status_strip_home'):
            strip = getattr(self, name, None)
            if strip is not None and strip.winfo_ismapped() and strip.dismiss():
                return 'break'
        return None

    def _tab_changed(self, _event=None):
        """A message about another tab's action does not follow the teacher.

        Work still running keeps its line.
        """
        if self._generating or self._loading:
            return
        if self._status_tab not in (None, self.notebook.select()):
            self.update_status('Ready')

    def _tab_clicked(self, _event=None):
        try:
            page = self.notebook.nametowidget(self.notebook.select())
            if self.root.focus_get() is self.notebook:
                page.focus_set()
        except (tk.TclError, KeyError):
            pass

    def _run_shortcut(self, handler):
        """Run a shortcut unless a dialog is open: its window has the keyboard."""
        try:
            if self.root.grab_current() is not None:
                return None
        except (tk.TclError, KeyError):
            return None
        handler()
        return 'break'

    def shortcut_open_form(self):
        """Ctrl/Cmd+O: choose the PDF form, from whichever tab is open."""
        if self.notebook.select() == str(self.tab1_page):
            self.select_pdf_tab1()
        else:
            self.select_pdf_tab3()

    def shortcut_load_data(self):
        """Ctrl/Cmd+L: load the spreadsheet on the Generate tab.

        With no spreadsheet chosen yet, the file chooser opens first.
        """
        if self._generating or self._loading:
            return
        if not self.excel_file_path.get().strip():
            self.select_excel_tab3()
            if not self.excel_file_path.get().strip():
                return   # the chooser was cancelled
        self.notebook.select(self.tab3_page)
        self.load_pressed_tab3()

    def shortcut_generate(self):
        """Ctrl/Cmd+G or Ctrl/Cmd+Return: the Generate button, wherever you are."""
        self.notebook.select(self.tab3_page)
        if self._generating or self._loading:
            return
        if self.df is None:
            self._set_strip_tab3(
                'warning', "There is nothing to create yet. Choose your PDF form and "
                           "spreadsheet, then press Load & Preview Data.")
            self.load_btn_tab3.focus_set()
            return
        self.generate_btn_tab3.focus_set()
        self.start_generation_tab3()

    # ========== UI HELPERS ==========

    def _make_page_with_action_bar(self):
        """A notebook page: scrollable body on top, fixed action bar below."""
        page = tk.Frame(self.notebook, bg=COLORS['bg_base'])
        bar = tk.Frame(page, bg=COLORS['bg_base'],
                       padx=SPACING['page_padding'], pady=8)
        bar.pack(side=tk.BOTTOM, fill=tk.X)
        ttk.Separator(page, orient='horizontal').pack(side=tk.BOTTOM, fill=tk.X)
        body = ScrollableFrame(page)
        body.pack(side=tk.TOP, fill=tk.BOTH, expand=True)
        return page, body, bar

    def create_section(self, parent, title, subtitle=None, expand=False):
        """Create a card-style section with title label and bordered content area.

        Returns the inner content frame to pack widgets into.
        """
        C = COLORS

        # Section wrapper
        wrapper = ttk.Frame(parent)
        fill_mode = tk.BOTH if expand else tk.X
        wrapper.pack(fill=fill_mode, expand=expand, pady=(0, SPACING['section_gap']))

        # Title label
        tk.Label(wrapper,
            text=title,
            font=font(13, 'bold'),
            fg=C['text_primary'],
            bg=C['bg_base'],
            anchor=tk.W,
        ).pack(anchor=tk.W, pady=(0, 8))

        # Optional subtitle
        if subtitle:
            # width=1 and fill: a long line wraps and never widens the page.
            wrap_to_width(tk.Label(wrapper,
                text=subtitle,
                font=font(10),
                fg=C['text_secondary'],
                bg=C['bg_base'],
                anchor=tk.W,
                justify=tk.LEFT,
                width=1,
            )).pack(fill=tk.X, pady=(0, 8))

        # Border frame (simulates 1px border via bg color + padding)
        border_frame = tk.Frame(wrapper, bg=C['border_subtle'], padx=1, pady=1)
        border_frame.pack(fill=fill_mode, expand=expand)

        # Inner content frame
        inner = tk.Frame(border_frame, bg=C['bg_surface'],
                         padx=SPACING['inner_padding'], pady=SPACING['inner_padding'])
        inner.pack(fill=fill_mode, expand=expand)

        return inner

    # ========== TAB 0: HOME ==========

    def setup_tab0_home(self):
        """The Home tab: three numbered steps, a sample to try, and the help.

        Everything here drives the same variables and methods as the tabs, so
        a teacher who never leaves Home and one who uses the tabs end up in
        the same place. "How it works" swaps this view for the help text
        inside the same tab: a sixth tab does not fit at 150% text size.
        """
        C = COLORS
        self.home_view = ScrollableFrame(self.tab0_frame)
        self.home_view.pack(fill=tk.BOTH, expand=True)
        self.help_view = None            # built the first time it is opened
        self._home_note = ('info', '')   # what the line under the sample button says
        self._home_last = {}             # what last time's files offer: kind -> (path, found)

        page = tk.Frame(self.home_view.scrollable_frame, bg=C['bg_base'],
                        padx=SPACE_XL, pady=SPACE_MD)
        page.pack(fill=tk.BOTH, expand=True)

        # The app's name and its one-sentence purpose are in the header above
        # every tab; this line says what to do here.
        wrap_to_width(tk.Label(
            page, text="Three steps to a filled-in PDF for every student",
            font=font(FONT_SIZE_TITLE, 'bold'), fg=C['text_primary'],
            bg=C['bg_base'], anchor=tk.W, justify=tk.LEFT,
            width=1)).pack(fill=tk.X, pady=(0, SPACE_XS))   # width=1: wrap, never widen the page

        # First run only: the school's name, asked here and not in a window.
        self.home_school_card = None
        self._home_school_slot = tk.Frame(page, bg=C['bg_base'])
        self._home_school_slot.pack(fill=tk.X)
        if not self.settings.school_prompt_shown and not self.settings.school_configured:
            self._build_school_card(self._home_school_slot)

        self.home_steps = {}
        self._home_step(page, 'form', 1, "Choose your PDF form",
                        "It must be a PDF with boxes you can type into.",
                        "Browse...", self.home_choose_form)
        self._home_step(page, 'data', 2, "Choose your spreadsheet",
                        "An Excel or CSV file: one row for each student, a heading "
                        "on each column.",
                        "Browse...", self.home_choose_data)
        self._home_step(page, 'go', 3, "Check and create the PDFs",
                        "Every row is checked first, and nothing is made until you say so.",
                        "Check and create the PDFs", self.home_continue)

        # ── Sample, help and keyboard shortcuts ──
        sample_row = tk.Frame(page, bg=C['bg_base'])
        sample_row.pack(fill=tk.X, pady=(SPACE_XS, 0))
        self.home_sample_btn = ttk.Button(
            sample_row, text="Try it with a sample form", bootstyle='outline-primary',
            command=self.home_try_sample)
        self.home_sample_btn.pack(side=tk.LEFT)
        self.home_help_link = LinkLabel(sample_row, "How it works", self.show_help,
                                        bg=C['bg_base'], size=FONT_SIZE_BODY)
        self.home_help_link.pack(side=tk.RIGHT)
        self.home_sample_label = wrap_to_width(tk.Label(
            sample_row, text="Makes a practice form and five invented students.",
            font=font(FONT_SIZE_SMALL), fg=C['text_secondary'], bg=C['bg_base'],
            anchor=tk.W, justify=tk.LEFT, width=1))
        self.home_sample_label.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=SPACE_MD)

        self.status_strip_home = StatusStrip(page)   # packed when there is something to say

        self.home_shortcuts_label = wrap_to_width(tk.Label(
            page, text=shortcut_words(), font=font(FONT_SIZE_SMALL),
            fg=C['text_secondary'], bg=C['bg_base'], anchor=tk.W, justify=tk.LEFT,
            width=1))
        self.home_shortcuts_label.pack(fill=tk.X, pady=(SPACE_SM, 0))

        self._read_last_time()
        for var in (self.pdf_template_path, self.excel_file_path, self.output_dir_path):
            var.trace_add('write', lambda *_: self._refresh_home())
        self._refresh_home()

    def _home_step(self, parent, key, number, heading, help_text, button_text, command):
        """One numbered step card: heading, a line of help, its state, a button."""
        C = COLORS
        edge = tk.Frame(parent, bg=C['border_subtle'], padx=1, pady=1)
        edge.pack(fill=tk.X, pady=(0, SPACE_SM))
        card = tk.Frame(edge, bg=C['bg_surface'], padx=SPACE_LG, pady=SPACE_SM)
        card.pack(fill=tk.X)
        tk.Label(card, text=str(number), font=font(FONT_SIZE_DISPLAY, 'bold'),
                 fg=C['accent'], bg=C['bg_surface']).pack(side=tk.LEFT, padx=(0, SPACE_LG))
        button = ttk.Button(card, text=button_text, bootstyle='outline-primary',
                            command=command)
        button.pack(side=tk.RIGHT, padx=(SPACE_LG, 0))
        words = tk.Frame(card, bg=C['bg_surface'])
        words.pack(side=tk.LEFT, fill=tk.X, expand=True)
        tk.Label(words, text=heading, font=font(FONT_SIZE_HEADING, 'bold'),
                 fg=C['text_primary'], bg=C['bg_surface'], anchor=tk.W).pack(fill=tk.X)
        # One line: the step's state in bold, then its help while it is still to do.
        line = tk.Frame(words, bg=C['bg_surface'])
        line.pack(fill=tk.X)
        state = tk.Label(line, text="", font=font(FONT_SIZE_SMALL, 'bold'),
                         fg=C['text_primary'], bg=C['bg_surface'], anchor=tk.W)
        state.pack(side=tk.LEFT)
        help_label = wrap_to_width(tk.Label(
            line, text=help_text, font=font(FONT_SIZE_SMALL), fg=C['text_secondary'],
            bg=C['bg_surface'], anchor=tk.W, justify=tk.LEFT, width=1))
        help_label.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(SPACE_XS, 0))
        # "Use last time's form: <name>", or a line saying it was not found.
        last_link = LinkLabel(words, "", lambda k=key: self.home_use_last(k),
                              bg=C['bg_surface'], anchor=tk.W)
        last_note = wrap_to_width(tk.Label(
            words, text="", font=font(FONT_SIZE_SMALL), fg=C['text_secondary'],
            bg=C['bg_surface'], anchor=tk.W, justify=tk.LEFT, width=1))
        self.home_steps[key] = {'button': button, 'state': state,
                                'help': help_label, 'help_text': help_text,
                                'last_link': last_link, 'last_note': last_note}

    # ── First-run school card ──

    def _build_school_card(self, parent):
        """School name and year, asked inline on first run. Never a window."""
        C = COLORS
        edge = tk.Frame(parent, bg=C['border_subtle'], padx=1, pady=1)
        edge.pack(fill=tk.X, pady=(0, SPACE_SM))
        card = tk.Frame(edge, bg=C['info_bg'], padx=SPACE_LG, pady=SPACE_XS)
        card.pack(fill=tk.X)
        self.home_school_card = edge
        if hasattr(self, 'header_school'):
            self.header_school.pack_forget()   # the card is asking for the same thing

        self.home_school_problem = tk.Label(
            card, text="Your school (optional). Used in the names of the PDF files.",
            font=font(FONT_SIZE_SMALL, 'bold'), fg=C['text_primary'], bg=C['info_bg'],
            anchor=tk.W, justify=tk.LEFT, width=1)
        wrap_to_width(self.home_school_problem).pack(fill=tk.X, pady=(0, SPACE_XS))

        row = tk.Frame(card, bg=C['info_bg'])
        row.pack(fill=tk.X)
        self.home_school_name = tk.StringVar(value=self.settings.school_name)
        self.home_school_year = tk.StringVar(
            value=self.settings.school_year or str(datetime.now().year))
        tk.Label(row, text="School name", font=font(FONT_SIZE_SMALL),
                 fg=C['text_primary'], bg=C['info_bg']).pack(side=tk.LEFT)
        self.home_school_name_entry = ttk.Entry(
            row, textvariable=self.home_school_name, width=12)
        self.home_school_name_entry.pack(side=tk.LEFT, padx=(SPACE_SM, SPACE_LG),
                                         fill=tk.X, expand=True)
        tk.Label(row, text="Year", font=font(FONT_SIZE_SMALL),
                 fg=C['text_primary'], bg=C['info_bg']).pack(side=tk.LEFT)
        self.home_school_year_entry = ttk.Entry(
            row, textvariable=self.home_school_year, width=6)
        self.home_school_year_entry.pack(side=tk.LEFT, padx=(SPACE_SM, SPACE_LG))
        self.home_school_later_btn = ttk.Button(
            row, text="Not now", bootstyle='outline-primary', command=self.school_card_later)
        self.home_school_later_btn.pack(side=tk.LEFT, padx=(0, SPACE_SM))
        self.home_school_save_btn = ttk.Button(
            row, text="Save", bootstyle='outline-primary', command=self.school_card_save)
        self.home_school_save_btn.pack(side=tk.LEFT)
        for entry in (self.home_school_name_entry, self.home_school_year_entry):
            entry.bind('<Return>', lambda e: self.school_card_save() or 'break')
            entry.bind('<KP_Enter>', lambda e: self.school_card_save() or 'break')
            entry.bind('<Escape>', lambda e: self.school_card_later() or 'break')
        for button in (self.home_school_later_btn, self.home_school_save_btn):
            button.bind('<Escape>', lambda e: self.school_card_later() or 'break')

    def _school_card_done(self):
        """The card has been answered: never show it again, and put it away."""
        self.settings.school_prompt_shown = True
        saved = self._save_settings_quietly()
        if self.home_school_card is not None:
            self.home_school_card.destroy()
            self.home_school_card = None
            self._home_school_slot.configure(height=1)   # an empty frame keeps its old height
            if hasattr(self, 'header_status'):   # the header has been built
                self.header_school.pack(anchor=tk.E, before=self.header_status)
        return saved

    def school_card_save(self):
        """Save on the first-run card."""
        name = self.home_school_name.get().strip()
        year = self.home_school_year.get().strip()
        if not name:
            # Say what to fix in the card's own line, in the error colour.
            self.home_school_problem.config(
                text="Enter your school's name, then press Save. Or press Not now.",
                fg=COLORS['error'])
            self.home_school_name_entry.focus_set()
            return
        self.settings.school_name = name
        self.settings.school_year = year or str(datetime.now().year)
        saved = self._school_card_done()
        self._schedule_names_preview_tab3()
        self.header_school.config(
            text=f"{self.settings.school_name}  |  {self.settings.school_year}")
        if saved:
            self.update_status(
                f"School set: {self.settings.school_name} ({self.settings.school_year})",
                'success')
        else:
            self.update_status(
                "School set for this session only (settings could not be saved)", 'warning')
        self._focus_home()

    def school_card_later(self):
        """Not now on the first-run card: the safe choice, also on Escape."""
        self._school_card_done()
        self.update_status("You can add your school at any time from the top right corner.")
        self._focus_home()

    def _initial_focus(self):
        """Where the keyboard is when the window opens."""
        try:
            if getattr(self, 'home_school_card', None) is not None:
                self.home_school_name_entry.focus_set()
            elif getattr(self, 'home_steps', None):
                self._focus_home()
        except tk.TclError:
            pass   # the window has already gone

    def _focus_home(self):
        """Put the keyboard on the step that comes next."""
        for key in ('form', 'data', 'go'):
            button = self.home_steps[key]['button']
            if str(button.cget('style')).startswith('primary') or key == 'go':
                button.focus_set()
                return

    def _save_settings_quietly(self) -> bool:
        """Write settings.json if this session may. Never raises, never asks."""
        if self.settings.save_blocked:
            return False
        try:
            return bool(self.settings.save_to_file(self.settings_file))
        except OSError:
            return False

    # ── Last time's files ──

    _LAST_FIELDS = {'form': 'last_pdf_path', 'data': 'last_data_path', 'go': 'last_output_dir'}
    _LAST_WORDS = {'form': 'form', 'data': 'spreadsheet', 'go': 'output folder'}

    def _read_last_time(self):
        """Note which of last time's files are still there. Nothing is filled in:
        a file that has gone is said to be not found, in words."""
        for key, field in self._LAST_FIELDS.items():
            path = getattr(self.settings, field, '') or ''
            if not path:
                continue
            exists = os.path.isdir(path) if key == 'go' else os.path.isfile(path)
            self._home_last[key] = (path, exists)

    def _remember_paths(self, output_dir=None):
        """Keep the form, spreadsheet and output folder for next time.

        Paths only, in settings.json; nothing is written when this session
        may not save, and nothing here is logged.
        """
        settings = getattr(self, 'settings', None)
        if settings is None or not getattr(self, 'settings_file', None):
            return   # no settings (tests)
        changed = False
        for field, value in (('last_pdf_path', self.pdf_template_path.get()),
                             ('last_data_path', self.excel_file_path.get()),
                             ('last_output_dir', output_dir)):
            if value and getattr(self.settings, field, '') != value:
                setattr(self.settings, field, value)
                changed = True
        if changed:
            self._save_settings_quietly()

    def home_use_last(self, key):
        """The "Use last time's ..." link on a step."""
        path, found = self._home_last.get(key, ('', False))
        if not found:
            return
        still_there = os.path.isdir(path) if key == 'go' else os.path.isfile(path)
        if not still_there:
            self._home_last[key] = (path, False)
            self._refresh_home()
            return
        {'form': self.pdf_template_path, 'data': self.excel_file_path,
         'go': self.output_dir_path}[key].set(path)
        self._focus_home()

    # ── Home actions ──

    def home_choose_form(self):
        """Step 1: the same file chooser as the Generate tab's Browse."""
        self.select_pdf_tab3()
        self._focus_home()

    def home_choose_data(self):
        """Step 2."""
        self.select_excel_tab3()
        self._focus_home()

    def _home_ready(self):
        return bool(self.pdf_template_path.get().strip()), bool(self.excel_file_path.get().strip())

    def home_continue(self):
        """Step 3: open the Generate tab with both files filled in and loaded."""
        has_form, has_data = self._home_ready()
        if not (has_form and has_data):
            return
        self.notebook.select(self.tab3_page)
        pdf_path, data_path = self.pdf_template_path.get(), self.excel_file_path.get()
        # The stamp: a spreadsheet corrected in Excel since must be read again.
        key = (pdf_path, data_path, _file_stamp(data_path))
        if self.df is not None and getattr(self, '_loaded_key', None) == key:
            self.generate_btn_tab3.focus_set()   # already loaded (the sample): nothing to read
            return
        self.load_btn_tab3.focus_set()
        self.load_pressed_tab3()

    def home_try_sample(self):
        """Make the practice form and its invented students, and load them.

        Main thread: sample_files draws the PDF with PyMuPDF.
        """
        if self._generating or self._loading:
            self._say_home('warning', "The app is busy. Try the sample when it has finished.")
            return
        try:
            pdf_path, data_path = sample_files.create_sample(
                os.path.join(self._data_dir, 'Sample'))
        except Exception as e:
            crash_summary = diagnostics.safe_summary(e)
            self.logger.error("Sample files not created: %s", crash_summary)
            self._say_home('error', "The sample files could not be made. Check that your "
                                    "Documents folder can be written to, then try again.")
            return
        self.pdf_template_path.set(pdf_path)
        self.excel_file_path.set(data_path)
        self.load_data_tab3()
        if self.df is None or (getattr(self, '_loaded_key', None) or ())[:2] != (pdf_path, data_path):
            self._say_home('warning', "The sample files were made but could not be loaded. "
                                      "The Generate PDFs tab says why.")
            return
        self._say_home(
            'info', f"The sample form and its {len(self.df)} students are loaded. They are "
                    "invented, not real people. Press Check and create the PDFs to carry on.")
        self._home_sample = (pdf_path, data_path)
        self.home_steps['go']['button'].focus_set()

    def _say_home(self, kind, text):
        """One line under the sample button."""
        self._home_sample = None
        self._home_note = (kind, text)
        self._notices = dict(self._notices, home=(kind, text))
        strip = self.status_strip_home
        strip.show(kind, text)
        if not strip.winfo_manager():
            strip.pack(fill=tk.X, pady=(SPACE_SM, 0), before=self.home_shortcuts_label)

    def _drop_sample_note(self):
        """Take "the students are invented" away once other files are chosen."""
        chosen = (self.pdf_template_path.get(), self.excel_file_path.get())
        if not self._home_sample or chosen == self._home_sample:
            return
        self._home_sample = None
        self._home_note = ('info', '')
        self._notices = {k: v for k, v in self._notices.items() if k != 'home'}
        self.status_strip_home.pack_forget()

    def _refresh_home(self):
        """Bring the step cards up to date with the chosen files."""
        if not getattr(self, 'home_steps', None):
            return
        self._drop_sample_note()
        has_form, has_data = self._home_ready()
        chosen = {'form': self.pdf_template_path.get().strip(),
                  'data': self.excel_file_path.get().strip()}
        for key in ('form', 'data'):
            name = os.path.basename(chosen[key])
            parts = self.home_steps[key]
            parts['state'].config(
                text=f"Chosen: {elide(name, 48)}" if name else "Not chosen yet.")
            parts['help'].config(text="" if name else parts['help_text'])
        # The state is a few bold words; the reason beside it can wrap.
        parts = self.home_steps['go']
        if has_form and has_data:
            state, reason = "Ready.", parts['help_text']
        elif has_form:
            state, reason = "Not ready yet.", "Choose your spreadsheet first."
        elif has_data:
            state, reason = "Not ready yet.", "Choose your PDF form first."
        else:
            state, reason = ("Not ready yet.",
                             "Choose your PDF form and your spreadsheet first.")
        parts['state'].config(text=state)
        parts['help'].config(text=reason)

        # One filled button at any moment: the step that comes next.
        next_key = 'go' if has_form and has_data else ('data' if has_form else 'form')
        for key, parts in self.home_steps.items():
            parts['button'].configure(
                bootstyle='primary' if key == next_key else 'outline-primary')
        self.home_steps['go']['button'].configure(
            state=tk.NORMAL if has_form and has_data else tk.DISABLED)

        # Last time's files: offered until that step has a file of its own.
        current = dict(chosen, go=self.output_dir_path.get().strip())
        for key, parts in self.home_steps.items():
            parts['last_link'].pack_forget()
            parts['last_note'].pack_forget()
            path, found = self._home_last.get(key, ('', False))
            if not path or current[key]:
                continue
            name = elide(os.path.basename(path.rstrip('/\\')) or path)
            what = self._LAST_WORDS[key]
            if found:
                parts['last_link'].config(text=f"Use last time's {what}: {name}")
                parts['last_link'].pack(anchor=tk.W)
            else:
                # Step 3's button makes the PDFs; its folder is chosen elsewhere.
                then = ("Choose a folder on the Generate PDFs tab." if key == 'go'
                        else "Press the button on the right to choose it.")
                parts['last_note'].config(
                    text=f"Last time's {what}, {name}, was not found." f" {then}")
                parts['last_note'].pack(fill=tk.X)

    # ── How it works ──

    def _build_help_view(self):
        """The help text, inside the Home tab. Built the first time it is opened."""
        C = COLORS
        view = ttk.Frame(self.tab0_frame)
        bar = tk.Frame(view, bg=C['bg_base'], padx=SPACE_XL, pady=SPACE_SM)
        bar.pack(side=tk.TOP, fill=tk.X)
        self.help_back_btn = ttk.Button(bar, text="Back to Home", bootstyle='outline-primary',
                                        command=self.show_home)
        self.help_back_btn.pack(side=tk.LEFT)
        tk.Label(bar, text="Escape also goes back.", font=font(FONT_SIZE_SMALL),
                 fg=C['text_secondary'], bg=C['bg_base']).pack(side=tk.LEFT, padx=SPACE_MD)

        text_frame = ttk.Frame(view)
        text_frame.pack(fill=tk.BOTH, expand=True)
        scrollbar = ttk.Scrollbar(text_frame, orient=tk.VERTICAL)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        text_widget = tk.Text(
            text_frame,
            wrap=tk.WORD,
            bg=C['bg_base'],
            fg=C['text_primary'],
            insertbackground=C['text_primary'],
            selectbackground=C['accent_subtle'],
            selectforeground=C['text_primary'],
            borderwidth=0,
            # The keyboard's focus ring: the text takes the arrow keys.
            highlightthickness=FOCUS_RING_WIDTH,
            highlightbackground=C['bg_base'],
            highlightcolor=C['border_focus'],
            padx=SPACE_XL,
            pady=SPACE_MD,
            height=4,
            yscrollcommand=scrollbar.set,
            cursor='arrow',
        )
        text_widget.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar.config(command=text_widget.yview)
        self.help_text = text_widget

        md_path = get_resource_path('getting_started.md')
        try:
            load_and_render(text_widget, md_path)
        except (FileNotFoundError, PermissionError, UnicodeDecodeError, OSError):
            text_widget.insert(tk.END, "The help text could not be opened. The three "
                                       "steps on the Home tab are all you need to start.")
            text_widget.config(state=tk.DISABLED)
        # The text takes the arrow keys and Page Up/Down; Escape goes back.
        for widget in (text_widget, self.help_back_btn):
            widget.bind('<Escape>', lambda e: self.show_home() or 'break')
        return view

    def show_help(self):
        """Home's "How it works" link."""
        if self.help_view is None:
            self.help_view = self._build_help_view()
        self.home_view.pack_forget()
        self.help_view.pack(fill=tk.BOTH, expand=True)
        self.notebook.select(self.tab0_frame)
        self.help_text.focus_set()

    def show_home(self):
        """Back from the help to the three steps."""
        if self.help_view is not None:
            self.help_view.pack_forget()
        self.home_view.pack(fill=tk.BOTH, expand=True)
        self.home_help_link.focus_set()

    @staticmethod
    def _version_line(build_info):
        """Version, commit and date; a local build has "dev" for two of them."""
        commit, date, version = build_info
        return "  ·  ".join(dict.fromkeys((version, commit, date)))

    def setup_tab_about(self):
        """Build the About tab with developer info and project links."""
        C = COLORS

        # Outer wrapper centres the card horizontally (the page scrolls, so
        # there is no spare height to centre it in vertically)
        outer = tk.Frame(self.tab_about_frame, bg=C['bg_base'])
        outer.pack(fill=tk.BOTH, expand=True, pady=SPACING['page_padding'])
        outer.columnconfigure(0, weight=1)

        # Centred card
        card_border = tk.Frame(outer, bg=C['border_subtle'], padx=1, pady=1)
        card_border.grid(row=0, column=0)  # centres in the expanded cell
        card = tk.Frame(card_border, bg=C['bg_surface'], padx=32, pady=32)
        card.pack()

        # App icon + title
        if 'about' in self._icon_refs:
            tk.Label(card, image=self._icon_refs['about'],
                     bg=C['bg_surface']).pack(pady=(0, 8))
        else:
            tk.Label(card, text="\u25c6", font=font(22), fg=C['accent'],
                     bg=C['bg_surface']).pack(pady=(0, 4))
        tk.Label(card, text="Bulk PDF Generator", font=font(22, 'bold'),
                 fg=C['text_primary'], bg=C['bg_surface']).pack()
        tk.Label(card, text="Fills in a PDF form for every row of your spreadsheet",
                 font=font(11), fg=C['text_secondary'],
                 bg=C['bg_surface']).pack(pady=(4, 24))

        # Divider
        tk.Frame(card, bg=C['border_subtle'], height=1).pack(fill=tk.X, pady=(0, 24))

        # Mission statement
        mission = (
            # One string with no line breaks of its own: it wraps to the card
            # at any text size.
            "Designed to take the pain out of complicated, repetitive "
            "PDF form-filling tasks in schools \u2014 turning hours of manual "
            "data entry into a single click, so staff can focus on the "
            "work that actually matters."
        )
        tk.Label(card, text=mission, font=font(11), fg=C['text_primary'],
                 bg=C['bg_surface'], justify=tk.CENTER,
                 wraplength=420).pack(pady=(0, 24))

        # Developer info
        tk.Label(card, text="Developed by", font=font(10),
                 fg=C['text_tertiary'], bg=C['bg_surface']).pack()
        tk.Label(card, text="Dave Armstrong", font=font(13, 'bold'),
                 fg=C['text_primary'], bg=C['bg_surface']).pack(pady=(4, 4))
        tk.Label(card, text="For educators and school leaders",
                 font=font(10), fg=C['text_secondary'],
                 bg=C['bg_surface']).pack(pady=(0, 16))

        # Email link
        email_label = LinkLabel(
            card, "Dave.Armstrong@education.vic.gov.au",
            lambda: webbrowser.open('mailto:Dave.Armstrong@education.vic.gov.au'),
            bg=C['bg_surface'], size=FONT_SIZE_BODY)
        email_label.pack(pady=(0, 8))

        # GitHub link
        github_label = LinkLabel(
            card, "github.com/mrdavearms/bulk-pdf-extractor-and-generator",
            lambda: webbrowser.open('https://github.com/mrdavearms/bulk-pdf-extractor-and-generator'),
            bg=C['bg_surface'], size=FONT_SIZE_BODY)
        github_label.pack(pady=(0, 24))

        # Divider
        tk.Frame(card, bg=C['border_subtle'], height=1).pack(fill=tk.X, pady=(0, 16))

        # Disclaimer
        disclaimer = (
            "This is a Principal-developed tool shared in good faith.\n"
            "Always review all generated outputs before use."
        )
        tk.Label(card, text=disclaimer, font=font(10), fg=C['text_tertiary'],
                 bg=C['bg_surface'], justify=tk.CENTER).pack(pady=(0, 12))

        # Version — commit hash and build date baked in at build time
        version_str = self._version_line(self._build_info)
        tk.Label(card, text=version_str, font=font(10),
                 fg=C['text_tertiary'], bg=C['bg_surface']).pack(pady=(0, 8))

        update_btn = ttk.Button(card, text='Check for Updates', bootstyle='outline-primary',
                                width=20)
        update_btn.config(command=lambda: self._run_update_check(update_btn))
        update_btn.pack()

        # Inline result feedback — NO modal dialog. On macOS a messagebox can
        # open behind the main window and silently freeze the app, so the
        # outcome is reported in this label instead. The Download button is
        # shown only when an update is actually available.
        self._update_url = ''
        self._update_status_lbl = tk.Label(
            card, text='', font=font(10),
            fg=C['text_secondary'], bg=C['bg_surface'],
            wraplength=360, justify=tk.CENTER,
        )
        self._update_status_lbl.pack(pady=(8, 0))

        self._update_download_btn = ttk.Button(
            card, text='Download Update', bootstyle='success', width=20,
            command=self._open_update_url,
        )
        # Packed only when an update is available (see _show_update_result).

    def _run_update_check(self, button):
        """Start a background update check. Disables the button while running."""
        button.config(state='disabled', text='Checking...')
        self._update_download_btn.pack_forget()
        self._update_status_lbl.config(text='Checking for updates...',
                                       fg=COLORS['text_secondary'])

        def _worker():
            _commit, _date, current_version = self._build_info
            result = check_for_update(current_version)
            self.root.after(0, lambda: self._show_update_result(result, button))

        threading.Thread(target=_worker, daemon=True).start()

    def _show_update_result(self, result, button):
        """Report the update-check outcome INLINE — never via a modal pop-up.

        On macOS a Tk modal pop-up can open behind the main window (invisible
        but still modal), silently freezing the app. So the result is shown in
        a label beside the button; the Download button is revealed only when an
        update is actually available. All widget updates run on the main
        thread (dispatched via root.after in the worker).
        """
        button.config(state='normal', text='Check for Updates')
        C = COLORS
        status = result.get('status')

        if status == 'update_available':
            self._update_url = result.get('html_url', '')
            self._update_status_lbl.config(
                text=f"Update available: {result.get('latest', '')}",
                fg=C['success'],
            )
            self._update_download_btn.pack(pady=(8, 0))

        elif status == 'up_to_date':
            self._update_download_btn.pack_forget()
            self._update_status_lbl.config(
                text="You're on the latest version.",
                fg=C['success'],
            )

        else:
            self._update_download_btn.pack_forget()
            self._update_status_lbl.config(
                text="Couldn't check for updates. Check your internet "
                     "connection and try again.",
                fg=C['warning'],
            )

    def _open_update_url(self):
        """Open the releases page in the default browser (Download button)."""
        if self._update_url:
            webbrowser.open(self._update_url)

    def _maybe_auto_check_update(self):
        """Once-per-day background update check, surfaced as an inline banner.

        Skips source/dev runs (no installed version). The date is recorded by
        _show_startup_update_result, and only when the check actually reached
        GitHub — a check that failed (offline at login, blocked, rate-limited)
        must be retried on the next launch rather than using up the day's only
        attempt and leaving the user silently un-notified for weeks. A repeat
        within one launch is prevented by _update_check_started instead.
        The result is dispatched to _show_startup_update_result via root.after.
        Never shows a modal pop-up (macOS freeze rule).
        """
        if smoke_mode.requested():
            return  # build check: never count as an installed copy checking for updates
        if getattr(self, "_closing", False):
            return
        _commit, _date, current_version = self._build_info
        if not current_version.startswith("v"):
            return  # dev/source run — nothing to update
        if getattr(self, "_update_check_started", False):
            return  # one attempt per launch, however it turns out
        today = datetime.now().date().isoformat()
        if not _should_check_for_update(self.settings.last_update_check, today,
                                        enabled=self.settings.update_check_enabled):
            return
        self._update_check_started = True

        def _worker():
            result = check_for_update(current_version)
            self.root.after(0, lambda: self._show_startup_update_result(result))

        threading.Thread(target=_worker, daemon=True).start()

    def _show_startup_update_result(self, result):
        """Reveal the update banner only when a newer version exists.

        Runs on the main thread (dispatched via root.after). Silent on
        up-to-date or error — a startup check must never interrupt the user.
        Also records today's date, but only for a check that actually reached
        GitHub, so a failed one is retried on the next launch.
        """
        if getattr(self, "_closing", False):
            return
        if result.get("status") != "error":
            self.settings.last_update_check = datetime.now().date().isoformat()
            try:
                self.settings.save_to_file(self.settings_file)
            except OSError:
                pass  # non-fatal; we'll just check again on the next launch
        if result.get("status") != "update_available":
            return
        self._update_url = result.get("html_url", "")
        latest = result.get("latest", "")
        self._update_banner_lbl.config(
            text=f"A new version ({latest}) is available.")
        self._update_banner.pack(fill=tk.X, before=self._content_frame)

    def _notify(self, where, kind, text, buttons=(), focus=None):
        """Say something inline on a tab, in place of a message box.

        where is 'analyse' or 'map' (the Generate tab has _set_strip_tab3).
        kind is 'success', 'warning', 'error' or 'info' and must match what
        the words say. The state is kept on the app as well, so it can be
        read without a window.
        """
        self._notices = dict(self._notices, **{where: (kind, text)})
        strip = getattr(self, f'status_strip_{where}', None)
        if strip is not None:
            strip.show(kind, text, tuple(buttons), focus)

    def _notify_template(self, kind, text, buttons=(), focus=None):
        """About a saved template: it is loaded from the Analyse tab and from
        the Generate tab, so say it on both."""
        self._notify('analyse', kind, text, buttons, focus)
        if not self._generating:
            self._set_strip_tab3(kind, text, buttons, focus)
        if buttons and self.notebook.select() == str(getattr(self, 'tab1_page', '')):
            # The strip shown last takes the keyboard: it must be the one in view.
            self._notify('analyse', kind, text, buttons, focus)

    def update_status(self, message, level='info'):
        """Update the status bar message.

        Colour is kept for what needs the teacher: amber for something to
        check, red for something that failed. Good news is as plain as
        information.
        """
        self._status_text = message
        notebook = getattr(self, 'notebook', None)
        self._status_tab = notebook.select() if notebook is not None else None
        color_map = {
            'info': COLORS['text_secondary'],
            'success': COLORS['text_secondary'],
            'warning': COLORS['warning'],
            'error': COLORS['error'],
        }
        self.status_label.config(
            text=message,
            fg=color_map.get(level, COLORS['text_secondary'])
        )

    # ========== TAB 1: ANALYZE TEMPLATE ==========

    def setup_tab1_analyze(self):
        """Setup Tab 1: PDF Template Analysis."""
        tab = self.tab1

        # Container with padding
        container = ttk.Frame(tab, padding=str(SPACING['page_padding']))
        container.pack(fill=tk.BOTH, expand=True)

        # Section: Load Template
        load_inner = self.create_section(container, "Choose the form")

        # PDF selection row
        pdf_row = tk.Frame(load_inner, bg=COLORS['bg_surface'])
        pdf_row.pack(fill=tk.X, pady=(0, SPACING['element_gap']))
        tk.Label(pdf_row, text="PDF form:", width=18, anchor=tk.W,
                 font=font(11), fg=COLORS['text_primary'], bg=COLORS['bg_surface']).pack(side=tk.LEFT)
        # Entries stretch to fill; width is only their minimum. At 40 chars the
        # rows outgrew a 1000px window at 150% scaling and pushed Browse... off.
        self.pdf_entry_tab1 = PathEntry(pdf_row, self.pdf_template_path, width=20)
        self.pdf_entry_tab1.pack(side=tk.LEFT, padx=(0, 8), fill=tk.X, expand=True)
        ttk.Button(pdf_row, text="Browse...", command=self.select_pdf_tab1, width=10, bootstyle='outline-primary').pack(side=tk.LEFT)

        # Template name row
        name_row = tk.Frame(load_inner, bg=COLORS['bg_surface'])
        name_row.pack(fill=tk.X, pady=(0, SPACING['element_gap']))
        name_label = tk.Label(name_row, text="Template name:", width=18, anchor=tk.W,
                 font=font(11), fg=COLORS['text_primary'], bg=COLORS['bg_surface'])
        name_label.pack(side=tk.LEFT)
        self.template_name_var = tk.StringVar()
        self.name_entry_tab1 = ttk.Entry(name_row, textvariable=self.template_name_var, width=20)
        self.name_entry_tab1.pack(side=tk.LEFT, padx=(0, 8), fill=tk.X, expand=True)
        # Return in either box does what this card's main button does.
        for entry in (self.pdf_entry_tab1, self.name_entry_tab1):
            for sequence in ('<Return>', '<KP_Enter>'):
                entry.bind(sequence, lambda e: self.analyze_pdf_fields() or 'break')

        # Naming options
        naming_row = tk.Frame(load_inner, bg=COLORS['bg_surface'])
        # Indent by the label's measured width so the radios sit under the
        # entry boxes at any font size (a fixed 144px drifted with scaling).
        naming_row.pack(fill=tk.X, pady=(0, SPACING['element_gap']),
                        padx=(name_label.winfo_reqwidth(), 0))
        name_label.bind('<Configure>', lambda e: naming_row.pack_configure(padx=(e.width, 0)))
        self.naming_option_var = tk.StringVar(value="auto")
        ttk.Radiobutton(naming_row, text="Name it after the PDF", variable=self.naming_option_var, value="auto", style='Surface.TRadiobutton').pack(side=tk.LEFT, padx=(0, 12))
        ttk.Radiobutton(naming_row, text="Choose a name", variable=self.naming_option_var, value="custom", style='Surface.TRadiobutton').pack(side=tk.LEFT)

        # Recent templates dropdown
        recent_row = tk.Frame(load_inner, bg=COLORS['bg_surface'])
        recent_row.pack(fill=tk.X, pady=(0, SPACING['element_gap']))
        tk.Label(recent_row, text="Saved templates:", width=18, anchor=tk.W,
                 font=font(11), fg=COLORS['text_primary'], bg=COLORS['bg_surface']).pack(side=tk.LEFT)
        self.recent_templates_var = tk.StringVar()
        self.recent_templates_combo = ttk.Combobox(recent_row, textvariable=self.recent_templates_var, state="readonly", width=17)
        self.recent_templates_combo.pack(side=tk.LEFT, padx=(0, 8), fill=tk.X, expand=True)
        ttk.Button(recent_row, text="Load", command=self.load_recent_template, width=10, bootstyle='outline-primary').pack(side=tk.LEFT)

        self.populate_recent_templates()

        # Analyze button
        btn_row = tk.Frame(load_inner, bg=COLORS['bg_surface'])
        btn_row.pack(fill=tk.X, pady=(SPACING['element_gap'], 0))
        self.analyse_btn = ttk.Button(btn_row, text="Analyse Fields", command=self.analyze_pdf_fields, bootstyle='primary')
        self.analyse_btn.pack()

        # Analysis results section
        results_inner = self.create_section(container, "Fields found on the form", expand=True)

        # Stats row
        # Wraps to the card's width: on one line it widened Tab 1 past a
        # 1000px window at 150% scaling.
        self.stats_label = tk.Label(results_inner, text="", width=1,
                                    font=font(10), fg=COLORS['text_secondary'], bg=COLORS['bg_surface'])
        self.stats_label.pack(pady=(0, 8), fill=tk.X)
        self.stats_label.bind('<Configure>', lambda e: e.widget.configure(wraplength=e.width)
                              if str(e.widget.cget('wraplength')) != str(e.width) else None)

        # Fields table
        table_frame = tk.Frame(results_inner, bg=COLORS['bg_surface'])
        table_frame.pack(fill=tk.BOTH, expand=True)

        columns = ('field_name', 'type', 'page', 'length', 'data_type')
        self.fields_tree = ttk.Treeview(table_frame, columns=columns, show='headings', height=8)

        self.fields_tree.heading('field_name', text='Field name')
        self.fields_tree.heading('type', text='Kind of field')
        self.fields_tree.heading('page', text='Page')
        self.fields_tree.heading('length', text='Boxes')
        self.fields_tree.heading('data_type', text='Filled as')

        self.fields_tree.column('field_name', width=220)
        self.fields_tree.column('type', width=110)
        self.fields_tree.column('page', width=55)
        self.fields_tree.column('length', width=90)
        self.fields_tree.column('data_type', width=110)

        # Scrollbar
        scrollbar = ttk.Scrollbar(table_frame, orient=tk.VERTICAL, command=self.fields_tree.yview)
        self.fields_tree.configure(yscrollcommand=scrollbar.set)

        self.fields_tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

        # Setup treeview tags and hover
        setup_treeview_tags(self.fields_tree)
        bind_treeview_hover(self.fields_tree)
        # Date rows carry the 'date_field' tag but are drawn like any other
        # row: a date is not a warning, and the "Filled as" column says Date.
        self.fields_empty_note = EmptyNote(
            table_frame, "The form's fields will be listed here.\n"
                         "Choose a PDF form above, then press Analyse Fields.")

        # Bind selection event for field preview
        self.fields_tree.bind('<<TreeviewSelect>>', self.on_field_selected)
        # Double-click, or Return on the selected row, to change "Filled as"
        self.fields_tree.bind('<Double-1>', self._on_field_double_click)
        for sequence in ('<Return>', '<KP_Enter>', '<F2>', '<space>'):
            self.fields_tree.bind(sequence, self._edit_selected_field_type)

        # Visual Preview section (nested inside results card)
        preview_header = tk.Frame(results_inner, bg=COLORS['bg_surface'])
        preview_header.pack(fill=tk.X, pady=(SPACING['element_gap'], SPACE_SM))

        tk.Label(preview_header, text="Field Preview",
                 font=font(11, 'bold'), fg=COLORS['text_primary'],
                 bg=COLORS['bg_surface'], anchor=tk.W).pack(side=tk.LEFT)

        # Zoom controls
        zoom_frame = tk.Frame(preview_header, bg=COLORS['bg_surface'])
        zoom_frame.pack(side=tk.RIGHT)
        self.zoom_level = 1.0
        self._preview_raw_img = None  # Store unscaled PIL image for zoom

        ttk.Button(zoom_frame, text="\u2212", width=3, bootstyle='outline-primary',
                   command=lambda: self._zoom_preview(-0.25)).pack(side=tk.LEFT, padx=4)
        self.zoom_label = tk.Label(zoom_frame, text="100%", width=5,
                                   font=font(10), fg=COLORS['text_secondary'],
                                   bg=COLORS['bg_surface'], anchor=tk.CENTER)
        self.zoom_label.pack(side=tk.LEFT, padx=4)
        ttk.Button(zoom_frame, text="+", width=3, bootstyle='outline-primary',
                   command=lambda: self._zoom_preview(0.25)).pack(side=tk.LEFT, padx=4)
        ttk.Button(zoom_frame, text="Fit", width=4, bootstyle='outline-primary',
                   command=lambda: self._zoom_preview(0, fit=True)).pack(side=tk.LEFT, padx=(8, 0))

        wrap_to_width(tk.Label(
            results_inner, text="Select a field in the list to see where it is on the page. "
                                "Double-click its \"Filled as\" cell, or press Return, to change it.",
            font=font(10), fg=COLORS['text_secondary'], bg=COLORS['bg_surface'],
            anchor=tk.W, justify=tk.LEFT, width=1)).pack(fill=tk.X, pady=(0, 8))

        # Preview canvas (scrollable for zoom)
        canvas_frame = tk.Frame(results_inner, bg=COLORS['canvas_border'])
        canvas_frame.pack(fill=tk.BOTH, expand=True)

        self.preview_canvas = tk.Canvas(
            canvas_frame, width=600, height=300,
            bg=COLORS['canvas_bg'],
            highlightthickness=0,
            xscrollincrement=1, yscrollincrement=1,
        )
        self.preview_canvas.pack(fill=tk.BOTH, expand=True)
        self.preview_empty_note = EmptyNote(
            canvas_frame, "A picture of the page, with the selected field marked, appears here.",
            bg=COLORS['canvas_bg'])

        # Mouse wheel scrolling on canvas for panning when zoomed
        def _on_canvas_scroll(event):
            if self.zoom_level > 1.0:
                # One wheel "unit" here is a pixel (yscrollincrement=1).
                self.preview_canvas.yview_scroll(wheel_units(event) * SPACE_XL, "units")
            return 'break'
        self.preview_canvas.bind('<MouseWheel>', _on_canvas_scroll)
        if sys.platform == 'linux':
            self.preview_canvas.bind('<Button-4>', _on_canvas_scroll)
            self.preview_canvas.bind('<Button-5>', _on_canvas_scroll)

        self.preview_image = None
        self.preview_generator = None
        self._preview_renderer: Optional[PreviewRenderer] = None

        # What just happened on this tab, where a message box used to open.
        self.status_strip_analyse = StatusStrip(self.tab1_actions)
        self.status_strip_analyse.pack(fill=tk.X, pady=(0, 8))
        self._notify('analyse', 'info',
                     "Choose a PDF form, then press Analyse Fields.")

        # Action buttons row — pinned below the scrolling body
        action_frame = tk.Frame(self.tab1_actions, bg=COLORS['bg_base'])
        action_frame.pack(fill=tk.X)

        ttk.Button(action_frame, text="Export Mapping File (.xlsx)", command=self.export_mapping_file, bootstyle='outline-primary').pack(side=tk.LEFT, padx=(0, 8))
        self.save_template_btn = ttk.Button(action_frame, text="Save Template", command=self.save_template_config, bootstyle='outline-primary')
        self.save_template_btn.pack(side=tk.LEFT, padx=(0, 8))
        # One filled button on this tab: Analyse before, Save Template after.
        self.pdf_template_path.trace_add('write', lambda *_: self._refresh_analyse_buttons())
        ttk.Button(action_frame, text="Go to Generate PDFs", command=lambda: self.notebook.select(3), bootstyle='outline-primary').pack(side=tk.RIGHT)

    def _refresh_analyse_buttons(self):
        """One filled button on the Analyse tab at any moment.

        Analyse Fields until the chosen form has been analysed; Save Template
        once it has. Choosing a different PDF hands it back to Analyse.
        """
        if not hasattr(self, 'analyse_btn'):
            return   # no window (tests)
        analysed = bool(self.analyzed_fields) and not self._pdf_needs_analysis(
            self.pdf_template_path.get())
        self.analyse_btn.configure(bootstyle='outline-primary' if analysed else 'primary')
        self.save_template_btn.configure(bootstyle='primary' if analysed else 'outline-primary')

    def select_pdf_tab1(self):
        """Select PDF file in Tab 1."""
        filepath = filedialog.askopenfilename(
            title="Choose the PDF form",
            filetypes=[("PDF files", "*.pdf"), ("All files", "*.*")]
        )
        if filepath:
            self.pdf_template_path.set(filepath)
            # Auto-generate template name
            if self.naming_option_var.get() == "auto":
                suggested_name = auto_name_template(os.path.basename(filepath))
                self.template_name_var.set(suggested_name)

    def populate_recent_templates(self):
        """Populate recent templates dropdown."""
        templates_dir = Path(self.settings.templates_directory)
        if not templates_dir.exists():
            return

        template_files = list(templates_dir.glob("*.json"))
        template_names = [f.stem for f in template_files]

        self.recent_templates_combo['values'] = template_names

    def load_recent_template(self):
        """Load a template from the recent list."""
        template_name = self.recent_templates_var.get()
        if not template_name:
            return

        template_path = os.path.join(self.settings.templates_directory, f"{template_name}.json")
        if os.path.exists(template_path):
            self.load_template_config(template_path)

    def load_template_from_file(self):
        """Load template config from file dialog."""
        filepath = filedialog.askopenfilename(
            title="Select Template Configuration",
            initialdir=self.settings.templates_directory,
            filetypes=[("JSON files", "*.json"), ("All files", "*.*")]
        )
        if filepath:
            self.load_template_config(filepath)

    MOVED_FORM_CHOICES = 3       # most folders offered when a form is found in several
    _CHOOSE_PDF_AGAIN = (" Choose the PDF with Browse on the Analyse Form tab and press "
                         "Analyse Fields.")

    @staticmethod
    def _folder_labels(paths) -> list:
        """A short name for the folder each path is in, no two the same."""
        labels = []
        for depth in (1, 2):
            labels = ['/'.join(Path(p).parent.parts[-depth:]) for p in paths]
            if len(set(labels)) == len(labels):
                return [elide(label, 30) for label in labels]
        return [elide(os.path.dirname(p), 45) for p in paths]

    def _offer_moved_form(self, filepath, pdf_path, message) -> bool:
        """The template's PDF is not where it was: look for it by name, and ask.
        False, having said nothing, when there is none to offer.

        Only a short list of folders is read (app_paths.moved_file_folders).
        A form that is found is offered, never opened unasked: another form
        can have the same file name.
        """
        settings = self.settings
        found = find_moved_file(pdf_path, moved_file_folders(
            filepath, settings.last_pdf_path, settings.last_data_path,
            settings.last_output_dir)).matches
        if not found:
            return False
        offered = found[:self.MOVED_FORM_CHOICES]
        labels = self._folder_labels(offered)

        def use(path):
            return lambda: self.load_template_config(filepath, found_pdf=path)

        def leave():
            self._notify_template('error', message + self._CHOOSE_PDF_AGAIN)

        if len(found) == 1:
            question = f" Found a form with the same name in {labels[0]}. Use it?"
            buttons = [("Use this form", use(found[0])), ("Not now", leave)]
        else:
            some = (f" Here are the first {len(offered)}." if len(found) > len(offered) else "")
            question = (f" Found forms with the same name in {len(found)} folders.{some} "
                        "Which folder's form do you want to use?")
            buttons = [(label, use(path)) for label, path in zip(labels, offered)]
            buttons.append(("None of these", leave))
        # The keyboard lands on the choice that changes nothing.
        self._notify_template('warning', message + question, buttons, len(buttons) - 1)
        return True

    def load_template_config(self, filepath: str, found_pdf: str = ''):
        """Load template configuration.

        found_pdf is the PDF to use in place of the saved path, once the
        teacher has agreed to it (_offer_moved_form). The template's file is
        not changed until they save it.
        """
        try:
            template = TemplateConfig.from_file(filepath)
            if found_pdf:
                template.pdf_path = found_pdf
                template.pdf_filename = os.path.basename(found_pdf)
            pdf_path = template.pdf_path
            if not pdf_path or not os.path.exists(pdf_path):
                # Used to fall through to "Template Loaded" and jump to the
                # Generate tab with nothing analysed.
                self.update_status(
                    f"Template '{template.template_name}': its PDF was not found", 'error')
                # The file name only: the folder can name a person.
                pdf_name = os.path.basename(str(pdf_path or '').replace('\\', '/'))
                message = (f"The template {template.template_name} was not loaded: its PDF"
                           + (f", {pdf_name}," if pdf_name else "")
                           + " is no longer where it was.")
                if self._offer_moved_form(filepath, pdf_path, message):
                    return
                self._notify_template(
                    'error', message + self._CHOOSE_PDF_AGAIN)
                return
            # Read the PDF before anything on screen changes. With this
            # template open but another form's fields still in memory, Save
            # Template would write those fields over it. Read again unless the
            # fields on screen already describe THIS PDF, or the template's
            # overrides would land on whatever PDF was analysed last.
            fields = None
            if not self.analyzed_fields or not _same_path(self._analyzed_pdf_path, pdf_path):
                with PDFAnalyzer(pdf_path) as analyzer:
                    fields = analyzer.analyze_fields()
                field_names = self._read_pdf_field_names(pdf_path)

            self.current_template = template
            self._open_template_path = filepath
            self.pdf_template_path.set(self.current_template.pdf_path)
            self.template_name_var.set(self.current_template.template_name)

            if fields is not None:
                self.analyzed_fields = fields
                self.pdf_fields = field_names
                self._analyzed_pdf_path = pdf_path
                self._say_analysed(pdf_path)

                # Restore field type overrides from the template
                if self.current_template.field_type_overrides:
                    for field in self.analyzed_fields:
                        override = self.current_template.field_type_overrides.get(field.field_name)
                        if override:
                            field.field_type = override.get('field_type', field.field_type)
                            if override.get('length') is not None:
                                field.length = override['length']
                                field.is_combed = (field.field_type == 'Text-Combed')

                # Initialize preview generator for the loaded PDF
                self._clear_preview()
                self.preview_generator = VisualPreviewGenerator(pdf_path, default_cache_dir())
                self.preview_generator.__enter__()

                def _on_preview_complete(photo):
                    self.preview_image = photo
                self._preview_renderer = PreviewRenderer(
                    self.preview_generator, self.root,
                    self.preview_canvas, _on_preview_complete,
                )

            # Restore saved data types to analyzed fields if they exist
            saved_types = self.current_template.field_data_types or {}
            if saved_types and self.analyzed_fields:
                for field in self.analyzed_fields:
                    if field.field_name in saved_types:
                        field.data_type = saved_types[field.field_name]
            # Always populate the table when we have fields — even for legacy or
            # hand-edited templates that carry no saved data types (otherwise the
            # Analysis Results table stays blank after a load + re-analysis).
            if self.analyzed_fields:
                self.display_analyzed_fields()

            # Restore saved field→Excel column mappings
            saved_cols = self.current_template.field_excel_columns or {}
            has_saved_mappings = False
            if saved_cols and self.analyzed_fields:
                for field in self.analyzed_fields:
                    if field.field_name in saved_cols:
                        field.excel_column = saved_cols[field.field_name]
                        has_saved_mappings = True
            # Unmapped fields are left blank at generation, so give any the
            # template didn't cover a by-name match (no-op without a spreadsheet).
            self._auto_map_fields()

            # Restore critical-field flags from saved template
            saved_critical = set(self.current_template.critical_fields or [])
            if saved_critical and self.analyzed_fields:
                for field in self.analyzed_fields:
                    if field.field_name in saved_critical:
                        field.is_critical = True

            # Enable Tab 2 and refresh mappings
            if self.analyzed_fields:
                self.notebook.tab(2, state='normal')
            self._refresh_tab2_mappings()

            # Show template-specific banner message if mappings were restored
            if has_saved_mappings and getattr(self, '_tab2_status_label', None) is not None:
                self._notify('map', 'info',
                             "Matches restored from the saved template. Check them if "
                             "your spreadsheet has changed.")

            self.update_status(f"Template loaded: {self.current_template.template_name}", 'success')
            self.header_status.config(text=f"Template: {self.current_template.template_name}")
            self.status_template.config(text=self.current_template.template_name)
            loaded_kind, moved = 'success', ''
            if found_pdf:
                moved = (f"It is using the form in {self._folder_labels([found_pdf])[0]}. "
                         "Press Save Template on the Analyse Form tab to remember that. ")
                in_form = {field.field_name for field in self.analyzed_fields}
                gone = len(set(saved_cols) - in_form)
                if gone:
                    # The same file name, but not the same form.
                    loaded_kind = 'warning'
                    moved += (f"{gone} matched {'field is' if gone == 1 else 'fields are'} "
                              "not in this form, so check it is the right one. ")
            self._notify_template(
                loaded_kind,
                f"Loaded the template {self.current_template.template_name}. "
                f"{moved}Choose your spreadsheet, then press Load & Preview Data.")
            if self._form_changed_tab3():
                # The rows on the Generate tab were checked again: say so there.
                loaded = f"Loaded the template {self.current_template.template_name}. {moved}".rstrip()
                self._notify('analyse', loaded_kind, loaded)
                if not self._generating:
                    kind, checked = self._check_summary_tab3()
                    if loaded_kind == 'warning' and kind != 'error':
                        kind = 'warning'
                    self._set_strip_tab3(kind, f"{loaded} {checked}".rstrip())

            # Switch to Tab 2 or 3
            self.notebook.select(3)  # Go to Generate tab

        except TemplateLoadError as error:
            # error.detail holds key names only; str(error) holds the file's path.
            self.logger.warning("Template not loaded (%s): %s", error.kind, error.detail)
            self.update_status(f"Failed to load template", 'error')
            self._notify_template(
                'error', f"The template was not loaded. {error.user_message}".rstrip())
        except Exception as e:
            crash_summary = diagnostics.safe_summary(e)
            self.logger.error("Load template failed: %s", crash_summary)
            self.update_status(f"Failed to load template", 'error')
            self._notify_template(
                'error', "The template was not loaded. Something went wrong while "
                         "reading it. The details are in app.log.")

    def _clear_analysis(self):
        """A form could not be read: take the last form's results off the screen."""
        self.analyzed_fields = []
        self._analyzed_pdf_path = None
        self.current_template = None
        if hasattr(self, 'fields_tree'):
            self.display_analyzed_fields()
        if hasattr(self, 'stats_label'):
            self.stats_label.config(text="")
        # Only the header says there is no form; the other two places go quiet.
        if hasattr(self, 'header_status'):
            self.header_status.config(text="No form analysed yet")
        if hasattr(self, 'status_template'):
            self.status_template.config(text="")
        self._clear_preview()
        self._offer_field_type_review(False)
        if getattr(self, '_tab2_status_label', None) is not None:
            self._refresh_tab2_mappings()

    def _clear_preview(self):
        """Close the last form's preview and take its picture off the screen."""
        self._close_preview_generator()
        self.preview_image = None
        if hasattr(self, 'preview_canvas'):
            self.preview_canvas.delete("all")
        if hasattr(self, 'preview_empty_note'):
            self.preview_empty_note.show(True)

    @staticmethod
    def _read_pdf_field_names(pdf_path) -> list:
        """The form's field names, as pypdf will look them up when filling."""
        # Closed at once, for the reasons given in load_data_tab3.
        reader = PdfReader(pdf_path)
        try:
            fields = reader.get_fields()
            return list(fields.keys()) if fields else []
        finally:
            reader.close()

    def _say_analysed(self, pdf_path, total=None):
        """The Analyse tab's line once a form's fields have been read, however
        they were read (the button, Home, Generate or a saved template)."""
        total = total or len(self.analyzed_fields)
        if not total:
            return
        self._notify(
            'analyse', 'success',
            f"Found {total} {'field' if total == 1 else 'fields'} in "
            f"{os.path.basename(pdf_path)}. Check them below, then go to "
            "Map Fields or Generate PDFs.")

    def analyze_pdf_fields(self):
        """Analyze PDF fields and detect combed fields."""
        pdf_path = self.pdf_template_path.get()

        if not pdf_path or not os.path.exists(pdf_path):
            self._clear_analysis()
            self.update_status("The PDF form could not be found", 'error')
            self._notify('analyse', 'error',
                         "The PDF form could not be found. Choose it with Browse, "
                         "then press Analyse Fields.")
            return

        # A template only ever describes the PDF it was saved from. Drop it
        # when a different PDF is analysed, or its combed lengths, data types
        # and column mappings get applied to any matching names in the new form.
        if self.current_template and not _same_path(self.current_template.pdf_path, pdf_path):
            self.current_template = None

        try:
            # Get template name (show dialog if custom)
            if self.naming_option_var.get() == "custom":
                suggested_name = self.template_name_var.get() or auto_name_template(os.path.basename(pdf_path))
                dialog = TemplateNameDialog(self.root, suggested_name)
                self.root.wait_window(dialog)

                if dialog.result is None:
                    return  # User cancelled

                template_name = dialog.result
            else:
                template_name = auto_name_template(os.path.basename(pdf_path))

            self.template_name_var.set(template_name)

            # Read the fields (guessed types, no dialogs).
            total = self._compute_analysis(pdf_path, template_name)

            # No success modal here: the stats label and status bar already say
            # this, and a second modal stacks with the audit dialog below.
            if total == 0:
                self._clear_analysis()
                self.stats_label.config(
                    text="No fillable form fields found in this PDF."
                )
                self.update_status(
                    "This PDF has no fillable form fields. It may be a scanned "
                    "or flattened form", 'error')
                self._notify(
                    'analyse', 'warning',
                    "This PDF has no fillable form fields. It may be a scanned or "
                    "'flattened' form. Ask whoever issued it for a fillable copy.")
                return

            # Show field type audit dialog
            self._review_field_types()
            self._offer_field_type_review(False)   # just reviewed

            # Enable Tab 2 and populate it (auto-map if Excel already loaded)
            self.notebook.tab(2, state='normal')
            self._auto_map_fields()
            self._refresh_tab2_mappings()
            self._say_analysed(pdf_path, total)
            self._form_changed_tab3()

        except PDFPasswordProtected:
            self._clear_analysis()
            self.update_status("PDF is password-protected", 'error')
            self._notify(
                'analyse', 'error',
                "This PDF is protected with a password and can't be opened. "
                "Open it in Acrobat, save an unprotected copy, and try again.")
            return
        except Exception as e:
            crash_summary = diagnostics.safe_summary(e)
            self.logger.error("Analyse PDF failed: %s", crash_summary)
            self._clear_analysis()  # also closes the preview
            # The error's own words can quote the file's path: not shown.
            self.update_status("The PDF could not be read", 'error')
            self._notify(
                'analyse', 'error',
                "This PDF could not be read. Check that it opens in a PDF "
                "viewer, then choose it again.")

    def _compute_analysis(self, pdf_path, template_name) -> int:
        """Read a PDF's fields with guessed types. Opens no dialog.

        The part of analysis shared by the Analyse button and the automatic
        read on the Generate tab. Sets analyzed_fields, the preview and the
        Tab 1 table, and re-applies a saved template's choices. Returns the
        number of fields found; raises what PDFAnalyzer raises.

        Main thread only: PDFAnalyzer and the preview use PyMuPDF.
        """
        # Analyze PDF
        with PDFAnalyzer(pdf_path) as analyzer:
            self.analyzed_fields = analyzer.analyze_fields()
            field_stats = analyzer.get_field_statistics(self.analyzed_fields)
        # The check compares the two lists: both must be this form's.
        self.pdf_fields = self._read_pdf_field_names(pdf_path)

        # Remember which PDF these fields describe — Tab 3 has its own
        # PDF browser, so the two can drift apart.
        self._analyzed_pdf_path = pdf_path
        self._preconfigured_fields = set()

        # Close any existing preview generator before opening a new one
        self._clear_preview()

        # Initialize preview generator
        self.preview_generator = VisualPreviewGenerator(pdf_path, default_cache_dir())
        self.preview_generator.__enter__()  # Open the PDF

        # Initialize threaded preview renderer
        def _on_preview_complete(photo):
            self.preview_image = photo
        self._preview_renderer = PreviewRenderer(
            self.preview_generator, self.root,
            self.preview_canvas, _on_preview_complete,
        )

        # Update UI
        self.display_analyzed_fields()

        # Update stats label
        total = len(self.analyzed_fields)
        combed = sum(1 for f in self.analyzed_fields if f.is_combed)
        pages = len(set(f.page for f in self.analyzed_fields))

        self.stats_label.config(
            text=f"Template: {template_name}  |  Total Fields: {total}  |  Pages: {pages}  |  Combed: {combed}"
        )

        # Update status bar and header
        self.update_status(f"Analysis complete: {total} fields found ({combed} combed)", 'success')
        self._say_analysed(pdf_path)
        self.header_status.config(text=f"Template: {template_name}")
        self.status_template.config(text=f"{template_name} ({total} fields)")

        if total == 0:
            return 0

        # Restore saved overrides from current template if available
        preconfigured_fields = set()
        if self.current_template:
            # Restore data types
            if self.current_template.field_data_types:
                for field in self.analyzed_fields:
                    saved = self.current_template.field_data_types.get(field.field_name)
                    if saved:
                        field.data_type = saved
                        preconfigured_fields.add(field.field_name)

            # Restore field type overrides
            if self.current_template.field_type_overrides:
                for field in self.analyzed_fields:
                    override = self.current_template.field_type_overrides.get(field.field_name)
                    if override:
                        field.field_type = override.get('field_type', field.field_type)
                        if override.get('length') is not None:
                            field.length = override['length']
                            field.is_combed = (field.field_type == 'Text-Combed')
                        preconfigured_fields.add(field.field_name)

            # Restore field→Excel column mappings
            if self.current_template.field_excel_columns:
                for field in self.analyzed_fields:
                    saved_col = self.current_template.field_excel_columns.get(field.field_name)
                    if saved_col:
                        field.excel_column = saved_col

            # Restore critical-field flags from saved template
            saved_critical = set(self.current_template.critical_fields or [])
            for field in self.analyzed_fields:
                if field.field_name in saved_critical:
                    field.is_critical = True

        # Auto-detect critical fields for any not already set by template
        for field in self.analyzed_fields:
            if not field.is_critical:
                normalised = field.field_name.replace('_', ' ').lower()
                field.is_critical = normalised in IDENTIFIER_PATTERNS

        if preconfigured_fields:
            # The template's choices were re-applied; show them in the table.
            self.display_analyzed_fields()
        self._preconfigured_fields = preconfigured_fields
        return total

    def _review_field_types(self) -> bool:
        """Open the field-type dialog for the analysed fields.

        Returns True when the teacher pressed Apply (the fields were updated).
        """
        audit = FieldTypeAuditDialog(self.root, self.analyzed_fields,
                                     set(self._preconfigured_fields))
        self.root.wait_window(audit)
        if audit.result is None:
            return False
        for field, res in zip(self.analyzed_fields, audit.result):
            field.data_type = res['data_type']
            field.field_type = res['field_type']
            if res['field_type'] == 'Text-Combed':
                field.is_combed = True
                field.length = res['length']
                # Keep combed_fields if already populated (sub-field combed);
                # leave empty for single-field combed
            else:
                field.is_combed = False
                field.length = None
                field.combed_fields = []
        self.display_analyzed_fields()  # Refresh to show updated types
        return True

    def _pdf_needs_analysis(self, pdf_path) -> bool:
        """True when the fields in memory do not describe pdf_path.

        A form analysed on Tab 1, read automatically, or loaded from a saved
        template in this session is never read again: that would throw away
        mappings and type choices the teacher has not saved.
        """
        if not self.analyzed_fields:
            return True
        analysed = self._analyzed_pdf_path
        return bool(analysed) and not _same_path(analysed, pdf_path)

    def _analyse_for_generate(self, pdf_path) -> bool:
        """Read the chosen form without the teacher pressing Analyse.

        The Generate tab works on its own, and without the field types a
        "Yes" cell is written as plain text and never ticks its box. Uses the
        guessed types and opens no dialog; the "Review field types" line then
        offers the dialog. Problems are reported in the status strip.
        Returns False when the form cannot be used.
        """
        # A template only ever describes the PDF it was saved from.
        if self.current_template and not _same_path(self.current_template.pdf_path, pdf_path):
            self.current_template = None
        template_name = auto_name_template(os.path.basename(pdf_path))
        try:
            total = self._compute_analysis(pdf_path, template_name)
        except PDFPasswordProtected:
            self._close_preview_generator()
            self._form_unusable_tab3(
                "This PDF is protected with a password and can't be opened. "
                "Open it in Acrobat, save an unprotected copy, and try again.",
                "PDF is password-protected")
            return False
        except Exception as e:
            self._close_preview_generator()
            # Exception text can quote the file path; log the type only.
            self.logger.error("Automatic analysis failed: %s", type(e).__name__)
            self._form_unusable_tab3(
                "This PDF could not be read. Check that it opens in a PDF "
                "viewer, then choose it again.",
                "The PDF could not be read")
            return False
        if total == 0:
            self._form_unusable_tab3(
                "This PDF has no fillable form fields. It may be a scanned or "
                "'flattened' form. Ask whoever issued it for a fillable copy.",
                "This PDF has no fillable form fields")
            self.stats_label.config(text="No fillable form fields found in this PDF.")
            return False
        # The guesses the field-type dialog would have offered (a field named
        # like a date is a date), since that dialog is not shown here. A type
        # restored from a saved template is left as saved.
        for field in self.analyzed_fields:
            if field.field_name not in self._preconfigured_fields and field.data_type == 'text':
                field.data_type = _guess_data_type(field.field_name)
        self.display_analyzed_fields()
        self.template_name_var.set(template_name)
        self.notebook.tab(2, state='normal')
        self._offer_field_type_review(True)
        return True

    def review_field_types_tab3(self):
        """The "Review field types" button on the Generate tab."""
        if not self.analyzed_fields:
            return
        if self._review_field_types():
            self._refresh_tab2_mappings()
            if self.df is not None:
                self._mapping_edited()

    def display_analyzed_fields(self):
        """Display analyzed fields in the table."""
        # Clear existing
        for item in self.fields_tree.get_children():
            self.fields_tree.delete(item)

        # Add fields with alternating row colors
        for i, field in enumerate(self.analyzed_fields):
            length_display = f"{field.length} boxes" if field.is_combed else "One box"
            data_type_label = FieldTypeAuditDialog._VALUE_TO_LABEL.get(field.data_type, 'Text')
            row_tag = 'odd' if i % 2 else 'even'
            tags_list = [row_tag]
            if field.is_combed:
                tags_list.append('combed')
            if field.data_type == 'date':
                tags_list.append('date_field')

            self.fields_tree.insert('', tk.END, values=(
                field.field_name,
                field.field_type,
                field.page,
                length_display,
                data_type_label
            ), tags=tuple(tags_list))
        if hasattr(self, 'fields_empty_note'):
            self.fields_empty_note.show(not self.analyzed_fields)
        self._refresh_analyse_buttons()

    def _on_field_double_click(self, event):
        """Handle double-click on a field row to edit its data type inline."""
        region = self.fields_tree.identify_region(event.x, event.y)
        if region != 'cell':
            return
        col = self.fields_tree.identify_column(event.x)
        # col is '#5' for the 5th column (data_type)
        if col != '#5':
            return
        item = self.fields_tree.identify_row(event.y)
        if not item:
            return
        self._edit_field_type(item)

    def _edit_selected_field_type(self, _event=None):
        """Return, F2 or Space on a row: the keyboard's double-click."""
        item = self.fields_tree.focus() or next(iter(self.fields_tree.selection()), '')
        if item:
            self.fields_tree.see(item)
            self._edit_field_type(item)
        return 'break'

    def _edit_field_type(self, item):
        """Put a dropdown over the row's "Filled as" cell."""
        col = '#5'
        idx = self.fields_tree.index(item)
        if idx >= len(self.analyzed_fields):
            return

        field = self.analyzed_fields[idx]
        current_label = FieldTypeAuditDialog._VALUE_TO_LABEL.get(field.data_type, 'Text')

        # Get cell bounding box
        bbox = self.fields_tree.bbox(item, col)
        if not bbox:
            return

        # Create overlay combobox
        combo = ttk.Combobox(self.fields_tree,
                             values=FieldTypeAuditDialog.DATA_TYPE_OPTIONS,
                             state='readonly', width=16)
        combo.set(current_label)
        combo.place(x=bbox[0], y=bbox[1], width=bbox[2], height=bbox[3])
        combo.focus_set()
        combo.event_generate('<Button-1>')  # Open the dropdown
        tree = self.fields_tree

        _destroyed = [False]  # Mutable flag to guard against double-destroy

        def _safe_destroy():
            if not _destroyed[0]:
                _destroyed[0] = True
                try:
                    combo.destroy()
                except tk.TclError:
                    pass

        def _on_select(e=None):
            new_label = combo.get()
            new_value = FieldTypeAuditDialog._LABEL_TO_VALUE.get(new_label, 'text')
            field.data_type = new_value
            _safe_destroy()
            self.display_analyzed_fields()
            self._mapping_edited()      # a date field is checked as a date
            # The table was redrawn: put the selection and the keyboard back.
            rows = tree.get_children()
            if idx < len(rows):
                tree.selection_set(rows[idx])
                tree.focus(rows[idx])
            tree.focus_set()

        def _on_escape(e=None):
            _safe_destroy()
            tree.focus_set()
            return 'break'

        combo.bind('<<ComboboxSelected>>', _on_select)
        combo.bind('<Escape>', _on_escape)
        combo.bind('<FocusOut>', lambda e: combo.after(100, _safe_destroy))

    def _zoom_preview(self, delta, fit=False):
        """Adjust preview zoom level and re-render (non-blocking)."""
        if fit:
            self.zoom_level = 1.0
        else:
            self.zoom_level = max(0.5, min(4.0, self.zoom_level + delta))

        self.zoom_label.config(text=f"{int(self.zoom_level * 100)}%")

        # Use threaded renderer for zoom (reuses cached raw image)
        if self._preview_renderer:
            self._preview_renderer.request_zoom(self.zoom_level)
        else:
            self._render_preview_at_zoom()

    def _render_preview_at_zoom(self):
        """Re-render the stored raw preview image at the current zoom level."""
        if self._preview_raw_img is None:
            return

        try:
            canvas_width = self.preview_canvas.winfo_width()
            canvas_height = self.preview_canvas.winfo_height()
            if canvas_width <= 1:
                canvas_width = 600
            if canvas_height <= 1:
                canvas_height = 300

            img_width, img_height = self._preview_raw_img.size

            # Base scale: fit to canvas
            base_scale = min(canvas_width / img_width, canvas_height / img_height) * 0.95
            scale = base_scale * self.zoom_level

            new_width = max(1, int(img_width * scale))
            new_height = max(1, int(img_height * scale))

            resized = self._preview_raw_img.resize((new_width, new_height), Image.Resampling.LANCZOS)
            self.preview_image = ImageTk.PhotoImage(resized)

            self.preview_canvas.delete("all")

            if self.zoom_level > 1.0:
                # Enable scrolling for zoomed images
                self.preview_canvas.config(scrollregion=(0, 0, new_width, new_height))
                self.preview_canvas.create_image(new_width // 2, new_height // 2,
                                                 image=self.preview_image, anchor=tk.CENTER)
            else:
                # Reset scroll region to canvas size when fitting
                self.preview_canvas.config(scrollregion=(0, 0, canvas_width, canvas_height))
                self.preview_canvas.create_image(canvas_width // 2, canvas_height // 2,
                                                 image=self.preview_image, anchor=tk.CENTER)
        except Exception as error:
            # Windowed .exe has no console, so a print() would be lost.
            # Route to the rotating log file like all other diagnostics.
            crash_summary = diagnostics.safe_summary(error)
            self.logger.error("Zoom render failed: %s", crash_summary)

    def on_field_selected(self, event):
        """Handle field selection in Tab 1 - show visual preview.

        Rendering is non-blocking: dispatched to PreviewRenderer which
        runs PIL work on a background thread and delivers results via
        root.after().
        """
        if (not self.analyzed_fields
                or not self._preview_renderer
                or not self.preview_generator
                or not self.preview_generator.doc):
            return

        selection = self.fields_tree.selection()
        if not selection:
            return

        item = selection[0]
        item_index = self.fields_tree.index(item)

        if item_index >= len(self.analyzed_fields):
            return

        field = self.analyzed_fields[item_index]

        # Reset zoom for new field
        self.zoom_level = 1.0
        self.zoom_label.config(text="100%")

        # Non-blocking: renderer handles threading + debounce
        if hasattr(self, 'preview_empty_note'):
            self.preview_empty_note.show(False)
        self._preview_renderer.request_preview(field, self.zoom_level, dpi=200)

    # Moved to generation.py; same functions under their old names.
    field_allowed_values = generation.field_allowed_values
    assign_export_columns = generation.assign_export_columns

    def export_mapping_file(self):
        """Export field mapping to Excel file with formatted worksheets.

        Creates three sheets:
        - Field Mapping: detailed reference of all PDF fields
        - Data Entry: ready-to-use data entry sheet with field names as column headers
        - Instructions: how-to guide for using the file
        All cells have wrap-text formatting applied.
        """
        if not self.analyzed_fields:
            self._notify('analyse', 'warning',
                         "There is nothing to export yet. Choose a PDF form and press "
                         "Analyse Fields first.")
            return

        template_name = self.template_name_var.get() or "template"
        suggested_filename = f"{template_name}_mapping.xlsx"

        filepath = filedialog.asksaveasfilename(
            title="Save Mapping File",
            initialdir=self.settings.templates_directory,
            initialfile=suggested_filename,
            defaultextension=".xlsx",
            filetypes=[("Excel files", "*.xlsx"), ("All files", "*.*")]
        )

        if not filepath:
            return

        try:
            from openpyxl.styles import Alignment, Font, PatternFill, Border, Side

            # Assign (and remember) a unique column per data field, so the sheet
            # the teacher fills in is exactly the sheet the app maps back.
            data_entry_cols = self.assign_export_columns()

            data = []
            for field in self.analyzed_fields:
                data.append({
                    'PDF_Field_Name': field.field_name,
                    'Excel_Column_Name': field.excel_column or '',
                    'Field_Type': field.field_type,
                    'What to type': self.field_allowed_values(field),
                    'Page': field.page,
                    'Required': 'Yes' if field.is_critical else 'No',
                    'Length': f"{field.length} chars" if field.is_combed else '-',
                    'Notes': self.generate_field_notes(field),
                })

            df = pd.DataFrame(data)
            df_data_entry = pd.DataFrame(columns=data_entry_cols)

            # Write sheets via pandas, then format with openpyxl
            with pd.ExcelWriter(filepath, engine='openpyxl') as writer:
                df.to_excel(writer, sheet_name='Field Mapping', index=False)
                df_data_entry.to_excel(writer, sheet_name='Data Entry', index=False)

                # Instructions sheet
                instructions = pd.DataFrame({
                    'Bulk PDF Generator - Field Mapping Guide': [
                        '',
                        'HOW TO USE THIS FILE:',
                        '1. Type your data into the "Data Entry" sheet — one row per person.',
                        '2. The "Field Mapping" sheet is a read-only reference. Its',
                        '   "What to type" column tells you the valid values for each field.',
                        '3. Save this file.',
                        '4. In the app, go to "3 Generate PDFs" and load this file.',
                        '   When asked which sheet to use, choose "Data Entry".',
                        '',
                        'IMPORTANT NOTES:',
                        '- Editing column names in "Field Mapping" does NOT change anything.',
                        '  To change how a column maps to a PDF field, use the app\'s',
                        '  "2 Map Fields" tab.',
                        '- Tick boxes: type Yes or No.',
                        '- Dropdowns and option buttons: use one of the listed values',
                        '  (cells with a dropdown arrow will offer them to you).',
                        '- Signature fields cannot be filled automatically — leave blank.',
                        '- Combed fields auto-split text into boxes (e.g. "John" -> J-o-h-n).',
                        '',
                        'For help: open "How it works" on the Home tab of the app',
                    ]
                })
                instructions.to_excel(writer, sheet_name='Instructions', index=False, header=False)

                wb = writer.book

                # -- Shared styles --
                wrap_align = Alignment(wrap_text=True, vertical='top')
                header_font = Font(bold=True, size=11)
                header_fill = PatternFill(start_color='E8F0FE', end_color='E8F0FE', fill_type='solid')
                thin_border = Border(
                    bottom=Side(style='thin', color='E0E0E3'),
                )

                # ── Format: Field Mapping sheet ──
                ws_map = wb['Field Mapping']
                for row in ws_map.iter_rows():
                    for cell in row:
                        cell.alignment = wrap_align
                # Bold + coloured header row
                for cell in ws_map[1]:
                    cell.font = header_font
                    cell.fill = header_fill
                    cell.border = thin_border
                # Auto-width columns (min 14, max 40)
                for col in ws_map.columns:
                    max_len = max(len(str(cell.value or '')) for cell in col)
                    adjusted = min(40, max(14, max_len + 4))
                    ws_map.column_dimensions[col[0].column_letter].width = adjusted

                # ── Format: Data Entry sheet ──
                ws_entry = wb['Data Entry']
                # Format columns as Text so leading zeros (student IDs) survive
                # and typed dates aren't converted to Excel serials. Set it on
                # the COLUMN as well as the cells — the old row-2..501 loop left
                # cohorts larger than 500 unprotected.
                from openpyxl.utils import get_column_letter
                from openpyxl.worksheet.datavalidation import DataValidation

                for c in range(1, len(data_entry_cols) + 1):
                    col_letter = get_column_letter(c)
                    ws_entry.column_dimensions[col_letter].number_format = '@'
                    for row_num in range(2, 1002):
                        ws_entry.cell(row=row_num, column=c).number_format = '@'

                # Dropdowns for fields with a fixed set of valid values, so an
                # invalid entry cannot be typed in the first place.
                data_fields = [f for f in self.analyzed_fields if f.excel_column]
                for idx, field in enumerate(data_fields, start=1):
                    if field.field_type == 'CheckBox':
                        choices = ['Yes', 'No']
                    elif field.field_type == 'RadioButton' and field.on_states:
                        choices = list(field.on_states)
                    elif field.field_type in ('ComboBox', 'ListBox') and field.options:
                        choices = list(field.options)
                    else:
                        continue

                    # Excel's inline list is comma-separated and capped at 255
                    # chars; an option containing a comma would split in two.
                    joined = ",".join(choices)
                    if len(joined) > 250 or any(',' in c or '"' in c for c in choices):
                        continue

                    letter = get_column_letter(idx)
                    dv = DataValidation(
                        type='list', formula1=f'"{joined}"', allow_blank=True,
                        showDropDown=False,
                    )
                    dv.error = f"Please choose one of: {', '.join(choices)}"
                    dv.errorTitle = "Not a valid value for this field"
                    ws_entry.add_data_validation(dv)
                    dv.add(f"{letter}2:{letter}1001")
                # Apply wrap text to ALL cells (headers + 50 empty rows for data entry)
                for r in range(1, 52):
                    for c in range(1, len(data_entry_cols) + 1):
                        cell = ws_entry.cell(row=r, column=c)
                        cell.alignment = wrap_align
                # Bold + coloured header row with vertical centering
                header_align = Alignment(wrap_text=True, vertical='center')
                for cell in ws_entry[1]:
                    cell.font = header_font
                    cell.fill = header_fill
                    cell.border = thin_border
                    cell.alignment = header_align
                # Expand header row height so wrapped text shows on ~2 lines
                ws_entry.row_dimensions[1].height = 36
                # Set column widths (min 16 based on header text)
                for idx, col_name in enumerate(data_entry_cols, 1):
                    width = min(30, max(16, len(col_name) + 4))
                    ws_entry.column_dimensions[ws_entry.cell(row=1, column=idx).column_letter].width = width
                # Freeze header row so it stays visible during scrolling
                ws_entry.freeze_panes = 'A2'

                # ── Format: Instructions sheet ──
                ws_instr = wb['Instructions']
                for row in ws_instr.iter_rows():
                    for cell in row:
                        cell.alignment = wrap_align
                ws_instr.column_dimensions['A'].width = 80

                # ── About sheet ──
                ws_about = wb.create_sheet(title='About')

                about_rows = [
                    ('Bulk PDF Generator', 'title'),
                    ('Generate filled PDFs from spreadsheet data', 'subtitle'),
                    ('', None),
                    ('PURPOSE', 'heading'),
                    (
                        'Designed to take the pain out of complicated, repetitive PDF form-filling '
                        'tasks in schools — turning hours of manual data entry into a single click, '
                        'so staff can focus on the work that actually matters.',
                        'body'
                    ),
                    ('', None),
                    ('DEVELOPER', 'heading'),
                    ('Dave Armstrong', 'name'),
                    ('For educators and school leaders', 'body'),
                    ('', None),
                    ('CONTACT', 'heading'),
                    ('Email:   Dave.Armstrong@education.vic.gov.au', 'body'),
                    ('GitHub:  github.com/mrdavearms/bulk-pdf-extractor-and-generator', 'body'),
                    ('', None),
                    ('DISCLAIMER', 'heading'),
                    (
                        'This is a Principal-developed tool shared in good faith. '
                        'Always review all generated outputs before use.',
                        'body'
                    ),
                    ('', None),
                    (f'Version: {self._version_line(self._build_info)}', 'muted'),
                ]

                title_font   = Font(bold=True, size=18, color='1D1D1F')
                subtitle_fnt = Font(size=11, color='6E6E73')
                heading_font = Font(bold=True, size=11, color='4C8BF5')
                body_font    = Font(size=11, color='1D1D1F')
                name_font    = Font(bold=True, size=14, color='1D1D1F')
                muted_font   = Font(size=9, color='AEAEB2')
                cell_align   = Alignment(wrap_text=True, vertical='top')

                font_map = {
                    'title':    title_font,
                    'subtitle': subtitle_fnt,
                    'heading':  heading_font,
                    'body':     body_font,
                    'name':     name_font,
                    'muted':    muted_font,
                    None:       body_font,
                }

                for r_idx, (text, style_key) in enumerate(about_rows, start=1):
                    cell = ws_about.cell(row=r_idx, column=1, value=text)
                    cell.font = font_map.get(style_key, body_font)
                    cell.alignment = cell_align

                ws_about.column_dimensions['A'].width = 72
                # Row heights: title tall, headings medium, body auto via wrap
                ws_about.row_dimensions[1].height = 30   # title
                ws_about.row_dimensions[2].height = 18   # subtitle
                for r_idx, (_, style_key) in enumerate(about_rows, start=1):
                    if style_key == 'body':
                        ws_about.row_dimensions[r_idx].height = 42

            # assign_export_columns() wrote the chosen headers onto the fields —
            # show them in the mapping tab so the two never disagree.
            self._refresh_tab2_mappings()
            self.update_status(f"Mapping file saved: {os.path.basename(filepath)}", 'success')
            self._notify('analyse', 'success',
                         f"The mapping file was saved as {os.path.basename(filepath)}.")

        except Exception as e:
            crash_summary = diagnostics.safe_summary(e)
            self.logger.error("Export mapping failed: %s", crash_summary)
            self._notify(
                'analyse', 'error',
                "The mapping file could not be saved. If a file with that name is "
                "open in Excel, close it and try again, or save it somewhere else.")

    def smart_guess_excel_column(self, pdf_field_name: str) -> str:
        """Normalise a PDF field name for matching against Excel columns.

        Converts underscores to spaces so that PDF field names like
        'First_Name' can match Excel columns named 'First Name'.
        """
        return pdf_field_name.replace('_', ' ')

    def generate_field_notes(self, field: PDFField) -> str:
        """Generate helpful notes for a field."""
        notes = []

        if field.is_critical:
            notes.append('Critical field')
        if field.field_type == 'Text-Combed' and field.is_combed:
            notes.append('Splits into character boxes')

        return ', '.join(notes) if notes else ''

    def save_template_config(self):
        """Save template configuration to JSON."""
        if not self.analyzed_fields:
            self._notify('analyse', 'warning',
                         "There is nothing to save yet. Choose a PDF form and press "
                         "Analyse Fields first.")
            return

        # The fields and the PDF saved together must be the same form's.
        chosen = self.pdf_template_path.get()
        if self._pdf_needs_analysis(chosen):
            self._notify('analyse', 'warning',
                         "The template was not saved: the fields below are from "
                         f"{os.path.basename(self._analyzed_pdf_path)}, not from "
                         f"{os.path.basename(chosen) or 'the form chosen now'}. "
                         "Press Analyse Fields, then save.")
            return

        template_name = self.template_name_var.get()
        if not template_name:
            self._notify('analyse', 'warning',
                         "This template has no name. Press Analyse Fields again and "
                         "give it one, then save.")
            return

        try:
            # Create config
            field_stats = {}
            for field in self.analyzed_fields:
                key = field.field_type.lower().replace('-', '_').replace(' ', '_')
                field_stats[key] = field_stats.get(key, 0) + 1

            # Collect per-field data types for persistence (save all types
            # so that explicit 'text' choices override smart-guess defaults)
            field_data_types = {f.field_name: f.data_type for f in self.analyzed_fields}

            # Collect field type overrides (only save single-field combed overrides)
            field_type_overrides = {}
            for f in self.analyzed_fields:
                if f.is_combed and not f.combed_fields:
                    # Single-field combed (user-marked or MaxLen-detected)
                    field_type_overrides[f.field_name] = {
                        'field_type': f.field_type,
                        'length': f.length,
                    }

            # Collect explicit field→Excel column mappings set in Tab 2
            field_excel_columns = {
                f.field_name: f.excel_column
                for f in self.analyzed_fields
                if f.excel_column is not None
            }

            # Never outside the templates folder, and never over another template.
            typed_name = template_name
            template_name, config_path = generation.template_save_target(
                self.settings.templates_directory, typed_name,
                open_name=self.current_template.template_name if self.current_template else None,
                open_path=self._open_template_path if self.current_template else None)

            config = TemplateConfig(
                template_name=template_name,
                pdf_filename=os.path.basename(self.pdf_template_path.get()),
                pdf_path=self.pdf_template_path.get(),
                created_date=datetime.now().isoformat(),
                last_used=datetime.now().isoformat(),
                total_fields=len(self.analyzed_fields),
                field_types=field_stats,
                mapping_file=f"{template_name}_mapping.xlsx",
                use_auto_matching=True,
                critical_fields=self.critical_fields_list,
                field_data_types=field_data_types,
                field_type_overrides=field_type_overrides,
                field_excel_columns=field_excel_columns,
                notes="",
                version="2.0"
            )

            # Save to file
            config.save_to_file(config_path)

            self.current_template = config
            self._open_template_path = config_path

            kept_note = ""
            if template_name != typed_name:
                # The new name is the one in use now, so Save updates this file.
                self.template_name_var.set(template_name)
                self.header_status.config(text=f"Template: {template_name}")
                self.status_template.config(text=template_name)
                kept_note = (f" There was already a template called "
                             f"{generation.clean_template_name(typed_name)}, and it has "
                             f"not been changed.")

            # Note if custom mappings were included
            mapping_note = ""
            if field_excel_columns:
                mapping_note = ", with your column mappings"
            self._notify(
                'analyse', 'success',
                f"The template was saved as {os.path.basename(config_path)}{mapping_note}."
                f"{kept_note}")

            # Refresh recent templates
            self.populate_recent_templates()

        except Exception as e:
            crash_summary = diagnostics.safe_summary(e)
            self.logger.error("Save template failed: %s", crash_summary)
            self._notify(
                'analyse', 'error',
                "The template could not be saved. Check that the templates folder "
                "can be written to, then try again.")

    # ========== TAB 2: MAP FIELDS ==========

    def setup_tab2_mapping(self):
        """Setup Tab 2: Field Mapping — live editor for PDF field → Excel column mappings."""
        tab = self.tab2
        C = COLORS

        container = ttk.Frame(tab, padding=str(SPACING['page_padding']))
        container.pack(fill=tk.BOTH, expand=True)

        # (A banner used to sit here and say what the strip at the foot of the
        # tab also said. The strip is the one place this tab speaks.)

        # ── One card: which spreadsheet, how many matched, then the list ──
        # (The spreadsheet's name had a card of its own; on a 768px laptop
        # that left room for one row of the list.)
        mappings_inner = self.create_section(
            container,
            "Match fields to columns",
            subtitle="Each field on the form is filled from the spreadsheet column chosen beside it.",
            expand=True,
        )

        summary_row = tk.Frame(mappings_inner, bg=C['bg_surface'])
        summary_row.pack(fill=tk.X, pady=(0, SPACING['element_gap']))

        self._tab2_file_label = tk.Label(
            summary_row,
            text=self._MAP_NO_SPREADSHEET,
            font=font(10),
            fg=C['text_secondary'],
            bg=C['bg_surface'],
            anchor='e',
        )
        self._tab2_file_label.pack(side=tk.RIGHT, padx=(SPACE_LG, 0))

        # Status line (updated by _update_mapping_status)
        self._tab2_status_label = tk.Label(
            summary_row,
            text="",
            font=font(10),
            fg=C['text_secondary'],
            bg=C['bg_surface'],
            anchor='w',
            justify='left',
            width=1,
        )
        wrap_to_width(self._tab2_status_label).pack(side=tk.LEFT, fill=tk.X, expand=True)

        # Column header row
        header_frame = tk.Frame(mappings_inner, bg=C['bg_surface'])
        header_frame.pack(fill=tk.X, pady=(0, 4))
        # The same widths, in characters, as the rows built in
        # _refresh_tab2_mappings, so each heading sits over its column.
        tk.Label(header_frame, text="Form field", font=font(10, 'bold'),
                 fg=C['text_secondary'], bg=C['bg_surface'],
                 width=self._MAP_FIELD_CHARS, anchor='w').pack(side=tk.LEFT)
        # The dropdown is a little wider than its character count: measure one.
        probe = ttk.Combobox(header_frame, width=self._MAP_COLUMN_CHARS)
        column_width = probe.winfo_reqwidth()
        probe.destroy()
        column_heading = tk.Frame(header_frame, bg=C['bg_surface'], width=column_width, height=1)
        column_heading.pack(side=tk.LEFT, padx=(8, 0), fill=tk.Y)
        column_heading.pack_propagate(False)
        tk.Label(column_heading, text="Spreadsheet column", font=font(10, 'bold'),
                 fg=C['text_secondary'], bg=C['bg_surface'], anchor='w').pack(fill=tk.BOTH, expand=True)
        tk.Label(header_frame, text="Status", font=font(10, 'bold'),
                 fg=C['text_secondary'], bg=C['bg_surface'],
                 width=self._MAP_STATUS_CHARS, anchor='w').pack(side=tk.LEFT, padx=(8, 0))
        tk.Label(header_frame, text="Note", font=font(10, 'bold'),
                 fg=C['text_secondary'], bg=C['bg_surface'], anchor='w').pack(side=tk.LEFT, padx=(8, 0), fill=tk.X, expand=True)

        # Thin separator
        tk.Frame(mappings_inner, bg=C['border_subtle'], height=1).pack(fill=tk.X, pady=(0, 8))

        # Scrollable frame that holds the per-field rows
        scroll = ScrollableFrame(mappings_inner)
        # This list sits inside a white card, not on the page.
        scroll.configure(style='Card.TFrame')
        scroll.canvas.configure(bg=C['bg_surface'])
        scroll.scrollable_frame.configure(style='Card.TFrame')
        scroll.pack(fill=tk.BOTH, expand=True)
        self._tab2_mapping_frame = scroll.scrollable_frame

        # ── Pinned below the scrolling body, as on the other two tabs ──
        # What just happened on this tab, where a message box used to open.
        self.status_strip_map = StatusStrip(self.tab2_actions)
        self.status_strip_map.pack(fill=tk.X, pady=(0, 8))
        self._notify('map', 'info', self._MAP_EMPTY_NO_FORM)

        btn_frame = tk.Frame(self.tab2_actions, bg=C['bg_base'])
        btn_frame.pack(fill=tk.X)

        self._tab2_auto_btn = ttk.Button(
            btn_frame,
            text="Auto-Map All",
            command=self.auto_map_all_tab2,
            bootstyle='outline-primary',
            state=tk.DISABLED,
        )
        self._tab2_auto_btn.pack(side=tk.LEFT, padx=(0, 8))

        self._tab2_clear_btn = ttk.Button(
            btn_frame,
            text="Clear All Mappings",
            command=self._clear_all_mappings,
            bootstyle='outline-primary',
            state=tk.DISABLED,
        )
        self._tab2_clear_btn.pack(side=tk.LEFT)

    # ── Tab 2 helper methods ───────────────────────────────────────────────

    # Column widths in characters, shared by the heading row and every row.
    _MAP_FIELD_CHARS = 24
    _MAP_COLUMN_CHARS = 24
    _MAP_STATUS_CHARS = 11      # "Not matched"
    # What the tab says while it has nothing to list.
    _MAP_NO_SPREADSHEET = "No spreadsheet loaded yet"
    _MAP_EMPTY_NO_FORM = ("The form's fields will be listed here. Start on the Analyse Form "
                          "tab: choose a PDF form and press Analyse Fields.")
    _MAP_EMPTY_NO_DATA = ("The form is analysed. Its fields will be listed here once your "
                          "spreadsheet is loaded on the Generate PDFs tab.")

    def _refresh_tab2_mappings(self):
        """Rebuild the Tab 2 mapping rows from current analyzed_fields and df columns.

        Safe to call at any time; handles all partial-state combinations gracefully.
        """
        # Guard: widgets may not exist yet if called before setup_ui completes
        if self._tab2_status_label is None:
            return

        C = COLORS

        # Update the data-file label
        excel_path = self.excel_file_path.get()
        if excel_path and self.df is not None:
            self._tab2_file_label.config(
                text=f"Spreadsheet: {elide(os.path.basename(excel_path), 44)}")
        else:
            self._tab2_file_label.config(text=self._MAP_NO_SPREADSHEET)

        # Case 1: No PDF analyzed yet
        if not self.analyzed_fields:
            self._tab2_status_label.config(text='', fg=C['text_secondary'])
            self._notify('map', 'info', self._MAP_EMPTY_NO_FORM)
            self._clear_mapping_rows()
            self._set_mapping_buttons(enabled=False)
            return

        # Case 2: PDF analyzed but no Excel loaded
        if self.df is None:
            self._tab2_status_label.config(text='', fg=C['text_secondary'])
            self._notify('map', 'info', self._MAP_EMPTY_NO_DATA)
            self._clear_mapping_rows()
            self._set_mapping_buttons(enabled=False)
            return

        # Case 3: Both available — build or update the mapping rows
        col_list = sorted(self.df.columns.tolist())
        column_options = ["-- not mapped --"] + col_list
        col_set = set(self.df.columns.tolist())

        # Check if we can update in-place (same fields in same order)
        current_field_names = [f.field_name for f in self.analyzed_fields]
        can_update_inplace = (
            hasattr(self, '_mapping_rows')
            and self._mapping_rows
            and len(self._mapping_rows) == len(self.analyzed_fields)
            and [r['field_name'] for r in self._mapping_rows] == current_field_names
        )

        if can_update_inplace:
            # In-place update: just update combobox values and status labels
            for i, field in enumerate(self.analyzed_fields):
                row_data = self._mapping_rows[i]
                combo = row_data['combo']
                status_lbl = row_data['status_lbl']
                hint_lbl = row_data['hint_lbl']

                # Update combobox options
                combo['values'] = column_options

                # Determine current value
                if field.excel_column and field.excel_column in col_set:
                    combo.set(field.excel_column)
                else:
                    field.excel_column = None
                    combo.set("-- not mapped --")

                # Update status and hint
                mapped = (field.excel_column is not None)
                status_lbl.config(
                    text="Matched" if mapped else "Not matched",
                    fg=C['success'] if mapped else C['text_tertiary'],
                )
                if mapped:
                    was_auto = getattr(field, '_auto_mapped', False)
                    hint_lbl.config(
                        text="by name" if was_auto else "chosen by you",
                        fg=C['text_secondary'],
                    )
                elif CRYPTIC_FIELD_RE.match(field.field_name):
                    hint_lbl.config(text="Check the preview: unclear field name", fg=C['warning'])
                else:
                    hint_lbl.config(text="Will be left blank", fg=C['text_secondary'])

                self._tab2_combos[field.field_name] = (combo, status_lbl)
        else:
            # Full rebuild (field count or names changed)
            self._clear_mapping_rows()
            self._tab2_combos.clear()
            self._mapping_rows = []

            for field in self.analyzed_fields:
                row = tk.Frame(self._tab2_mapping_frame, bg=C['bg_surface'])
                row.pack(fill=tk.X, pady=4)

                # PDF field name label. A long name is shortened in the
                # middle; the whole name shows when the pointer rests on it.
                name_lbl = tk.Label(
                    row,
                    text=elide(field.field_name, self._MAP_FIELD_CHARS + 4),
                    font=font(10),
                    fg=C['text_primary'],
                    bg=C['bg_surface'],
                    width=self._MAP_FIELD_CHARS,
                    anchor='w',
                )
                name_lbl.pack(side=tk.LEFT)
                if len(field.field_name) > self._MAP_FIELD_CHARS:
                    Tooltip(name_lbl, field.field_name)

                # Determine initial combobox value
                if field.excel_column and field.excel_column in col_set:
                    initial = field.excel_column
                else:
                    field.excel_column = None
                    initial = "-- not mapped --"

                combo = ttk.Combobox(
                    row,
                    values=column_options,
                    state="readonly",
                    width=self._MAP_COLUMN_CHARS,   # a row still fits 1000px at 150%
                )
                combo.set(initial)
                combo.pack(side=tk.LEFT, padx=(8, 0))

                # Status icon label
                mapped = (initial != "-- not mapped --")
                status_lbl = tk.Label(
                    row,
                    text="Matched" if mapped else "Not matched",
                    font=font(10),
                    fg=C['success'] if mapped else C['text_tertiary'],
                    bg=C['bg_surface'],
                    width=self._MAP_STATUS_CHARS,
                    anchor='w',
                )
                status_lbl.pack(side=tk.LEFT, padx=(8, 0))

                # Diagnostic hint label
                if mapped:
                    was_auto = getattr(field, '_auto_mapped', False)
                    hint_text = "by name" if was_auto else "chosen by you"
                    hint_colour = C['text_secondary']
                elif CRYPTIC_FIELD_RE.match(field.field_name):
                    hint_text = "Check the preview: unclear field name"
                    hint_colour = C['warning']
                else:
                    hint_text = "Will be left blank"
                    hint_colour = C['text_secondary']

                hint_lbl = tk.Label(
                    row,
                    text=hint_text,
                    font=font(10),
                    fg=hint_colour,
                    bg=C['bg_surface'],
                    width=1,
                    anchor='w',
                    justify='left',
                )
                # Take whatever width is left and wrap there: a fixed 30
                # characters pushed the row past a 1000px window at 125%.
                hint_lbl.pack(side=tk.LEFT, padx=(8, 0), fill=tk.X, expand=True)
                hint_lbl.bind('<Configure>', lambda e: e.widget.configure(wraplength=e.width)
                              if str(e.widget.cget('wraplength')) != str(e.width) else None)

                self._tab2_combos[field.field_name] = (combo, status_lbl)
                self._mapping_rows.append({
                    'field_name': field.field_name,
                    'row': row,
                    'combo': combo,
                    'status_lbl': status_lbl,
                    'hint_lbl': hint_lbl,
                })

                # Bind selection event (use default arg to capture loop variable)
                combo.bind(
                    '<<ComboboxSelected>>',
                    lambda e, fn=field.field_name, cb=combo, sl=status_lbl:
                        self._on_mapping_changed(fn, cb, sl),
                )

        self._update_mapping_status()
        self._set_mapping_buttons(enabled=True)

    def _unmatched_names(self):
        """The fields with no column: up to three names, then "and N more"."""
        names = [elide(f.field_name, 40) for f in self.analyzed_fields
                 if f.excel_column is None]
        shown = ", ".join(names[:3])
        if len(names) > 3:
            shown += f" and {len(names) - 3} more"
        return shown

    def _say_mapping_state(self):
        """Put the state of the matching in this tab's strip.

        The strip is the only place the Map tab speaks (a banner at the top
        used to repeat it). Amber is kept for when nothing matched at all:
        a few fields left blank is common and is not a fault.
        """
        total = len(self.analyzed_fields)
        mapped = sum(1 for f in self.analyzed_fields if f.excel_column is not None)
        if mapped == total:
            self._notify('map', 'success', f"All {total} fields are matched to a column.")
        elif mapped == 0:
            self._notify('map', 'warning',
                         "No field matched a column by name. Choose a column for each one, "
                         "or it will be left blank on the PDF.")
        else:
            unmatched = total - mapped
            self._notify(
                'map', 'info',
                f"{unmatched} {'field has' if unmatched == 1 else 'fields have'} no column "
                f"and will be left blank on the PDF. Not matched: "
                f"{self._unmatched_names()}. Choose a column beside "
                f"{'it' if unmatched == 1 else 'them'} if that is not what you want.")

    def _clear_mapping_rows(self):
        """Destroy all child widgets inside the mapping scroll frame."""
        if self._tab2_mapping_frame is None:
            return
        for widget in self._tab2_mapping_frame.winfo_children():
            widget.destroy()
        if hasattr(self, '_mapping_rows'):
            self._mapping_rows = []

    def _set_mapping_buttons(self, enabled: bool):
        """Enable or disable the Auto-Map and Clear All buttons."""
        state = tk.NORMAL if enabled else tk.DISABLED
        if self._tab2_auto_btn:
            self._tab2_auto_btn.config(state=state)
        if self._tab2_clear_btn:
            self._tab2_clear_btn.config(state=state)

    def _on_mapping_changed(self, field_name: str, combo: ttk.Combobox, status_lbl: tk.Label):
        """Handle user changing a field mapping dropdown."""
        val = combo.get()
        for field in self.analyzed_fields:
            if field.field_name == field_name:
                field.excel_column = None if val == "-- not mapped --" else val
                field._auto_mapped = False  # User made a manual choice
                break
        mapped = (val != "-- not mapped --")
        status_lbl.config(
            text="Matched" if mapped else "Not matched",
            fg=COLORS['success'] if mapped else COLORS['text_tertiary'],
        )
        self._update_mapping_status()
        self._mapping_edited()

    def _auto_map_fields(self, overwrite: bool = False):
        """Fill in field→column mappings by matching names.

        By default this only fills fields that have NO mapping yet. It used to
        overwrite every field on every data load, so a teacher who set a
        mapping by hand in Tab 2 lost it the moment they re-loaded a corrected
        spreadsheet — and every PDF was then filled from the wrong column.

        Pass overwrite=True only from an explicit user action (the Auto-Map
        button), never from a load.
        """
        if self.df is None or not self.analyzed_fields:
            return

        column_lower = {col.lower(): col for col in self.df.columns}

        for field in self.analyzed_fields:
            if field.excel_column and not overwrite:
                continue  # the user (or a saved template) already decided this

            matched = False
            # Try smart-guess name first, then underscore-stripped field name, then direct
            guess = self.smart_guess_excel_column(field.field_name)
            if guess.lower() in column_lower:
                field.excel_column = column_lower[guess.lower()]
                matched = True
            elif field.field_name.replace('_', ' ').lower() in column_lower:
                field.excel_column = column_lower[field.field_name.replace('_', ' ').lower()]
                matched = True
            elif field.field_name.lower() in column_lower:
                field.excel_column = column_lower[field.field_name.lower()]
                matched = True

            if matched:
                field._auto_mapped = True

        self._refresh_tab2_mappings()

    def auto_map_all_tab2(self):
        """The "Auto-Map All" button: match every field again by name."""
        self._auto_map_fields(overwrite=True)
        self._mapping_edited()
        total = len(self.analyzed_fields)
        mapped = sum(1 for f in self.analyzed_fields if f.excel_column)
        if mapped == total:
            self._notify('map', 'success',
                         f"Matched all {total} fields to a column by name.")
        else:
            them = 'it' if total - mapped == 1 else 'them'
            self._notify(
                'map', 'info' if mapped else 'warning',
                f"Matched {mapped} of {total} fields to a column by name. Not matched: "
                f"{self._unmatched_names()}. Choose a column for {them}, or leave "
                f"{them} blank on the PDF.")

    def _clear_all_mappings(self):
        """Reset all field→Excel column mappings to unset."""
        for field in self.analyzed_fields:
            field.excel_column = None
        self._refresh_tab2_mappings()
        self._mapping_edited()
        self._notify('map', 'info',
                     "All mappings were cleared. Press Auto-Map All to match them "
                     "again by name.")

    def _update_mapping_status(self):
        """Update the 'X of Y fields mapped' status label in Tab 2."""
        if self._tab2_status_label is None or not self.analyzed_fields:
            return
        total = len(self.analyzed_fields)
        mapped = sum(1 for f in self.analyzed_fields if f.excel_column is not None)
        self._tab2_status_label.config(
            text=f"{mapped} of {total} fields matched.", fg=COLORS['text_secondary'])
        self._say_mapping_state()

    # ========== TAB 3: GENERATE PDFs (From original app) ==========

    def setup_tab3_generate(self):
        """Setup Tab 3: PDF Generation (original functionality)."""
        tab = self.tab3

        container = ttk.Frame(tab, padding=str(SPACING['page_padding']))
        container.pack(fill=tk.BOTH, expand=True)

        # Saved-template row. (A "Template:" dropdown used to sit here; it
        # was never filled or read.)
        template_frame = tk.Frame(container, bg=COLORS['bg_base'])
        template_frame.pack(fill=tk.X, pady=(0, 8))

        ttk.Button(template_frame, text="Load a saved template...", command=self.change_template_tab3, bootstyle='outline-primary').pack(side=tk.LEFT, padx=(0, 8))

        # Own row: on the template row it widened the page past a 1000px window.
        # Plain grey: it is a hint, not a result, so it does not use a status colour.
        self.matching_status_label = ttk.Label(container, text="Columns are matched to the form's fields by name. Use the Map Fields tab to change a match.", style='Secondary.TLabel')
        self.matching_status_label.configure(width=1)   # wrap, never widen the page
        self.matching_status_label.pack(fill=tk.X, pady=(0, SPACING['section_gap']))
        wrap_to_width(self.matching_status_label)

        # File Selection section
        file_inner = self.create_section(container, "Choose the files")

        # PDF Template selection
        pdf_row = tk.Frame(file_inner, bg=COLORS['bg_surface'])
        pdf_row.pack(fill=tk.X, pady=(0, SPACING['element_gap']))
        tk.Label(pdf_row, text="PDF form:", width=18, anchor=tk.W,
                 font=font(11), fg=COLORS['text_primary'], bg=COLORS['bg_surface']).pack(side=tk.LEFT)
        self.pdf_entry_tab3 = PathEntry(pdf_row, self.pdf_template_path, width=20)
        self.pdf_entry_tab3.pack(side=tk.LEFT, padx=(0, 8), fill=tk.X, expand=True)
        ttk.Button(pdf_row, text="Browse...", command=self.select_pdf_tab3, width=10, bootstyle='outline-primary').pack(side=tk.LEFT)

        # Excel file selection
        excel_row = tk.Frame(file_inner, bg=COLORS['bg_surface'])
        excel_row.pack(fill=tk.X, pady=(0, SPACING['element_gap']))
        tk.Label(excel_row, text="Spreadsheet:", width=18, anchor=tk.W,
                 font=font(11), fg=COLORS['text_primary'], bg=COLORS['bg_surface']).pack(side=tk.LEFT)
        self.excel_entry_tab3 = PathEntry(excel_row, self.excel_file_path, width=20)
        self.excel_entry_tab3.pack(side=tk.LEFT, padx=(0, 8), fill=tk.X, expand=True)
        ttk.Button(excel_row, text="Browse...", command=self.select_excel_tab3, width=10, bootstyle='outline-primary').pack(side=tk.LEFT)

        # Output folder selection
        output_row = tk.Frame(file_inner, bg=COLORS['bg_surface'])
        output_row.pack(fill=tk.X, pady=(0, SPACING['element_gap']))
        tk.Label(output_row, text="Output folder:", width=18, anchor=tk.W,
                 font=font(11), fg=COLORS['text_primary'], bg=COLORS['bg_surface']).pack(side=tk.LEFT)
        self.output_entry_tab3 = PathEntry(output_row, self.output_dir_path, width=20)
        self.output_entry_tab3.pack(side=tk.LEFT, padx=(0, 8), fill=tk.X, expand=True)
        ttk.Button(output_row, text="Browse...", command=self.select_output_dir_tab3, width=10, bootstyle='outline-primary').pack(side=tk.LEFT)
        wrap_to_width(tk.Label(
            file_inner, text="Leave the output folder empty to save the PDFs in a "
                             "\"Completed Applications\" folder beside your spreadsheet.",
            font=font(10), fg=COLORS['text_secondary'], bg=COLORS['bg_surface'],
            anchor=tk.W, justify=tk.LEFT, width=1)).pack(fill=tk.X)
        self._build_names_row_tab3(file_inner)
        # Return in any of the three boxes does what this card's button does.
        for entry in (self.pdf_entry_tab3, self.excel_entry_tab3, self.output_entry_tab3):
            for sequence in ('<Return>', '<KP_Enter>'):
                entry.bind(sequence, lambda e: self.load_pressed_tab3() or 'break')

        # Load button
        btn_row = tk.Frame(file_inner, bg=COLORS['bg_surface'])
        btn_row.pack(fill=tk.X, pady=(SPACING['element_gap'], 0))
        # The filled button until data is loaded; after that Generate is the
        # one filled button and this becomes the quiet outline.
        self.load_btn_tab3 = ttk.Button(btn_row, text="Load & Preview Data", command=self.load_pressed_tab3, bootstyle='primary')
        self.load_btn_tab3.pack()

        # Shown after the form was read automatically (no Analyse press):
        # the guessed field types can be checked without a pop-up appearing
        # unasked.
        self.review_types_row_tab3 = tk.Frame(file_inner, bg=COLORS['bg_surface'])
        tk.Label(self.review_types_row_tab3,
                 text="The form's fields were read automatically.",
                 font=font(10), fg=COLORS['text_secondary'],
                 bg=COLORS['bg_surface']).pack(side=tk.LEFT, padx=(0, 8))
        ttk.Button(self.review_types_row_tab3, text="Review field types",
                   command=self.review_field_types_tab3,
                   bootstyle='outline-primary').pack(side=tk.LEFT)

        # Validation section
        validation_inner = self.create_section(container, "Validation")

        # Six lines and a scrollbar: at three lines with none, eight of nine
        # warnings were out of sight.
        # The count line: how many of the selected rows are ready, and how
        # many are not. Always in view above the list.
        self.check_count_strip_tab3 = StatusStrip(validation_inner)
        self.check_count_strip_tab3.pack(side=tk.TOP, fill=tk.X, pady=(0, 8))
        self.check_count_strip_tab3.show('info', "Nothing has been checked yet.")
        validation_scroll = self._validation_scroll_tab3 = ttk.Scrollbar(
            validation_inner, orient=tk.VERTICAL)
        validation_scroll.pack(side=tk.RIGHT, fill=tk.Y)
        self.validation_text_tab3 = tk.Text(
            validation_inner, width=1, height=6, wrap=tk.WORD, state=tk.DISABLED,   # width: fills; not Tk's 80-char default
            yscrollcommand=validation_scroll.set,
            bg=COLORS['bg_input'],
            fg=COLORS['text_primary'],
            insertbackground=COLORS['text_primary'],
            selectbackground=COLORS['accent_subtle'],
            selectforeground=COLORS['text_primary'],
            relief='flat',
            borderwidth=0,
            padx=8,
            pady=8,
            font=font(10),
        )
        self.validation_text_tab3.pack(side=tk.LEFT, fill=tk.X, expand=True)
        validation_scroll.config(command=self.validation_text_tab3.yview)
        self.validation_text_tab3.tag_configure('ok', foreground=COLORS['success'])
        self.validation_text_tab3.tag_configure('check', foreground=COLORS['warning'])
        self.validation_text_tab3.tag_configure('problem', foreground=COLORS['error'])
        self.validation_text_tab3.tag_configure('note', foreground=COLORS['text_secondary'])
        self.validation_text_tab3.config(state=tk.NORMAL)
        self.validation_text_tab3.insert(
            tk.END, "Anything to fix or check in your spreadsheet will be listed here "
                    "once it is loaded.", 'note')
        self.validation_text_tab3.config(state=tk.DISABLED)
        # Keep a reference for pack_forget compatibility
        self.validation_frame_tab3 = validation_inner.master.master

        # Selection Controls
        selection_frame = tk.Frame(container, bg=COLORS['bg_base'])
        selection_frame.pack(fill=tk.X, pady=(0, SPACING['element_gap']))

        tk.Label(selection_frame, text="Rows to include:", font=font(11),
                 fg=COLORS['text_primary'], bg=COLORS['bg_base']).pack(side=tk.LEFT)

        ttk.Button(selection_frame, text="Select All", command=self.select_all_tab3, bootstyle='outline-primary').pack(side=tk.LEFT, padx=(16, 4))
        ttk.Button(selection_frame, text="Deselect All", command=self.deselect_all_tab3, bootstyle='outline-primary').pack(side=tk.LEFT, padx=(0, 4))

        self.selection_count_label_tab3 = ttk.Label(selection_frame, text="", style='Secondary.TLabel')
        self.selection_count_label_tab3.pack(side=tk.RIGHT)

        # Record Preview section
        preview_inner = self.create_section(
            container, "Rows in your spreadsheet",
            subtitle="Click a row, or press Space on it, to include it or leave it out.",
            expand=True)

        # Store the preview parent so _rebuild_preview_treeview can recreate the treeview
        self._preview_inner = preview_inner
        # Dynamic column definitions — rebuilt when data/template loads
        self._preview_columns = []  # list of PDFField objects for dynamic columns

        # Initial treeview with default columns (rebuilt dynamically on data load)
        self._build_treeview_in(preview_inner)

        # Summary label
        self.summary_label_tab3 = ttk.Label(container, text="No spreadsheet loaded yet", style='Secondary.TLabel')
        self.summary_label_tab3.pack(pady=(8, 4))

        # The status strip, progress, results and the Generate button are
        # pinned below the scrolling body so they are always on screen, even
        # on a 1366x768 laptop.

        # ── Status strip: the one place that says what just happened ──
        # Load result, validation summary, progress and the final result,
        # coloured by what the words say (success, warning, error or info).
        self.status_strip_tab3 = StatusStrip(self.tab3_actions)
        self.status_strip_tab3.pack(fill=tk.X, pady=(0, 8))
        self.results_open_btn_tab3 = ttk.Button(
            self.status_strip_tab3, text="Open Output Folder",
            command=self._open_last_output_folder,
            bootstyle='outline-primary',
        )   # packed on the right of the strip once a batch has written files
        Tooltip(self.results_open_btn_tab3,
                lambda: str(getattr(self, '_last_output_folder', None) or ''))
        self.results_summary_btn_tab3 = ttk.Button(
            self.status_strip_tab3, text="Open summary",
            command=self._open_last_summary,
            bootstyle='outline-primary',
        )   # beside it, when the batch left a run summary
        self.status_strip_label_tab3 = self.status_strip_tab3.label
        # The batch summary is the strip's text.
        self.results_summary_tab3 = self.status_strip_label_tab3

        # ── Progress row (shown only while a batch runs) ──
        self.progress_frame_tab3 = tk.Frame(self.tab3_actions, bg=COLORS['bg_base'])
        progress_row = tk.Frame(self.progress_frame_tab3, bg=COLORS['bg_base'])
        progress_row.pack(fill=tk.X, pady=(4, 4))

        self.cancel_btn_tab3 = ttk.Button(
            progress_row, text="Cancel", command=self.cancel_generation_tab3,
            bootstyle='outline-danger')
        self.cancel_btn_tab3.pack(side=tk.RIGHT, padx=(8, 0))

        self.progress_var_tab3 = tk.DoubleVar()
        self.progress_bar_tab3 = ttk.Progressbar(progress_row, variable=self.progress_var_tab3, maximum=100)
        self.progress_bar_tab3.pack(side=tk.LEFT, fill=tk.X, expand=True)

        self.progress_label_tab3 = ttk.Label(self.progress_frame_tab3, text="", style='Secondary.TLabel')
        self.progress_label_tab3.pack()

        # ── Results panel (hidden until a batch finishes) ──
        # Deliberately NOT a messagebox: on macOS a modal can open behind the
        # main window — invisible but blocking — and this fires right after a
        # long batch. It also gives teachers a record that survives a click.
        self.results_frame_tab3 = tk.Frame(self.tab3_actions, bg=COLORS['bg_surface'])

        results_inner = tk.Frame(self.results_frame_tab3, bg=COLORS['bg_surface'],
                                 padx=8, pady=8)
        results_inner.pack(fill=tk.BOTH, expand=True)

        # Five lines with a scrollbar. The panel lives in the pinned bar, so
        # its height comes straight off the scrolling body on a 768px laptop;
        # longer lists scroll inside the box.
        results_scroll = ttk.Scrollbar(results_inner, orient=tk.VERTICAL)
        results_scroll.pack(side=tk.RIGHT, fill=tk.Y)
        self.results_detail_tab3 = tk.Text(
            results_inner, width=1, height=5, wrap=tk.WORD, state=tk.DISABLED,   # width: fills; not Tk's 80-char default
            bg=COLORS['bg_input'], fg=COLORS['text_primary'],
            relief='flat', borderwidth=0, padx=8, pady=8,
            font=font(10), yscrollcommand=results_scroll.set,
        )
        self.results_detail_tab3.pack(side=tk.LEFT, fill=tk.X, expand=True)
        results_scroll.config(command=self.results_detail_tab3.yview)

        self._last_output_folder = None

        # Off by default and kept for the session only: it is not a setting.
        self.combine_var_tab3 = tk.BooleanVar(value=False)
        # The bar is the page colour, not a white card (theme.py: Page.TCheckbutton).
        self.combine_check_tab3 = ttk.Checkbutton(
            self.tab3_actions, text="Also make one combined PDF for printing",
            variable=self.combine_var_tab3, style='Page.TCheckbutton')
        self.combine_check_tab3.pack(pady=(4, 4))

        # Generate Button (large CTA)
        self.generate_btn_tab3 = ttk.Button(
            self.tab3_actions,
            text="Generate PDFs",
            command=self.start_generation_tab3,
            state=tk.DISABLED,
            bootstyle='primary',
            padding=(SPACE_XXL, SPACE_MD),
        )
        self.generate_btn_tab3.pack(pady=(4, 0))

        self._watch_spreadsheet_path_tab3()
        self._set_strip_tab3(
            'info', "Choose a form and a spreadsheet, then press Load & Preview Data.")

    # ── Generate tab: status strip and run display ──

    def _set_strip_tab3(self, kind, text, buttons=(), focus=None, primary=None):
        """Show text in the Generate tab's status strip.

        kind is 'success', 'warning', 'error' or 'info' and must match what
        the words say. buttons is a list of (label, command) for a question
        asked in the strip; any later message takes them away. primary is the
        button to fill: while it shows, the Generate button is switched off so
        there is only one filled button. The state is kept on the app as
        well, so it can be read without a window.
        """
        if self._stopped_showing:
            # A later message: the stopped run's result is old news.
            self._clear_run_display_tab3()
            if str(self._status_text).startswith('Stopped'):
                self._set_status_bar('Ready')
        self._strip_state = (kind, text)
        self._strip_buttons = tuple(buttons)
        self._strip_primary = primary
        was_confirming, self._confirming_tab3 = self._confirming_tab3, primary is not None
        if self._confirming_tab3:
            self.generate_btn_tab3.config(state=tk.DISABLED, bootstyle='outline-primary')
        elif was_confirming:
            self.generate_btn_tab3.config(bootstyle='primary')
            self.update_selection_count_tab3()
        self._place_count_line_tab3()
        if not hasattr(self, 'status_strip_tab3'):
            return   # no window (tests)
        extra = {} if primary is None else {'primary': primary}
        self.status_strip_tab3.show(kind, text, buttons, focus, **extra)

    def _place_count_line_tab3(self):
        """Show the count line under Validation only while the strip pinned
        below is saying something else, so it is never on screen twice."""
        strip = getattr(self, 'check_count_strip_tab3', None)
        if strip is None:
            return
        counts = self._check_counts
        repeated = (counts is not None and not self._check_failed
                    and self.check_count_line(*counts) in (self._strip_state or ('', ''))[1])
        if repeated:
            if strip.winfo_manager():
                strip.pack_forget()
        elif not strip.winfo_manager():
            strip.pack(side=tk.TOP, fill=tk.X, pady=(0, 8),
                       before=self._validation_scroll_tab3)

    def _set_status_bar(self, message, level='info'):
        """update_status, for code that also runs without a window."""
        if hasattr(self, 'status_label'):
            self.update_status(message, level)

    def _clear_run_display_tab3(self):
        """Take the last batch's result, progress and message off the screen.

        Run at the start of every load, so "9 PDFs created" never sits above
        "Generate PDFs for 39 Records".
        """
        self._results_showing = self._stopped_showing = False
        if not hasattr(self, 'results_frame_tab3'):
            return   # no window (tests)
        self.results_frame_tab3.pack_forget()
        self.progress_var_tab3.set(0)
        self.progress_label_tab3.config(text='')
        if hasattr(self, 'results_open_btn_tab3'):
            self.results_open_btn_tab3.pack_forget()
        if hasattr(self, 'results_summary_btn_tab3'):
            self.results_summary_btn_tab3.pack_forget()

    def _show_run_controls_tab3(self, running: bool):
        """Show the progress bar and Cancel while a batch runs; hide them after."""
        if not hasattr(self, 'progress_frame_tab3'):
            return   # no window (tests)
        if hasattr(self, 'combine_check_tab3'):
            # The choice was read when the batch began; ticking it now would do nothing.
            self.combine_check_tab3.config(state=tk.DISABLED if running else tk.NORMAL)
        if hasattr(self, 'names_entry_tab3'):
            # So were the file names.
            for widget in (self.names_entry_tab3, self.names_add_btn_tab3):
                widget.configure(state=tk.DISABLED if running else tk.NORMAL)
        if running:
            self.cancel_btn_tab3.config(state=tk.NORMAL, text="Cancel")
            self.progress_frame_tab3.pack(
                fill=tk.X, before=getattr(self, 'combine_check_tab3', self.generate_btn_tab3))
        else:
            self.progress_frame_tab3.pack_forget()

    def _show_results_panel_tab3(self, detail_text, open_folder: bool,
                                 open_summary: bool = False):
        """Put the detail list under the strip, above the Generate button."""
        # Eight lines where the window has room, five on a short laptop
        # screen; either way the list scrolls.
        self._results_showing = True
        roomy = self.root.winfo_height() >= 760
        self.results_detail_tab3.config(state=tk.NORMAL, height=8 if roomy else 5)
        self.results_detail_tab3.delete(1.0, tk.END)
        self.results_detail_tab3.insert(1.0, detail_text)
        self.results_detail_tab3.config(state=tk.DISABLED)
        if open_folder:
            self.results_open_btn_tab3.pack(side=tk.RIGHT, padx=(4, 8), pady=4)
        else:
            self.results_open_btn_tab3.pack_forget()
        if open_summary:
            self.results_summary_btn_tab3.pack(side=tk.RIGHT, padx=(8, 4), pady=4)
        else:
            self.results_summary_btn_tab3.pack_forget()
        # `before=` keeps the panel above the tick box and the Generate button —
        # a bare pack() would append it to the bottom of the tab, below the button.
        self.results_frame_tab3.pack(
            fill=tk.X, pady=(0, SPACING['element_gap']),
            before=getattr(self, 'combine_check_tab3', self.generate_btn_tab3))

    def _offer_field_type_review(self, show: bool):
        """Show or hide the inline "Review field types" line."""
        self._review_offer_tab3 = show
        if not hasattr(self, 'review_types_row_tab3'):
            return   # no window (tests)
        if show:
            self.review_types_row_tab3.pack(fill=tk.X, pady=(SPACING['element_gap'], 0))
        else:
            self.review_types_row_tab3.pack_forget()

    def _set_load_button_primary(self, primary: bool):
        """One filled button per screen: Load before data, Generate after."""
        if hasattr(self, 'load_btn_tab3'):
            self.load_btn_tab3.configure(
                bootstyle='primary' if primary else 'outline-primary')

    def _form_unusable_tab3(self, message, status):
        """The chosen form cannot be filled: say so inline and switch Generate off."""
        self._clear_analysis()
        self._notify('analyse', 'error', message)
        self.df = None
        self.selected_rows = {}
        self._load_counts = None
        self._check_counts = None
        self._check_failed = False
        self._checked_key = None
        self._check_error_rows = frozenset()
        self._row_marks = {}
        if hasattr(self, 'check_count_strip_tab3'):
            self.check_count_strip_tab3.show('info', "Nothing has been checked yet.")
        self._offer_field_type_review(False)
        if hasattr(self, 'tree_tab3'):
            for item in self.tree_tab3.get_children():
                self.tree_tab3.delete(item)
        if hasattr(self, 'rows_empty_note'):
            self.rows_empty_note.show(True)
        if hasattr(self, 'selection_count_label_tab3'):
            self.update_selection_count_tab3()
        else:
            self.generate_btn_tab3.config(state=tk.DISABLED)
        if hasattr(self, 'summary_label_tab3'):
            self.summary_label_tab3.config(text="No spreadsheet loaded yet")
        self._set_load_button_primary(True)
        self._set_strip_tab3('error', message)
        self._set_status_bar(status, 'error')

    def _load_failed_tab3(self, message):
        """A load that changed nothing: say why, and what is still on screen."""
        if self.df is not None:
            message += " The rows loaded earlier are still listed"
            if self.selected_rows:
                selected = sum(1 for item in self.selected_rows.values() if item['selected'])
                message += f": {selected} of {len(self.selected_rows)} selected"
            message += "."
        self._set_strip_tab3('error', message)
        self._set_status_bar("Nothing new was loaded", 'error')

    def _show_load_summary_tab3(self):
        """Say in the strip and the status bar what the last load found."""
        # A very long file name is shortened so the strip keeps to a line or two.
        name = elide(os.path.basename(self.excel_file_path.get()), 60)
        if self._load_counts is None:
            rows = len(self.df) if self.df is not None else 0
        else:
            rows = self._load_counts[0]
        loaded = f"Loaded {rows} {'row' if rows == 1 else 'rows'} from {name}"
        kind, checked = self._check_summary_tab3()
        text = f"{loaded}. {checked}".rstrip()
        self._set_strip_tab3(kind, text)
        self._load_line = loaded
        self._say_load_line(kind)

    def _say_load_line(self, check_kind):
        """The load line in the status bar. Rows to fix are something to
        check, not a failed load, so it is never red."""
        self._set_status_bar(
            self._load_line, 'warning' if check_kind in ('warning', 'error') else 'info')

    @staticmethod
    def check_count_line(ready, problems, to_check):
        """The count line for the check before generating."""
        if not (ready or problems or to_check):
            return "No rows are selected."
        parts = [f"{ready} {'row' if ready == 1 else 'rows'} ready."]
        if problems == 1:
            parts.append("1 row has a problem that will change what is printed.")
        elif problems:
            parts.append(f"{problems} rows have problems that will change what is printed.")
        if to_check == 1:
            parts.append("1 row has something to check.")
        elif to_check:
            parts.append(f"{to_check} rows have something to check.")
        return " ".join(parts)

    _CHECK_FAILED = "The check could not run, so no row has been checked."

    def _check_summary_tab3(self):
        """(kind, text) for the strip: the count line and any notes.

        kind follows the content: a problem that changes what is printed is
        'error', anything to check is 'warning', a clean check is 'success'.
        Fields left blank because no column matched them are common and are
        not a fault: on their own they make the strip 'info', never amber.
        """
        blanks = self._blank_fields_noted
        notes = self._validation_notes - (1 if blanks else 0)
        if self._check_failed:
            text, problems, to_check = self._CHECK_FAILED, 0, 1
        elif self._check_counts is None:    # nothing has been checked
            text, problems, to_check = "", 0, 0
        else:
            ready, problems, to_check = self._check_counts
            text = self.check_count_line(ready, problems, to_check)
            if not (ready or problems or to_check):
                to_check = 1                # "No rows are selected." is not good news
        if notes:
            text += (" Read the note under Validation." if notes == 1
                     else f" Read the {notes} notes under Validation.")
        elif blanks and text and not (problems or to_check):
            # Said only when it is the one thing to say: with rows to fix the
            # strip is long enough, and the fields are named under Validation.
            text += (" 1 field has no column and stays blank." if blanks == 1
                     else f" {blanks} fields have no column and stay blank.")
        kind = ('error' if problems else 'warning' if (to_check or notes)
                else 'info' if blanks else 'success')
        return kind, text.strip()

    def _show_check_summary_tab3(self):
        """Put the check's count line in the strip."""
        self._set_strip_tab3(*self._check_summary_tab3())

    # ── Generate tab: what the PDFs are called ──

    def _build_names_row_tab3(self, parent):
        """The file name pattern: one box, the headings to add, one preview line."""
        self._pattern_kept = self.settings.filename_pattern
        self.names_pattern_var = tk.StringVar(value=self._pattern_kept)
        row = tk.Frame(parent, bg=COLORS['bg_surface'])
        row.pack(fill=tk.X, pady=(SPACING['element_gap'], 0))
        tk.Label(row, text="File names:", width=18, anchor=tk.W,
                 font=font(11), fg=COLORS['text_primary'], bg=COLORS['bg_surface']).pack(side=tk.LEFT)
        self.names_entry_tab3 = ttk.Entry(row, textvariable=self.names_pattern_var, width=20)
        self.names_entry_tab3.pack(side=tk.LEFT, padx=(0, 8), fill=tk.X, expand=True)
        self.names_combo_tab3 = ttk.Combobox(row, state='readonly', width=18)
        self.names_combo_tab3.pack(side=tk.LEFT, padx=(0, 8))
        self.names_add_btn_tab3 = ttk.Button(
            row, text="Add to name", command=self.add_to_file_name, bootstyle='outline-primary')
        self.names_add_btn_tab3.pack(side=tk.LEFT)
        self.names_preview_tab3 = wrap_to_width(tk.Label(
            parent, text="", font=font(10), fg=COLORS['text_secondary'],
            bg=COLORS['bg_surface'], anchor=tk.W, justify=tk.LEFT, width=1))
        self.names_preview_tab3.pack(fill=tk.X)
        for sequence in ('<Return>', '<KP_Enter>'):
            self.names_entry_tab3.bind(sequence, lambda e: self.file_names_done() or 'break')
        self.names_entry_tab3.bind('<FocusOut>', lambda e: self.file_names_done(), add='+')
        self.names_pattern_var.trace_add('write', lambda *_: self._file_names_typed())
        self._refresh_names_preview_tab3()

    def _naming_ctx(self):
        """What generation.build_output_name needs, from the app as it is now.

        Its pattern is the one typed: generation.check_pattern says whether
        it can be used.
        """
        return {
            'template_name': (self.template_name_var.get().strip()
                              or (self.current_template.template_name
                                  if self.current_template else '')
                              or 'Form'),
            'school_name': self.settings.school_name or "School",
            'school_year': self.settings.school_year or str(datetime.now().year),
            'filename_pattern': self.settings.filename_pattern,
        }

    @staticmethod
    def _pattern_problem_words(check) -> str:
        """Why a pattern cannot be used, or ''."""
        if check.problem == 'brackets':
            return "A curly bracket has no partner in your pattern"
        if check.problem == 'unknown':
            names = ', '.join(elide(name, 30) for name in check.unknown)
            return f"Your spreadsheet has no heading for {names}"
        if check.problem == 'same':
            return "Your pattern gives every row the same name"
        return ''

    def names_preview_words(self):
        """(kind, text) for the line under the file name box.

        The example is the first loaded row's name. It holds cell values: it
        goes on screen and never into app.log.
        """
        ctx = self._naming_ctx()
        rows = [] if self.df is None else (self._selected_indices_tab3() or list(self.df.index))
        check = generation.check_pattern(ctx, self.df, rows)
        problem = self._pattern_problem_words(check)
        if not rows:
            if problem:
                return 'warning', f"{problem}, so the standard names will be used."
            if check.pattern:
                return 'info', "Load a spreadsheet to see an example."
            return 'info', ("Leave empty for the standard names, or add headings from "
                            "the list to make your own.")
        first = self.df.index[0]
        critical = [f for f in self.analyzed_fields if f.is_critical]
        example = elide(generation.build_output_name(
            dict(ctx, filename_pattern=check.pattern), self.df.loc[first], first, critical)[2], 70)
        if problem:
            return 'warning', f"{problem}, so the standard names will be used: {example}"
        if check.repeats:
            return 'warning', (f"Example: {example}. Some rows share a name, so a number "
                               "such as (1) will be added to tell them apart.")
        if not check.pattern:
            return 'info', f"Standard name, for example: {example}"
        return 'info', f"Example: {example}"

    def file_name_choices(self) -> list:
        """The placeholders offered: the spreadsheet's headings, then the fixed four."""
        headings = [] if self.df is None else [
            generation.placeholder_for_column(column) for column in self.df.columns]
        fixed = ['{' + name + '}' for name in generation.FIXED_PLACEHOLDERS]
        return list(dict.fromkeys([h for h in headings if h] + fixed))

    def _schedule_names_preview_tab3(self):
        """Refresh the preview line shortly after the last key press or click:
        it names every selected row, to find any that share a name."""
        if not hasattr(self, 'names_preview_tab3'):
            return   # no window (tests)
        if self._names_preview_after is not None:
            self.root.after_cancel(self._names_preview_after)
        self._names_preview_after = self.root.after(150, self._refresh_names_preview_tab3)

    def _refresh_names_preview_tab3(self):
        self._names_preview_after = None
        if self._closing:
            return
        kind, text = self.names_preview_words()
        self.names_preview_tab3.config(
            text=text, fg=COLORS['warning' if kind == 'warning' else 'text_secondary'])
        choices = self.file_name_choices()
        self.names_combo_tab3.configure(values=choices)
        if self.names_combo_tab3.get() not in choices:
            self.names_combo_tab3.set(choices[0])

    def _file_names_typed(self):
        self.settings.filename_pattern = self.names_pattern_var.get().strip()
        self._schedule_names_preview_tab3()

    def add_to_file_name(self):
        """"Add to name": put the chosen placeholder in the box, at the cursor."""
        self.names_entry_tab3.insert(tk.INSERT, self.names_combo_tab3.get())
        self.names_entry_tab3.focus_set()

    def _keep_filename_pattern(self) -> bool:
        """Save the pattern if it has changed. True if it had.

        A pattern holds the spreadsheet's headings: it is never logged.
        """
        settings = getattr(self, 'settings', None)
        pattern = getattr(settings, 'filename_pattern', self._pattern_kept)
        if pattern == self._pattern_kept:
            return False
        self._pattern_kept = pattern
        if not self._save_settings_quietly() and not self._closing:
            self._set_status_bar(
                "File names set for this session only (settings could not be saved)", 'warning')
        return True

    def file_names_done(self):
        """The box was left, or Return pressed: save, and check the rows again,
        because rows that would share a name are listed under Validation."""
        if self._keep_filename_pattern():
            self._recheck_selection_tab3(force=True)

    def _get_preview_fields(self) -> list:
        """Return the list of PDFField objects to use as dynamic preview columns.

        Uses critical fields (up to 4); falls back to the first 3 mapped fields.
        """
        critical = [f for f in self.analyzed_fields if f.is_critical]
        if critical:
            return critical[:4]
        mapped = [f for f in self.analyzed_fields if f.excel_column]
        return mapped[:3]

    def _build_treeview_in(self, parent):
        """Create (or recreate) the preview treeview with dynamic columns."""
        # Determine dynamic columns from critical/mapped fields
        self._preview_columns = self._get_preview_fields()

        # Build column IDs
        dynamic_ids = [f'dyn_{i}' for i in range(len(self._preview_columns))]
        all_cols = ('selected', 'row') + tuple(dynamic_ids) + ('status',)

        self.tree_tab3 = ttk.Treeview(parent, columns=all_cols, show='headings', height=12)

        # Fixed columns
        self.tree_tab3.heading('selected', text='Include')
        self.tree_tab3.heading('row', text='Row')
        self.tree_tab3.heading('status', text='Status')
        # Wide enough for the heading at any text size: 40px cut "Include" short.
        heading_font = tkfont.nametofont('TkHeadingFont')
        narrow = max(heading_font.measure('Include'), heading_font.measure('Row')) + SPACE_XL
        self.tree_tab3.column('selected', width=narrow, minwidth=narrow, stretch=False, anchor='center')
        self.tree_tab3.column('row', width=narrow, minwidth=narrow, stretch=False, anchor='center')
        self.tree_tab3.column('status', width=180)

        # Dynamic columns — headings from field names
        for col_id, field in zip(dynamic_ids, self._preview_columns):
            display_name = elide(field.field_name.replace('_', ' '), 28)
            self.tree_tab3.heading(col_id, text=display_name)
            self.tree_tab3.column(col_id, width=140)

        # Bind click event for toggling selection
        self.tree_tab3.bind('<ButtonRelease-1>', self.toggle_selection_tab3)
        # Keyboard: Space ticks or unticks the row the arrow keys are on;
        # Ctrl/Cmd+A ticks every row.
        self.tree_tab3.bind('<space>', self.toggle_focused_rows_tab3)
        for sequence in select_all_sequences():
            self.tree_tab3.bind(sequence, lambda e: self.select_all_tab3() or 'break')
        self.tree_tab3.bind('<FocusIn>', self._tree_focus_in_tab3, add='+')

        # Scrollbar for treeview
        self._tree_scrollbar = ttk.Scrollbar(parent, orient=tk.VERTICAL, command=self.tree_tab3.yview)
        self.tree_tab3.configure(yscrollcommand=self._tree_scrollbar.set)

        self.tree_tab3.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        self._tree_scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

        # Setup treeview tags and hover
        setup_treeview_tags(self.tree_tab3)
        bind_treeview_hover(self.tree_tab3)

        self.rows_empty_note = EmptyNote(
            parent, "The rows of your spreadsheet will be listed here.\n"
                    "Choose the files above, then press Load & Preview Data.")
        self.rows_empty_note.show(not self.tree_tab3.get_children())

    def _rebuild_preview_treeview(self):
        """Destroy and recreate the preview treeview with updated dynamic columns."""
        if hasattr(self, '_tree_scrollbar') and self._tree_scrollbar:
            self._tree_scrollbar.pack_forget()
            self._tree_scrollbar.destroy()
        if self.tree_tab3:
            self.tree_tab3.pack_forget()
            self.tree_tab3.destroy()
        self._build_treeview_in(self._preview_inner)

    def select_pdf_tab3(self):
        """Select PDF in Tab 3."""
        filepath = filedialog.askopenfilename(
            title="Choose the PDF form",
            filetypes=[("PDF files", "*.pdf"), ("All files", "*.*")]
        )
        if filepath:
            self.pdf_template_path.set(filepath)
            self._abandon_read_tab3(
                "The PDF form was changed while the spreadsheet was being read. "
                "Press Load & Preview Data to load it again.")

    def select_excel_tab3(self):
        """Select Excel file in Tab 3."""
        filepath = filedialog.askopenfilename(
            title="Choose the spreadsheet (Excel or CSV)",
            filetypes=[("Excel files", "*.xlsx *.xls"), ("CSV files", "*.csv"), ("All files", "*.*")]
        )
        if filepath:
            self.excel_file_path.set(filepath)
            self._abandon_read_tab3(
                "The spreadsheet was changed while the last one was being read. "
                f"Press Load & Preview Data to load {os.path.basename(filepath)}.")

    def select_output_dir_tab3(self):
        """Select output directory for generated PDFs."""
        initial_dir = self.output_dir_path.get() or os.path.dirname(self.excel_file_path.get() or '')
        dirpath = filedialog.askdirectory(
            title="Select Output Folder for Generated PDFs",
            initialdir=initial_dir or None,
        )
        if dirpath:
            self.output_dir_path.set(dirpath)

    def change_template_tab3(self):
        """Change template in Tab 3."""
        self.load_template_from_file()

    def _pick_excel_sheet(self, sheet_names: list,
                          preferred: str = 'Data Entry') -> Optional[str]:
        """Show a modal sheet-picker dialog and return the chosen sheet name.

        Preselects the app's own 'Data Entry' sheet when present. The exported
        workbook lists 'Field Mapping' first, so defaulting to sheet 0 loaded
        the reference sheet as data — no columns matched, and the preview
        filled with header text.

        Returns None if the user cancels.
        """
        C = COLORS
        result = {'choice': None}

        dialog = tk.Toplevel(self.root)
        dialog.title("Choose a sheet")
        dialog.resizable(False, False)
        dialog.transient(self.root)
        # The same look as the dialogs in dialogs.py.
        dialog.configure(bg=C['bg_elevated'])

        # Content
        inner = tk.Frame(dialog, bg=C['bg_elevated'], padx=SPACE_XL, pady=SPACE_XL)
        inner.pack(fill=tk.BOTH, expand=True)

        tk.Label(inner,
            text="Choose a sheet",
            font=font(FONT_SIZE_TITLE, 'bold'), fg=C['text_primary'], bg=C['bg_elevated'],
        ).pack(anchor=tk.W)
        tk.Label(inner,
            text="This workbook has more than one sheet. Choose the one that holds your data.",
            font=font(10), fg=C['text_secondary'], bg=C['bg_elevated'],
        ).pack(anchor=tk.W, pady=(4, 16))

        combo = ttk.Combobox(inner, values=sheet_names, state='readonly',
                             font=font(11), width=36)
        default_idx = 0
        for i, name in enumerate(sheet_names):
            if str(name).strip().lower() == preferred.strip().lower():
                default_idx = i
                break
        combo.current(default_idx)
        combo.pack(anchor=tk.W)

        if sheet_names[default_idx].strip().lower() == preferred.strip().lower():
            # after=combo keeps the hint BELOW the dropdown — combo must
            # already be packed (above) before this call, since after=
            # requires the referenced widget to already be under pack
            # management at call time; it is not a forward reference.
            tk.Label(inner,
                text='"Data Entry" is the sheet this app created for your data.',
                font=font(10), fg=C['text_secondary'], bg=C['bg_elevated'],
            ).pack(anchor=tk.W, pady=(8, 0), after=combo)

        # Defer grab_set so the window is fully realised by AppKit (macOS crash fix).
        # Re-focus the combobox after grab — grab_set resets focus on macOS Tahoe.
        def _grab_and_focus():
            dialog.grab_set()
            combo.focus_set()
        dialog.after(50, _grab_and_focus)

        # Buttons
        btn_row = tk.Frame(inner, bg=C['bg_elevated'])
        btn_row.pack(anchor=tk.E, pady=(SPACE_XL, 0))

        def on_ok():
            result['choice'] = combo.get()
            dialog.destroy()

        def on_cancel():
            dialog.destroy()

        ttk.Button(btn_row, text="Cancel", command=on_cancel, bootstyle='outline-primary').pack(side=tk.LEFT, padx=(0, 8))
        ttk.Button(btn_row, text="Load this sheet", bootstyle='primary',
                   command=on_ok).pack(side=tk.LEFT)

        def on_return(event):
            if event.widget.winfo_class() == 'TButton':
                return None     # the focused button's own Return binding presses it
            on_ok()
            return 'break'

        dialog.bind('<Return>', on_return)
        dialog.bind('<KP_Enter>', on_return)
        dialog.bind('<Escape>', lambda e: on_cancel())
        dialog.protocol('WM_DELETE_WINDOW', on_cancel)

        # Size from the content and centre over the main window. A fixed
        # 440x210 pushed the buttons against the edge at 125%/150% scaling.
        dialog.update_idletasks()
        width, height = dialog.winfo_reqwidth(), dialog.winfo_reqheight()
        px = self.root.winfo_x() + (self.root.winfo_width() // 2) - (width // 2)
        py = self.root.winfo_y() + (self.root.winfo_height() // 2) - (height // 2)
        dialog.geometry(f"{width}x{height}+{px}+{py}")
        dialog.wait_window()
        return result['choice']

    def load_pressed_tab3(self):
        """The Load button: read the spreadsheet without freezing the window."""
        self.load_data_tab3(background=True)

    def load_data_tab3(self, background=False, _read=None):
        """Load the spreadsheet for Tab 3 and show it.

        Called plainly, the file is read before this returns (the build check
        and the tests rely on that). With background=True, the Load button,
        the strip says "Reading <file name>...", Load and Generate go off, and
        the file is read on a worker thread: a big workbook takes seconds and
        the window used to freeze. The worker hands back
        _read = (token, pdf_path, excel_path, result) and this runs again on
        the main thread to finish. Only the read itself is off the main
        thread: analysis (PyMuPDF), the sheet picker and the preview are not.
        """
        if _read is None:
            pdf_path = self.pdf_template_path.get()
            excel_path = self.excel_file_path.get()

            if self._generating:
                # The batch on screen belongs to the data already loaded.
                self._set_strip_tab3(
                    'warning', "PDFs are still being created. Wait for them to "
                               "finish, or press Cancel, before loading again.")
                return
            if self._loading:
                return   # one read at a time; the strip already says "Reading..."

            # Whatever happens next, the last batch's result no longer describes
            # what is on screen.
            self._clear_run_display_tab3()

            # Validate paths
            if not pdf_path or not os.path.exists(pdf_path):
                self._load_failed_tab3("The PDF form could not be found. Choose it "
                                       "with Browse, then load again.")
                return

            if not excel_path or not os.path.exists(excel_path):
                self._load_failed_tab3("The spreadsheet could not be found. Choose it "
                                       "with Browse, then load again.")
                return

            # Taken before the read, so a save during it counts as a change.
            self._reading_stamp = _file_stamp(excel_path)

            # Read the form's fields now if this PDF has not been analysed in
            # this session, so checkboxes, dropdowns and dates are filled as what
            # they are. Before the columns are matched below, and never for a
            # form that is already analysed.
            if self._pdf_needs_analysis(pdf_path):
                if not self._analyse_for_generate(pdf_path):
                    return
        else:
            token, pdf_path, excel_path, result = _read
            if token != self._load_token or self._closing:
                return   # a later load took over, or the window is closing
            background = True
            self._end_loading_tab3()
            if (self.pdf_template_path.get() != pdf_path
                    or self.excel_file_path.get() != excel_path):
                self._set_strip_tab3(
                    'info', "The files were changed while the spreadsheet was being "
                            "read. Press Load & Preview Data to load them.")
                return

        try:
            if _read is None:
                # Load PDF and get field names. Close the reader as soon as the
                # field-name strings are hoisted out — pypdf 6.x keys are plain
                # str but values are pypdf.generic objects that need the open
                # file handle, so never store fields.values() past the close.
                # Without this finally block the template PDF stays locked on
                # Windows until the app exits or GC runs.
                reader = PdfReader(pdf_path)
                try:
                    fields = reader.get_fields()
                    self.pdf_fields = list(fields.keys()) if fields else []
                finally:
                    reader.close()

                if not self.pdf_fields:
                    self._load_failed_tab3("This PDF has no fillable form fields.")
                    return

                # Load the spreadsheet. data_loading keeps words like "None" and
                # "N/A" as text, reads UTF-16 CSVs, and raises SpreadsheetError
                # with a plain sentence when the file cannot be read. It uses no
                # Tk, so the Load button reads it on a worker thread.
                if background:
                    self._read_in_background_tab3(pdf_path, excel_path)
                    return
                loaded = data_loading.load_table(excel_path)
            elif isinstance(result, Exception):
                raise result        # what the worker caught: reported below
            else:
                loaded = result
            if loaded.df is None:                       # several sheets: ask which
                # The sheet picker is a window: main thread only.
                chosen_sheet = self._pick_excel_sheet(loaded.sheet_names)
                if chosen_sheet is None:
                    if background:
                        self._set_strip_tab3(
                            'info', "No sheet was chosen, so nothing was loaded.")
                    return  # User cancelled the dialog
                if background:
                    self._read_in_background_tab3(pdf_path, excel_path, chosen_sheet)
                    return
                loaded = data_loading.load_table(excel_path, sheet=chosen_sheet)
            self.df = loaded.df
            # Before the rows are listed: the Generate button compares with it.
            self._loaded_key = (pdf_path, excel_path, self._reading_stamp)
            self._duplicate_headers = loaded.duplicate_headers

            # Create lowercase mapping for field matching
            self.column_mapping = {col.lower(): col for col in self.df.columns}
            self.field_mapping = {field.lower(): field for field in self.pdf_fields}

            # Clear previous selections
            self.selected_rows = {}

            # Fill in any fields that have no mapping yet. Explicit mappings
            # (set in Tab 2, or restored from a template) are left alone.
            # Must run before validation/preview: an unmapped field is left
            # blank at generation, so the checks below only see mapped ones.
            self._auto_map_fields()

            # Rebuild treeview with dynamic columns based on critical/mapped fields
            self._rebuild_preview_treeview()

            # Validate and show preview
            self._load_counts = None
            self._check_counts = None
            self._check_failed = False
            self._checked_key = None
            self._row_marks = {}
            self._all_row_marks = None
            self.validate_data_tab3()
            self.show_preview_tab3()

            # Select all by default (deferred so treeview renders first)
            self.root.after_idle(self.select_all_tab3)

            # Enable generate button (never while a batch is running)
            if not self._generating:
                self.generate_btn_tab3.config(state=tk.NORMAL)
            # Generate is now the one filled button on this tab.
            self._set_load_button_primary(False)

            self._refresh_tab2_mappings()
            self._show_load_summary_tab3()
            self._remember_paths()

        except data_loading.SpreadsheetError as e:
            # A plain sentence written for the teacher; it holds none of the
            # file's contents. Only the kind of error goes to app.log.
            self.logger.warning("Spreadsheet not loaded: %s", type(e).__name__)
            self._load_failed_tab3(
                f"{os.path.basename(excel_path)} could not be loaded. {e}")
        except Exception as e:
            crash_summary = diagnostics.safe_summary(e)
            self.logger.error("Load data failed: %s", crash_summary)
            self._load_failed_tab3(
                f"{os.path.basename(excel_path)} could not be loaded.")

    def _read_in_background_tab3(self, pdf_path, excel_path, sheet=None):
        """Main thread: say "Reading...", switch the buttons off, start the worker."""
        self._load_token += 1
        self._loading = True
        name = elide(os.path.basename(excel_path), 60)
        self._set_strip_tab3('info', f"Reading {name}...")
        self._set_status_bar(f"Reading {name}...")
        if hasattr(self, 'load_btn_tab3'):
            self.load_btn_tab3.config(state=tk.DISABLED)
        # No count from the old file while another one is read.
        self.generate_btn_tab3.config(text="Generate PDFs", state=tk.DISABLED)
        threading.Thread(
            target=self._read_spreadsheet_tab3,
            args=(self._load_token, pdf_path, excel_path, sheet),
            daemon=True,     # a read still running never keeps the app open
        ).start()

    def _read_spreadsheet_tab3(self, token, pdf_path, excel_path, sheet):
        """Worker thread: read the file and hand the result to the main thread.

        pandas and openpyxl only. Whatever goes wrong is handed back too, and
        reported by load_data_tab3 exactly as for a plain call. Nothing is
        posted once the window is closing.
        """
        try:
            if sheet is None:
                result = data_loading.load_table(excel_path)
            else:
                result = data_loading.load_table(excel_path, sheet=sheet)
        except Exception as e:
            result = e
        self._post_to_ui(self.load_data_tab3, False, (token, pdf_path, excel_path, result))

    def _end_loading_tab3(self):
        """Main thread: the read is over (or abandoned); Load comes back on."""
        self._loading = False
        if hasattr(self, 'load_btn_tab3'):
            self.load_btn_tab3.config(state=tk.NORMAL)
        # Rows loaded earlier are still listed: they can be generated again.
        if self.df is not None and self.selected_rows:
            self.update_selection_count_tab3()

    def _abandon_read_tab3(self, message):
        """A different file was chosen while one was being read: drop that read."""
        if not self._loading:
            return
        self._load_token += 1        # the late result will not match
        self._end_loading_tab3()
        self._set_strip_tab3('info', message)

    def _other_spreadsheet_chosen(self) -> bool:
        """True when the rows in memory are not from the spreadsheet chosen now."""
        key = getattr(self, '_loaded_key', None)
        return (self.df is not None and key is not None
                and not _same_path(key[1], self.excel_file_path.get()))

    def _say_load_first_tab3(self):
        name = elide(os.path.basename(self.excel_file_path.get()), 60)
        self._set_strip_tab3(
            'warning', "The rows listed are from the spreadsheet loaded before. "
                       f"Press Load & Preview Data to load {name or 'one'} first.")

    def _watch_spreadsheet_path_tab3(self):
        """Follow the path however it changes: Browse, typing, or the Home tab."""
        self.excel_file_path.trace_add(
            'write', lambda *_: self._spreadsheet_path_changed_tab3())

    def _spreadsheet_path_changed_tab3(self):
        """Switch Generate off while another spreadsheet is chosen but not loaded."""
        if self.df is None or self._generating or self._loading:
            return   # the end of a batch or a read sets the button again
        other = self._other_spreadsheet_chosen()
        if other:
            self._clear_run_display_tab3()
            self._say_load_first_tab3()
        elif self._other_chosen_shown:
            self._show_check_summary_tab3()
        self._other_chosen_shown = other
        self._set_load_button_primary(other)
        self.update_selection_count_tab3()

    # Moved to generation.py and data_loading.py; same functions under their
    # old names.
    find_missing_fields = staticmethod(generation.find_missing_fields)
    find_duplicate_headers = staticmethod(data_loading.find_duplicate_headers)
    row_is_blank = staticmethod(data_loading.row_is_blank)

    def _selected_indices_tab3(self):
        """Index labels of the rows that will be generated.

        Straight after a load nothing is in the record list yet and every row
        is about to be selected, so that case is every row.
        """
        if not self.selected_rows:
            return list(self.df.index)
        return [item['index'] for item in self.selected_rows.values() if item['selected']]

    def _run_preflight_tab3(self, indices):
        """The check before generating, for the rows with these index labels.

        Returns preflight findings. They quote cell values, so they go on
        screen only and are never logged. A check that fails must not stop a
        load: it is logged by type name and returns None, never an empty
        list, which would read as "nothing to fix".
        """
        if not indices or not self.analyzed_fields:
            return []
        try:
            rows = self.df.loc[indices]         # keeps the index: row numbers stay right
            names = None
            settings = getattr(self, 'settings', None)
            if settings is not None:            # no settings: no window (tests)
                ctx = self._naming_ctx()
                ctx['filename_pattern'] = generation.check_pattern(
                    ctx, self.df, indices).pattern
                critical = [f for f in self.analyzed_fields if f.is_critical]
                # The name generation would give each PDF, before any "(n)".
                names = [generation.build_output_name(ctx, row, idx, critical)[2]
                         for idx, row in rows.iterrows()]
            return preflight.run_preflight(
                rows, self.analyzed_fields, output_names=names,
                encodable=generation.can_draw, format_value=self.format_value_tab3)
        except Exception as e:
            self.logger.error("Check before generating failed: %s", type(e).__name__)
            return None

    @staticmethod
    def _marks_from(findings):
        """{spreadsheet row: 'error_row' or 'warning_row'} for the record list."""
        marks = {}
        for finding in findings:
            if finding.severity == 'error':
                marks[finding.row] = 'error_row'
            else:
                marks.setdefault(finding.row, 'warning_row')
        return marks

    def validate_data_tab3(self, selection_only=False):
        """Check the selected rows and show the result under Validation.

        The required-field check and the check before generating
        (preflight.py) share one list: a count line, then one line per
        finding in row order, then notes about the form as a whole.
        selection_only says nothing but the selection has changed since the
        last check, so what is known about the unticked rows still holds.
        """
        warnings = []
        indices = self._selected_indices_tab3()
        chosen = set(indices)

        # Build critical-field lookup: {display_name: excel_column or None}.
        # An unmapped critical field is left blank at generation, so it counts
        # as missing in every row.
        critical_names = {
            f.field_name: f.excel_column
            for f in self.analyzed_fields if f.is_critical
        }

        # Check each row for critical fields
        checked = []                # index labels of the non-blank rows checked
        every_row = []              # ... and of every non-blank row
        missing_shown = set()       # (spreadsheet row, field) already listed below
        missing_rows = set()
        for idx, row in self.df.iterrows():
            if self.row_is_blank(row):
                continue   # same rule as the preview, so the counts agree
            every_row.append(idx)
            if idx not in chosen:
                continue
            checked.append(idx)
            row_warnings = []
            row_dict = {str(col).lower(): val for col, val in row.items()}

            for display_name, col_name in critical_names.items():
                val = row_dict.get(col_name.lower(), '') if col_name else ''
                if data_loading.is_blank(val):
                    row_warnings.append(display_name)

            if row_warnings:
                excel_row = data_loading.excel_row_number(idx)
                missing_rows.add(excel_row)
                if len(warnings) < 10:
                    missing_shown.update((excel_row, name) for name in row_warnings)
                # Use the first dynamic preview column value as row identifier
                row_label = f'Row {excel_row}'
                if self._preview_columns and self._preview_columns[0].excel_column:
                    first_col = self._preview_columns[0].excel_column.lower()
                    first_val = row_dict.get(first_col, '')
                    if first_val and not pd.isna(first_val) and str(first_val).strip():
                        row_label = str(first_val).strip()
                warnings.append(f"• {row_label}: blank {', '.join(row_warnings)}")

        # The check before generating, for the same rows. Every row is
        # checked too when only some are selected, so an unticked row keeps
        # its colour in the record list.
        findings = self._run_preflight_tab3(checked)
        self._check_failed = findings is None
        findings = findings or []
        marks = self._marks_from(findings)
        if len(checked) == len(every_row):
            self._all_row_marks = None if self._check_failed else dict(marks)
        elif self._all_row_marks is None or not selection_only:
            all_findings = self._run_preflight_tab3(every_row)
            self._all_row_marks = (None if all_findings is None
                                   else self._marks_from(all_findings))
        selected_rows = {data_loading.excel_row_number(idx) for idx in checked}
        # A row whose check could not run must not be called ready.
        others = self._all_row_marks
        if others is None:
            others = {data_loading.excel_row_number(idx): 'unchecked_row' for idx in every_row}
        self._row_marks = {
            **{row: mark for row, mark in others.items() if row not in selected_rows},
            **({row: 'unchecked_row' for row in selected_rows} if self._check_failed else marks)}
        error_rows = {row for row, mark in marks.items() if mark == 'error_row'}
        check_rows = (set(marks) | missing_rows) - error_rows
        self._check_error_rows = frozenset(error_rows)
        self._missing_critical_rows = frozenset(missing_rows)
        self._check_counts = (len(checked) - len(error_rows) - len(check_rows),
                              len(error_rows), len(check_rows))
        self._checked_key = frozenset(checked)
        # A missing identifier is one line, not two.
        listed = [f for f in findings
                  if not (f.code == 'missing_identifier' and (f.row, f.field) in missing_shown)]

        # Display warnings
        self.validation_text_tab3.config(state=tk.NORMAL)
        self.validation_text_tab3.delete(1.0, tk.END)

        if self._check_failed:
            self.validation_text_tab3.insert(
                tk.END, f"{self._CHECK_FAILED} Look over your spreadsheet before you "
                        "press Generate, or load it again to retry."
                        + ("\n" if warnings else ""), 'problem')

        # Problems that change what is printed come first: the box shows a
        # few lines at a time and these are the ones that must be seen.
        problems_listed = [f for f in listed if f.severity == 'error']
        for n, finding in enumerate(problems_listed):
            self.validation_text_tab3.insert(
                tk.END, ("\n" if n else "") + finding.message, 'problem')
        if warnings:
            warning_text = "\n" if problems_listed else ""
            warning_text += ("To check: 1 row has a blank identifier:\n"
                             if len(warnings) == 1 else
                             f"To check: {len(warnings)} rows have a blank identifier:\n")
            warning_text += "\n".join(warnings[:10])
            if len(warnings) > 10:
                warning_text += f"\n... and {len(warnings) - 10} more, listed below"
            self.validation_text_tab3.insert(tk.END, warning_text, 'check')
        for n, finding in enumerate(f for f in listed if f.severity != 'error'):
            self.validation_text_tab3.insert(
                tk.END, ("\n" if (problems_listed or warnings or n) else "") + finding.message,
                'check')
        if not checked:
            self.validation_text_tab3.insert(
                tk.END, "No rows are selected. Click a row to select it, or press "
                        "Select All.", 'check')
        elif not warnings and not listed and not self._check_failed:
            self.validation_text_tab3.insert(
                tk.END, "Every selected row is ready: nothing was found to fix.", 'ok')
        if hasattr(self, 'check_count_strip_tab3'):
            ready, problems, to_check = self._check_counts
            if self._check_failed:
                self.check_count_strip_tab3.show('warning', self._CHECK_FAILED)
            else:
                self.check_count_strip_tab3.show(
                    'error' if problems else 'warning' if (to_check or not checked) else 'success',
                    self.check_count_line(*self._check_counts))
            self._place_count_line_tab3()
        # Coloured line by line: the "all good" line is green and anything
        # to check is amber, whatever else is in the box.
        note_count = 0
        blank_count = 0

        # Say which PDF fields have no mapping — they are left blank.
        # (Auto-Map has already run by this point, so anything still unmapped
        # matched no column by name, or was cleared on purpose in Tab 2.)
        if self.analyzed_fields and self.df is not None:
            silent_blanks = [
                f for f in self.analyzed_fields
                if f.excel_column is None
                and f.field_type not in ('Signature', 'Button')
            ]
            if silent_blanks:
                names = ", ".join(elide(f.field_name, 40) for f in silent_blanks[:5])
                if len(silent_blanks) > 5:
                    names += f" (+{len(silent_blanks) - 5} more)"
                one = len(silent_blanks) == 1
                mapping_note = (
                    f"\n\n{len(silent_blanks)} {'field has' if one else 'fields have'} no "
                    f"column and will be left blank on the PDF:\n{names}\n"
                    f"To fill {'it' if one else 'them'}, choose a column on the Map Fields tab."
                )
                self.validation_text_tab3.config(state=tk.NORMAL)
                self.validation_text_tab3.insert(tk.END, mapping_note, 'note')
                note_count += 1
                blank_count = len(silent_blanks)

        # ── Template / PDF drift ──────────────────────────────────────────
        notes = []

        analysed = getattr(self, '_analyzed_pdf_path', None)
        current_pdf = self.pdf_template_path.get()
        if analysed and current_pdf and os.path.abspath(analysed) != os.path.abspath(current_pdf):
            notes.append(
                f"\n\nCheck: The PDF selected here is not the one you analysed.\n"
                f"Analysed: {os.path.basename(analysed)}\n"
                f"Selected: {os.path.basename(current_pdf)}\n"
                f"Analyse it again on the Analyse Form tab, or the fields may not fill."
            )

        missing = self.find_missing_fields(
            self.analyzed_fields, getattr(self, 'pdf_fields', []))
        if missing:
            shown = ", ".join(missing[:5])
            if len(missing) > 5:
                shown += f" (+{len(missing) - 5} more)"
            notes.append(
                f"\n\nCheck: {len(missing)} field(s) from your template no longer exist "
                f"in this PDF. They will be blank:\n{shown}\n"
                f"Analyse the PDF again on the Analyse Form tab to fix this."
            )

        dupes = getattr(self, '_duplicate_headers', [])
        if dupes:
            notes.append(
                f"\n\nCheck: Your spreadsheet has duplicate column headings: "
                f"{', '.join(dupes)}.\n"
                f"Only the first of each will be used. Rename them so each "
                f"heading is unique."
            )

        # A field can be mapped (excel_column set, e.g. from a template or a
        # previous export) to a column that isn't in THIS spreadsheet. Because
        # auto-map is now non-destructive it won't silently re-point the field,
        # so the value would just come out blank — say so. (The existing
        # silent_blanks note above only covers excel_column is None.)
        if self.analyzed_fields and self.df is not None:
            col_names_lower = {str(col).lower() for col in self.df.columns}
            mismatched = [
                f for f in self.analyzed_fields
                if f.excel_column
                and f.excel_column.lower() not in col_names_lower
                and f.field_type not in ('Signature', 'Button')
            ]
            if mismatched:
                shown = ", ".join(
                    f"{f.field_name} (column {f.excel_column})" for f in mismatched[:5])
                if len(mismatched) > 5:
                    shown += f" (+{len(mismatched) - 5} more)"
                notes.append(
                    f"\n\nCheck: {len(mismatched)} field(s) are mapped to a column "
                    f"that isn't in this spreadsheet. They will be blank:\n{shown}\n"
                    f"Fix the match on the Map Fields tab, or use a spreadsheet with those columns."
                )

        if notes:
            self.validation_text_tab3.config(state=tk.NORMAL)
            for note in notes:
                self.validation_text_tab3.insert(tk.END, note, 'check')
            note_count += len(notes)

        self._validation_notes = note_count
        self._blank_fields_noted = blank_count
        self.validation_text_tab3.config(state=tk.DISABLED)

    def show_preview_tab3(self):
        """Show preview for Tab 3 using dynamic columns from critical/mapped fields."""
        # Clear existing items
        for item in self.tree_tab3.get_children():
            self.tree_tab3.delete(item)

        # Reset selected rows tracking
        self.selected_rows = {}

        valid_count = 0
        warning_count = 0

        for idx, row in self.df.iterrows():
            # Skip only rows that are completely empty (trailing formatted rows
            # in Excel). A row missing one value is a student who needs fixing —
            # they must stay visible and selectable.
            if self.row_is_blank(row):
                continue

            dyn_values, missing = self._row_cells_tab3(row)

            excel_row = data_loading.excel_row_number(idx)
            mark = self._row_marks.get(excel_row)
            if missing and mark in (None, 'unchecked_row'):
                mark = 'warning_row'
            if missing:
                warning_count += 1
            else:
                valid_count += 1
            status = self._row_status_text(missing, mark)

            # Build tags: alternating rows, and a colour only for a row that
            # needs a look. A ready row has none: nine green rows of nine
            # said nothing.
            row_num = valid_count + warning_count
            row_tag = 'odd' if row_num % 2 else 'even'

            # Insert with dynamic values
            values = ('No', excel_row) + tuple(dyn_values) + (status,)
            item_id = self.tree_tab3.insert('', tk.END,
                values=values,
                tags=(row_tag, mark) if mark else (row_tag,),
            )
            # Store mapping of item_id to dataframe index
            self.selected_rows[item_id] = {'index': idx, 'selected': False}

        # Update summary
        total = valid_count + warning_count
        self._load_counts = (total, valid_count, warning_count)
        # The count of rows ready, with problems and to check is in the strip
        # and under Validation; this line only says what the list holds.
        summary = f"{total} {'row' if total == 1 else 'rows'} in this spreadsheet."
        if warning_count:
            summary += (f" {warning_count} {'has' if warning_count == 1 else 'have'} a blank "
                        "identifier, marked Check or Problem in the list.")
        self.summary_label_tab3.config(text=summary)
        if hasattr(self, 'rows_empty_note'):
            self.rows_empty_note.show(total == 0)

        self.update_selection_count_tab3()

    def _row_cells_tab3(self, row):
        """One spreadsheet row as the record list shows it.

        Returns the value for each dynamic column, and the names of the
        critical fields that are blank in this row (a critical field with no
        column counts as blank).
        """
        row_dict = {str(col).lower(): val for col, val in row.items()}
        cells = []
        for field in self._preview_columns:
            col_key = (field.excel_column or '').lower()
            raw = row_dict.get(col_key, '') if col_key else ''
            cells.append('' if data_loading.is_blank(raw) else str(raw).strip())
        missing = []
        for field in self.analyzed_fields:
            if not field.is_critical:
                continue
            col_name = field.excel_column
            val = row_dict.get(col_name.lower(), '') if col_name else ''
            if data_loading.is_blank(val):
                missing.append(field.field_name)
        return cells, missing

    @staticmethod
    def _row_status_text(missing, mark):
        """The Status column for one row of the record list."""
        if missing:
            blank = f"blank {', '.join(missing)}"
            if mark == 'error_row':
                return f"Problem: see Validation above; {blank}"
            return f"Check: {blank}"
        if mark == 'error_row':
            return "Problem: see Validation above"
        if mark == 'warning_row':
            return "Check: see Validation above"
        if mark == 'unchecked_row':
            return "Not checked"
        return "Ready"

    def _apply_row_marks_tab3(self):
        """Re-colour the record list after a re-check, keeping what is ticked."""
        tree = self.tree_tab3
        for item_id, info in self.selected_rows.items():
            mark = self._row_marks.get(data_loading.excel_row_number(info['index']))
            values = list(tree.item(item_id, 'values'))
            # The matches may have changed since the list was built, so the
            # cells and "Missing" are worked out again from the row itself.
            cells, missing = self._row_cells_tab3(self.df.loc[info['index']])
            values[2:2 + len(cells)] = cells
            if missing and mark in (None, 'unchecked_row'):
                mark = 'warning_row'
            values[-1] = self._row_status_text(missing, mark)
            tags = [t for t in tree.item(item_id, 'tags')
                    if t not in ('error_row', 'warning_row', 'success_row', 'unchecked_row')]
            tree.item(item_id, values=values, tags=tags + [mark] if mark else tags)

    def _schedule_recheck_tab3(self):
        """Re-run the check shortly after the selection stops changing.

        A check of 500 rows by 60 fields takes over 150 ms, too long to run
        on every click of a row.
        """
        if self.df is None or not hasattr(self, 'validation_text_tab3'):
            return   # nothing loaded, or no window (tests)
        if self._recheck_after is not None:
            self.root.after_cancel(self._recheck_after)
        self._recheck_after = self.root.after(150, self._recheck_selection_tab3)

    def _recheck_selection_tab3(self, force=False):
        """Check the rows now selected, unless that is what was last checked.

        force re-checks regardless: a match or a field type has changed.
        """
        self._recheck_after = None
        if self._closing or self.df is None or not hasattr(self, 'validation_text_tab3'):
            return
        selected = frozenset(
            item['index'] for item in self.selected_rows.values() if item['selected'])
        if not force and selected == self._checked_key:
            return
        self.validate_data_tab3(selection_only=not force)
        self._apply_row_marks_tab3()
        # The load line, if it is still up, takes the new check's colour.
        if self._load_line and self._status_text == self._load_line:
            self._say_load_line(self._check_summary_tab3()[0])
        # A batch on screen, running or finished, keeps the strip.
        if not self._generating and (not self._results_showing or self._stopped_showing):
            self._show_check_summary_tab3()

    def _form_changed_tab3(self) -> bool:
        """The fields were replaced: list and check the loaded rows again.

        For a template load or an analysis with data already loaded. Rows
        the teacher left out stay out. Returns False, having done nothing,
        when the rows of the chosen spreadsheet are not loaded.
        """
        if (self.df is None or self._other_spreadsheet_chosen()
                or not hasattr(self, 'validation_text_tab3')):
            return False
        left_out = {item['index'] for item in self.selected_rows.values()
                    if not item['selected']}
        self._rebuild_preview_treeview()
        self.validate_data_tab3()
        self.show_preview_tab3()        # lists every row as not included
        tree = self.tree_tab3

        def _include():
            for item_id, info in self.selected_rows.items():
                if info['index'] in left_out:
                    continue
                info['selected'] = True
                values = list(tree.item(item_id, 'values'))
                values[0] = 'Yes'
                tree.item(item_id, values=values)

        self._bulk_update_treeview(tree, _include)
        if not self._generating:        # a running batch keeps the strip
            self._clear_run_display_tab3()
            self._show_check_summary_tab3()
        self.update_selection_count_tab3()
        return True

    def _mapping_edited(self):
        """A match or a field type was changed by hand: check the rows again."""
        self._recheck_selection_tab3(force=True)

    def toggle_selection_tab3(self, event):
        """Toggle selection in Tab 3."""
        self._toggle_rows_tab3([self.tree_tab3.identify_row(event.y)])

    def toggle_focused_rows_tab3(self, _event=None):
        """Space in the record list: tick or untick the highlighted rows."""
        tree = self.tree_tab3
        rows = list(tree.selection()) or [tree.focus()]
        self._toggle_rows_tab3(rows)
        return 'break'

    def _tree_focus_in_tab3(self, _event=None):
        """Tab into the list lands on a row, so the arrow keys and Space work."""
        tree = self.tree_tab3
        if tree.focus() or not tree.get_children():
            return
        first = tree.get_children()[0]
        tree.focus(first)
        tree.selection_set(first)

    def _toggle_rows_tab3(self, items):
        """Flip "Include" for the given rows; several rows all go the same way."""
        items = [item for item in items if item and item in self.selected_rows]
        if not items:
            return
        include = not self.selected_rows[items[0]]['selected']
        for item in items:
            self.selected_rows[item]['selected'] = include
            current_values = list(self.tree_tab3.item(item, 'values'))
            current_values[0] = 'Yes' if include else 'No'
            self.tree_tab3.item(item, values=current_values)
        self.update_selection_count_tab3()
        self._schedule_recheck_tab3()

    def _bulk_update_treeview(self, tree, apply_fn):
        """Detach tree during a bulk item mutation to avoid per-row redraws.

        Falls back to a plain in-place update if pack_info() raises TclError
        (treeview managed by grid/place, or unmapped). (C7)
        """
        try:
            pack_info = tree.pack_info()
        except tk.TclError:
            # Not pack-managed — skip the detach optimisation, just mutate.
            apply_fn()
            return

        tree.pack_forget()
        try:
            apply_fn()
        finally:
            tree.pack(**pack_info)

    def select_all_tab3(self):
        """Select all in Tab 3 (batched if pack-managed, else plain loop)."""
        tree = self.tree_tab3

        def _apply():
            for item_id in self.selected_rows:
                self.selected_rows[item_id]['selected'] = True
                current_values = list(tree.item(item_id, 'values'))
                current_values[0] = 'Yes'
                tree.item(item_id, values=current_values)

        self._bulk_update_treeview(tree, _apply)
        self.update_selection_count_tab3()
        self._schedule_recheck_tab3()

    def deselect_all_tab3(self):
        """Deselect all in Tab 3 (batched if pack-managed, else plain loop)."""
        tree = self.tree_tab3

        def _apply():
            for item_id in self.selected_rows:
                self.selected_rows[item_id]['selected'] = False
                current_values = list(tree.item(item_id, 'values'))
                current_values[0] = 'No'
                tree.item(item_id, values=current_values)

        self._bulk_update_treeview(tree, _apply)
        self.update_selection_count_tab3()
        self._schedule_recheck_tab3()

    def update_selection_count_tab3(self):
        """Update selection count for Tab 3."""
        selected = sum(1 for item in self.selected_rows.values() if item['selected'])
        total = len(self.selected_rows)
        self.selection_count_label_tab3.config(text=f"Selected: {selected} of {total}")

        # Update button text. The button stays off while a batch runs:
        # clicking a row, Select All or Deselect All mid-batch used to switch
        # it back on, and a second click then wrote every file twice.
        if self._other_spreadsheet_chosen():
            text = "Generate PDFs (load the spreadsheet first)"
        elif selected == 0:
            text = "Generate PDFs (no rows selected)"
        elif selected == 1:
            text = "Generate 1 PDF"
        else:
            text = f"Generate {selected} PDFs"
        ready = (selected > 0 and not self._generating and not self._loading
                 and not self._confirming_tab3 and not self._other_spreadsheet_chosen())
        self.generate_btn_tab3.config(text=text, state=tk.NORMAL if ready else tk.DISABLED)
        self._schedule_names_preview_tab3()

    def start_generation_tab3(self, confirmed=False):
        """Start PDF generation for Tab 3.

        All shared state is snapshot here (main thread) so the worker
        thread never touches tkinter StringVars or mutable instance data.
        confirmed is True when the teacher has pressed "Generate anyway".
        """
        # One batch at a time. The flag, not the button's state, is what
        # stops a second worker: button state can be changed from elsewhere.
        if self._generating or self._loading:
            return

        # The rows in memory must be from the spreadsheet named on screen.
        # Another one's PDFs would be saved in this one's folder.
        if self._other_spreadsheet_chosen():
            self._say_load_first_tab3()
            return

        # Check if any records are selected
        selected_count = sum(1 for item in self.selected_rows.values() if item['selected'])
        if selected_count == 0:
            self._set_strip_tab3(
                'warning', "No rows are selected. Click a row to select it, or press "
                           "Select All, then press Generate.")
            return

        # The form chosen now must be the form that was analysed. If it was
        # changed after the data was loaded, read it, re-check the data and
        # stop here so the teacher sees the new checks before any file is
        # written.
        pdf_path = self.pdf_template_path.get()
        if self._pdf_needs_analysis(pdf_path):
            if not pdf_path or not os.path.exists(pdf_path):
                self._form_unusable_tab3(
                    "The PDF form could not be found. Choose it again, then "
                    "press Load & Preview Data.", "The PDF form could not be found")
                return
            if not self._analyse_for_generate(pdf_path):
                return
            self._auto_map_fields()
            self._rebuild_preview_treeview()
            self._load_counts = None
            self.validate_data_tab3()
            self.show_preview_tab3()
            self.root.after_idle(self.select_all_tab3)
            self._set_strip_tab3(
                'warning', "The form was changed after the data was loaded, so it "
                           "has been read again. Check the list, then press "
                           "Generate again.")
            return

        # A click on Generate does not always take the keyboard from the box.
        self.file_names_done()

        # Rows whose PDF would lose something (a value cut off, a box left
        # unticked) do not block the batch: the teacher may know better. They
        # are asked once, in the strip. Never a message box.
        if not confirmed:
            self._recheck_selection_tab3()      # anything still waiting to be checked
            if self._check_error_rows:
                # Rows with a critical field missing are counted with them.
                self._ask_generate_anyway_tab3(
                    len(self._check_error_rows | self._missing_critical_rows))
                return

        # ── Snapshot all shared state in the main thread ──
        names = generation.check_pattern(
            self._naming_ctx(), self.df, self._selected_indices_tab3())
        problem = self._pattern_problem_words(names)
        self._names_note = f"{problem}, so the standard names were used." if problem else ''
        ctx = {
            'filename_pattern': names.pattern,      # '' is the standard names
            'pdf_path': self.pdf_template_path.get(),
            'excel_path': self.excel_file_path.get(),
            'df': self.df.copy(),
            'selected_indices': [
                item['index'] for item in self.selected_rows.values()
                if item['selected']
            ],
            'analyzed_fields': copy.deepcopy(self.analyzed_fields),
            'pdf_fields': list(self.pdf_fields) if hasattr(self, 'pdf_fields') else [],
            'school_name': self.settings.school_name or "School",
            'school_year': self.settings.school_year or str(datetime.now().year),
            'combed_padding': self.settings.combed_field_padding,
            'combed_align': self.settings.combed_field_align,
            'output_dir': self.output_dir_path.get().strip() or '',
            # The name on Tab 1 is set by analysis and by template load. Using
            # current_template alone called every file "…_Form …" until the
            # teacher happened to save a template.
            'template_name': (self.template_name_var.get().strip()
                              or (self.current_template.template_name
                                  if self.current_template else '')
                              or 'Form'),
            # Ticked on the Generate tab; kept for the session only.
            'combine': bool(self.combine_var_tab3.get())
                       if hasattr(self, 'combine_var_tab3') else False,
        }

        # Reset progress bar and disable button
        self._generating = True
        self._cancel_requested = False
        self._run_files = {'summary': None, 'combined': None, 'combine_failed': False}
        self.progress_var_tab3.set(0)
        self.results_frame_tab3.pack_forget()   # clear the previous run's result
        self.generate_btn_tab3.config(state=tk.DISABLED)
        self._show_run_controls_tab3(True)
        noun = "PDF" if selected_count == 1 else "PDFs"
        self._set_strip_tab3('info', f"Creating {selected_count} {noun}...")
        self.update_status(f"Creating {selected_count} {'PDF' if selected_count == 1 else 'PDFs'}...", 'info')

        # Start generation in background thread with snapshot
        thread = threading.Thread(target=self.run_generation_tab3, args=(ctx,))
        thread.daemon = True
        self._generation_thread = thread
        thread.start()

    def _ask_generate_anyway_tab3(self, problems):
        """Ask in the strip whether to generate rows that have problems."""
        self._clear_run_display_tab3()
        text = ("1 row has a problem that will change what is printed. Generate anyway?"
                if problems == 1 else
                f"{problems} rows have problems that will change what is printed. "
                f"Generate anyway?")
        self._set_strip_tab3(
            'error', text,
            buttons=[("Generate anyway", self.generate_anyway_tab3),
                     ("Go back and fix the rows", self.go_back_tab3)],
            primary=1,
            focus=1)        # the keyboard lands on the choice that writes nothing

    def generate_anyway_tab3(self):
        """"Generate anyway": the problems were read; make the PDFs."""
        self.start_generation_tab3(confirmed=True)

    def go_back_tab3(self):
        """"Go back and fix the rows": nothing is written; the check is shown again."""
        self._show_check_summary_tab3()
        if hasattr(self, 'validation_text_tab3') and hasattr(self.validation_text_tab3, 'focus_set'):
            self.validation_text_tab3.focus_set()

    def cancel_generation_tab3(self):
        """Cancel: stop after the PDF being written. Files already made stay."""
        if not self._generating:
            return
        self._cancel_requested = True
        if hasattr(self, 'cancel_btn_tab3'):
            self.cancel_btn_tab3.config(state=tk.DISABLED, text="Stopping...")
        self._set_strip_tab3('info', "Stopping after the PDF being written...")

    def _batch_ended_tab3(self, handler, args, stopped_of=None):
        """Main thread: the worker has finished, stopped or failed.

        Every way a batch can end comes through here, so the running flag is
        always cleared before the result is shown. handler is
        generation_complete_tab3 or _show_generation_error.
        """
        if self._closing:
            return
        self._generating = False
        self._cancel_requested = False
        self._show_run_controls_tab3(False)
        self._hide_close_confirm()
        if stopped_of is None:
            handler(*args)
        else:
            handler(*args, stopped_of=stopped_of)

    def run_generation_tab3(self, ctx):
        """Run PDF generation in a background thread.

        Uses only the snapshot *ctx* dict — never reads tkinter
        StringVars or mutable instance state directly.
        """
        try:
            # Determine output folder: use custom dir if set, else default
            if ctx['output_dir'] and os.path.isdir(ctx['output_dir']):
                output_folder = ctx['output_dir']
            else:
                excel_dir = os.path.dirname(ctx['excel_path'])
                output_folder = os.path.join(excel_dir, "Completed Applications")
            os.makedirs(output_folder, exist_ok=True)

            # Open the PDF template ONCE for the whole batch — opening per-student
            # re-parses the cross-ref table and object stream every iteration, which
            # dominates wall-clock time on batches of 50+ students. (C3)
            reader = PdfReader(ctx['pdf_path'])
            ctx['_reader'] = reader
            try:
                total = len(ctx['selected_indices'])
                success_count = 0
                error_details = []
                warning_details = []  # advisory notes for rows that DID generate
                summary_rows = []     # one per selected row, for the run summary
                created_paths = []    # the PDFs written, in order, for the combined PDF

                critical = [f for f in ctx['analyzed_fields'] if f.is_critical]
                import time as _time
                _last_progress_time = _time.monotonic()

                stopped = False
                for i, idx in enumerate(ctx['selected_indices']):
                    # Stop between rows, never mid-file: on Cancel, on "Stop
                    # and close", or if the window is closing. Leaving the
                    # loop here still runs the enclosing `finally:
                    # reader.close()`, so the template PDF is released cleanly
                    # and no further files are written.
                    if self._closing or self._cancel_requested:
                        stopped = True
                        # The rows not reached go in the summary as skipped.
                        for later in ctx['selected_indices'][i:]:
                            later_parts = generation.build_output_name(
                                ctx, ctx['df'].loc[later], later, critical)[0]
                            summary_rows.append({
                                'row': data_loading.excel_row_number(later),
                                'identifier': '_'.join(later_parts),
                                'status': 'skipped', 'file': '', 'note': ''})
                        break
                    # idx is the DataFrame index *label* captured via iterrows()
                    # in show_preview_tab3, so look up by label (.loc), not by
                    # position (.iloc). These coincide for the default 0,1,2…
                    # index but .loc stays correct if the index is ever
                    # non-default — preventing a silent wrong-row fill.
                    row = ctx['df'].loc[idx]
                    # The row number Excel shows (headings are row 1), so the
                    # log, the screen and the fallback file name all agree.
                    excel_row = data_loading.excel_row_number(idx)
                    name_parts, blank_critical, filename = generation.build_output_name(
                        ctx, row, idx, critical)
                    output_path = generation.unique_output_path(
                        os.path.join(output_folder, filename))

                    try:
                        row_warnings = list(self._generate_single_pdf(ctx, row, output_path) or [])
                        if blank_critical:
                            # Used to report "generated cleanly" for a row with
                            # no name at all.
                            row_warnings.append(
                                f"no value for {', '.join(blank_critical)} — "
                                f"check this file before sending it")
                        success_count += 1
                        created_paths.append(output_path)
                        summary_rows.append({
                            'row': excel_row, 'identifier': '_'.join(name_parts),
                            'status': 'check' if row_warnings else 'created',
                            # The real name on disk, with any "(n)" added.
                            'file': os.path.basename(output_path),
                            'note': '; '.join(row_warnings)})
                        status_text = f"Created: {filename}"
                        for w in (row_warnings or []):
                            detail = f"{'_'.join(name_parts)}: {w}"
                            warning_details.append(detail)
                        # app.log holds no student data: names and cell values
                        # stay on screen. Teachers send this file with bug
                        # reports and it often sits in a synced Documents folder.
                        if row_warnings:
                            self.logger.warning(
                                "Generation warnings for spreadsheet row %s: %d",
                                excel_row, len(row_warnings))
                    except Exception as e:
                        row_label = '_'.join(name_parts) if name_parts else f'Row_{excel_row}'
                        err_str = str(e)
                        error_details.append(f"{row_label}: {err_str}")
                        summary_rows.append({
                            'row': excel_row, 'identifier': '_'.join(name_parts),
                            'status': 'failed', 'file': '', 'note': err_str})
                        # Exception text can hold the output path, i.e. the name.
                        self.logger.error("Generation failed for spreadsheet row %s: %s",
                                          excel_row, type(e).__name__)
                        status_text = f"Error: {row_label} - {err_str}"

                    # Throttled progress: update every 10th record or 200ms
                    progress = ((i + 1) / total) * 100
                    _now = _time.monotonic()
                    if i % 10 == 0 or (_now - _last_progress_time) >= 0.2:
                        _last_progress_time = _now
                        self._post_to_ui(self.update_progress_tab3, progress, status_text, i+1, total)

                # The run summary: a workbook beside the PDFs saying what
                # happened to each row. Written for a cancelled batch too, and
                # when the window is closing, so a batch cut short still
                # leaves a record of which rows were made.
                run_files = {'summary': None, 'combined': None, 'combine_failed': False}
                run_files['summary'] = self._write_run_summary(
                    output_folder, summary_rows, ctx['template_name'])

                if stopped:
                    self._post_to_ui(self._note_run_files_tab3, run_files)
                    self._post_to_ui(
                        self._batch_ended_tab3, self.generation_complete_tab3,
                        (success_count, output_folder, error_details, warning_details),
                        total,
                    )
                    return

                # Always dispatch final 100% progress state
                self._post_to_ui(self.update_progress_tab3, 100, "Complete", total, total)

                # One combined PDF for printing, when asked for. It is not
                # one of the N PDFs and is not a row of the summary.
                if ctx.get('combine') and created_paths and not self._closing:
                    self._post_to_ui(self._show_combining_tab3)
                    run_files['combined'] = self._make_combined_pdf(
                        created_paths, output_folder, ctx['template_name'])
                    run_files['combine_failed'] = run_files['combined'] is None

                self._post_to_ui(self._note_run_files_tab3, run_files)
                self._post_to_ui(
                    self._batch_ended_tab3, self.generation_complete_tab3,
                    (success_count, output_folder, error_details, warning_details),
                )

            finally:
                reader.close()

        except Exception as e:
            err_msg = str(e)  # Capture before 'e' goes out of scope (PEP 3110)
            crash_summary = diagnostics.safe_summary(e)
            self.logger.error("Generation batch failed: %s", crash_summary)
            self._post_to_ui(self._batch_ended_tab3, self._show_generation_error, (err_msg,))

    def _write_run_summary(self, output_folder, rows, template_name):
        """Worker thread: write the run summary. Returns its path, or None.

        A summary that cannot be written never changes the batch's result.
        The rows name students and the error text can hold a path, so only
        the kind of error is logged.
        """
        try:
            if not os.path.isdir(output_folder):
                return None
            return run_summary.write_summary(
                output_folder, rows, template_name=template_name,
                generated_at=datetime.now())
        except Exception as e:
            self.logger.warning("Run summary not written: %s", type(e).__name__)
            return None

    def _make_combined_pdf(self, pdf_paths, output_folder, template_name):
        """Worker thread: join the batch's PDFs into one. Returns its path, or None.

        pypdf only, so this is safe off the main thread. The individual PDFs
        are already written and are not touched.
        """
        try:
            safe_template = generation._safe(template_name or 'Form')
            return combine_pdf.combine(
                pdf_paths,
                os.path.join(output_folder, f"{safe_template} - all for printing.pdf"))
        except Exception as e:
            self.logger.warning("Combined PDF not made: %s", type(e).__name__)
            return None

    def _show_combining_tab3(self):
        """Main thread: say the combined PDF is being made."""
        if self._closing:
            return
        self._set_strip_tab3('info', "Making the combined PDF...")
        if hasattr(self, 'progress_label_tab3'):
            self.progress_label_tab3.config(text="Making the combined PDF...")
        if hasattr(self, 'cancel_btn_tab3'):
            self.cancel_btn_tab3.config(state=tk.DISABLED)   # every PDF is already written

    def _note_run_files_tab3(self, run_files):
        """Main thread: remember what the batch left beside its PDFs."""
        self._run_files = dict(run_files)

    # Moved to generation.py; same functions under their old names.
    _generate_single_pdf = generation._generate_single_pdf
    format_value_tab3 = staticmethod(generation.format_value_tab3)

    def update_progress_tab3(self, progress, status, current, total):
        """Update progress for Tab 3."""
        if self._closing:
            return
        self.progress_var_tab3.set(progress)
        self.progress_label_tab3.config(text=f"[{current}/{total}] {status}")
        if self._generating and not self._cancel_requested:
            self._set_strip_tab3('info', f"Creating PDFs: {current} of {total}")

    def _open_last_output_folder(self):
        """Open the folder the last batch was written to."""
        folder = getattr(self, '_last_output_folder', None)
        if not folder or not os.path.isdir(folder):
            return
        _open_in_system(folder)

    def _open_last_summary(self):
        """Open the last batch's run summary in the spreadsheet program."""
        path = self._run_files.get('summary')
        if not path or not os.path.isfile(path):
            return
        _open_in_system(path)

    def _show_generation_error(self, msg: str):
        """Report a whole-batch failure inline (never a modal — see CLAUDE.md)."""
        self._set_strip_tab3('error', "Generation failed. No PDFs were created.")
        self._show_results_panel_tab3(msg, open_folder=False)
        self.update_status("Generation failed", 'error')
        self.update_selection_count_tab3()   # button back on, with the right label

    @staticmethod
    def batch_summary(success_count, warning_details, error_details, stopped_of=None):
        """(kind, text) for the status strip when a batch ends.

        kind follows the content: any failure is 'error'; values to check, or
        a batch stopped early, are 'warning'; otherwise 'success'. Words
        only: emoji draw differently on Windows and macOS and ignore the
        palette.
        """
        noun = "PDF" if (stopped_of or success_count) == 1 else "PDFs"
        if stopped_of is not None:
            parts = [f"Stopped. {success_count} of {stopped_of} {noun} created."]
        else:
            parts = [f"{success_count} {noun} created."]
        if warning_details:
            parts.append(f"{len(warning_details)} to check.")
        if error_details:
            parts.append(f"{len(error_details)} failed.")
        if error_details:
            kind = 'error'
        elif warning_details or stopped_of is not None:
            kind = 'warning'
        else:
            kind = 'success'
        return kind, " ".join(parts)

    def generation_complete_tab3(self, success_count, output_folder,
                                 error_details=None, warning_details=None,
                                 stopped_of=None):
        """Show the batch result inline on Tab 3.

        Deliberately dialog-free. Three stacked modal dialogs used to fire
        here, any of which could open behind the main window on macOS and
        freeze the app (CLAUDE.md). An inline panel also leaves a record the
        teacher can re-read, and has no 20-item cap.

        stopped_of is the number of PDFs that were asked for when the batch
        was stopped early (Cancel); None for a batch that ran to the end.
        """
        error_details = error_details or []
        warning_details = warning_details or []

        self.progress_label_tab3.config(text="")
        self.update_selection_count_tab3()   # re-enable button with correct state
        self._last_output_folder = output_folder

        kind, summary = self.batch_summary(
            success_count, warning_details, error_details, stopped_of)
        run_files = self._run_files
        if run_files['combine_failed']:
            # Not a failed batch: every student's own PDF is there.
            summary += " The combined PDF could not be made. The individual PDFs are fine."
            if kind == 'success':
                kind = 'warning'
        self._set_strip_tab3(kind, summary)

        # The folder's name only: a full path filled the line with slashes.
        # The whole path is on the Open Output Folder button (hover or focus).
        folder_name = os.path.basename(str(output_folder).rstrip('/\\')) or str(output_folder)
        detail_lines = [f"Saved in the folder {elide(folder_name)}."]
        self._remember_paths(output_dir=self.output_dir_path.get().strip())
        if run_files['summary']:
            detail_lines.append("A summary of this run was saved as "
                                f"{os.path.basename(run_files['summary'])}.")
        if run_files['combined']:
            detail_lines.append("One combined PDF for printing was saved as "
                                f"{os.path.basename(run_files['combined'])}.")
        if run_files['combine_failed']:
            detail_lines.append(
                "The combined PDF could not be made. The individual PDFs are fine.")
        if self._names_note:
            detail_lines.append(self._names_note)
        detail_lines.append("")
        if stopped_of is not None:
            detail_lines.append(
                "The files already created are in the output folder. The other "
                "rows were not started.")
            detail_lines.append("")
        if error_details:
            detail_lines.append("These rows could not be generated:")
            detail_lines.extend(f"  • {d}" for d in error_details)
            detail_lines.append("")
        if warning_details:
            detail_lines.append(
                "These files WERE created, but some values need a quick check:")
            detail_lines.extend(f"  • {w}" for w in warning_details)
            detail_lines.append("")
        if not error_details and not warning_details and stopped_of is None:
            detail_lines.append("All records generated cleanly.")

        self._show_results_panel_tab3("\n".join(detail_lines), open_folder=True,
                                      open_summary=bool(run_files['summary']))
        self._stopped_showing = stopped_of is not None

        if error_details:
            self.update_status(
                f"Generation finished with {len(error_details)} error(s)", 'error')
        elif stopped_of is not None:
            self.update_status(
                f"Stopped: {success_count} of {stopped_of} PDFs created", 'warning')
        elif warning_details:
            self.update_status(
                f"Finished: {len(warning_details)} to check",
                'warning')
        else:
            self.update_status("Finished: every PDF was created", 'success')


def main():
    # Crash capture before anything else. The hooks write type names and code
    # locations only (diagnostics.py), so app.log stays free of student data.
    diagnostics.install(app_logger())
    if not smoke_mode.requested():
        # Open app.log now, so a failure while building the window is on record.
        # (A build-check run opens its own log in its scratch folder instead.)
        _setup_app_logging(_resolve_data_dir())

    # On Windows, set the AppUserModelID BEFORE creating any windows.
    # This tells the Windows taskbar to use the .exe's embedded icon
    # instead of the default tkinter/ttkbootstrap feather icon.
    if sys.platform == 'win32':
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(
            'Antigravity.BulkPDFGenerator.v2'
        )

    # Must be called before Tk window creation for best DPI results
    from ttkbootstrap.utility import enable_high_dpi_awareness
    enable_high_dpi_awareness()

    root = tk.Tk()
    # Tk reports errors in button commands and after() callbacks here, not
    # through sys.excepthook. Set before the build-check block below, which
    # swaps in its own handler for its run.
    root.report_callback_exception = diagnostics.tk_callback_handler(app_logger())

    # Force window to front on launch
    root.lift()
    root.attributes('-topmost', True)
    root.after(100, lambda: root.attributes('-topmost', False))

    # Apply ttkbootstrap theme + custom styles
    resolve_font_family()   # check for Inter now that Tk exists
    apply_dark_theme(root)

    # Windows icon must be set AFTER ttkbootstrap theme (Style() can reset icons).
    # iconphoto with a PNG is more reliable than iconbitmap on Windows
    # for controlling the taskbar icon when ttkbootstrap is in use.
    # macOS/Linux icon is handled by _load_app_icon() in BulkPDFGenerator.__init__.
    if sys.platform == 'win32':
        ico_path = get_resource_path('icon.ico')
        png_path = get_resource_path('icon.png')
        if os.path.exists(ico_path):
            root.iconbitmap(default=ico_path)
            root.iconbitmap(ico_path)
        if os.path.exists(png_path):
            _img = Image.open(png_path).convert('RGBA')
            _icon = ImageTk.PhotoImage(_img.resize((256, 256), Image.LANCZOS))
            root.iconphoto(True, _icon)
            root._icon_ref = _icon  # prevent garbage collection

    if smoke_mode.requested():
        # Build check only (BULKPDF_SMOKE_DIR is set): fill one invented form,
        # write a marker and exit. Never returns.
        smoke_mode.run(root, BulkPDFGenerator)

    app = BulkPDFGenerator(root)
    # Now there is a status bar: also tell the teacher, in one plain line.
    root.report_callback_exception = diagnostics.tk_callback_handler(
        app.logger, on_error=app._callback_failed)
    root.mainloop()


if __name__ == "__main__":
    main()
