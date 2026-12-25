"""Regression tests for the November 2026 dependency and safety audit."""
import ast
import inspect
import os
import re
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).parent.parent))

from tests._shipped import shipped_sources
from tests.test_gui_audit_fixes import _generate_headless
from tests.test_update_check import REPO, _mock_response, _http_404, _mock_redirect


def _form(tmp):
    from tests._form_fixture import build_mixed_form
    from pdf_analyzer import PDFAnalyzer
    pdf = os.path.join(tmp, "form.pdf")
    build_mixed_form(pdf)
    with PDFAnalyzer(pdf) as az:
        fields = az.analyze_fields()
    for f in fields:
        f.excel_column = f.field_name
    return pdf, fields


class TestNoStudentDataInAppLog(unittest.TestCase):
    """app.log is sent with bug reports and often sits in a synced folder."""

    def test_generation_logs_row_numbers_not_names_or_values(self):
        from pdf_generator import BulkPDFGenerator
        src = inspect.getsource(BulkPDFGenerator.run_generation_tab3)
        for call in re.findall(r"self\.logger\.\w+\((.*?)\)\n", src, re.S):
            for leak in ("detail", "row_label", "name_parts", "err_str", "str(e)"):
                self.assertNotIn(leak, call, f"logger call passes {leak}: {call}")

    # Names that hold a student's name, a cell value, a file name built from
    # them, or exception text (which can quote any of those).
    LEAKY_NAMES = ("detail", "row_label", "name_parts", "err_str", "raw_val",
                   "row_data", "row_dict", "row", "val", "value", "filename",
                   "output_path", "status_text", "e", "exc", "err_msg")
    LOG_METHODS = {"debug", "info", "warning", "warn", "error", "exception",
                   "critical", "log"}

    def _logger_calls(self):
        """(file, line, source text, argument nodes) of every log call that ships."""
        for filename, source in shipped_sources():
            for node in ast.walk(ast.parse(source)):
                if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                        and node.func.attr in self.LOG_METHODS):
                    continue
                receiver = ast.unparse(node.func.value).split(".")[-1].lower()
                if "log" not in receiver:
                    continue
                yield (filename, node.lineno, ast.get_source_segment(source, node),
                       list(node.args) + [k.value for k in node.keywords])

    def test_no_log_call_in_any_module_passes_names_or_values(self):
        """The same rule for every shipped module, so it follows code that moves."""
        calls = list(self._logger_calls())
        texts = [text for _f, _l, text, _a in calls]
        # The scan must be seeing the generation messages, not passing on nothing.
        for expected in ("Generation warnings for spreadsheet row %s: %d",
                         "Generation failed for spreadsheet row %s: %s",
                         "Generation batch failed"):
            self.assertTrue(any(expected in t for t in texts), f"scan missed: {expected}")

        for filename, lineno, text, args in calls:
            names = set()
            for arg in args:
                names |= self._names_passed(arg)
            for leak in self.LEAKY_NAMES:
                self.assertNotIn(leak, names,
                                 f"{filename}:{lineno} logger call passes {leak}: {text}")
            self.assertNotIn("str(e)", text, f"{filename}:{lineno}: {text}")

    @staticmethod
    def _names_passed(node):
        """Variable names an argument reads. type(x).__name__ does not count:
        an exception's class name holds no data, unlike its text."""
        if (isinstance(node, ast.Attribute) and node.attr == "__name__"
                and isinstance(node.value, ast.Call)
                and isinstance(node.value.func, ast.Name) and node.value.func.id == "type"):
            return set()
        names = {node.id} if isinstance(node, ast.Name) else set()
        for child in ast.iter_child_nodes(node):
            names |= TestNoStudentDataInAppLog._names_passed(child)
        return names


class TestOutputPdfWrittenAtomically(unittest.TestCase):
    """A failed write must not leave a truncated PDF that looks finished."""

    def test_failed_write_leaves_no_file_behind(self):
        from pypdf import PdfWriter
        with tempfile.TemporaryDirectory() as tmp:
            pdf, fields = _form(tmp)
            out = os.path.join(tmp, "Jane_Form.pdf")

            def half_write(self, stream):
                stream.write(b"%PDF-1.7 truncated")
                raise OSError("disk full")

            with patch.object(PdfWriter, "write", half_write):
                with self.assertRaises(OSError):
                    _generate_headless(pdf, out, fields, {"Student_Name": "Jane"})
            self.assertFalse(os.path.exists(out))
            self.assertFalse(os.path.exists(out + ".part"))

    def test_successful_write_leaves_only_the_pdf(self):
        with tempfile.TemporaryDirectory() as tmp:
            pdf, fields = _form(tmp)
            out = os.path.join(tmp, "Jane_Form.pdf")
            _generate_headless(pdf, out, fields, {"Student_Name": "Jane"})
            self.assertTrue(os.path.exists(out))
            self.assertFalse(os.path.exists(out + ".part"))


class TestOutputFilenameLength(unittest.TestCase):

    def test_filename_stem_is_capped(self):
        # The naming statements moved from run_generation_tab3 to
        # generation.build_output_name; the worker must still use it.
        import generation
        from pdf_generator import BulkPDFGenerator
        self.assertIn("stem[:120]", inspect.getsource(generation.build_output_name))
        self.assertIn("generation.build_output_name(",
                      inspect.getsource(BulkPDFGenerator.run_generation_tab3))


class TestUpdateLinkStaysOnThisRepo(unittest.TestCase):
    """The Download button passes html_url to webbrowser.open."""

    def _check_with_manifest_url(self, html_url):
        import json
        import pdf_generator
        resp = _mock_response("v9.9")
        resp.read.return_value = json.dumps(
            {"version": "v9.9", "html_url": html_url}).encode()
        with patch("urllib.request.urlopen", return_value=resp):
            return pdf_generator.check_for_update("v2.0")

    def test_foreign_manifest_url_is_replaced(self):
        for bad in ("file:///C:/Windows/System32/calc.exe", r"\\server\share\x.exe",
                    "https://evil.example/releases", "https://github.com/someone-else/x"):
            result = self._check_with_manifest_url(bad)
            self.assertEqual(result["status"], "update_available")
            self.assertEqual(result["html_url"], f"{REPO}/releases/latest", bad)

    def test_genuine_manifest_url_is_kept(self):
        good = f"{REPO}/releases/tag/v9.9"
        self.assertEqual(self._check_with_manifest_url(good)["html_url"], good)

    def test_genuine_redirect_url_is_kept(self):
        import pdf_generator
        with patch("urllib.request.urlopen",
                   side_effect=[_http_404(), _mock_redirect("v9.9")]):
            result = pdf_generator.check_for_update("v2.0")
        self.assertEqual(result["html_url"], f"{REPO}/releases/tag/v9.9")


class TestPreviewCacheTracksFileChanges(unittest.TestCase):
    """A revised form saved over last year's file must not show the old page."""

    def test_replaced_pdf_is_rendered_afresh(self):
        from visual_preview import VisualPreviewGenerator
        with tempfile.TemporaryDirectory() as tmp:
            pdf, _ = _form(tmp)
            cache = os.path.join(tmp, "cache")
            with VisualPreviewGenerator(pdf, cache_dir=cache) as vp:
                vp._get_page_image(1, 50)
            first = set(os.listdir(cache))

            # Same path, different content and modified time.
            with open(pdf, "ab") as f:
                f.write(b"\n% revised\n")
            os.utime(pdf, (time.time() + 60, time.time() + 60))
            with VisualPreviewGenerator(pdf, cache_dir=cache) as vp:
                vp._get_page_image(1, 50)
            self.assertEqual(len(set(os.listdir(cache)) - first), 1)

    def test_damaged_cache_file_is_re_rendered(self):
        from visual_preview import VisualPreviewGenerator
        with tempfile.TemporaryDirectory() as tmp:
            pdf, _ = _form(tmp)
            cache = os.path.join(tmp, "cache")
            with VisualPreviewGenerator(pdf, cache_dir=cache) as vp:
                vp._get_page_image(1, 50)
            png = os.path.join(cache, os.listdir(cache)[0])
            with open(png, "wb") as f:
                f.write(b"not a png")
            with VisualPreviewGenerator(pdf, cache_dir=cache) as vp:
                img = vp._get_page_image(1, 50)
            self.assertGreater(img.width, 0)


if __name__ == "__main__":
    unittest.main()
