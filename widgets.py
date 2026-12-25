"""Reusable widgets for Bulk PDF Generator.

Moved unchanged from pdf_generator.py, which still re-exports every name.
"""

import sys
import tkinter as tk
import ttkbootstrap as ttk

from theme import COLORS, STRIP_FRAME, STRIP_LABEL


class ScrollableFrame(ttk.Frame):
    """A helper class to create a scrollable frame with dark-themed canvas.

    The content follows the visible width (never narrower than it needs),
    so rows packed with fill=X really fill the window. Mousewheel scrolling
    is dispatched by pointer position — one interpreter-wide binding finds
    the ScrollableFrame under the pointer — so it works over labels, buttons
    and entries, not only over bare background. The delta calculation is
    platform-aware (Windows, macOS, Linux all behave differently).
    """

    _wheel_installed: set = set()   # ids of Tk interpreters with the binding

    def __init__(self, container, *args, **kwargs):
        super().__init__(container, *args, **kwargs)
        self.canvas = tk.Canvas(
            self,
            borderwidth=0,
            highlightthickness=0,
            bg=COLORS['bg_base'],
        )
        self.scrollbar = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.scrollable_frame = ttk.Frame(self.canvas)

        # Debounced <Configure>: multiple events during widget rebuilds
        # collapse into a single scrollregion update (critical for macOS Aqua)
        self._config_pending = False
        self.scrollable_frame.bind("<Configure>", self._on_configure)

        self._window_id = self.canvas.create_window(
            (0, 0), window=self.scrollable_frame, anchor="nw")
        self.canvas.configure(yscrollcommand=self.scrollbar.set)
        # Without this the content sat at its natural width and Tab 3's
        # Browse buttons were pushed off the right edge of a 1000px window
        # with no horizontal scrollbar to reach them.
        self.canvas.bind("<Configure>", self._on_canvas_configure)

        self.canvas.pack(side="left", fill="both", expand=True)
        self.scrollbar.pack(side="right", fill="y")

        # Binding the wheel on the canvas alone only worked while the pointer
        # sat on bare background — over a label, button, entry or table the
        # page did not move (Tk delivers the wheel to the widget under the
        # pointer on macOS, to the focused widget on Windows).
        self._install_wheel_dispatcher()

    def _on_configure(self, event):
        """Debounced configure handler — coalesces multiple events."""
        if not self._config_pending:
            self._config_pending = True
            self.canvas.after_idle(self._update_scrollregion)

    def _update_scrollregion(self):
        """Single scrollregion update after all configure events settle."""
        self._config_pending = False
        self.canvas.configure(scrollregion=self.canvas.bbox("all"))
        self._fit_content_width()   # content may have grown or shrunk

    def _on_canvas_configure(self, event):
        self._fit_content_width(event.width)

    def _fit_content_width(self, canvas_width=None):
        """Stretch the content to the canvas width, never narrower than it needs."""
        if canvas_width is None:
            canvas_width = self.canvas.winfo_width()
        if canvas_width <= 1:
            return   # canvas not realised yet
        width = max(canvas_width, self.scrollable_frame.winfo_reqwidth())
        self.canvas.itemconfigure(self._window_id, width=width)

    def _install_wheel_dispatcher(self):
        """One wheel binding per Tk interpreter, shared by every ScrollableFrame."""
        key = id(self.tk)
        if key in ScrollableFrame._wheel_installed:
            return
        ScrollableFrame._wheel_installed.add(key)
        if sys.platform == 'linux':
            self.bind_all("<Button-4>", ScrollableFrame._dispatch_mousewheel, add='+')
            self.bind_all("<Button-5>", ScrollableFrame._dispatch_mousewheel, add='+')
        else:
            self.bind_all("<MouseWheel>", ScrollableFrame._dispatch_mousewheel, add='+')

    @staticmethod
    def _dispatch_mousewheel(event):
        """Scroll the ScrollableFrame under the pointer, if there is one.

        Walks up from the widget under the pointer (not event.widget — on
        Windows that is the focused widget). Stops at anything that scrolls
        its own content (tables, text boxes, canvases with their own wheel
        binding, e.g. the visual preview) so the page does not move under it.
        """
        try:
            w = event.widget.winfo_containing(event.x_root, event.y_root)
        except (tk.TclError, AttributeError):
            return
        while w is not None:
            if isinstance(w, ScrollableFrame):
                w._on_mousewheel(event)
                return
            if (w.winfo_class() in ('Treeview', 'Text', 'Listbox')
                    or w.bind("<MouseWheel>") or w.bind("<Button-4>")):
                return
            w = w.master

    def _on_mousewheel(self, event):
        """Scroll the canvas. Delta handling is platform-aware."""
        if not self.canvas.winfo_exists():
            return
        if sys.platform == 'darwin':
            # macOS: delta is already ±1 (or small integers)
            self.canvas.yview_scroll(int(-1 * event.delta), "units")
        elif sys.platform == 'linux':
            # Linux: Button-4 = scroll up, Button-5 = scroll down
            direction = -1 if event.num == 4 else 1
            self.canvas.yview_scroll(direction * 3, "units")
        else:
            # Windows: delta is ±120 per notch
            self.canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")


class StatusStrip(ttk.Frame):
    """One coloured line that says what just happened and what to do next.

    Used in place of a message box, which on macOS can open behind the window
    and freeze the app. kind is 'success', 'warning', 'error' or 'info' and
    must match what the words say. A question is asked by passing buttons:
    two clearly worded choices, never Yes and No.
    """

    def __init__(self, parent, **kwargs):
        super().__init__(parent, style=STRIP_FRAME['info'], **kwargs)
        self.kind, self.text = 'info', ''
        self.buttons = []
        self.label = ttk.Label(self, text='', style=STRIP_LABEL['info'],
                               anchor=tk.W, justify=tk.LEFT, width=1)
        self.label.pack(side=tk.LEFT, fill=tk.X, expand=True)
        # Wrap to the room there is, so a long sentence is never cut off.
        self.label.bind(
            '<Configure>', lambda e: e.widget.configure(wraplength=max(e.width - 24, 100))
            if str(e.widget.cget('wraplength')) != str(max(e.width - 24, 100)) else None)

    def show(self, kind, text, buttons=(), focus=None):
        """Show text. buttons is a list of (label, command), drawn left to
        right at the right-hand end in the quiet outline style; focus is the
        index of the one the keyboard should land on.
        """
        self.kind, self.text = kind, text
        self.configure(style=STRIP_FRAME[kind])
        self.label.configure(style=STRIP_LABEL[kind], text=text)
        for button in self.buttons:
            button.destroy()
        self.buttons = []
        for label, command in reversed(list(buttons)):
            button = ttk.Button(self, text=label, command=command,
                                bootstyle='outline-primary')
            button.pack(side=tk.RIGHT, padx=(4, 8), pady=4)
            self.buttons.insert(0, button)
        if focus is not None and self.buttons:
            self.buttons[focus].focus_set()
