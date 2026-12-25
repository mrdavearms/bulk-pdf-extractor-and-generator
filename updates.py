"""Build information and the update check for Bulk PDF Generator.

Moved from pdf_generator.py, which still re-exports every name.
The update check is the app's only network call and sends nothing about the
teacher or their students.
"""

import re
import sys

REPO_URL = 'https://github.com/mrdavearms/bulk-pdf-extractor-and-generator'
RELEASES_LATEST = REPO_URL + '/releases/latest'

# What a release tag of this app looks like: v2, v2.19, v2.19.1, v3.0-beta.1.
# The tag becomes part of a link handed to the web browser, so nothing that
# could change where that link goes (a slash, "..", "?", "#", "%", a space)
# may be in it.
_RELEASE_TAG = re.compile(r'v[0-9]+(\.[0-9]+){0,3}(-[A-Za-z0-9.]+)?')


def is_release_tag(tag) -> bool:
    """True if ``tag`` is text shaped like one of this app's release tags."""
    return isinstance(tag, str) and len(tag) <= 40 and _RELEASE_TAG.fullmatch(tag) is not None


def release_link(tag) -> str:
    """The release page for ``tag`` on this repository, built here.

    For anything that is not a release tag, the repository's "latest release"
    page. No other link is ever returned.
    """
    if is_release_tag(tag):
        return f'{REPO_URL}/releases/tag/{tag}'
    return RELEASES_LATEST


def _link_for(tag, claimed=None) -> str:
    """The link to show for ``tag``, given the link the server ``claimed``.

    The claimed link is never passed on. It is only compared: when it is not
    exactly the page this function would build, something about the answer is
    off, and the safest page to open is the repository's latest release.
    """
    built = release_link(tag)
    if claimed in (None, '') or claimed == built:
        return built
    return RELEASES_LATEST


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
          'latest'   — tag string from GitHub (present on non-error); always
                       shaped like a release tag (see is_release_tag)
          'html_url' — release page URL (present on non-error). Built here
                       from the checked tag, or the repository's
                       /releases/latest page; never text from the download.
          'message'  — human-readable error text (present on 'error' only)
    """
    import json
    import ssl
    import urllib.error
    import urllib.request

    MANIFEST_URL = REPO_URL + '/releases/latest/download/latest.json'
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
        tag = data.get('version')
        if not is_release_tag(tag):
            return None  # not a version this app could have released — use the redirect
        # The manifest's own link is compared, never used: see _link_for.
        return tag, _link_for(tag, data.get('html_url'))

    def _from_redirect(ctx):
        """(tag, html_url) from the …/releases/latest 302 redirect."""
        req = urllib.request.Request(RELEASES_LATEST, headers=HEADERS, method='HEAD')
        # urlopen follows the 302, so resp.url is the resolved release page
        # (…/releases/tag/v2.15). HEAD means the body is never transferred.
        with urllib.request.urlopen(req, timeout=10, context=ctx) as resp:
            landed_on = str(resp.url)
        tag = landed_on.rstrip('/').rsplit('/', 1)[-1]
        if not is_release_tag(tag):
            # No releases published yet — GitHub serves the releases index
            # instead of redirecting to a tag.
            raise ValueError('no release tag in the page GitHub redirected to')
        return tag, _link_for(tag, landed_on.rstrip('/'))

    # Don't prompt dev/source-run users — they have no installed version to update
    if not current_version.startswith('v'):
        return {'status': 'up_to_date', 'latest': current_version, 'html_url': ''}

    last_error = 'update check did not run'

    for ctx in _ssl_contexts():
        try:
            # The Download button hands html_url to webbrowser.open, which on
            # Windows can launch file: or UNC paths. Both helpers return a
            # link built by release_link/_link_for, so it is only ever this
            # repository's tag page or its latest-release page.
            latest_tag, html_url = _from_manifest(ctx) or _from_redirect(ctx)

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


def _should_check_for_update(last_check_iso: str, today_iso: str, enabled=True) -> bool:
    """Return True if an automatic update check is due today.

    Checks at most once per calendar day. An empty value (never checked) or a
    malformed stored value is treated as due, rather than silently disabling
    checks forever. ``today_iso`` is the caller's current date as YYYY-MM-DD.

    ``enabled`` is ``settings.update_check_enabled``. Only a real ``False``
    switches the automatic check off; it is then never due. The manual
    "Check for updates" button calls check_for_update directly and is not
    affected.
    """
    if enabled is False:
        return False
    return (last_check_iso or "").strip() != today_iso
