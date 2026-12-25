# tests/_shipped.py
"""Every Python module that ships in the app: the .py files beside pdf_generator.py.

File-scanning tests use this instead of a fixed list of names, so a rule
keeps covering code when it moves to a new module.
"""
from pathlib import Path

REPO = Path(__file__).parent.parent

# Written at build time, git-ignored, holds three constants.
_NOT_SOURCE = {'_version.py'}


def shipped_modules():
    """Sorted paths of the app's modules. Fails loudly if the glob finds nothing."""
    paths = sorted(p for p in REPO.glob('*.py') if p.name not in _NOT_SOURCE)
    names = {p.name for p in paths}
    missing = {'pdf_generator.py', 'theme.py', 'markdown_renderer.py', 'models.py'} - names
    assert not missing, f'shipped-module scan did not find {sorted(missing)}'
    return paths


def shipped_sources():
    """(file name, source text) for every shipped module."""
    return [(p.name, p.read_text(encoding='utf-8')) for p in shipped_modules()]
