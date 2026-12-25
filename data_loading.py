"""Spreadsheet helpers for Bulk PDF Generator (no Tk).

Moved unchanged from BulkPDFGenerator in pdf_generator.py, where each is
still reachable under its old name (BulkPDFGenerator.find_duplicate_headers,
BulkPDFGenerator.row_is_blank).
"""

import pandas as pd


def find_duplicate_headers(raw_headers) -> list:
    """Column headers that appear more than once (case-insensitively).

    pandas mangles the second occurrence to 'Name.1', which then matches no
    PDF field — the column looks present but silently fills nothing.
    """
    seen = {}
    duplicates = []
    for header in raw_headers or []:
        key = str(header).strip().lower()
        if not key or key == 'nan':
            continue
        if key in seen:
            if seen[key] not in duplicates:
                duplicates.append(seen[key])
        else:
            seen[key] = str(header).strip()
    return duplicates


def row_is_blank(row) -> bool:
    """True only when EVERY cell in the row is empty.

    The preview used to drop any row whose first preview column was blank,
    so a student missing only their surname disappeared from the table —
    unselectable, ungeneratable — while validation still counted them. The
    two disagreed, and the missing student was invisible.
    """
    for value in row.values:
        if pd.isna(value):
            continue
        if str(value).strip() != '':
            return False
    return True
