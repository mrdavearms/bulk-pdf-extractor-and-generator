"""Join filled form PDFs into one file for printing, keeping every value.

pypdf only (no PyMuPDF), so this is safe to call from a worker thread.
"""
import os

from pypdf import PdfReader, PdfWriter

# Each pass of compress_identical_objects() merges one level of a chain: two
# images only match once the colour profiles they point to have been merged.
# Fonts nest about this deep.
_COMPRESS_PASSES = 5


def _unused_path(path: str) -> str:
    base, ext = os.path.splitext(path)
    candidate, n = path, 0
    while os.path.exists(candidate):
        n += 1
        candidate = f"{base} ({n}){ext}"
    return candidate


def combine(pdf_paths, out_path: str) -> str:
    """Merge *pdf_paths* in order and return the path written.

    Every copy of a form has the same field names, and same-named fields share
    one value in a PDF. Each input's fields are therefore grouped under its own
    top-level name (s0, s1, ...) before it is appended.
    """
    pdf_paths = list(pdf_paths)
    if not pdf_paths:
        raise ValueError("There are no PDFs to combine")

    writer = PdfWriter()
    for i, path in enumerate(pdf_paths):
        reader = PdfReader(path)
        reader.add_form_topname(f"s{i}")
        writer.append(reader)
    # The logo, fonts and page artwork are the same in every copy.
    for _ in range(_COMPRESS_PASSES):
        writer.compress_identical_objects()
    writer.set_need_appearances_writer(True)

    out_path = _unused_path(out_path)
    part = out_path + ".part"
    try:
        with open(part, "wb") as f:
            writer.write(f)
        os.replace(part, out_path)
    except BaseException:
        try:
            os.remove(part)
        except OSError:
            pass
        raise
    return out_path
