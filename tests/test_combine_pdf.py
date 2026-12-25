"""One printable PDF from many filled forms (combine_pdf.py). Invented people only."""
import os
import random

import fitz
import pytest
from pypdf import PdfReader, PdfWriter
from pypdf.generic import NameObject

from combine_pdf import combine

NAMES = ["Zara Fixture", "Mateo Fixture", "Ada Fixture"]
TICKED = [True, False, True]


def build_form(path):
    doc = fitz.open()
    page = doc.new_page(width=420, height=500)
    # A sizeable piece of shared content, standing in for a form's logo, so the
    # de-duplication has something to show.
    noise = random.Random(1).randbytes(200 * 200 * 3)
    page.insert_image(fitz.Rect(20, 250, 220, 450),
                      pixmap=fitz.Pixmap(fitz.csRGB, 200, 200, noise, False))
    for name, ftype, y, width in (("Name", fitz.PDF_WIDGET_TYPE_TEXT, 40, 200),
                                  ("Approved", fitz.PDF_WIDGET_TYPE_CHECKBOX, 90, 20)):
        w = fitz.Widget()
        w.field_name = name
        w.field_type = ftype
        w.rect = fitz.Rect(150, y, 150 + width, y + 20)
        page.add_widget(w)
    doc.save(path)
    doc.close()


def fill(template, out, name, ticked):
    """The same pypdf calls _generate_single_pdf makes."""
    writer = PdfWriter()
    writer.append(PdfReader(template))
    for page in writer.pages:
        writer.update_page_form_field_values(page, {"Name": name}, auto_regenerate=False)
        if ticked:
            writer.update_page_form_field_values(
                page, {"Approved": NameObject("/Yes")}, auto_regenerate=True)
    with open(out, "wb") as f:
        writer.write(f)


def filled(tmp_path, names=NAMES, ticked=TICKED):
    template = str(tmp_path / "form.pdf")
    build_form(template)
    paths = []
    for i, (name, tick) in enumerate(zip(names, ticked)):
        paths.append(str(tmp_path / f"{i}.pdf"))
        fill(template, paths[-1], name, tick)
    return paths


def test_every_student_keeps_their_values(tmp_path):
    paths = filled(tmp_path)
    out = combine(paths, str(tmp_path / "all.pdf"))
    reader = PdfReader(out)
    assert len(reader.pages) == sum(len(PdfReader(p).pages) for p in paths)
    fields = reader.get_fields()
    assert [fields[f"s{i}.Name"]["/V"] for i in range(3)] == NAMES
    assert [fields[f"s{i}.Approved"].get("/V") == "/Yes" for i in range(3)] == TICKED
    assert reader.trailer["/Root"]["/AcroForm"]["/NeedAppearances"]
    with fitz.open(out) as doc:
        for i, page in enumerate(doc):
            text = page.get_text()
            assert NAMES[i] in text
            assert not any(n in text for n in NAMES if n != NAMES[i])
            values = {w.field_name: w.field_value for w in page.widgets()}
            assert values[f"s{i}.Name"] == NAMES[i]
            assert (values[f"s{i}.Approved"] == "Yes") is TICKED[i]
    assert os.path.getsize(out) < 0.6 * sum(os.path.getsize(p) for p in paths)


def test_identical_students_stay_separate(tmp_path):
    paths = filled(tmp_path, ["Zara Fixture"] * 2, [True, True])
    out = combine(paths, str(tmp_path / "all.pdf"))
    fields = PdfReader(out).get_fields()
    assert {"s0.Name", "s1.Name"} <= set(fields)
    with fitz.open(out) as doc:
        assert ["Zara Fixture" in p.get_text() for p in doc] == [True, True]


def test_identical_pages_without_fields_are_all_kept(tmp_path):
    template = str(tmp_path / "two.pdf")
    with fitz.open() as doc:
        first = doc.new_page()
        w = fitz.Widget()
        w.field_name = "Name"
        w.field_type = fitz.PDF_WIDGET_TYPE_TEXT
        w.rect = fitz.Rect(50, 50, 250, 70)
        first.add_widget(w)
        doc.new_page().insert_text((50, 50), "Instructions")
        doc.save(template)
    paths = [str(tmp_path / f"{i}.pdf") for i in range(2)]
    for path in paths:
        fill(template, path, "Zara Fixture", False)
    pages = PdfReader(combine(paths, str(tmp_path / "all.pdf"))).pages
    assert len({p.indirect_reference.idnum for p in pages}) == len(pages) == 4


def test_never_overwrites_and_leaves_no_part_file(tmp_path):
    paths = filled(tmp_path)
    target = str(tmp_path / "all.pdf")
    with open(target, "wb") as f:
        f.write(b"keep me")
    out = combine(paths, target)
    assert out == str(tmp_path / "all (1).pdf")
    with open(target, "rb") as f:
        assert f.read() == b"keep me"
    assert not [n for n in os.listdir(tmp_path) if n.endswith(".part")]


def test_failed_write_cleans_up(tmp_path, monkeypatch):
    paths = filled(tmp_path)

    def boom(*_a):
        raise OSError("disk full")
    monkeypatch.setattr(os, "replace", boom)
    with pytest.raises(OSError):
        combine(paths, str(tmp_path / "all.pdf"))
    assert not [n for n in os.listdir(tmp_path) if n.startswith("all")]


def test_nothing_to_combine(tmp_path):
    with pytest.raises(ValueError):
        combine([], str(tmp_path / "all.pdf"))
    assert os.listdir(tmp_path) == []
