"""One-box-per-letter fields: the drawing stored in the PDF. Invented people only.

macOS Preview shows the drawing stored in the file (/AP /N). PyMuPDF and
Poppler redraw the field themselves, so rendering with either proves nothing
here: these tests read the stored drawing.
"""
import logging
from types import SimpleNamespace

import fitz
import pandas as pd
import pytest
from pypdf import PdfReader, PdfWriter
from pypdf.generic import ContentStream, NameObject

from combine_pdf import combine
from pdf_analyzer import PDFAnalyzer
from pdf_generator import BulkPDFGenerator
from sample_files import create_sample

COMB = 1 << 24
BOXES = 10
WIDTH = 200
BOX = WIDTH / BOXES


def build_form(path, da="/Helv 0 Tf 0 g", comb=True):
    """A 10-box field "Surname" and an ordinary text field "Notes"."""
    doc = fitz.open()
    page = doc.new_page(width=420, height=300)
    for name, y in (("Surname", 40), ("Notes", 90)):
        w = fitz.Widget()
        w.field_name = name
        w.field_type = fitz.PDF_WIDGET_TYPE_TEXT
        w.rect = fitz.Rect(50, y, 50 + WIDTH, y + 16)
        if name == "Surname":
            w.text_maxlen = BOXES
            w.field_flags = COMB if comb else 0
        annot = page.add_widget(w)
        doc.xref_set_key(annot.xref, "DA", f"({da})")
    doc.save(path)
    doc.close()


def generate(pdf, out, row):
    with PDFAnalyzer(pdf) as analyzer:
        fields = analyzer.analyze_fields()
    for f in fields:
        f.excel_column = f.field_name
    fake = SimpleNamespace(format_value_tab3=BulkPDFGenerator.format_value_tab3,
                           logger=logging.getLogger("comb-test"))
    ctx = {"_reader": PdfReader(pdf), "analyzed_fields": fields,
           "combed_padding": False, "combed_align": "left"}
    return BulkPDFGenerator._generate_single_pdf(fake, ctx, pd.Series(row), out)


def widgets(pdf):
    """[(own or parent's field name, widget)] in page order."""
    return [(a.get_object().get_inherited("/T"), a.get_object())
            for page in PdfReader(pdf).pages for a in page.get("/Annots", [])]


def widget(pdf, name):
    return next(w for n, w in widgets(pdf) if n == name)


def drawn(w):
    """[(x, y, text)] for every piece of text in the stored drawing."""
    stream = w["/AP"]["/N"]
    x = y = 0.0
    pieces = []
    for operands, operator in ContentStream(stream, None).operations:
        if operator == b"BT":
            x = y = 0.0
        elif operator == b"Td":
            x, y = x + float(operands[0]), y + float(operands[1])
        elif operator == b"Tj":
            raw = operands[0]
            raw = raw if isinstance(raw, bytes) else raw.original_bytes
            pieces.append((x, y, raw.decode("cp1252")))
    return pieces


def font_size(w):
    return next(float(operands[1]) for operands, operator
                in ContentStream(w["/AP"]["/N"], None).operations if operator == b"Tf")


def assert_one_letter_per_box(pieces, value, box):
    assert "".join(text for _, _, text in pieces) == value
    assert len(pieces) == len(value)
    for i, (x, y, _) in enumerate(pieces):
        assert i * box <= x < (i + 1) * box
        assert y == pieces[0][1]


def test_each_letter_is_drawn_in_its_own_box(tmp_path):
    pdf, out = str(tmp_path / "form.pdf"), str(tmp_path / "out.pdf")
    build_form(pdf)
    assert generate(pdf, out, {"Surname": "HHHHH", "Notes": "x"}) == []
    pieces = drawn(widget(out, "Surname"))
    assert_one_letter_per_box(pieces, "HHHHH", BOX)
    # The same letter is centred the same way in every box, so the steps
    # between them are exactly one box.
    steps = [b[0] - a[0] for a, b in zip(pieces, pieces[1:])]
    assert steps == pytest.approx([BOX] * 4, abs=0.01)


def test_accents_and_apostrophes_are_all_drawn(tmp_path):
    pdf, out = str(tmp_path / "form.pdf"), str(tmp_path / "out.pdf")
    build_form(pdf)
    assert generate(pdf, out, {"Surname": "Zoë O'Br(n", "Notes": "x"}) == []
    w = widget(out, "Surname")
    assert_one_letter_per_box(drawn(w), "Zoë O'Br(n", BOX)
    assert w["/V"] == "Zoë O'Br(n"


def test_wide_letters_stay_inside_narrow_boxes(tmp_path):
    """Boxes narrower than they are tall: the letters shrink to the box."""
    pdf, out = str(tmp_path / "form.pdf"), str(tmp_path / "out.pdf")
    build_form(pdf)
    with fitz.open(pdf) as doc:
        w = next(w for w in doc[0].widgets() if w.field_name == "Surname")
        doc.xref_set_key(w.xref, "Rect", "[50 200 130 230]")
        doc.save(str(tmp_path / "narrow.pdf"))
    generate(str(tmp_path / "narrow.pdf"), out, {"Surname": "WWWWWWWWWW"})
    w = widget(out, "Surname")
    assert_one_letter_per_box(drawn(w), "W" * 10, 8)
    assert font_size(w) * 0.944 <= 8   # a Helvetica W is 0.944 of its size


def test_too_long_value_is_cut_to_the_boxes_with_a_warning(tmp_path):
    pdf, out = str(tmp_path / "form.pdf"), str(tmp_path / "out.pdf")
    build_form(pdf)
    warnings = generate(pdf, out, {"Surname": "Fixture-Sample", "Notes": "x"})
    assert len(warnings) == 1 and "saved as 'Fixture-Sa'" in warnings[0]
    assert_one_letter_per_box(drawn(widget(out, "Surname")), "Fixture-Sa", BOX)


def test_a_size_set_by_the_form_is_kept(tmp_path):
    pdf, out = str(tmp_path / "form.pdf"), str(tmp_path / "out.pdf")
    build_form(pdf, da="/Helv 7 Tf 0 0 1 rg")
    generate(pdf, out, {"Surname": "Fixture", "Notes": "x"})
    w = widget(out, "Surname")
    assert_one_letter_per_box(drawn(w), "Fixture", BOX)
    assert font_size(w) == 7
    assert b"0 0 1 rg" in w["/AP"]["/N"].get_data()


def test_box_count_held_by_the_parent_field(tmp_path):
    """One field shown twice keeps its box count on the parent, not the widgets."""
    pdf, out = str(tmp_path / "form.pdf"), str(tmp_path / "out.pdf")
    build_form(str(tmp_path / "flat.pdf"))
    writer = PdfWriter()
    writer.append(PdfReader(str(tmp_path / "flat.pdf")))
    page = writer.pages[0]
    kid = page["/Annots"][0].get_object()
    parent = kid.__class__()
    for key in ("/T", "/FT", "/Ff", "/MaxLen", "/DA"):
        parent[NameObject(key)] = kid.pop(key)
    parent_ref = writer._add_object(parent)
    parent[NameObject("/Kids")] = page["/Annots"].__class__([page["/Annots"][0]])
    kid[NameObject("/Parent")] = parent_ref
    form_fields = writer._root_object["/AcroForm"]["/Fields"]
    form_fields[0] = parent_ref
    writer.write(pdf)

    generate(pdf, out, {"Surname": "Fixture", "Notes": "x"})
    w = widget(out, "Surname")
    assert_one_letter_per_box(drawn(w), "Fixture", BOX)
    assert "/MaxLen" not in w


def reference_stream(pdf, name, value, regenerate):
    """What pypdf alone draws for the field."""
    writer = PdfWriter()
    writer.append(PdfReader(pdf))
    writer.update_page_form_field_values(
        writer.pages[0], {name: value}, auto_regenerate=regenerate)
    w = next(a.get_object() for a in writer.pages[0]["/Annots"]
             if a.get_object().get("/T") == name)
    return w["/AP"]["/N"].get_data()


def test_ordinary_text_fields_are_drawn_as_before(tmp_path):
    pdf, out = str(tmp_path / "form.pdf"), str(tmp_path / "out.pdf")
    build_form(pdf)
    generate(pdf, out, {"Surname": "Fixture", "Notes": "Zara Fixture"})
    assert (widget(out, "Notes")["/AP"]["/N"].get_data()
            == reference_stream(pdf, "Notes", "Zara Fixture", False))


def test_length_limit_without_boxes_is_drawn_as_before(tmp_path):
    """A length limit alone is not a comb: the PDF shows no boxes."""
    pdf, out = str(tmp_path / "form.pdf"), str(tmp_path / "out.pdf")
    build_form(pdf, comb=False)
    generate(pdf, out, {"Surname": "Fixture", "Notes": "x"})
    w = widget(out, "Surname")
    assert [text for _, _, text in drawn(w)] == ["Fixture"]
    assert w["/AP"]["/N"].get_data() == reference_stream(pdf, "Surname", "Fixture", True)


def test_combined_pdf_keeps_the_boxed_drawing(tmp_path):
    pdf = str(tmp_path / "form.pdf")
    build_form(pdf)
    names = ["Zoë O'Br", "Fixture"]
    outs = [str(tmp_path / f"{i}.pdf") for i in range(2)]
    for out, name in zip(outs, names):
        generate(pdf, out, {"Surname": name, "Notes": "x"})
    combined = combine(outs, str(tmp_path / "all.pdf"))
    found = [w for n, w in widgets(combined) if n == "Surname"]
    assert len(found) == 2
    for w, name in zip(found, names):
        assert_one_letter_per_box(drawn(w), name, BOX)


def test_try_with_sample_form_draws_its_boxes(tmp_path):
    pdf, xlsx = create_sample(str(tmp_path))
    row = {k.replace(" ", "_"): v
           for k, v in pd.read_excel(xlsx, dtype=str).iloc[0].items()}
    out = str(tmp_path / "out.pdf")
    generate(pdf, out, row)
    combs = [w for _, w in widgets(out) if int(w.get("/Ff", 0)) & COMB]
    assert combs
    for w in combs:
        left, _, right, _ = (float(v) for v in w["/Rect"])
        assert_one_letter_per_box(
            drawn(w), w["/V"], (right - left) / int(w["/MaxLen"]))
