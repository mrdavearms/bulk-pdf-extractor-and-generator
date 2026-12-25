"""Dialog windows for Bulk PDF Generator.

Moved unchanged from pdf_generator.py, which still re-exports every name.
"""

import sys
import tkinter as tk
import ttkbootstrap as ttk
from datetime import datetime

from generation import _guess_data_type
from theme import COLORS, font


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
    """One-time dialog to capture school name and academic year."""

    def __init__(self, parent, current_name: str = "", current_year: str = ""):
        super().__init__(parent)
        self.title("School Setup")
        self.configure(bg=COLORS['bg_elevated'])
        self.resizable(False, False)
        self.transient(parent)

        self.result_name = None
        self.result_year = None
        C = COLORS

        # Title
        tk.Label(
            self,
            text="School Details",
            font=font(18, 'bold'),
            fg=C['text_primary'],
            bg=C['bg_elevated'],
        ).pack(pady=(30, 4))

        tk.Label(
            self,
            text="These details are used in generated PDF filenames\n"
                 "and are saved so you only need to enter them once.",
            font=font(10),
            fg=C['text_secondary'],
            bg=C['bg_elevated'],
            justify=tk.CENTER,
        ).pack(pady=(0, 20))

        # Form area
        form = tk.Frame(self, bg=C['bg_elevated'])
        form.pack(padx=40, fill=tk.X)

        # School name
        tk.Label(
            form,
            text="School Name",
            font=font(10, 'bold'),
            fg=C['text_primary'],
            bg=C['bg_elevated'],
            anchor=tk.W,
        ).pack(fill=tk.X, pady=(0, 4))

        self.name_var = tk.StringVar(value=current_name)
        name_entry = ttk.Entry(form, textvariable=self.name_var, width=45)
        name_entry.pack(fill=tk.X, pady=(0, 4))
        name_entry.focus_set()

        tk.Label(
            form,
            text='e.g. "Wangaratta High School"',
            font=font(9),
            fg=C['text_tertiary'],
            bg=C['bg_elevated'],
            anchor=tk.W,
        ).pack(fill=tk.X, pady=(0, 16))

        # Academic year
        tk.Label(
            form,
            text="Academic Year",
            font=font(10, 'bold'),
            fg=C['text_primary'],
            bg=C['bg_elevated'],
            anchor=tk.W,
        ).pack(fill=tk.X, pady=(0, 4))

        # Default to current year if not provided
        if not current_year:
            current_year = str(datetime.now().year)
        self.year_var = tk.StringVar(value=current_year)
        year_entry = ttk.Entry(form, textvariable=self.year_var, width=10)
        year_entry.pack(anchor=tk.W, pady=(0, 8))
        self._name_entry, self._year_entry = name_entry, year_entry

        # What to fix, when Save is pressed with something missing.
        self.problem_label = tk.Label(
            self, text="", font=font(10), fg=C['error'], bg=C['bg_elevated'])
        self.problem_label.pack(fill=tk.X, padx=40)

        # Save button
        ttk.Button(
            self,
            text="Save",
            command=self.on_save,
            bootstyle='primary',
        ).pack(pady=(8, 25))

        # Bind Enter key
        self.bind('<Return>', lambda e: self.on_save())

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
        self.title("Template Name")
        self.geometry("520x280")
        self.configure(bg=COLORS['bg_elevated'])
        self.transient(parent)

        self.result = None
        C = COLORS

        # Title
        tk.Label(
            self,
            text="Template Name",
            font=font(16, 'bold'),
            fg=C['text_primary'],
            bg=C['bg_elevated'],
        ).pack(pady=(20, 5))

        tk.Label(
            self,
            text="This configuration will be saved for reuse.",
            font=font(10),
            fg=C['text_secondary'],
            bg=C['bg_elevated'],
        ).pack(pady=(0, 15))

        # Name entry
        name_frame = tk.Frame(self, bg=C['bg_elevated'])
        name_frame.pack(pady=10, padx=40, fill=tk.X)

        tk.Label(name_frame, text="Template Name:",
                 font=font(11), fg=C['text_primary'],
                 bg=C['bg_elevated']).pack(anchor=tk.W, pady=(0, 5))

        self.name_var = tk.StringVar(value=suggested_name)
        name_entry = ttk.Entry(name_frame, textvariable=self.name_var, width=50)
        name_entry.pack(fill=tk.X)
        name_entry.focus_set()

        # Auto-generated info
        tk.Label(
            name_frame,
            text="Auto-generated from the PDF filename. Edit above to customise.",
            font=font(9),
            fg=C['text_tertiary'],
            bg=C['bg_elevated'],
        ).pack(anchor=tk.W, pady=(5, 10))

        # Naming option
        self.naming_var = tk.StringVar(value="custom")

        ttk.Radiobutton(
            name_frame,
            text="Use PDF filename (auto-clean)",
            variable=self.naming_var,
            value="auto",
            style='Elevated.TRadiobutton',
        ).pack(anchor=tk.W, pady=2)

        ttk.Radiobutton(
            name_frame,
            text="Custom name (editable above)",
            variable=self.naming_var,
            value="custom",
            style='Elevated.TRadiobutton',
        ).pack(anchor=tk.W, pady=2)

        # What to fix, when Analyze is pressed with no name.
        self.problem_label = tk.Label(
            self, text="", font=font(10), fg=C['error'], bg=C['bg_elevated'])
        self.problem_label.pack(fill=tk.X, padx=40, pady=(8, 0))
        self._name_entry = name_entry

        # Buttons
        button_frame = tk.Frame(self, bg=C['bg_elevated'])
        button_frame.pack(pady=(8, 20), fill=tk.X, padx=40)

        ttk.Button(
            button_frame,
            text="Cancel",
            command=self.on_cancel,
            bootstyle='outline-primary',
        ).pack(side=tk.LEFT)

        ttk.Button(
            button_frame,
            text="Analyze",
            command=self.on_save,
            bootstyle='primary',
        ).pack(side=tk.RIGHT)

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
            self._show_problem("Enter a name for this template, then press Analyze.")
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
        self.title("Review Field Types")
        self.configure(bg=COLORS['bg_elevated'])
        self.transient(parent)

        self.fields = fields
        self.preconfigured = preconfigured or set()
        self.result = None  # Will be list of dicts on OK
        C = COLORS

        # Title
        tk.Label(
            self,
            text="Review Field Types",
            font=font(16, 'bold'),
            fg=C['text_primary'],
            bg=C['bg_elevated'],
        ).pack(pady=(20, 5))

        tk.Label(
            self,
            text="Set each field's type and data format.\n"
                 "Text-Combed fields require a character length.",
            font=font(10),
            fg=C['text_secondary'],
            bg=C['bg_elevated'],
            justify=tk.CENTER,
        ).pack(pady=(0, 15))

        # Scrollable frame for field list
        list_outer = tk.Frame(self, bg=C['bg_elevated'])
        list_outer.pack(fill=tk.BOTH, expand=True, padx=30, pady=(0, 10))

        canvas = tk.Canvas(list_outer, bg=C['bg_surface'], highlightthickness=0)
        scrollbar = ttk.Scrollbar(list_outer, orient=tk.VERTICAL, command=canvas.yview)
        self.inner_frame = tk.Frame(canvas, bg=C['bg_surface'])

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

        canvas.create_window((0, 0), window=self.inner_frame, anchor=tk.NW)
        canvas.configure(yscrollcommand=scrollbar.set)

        canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

        # Mousewheel scrolling — bind on canvas only with Enter/Leave scoping
        # (replaces per-widget binding which created ~250 bindings)
        def _on_mousewheel(event):
            if sys.platform == 'darwin':
                canvas.yview_scroll(int(-1 * event.delta), 'units')
            elif sys.platform == 'linux':
                direction = -1 if event.num == 4 else 1
                canvas.yview_scroll(direction * 3, 'units')
            else:
                canvas.yview_scroll(int(-1 * (event.delta / 120)), 'units')

        def _bind_scroll(event=None):
            canvas.bind('<MouseWheel>', _on_mousewheel)
            if sys.platform == 'linux':
                canvas.bind('<Button-4>', _on_mousewheel)
                canvas.bind('<Button-5>', _on_mousewheel)

        def _unbind_scroll(event=None):
            canvas.unbind('<MouseWheel>')
            if sys.platform == 'linux':
                canvas.unbind('<Button-4>')
                canvas.unbind('<Button-5>')

        canvas.bind('<Enter>', _bind_scroll)
        canvas.bind('<Leave>', _unbind_scroll)

        # Header row
        hdr = tk.Frame(self.inner_frame, bg=C['bg_surface'])
        hdr.pack(fill=tk.X, padx=5, pady=(5, 2))
        for hdr_text, hdr_w in [("Field Name", 26), ("Field Type", 14), ("Data Type", 16), ("Length", 8)]:
            lbl = tk.Label(hdr, text=hdr_text, font=font(10, 'bold'),
                           fg=C['text_primary'], bg=C['bg_surface'], width=hdr_w,
                           anchor=tk.W)
            lbl.pack(side=tk.LEFT)

        # Field rows
        self.combo_vars = []       # Data type combobox StringVars
        self.ftype_vars = []       # Field type combobox StringVars
        self.length_entries = []   # Length (Entry widget, StringVar) tuples

        for i, field in enumerate(fields):
            bg = C['bg_surface'] if i % 2 == 0 else C['bg_elevated']
            row = tk.Frame(self.inner_frame, bg=bg)
            row.pack(fill=tk.X, padx=5, pady=1)

            # Column 1: Field Name
            lbl_name = tk.Label(row, text=field.field_name, font=font(10),
                                fg=C['text_primary'], bg=bg, width=26,
                                anchor=tk.W)
            lbl_name.pack(side=tk.LEFT)

            # Column 2: Field Type (editable for Text types, read-only for others)
            if field.field_type in self._EDITABLE_FIELD_TYPES:
                ftype_var = tk.StringVar(value=field.field_type)
                ftype_combo = ttk.Combobox(row, textvariable=ftype_var,
                                            values=self.FIELD_TYPE_OPTIONS,
                                            state='readonly', width=14)
                ftype_combo.pack(side=tk.LEFT, padx=(2, 0))
                # Bind change handler (closure over index)
                ftype_combo.bind('<<ComboboxSelected>>',
                                 lambda e, idx=i: self._on_field_type_changed(idx))
            else:
                ftype_var = tk.StringVar(value=field.field_type)
                lbl_ftype = tk.Label(row, text=_field_type_detail(field), font=font(10),
                                     fg=C['text_secondary'], bg=bg, width=28,
                                     anchor=tk.W)
                lbl_ftype.pack(side=tk.LEFT, padx=(2, 0))
            self.ftype_vars.append(ftype_var)

            # Column 3: Data Type
            if field.field_name in self.preconfigured:
                default_type = field.data_type
            elif field.data_type != 'text':
                default_type = field.data_type
            else:
                default_type = _guess_data_type(field.field_name)
            dtype_var = tk.StringVar(value=self._VALUE_TO_LABEL.get(default_type, 'Text'))
            combo = ttk.Combobox(row, textvariable=dtype_var,
                                 values=self.DATA_TYPE_OPTIONS,
                                 state='readonly', width=16)
            combo.pack(side=tk.LEFT, padx=(5, 0))
            self.combo_vars.append(dtype_var)

            # Column 4: Length (enabled only for Text-Combed)
            length_var = tk.StringVar(value=str(field.length) if field.length else "")
            length_entry = ttk.Entry(row, textvariable=length_var, width=8)
            length_entry.pack(side=tk.LEFT, padx=(5, 0))
            if field.field_type != 'Text-Combed':
                length_entry.config(state='disabled')
            self.length_entries.append((length_entry, length_var))

        # What to fix, when Apply is pressed with a length missing.
        self.problem_label = tk.Label(
            self, text="", font=font(10), fg=C['error'], bg=C['bg_elevated'],
            anchor=tk.W, justify=tk.LEFT, wraplength=680)
        self.problem_label.pack(fill=tk.X, padx=30)

        # Buttons
        btn_frame = tk.Frame(self, bg=C['bg_elevated'])
        btn_frame.pack(pady=(6, 15), fill=tk.X, padx=30)

        ttk.Button(btn_frame, text="Skip — keep current types",
                   command=self.on_skip, bootstyle='outline-primary').pack(side=tk.LEFT)
        ttk.Button(btn_frame, text="Apply",
                   command=self.on_apply,
                   bootstyle='primary').pack(side=tk.RIGHT)

        # Defer geometry + grab to avoid flushing AppKit layout queue
        _fields_count = len(fields)
        def _position_and_show():
            self.update_idletasks()
            dialog_w = max(740, self.winfo_reqwidth())
            parent_h = parent.winfo_height()
            dialog_h = min(int(parent_h * 0.85), max(500, 200 + _fields_count * 28))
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
