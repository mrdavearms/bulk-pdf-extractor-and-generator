"""A spreadsheet saved beside a batch saying what happened to each row.

The workbook names students: it belongs in the output folder, never in app.log.
"""
import os
from collections import Counter
from datetime import datetime

from openpyxl import Workbook
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.styles import Alignment, Font

STATUSES = ("created", "check", "failed", "skipped")
_COLUMNS = (("Row", "row", 8), ("Student", "identifier", 32), ("Status", "status", 12),
            ("File", "file", 50), ("Note", "note", 70))


def _put(sheet, row, column, value):
    """Write one cell. Text is always stored as text, never as a formula."""
    cell = sheet.cell(row=row, column=column)
    if not isinstance(value, str):
        cell.value = value
        return cell
    cell.value = ILLEGAL_CHARACTERS_RE.sub("", value)
    cell.data_type = "s"
    if cell.value.startswith(("=", "+", "-", "@")):
        cell.quotePrefix = True   # stays text if the cell is edited in Excel
    return cell


def _unused_path(path: str) -> str:
    base, ext = os.path.splitext(path)
    candidate, n = path, 0
    while os.path.exists(candidate):
        n += 1
        candidate = f"{base} ({n}){ext}"
    return candidate


def write_summary(output_dir, rows, *, template_name: str, generated_at: datetime) -> str:
    """Write 'Run summary <date time>.xlsx' into output_dir and return its path."""
    unknown = {r["status"] for r in rows} - set(STATUSES)
    if unknown:
        raise ValueError(f"unknown status: {', '.join(sorted(unknown))}")
    counts = Counter(r["status"] for r in rows)

    book = Workbook()
    summary = book.active
    summary.title = "Summary"
    lines = [("Template", template_name),
             ("Generated", generated_at.strftime("%d/%m/%Y %H:%M")),
             *((status, counts[status]) for status in STATUSES),
             ("Total", len(rows))]
    for r, (label, value) in enumerate(lines, start=1):
        _put(summary, r, 1, label).font = Font(bold=True)
        _put(summary, r, 2, value).alignment = Alignment(horizontal="left")
    summary.column_dimensions["A"].width = 14
    summary.column_dimensions["B"].width = 40

    sheet = book.create_sheet("Rows")
    for c, (heading, _key, width) in enumerate(_COLUMNS, start=1):
        _put(sheet, 1, c, heading).font = Font(bold=True)
        sheet.column_dimensions[sheet.cell(row=1, column=c).column_letter].width = width
    for r, row in enumerate(rows, start=2):
        for c, (_heading, key, _width) in enumerate(_COLUMNS, start=1):
            _put(sheet, r, c, row[key]).alignment = Alignment(vertical="top", wrap_text=True)
    sheet.freeze_panes = "A2"

    path = _unused_path(os.path.join(
        output_dir, f"Run summary {generated_at.strftime('%Y-%m-%d %H%M')}.xlsx"))
    part = path + ".part"
    try:
        book.save(part)
        os.replace(part, path)
    except BaseException:
        try:
            os.remove(part)
        except OSError:
            pass
        raise
    return path
