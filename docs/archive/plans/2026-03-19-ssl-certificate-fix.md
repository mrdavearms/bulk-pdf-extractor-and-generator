# SSL Certificate Verification Fix — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Fix the `SSL: CERTIFICATE_VERIFY_FAILED` error that occurs on macOS when the app checks for updates, without breaking Windows.

**Architecture:** Add `certifi` as a dependency so the update checker can build an SSL context with a known-good CA bundle. The `ssl.create_default_context()` call will use `certifi.where()` as the CA file, which works identically on both macOS and Windows. Both PyInstaller specs need `certifi` data files bundled.

**Tech Stack:** Python `ssl`, `certifi`, PyInstaller

---

## Background

On macOS, Python does not use the system keychain for SSL certificate verification. PyInstaller-bundled apps cannot rely on the OS certificate store being accessible. The current code at `pdf_generator.py:121` calls `urllib.request.urlopen(req, timeout=10)` with no explicit SSL context, which uses the default — and on macOS bundles, the default context has no CA certificates loaded.

The fix is to:
1. Add `certifi` to dependencies (provides Mozilla's CA bundle as a Python package)
2. Build an `ssl.SSLContext` using `certifi.where()` as the CA file
3. Pass that context to `urlopen()`
4. Bundle `certifi`'s data files in both PyInstaller specs

This is safe on Windows too — `certifi` provides the same trusted CA bundle, and `ssl.create_default_context(cafile=...)` works cross-platform.

## File Map

| File | Action | Purpose |
|------|--------|---------|
| `pdf_generator.py` | Modify lines 98, 116-121 | Add SSL context with certifi to `check_for_update()` |
| `requirements.txt` | Modify | Add `certifi>=2024.0.0` |
| `BulkPDFGenerator_mac.spec` | Modify | Bundle certifi data files |
| `BulkPDFGenerator.spec` | Modify | Bundle certifi data files |
| `tests/test_update_check.py` | Modify | Add test for SSL context usage |

---

### Task 1: Add `certifi` dependency

**Files:**
- Modify: `requirements.txt`

- [ ] **Step 1: Add certifi to requirements.txt**

Add `certifi>=2024.0.0` to `requirements.txt`:

```
pypdf>=6.8.0
pandas>=2.0.0
openpyxl>=3.0.0
PyMuPDF>=1.23.0
Pillow>=10.0.0
ttkbootstrap>=1.10.1
certifi>=2024.0.0
```

- [ ] **Step 2: Install certifi in the venv**

Run: `venv/bin/pip install certifi`

- [ ] **Step 3: Commit**

```bash
git add requirements.txt
git commit -m "deps: add certifi for SSL CA bundle in PyInstaller builds"
```

---

### Task 2: Write the failing test

**Files:**
- Modify: `tests/test_update_check.py`

- [ ] **Step 1: Write test that verifies SSL context is passed to urlopen**

Add this test to the `TestCheckForUpdate` class in `tests/test_update_check.py`:

```python
def test_urlopen_receives_ssl_context(self):
    """urlopen must be called with an ssl.SSLContext for macOS compatibility."""
    import ssl
    with patch('urllib.request.urlopen', return_value=_mock_response('v2.6')) as mock_urlopen:
        pdf_generator.check_for_update('v2.5')
    args, kwargs = mock_urlopen.call_args
    # The SSL context should be passed as the `context` kwarg
    self.assertIn('context', kwargs, 'urlopen must be called with context= kwarg')
    self.assertIsInstance(kwargs['context'], ssl.SSLContext)
```

- [ ] **Step 2: Run test to verify it fails**

Run: `venv/bin/python -m pytest tests/test_update_check.py::TestCheckForUpdate::test_urlopen_receives_ssl_context -v`

Expected: FAIL — `urlopen` is currently called without `context=`

- [ ] **Step 3: Commit the failing test**

```bash
git add tests/test_update_check.py
git commit -m "test: add failing test for SSL context in update check"
```

---

### Task 3: Fix `check_for_update()` to use an SSL context with certifi

**Files:**
- Modify: `pdf_generator.py:98` and `pdf_generator.py:116-121`

- [ ] **Step 1: Implement the SSL context fix**

In `check_for_update()`, replace the current import and urlopen call. The function currently reads:

```python
import urllib.request

# ... (RELEASES_API, _parse_version, dev-version guard — unchanged) ...

try:
    req = urllib.request.Request(
        RELEASES_API,
        headers={'User-Agent': 'BulkPDFGenerator-UpdateCheck/1.0'}
    )
    with urllib.request.urlopen(req, timeout=10) as resp:
        data = json.loads(resp.read())
```

Change it to:

```python
import ssl
import urllib.request
import certifi

# ... (RELEASES_API, _parse_version, dev-version guard — unchanged) ...

try:
    ctx = ssl.create_default_context(cafile=certifi.where())
    req = urllib.request.Request(
        RELEASES_API,
        headers={'User-Agent': 'BulkPDFGenerator-UpdateCheck/1.0'}
    )
    with urllib.request.urlopen(req, timeout=10, context=ctx) as resp:
        data = json.loads(resp.read())
```

Key changes:
1. Import `ssl` and `certifi` alongside `urllib.request` (all inside the function to keep them lazy)
2. Create `ctx` using `ssl.create_default_context(cafile=certifi.where())` — this loads Mozilla's trusted CA bundle
3. Pass `context=ctx` to `urlopen()` — this tells Python exactly which certificates to trust

- [ ] **Step 2: Run the new test to verify it passes**

Run: `venv/bin/python -m pytest tests/test_update_check.py::TestCheckForUpdate::test_urlopen_receives_ssl_context -v`

Expected: PASS

- [ ] **Step 3: Run the full test suite to check for regressions**

Run: `venv/bin/python -m pytest tests/ -v`

Expected: All tests PASS

- [ ] **Step 4: Commit**

```bash
git add pdf_generator.py
git commit -m "fix: use certifi SSL context in update checker for macOS compatibility"
```

---

### Task 4: Bundle certifi data files in PyInstaller specs

**Files:**
- Modify: `BulkPDFGenerator_mac.spec`
- Modify: `BulkPDFGenerator.spec`

PyInstaller does not automatically include `certifi`'s CA bundle (`cacert.pem`). Without this step, the bundled app would import `certifi` but `certifi.where()` would point to a non-existent file.

- [ ] **Step 1: Add certifi data collection to macOS spec**

In `BulkPDFGenerator_mac.spec`, after the pandas data collection line (`pandas_datas = collect_data_files('pandas')`), add:

```python
# ── certifi (SSL CA bundle) ───────────────────────────────────────────────
certifi_datas = collect_data_files('certifi')
```

Then add `certifi_datas` to the `datas` list in `Analysis(...)` and add `'certifi'` to `hiddenimports`:

In the datas list, append `+ certifi_datas` after `+ ttkbs_datas`.

In the hiddenimports list, add `'certifi'` after `'_version'`.

- [ ] **Step 2: Add certifi data collection to Windows spec**

Apply the identical changes to `BulkPDFGenerator.spec`:

After `pandas_datas = collect_data_files('pandas')`, add:

```python
# ── certifi (SSL CA bundle) ───────────────────────────────────────────────
certifi_datas = collect_data_files('certifi')
```

Append `+ certifi_datas` to the `datas` list in `Analysis(...)`.

Add `'certifi'` to `hiddenimports`.

- [ ] **Step 3: Commit**

```bash
git add BulkPDFGenerator_mac.spec BulkPDFGenerator.spec
git commit -m "build: bundle certifi CA data in both PyInstaller specs"
```

---

## Verification

After all tasks are complete:

1. `venv/bin/python -m pytest tests/ -v` — all tests pass
2. Manual smoke test (run from source): `venv/bin/python pdf_generator.py`, go to About tab, click "Check for Updates" — should succeed without SSL error
3. Future: next GitHub Actions build will produce `.exe` and `.app` with certifi bundled

## Risk Assessment

| Risk | Likelihood | Impact | Mitigation |
|------|-----------|--------|------------|
| certifi adds significant binary size | Low | Low | certifi is ~300KB (just a PEM file) |
| Windows regression | Very Low | Medium | Same `ssl.create_default_context(cafile=...)` API, tested cross-platform |
| School network proxy blocks GitHub API | Unchanged | Low | Already fails gracefully with error dialog — this fix only addresses certificate trust, not network reachability |
