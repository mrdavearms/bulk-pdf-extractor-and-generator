"""Reusable widgets and keyboard helpers for Bulk PDF Generator.

ScrollableFrame and StatusStrip came from pdf_generator.py, which still
re-exports every name.
"""

import sys
import tkinter as tk
from collections import namedtuple

import ttkbootstrap as ttk

from theme import (
    COLORS, STRIP_FRAME, STRIP_LABEL, font,
    FOCUS_RING_WIDTH, FONT_SIZE_SMALL, SPACE_XS, SPACE_SM,
)


# ── Words ────────────────────────────────────────────────────────────────────

def elide(text, limit=60) -> str:
    """Shorten a long name in the middle, keeping its start and its end.

    The end of a file name is its extension and often the part that tells
    two files apart, so it is never the part cut off.
    """
    text = str(text)
    if limit < 5 or len(text) <= limit:
        return text
    keep = limit - 1
    head = (keep + 1) // 2
    return text[:head] + '\u2026' + text[len(text) - (keep - head):]


def wrap_to_width(label, margin=0):
    """Make a label wrap to the width it is given, however the window is sized."""
    def _fit(event):
        width = max(event.width - margin, 40)
        if str(event.widget.cget('wraplength')) != str(width):
            event.widget.configure(wraplength=width)
    label.bind('<Configure>', _fit, add='+')
    return label


# ── Keyboard ─────────────────────────────────────────────────────────────────

Shortcut = namedtuple('Shortcut', 'action keys does sequences')


def shortcut_table(platform=None):
    """The app-wide keyboard shortcuts: Command on macOS, Control elsewhere.

    action names a method of the app (shortcut_<action>); keys and does are
    the words shown on the Home tab; sequences are what Tk is asked to bind.
    Each letter is bound in both cases so Caps Lock does not switch it off.
    No plain key is here: a plain key must never act while someone is typing.
    """
    platform = sys.platform if platform is None else platform
    modifier, word = ('Command', 'Cmd') if platform == 'darwin' else ('Control', 'Ctrl')

    def letter(key):
        return (f'<{modifier}-{key.lower()}>', f'<{modifier}-{key.upper()}>')

    return (
        Shortcut('open_form', f'{word}+O', 'choose the PDF form', letter('o')),
        Shortcut('load_data', f'{word}+L', 'load the spreadsheet', letter('l')),
        Shortcut('generate', f'{word}+G', 'create the PDFs',
                 letter('g') + (f'<{modifier}-Return>', f'<{modifier}-KP_Enter>')),
    )


def shortcut_words(platform=None) -> str:
    """One line for the Home tab naming every shortcut in words."""
    parts = []
    for shortcut in shortcut_table(platform):
        keys = shortcut.keys
        if shortcut.action == 'generate':
            keys += f" or {keys.split('+')[0]}+Return"
        parts.append(f"{keys} to {shortcut.does}")
    return "Keyboard: " + ", ".join(parts) + "."


def select_all_sequences(platform=None):
    """Select-all in the record list: Command+A on macOS, Control+A elsewhere."""
    platform = sys.platform if platform is None else platform
    modifier = 'Command' if platform == 'darwin' else 'Control'
    return (f'<{modifier}-a>', f'<{modifier}-A>')


def _invoke_focused(event):
    """Return presses the focused button, and goes no further."""
    try:
        event.widget.invoke()
    except tk.TclError:
        pass
    return 'break'


def install_keyboard(root):
    """Interpreter-wide keyboard and wheel behaviour. Call once per Tk root.

    - Return (and keypad Enter) presses the focused button, tick box or radio
      button, as Space already does. 'break' stops the press also reaching a
      dialog's own Return binding, which would press its primary button too.
    - The wheel no longer changes a dropdown's value: on macOS the wheel goes
      to whatever is under the pointer, so scrolling a page of dropdowns
      silently changed whichever one the pointer crossed.
    """
    # Command on macOS only. Elsewhere Tk reads it as Mod1, which on Windows
    # is Num Lock: the do-nothing binding then beat <Return> on every button.
    modifiers = ('Control', 'Command') if sys.platform == 'darwin' else ('Control',)
    for cls in ('TButton', 'TCheckbutton', 'TRadiobutton'):
        for sequence in ('<Return>', '<KP_Enter>'):
            root.bind_class(cls, sequence, _invoke_focused)
        # Ctrl/Cmd+Return is the Generate shortcut, not a press of whichever
        # button has the focus: a more exact binding that does nothing lets
        # the app-wide one run.
        for modifier in modifiers:
            root.bind_class(cls, f'<{modifier}-Return>', lambda e: None)
    for sequence in ('<MouseWheel>', '<Shift-MouseWheel>', '<TouchpadScroll>',
                     '<Button-4>', '<Button-5>'):
        try:
            root.unbind_class('TCombobox', sequence)
        except tk.TclError:
            pass   # this Tk has no such event


# ── Small widgets ────────────────────────────────────────────────────────────

class PathEntry(ttk.Entry):
    """A text box for a file path that shows the END of a long path.

    The file name is the part a teacher recognises; Tk shows the start and
    cuts the name off. While the box is being typed in it is left alone.
    """

    def __init__(self, parent, textvariable, **kwargs):
        super().__init__(parent, textvariable=textvariable, **kwargs)
        self._pending = False
        self._path_var = textvariable
        self._trace = textvariable.trace_add('write', self._show_end_soon)
        self.bind('<Configure>', self._show_end_soon, add='+')
        self.bind('<FocusOut>', self._show_end_soon, add='+')
        self.bind('<Destroy>', self._untrace, add='+')

    def _untrace(self, _event=None):
        if self._trace:
            try:
                self._path_var.trace_remove('write', self._trace)
            except tk.TclError:
                pass
            self._trace = None

    def _show_end_soon(self, *_):
        if not self._pending:
            self._pending = True
            try:
                self.after_idle(self._show_end)
            except tk.TclError:
                self._pending = False

    def _show_end(self):
        self._pending = False
        try:
            if self.focus_get() is not self:
                self.xview_moveto(1.0)
        except (tk.TclError, KeyError):
            pass   # the box has gone, or focus is in a dropdown's list


class LinkLabel(tk.Label):
    """Underlined teal words that act like a button, with the keyboard too.

    Takes focus with Tab, shows the 2px ink focus ring, and is pressed with
    Return or Space as well as a click.
    """

    def __init__(self, parent, text, command, bg, size=FONT_SIZE_SMALL, **kwargs):
        super().__init__(
            parent, text=text, font=font(size, 'underline'), fg=COLORS['info'],
            bg=bg, cursor='hand2', takefocus=1,
            highlightthickness=FOCUS_RING_WIDTH, highlightbackground=bg,
            highlightcolor=COLORS['border_focus'], **kwargs)
        self._command = command
        for sequence in ('<Button-1>', '<Return>', '<KP_Enter>', '<space>'):
            self.bind(sequence, self._press)

    def _press(self, _event=None):
        self._command()
        return 'break'

    def invoke(self):
        self._command()


class Tooltip:
    """A small note shown while the pointer or the keyboard focus is on a widget.

    text is a string or a function returning one (read each time, so it can
    follow the app's state); nothing is shown while it is empty. It is a
    plain borderless window with no grab, so it can never block the app.
    """

    def __init__(self, widget, text):
        self.widget, self._text, self._tip = widget, text, None
        for sequence in ('<Enter>', '<FocusIn>'):
            widget.bind(sequence, self.show, add='+')
        for sequence in ('<Leave>', '<FocusOut>', '<ButtonPress>', '<Destroy>'):
            widget.bind(sequence, self.hide, add='+')

    def text(self) -> str:
        return (self._text() if callable(self._text) else self._text) or ''

    def show(self, _event=None):
        text = self.text()
        if self._tip is not None or not text:
            return
        try:
            x = self.widget.winfo_rootx()
            y = self.widget.winfo_rooty() + self.widget.winfo_height() + SPACE_XS
            tip = tk.Toplevel(self.widget)
            tip.wm_overrideredirect(True)
            try:   # macOS: a help-style window that never takes the focus
                tip.tk.call('::tk::unsupported::MacWindowStyle', 'style', tip._w,
                            'help', 'noActivates')
            except tk.TclError:
                pass
            tk.Label(tip, text=text, font=font(FONT_SIZE_SMALL), justify=tk.LEFT,
                     fg=COLORS['text_inverse'], bg=COLORS['text_primary'],
                     padx=SPACE_SM, pady=SPACE_XS,
                     wraplength=max(self.widget.winfo_toplevel().winfo_width() - 80, 200),
                     ).pack()
            tip.update_idletasks()
            # Keep it on the screen: right-aligned to the widget when it would run off.
            overflow = x + tip.winfo_reqwidth() - self.widget.winfo_screenwidth() + SPACE_SM
            tip.wm_geometry(f"+{max(x - max(overflow, 0), 0)}+{y}")
            self._tip = tip
        except tk.TclError:
            self._tip = None

    def hide(self, _event=None):
        tip, self._tip = self._tip, None
        if tip is not None:
            try:
                tip.destroy()
            except tk.TclError:
                pass


class EmptyNote(tk.Label):
    """One calm line in the middle of an empty table or panel.

    Says what will appear there and what to do, so an empty box is never
    just a blank white rectangle. Call show(False) once there is content.
    """

    def __init__(self, parent, text, bg=None):
        bg = COLORS['bg_surface'] if bg is None else bg
        super().__init__(parent, text=text, font=font(FONT_SIZE_SMALL),
                         fg=COLORS['text_secondary'], bg=bg, justify=tk.CENTER)
        self.showing = False
        parent.bind('<Configure>', self._fit, add='+')
        self.show(True)

    def _fit(self, event):
        if event.widget is self.master:
            width = max(event.width - 48, 80)
            if str(self.cget('wraplength')) != str(width):
                self.configure(wraplength=width)

    def show(self, showing: bool):
        self.showing = bool(showing)
        if showing:
            self.place(relx=0.5, rely=0.55, anchor=tk.CENTER)
            self.lift()
        else:
            self.place_forget()


# The least height a scrolling body asks for; it grows to fill what there is.
MIN_BODY_HEIGHT = 96


def touchpad_delta_y(event):
    """Vertical distance, in pixels, of a Tk 9 <TouchpadScroll> event.

    Tk packs both directions into one number; the vertical part is the low
    16 bits, signed.
    """
    try:
        return ((int(event.delta) & 0xFFFF) ^ 0x8000) - 0x8000
    except (TypeError, ValueError):
        return 0


def wheel_units(event, platform=None):
    """How many "units" a mouse-wheel event should scroll, signed.

    macOS reports small whole numbers (120 a notch from Tk 9), Windows 120 a
    notch, and Linux sends button 4 (up) or 5 (down) presses instead of a
    wheel event.
    """
    platform = sys.platform if platform is None else platform
    if platform == 'darwin':
        # Tk 8.6 reports small whole numbers; Tk 9 reports 120 a notch here
        # too, as Windows always has.
        if abs(event.delta) >= 120:
            return int(-1 * (event.delta / 120))
        return int(-1 * event.delta)
    if platform == 'linux':
        return -3 if getattr(event, 'num', None) == 4 else 3
    return int(-1 * (event.delta / 120))


def scroll_canvas_pixels(canvas, pixels):
    """Move a canvas's view down by a number of pixels (up if negative)."""
    region = canvas.bbox('all')
    if not region:
        return
    height = region[3] - region[1]
    if height <= 0:
        return
    first, last = canvas.yview()
    if pixels < 0 and first <= 0.0 or pixels > 0 and last >= 1.0:
        return
    canvas.yview_moveto(max(0.0, first + pixels / height))


def scroll_into_view(canvas, content, widget, margin=SPACE_SM):
    """Scroll canvas so widget, somewhere inside content, can be seen.

    Used when the keyboard moves the focus to something off-screen.
    """
    try:
        top = widget.winfo_rooty() - content.winfo_rooty()
        bottom = top + widget.winfo_height()
        height = content.winfo_height()
        view = canvas.winfo_height()
    except tk.TclError:
        return
    if height <= view or height <= 1:
        return
    first = canvas.yview()[0] * height
    if top - margin < first:
        canvas.yview_moveto(max(0.0, (top - margin) / height))
    elif bottom + margin > first + view:
        canvas.yview_moveto(min(1.0, (bottom + margin - view) / height))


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
            # Tk's default canvas asks for about 265px. On a 1366x768 laptop
            # that request pushed the status bar off the bottom of the
            # window; the scrolling body is the part that should give way.
            height=MIN_BODY_HEIGHT,
        )
        # The bar sits in a slot of fixed width and is shown only when there
        # is something to scroll. The slot keeps the content's width the same
        # either way, so showing or hiding the bar never re-wraps the page.
        self._bar_slot = tk.Frame(self, bg=COLORS['bg_base'])
        self.scrollbar = ttk.Scrollbar(self._bar_slot, orient="vertical",
                                       command=self.canvas.yview)
        self._bar_slot.configure(width=self.scrollbar.winfo_reqwidth())
        self._bar_slot.pack_propagate(False)
        self._bar_shown = False
        self.scrollable_frame = ttk.Frame(self.canvas)

        # Debounced <Configure>: multiple events during widget rebuilds
        # collapse into a single scrollregion update (critical for macOS Aqua)
        self._config_pending = False
        self.scrollable_frame.bind("<Configure>", self._on_configure)

        self._window_id = self.canvas.create_window(
            (0, 0), window=self.scrollable_frame, anchor="nw")
        self.canvas.configure(yscrollcommand=self._set_bar)
        # Without this the content sat at its natural width and Tab 3's
        # Browse buttons were pushed off the right edge of a 1000px window
        # with no horizontal scrollbar to reach them.
        self.canvas.bind("<Configure>", self._on_canvas_configure)
        self.canvas.bind("<Map>", self._on_canvas_shown)

        self._bar_slot.pack(side="right", fill="y")
        self.canvas.pack(side="left", fill="both", expand=True)

        # Binding the wheel on the canvas alone only worked while the pointer
        # sat on bare background — over a label, button, entry or table the
        # page did not move (Tk delivers the wheel to the widget under the
        # pointer on macOS, to the focused widget on Windows).
        self._install_wheel_dispatcher()

    def _set_bar(self, first, last):
        """The canvas reports its view: move the bar, and show it only if needed."""
        self.scrollbar.set(first, last)
        needed = float(first) > 0.0 or float(last) < 1.0
        if needed != self._bar_shown:
            self._bar_shown = needed
            if needed:
                self.scrollbar.pack(fill="y", expand=True)
            else:
                self.scrollbar.pack_forget()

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
        self._fit_content_height()

    def _on_canvas_configure(self, event):
        self._fit_content_width(event.width)
        self._fit_content_height(event.height)

    def _on_canvas_shown(self, _event=None):
        """The tab is on screen again: have the canvas draw its content.

        A Tk 8.6 canvas hides its embedded window when it is hidden itself,
        and shows it again only on a redraw. Coming back to a tab changes no
        size, so nothing asked for one and the page could stay blank.
        """
        self.canvas.after_idle(self._redraw_content)

    def _redraw_content(self):
        try:    # setting any option, even to what it is, redraws the item
            self.canvas.itemconfigure(self._window_id, anchor="nw")
        except tk.TclError:
            pass   # the page has gone

    def fill_height(self):
        """Make the content at least as tall as the visible area.

        For a page whose last section should take the room that is left (a
        list), where the default is for content to keep its natural height.
        """
        self._fills_height = True
        self._fit_content_height()

    def _fit_content_height(self, canvas_height=None):
        if not getattr(self, '_fills_height', False):
            return
        if canvas_height is None:
            canvas_height = self.canvas.winfo_height()
        if canvas_height <= 1:
            return   # canvas not realised yet
        height = max(canvas_height, self.scrollable_frame.winfo_reqheight())
        self.canvas.itemconfigure(self._window_id, height=height)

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
            try:
                # Tk 9 reports two-finger trackpad scrolling as its own event.
                self.bind_all("<TouchpadScroll>", ScrollableFrame._dispatch_touchpad, add='+')
            except tk.TclError:
                pass   # Tk 8.6: trackpads send <MouseWheel>
        # Tab to something below the fold and the page follows.
        self.bind_all("<FocusIn>", ScrollableFrame._dispatch_focus, add='+')

    @staticmethod
    def _dispatch_focus(event):
        """Keyboard focus moved: bring the focused widget into view."""
        widget = event.widget
        if not isinstance(widget, tk.Misc):
            return
        w = widget.master
        while w is not None:
            if isinstance(w, ScrollableFrame):
                # After the idle queue, so a layout in progress has settled.
                w.after_idle(lambda: w.canvas.winfo_exists() and widget.winfo_exists()
                             and scroll_into_view(w.canvas, w.scrollable_frame, widget))
                return
            w = w.master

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

    @staticmethod
    def _owner_under_pointer(event):
        """The ScrollableFrame the wheel should move, or None.

        Walks up from the widget under the pointer (not event.widget: on
        Windows that is the focused widget). Stops at anything that scrolls
        its own content.
        """
        try:
            w = event.widget.winfo_containing(event.x_root, event.y_root)
        except (tk.TclError, AttributeError, KeyError):
            return None
        while w is not None:
            if isinstance(w, ScrollableFrame):
                return w
            if (w.winfo_class() in ('Treeview', 'Text', 'Listbox')
                    or w.bind("<MouseWheel>") or w.bind("<Button-4>")):
                return None
            w = w.master
        return None

    @staticmethod
    def _dispatch_touchpad(event):
        """Tk 9 trackpad scrolling: the vertical distance is the low 16 bits."""
        owner = ScrollableFrame._owner_under_pointer(event)
        if owner is None or not owner.canvas.winfo_exists():
            return
        delta_y = touchpad_delta_y(event)
        if delta_y:
            scroll_canvas_pixels(owner.canvas, -delta_y)

    def _on_mousewheel(self, event):
        """Scroll the canvas. Delta handling is platform-aware."""
        if not self.canvas.winfo_exists():
            return
        first, last = self.canvas.yview()
        if first <= 0.0 and last >= 1.0:
            return   # everything is in view: nothing to scroll
        self.canvas.yview_scroll(wheel_units(event), "units")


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
        self.safe_button = None     # Escape presses this one while a question shows
        self.label = ttk.Label(self, text='', style=STRIP_LABEL['info'],
                               anchor=tk.W, justify=tk.LEFT, width=1)
        self.label.pack(side=tk.LEFT, fill=tk.X, expand=True)
        # Wrap to the room there is, so a long sentence is never cut off.
        self.label.bind(
            '<Configure>', lambda e: e.widget.configure(wraplength=max(e.width - 24, 100))
            if str(e.widget.cget('wraplength')) != str(max(e.width - 24, 100)) else None)

    def show(self, kind, text, buttons=(), focus=None, primary=None):
        """Show text. buttons is a list of (label, command), drawn left to
        right at the right-hand end in the quiet outline style; focus is the
        index of the one the keyboard should land on, and primary the index
        of the one drawn filled, where one is.
        """
        self.kind, self.text = kind, text
        self.configure(style=STRIP_FRAME[kind])
        self.label.configure(style=STRIP_LABEL[kind], text=text)
        for button in self.buttons:
            button.destroy()
        self.buttons = []
        self.safe_button = None
        for i, (label, command) in reversed(list(enumerate(buttons))):
            button = ttk.Button(self, text=label, command=command,
                                bootstyle='outline-primary')
            if i == primary:
                button.configure(bootstyle='primary')
            button.pack(side=tk.RIGHT, padx=(SPACE_XS, SPACE_SM), pady=SPACE_XS)
            self.buttons.insert(0, button)
        if focus is not None and self.buttons:
            self.safe_button = self.buttons[focus]
            self.buttons[focus].focus_set()

    def dismiss(self):
        """Escape: answer the question with its safe choice. True if there was one."""
        if self.safe_button is None:
            return False
        self.safe_button.invoke()
        return True
