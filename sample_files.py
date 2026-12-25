"""Invented form and spreadsheet for "Try with sample".

Uses PyMuPDF, so call it from the main thread only. Every person is made up.
"""
import os

import fitz
import openpyxl

# Headings match the field names, with spaces for underscores, so Auto-Map works.
_HEADINGS = ("First Name", "Last Name", "Student ID", "Date of Birth",
             "Year Level", "Needs Extra Time")
_STUDENTS = (
    ("Alex", "Sample", "100001", "14/03/2009", "11", "Yes"),
    ("Billie", "Sample", "100002", "02/11/2008", "12", "No"),
    ("Casey", "Sample", "100003", "27/06/2009", "11", "Yes"),
    ("Devi", "Sample", "100004", "09/01/2008", "12", "No"),
    ("Eli", "Sample", "100005", "30/08/2009", "11", "Yes"),
)
_YEAR_LEVELS = ["7", "8", "9", "10", "11", "12"]


def _unused_path(path: str) -> str:
    base, ext = os.path.splitext(path)
    candidate, n = path, 0
    while os.path.exists(candidate):
        n += 1
        candidate = f"{base} ({n}){ext}"
    return candidate


def _save(path: str, write) -> str:
    """Write through a .part file to a name nothing else is using."""
    path = _unused_path(path)
    part = path + ".part"
    try:
        write(part)
        os.replace(part, path)
    except BaseException:
        try:
            os.remove(part)
        except OSError:
            pass
        raise
    return path


def _build_form(path: str) -> None:
    doc = fitz.open()
    page = doc.new_page(width=595, height=842)   # A4
    page.insert_text((60, 70), "Sample form (invented, for practice only)", fontsize=16)

    widgets = (
        ("First_Name", fitz.PDF_WIDGET_TYPE_TEXT, 220, {}),
        ("Last_Name", fitz.PDF_WIDGET_TYPE_TEXT, 220, {}),
        ("Student_ID", fitz.PDF_WIDGET_TYPE_TEXT, 144,
         {"text_maxlen": 6, "field_flags": fitz.PDF_TX_FIELD_IS_COMB}),
        ("Date_of_Birth", fitz.PDF_WIDGET_TYPE_TEXT, 120, {}),
        ("Year_Level", fitz.PDF_WIDGET_TYPE_COMBOBOX, 80, {"choice_values": _YEAR_LEVELS}),
        ("Needs_Extra_Time", fitz.PDF_WIDGET_TYPE_CHECKBOX, 18, {}),
    )
    for i, (name, ftype, width, extra) in enumerate(widgets):
        top = 110 + i * 42
        page.insert_text((60, top + 13), name.replace("_", " "), fontsize=11)
        widget = fitz.Widget()
        widget.field_name = name
        widget.field_type = ftype
        widget.rect = fitz.Rect(220, top, 220 + width, top + 18)
        widget.border_color = (0.5, 0.5, 0.5)
        widget.border_width = 0.5
        for key, value in extra.items():
            setattr(widget, key, value)
        page.add_widget(widget)

    doc.save(path)
    doc.close()


def _build_workbook(path: str) -> None:
    book = openpyxl.Workbook()
    sheet = book.active
    sheet.title = "Students"
    sheet.append(_HEADINGS)
    for student in _STUDENTS:
        sheet.append(student)
    for c, heading in enumerate(_HEADINGS, start=1):
        sheet.column_dimensions[sheet.cell(row=1, column=c).column_letter].width = 20
    book.save(path)


def create_sample(folder: str) -> tuple:
    """Write the sample form and workbook into *folder*; return (pdf, xlsx).

    Existing files are kept: a second run adds " (1)" to the new names.
    """
    os.makedirs(folder, exist_ok=True)
    pdf = _save(os.path.join(folder, "Sample form.pdf"), _build_form)
    xlsx = _save(os.path.join(folder, "Sample students.xlsx"), _build_workbook)
    return pdf, xlsx
