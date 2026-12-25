"""Build information and the update check for Bulk PDF Generator.

Moved unchanged from pdf_generator.py, which still re-exports every name.
The update check is the app's only network call and sends nothing about the
teacher or their students.
"""

import sys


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


def _ssl_contexts():
    """Yield SSL contexts to try, best-first for this platform.

    Certificate trust is the most common reason an update check fails on a
    school machine, and the two platforms fail in opposite directions:

    * Windows — school networks inspect HTTPS traffic through a proxy that
      presents its own certificate. That proxy's root certificate is installed
      in the Windows certificate store, but is NOT in the bundled certifi file,
      so pinning to certifi makes the check fail permanently on exactly the
      machines the app is built for. The system store is tried first.
    * macOS — a PyInstaller app has no OpenSSL certificate path to read, so the
      system default finds nothing and certifi is the only bundle that works.

    Yielding both, in the right order, means a machine that fails one way still
    succeeds the other. The caller only retries on certificate errors.
    """
    import ssl
    import certifi

    def _system():
        return ssl.create_default_context()

    def _bundled():
        return ssl.create_default_context(cafile=certifi.where())

    order = (_system, _bundled) if sys.platform == 'win32' else (_bundled, _system)
    for make_context in order:
        try:
            yield make_context()
        except Exception:
            continue  # unusable context — try the other source


def check_for_update(current_version: str) -> dict:
    """Ask GitHub for the latest release tag and compare to current_version.

    Two ways of asking, both on github.com and never api.github.com. The API
    allows only 60 unauthenticated requests per hour PER IP ADDRESS, and a
    whole school shares one public IP, so on a busy morning most staff would
    be refused and would silently never learn an update exists. Some school
    web filters also block api.github.com while allowing github.com.

    1. Fetch the tiny ``latest.json`` manifest attached to every release
       (``…/releases/latest/download/latest.json``, about 100 bytes). GitHub
       counts that fetch as a download of the manifest file, which is the only
       way the number of installed copies checking for updates can be measured
       (the repo-stats dashboard reads it). electron-updater and Tauri use the
       same mechanism. Nothing about the machine or the user is sent beyond
       what any web request carries.
    2. If the latest release has no manifest, fall back to a HEAD request to
       ``…/releases/latest`` and read the tag page the 302 resolves to. HEAD
       means no page body is transferred.

    Args:
        current_version: Version string like 'v2.6'. Pass 'dev' to skip check.

    Returns:
        dict with keys:
          'status'   — 'update_available' | 'up_to_date' | 'error'
          'latest'   — tag string from GitHub (present on non-error)
          'html_url' — release page URL (present on non-error)
          'message'  — human-readable error text (present on 'error' only)
    """
    import json
    import ssl
    import urllib.error
    import urllib.request

    REPO_URL = 'https://github.com/mrdavearms/bulk-pdf-extractor-and-generator'
    MANIFEST_URL = REPO_URL + '/releases/latest/download/latest.json'
    RELEASES_LATEST = REPO_URL + '/releases/latest'
    HEADERS = {'User-Agent': 'BulkPDFGenerator-UpdateCheck/1.0'}

    def _parse_version(tag: str):
        """Convert 'v2.6' -> (2, 6) for numeric comparison."""
        try:
            return tuple(int(x) for x in tag.lstrip('v').split('.'))
        except ValueError:
            return (0,)

    def _from_manifest(ctx):
        """(tag, html_url) from latest.json, or None if GitHub serves none."""
        req = urllib.request.Request(MANIFEST_URL, headers=HEADERS)
        try:
            with urllib.request.urlopen(req, timeout=10, context=ctx) as resp:
                data = json.loads(resp.read(4096).decode('utf-8'))
        except urllib.error.HTTPError:
            return None  # 404: latest release carries no manifest — use the redirect
        except ValueError:
            return None  # unreadable manifest — use the redirect
        if not isinstance(data, dict):
            return None
        tag = str(data.get('version', ''))
        if not tag.startswith('v'):
            return None
        return tag, str(data.get('html_url') or f'{REPO_URL}/releases/tag/{tag}')

    def _from_redirect(ctx):
        """(tag, html_url) from the …/releases/latest 302 redirect."""
        req = urllib.request.Request(RELEASES_LATEST, headers=HEADERS, method='HEAD')
        # urlopen follows the 302, so resp.url is the resolved release page
        # (…/releases/tag/v2.15). HEAD means the body is never transferred.
        with urllib.request.urlopen(req, timeout=10, context=ctx) as resp:
            html_url = resp.url
        tag = html_url.rstrip('/').rsplit('/', 1)[-1]
        if not tag.startswith('v'):
            # No releases published yet — GitHub serves the releases index
            # instead of redirecting to a tag.
            raise ValueError(f'no release tag in {html_url}')
        return tag, html_url

    # Don't prompt dev/source-run users — they have no installed version to update
    if not current_version.startswith('v'):
        return {'status': 'up_to_date', 'latest': current_version, 'html_url': ''}

    last_error = 'update check did not run'

    for ctx in _ssl_contexts():
        try:
            latest_tag, html_url = _from_manifest(ctx) or _from_redirect(ctx)
            # The Download button hands this to webbrowser.open, which on
            # Windows can launch file: or UNC paths. Only ever open this repo.
            if not html_url.startswith(REPO_URL + '/'):
                html_url = RELEASES_LATEST

            is_newer = _parse_version(latest_tag) > _parse_version(current_version)
            return {
                'status': 'update_available' if is_newer else 'up_to_date',
                'latest': latest_tag,
                'html_url': html_url,
            }

        except urllib.error.URLError as exc:
            reason = getattr(exc, 'reason', None)
            last_error = str(reason or exc)
            if not isinstance(reason, ssl.SSLError):
                break  # offline, blocked or timed out — another CA won't help
        except Exception as exc:
            last_error = str(exc)
            break

    return {'status': 'error', 'message': last_error}


def _should_check_for_update(last_check_iso: str, today_iso: str) -> bool:
    """Return True if an automatic update check is due today.

    Checks at most once per calendar day. An empty value (never checked) or a
    malformed stored value is treated as due, rather than silently disabling
    checks forever. ``today_iso`` is the caller's current date as YYYY-MM-DD.
    """
    return (last_check_iso or "").strip() != today_iso
