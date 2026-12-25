"""Check-before-generating: find rows that will not print as the teacher expects.

Pure logic: no Tk, no logging. Messages quote cell values, so show them on
screen only and never write them to app.log.
"""
from dataclasses import dataclass
from datetime import datetime
from typing import Callable, List, Optional

import pandas as pd

from combed_filler import CombedFieldFiller
from field_values import is_blank_choice, normalize_button_value, normalize_choice_value

_SHOWN = 40  # longest piece of a cell value or heading quoted in a message


@dataclass(frozen=True)
class Finding:
    row: int        # spreadsheet row number as Excel shows it (first data row is 2)
    field: str      # PDF field name, or '' for a whole-row finding
    severity: str   # 'error' or 'warning'
    code: str
    message: str


def _short(value) -> str:
    text = " ".join(str(value).split())
    return text if len(text) <= _SHOWN else text[:_SHOWN - 1] + "…"


def _cell_text(value) -> str:
    return "" if pd.isna(value) else str(value).strip()


def _cp1252(text: str) -> bool:
    try:
        text.encode("cp1252")
    except UnicodeEncodeError:
        return False
    return True


def _is_date(text: str) -> bool:
    try:
        datetime.strptime(text, "%d/%m/%Y")
    except ValueError:
        return False
    return True


def _check_cell(field, raw, format_value, encodable):
    """Yield (severity, code, problem) for one mapped cell."""
    ftype = field.field_type
    if ftype in ("Signature", "Button"):
        return
    text = _cell_text(raw)

    if ftype in ("CheckBox", "RadioButton", "ComboBox", "ListBox"):
        # Same blank rule as generation: an empty cell, or a word such as
        # "N/A" that is not one of the field's own options, leaves it alone.
        buttons = ftype in ("CheckBox", "RadioButton")
        if is_blank_choice(raw, field.on_states if buttons else field.options):
            return
        if ftype in ("CheckBox", "RadioButton"):
            if normalize_button_value(raw, field.on_states) is None:
                allowed = ("Yes or No" if len(field.on_states) <= 1
                           else "one of " + _short(", ".join(field.on_states)))
                yield ("error", "bad_tick",
                       f"'{_short(text)}' will not tick anything; type {allowed}.")
            return
        value, matched = normalize_choice_value(raw, field.options)
        if not matched and field.options:
            yield ("warning", "bad_choice",
                   f"'{_short(text)}' is not in the form's list; type one of "
                   f"{_short(', '.join(field.options))}.")
    else:
        if field.data_type == "date" and format_value is None:
            return   # without the formatter, what will be printed is unknown
        value = (format_value(raw, field.data_type) if format_value else text)
        if not value:
            return
        if field.data_type == "date" and not _is_date(value):
            yield ("warning", "bad_date",
                   f"'{_short(value)}' is not a date the app can read; type it "
                   f"as DD/MM/YYYY or it will print exactly as written.")
        if field.is_combed:
            check = CombedFieldFiller().validate_overflow(field, value)
            if check["will_truncate"]:
                room = len(check["truncated_text"])
                yield ("error", "too_long",
                       f"'{_short(value)}' is {check['original_length']} characters "
                       f"but the form has room for {room}; shorten it or the end "
                       f"will be cut off.")

    if not encodable(value):
        odd = " ".join(dict.fromkeys(c for c in value if not encodable(c)))
        yield ("warning", "cannot_draw",
               f"'{_short(value)}' has characters the form may not print "
               f"({_short(odd) or 'unusual characters'}); replace them with "
               f"plain letters.")


def run_preflight(df, fields, *,
                  output_names: Optional[List[str]] = None,
                  encodable: Optional[Callable[[str], bool]] = None,
                  format_value: Optional[Callable] = None) -> List[Finding]:
    """Check every non-blank row of *df* against the mapped *fields*.

    df: read with dtype=str; its index is the data row's position in the file
        (0 is Excel row 2), so a filtered subset keeps the right row numbers.
    output_names: one file name per row of df, in order; '' skips that row.
    encodable: whether the form's font can draw a string (default: cp1252).
    format_value: BulkPDFGenerator.format_value_tab3. Without it, date-typed
        fields are not checked at all.
    """
    if output_names is not None and len(output_names) != len(df):
        raise ValueError("output_names needs exactly one name per row")
    encodable = encodable or _cp1252

    columns = {str(col).lower(): pos for pos, col in enumerate(df.columns)}
    findings = []
    names = {}   # casefolded file name -> spreadsheet rows that would use it

    for position, (index, values) in enumerate(
            zip(df.index, df.itertuples(index=False, name=None))):
        if all(not _cell_text(v) for v in values):
            continue
        row = int(index) + 2
        if output_names is not None and output_names[position]:
            names.setdefault(output_names[position].casefold(), []).append(row)

        for field in fields:
            column = field.excel_column
            pos = columns.get(column.lower()) if column else None
            raw = values[pos] if pos is not None else None
            where = (f"Row {row}, column '{_short(column)}'" if column
                     else f"Row {row}, field '{_short(field.field_name)}'")

            if field.is_critical and (pos is None or not _cell_text(raw)):
                advice = ("fill in this cell" if pos is not None
                          else "match this field to a spreadsheet column")
                findings.append(Finding(
                    row, field.field_name, "warning", "missing_identifier",
                    f"{where}: there is no value to identify this student; {advice}."))
                continue
            if pos is None:
                continue
            for severity, code, problem in _check_cell(field, raw, format_value, encodable):
                findings.append(Finding(row, field.field_name, severity, code,
                                        f"{where}: {problem}"))

    for rows in names.values():
        if len(rows) < 2:
            continue
        for row in rows:
            others = [str(r) for r in rows if r != row]
            listed = ", ".join(others[:3])
            if len(others) > 3:
                listed += f" and {len(others) - 3} more"
            findings.append(Finding(
                row, "", "warning", "duplicate_filename",
                f"Row {row} would get the same file name as row {listed}, so a "
                f"number will be added; change a name or ID to tell them apart."))

    return sorted(findings, key=lambda f: (f.row, f.field))
