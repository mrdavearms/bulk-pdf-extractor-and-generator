# Check for Updates Feature — Implementation Plan

> **For agentic workers:** REQUIRED: Use superpowers:subagent-driven-development (if subagents available) or superpowers:executing-plans to implement this plan. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a "Check for Updates" button to the About tab that queries the GitHub Releases API and notifies the user if a newer version is available.

**Architecture:** The git tag at build time is baked into `_version.py` as `BUILD_VERSION`. A pure function `check_for_update()` hits the GitHub Releases API using only stdlib (`urllib`). The About tab button runs this on a background thread and dispatches the result back to the UI via `root.after()` — consistent with the app's existing thread-safety pattern. Build info is read once in `__init__` and stored on `self` to avoid duplicate subprocess calls.

**Tech Stack:** Python stdlib only (`urllib.request`, `json`, `threading`) — no new dependencies. tkinter for UI. `unittest.mock` for tests.

---

## Chunk 1: Bake version tag into `_version.py`

### Task 1: Add `BUILD_VERSION` to `_generate_version.py`

**Files:**
- Modify: `_generate_version.py`
- Modify: `_version.py` (auto-generated — verify output shape)
- Create: `tests/__init__.py` (empty)
- Create: `tests/test_generate_version.py`

**Context:** `_generate_version.py` currently writes `BUILD_COMMIT` and `BUILD_DATE` to `_version.py`. It does not capture the git tag. This task adds `BUILD_VERSION` (e.g. `"v2.6"`) by reading the nearest tag with `git describe --tags --abbrev=0`. If no tag exists (fresh checkout with no tags), it falls back to `"dev"`.

**Patching note:** Tests must patch `_generate_version.os.path.abspath` (not bare `os.path.abspath`) because Python's mock patches the name *as imported into the target module*. `_generate_version.py` calls `os.path.abspath(__file__)` to build `script_dir`, so that is the correct interception point.

- [ ] **Step 1: Create `tests/` directory and write the failing tests**

```bash
mkdir -p tests
touch tests/__init__.py
```

Create `tests/test_generate_version.py`:

```python
"""Tests for _generate_version.py version baking."""
import os
import sys
import subprocess
import unittest
from unittest.mock import patch
from pathlib import Path
import tempfile

sys.path.insert(0, str(Path(__file__).parent.parent))

import _generate_version


class TestGenerateVersion(unittest.TestCase):

    def _run_with_tmp(self, fake_check_output, tmp):
        """Helper: run main() with git calls mocked and output redirected to tmp."""
        with patch.object(_generate_version.subprocess, 'check_output',
                          side_effect=fake_check_output):
            with patch.object(_generate_version.os.path, 'abspath', return_value=tmp):
                _generate_version.main()

    def test_writes_build_version_from_tag(self):
        """BUILD_VERSION is written when a git tag exists."""
        def fake(cmd, **kwargs):
            return {
                ('git', 'log', '-1', '--format=%h'): 'abc1234',
                ('git', 'log', '-1', '--format=%cd', '--date=format:%d %b %Y'): '17 Mar 2026',
                ('git', 'describe', '--tags', '--abbrev=0'): 'v2.6',
            }[tuple(cmd)]

        with tempfile.TemporaryDirectory() as tmp:
            self._run_with_tmp(fake, tmp)
            content = Path(tmp, '_version.py').read_text()

        self.assertIn('BUILD_COMMIT = "abc1234"', content)
        self.assertIn('BUILD_DATE = "17 Mar 2026"', content)
        self.assertIn('BUILD_VERSION = "v2.6"', content)

    def test_writes_dev_when_no_tag(self):
        """BUILD_VERSION falls back to 'dev' when no git tag exists."""
        def fake(cmd, **kwargs):
            if 'describe' in cmd:
                raise subprocess.CalledProcessError(128, cmd)
            return {
                ('git', 'log', '-1', '--format=%h'): 'abc1234',
                ('git', 'log', '-1', '--format=%cd', '--date=format:%d %b %Y'): '17 Mar 2026',
            }[tuple(cmd)]

        with tempfile.TemporaryDirectory() as tmp:
            self._run_with_tmp(fake, tmp)
            content = Path(tmp, '_version.py').read_text()

        self.assertIn('BUILD_VERSION = "dev"', content)


if __name__ == '__main__':
    unittest.main()
```

- [ ] **Step 2: Run tests to confirm they fail**

```bash
cd /Users/davidarmstrong/Antigravity/VCAA_PDF_App
python -m pytest tests/test_generate_version.py -v
```

Expected: FAIL — `AssertionError: 'BUILD_VERSION' not found in content`

- [ ] **Step 3: Update `_generate_version.py` to add BUILD_VERSION**

After the block that reads `commit` and `date`, add:

```python
    # Read latest tag (BUILD_VERSION)
    try:
        version = subprocess.check_output(
            ['git', 'describe', '--tags', '--abbrev=0'],
            cwd=script_dir,
            stderr=subprocess.DEVNULL,
            text=True
        ).strip()
    except Exception:
        version = 'dev'
```

In the file-write block, add after the existing two lines:

```python
        f.write(f'BUILD_VERSION = "{version}"\n')
```

Update the print line:

```python
    print(f'_version.py written: {version}  ·  {commit}  ·  {date}')
```

- [ ] **Step 4: Run tests to confirm they pass**

```bash
python -m pytest tests/test_generate_version.py -v
```

Expected: 2 tests PASS

- [ ] **Step 5: Commit**

```bash
git add _generate_version.py tests/__init__.py tests/test_generate_version.py
git commit -m "feat: bake BUILD_VERSION git tag into _version.py"
```

---

## Chunk 2: Replace hardcoded `v2.5` with dynamic version

### Task 2: Update `_get_build_info()` and all version display sites

**Files:**
- Modify: `pdf_generator.py:43-71` (`_get_build_info`)
- Modify: `pdf_generator.py:634` (class `BulkPDFGenerator.__init__` — window title, around line 639)
- Modify: `pdf_generator.py:1089-1093` (About tab version string, inside `setup_tab_about`)
- Modify: `pdf_generator.py:1782-1812` (Excel export version string)
- Create: `tests/test_version_display.py`

**Context:**
- `_get_build_info()` returns a 2-tuple `(commit, date)`. Widen it to a 3-tuple `(commit, date, version)`.
- `v2.5` is hardcoded in 4 runtime locations: window title (line 639), About tab (line 1091), Excel export (line 1812), and the docstring (line 3 — leave this, it's a static comment).
- To avoid calling `_get_build_info()` redundantly, call it **once** in `__init__` and cache as `self._build_info = _get_build_info()`. Then the two other call sites (`setup_tab_about` and the Excel export method) read from `self._build_info`.
- Tests must NOT reload `pdf_generator` (it imports tkinter, which crashes headless). Instead patch `sys.modules['_version']` before the first import, then call `_get_build_info` directly.

- [ ] **Step 1: Write the failing test**

Create `tests/test_version_display.py`:

```python
"""Tests for _get_build_info() helper."""
import sys
import unittest
from unittest.mock import MagicMock
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))


def _make_version_module(commit, date, version=None):
    """Return a mock _version module with given attributes."""
    m = MagicMock()
    m.BUILD_COMMIT = commit
    m.BUILD_DATE = date
    if version is not None:
        m.BUILD_VERSION = version
    else:
        # Simulate missing BUILD_VERSION (old build)
        del m.BUILD_VERSION
    return m


class TestGetBuildInfo(unittest.TestCase):

    def setUp(self):
        # Ensure _version module is removable between tests
        sys.modules.pop('_version', None)

    def _call(self, mock_version_module):
        """Inject mock _version and call _get_build_info without reloading pdf_generator."""
        sys.modules['_version'] = mock_version_module
        # Import the function directly from source to avoid triggering tkinter
        import importlib.util
        spec = importlib.util.spec_from_file_location(
            '_get_build_info_only',
            Path(__file__).parent.parent / 'pdf_generator.py'
        )
        # We only need the function — parse it out via exec on a minimal subset
        # Instead: import normally (tkinter already imported once if display exists),
        # but guard with a try/except for headless environments.
        try:
            import pdf_generator
            return pdf_generator._get_build_info()
        except Exception:
            self.skipTest("Skipping: display not available (headless environment)")

    def test_returns_three_tuple_from_version_module(self):
        """_get_build_info returns (commit, date, version) from _version module."""
        mock_v = _make_version_module('abc1234', '17 Mar 2026', 'v2.6')
        sys.modules['_version'] = mock_v
        import pdf_generator
        result = pdf_generator._get_build_info()
        self.assertEqual(result, ('abc1234', '17 Mar 2026', 'v2.6'))

    def test_falls_back_to_dev_when_no_build_version(self):
        """_get_build_info returns 'dev' as version when BUILD_VERSION absent (old build)."""
        mock_v = _make_version_module('abc1234', '17 Mar 2026', version=None)
        sys.modules['_version'] = mock_v
        import pdf_generator
        commit, date, version = pdf_generator._get_build_info()
        self.assertEqual(version, 'dev')
        self.assertEqual(commit, 'abc1234')


if __name__ == '__main__':
    unittest.main()
```

- [ ] **Step 2: Run test to confirm it fails**

```bash
python -m pytest tests/test_version_display.py -v
```

Expected: FAIL — `ValueError: not enough values to unpack` (3-tuple not yet returned)

- [ ] **Step 3: Update `_get_build_info()` to return a 3-tuple**

Replace the entire `_get_build_info()` function body in `pdf_generator.py` (lines 43–71):

```python
def _get_build_info() -> tuple:
    """Return (commit_hash, build_date, version_tag) for display.

    Priority:
    1. _version.py — baked in at build time by _generate_version.py (works in frozen exe)
    2. git subprocess — live read when running from source
    3. Fallback strings if neither is available
    """
    try:
        import _version
        commit = _version.BUILD_COMMIT
        date = _version.BUILD_DATE
        version = getattr(_version, 'BUILD_VERSION', 'dev')
        return (commit, date, version)
    except ImportError:
        pass

    try:
        import subprocess
        commit = subprocess.check_output(
            ['git', 'log', '-1', '--format=%h'],
            stderr=subprocess.DEVNULL, text=True
        ).strip()
        date = subprocess.check_output(
            ['git', 'log', '-1', '--format=%cd', '--date=format:%d %b %Y'],
            stderr=subprocess.DEVNULL, text=True
        ).strip()
        try:
            version = subprocess.check_output(
                ['git', 'describe', '--tags', '--abbrev=0'],
                stderr=subprocess.DEVNULL, text=True
            ).strip()
        except Exception:
            version = 'dev'
        return (commit, date, version)
    except Exception:
        pass

    return ('dev', 'local build', 'dev')
```

- [ ] **Step 4: Cache build info on `self` in `__init__`; update all call sites**

**In `BulkPDFGenerator.__init__`** — find the line that sets the window title (around line 639) and add a cached attribute just before it:

```python
# Before:
self.root.title("Bulk PDF Generator v2.5")

# After:
self._build_info = _get_build_info()   # (commit, date, version) — cached once
_commit, _date, _version_tag = self._build_info
self.root.title(f"Bulk PDF Generator {_version_tag}")
```

**In `setup_tab_about()`** — replace the `_get_build_info()` call with the cached value (around line 1089):

```python
# Before:
_commit, _date = _get_build_info()
version_str = f"v2.5  ·  {_commit}  ·  {_date}"

# After:
_commit, _date, _version_tag = self._build_info
version_str = f"{_version_tag}  ·  {_commit}  ·  {_date}"
```

**In the Excel export method** (around line 1782) — same replacement:

```python
# Before:
_commit, _date = _get_build_info()
# ... later ...
(f'Version: v2.5  ·  {_commit}  ·  {_date}', 'muted'),

# After:
_commit, _date, _version_tag = self._build_info
# ... later ...
(f'Version: {_version_tag}  ·  {_commit}  ·  {_date}', 'muted'),
```

- [ ] **Step 5: Run all tests**

```bash
python -m pytest tests/ -v
```

Expected: All tests PASS

- [ ] **Step 6: Commit**

```bash
git add pdf_generator.py tests/test_version_display.py
git commit -m "feat: replace hardcoded v2.5 with dynamic BUILD_VERSION from _version.py"
```

---

## Chunk 3: Update-check logic and About tab button

### Task 3: Add `check_for_update()` pure function

**Files:**
- Modify: `pdf_generator.py` (add module-level function after `_get_build_info`, around line 72)
- Create: `tests/test_update_check.py`

**Context:** `check_for_update()` is a standalone function (no GUI dependencies) that queries `https://api.github.com/repos/mrdavearms/bulk-pdf-extractor-and-generator/releases/latest`. It returns a dict so callers don't need to parse raw API responses. It uses only stdlib (`urllib.request`, `json`) — no new dependencies. `json` is already imported at the top of `pdf_generator.py`. `urllib.request` is imported locally inside the function.

**Version comparison:** uses tuple-of-ints, e.g. `'v2.10'` → `(2, 10)`, `'v2.9'` → `(2, 9)`, so `v2.10 > v2.9` correctly. Special case: if `current_version` is `'dev'` (or does not start with `'v'`), the function skips the comparison and returns `'up_to_date'` — running a dev/source build should never trigger the update prompt.

- [ ] **Step 1: Write the failing tests**

Create `tests/test_update_check.py`:

```python
"""Tests for check_for_update() GitHub Releases API function."""
import sys
import json
import unittest
from unittest.mock import patch, MagicMock
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

import pdf_generator


def _mock_response(tag_name, html_url='https://github.com/mrdavearms/bulk-pdf-extractor-and-generator/releases/tag/v2.6'):
    """Build a mock urllib response context manager."""
    payload = json.dumps({'tag_name': tag_name, 'html_url': html_url}).encode()
    mock = MagicMock()
    mock.__enter__ = lambda s: s
    mock.__exit__ = MagicMock(return_value=False)
    mock.read.return_value = payload
    return mock


class TestCheckForUpdate(unittest.TestCase):

    def test_update_available_when_remote_is_newer(self):
        with patch('urllib.request.urlopen', return_value=_mock_response('v2.6')):
            result = pdf_generator.check_for_update('v2.5')
        self.assertEqual(result['status'], 'update_available')
        self.assertEqual(result['latest'], 'v2.6')
        self.assertIn('html_url', result)

    def test_up_to_date_when_versions_match(self):
        with patch('urllib.request.urlopen', return_value=_mock_response('v2.6')):
            result = pdf_generator.check_for_update('v2.6')
        self.assertEqual(result['status'], 'up_to_date')
        self.assertEqual(result['latest'], 'v2.6')

    def test_up_to_date_when_local_is_newer(self):
        with patch('urllib.request.urlopen', return_value=_mock_response('v2.5')):
            result = pdf_generator.check_for_update('v2.6')
        self.assertEqual(result['status'], 'up_to_date')

    def test_error_on_network_failure(self):
        with patch('urllib.request.urlopen', side_effect=Exception('timeout')):
            result = pdf_generator.check_for_update('v2.5')
        self.assertEqual(result['status'], 'error')
        self.assertIn('message', result)

    def test_error_on_malformed_json(self):
        mock = MagicMock()
        mock.__enter__ = lambda s: s
        mock.__exit__ = MagicMock(return_value=False)
        mock.read.return_value = b'not json'
        with patch('urllib.request.urlopen', return_value=mock):
            result = pdf_generator.check_for_update('v2.5')
        self.assertEqual(result['status'], 'error')

    def test_dev_version_returns_up_to_date(self):
        """'dev' current version must never trigger the update prompt."""
        with patch('urllib.request.urlopen', return_value=_mock_response('v2.6')):
            result = pdf_generator.check_for_update('dev')
        self.assertEqual(result['status'], 'up_to_date')

    def test_multi_segment_version_comparison(self):
        """v2.10 is correctly treated as newer than v2.9 (not string comparison)."""
        with patch('urllib.request.urlopen', return_value=_mock_response('v2.10')):
            result = pdf_generator.check_for_update('v2.9')
        self.assertEqual(result['status'], 'update_available')


if __name__ == '__main__':
    unittest.main()
```

- [ ] **Step 2: Run tests to confirm they fail**

```bash
python -m pytest tests/test_update_check.py -v
```

Expected: FAIL — `AttributeError: module 'pdf_generator' has no attribute 'check_for_update'`

- [ ] **Step 3: Implement `check_for_update()` in `pdf_generator.py`**

Add this function after `_get_build_info()` and before the `from models import ...` block (around line 72):

```python
def check_for_update(current_version: str) -> dict:
    """Query GitHub Releases API and compare to current_version.

    Args:
        current_version: Version string like 'v2.6'. Pass 'dev' to skip check.

    Returns:
        dict with keys:
          'status'   — 'update_available' | 'up_to_date' | 'error'
          'latest'   — tag string from GitHub (present on non-error)
          'html_url' — release page URL (present on non-error)
          'message'  — human-readable error text (present on 'error' only)
    """
    import urllib.request

    RELEASES_API = (
        'https://api.github.com/repos/'
        'mrdavearms/bulk-pdf-extractor-and-generator/releases/latest'
    )

    def _parse_version(tag: str):
        """Convert 'v2.6' -> (2, 6) for numeric comparison."""
        try:
            return tuple(int(x) for x in tag.lstrip('v').split('.'))
        except ValueError:
            return (0,)

    # Don't prompt dev/source-run users — they have no installed version to update
    if not current_version.startswith('v'):
        # Will be filled with latest below after the API call, but return early here
        # We still need to return the expected shape; do a best-effort call or skip
        return {'status': 'up_to_date', 'latest': current_version, 'html_url': ''}

    try:
        req = urllib.request.Request(
            RELEASES_API,
            headers={'User-Agent': 'BulkPDFGenerator-UpdateCheck/1.0'}
        )
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = json.loads(resp.read())

        latest_tag = data.get('tag_name', '')
        html_url = data.get('html_url', '')
        is_newer = _parse_version(latest_tag) > _parse_version(current_version)

        return {
            'status': 'update_available' if is_newer else 'up_to_date',
            'latest': latest_tag,
            'html_url': html_url,
        }

    except Exception as exc:
        return {
            'status': 'error',
            'message': str(exc),
        }
```

- [ ] **Step 4: Run all tests**

```bash
python -m pytest tests/ -v
```

Expected: All tests PASS

- [ ] **Step 5: Commit**

```bash
git add pdf_generator.py tests/test_update_check.py
git commit -m "feat: add check_for_update() GitHub Releases API function"
```

---

### Task 4: Add "Check for Updates" button to About tab

**Files:**
- Modify: `pdf_generator.py:1089-1093` (About tab version section, inside `setup_tab_about`)
- Modify: `pdf_generator.py` (add two new methods to `BulkPDFGenerator` class — at class body level, **not** inside `setup_tab_about`)

**Context:**
- The app class is `BulkPDFGenerator` (line 634 of `pdf_generator.py`).
- `webbrowser` is currently imported as a **local import** inside `setup_tab_about()` — it will not be in scope in the new methods. Add `import webbrowser` at module level (top of file, near the other standard library imports around line 15–29).
- Button placement: below the version string in Tab 4's card widget.
- Threading: button disables itself on click, background thread runs `check_for_update`, `root.after(0, ...)` dispatches result back to UI thread — matching the existing pattern in `generate_pdfs()`.
- Add the two new methods as siblings of `update_status()` (i.e. as class methods of `BulkPDFGenerator`, defined at the same indentation level as other methods, **not** nested inside `setup_tab_about`).

- [ ] **Step 1: Add `import webbrowser` at module level**

Find the existing `import webbrowser` inside `setup_tab_about()` and remove it. Add `import webbrowser` to the module-level imports block near the top of the file (around line 15–29, alongside the other stdlib imports).

- [ ] **Step 2: Add `_run_update_check()` and `_show_update_result()` to `BulkPDFGenerator`**

Add these two methods to the `BulkPDFGenerator` class, **at class body level**, just before `def update_status(self, message, level='info'):` (around line 1095):

```python
def _run_update_check(self, button):
    """Start a background update check. Disables the button while running."""
    button.config(state='disabled', text='Checking…')

    def _worker():
        _commit, _date, current_version = self._build_info
        result = check_for_update(current_version)
        self.root.after(0, lambda: self._show_update_result(result, button))

    threading.Thread(target=_worker, daemon=True).start()

def _show_update_result(self, result, button):
    """Display update-check result. Re-enables the button when done."""
    button.config(state='normal', text='Check for Updates')

    status = result.get('status')

    if status == 'update_available':
        latest = result['latest']
        url = result['html_url']
        go = messagebox.askyesno(
            'Update Available',
            f'Version {latest} is available.\n\nOpen the Releases page to download?',
            icon='info'
        )
        if go:
            webbrowser.open(url)

    elif status == 'up_to_date':
        messagebox.showinfo('Up to Date', "You're running the latest version.")

    else:
        messagebox.showwarning(
            'Update Check Failed',
            f"Could not check for updates.\n\n{result.get('message', 'Unknown error')}"
        )
```

- [ ] **Step 3: Update the version section in `setup_tab_about()`**

Replace the existing version label block (around lines 1089–1093):

```python
# Before:
_commit, _date = _get_build_info()
version_str = f"v2.5  ·  {_commit}  ·  {_date}"
tk.Label(card, text=version_str, font=(ff, 10),
         fg=C['text_tertiary'], bg=C['bg_surface']).pack()

# After:
_commit, _date, _version_tag = self._build_info
version_str = f"{_version_tag}  ·  {_commit}  ·  {_date}"
tk.Label(card, text=version_str, font=(ff, 10),
         fg=C['text_tertiary'], bg=C['bg_surface']).pack(pady=(0, 8))

update_btn = ttk.Button(card, text='Check for Updates', bootstyle='outline-secondary',
                        width=20)
update_btn.config(command=lambda: self._run_update_check(update_btn))
update_btn.pack()
```

- [ ] **Step 4: Run all tests**

```bash
python -m pytest tests/ -v
```

Expected: All tests PASS

- [ ] **Step 5: Manual smoke test**

```bash
python pdf_generator.py
```

1. Window title bar should show the tag (e.g. `Bulk PDF Generator v2.6`), not `v2.5`.
2. Navigate to Tab 4 (About). Version string should show tag from `_version.py` (or `dev`), not `v2.5`.
3. Click "Check for Updates" — button greys out with "Checking…", then shows a result dialog.
4. If an update is available, clicking "Yes" should open the GitHub Releases page in the browser.

- [ ] **Step 6: Commit**

```bash
git add pdf_generator.py
git commit -m "feat: add Check for Updates button to About tab"
```

---

## Final Step: Push to test branch

```bash
git push origin test
```

Confirm the CI build succeeds with the new `_generate_version.py` (the Windows and macOS builds both call `python _generate_version.py` before PyInstaller — the new tag-reading step will run automatically).
