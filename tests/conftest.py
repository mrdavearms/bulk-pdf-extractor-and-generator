"""Shared by every test."""
import pytest

import app_paths


@pytest.fixture(autouse=True)
def _no_personal_folders(monkeypatch):
    """Looking for a moved form never reads the real Documents, Downloads or
    Desktop: macOS would ask the person at the computer for permission."""
    monkeypatch.setattr(app_paths, 'home_folders', lambda: [])
