"""Run summary workbook (run_summary.py). Invented people only."""
import os
from datetime import datetime

import openpyxl
import pytest

from run_summary import write_summary

WHEN = datetime(2026, 3, 4, 9, 7)


def rows():
    return [
        {"row": 2, "identifier": "Zara Fixture", "status": "created", "file": "Zara.pdf", "note": ""},
        {"row": 3, "identifier": "=HYPERLINK(\"x\")", "status": "check", "file": "+1.pdf",
         "note": "-2+3"},
        {"row": 4, "identifier": "@cmd", "status": "failed", "file": "", "note": "bad\x00char"},
        {"row": 5, "identifier": "Ada Fixture", "status": "created", "file": "Ada.pdf", "note": ""},
    ]


def test_name_sheets_counts_and_layout(tmp_path):
    path = write_summary(str(tmp_path), rows(), template_name="Fixture Form", generated_at=WHEN)
    assert os.path.basename(path) == "Run summary 2026-03-04 0907.xlsx"
    wb = openpyxl.load_workbook(path)
    assert wb.sheetnames == ["Summary", "Rows"]
    summary = {r[0]: r[1] for r in wb["Summary"].iter_rows(values_only=True) if r[0]}
    assert summary["created"] == 2 and summary["check"] == 1
    assert summary["failed"] == 1 and summary["skipped"] == 0
    assert summary["Total"] == 4 and summary["Template"] == "Fixture Form"
    ws = wb["Rows"]
    assert [c.value for c in ws[1]] == ["Row", "Student", "Status", "File", "Note"]
    assert ws.freeze_panes == "A2" and ws.max_row == 5
    assert ws["A2"].value == 2
    assert ws.column_dimensions["E"].width >= 30


def test_formula_like_text_stays_text(tmp_path):
    path = write_summary(str(tmp_path), rows(), template_name="=1+1", generated_at=WHEN)
    wb = openpyxl.load_workbook(path)
    for ws in wb:
        for r in ws.iter_rows():
            for c in r:
                assert c.data_type != "f", c.value
    ws = wb["Rows"]
    assert ws["B3"].value == "=HYPERLINK(\"x\")" and ws["B3"].quotePrefix
    assert ws["D3"].value == "+1.pdf" and ws["E3"].value == "-2+3"
    assert ws["B4"].value == "@cmd" and ws["E4"].value == "badchar"


def test_never_overwrites_and_leaves_no_temp_file(tmp_path):
    a = write_summary(str(tmp_path), rows(), template_name="F", generated_at=WHEN)
    b = write_summary(str(tmp_path), [], template_name="F", generated_at=WHEN)
    c = write_summary(str(tmp_path), [], template_name="F", generated_at=WHEN)
    assert os.path.basename(b) == "Run summary 2026-03-04 0907 (1).xlsx"
    assert os.path.basename(c) == "Run summary 2026-03-04 0907 (2).xlsx"
    assert openpyxl.load_workbook(a)["Rows"].max_row == 5
    assert sorted(os.listdir(tmp_path)) == sorted(os.path.basename(p) for p in (a, b, c))


def test_failed_write_cleans_up(tmp_path, monkeypatch):
    def boom(*_a):
        raise OSError("disk full")
    monkeypatch.setattr(os, "replace", boom)
    with pytest.raises(OSError):
        write_summary(str(tmp_path), rows(), template_name="F", generated_at=WHEN)
    assert os.listdir(tmp_path) == []


def test_unknown_status_is_refused(tmp_path):
    with pytest.raises(ValueError):
        write_summary(str(tmp_path), [{"row": 2, "identifier": "", "status": "done",
                                       "file": "", "note": ""}],
                      template_name="F", generated_at=WHEN)
    assert os.listdir(tmp_path) == []
