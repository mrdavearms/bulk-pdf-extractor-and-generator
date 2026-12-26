"""Dialog windows for Bulk PDF Generator.

Moved unchanged from pdf_generator.py, which still re-exports every name.
"""

import sys
import tkinter as tk
import tkinter.font as tkfont
import ttkbootstrap as ttk
from datetime import datetime

from generation import _guess_data_type
from theme import (
    COLORS, font, FONT_SIZE_SMALL, FONT_SIZE_TITLE,
    SPACE_XS, SPACE_SM, SPACE_LG, SPACE_XL, SPACE_XXL,
)
from widgets import (
    Tooltip, elide, wrap_to_width, wheel_units, touchpad_delta_y,
    scroll_canvas_pixels, scroll_into_view,
)


def _text_width(chars):
    """The width in pixels of about that many characters of small text."""
    return tkfont.Font(font=font(FONT_SIZE_SMALL)).measure('n') * chars


def _dialog_heading(dialog, title, explanation):
    """The top of every dialog: a title and one or two plain sentences."""
    C = COLORS
    tk.Label(dialog, text=title, font=font(FONT_SIZE_TITLE, 'bold'),
             fg=C['text_primary'], bg=C['bg_elevated'],
             anchor=tk.W).pack(fill=tk.X, padx=SPACE_XL, pady=(SPACE_XL, SPACE_XS))
    # Starts at a comfortable line length, so a dialog sized from its
    # content is not as wide as its longest sentence; then follows the width.
    wrap_to_width(tk.Label(
        dialog, text=explanation, font=font(FONT_SIZE_SMALL),
        fg=C['text_secondary'], bg=C['bg_elevated'], wraplength=_text_width(56),
        anchor=tk.W, justify=tk.LEFT)).pack(fill=tk.X, padx=SPACE_XL, pady=(0, SPACE_LG))


def _dialog_buttons(dialog, quiet_text, quiet_command, main_text, main_command):
    """The foot of every dialog: the quiet choice, then the filled one, on the right.

    Return presses the filled button (unless another button has the focus),
    Escape and the window's close button the quiet one.
    """
    row = tk.Frame(dialog, bg=COLORS['bg_elevated'])
    row.pack(side=tk.BOTTOM, fill=tk.X, padx=SPACE_XL, pady=(SPACE_SM, SPACE_XL))
    main = ttk.Button(row, text=main_text, command=main_command, bootstyle='primary')
    main.pack(side=tk.RIGHT)
    quiet = ttk.Button(row, text=quiet_text, command=quiet_command,
                       bootstyle='outline-primary')
    quiet.pack(side=tk.RIGHT, padx=(0, SPACE_SM))
    # Tab reaches the filled button last, as it reads; it was made first.
    quiet.lower(main)

    def on_return(event):
        if event.widget.winfo_class() == 'TButton':
            return None     # the focused button's own Return binding presses it
        main_command()
        return 'break'

    dialog.bind('<Return>', on_return)
    dialog.bind('<KP_Enter>', on_return)
    dialog.bind('<Escape>', lambda e: quiet_command())
    dialog.protocol('WM_DELETE_WINDOW', quiet_command)
    return quiet, main


class _SaysProblemsInline:
    """A dialog that says what to fix in a line of its own.

    A message box over a dialog can open behind it on macOS, invisible but
    still modal, and freeze the app.
    """

    problem_text = ''   # what the line last said

    def _show_problem(self, text):
        self.problem_text = text
        if hasattr(self, 'problem_label'):   # no window (tests)
            self.problem_label.config(text=text)


class SchoolSetupDialog(_SaysProblemsInline, tk.Toplevel):
    """The school name and year, opened from the header's school link."""

    def __init__(self, parent, current_name: str = "", current_year: str = ""):
        super().__init__(parent)
        self.title("School details")
        self.configure(bg=COLORS['bg_elevated'])
        self.resizable(False, False)
        self.transient(parent)

        self.result_name = None
        self.result_year = None
        C = COLORS

        _dialog_heading(self, "School details",
                        "Used in the names of the PDF files. Saved on this computer, "
                        "so you only enter them once.")

        # Form area
        form = tk.Frame(self, bg=C['bg_elevated'])
        form.pack(padx=SPACE_XL, fill=tk.X)

        # School name
        tk.Label(
            form,
            text="School name",
            font=font(FONT_SIZE_SMALL, 'bold'),
            fg=C['text_primary'],
            bg=C['bg_elevated'],
            anchor=tk.W,
        ).pack(fill=tk.X, pady=(0, SPACE_XS))

        self.name_var = tk.StringVar(value=current_name)
        name_entry = ttk.Entry(form, textvariable=self.name_var, width=45)
        name_entry.pack(fill=tk.X, pady=(0, SPACE_LG))
        name_entry.focus_set()

        # Academic year
        tk.Label(
            form,
            text="Year",
            font=font(FONT_SIZE_SMALL, 'bold'),
            fg=C['text_primary'],
            bg=C['bg_elevated'],
            anchor=tk.W,
        ).pack(fill=tk.X, pady=(0, SPACE_XS))

        # Default to current year if not provided
        if not current_year:
            current_year = str(datetime.now().year)
        self.year_var = tk.StringVar(value=current_year)
        year_entry = ttk.Entry(form, textvariable=self.year_var, width=10)
        year_entry.pack(anchor=tk.W, pady=(0, SPACE_SM))
        self._name_entry, self._year_entry = name_entry, year_entry

        # What to fix, when Save is pressed with something missing.
        self.problem_label = tk.Label(
            self, text="", font=font(FONT_SIZE_SMALL), fg=C['error'], bg=C['bg_elevated'],
            anchor=tk.W, justify=tk.LEFT, wraplength=_text_width(56))
        wrap_to_width(self.problem_label).pack(fill=tk.X, padx=SPACE_XL)

        _dialog_buttons(self, "Cancel", self.on_cancel, "Save", self.on_save)

        # Defer geometry calculation + grab to avoid flushing AppKit layout queue.
        # Consolidated into a single after() to avoid timer ordering issues.
        def _position_and_show():
            self.update_idletasks()
            width = self.winfo_reqwidth()
            height = self.winfo_reqheight()
            x = parent.winfo_x() + (parent.winfo_width() // 2) - (width // 2)
            y = parent.winfo_y() + (parent.winfo_height() // 2) - (height // 2)
            self.geometry(f"{width}x{height}+{x}+{y}")
            self.lift()
            self.attributes('-topmost', True)
            self.after(100, lambda: self.attributes('-topmost', False))
            self.grab_set()
            name_entry.focus_set()
        self.after(10, _position_and_show)

    def on_cancel(self):
        """Cancel, Escape or the window's close button: nothing changes."""
        self.result_name = None
        self.result_year = None
        self.destroy()

    def on_save(self):
        name = self.name_var.get().strip()
        year = self.year_var.get().strip()
        if not name:
            self._show_problem("Enter your school name, then press Save.")
            if hasattr(self, '_name_entry'):
                self._name_entry.focus_set()
            return
        if not year:
            self._show_problem("Enter the academic year, then press Save.")
            if hasattr(self, '_year_entry'):
                self._year_entry.focus_set()
            return
        self.result_name = name
        self.result_year = year
        self.destroy()


class TemplateNameDialog(_SaysProblemsInline, tk.Toplevel):
    """Dialog for naming a template before analysis."""

    def __init__(self, parent, suggested_name: str):
        super().__init__(parent)
        self.title("Template name")
        self.configure(bg=COLORS['bg_elevated'])
        self.resizable(False, False)
        self.transient(parent)

        self.result = None
        C = COLORS

        _dialog_heading(self, "Name this template",
                        "The form's fields and your matches are saved under this name, "
                        "so you can use them again.")

        # Name entry
        name_frame = tk.Frame(self, bg=C['bg_elevated'])
        name_frame.pack(padx=SPACE_XL, fill=tk.X)

        tk.Label(name_frame, text="Template name",
                 font=font(FONT_SIZE_SMALL, 'bold'), fg=C['text_primary'],
                 bg=C['bg_elevated']).pack(anchor=tk.W, pady=(0, SPACE_XS))

        self.name_var = tk.StringVar(value=suggested_name)
        name_entry = ttk.Entry(name_frame, textvariable=self.name_var, width=50)
        name_entry.pack(fill=tk.X)
        name_entry.focus_set()

        tk.Label(
            name_frame,
            text="Suggested from the PDF's file name. Change it if you like.",
            font=font(FONT_SIZE_SMALL),
            fg=C['text_secondary'],
            bg=C['bg_elevated'],
        ).pack(anchor=tk.W, pady=(SPACE_XS, SPACE_SM))

        # What to fix, when the button is pressed with no name.
        self.problem_label = tk.Label(
            self, text="", font=font(FONT_SIZE_SMALL), fg=C['error'], bg=C['bg_elevated'],
            anchor=tk.W, justify=tk.LEFT, wraplength=_text_width(56))
        wrap_to_width(self.problem_label).pack(fill=tk.X, padx=SPACE_XL)
        self._name_entry = name_entry

        _dialog_buttons(self, "Cancel", self.on_cancel, "Use this name", self.on_save)

        # Defer geometry + grab to avoid flushing AppKit layout queue
        def _position_and_show():
            self.update_idletasks()
            width = self.winfo_reqwidth()
            height = self.winfo_reqheight()
            x = parent.winfo_x() + (parent.winfo_width() // 2) - (width // 2)
            y = parent.winfo_y() + (parent.winfo_height() // 2) - (height // 2)
            self.geometry(f"{width}x{height}+{x}+{y}")
            self.lift()
            self.attributes('-topmost', True)
            self.after(100, lambda: self.attributes('-topmost', False))
            self.grab_set()
            name_entry.focus_set()
        self.after(10, _position_and_show)

    def on_save(self):
        self.result = self.name_var.get().strip()
        if not self.result:
            self._show_problem("Enter a name for this template, then press Use this name.")
            if hasattr(self, '_name_entry'):
                self._name_entry.focus_set()
            return
        self.destroy()

    def on_cancel(self):
        self.result = None
        self.destroy()


def _field_type_detail(field) -> str:
    """Human-readable field-type label for the audit dialog.

    Appends the valid options for choice fields (dropdown/listbox) or a short
    tick hint for checkbox/radio fields, so the user knows what spreadsheet
    values will fill the field. Plain type name for everything else.
    """
    detail = field.field_type
    if field.options:
        shown = ", ".join(field.options[:4])
        if len(field.options) > 4:
            shown += "…"
        detail += f"  ({shown})"
    elif field.on_states:
        detail += "  (tick: Yes/No, X, 1/0)"
    return detail


class FieldTypeAuditDialog(_SaysProblemsInline, tk.Toplevel):
    """Dialog for reviewing and setting field types and data types."""

    DATA_TYPE_OPTIONS = ['Text', 'Number', 'Date (DD/MM/YYYY)']
    _LABEL_TO_VALUE = {'Text': 'text', 'Number': 'number', 'Date (DD/MM/YYYY)': 'date'}
    _VALUE_TO_LABEL = {v: k for k, v in _LABEL_TO_VALUE.items()}

    FIELD_TYPE_OPTIONS = ['Text', 'Text-Combed']
    _EDITABLE_FIELD_TYPES = {'Text', 'Text-Combed'}  # Types the user can toggle between

    def __init__(self, parent, fields: list, preconfigured: set = None):
        super().__init__(parent)
        self.title("Review field types")
        self.configure(bg=COLORS['bg_elevated'])
        self.transient(parent)

        self.fields = fields
        self.preconfigured = preconfigured or set()
        self.result = None  # Will be list of dicts on OK
        C = COLORS

        _dialog_heading(self, "Review field types",
                        "Check how each field will be filled. A Text-Combed field has one "
                        "box per letter and needs its number of boxes.")

        # What to fix and the buttons are packed first, from the bottom, so
        # a long list never pushes them out of the window.
        _dialog_buttons(self, "Skip: keep these types", self.on_skip, "Apply", self.on_apply)

        # What to fix, when Apply is pressed with a length missing.
        self.problem_label = tk.Label(
            self, text="", font=font(FONT_SIZE_SMALL), fg=C['error'], bg=C['bg_elevated'],
            anchor=tk.W, justify=tk.LEFT, wraplength=_text_width(56))
        wrap_to_width(self.problem_label).pack(side=tk.BOTTOM, fill=tk.X, padx=SPACE_XL)

        # Scrollable frame for field list
        list_outer = tk.Frame(self, bg=C['border_subtle'], padx=1, pady=1)
        list_outer.pack(fill=tk.BOTH, expand=True, padx=SPACE_XL, pady=(0, SPACE_SM))

        canvas = tk.Canvas(list_outer, bg=C['bg_surface'], highlightthickness=0)
        scrollbar = ttk.Scrollbar(list_outer, orient=tk.VERTICAL, command=canvas.yview)
        self.inner_frame = tk.Frame(canvas, bg=C['bg_surface'])
        self._canvas = canvas

        # Debounced <Configure> (same pattern as ScrollableFrame)
        self._config_pending = False
        def _on_configure(event):
            if not self._config_pending:
                self._config_pending = True
                canvas.after_idle(_update_scrollregion)
        def _update_scrollregion():
            self._config_pending = False
            canvas.configure(scrollregion=canvas.bbox('all'))
        self.inner_frame.bind('<Configure>', _on_configure)

        window_id = canvas.create_window((0, 0), window=self.inner_frame, anchor=tk.NW)
        canvas.configure(yscrollcommand=scrollbar.set)
        # The rows fill the width of the list.
        canvas.bind('<Configure>', lambda e: canvas.itemconfigure(
            window_id, width=max(e.width, self.inner_frame.winfo_reqwidth())))

        canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

        # Mousewheel scrolling: one binding on the dialog, switched on while
        # the pointer is over the list (<Enter>/<Leave> on the canvas), so it
        # works over the rows' labels and boxes as well as bare background.
        # (Per-widget bindings created ~250 of them.)
        self._wheel_over_list = False

        def _pointer_over_list(event):
            try:
                w = self.winfo_containing(event.x_root, event.y_root)
            except (tk.TclError, KeyError):
                return False
            while w is not None:
                if w is list_outer:
                    return True
                w = w.master
            return False

        def _on_enter(event=None):
            self._wheel_over_list = True

        def _on_leave(event):
            # Moving onto a row inside the list also "leaves" the canvas.
            self._wheel_over_list = _pointer_over_list(event)

        def _on_mousewheel(event):
            if self._wheel_over_list:
                first, last = canvas.yview()
                if first > 0.0 or last < 1.0:
                    canvas.yview_scroll(wheel_units(event), 'units')
            return 'break'

        def _on_touchpad(event):
            if self._wheel_over_list:
                scroll_canvas_pixels(canvas, -touchpad_delta_y(event))
            return 'break'

        canvas.bind('<Enter>', _on_enter)
        canvas.bind('<Leave>', _on_leave)
        if sys.platform == 'linux':
            self.bind('<Button-4>', _on_mousewheel)
            self.bind('<Button-5>', _on_mousewheel)
        else:
            self.bind('<MouseWheel>', _on_mousewheel)
            try:
                self.bind('<TouchpadScroll>', _on_touchpad)   # Tk 9 trackpads
            except tk.TclError:
                pass

        def _follow_focus(event):
            # Tab to a row below the fold and the list follows.
            canvas.after_idle(lambda: event.widget.winfo_exists() and scroll_into_view(
                canvas, self.inner_frame, event.widget))

        # One grid for the heading row and every field, so each heading sits
        # over its column whatever is in it.
        grid = self.inner_frame
        grid.columnconfigure(0, weight=1)
        self._name_slack = 0     # how much wider the longest field name is than its column
        for column, hdr_text in enumerate(("Field name", "Kind of field", "Filled as", "Boxes")):
            tk.Label(grid, text=hdr_text, font=font(FONT_SIZE_SMALL, 'bold'),
                     fg=C['text_secondary'], bg=C['bg_surface'],
                     anchor=tk.W).grid(row=0, column=column, sticky=tk.EW,
                                       padx=SPACE_SM, pady=(SPACE_SM, SPACE_XS))
        tk.Frame(grid, bg=C['border_subtle'], height=1).grid(
            row=1, column=0, columnspan=4, sticky=tk.EW)

        # Field rows
        self.combo_vars = []       # Data type combobox StringVars
        self.ftype_vars = []       # Field type combobox StringVars
        self.length_entries = []   # Length (Entry widget, StringVar) tuples

        for i, field in enumerate(fields):
            grid_row = i + 2

            # Column 1: Field Name (a long one is shortened; hover for all of it)
            lbl_name = tk.Label(grid, text=elide(field.field_name, 34), font=font(FONT_SIZE_SMALL),
                                fg=C['text_primary'], bg=C['bg_surface'],
                                anchor=tk.W)
            # Its column asks for 20 characters and takes whatever more the
            # dialog has, so at large text the other columns are never cut off.
            natural = lbl_name.winfo_reqwidth()
            lbl_name.configure(width=20)
            self._name_slack = max(self._name_slack, natural - lbl_name.winfo_reqwidth())
            lbl_name.grid(row=grid_row, column=0, sticky=tk.EW, padx=SPACE_SM, pady=SPACE_XS)
            if len(field.field_name) > 34:
                Tooltip(lbl_name, field.field_name)

            # Column 2: Field Type (editable for Text types, read-only for others)
            if field.field_type in self._EDITABLE_FIELD_TYPES:
                ftype_var = tk.StringVar(value=field.field_type)
                ftype_combo = ttk.Combobox(grid, textvariable=ftype_var,
                                            values=self.FIELD_TYPE_OPTIONS,
                                            state='readonly', width=14)
                ftype_combo.grid(row=grid_row, column=1, sticky=tk.W, padx=SPACE_SM, pady=SPACE_XS)
                # Bind change handler (closure over index)
                ftype_combo.bind('<<ComboboxSelected>>',
                                 lambda e, idx=i: self._on_field_type_changed(idx))
                ftype_combo.bind('<FocusIn>', _follow_focus, add='+')
            else:
                ftype_var = tk.StringVar(value=field.field_type)
                lbl_ftype = tk.Label(grid, text=elide(_field_type_detail(field), 30),
                                     font=font(FONT_SIZE_SMALL),
                                     fg=C['text_secondary'], bg=C['bg_surface'],
                                     anchor=tk.W)
                lbl_ftype.grid(row=grid_row, column=1, sticky=tk.W, padx=SPACE_SM, pady=SPACE_XS)
            self.ftype_vars.append(ftype_var)

            # Column 3: Data Type
            if field.field_name in self.preconfigured:
                default_type = field.data_type
            elif field.data_type != 'text':
                default_type = field.data_type
            else:
                default_type = _guess_data_type(field.field_name)
            dtype_var = tk.StringVar(value=self._VALUE_TO_LABEL.get(default_type, 'Text'))
            combo = ttk.Combobox(grid, textvariable=dtype_var,
                                 values=self.DATA_TYPE_OPTIONS,
                                 state='readonly', width=16)
            combo.grid(row=grid_row, column=2, sticky=tk.W, padx=SPACE_SM, pady=SPACE_XS)
            combo.bind('<FocusIn>', _follow_focus, add='+')
            self.combo_vars.append(dtype_var)

            # Column 4: Length (enabled only for Text-Combed)
            length_var = tk.StringVar(value=str(field.length) if field.length else "")
            length_entry = ttk.Entry(grid, textvariable=length_var, width=6)
            length_entry.grid(row=grid_row, column=3, sticky=tk.W, padx=SPACE_SM, pady=SPACE_XS)
            length_entry.bind('<FocusIn>', _follow_focus, add='+')
            if field.field_type != 'Text-Combed':
                length_entry.config(state='disabled')
            self.length_entries.append((length_entry, length_var))

        # Defer geometry + grab to avoid flushing AppKit layout queue
        _fields_count = len(fields)
        def _position_and_show():
            self.update_idletasks()
            # Wide enough for the widest row, never wider than the main window.
            dialog_w = min(max(640, self.inner_frame.winfo_reqwidth() + self._name_slack
                               + 2 * SPACE_XL + SPACE_XXL),
                           max(parent.winfo_width() - SPACE_XL, 480))
            parent_h = parent.winfo_height()
            row_h = (self.inner_frame.winfo_reqheight() // (_fields_count + 2)) if _fields_count else 28
            wanted = self.winfo_reqheight() - canvas.winfo_reqheight() + (_fields_count + 2) * row_h
            dialog_h = min(int(parent_h * 0.9), max(360, wanted))
            x = parent.winfo_x() + (parent.winfo_width() // 2) - (dialog_w // 2)
            y = parent.winfo_y() + (parent_h // 2) - (dialog_h // 2)
            self.geometry(f"{dialog_w}x{dialog_h}+{x}+{y}")
            self.lift()
            self.attributes('-topmost', True)
            self.after(100, lambda: self.attributes('-topmost', False))
            self.grab_set()
            self.focus_set()
        self.after(10, _position_and_show)

    def _on_field_type_changed(self, idx):
        """Enable/disable Length entry when field type changes."""
        new_type = self.ftype_vars[idx].get()
        entry, var = self.length_entries[idx]
        if new_type == 'Text-Combed':
            entry.config(state='normal')
            entry.focus_set()
        else:
            var.set("")
            entry.config(state='disabled')

    def on_apply(self):
        # Validate: any Text-Combed field must have a valid length
        for i, field in enumerate(self.fields):
            ftype = self.ftype_vars[i].get()
            if ftype == 'Text-Combed':
                entry, var = self.length_entries[i]
                length_str = var.get().strip()
                if not length_str or not length_str.isdigit() or int(length_str) < 1:
                    self._show_problem(
                        f"{field.field_name} is set to Text-Combed but has no "
                        "length. Type how many boxes it has, as a number, then "
                        "press Apply.")
                    entry.focus_set()
                    return

        # Collect results
        self.result = []
        for i in range(len(self.fields)):
            dtype = self._LABEL_TO_VALUE[self.combo_vars[i].get()]
            ftype = self.ftype_vars[i].get()
            _, length_var = self.length_entries[i]
            length_str = length_var.get().strip()
            length = int(length_str) if length_str and length_str.isdigit() else None

            self.result.append({
                'data_type': dtype,
                'field_type': ftype,
                'length': length,
            })
        self.destroy()

    def on_skip(self):
        self.result = None
        self.destroy()
