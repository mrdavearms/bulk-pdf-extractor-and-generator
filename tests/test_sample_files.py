""""Try with sample" files (sample_files.py): a first run must be warning-free."""
import logging
import os
from types import SimpleNamespace

import pandas as pd
from pypdf import PdfReader

from pdf_analyzer import PDFAnalyzer
from pdf_generator import BulkPDFGenerator, _guess_data_type
from preflight import run_preflight
from sample_files import create_sample


def analyse_and_map(pdf, df):
    with PDFAnalyzer(pdf) as analyzer:
        fields = analyzer.analyze_fields()
    columns = {c.lower(): c for c in df.columns}
    for f in fields:
        f.excel_column = columns.get(f.field_name.replace("_", " ").lower())
        f.data_type = _guess_data_type(f.field_name)
        f.is_critical = f.field_name in ("First_Name", "Last_Name")
    return fields


def test_sample_loads_maps_and_passes_preflight(tmp_path):
    pdf, xlsx = create_sample(str(tmp_path / "new folder"))
    assert os.path.basename(pdf) == "Sample form.pdf"
    assert os.path.basename(xlsx) == "Sample students.xlsx"
    with pd.ExcelFile(xlsx) as book:
        assert len(book.sheet_names) == 1
    df = pd.read_excel(xlsx, dtype=str)
    assert len(df) == 5 and all(df["Last Name"].str.contains("Sample"))
    fields = analyse_and_map(pdf, df)
    assert all(f.excel_column for f in fields)
    types = {f.field_type for f in fields}
    assert {"Text", "Text-Combed", "CheckBox", "ComboBox"} <= types
    assert any(f.data_type == "date" for f in fields)
    assert run_preflight(df, fields, format_value=BulkPDFGenerator.format_value_tab3) == []


def test_every_sample_row_fills_without_warnings(tmp_path):
    pdf, xlsx = create_sample(str(tmp_path))
    df = pd.read_excel(xlsx, dtype=str)
    fake = SimpleNamespace(format_value_tab3=BulkPDFGenerator.format_value_tab3,
                           logger=logging.getLogger("sample-test"))
    ctx = {"_reader": PdfReader(pdf), "analyzed_fields": analyse_and_map(pdf, df),
           "combed_padding": False, "combed_align": "left"}
    for idx, row in df.iterrows():
        out = str(tmp_path / f"filled {idx}.pdf")
        assert BulkPDFGenerator._generate_single_pdf(fake, ctx, row, out) == []
        assert PdfReader(out).get_fields()["First_Name"]["/V"] == row["First Name"]


def test_does_not_overwrite_edited_sample(tmp_path):
    pdf, xlsx = create_sample(str(tmp_path))
    with open(xlsx, "wb") as f:
        f.write(b"edited")
    pdf2, xlsx2 = create_sample(str(tmp_path))
    assert (pdf2, xlsx2) != (pdf, xlsx)
    assert os.path.basename(xlsx2) == "Sample students (1).xlsx"
    with open(xlsx, "rb") as f:
        assert f.read() == b"edited"
    assert not [n for n in os.listdir(tmp_path) if n.endswith(".part")]
