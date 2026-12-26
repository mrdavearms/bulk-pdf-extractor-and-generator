"""Filling one PDF and naming the file, for Bulk PDF Generator (no Tk).

Moved from pdf_generator.py. Each function that was a method of
BulkPDFGenerator is still reachable there under its old name, which is why
some keep a ``self`` parameter: BulkPDFGenerator binds them as methods.
"""

import math
import os
import re
import unicodedata
from collections import namedtuple
from datetime import datetime

import pandas as pd
from pypdf import PdfWriter
from pypdf.generic import NameObject

from combed_filler import CombedFieldFiller
from data_loading import excel_row_number, is_blank
from field_values import is_blank_choice, normalize_button_value, normalize_choice_value
from models import PDFField


# Date-hint keywords used to auto-detect date fields
_DATE_KEYWORDS = {'date', 'dob', 'birth', 'born', 'expiry', 'issued', 'due'}

# Smallest number treated as an Excel date serial. 10000 is 18/05/1927 — no
# date a school types is earlier — while the plain numbers a teacher puts in
# a Date-typed box (a day of 21, a month of 4, a year of 2008) all sit below
# it and must pass through untouched.
MIN_EXCEL_DATE_SERIAL = 10000
MAX_EXCEL_DATE_SERIAL = 2958465   # 31/12/9999

# What a real Excel date cell looks like once the sheet is read as text.
_DATE_CELL = re.compile(r'\d{4}-\d{2}-\d{2} 00:00:00')

# pypdf draws a text field with the form's own font and embeds none. For the
# standard fonts forms use (Helvetica and the like) it can draw a value only
# when every letter of it sits in ONE of these single-byte tables; otherwise
# each letter outside the font's table is drawn as "?". Measured on the VCAA
# sample form with pypdf 7.4.0: "Łukasz Žižek" and "Zoë O’Brien" draw,
# "Nguyễn Thị Ánh" draws as "Nguy?n Th? Ánh" and "李小龙" as "???".
_DRAW_TABLES = ('cp1252', 'cp1250', 'cp1254', 'cp1257', 'iso8859_15')


def _fits(text: str, table: str) -> bool:
    try:
        text.encode(table)
    except UnicodeEncodeError:
        return False
    return True


def undrawable_chars(text) -> str:
    """The letters of *text* that may be drawn as "?" in the PDF, each once.

    '' means the whole value draws. The value stored in the PDF is always
    correct; only its drawing on screen and paper is affected. Judge a
    one-box-per-letter field one letter at a time, because each box is drawn
    on its own.
    """
    text = str(text)
    if any(_fits(text, table) for table in _DRAW_TABLES):
        return ''
    return ''.join(dict.fromkeys(c for c in text if not _fits(c, 'cp1252')))


def can_draw(text) -> bool:
    """True when the form's font can draw every letter of *text*.

    The ``encodable`` hook for preflight.run_preflight.
    """
    return undrawable_chars(text) == ''


def _draw_warning(field_name, written) -> list:
    """The warning for values pypdf cannot draw, or [] when all of them draw.

    *written* holds the strings actually written, one per PDF field.
    """
    odd = ''.join(dict.fromkeys(
        c for value in written for c in undrawable_chars(value)))
    if not odd:
        return []
    return [f'{field_name}: the value is stored correctly, but some letters '
            f'({odd}) may print as "?"; check this PDF before sending it']


def _guess_data_type(field_name: str) -> str:
    """Guess a field's data type from its name. Returns 'text', 'number', or 'date'.

    The keyword must START at a word boundary. A plain substring test matched
    'date' inside 'candidate' (and 'updated', 'mandated', 'consolidated'),
    which silently converted candidate numbers into 1900s dates. No trailing
    boundary is required, so 'Birthdate' and 'DueDate' still match.
    """
    lower = field_name.lower().replace('_', ' ')
    pattern = r'\b(?:' + '|'.join(sorted(_DATE_KEYWORDS)) + r')'
    if not re.search(pattern, lower):
        return 'text'
    # A field holding ONE PART of a date ("day of birth", "DOB month",
    # "dob year" on the VCAA form) is a plain number. Typing it as a Date
    # ran 21 / 4 / 2008 through the Excel-serial converter and wrote
    # 20 / 03 / 30/0 into the birth-date boxes.
    if re.search(r'\b(?:day|month|year)\b', lower):
        return 'text'
    return 'date'


def field_allowed_values(self, field: PDFField) -> str:
    """Plain-English 'what do I type in this column?' for a field.

    Generation validates strictly — a checkbox needs a truthy token, a
    radio needs an exact export value, a dropdown must match an option.
    Without this, a teacher only discovers the rules from a warning
    AFTER generating 200 PDFs.
    """
    ftype = field.field_type

    if ftype == 'Signature':
        return 'Cannot be auto-filled — leave blank'
    if ftype == 'Button':
        return 'Not a data field — leave blank'
    if ftype == 'CheckBox':
        return 'Yes or No  (also accepts Y/N, X, 1/0, TRUE/FALSE)'
    if ftype == 'RadioButton':
        if field.on_states:
            return 'One of: ' + ', '.join(field.on_states)
        return 'Yes or No'
    if ftype in ('ComboBox', 'ListBox'):
        if field.options:
            return 'One of: ' + ', '.join(field.options)
        return 'Any text'
    if field.data_type == 'date':
        return 'A date, e.g. 25/12/2010'
    if field.data_type == 'number':
        return 'A number, e.g. 12'
    if field.is_combed:
        capacity = len(field.combed_fields) if field.combed_fields else field.length
        if capacity:
            return f'Any text, up to {capacity} characters'
    return 'Any text'


def assign_export_columns(self) -> list:
    """Give every data field a unique Excel column name, and remember it.

    Writing the chosen name back onto field.excel_column is what makes the
    exported sheet and the app's mapping agree: previously the export
    guessed a header while Tab 2 held a different (possibly explicit)
    mapping, and generation used the mapping — so a teacher could fill the
    column they were given and still get a blank PDF.

    Signature/Button fields are not data — they get no column.
    """
    columns = []
    used = {}

    for field in self.analyzed_fields:
        if field.field_type in ('Signature', 'Button'):
            field.excel_column = None
            continue

        name = field.excel_column or self.smart_guess_excel_column(field.field_name)
        key = name.lower()
        if key in used:
            used[key] += 1
            name = f"{name} ({used[key]})"
        else:
            used[key] = 1

        field.excel_column = name
        columns.append(name)

    return columns


def find_missing_fields(analyzed_fields, pdf_field_names) -> list:
    """Analysed fields that do not exist in the PDF being filled.

    pypdf silently ignores field names it cannot find, so a stale template
    (or a PDF swapped on Tab 3 after analysis) produces blank PDFs that
    report success. Signature/Button fields are never written, so their
    absence is not a problem.
    """
    live = {str(name) for name in (pdf_field_names or [])}
    if not live:
        return []

    missing = []
    for field in analyzed_fields or []:
        if field.field_type in ('Signature', 'Button'):
            continue
        names = field.combed_fields or [field.field_name]
        if not any(name in live for name in names):
            missing.append(field.field_name)
    return missing


def _safe_chars(val):
    """Only the characters a file name may hold: letters, digits, space, - and _."""
    return "".join(c for c in str(val) if c.isalnum() or c in ' -_')


def _safe(val):
    """Sanitise a value for use in filenames."""
    return _safe_chars(val).strip()


# ── File name pattern ────────────────────────────────────────────────────────
# A pattern is text with placeholders in curly brackets:
#   {Any column heading}   that row's value (case and outer spaces ignored)
#   {form} {school} {year} the form's name, the school's name and year
#   {row}                  the row number Excel shows
#   {column:Heading}       a column whose heading is one of the four words above
# Every value and every piece of the pattern's own text goes through
# _safe_chars, so no pattern and no cell can put a path separator, a dot, a
# colon or a control character into the name. Nothing here is ever logged:
# a name holds what the cells hold.

FIXED_PLACEHOLDERS = ('form', 'school', 'year', 'row')
MAX_NAME_LENGTH = 120     # of the name before ".pdf"; see build_output_name

_PLACEHOLDER = re.compile(r'\{([^{}]*)\}')
_COLUMN_PREFIX = 'column:'
_PRINTED_DATE = re.compile(r'\d{2}/\d{2}/\d{4}')


def pattern_placeholders(pattern) -> list:
    """What is written between each pair of curly brackets, in order."""
    return _PLACEHOLDER.findall(str(pattern or ''))


def _placeholder_target(inner):
    """('fixed', name), ('column', heading) or ('none', '') for one placeholder."""
    key = inner.strip().lower()
    if key in FIXED_PLACEHOLDERS:
        return 'fixed', key
    if key.startswith(_COLUMN_PREFIX):
        key = key[len(_COLUMN_PREFIX):].strip()
    return ('column', key) if key else ('none', '')


def placeholder_for_column(heading) -> str:
    """The placeholder that means this column, or '' if it cannot be written.

    A column called Year, School, Form or Row needs the longer spelling,
    because the short one already means something else.
    """
    heading = str(heading).strip()
    if not heading or '{' in heading or '}' in heading:
        return ''
    key = heading.lower()
    if key in FIXED_PLACEHOLDERS or key.startswith(_COLUMN_PREFIX):
        return '{' + _COLUMN_PREFIX + heading + '}'
    return '{' + heading + '}'


def unknown_placeholders(pattern, columns) -> list:
    """The placeholders that match no column heading, as typed, each once.

    check_pattern refuses a pattern that has any.
    """
    known = {str(col).strip().lower() for col in columns}
    unknown, seen = [], set()
    for inner in pattern_placeholders(pattern):
        kind, key = _placeholder_target(inner)
        if kind == 'fixed' or (kind == 'column' and key in known):
            continue
        if inner.strip().lower() not in seen:
            seen.add(inner.strip().lower())
            unknown.append('{' + inner + '}')
    return unknown


def _pattern_value(raw) -> str:
    """One cell as it goes into a name."""
    if is_blank(raw):
        return ''
    text = format_value_tab3(raw)
    if _PRINTED_DATE.fullmatch(text):
        text = text.replace('/', '-')     # 21-04-2008, not 21042008
    return _safe(text)


def pattern_file_name(pattern, ctx, row, idx) -> str:
    """The file name a pattern gives one spreadsheet row. Always safe.

    Ends in ".pdf", is never empty (falls back to Row_<n>), is never a name
    Windows reserves, holds no dot, slash, colon or control character, and
    is cut to MAX_NAME_LENGTH like the standard name. A placeholder that
    matches nothing adds nothing; check_pattern refuses such a pattern first.
    """
    excel_row = excel_row_number(idx)
    fixed = {'form': ctx.get('template_name', ''), 'school': ctx.get('school_name', ''),
             'year': ctx.get('school_year', ''), 'row': excel_row}
    cells = {}
    for col, val in row.items():
        cells.setdefault(str(col).strip().lower(), val)

    def value_of(match):
        kind, key = _placeholder_target(match.group(1))
        if kind == 'fixed':
            return _safe(fixed[key])
        return _pattern_value(cells.get(key)) if kind == 'column' else ''

    pieces, last = [], 0
    text = str(pattern or '')
    for match in _PLACEHOLDER.finditer(text):
        pieces.append(_safe_chars(text[last:match.start()]))
        pieces.append(value_of(match))
        last = match.end()
    pieces.append(_safe_chars(text[last:]))

    stem = ' '.join(''.join(pieces).split()).strip(' _-')
    stem = stem[:MAX_NAME_LENGTH].strip(' _-')
    fallback = f"Row_{excel_row}"
    if not stem:
        stem = fallback
    elif unicodedata.normalize('NFKC', stem).upper() in _WINDOWS_DEVICES:   # NFKC: "COM" and a raised 1 too
        stem = f"{stem}_{fallback}"
    return f"{stem}.pdf"


def rows_sharing_a_name(names) -> int:
    """How many of these file names repeat an earlier one (case ignored).

    Those rows still get a file of their own: unique_output_path adds a
    number, "(1)", "(2)", to each.
    """
    seen, repeats = set(), 0
    for name in names:
        key = str(name).casefold()
        if key in seen:
            repeats += 1
        seen.add(key)
    return repeats


# pattern: the one to use, '' for the standard names. problem: why the typed
# one is not used: 'brackets', 'unknown' or 'same', or ''. unknown: the
# placeholders that match no heading. repeats: rows whose name another row has.
PatternCheck = namedtuple('PatternCheck', 'pattern problem unknown repeats')


def check_pattern(ctx, df, indices) -> PatternCheck:
    """Decide whether ctx['filename_pattern'] can name the PDFs of these rows.

    A pattern that cannot falls back to the standard names, never to a guess:
    a curly bracket without its partner, a placeholder that is not a heading
    in the spreadsheet, or one name for every row. df is None before a
    spreadsheet is loaded; only the brackets can be checked then.
    """
    pattern = str(ctx.get('filename_pattern') or '').strip()
    if not pattern:
        return PatternCheck('', '', (), 0)
    typed = _PLACEHOLDER.sub('', pattern)
    if '{' in typed or '}' in typed:
        return PatternCheck('', 'brackets', (), 0)
    if df is None:
        return PatternCheck(pattern, '', (), 0)
    unknown = tuple(unknown_placeholders(pattern, df.columns))
    if unknown:
        return PatternCheck('', 'unknown', unknown, 0)
    names = [pattern_file_name(pattern, ctx, df.loc[idx], idx) for idx in indices]
    repeats = rows_sharing_a_name(names)
    if len(names) > 1 and repeats == len(names) - 1:
        return PatternCheck('', 'same', (), 0)
    return PatternCheck(pattern, '', (), repeats)


# Characters Windows does not allow in a file name (and "/", which starts a
# folder everywhere), and the device names it does not allow as one.
_NOT_IN_FILE_NAMES = set('\\/:*?"<>|')
_WINDOWS_DEVICES = {'CON', 'PRN', 'AUX', 'NUL',
                    *(f'{port}{n}' for port in ('COM', 'LPT') for n in range(1, 10))}


def clean_template_name(name) -> str:
    """The file name, without ".json", for a template called *name*.

    Not _safe(): that also drops brackets and dots, which templates saved by
    earlier versions have in their file names.
    """
    name = str(name)
    dashed = name.replace('/', '-').replace('\\', '-')     # "2026/27" stays readable
    cleaned = "".join(c for c in dashed if c not in _NOT_IN_FILE_NAMES and c.isprintable())
    # A leading "-" left by a slash goes with the dots and spaces.
    cleaned = cleaned.lstrip(' .-' if dashed != name else ' .')[:120].rstrip(' .')
    if not cleaned:
        return 'Template'
    if cleaned.split('.')[0].strip().upper() in _WINDOWS_DEVICES:
        return f'Template {cleaned}'
    return cleaned


def _same_file(a, b) -> bool:
    if os.path.normcase(os.path.abspath(a)) == os.path.normcase(os.path.abspath(b)):
        return True
    try:
        return os.path.samefile(a, b)      # "camp.json" is "Camp.json" on a Mac
    except OSError:
        return False


def template_save_target(folder, name, open_name=None, open_path=None):
    """(template name, file path) to save a template called *name* in *folder*.

    open_name and open_path describe the template now open, if any: saving it
    again updates its own file. Any other file is left alone, and the name
    returned is then "name (2)", or the next number that is free.
    """
    if open_path and not _same_file(os.path.dirname(open_path), folder):
        open_path = None                   # opened from somewhere else
    if open_path and name == open_name:
        return name, open_path
    stem = clean_template_name(name)
    path = os.path.join(folder, f"{stem}.json")
    if open_path and _same_file(path, open_path):
        return name, open_path
    if not os.path.lexists(path):
        return name, path
    number = 2
    while os.path.lexists(os.path.join(folder, f"{stem} ({number}).json")):
        number += 1
    return f"{name} ({number})", os.path.join(folder, f"{stem} ({number}).json")


def build_output_name(ctx, row, idx, critical):
    """Name the PDF for one spreadsheet row.

    The statements are the ones that used to sit inline in
    BulkPDFGenerator.run_generation_tab3, in the same order. ``critical``
    is the list of identifier fields; ``idx`` is the row's index label.

    Returns (name_parts, blank_critical, filename): the sanitised
    identifier values used in the name, the identifier fields this row
    has no value for, and the file name ending in ".pdf". With a pattern
    in ctx['filename_pattern'] the file name comes from pattern_file_name;
    the other two are the same either way.
    """
    row_dict = {str(col).lower(): val for col, val in row.items()}
    name_parts = []
    blank_critical = []   # identifiers this row has no value for
    for cf in critical:
        col_key = (cf.excel_column or '').lower()
        raw = row_dict.get(col_key) if col_key else None
        # Real blankness, not the text "nan": Nan is a given name.
        if not is_blank(raw):
            val = str(raw).strip()
            if len(name_parts) < 3:
                name_parts.append(_safe(val))
        else:
            blank_critical.append(cf.field_name)
    if not name_parts:
        name_parts = [f"Row_{excel_row_number(idx)}"]

    pattern = str(ctx.get('filename_pattern') or '').strip()
    if pattern:
        return name_parts, blank_critical, pattern_file_name(pattern, ctx, row, idx)

    # Template name + optional school info
    safe_template = _safe(ctx.get('template_name', 'Form'))
    suffix_parts = [safe_template]
    safe_school = _safe(ctx['school_name'])
    safe_year = _safe(ctx['school_year'])
    if safe_school:
        suffix_parts.append(safe_school)
    if safe_year:
        suffix_parts.append(safe_year)

    # Cap the name so a deep OneDrive folder stays under the
    # Windows 260-character path limit; the "(n)" suffix below
    # separates any names the cap makes identical.
    stem = f"{'_'.join(name_parts)}_{' '.join(suffix_parts)}"
    filename = f"{stem[:120].rstrip(' _-')}.pdf"
    return name_parts, blank_critical, filename


def unique_output_path(output_path):
    """Return output_path, or the first free "name (n).pdf" beside it."""
    # Avoid overwriting existing files (e.g. duplicate names, re-runs)
    if os.path.exists(output_path):
        base, ext = os.path.splitext(output_path)
        counter = 1
        while os.path.exists(f"{base} ({counter}){ext}"):
            counter += 1
        output_path = f"{base} ({counter}){ext}"
    return output_path


# Bit 25 of a text field's flags: one box per letter.
_COMB_FLAG = 1 << 24


def _fill_comb_fields(writer, page, values):
    """Fill one-box-per-letter fields, drawing each letter in its own box.

    pypdf does this itself, but only when the font size is set. With an
    automatic size (0, as on the VCAA forms) it draws the value as one
    unspaced run starting left of the field, so viewers that show the stored
    drawing, such as macOS Preview, cut the start off (pypdf 7.4.0). So work
    out the automatic size here and pass it in: as tall as the field allows,
    and never wider than a box.
    """
    values = dict(values)
    form_da = writer.root_object['/AcroForm'].get_object().get('/DA', '')
    lent_max_len = []
    for ref in page.get('/Annots') or []:
        widget = ref.get_object()
        name, node = [], widget
        while node is not None:
            if '/T' in node:
                name.insert(0, str(node['/T']))
            node = node['/Parent'].get_object() if '/Parent' in node else None
        key = next((k for k in ('.'.join(name), name[-1] if name else '')
                    if k in values), None)
        max_len = widget.get_inherited('/MaxLen')
        if (key is None or not max_len
                or not int(widget.get_inherited('/Ff', 0)) & _COMB_FLAG):
            continue
        if '/MaxLen' not in widget:
            # pypdf looks for the box count on the widget only, not its parent.
            widget[NameObject('/MaxLen')] = max_len
            lent_max_len.append(widget)
        sizes = re.findall(r'([\d.]+)\s+Tf', str(widget.get_inherited('/DA', form_da)))
        if sizes and float(sizes[-1]) > 0:
            continue   # the form sets its own size
        x0, y0, x1, y1 = (float(v) for v in widget['/Rect'])
        width, height = abs(x1 - x0), abs(y1 - y0)
        if page.get_inherited('/Rotate') in (90, 270):
            width, height = height, width
        size = max(4.0, round(min((height - 2) / 1.2, width / int(max_len)), 1))
        if isinstance(values[key], tuple):   # shown twice on this page
            size = min(size, values[key][2])
            values[key] = values[key][0]
        values[key] = (values[key], '', size)   # '' keeps the form's own font

    writer.update_page_form_field_values(page, values, auto_regenerate=True)
    for widget in lent_max_len:
        del widget['/MaxLen']


def _generate_single_pdf(self, ctx, row_data, output_path):
    """Generate a single PDF with combed field support.

    THREAD SAFETY: This method runs on the generation worker thread.
    It must only access local variables and the immutable *ctx* snapshot
    dict — never read or write any ``self.*`` attribute directly, with
    one documented exception: ``self.logger`` is safe to call from any
    thread (logging.Logger and RotatingFileHandler both acquire internal
    locks). All UI updates must be dispatched via ``self.root.after()``.

    The PdfReader is opened once per batch in ``run_generation_tab3`` and
    handed in via ``ctx['_reader']`` — re-opening per student was the
    dominant cost on large batches (C3).
    """
    reader = ctx['_reader']
    writer = PdfWriter()

    # Clone the PDF from the shared reader. Safe on pypdf 3.x+ — the
    # reader's internal page cache is populated read-only after first
    # access, so writer.append() does not mutate the reader. Requires the
    # pypdf>=3.0 pin in requirements.txt.
    writer.append(reader)

    field_values = {}      # text + valid choice values (plain strings)
    button_values = {}     # checkbox/radio values (NameObject)
    warnings_out = []      # per-field problems to report to the user

    if ctx['analyzed_fields']:
        combed_filler = CombedFieldFiller(settings={
            'padding': ctx['combed_padding'],
            'align': ctx['combed_align'],
        })
        row_raw_lower = {str(col).lower(): val for col, val in row_data.items()}

        for field in ctx['analyzed_fields']:
            if not field.excel_column:
                # "-- not mapped --" / Clear All Mappings means leave it
                # blank. Auto-Map has already given every by-name match
                # an explicit mapping, so nothing is lost by not falling
                # back to the field name here.
                continue
            raw_val = row_raw_lower.get(field.excel_column.lower())
            if raw_val is None:
                continue

            ftype = field.field_type

            if ftype == 'Signature':
                if str(raw_val).strip():
                    warnings_out.append(
                        f"{field.field_name}: signature fields cannot be "
                        f"auto-filled (skipped)")
                continue

            if ftype == 'Button':
                # Push button (e.g. "Print Form") — an action control, not a
                # data field. Writing a value can corrupt its /AS state.
                continue

            if ftype in ('CheckBox', 'RadioButton'):
                if is_blank_choice(raw_val, field.on_states):
                    continue  # blank cell: leave the field at its existing state
                name_val = normalize_button_value(raw_val, field.on_states)
                if name_val is None:
                    warnings_out.append(
                        f"{field.field_name}: could not interpret "
                        f"'{raw_val}' as a tick value (left unchanged)")
                    continue
                button_values[field.field_name] = name_val
                continue

            if ftype in ('ComboBox', 'ListBox'):
                if is_blank_choice(raw_val, field.options):
                    continue  # blank cell: leave the field empty
                value, matched = normalize_choice_value(raw_val, field.options)
                if not value:
                    continue
                if not matched and field.options:
                    warnings_out.append(
                        f"{field.field_name}: '{value}' is not one of the "
                        f"allowed options: {', '.join(field.options)}")
                field_values[field.field_name] = value
                warnings_out.extend(_draw_warning(field.field_name, [value]))
                continue

            # Text / combed text
            value = self.format_value_tab3(raw_val, data_type=field.data_type)
            if not value:
                continue
            if field.is_combed:
                # fill_field() truncates over-long values silently — that is
                # real data loss on a legal-name field, so say so.
                check = combed_filler.validate_overflow(field, value)
                if check['will_truncate']:
                    capacity = (len(field.combed_fields)
                                if field.combed_fields else field.length)
                    warnings_out.append(
                        f"{field.field_name}: '{value}' is too long "
                        f"({check['original_length']} characters, room for "
                        f"{capacity}) — saved as '{check['truncated_text']}'")
            filled = combed_filler.fill_field(field, value)
            field_values.update(filled)
            warnings_out.extend(_draw_warning(field.field_name, filled.values()))

    else:
        row_dict_lower = {str(col).lower(): val for col, val in row_data.items()}
        for pdf_field in ctx['pdf_fields']:
            pdf_field_lower = pdf_field.lower()
            if pdf_field_lower in row_dict_lower:
                inferred_type = _guess_data_type(pdf_field)
                val = self.format_value_tab3(row_dict_lower[pdf_field_lower], data_type=inferred_type)
                field_values[pdf_field] = val
                warnings_out.extend(_draw_warning(pdf_field, [val]))

    if not field_values and not button_values:
        warnings_out.append(
            "no spreadsheet data reached any field — the PDF is blank "
            "(check the mappings on Tab 2)")

    # Split comb single-fields out of the text bucket (unchanged logic).
    comb_field_names = set()
    if ctx['analyzed_fields']:
        for f in ctx['analyzed_fields']:
            if f.is_combed and not f.combed_fields:
                comb_field_names.add(f.field_name)

    regular_values = {k: v for k, v in field_values.items()
                      if k not in comb_field_names}
    comb_values = {k: v for k, v in field_values.items()
                   if k in comb_field_names}

    for page in writer.pages:
        if regular_values:
            writer.update_page_form_field_values(
                page, regular_values, auto_regenerate=False)
        if comb_values:
            _fill_comb_fields(writer, page, comb_values)
        if button_values:
            # NameObject + auto_regenerate=True is the only combination that
            # actually ticks a checkbox/radio (proven 2026-06-19).
            writer.update_page_form_field_values(
                page, button_values, auto_regenerate=True)

    # Write to a .part file, then rename: a full disk, a sync hiccup or the
    # window closing mid-write must never leave a truncated PDF that looks
    # finished.
    part_path = output_path + '.part'
    try:
        with open(part_path, 'wb') as f:
            writer.write(f)
        os.replace(part_path, output_path)
    except BaseException:
        try:
            os.remove(part_path)
        except OSError:
            pass
        raise

    return warnings_out


def format_value_tab3(val, data_type: str = "text"):
    """Format a value for PDF insertion.

    Args:
        val: The raw cell value from pandas.
        data_type: One of 'text', 'number', or 'date'.
                   When 'date', Excel serial numbers are converted
                   to Australian DD/MM/YYYY format.
    """
    if pd.isna(val):
        return ""

    # Handle datetime objects (Australian format) regardless of data_type
    if isinstance(val, (datetime, pd.Timestamp)):
        return val.strftime('%d/%m/%Y')

    # A real Excel date cell arrives as "2008-04-21 00:00:00" whatever the
    # field's type, so print it as a date in text and number fields too.
    # Only that exact shape: a serial number is never converted outside a
    # date field (the VCAA form's split day / month / year boxes hold 21, 4
    # and 2008), and a time of day other than midnight was typed on purpose.
    if isinstance(val, str) and _DATE_CELL.fullmatch(val.strip()):
        try:
            return datetime.strptime(val.strip(), '%Y-%m-%d %H:%M:%S').strftime('%d/%m/%Y')
        except ValueError:
            pass   # e.g. month 13: not a date, print it as typed

    # Date type: handle pandas-stringified datetimes e.g. "2024-05-01 00:00:00"
    # (occurs when dtype=str is used on read_excel — Timestamps become strings)
    if data_type == "date" and isinstance(val, str):
        for fmt in ('%Y-%m-%d %H:%M:%S.%f', '%Y-%m-%d %H:%M:%S', '%Y-%m-%d'):
            try:
                return datetime.strptime(val.strip(), fmt).strftime('%d/%m/%Y')
            except ValueError:
                pass
        # Handle numeric serial strings produced by dtype=str
        # (e.g. "45000" or "45000.0" instead of a formatted date)
        try:
            serial = int(float(val.strip()))
            if MIN_EXCEL_DATE_SERIAL <= serial <= MAX_EXCEL_DATE_SERIAL:
                from datetime import timedelta
                excel_epoch = datetime(1899, 12, 30)
                date_obj = excel_epoch + timedelta(days=serial)
                return date_obj.strftime('%d/%m/%Y')
        except (ValueError, TypeError, OverflowError):
            pass   # OverflowError: "inf" and "1e999" are numbers to float()

    # Date type: convert Excel serial numbers to DD/MM/YYYY
    if data_type == "date" and isinstance(val, (int, float)) and math.isfinite(val):
        serial = int(val)
        # Realistic Excel date serials only (see MIN_EXCEL_DATE_SERIAL)
        if MIN_EXCEL_DATE_SERIAL <= serial <= MAX_EXCEL_DATE_SERIAL:
            try:
                from datetime import timedelta
                # Excel epoch is 1899-12-30 (accounts for the 1900 leap-year bug)
                excel_epoch = datetime(1899, 12, 30)
                date_obj = excel_epoch + timedelta(days=serial)
                return date_obj.strftime('%d/%m/%Y')
            except (ValueError, OverflowError):
                pass  # Fall through to string conversion

    # Number type: strip trailing .0 from whole numbers
    if data_type == "number" and isinstance(val, float) and val.is_integer():
        return str(int(val))

    # Number type (string path): data files load with dtype=str, so whole
    # numbers arrive as strings like "45.0". Strip only a trailing .0/.00 —
    # leaving leading zeros (e.g. student IDs "00045") and genuine decimals
    # ("3.50") untouched.
    if data_type == "number" and isinstance(val, str):
        s = val.strip()
        if re.fullmatch(r'-?\d+\.0+', s):
            return s.split('.', 1)[0]

    # Convert to string and clean. Note: no `== 'nan'` string check —
    # pd.isna() above already catches genuine missing values under
    # dtype=str, and 'Nan' is a real given name that this would erase.
    return str(val).strip()
