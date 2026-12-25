"""Check-before-generating rules (preflight.py). Invented people only."""
import numpy as np
import pandas as pd
import pytest

from models import PDFField
from pdf_generator import BulkPDFGenerator
from preflight import Finding, run_preflight

FORMAT = BulkPDFGenerator.format_value_tab3


def field(name, ftype="Text", column=None, **kw):
    kw.setdefault("is_combed", ftype == "Text-Combed")
    return PDFField(field_name=name, field_type=ftype, page=1,
                    length=kw.pop("length", None), combed_fields=kw.pop("combed_fields", []),
                    rect=(0, 0, 10, 10), excel_column=column or name, **kw)


def codes(findings):
    return [(f.row, f.field, f.code) for f in findings]


def test_valid_data_gives_no_findings():
    df = pd.DataFrame({"Name": ["Zara Fixture"], "Code": ["AB12"], "Ok": ["Yes"],
                       "State": ["vic"], "DOB": ["2012-03-14 00:00:00"]}, dtype=str)
    fields = [field("Name", is_critical=True), field("Code", "Text-Combed", length=4),
              field("Ok", "CheckBox", on_states=["Yes"]),
              field("State", "ComboBox", options=["VIC", "NSW"]),
              field("DOB", data_type="date")]
    assert run_preflight(df, fields, format_value=FORMAT) == []


@pytest.mark.parametrize("extra", [
    {"length": 4},
    {"length": 4, "combed_fields": ["Code[0]", "Code[1]", "Code[2]", "Code[3]"]},
])
def test_too_long_for_comb(extra):
    df = pd.DataFrame({"Code": ["ABCD", "ABCDE", "  ABCD  "]})
    out = run_preflight(df, [field("Code", "Text-Combed", **extra)])
    assert codes(out) == [(3, "Code", "too_long")]
    assert out[0].severity == "error"
    assert "Row 3" in out[0].message and "Code" in out[0].message


@pytest.mark.parametrize("ftype,extra,good,bad,code", [
    ("CheckBox", {"on_states": ["Yes"]}, ["Yes", "no", "X", "", np.nan], "maybe", "bad_tick"),
    ("RadioButton", {"on_states": ["Male", "Female"]}, ["male", "", np.nan], "Yes", "bad_tick"),
    ("ComboBox", {"options": ["VIC", "NSW"]}, [" vic ", "", np.nan], "Victoria", "bad_choice"),
    ("ListBox", {"options": ["Maths"]}, ["MATHS", "", "nan"], "Art", "bad_choice"),
])
def test_values_outside_allowed_set(ftype, extra, good, bad, code):
    df = pd.DataFrame({"F": good + [bad], "Other": ["x"] * (len(good) + 1)})
    out = run_preflight(df, [field("F", ftype, **extra)])
    assert codes(out) == [(len(good) + 2, "F", code)]


def test_date_rules_follow_the_supplied_formatter():
    good = ["2012-03-14", "2012-03-14 00:00:00", "40289", "14/03/2012", "1/5/2012", "", np.nan]
    bad = ["next Tuesday", "31/02/2012", "21"]
    df = pd.DataFrame({"DOB": good + bad, "K": ["x"] * 10})
    out = run_preflight(df, [field("DOB", data_type="date")], format_value=FORMAT)
    assert codes(out) == [(r, "DOB", "bad_date") for r in (9, 10, 11)]


def test_without_a_formatter_date_fields_are_not_judged():
    df = pd.DataFrame({"DOB": ["next Tuesday"]})
    fields = [field("DOB", "Text-Combed", length=8, data_type="date")]
    assert run_preflight(df, fields) == []


def test_formatter_is_applied_before_the_length_check():
    df = pd.DataFrame({"N": ["1234.0"]})
    fields = [field("N", "Text-Combed", length=4, data_type="number")]
    assert run_preflight(df, fields, format_value=FORMAT) == []


def test_cannot_draw_default_and_custom():
    df = pd.DataFrame({"Name": ["Zoë O’Fixture", "Zara Fixturę 漢"]})
    out = run_preflight(df, [field("Name")])
    assert codes(out) == [(3, "Name", "cannot_draw")]
    assert "漢" in out[0].message
    out = run_preflight(df, [field("Name")], encodable=str.isascii)
    assert [f.row for f in out] == [2, 3]


def test_nan_is_a_real_name_in_text_fields():
    df = pd.DataFrame({"Name": ["Nan"]})
    assert run_preflight(df, [field("Name", is_critical=True)]) == []


def test_blank_identifier_and_unmapped_identifier():
    df = pd.DataFrame({"first name": ["Zara", np.nan, "  "], "K": ["a", "b", "c"]})
    out = run_preflight(df, [field("First", column="First Name", is_critical=True)])
    assert codes(out) == [(3, "First", "missing_identifier"), (4, "First", "missing_identifier")]
    unmapped = field("Last", is_critical=True)
    unmapped.excel_column = None
    out = run_preflight(df, [unmapped])
    assert [f.row for f in out] == [2, 3, 4]


def test_wholly_blank_rows_are_ignored():
    df = pd.DataFrame({"Name": ["Zara", np.nan, ""]})
    assert run_preflight(df, [field("Name", is_critical=True)]) == []


def test_duplicate_file_names():
    df = pd.DataFrame({"Name": ["Zara", "Ada", "zara", "Mateo"]})
    names = ["Zara_Form.pdf", "Ada_Form.pdf", "zara_form.pdf", ""]
    out = run_preflight(df, [field("Name")], output_names=names)
    assert codes(out) == [(2, "", "duplicate_filename"), (4, "", "duplicate_filename")]
    assert "4" in out[0].message and "2" in out[1].message
    assert run_preflight(df, [field("Name")]) == []


def test_output_names_must_match_rows():
    df = pd.DataFrame({"Name": ["Zara"]})
    with pytest.raises(ValueError):
        run_preflight(df, [field("Name")], output_names=["a.pdf", "b.pdf"])


def test_row_numbers_survive_filtering_and_results_are_sorted():
    df = pd.DataFrame({"B": ["漢", "漢", "漢"], "A": ["漢", "漢", "漢"]})
    out = run_preflight(df.loc[[2, 0]], [field("B"), field("A")])
    assert [(f.row, f.field) for f in out] == [(2, "A"), (2, "B"), (4, "A"), (4, "B")]


def test_long_values_are_capped_in_messages():
    value = "Q" * 30 + "R" * 30
    df = pd.DataFrame({"Code": [value]})
    out = run_preflight(df, [field("Code", "Text-Combed", length=4)])
    assert value not in out[0].message and "R" * 11 not in out[0].message
    assert isinstance(out[0], Finding)


def test_skips_signature_button_and_absent_columns():
    df = pd.DataFrame({"S": ["漢"], "P": ["漢"]})
    fields = [field("S", "Signature"), field("P", "Button"), field("Gone")]
    assert run_preflight(df, fields) == []
