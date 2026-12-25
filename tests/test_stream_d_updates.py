"""Stream D1 and D2: the update link is built here, and the check can be switched off.

D1. The Download button hands the result's link to ``webbrowser.open``. That
link must never be text taken from the downloaded manifest: the tag is checked
against a strict pattern and the link is built from it. Anything else opens
``/releases/latest`` on this repository.

D2. ``update_check_enabled = False`` stops the automatic daily check. The
manual "Check for updates" button is separate and keeps working.

The network is mocked throughout.
"""
import json
import urllib.error
from unittest.mock import MagicMock, patch

import pytest

import updates
from models import AppSettings
from updates import _should_check_for_update, check_for_update

REPO = 'https://github.com/mrdavearms/bulk-pdf-extractor-and-generator'
LATEST = f'{REPO}/releases/latest'


def _manifest(payload):
    """A fetched latest.json holding ``payload`` (a dict, or raw bytes)."""
    response = MagicMock()
    response.__enter__ = lambda s: s
    response.__exit__ = MagicMock(return_value=False)
    response.url = f'{REPO}/releases/download/v9.9/latest.json'
    body = payload if isinstance(payload, bytes) else json.dumps(payload).encode('utf-8')
    response.read = MagicMock(return_value=body)
    return response


def _redirect(url):
    """The HEAD fallback: urllib reports the page the 302 resolved to."""
    response = MagicMock()
    response.__enter__ = lambda s: s
    response.__exit__ = MagicMock(return_value=False)
    response.url = url
    return response


def _check(payload, current='v2.0'):
    with patch('urllib.request.urlopen', return_value=_manifest(payload)) as urlopen:
        result = check_for_update(current)
    return result, urlopen


FORGED_LINKS = {
    'another host': 'https://evil.example/mrdavearms/bulk-pdf-extractor-and-generator/releases/tag/v9.9',
    'a look-alike host': 'https://github.com.evil.example/mrdavearms/bulk-pdf-extractor-and-generator/releases/tag/v9.9',
    'this repo then dot-dot out of it': f'{REPO}/../../other/repo/releases',
    'dot-dot to another tag page': f'{REPO}/../../other/repo/releases/tag/v9.9',
    'encoded dot-dot': f'{REPO}/%2e%2e/%2e%2e/other/repo/releases/tag/v9.9',
    'a direct download': f'{REPO}/releases/download/v9.9/BulkPDFGenerator.exe',
    'another tag on this repo': f'{REPO}/releases/tag/v1.0',
    'the tag page with a query': f'{REPO}/releases/tag/v9.9?next=https://evil.example',
    'the tag page with a fragment': f'{REPO}/releases/tag/v9.9#/../../../evil',
    'user info before the host': 'https://github.com@evil.example/releases/tag/v9.9',
    'a file link': 'file:///C:/Windows/System32/calc.exe',
    'a network share': r'\\server\share\update.exe',
    'another repo on github': 'https://github.com/someone-else/bulk-pdf-extractor-and-generator/releases/tag/v9.9',
    'not text': {'href': f'{REPO}/releases/tag/v9.9'},
}


class TestTheManifestLinkIsNeverUsed:

    @pytest.mark.parametrize('case', sorted(FORGED_LINKS))
    def test_a_forged_link_opens_only_this_repos_latest_page(self, case):
        result, _ = _check({'version': 'v9.9', 'html_url': FORGED_LINKS[case]})
        assert result['status'] == 'update_available'
        assert result['latest'] == 'v9.9'
        assert result['html_url'] == LATEST, case

    def test_a_manifest_with_no_link_gets_the_tag_page(self):
        result, _ = _check({'version': 'v9.9'})
        assert result['html_url'] == f'{REPO}/releases/tag/v9.9'

    def test_the_genuine_link_gives_the_tag_page(self):
        result, _ = _check({'version': 'v9.9', 'html_url': f'{REPO}/releases/tag/v9.9'})
        assert result['html_url'] == f'{REPO}/releases/tag/v9.9'

    def test_the_link_is_always_one_of_two_shapes(self):
        """Whatever the manifest holds, the result is the tag page for a
        checked tag or /releases/latest: both built here."""
        for link in list(FORGED_LINKS.values()) + [None, '', f'{REPO}/releases/tag/v9.9']:
            for version in ('v9.9', 'v10', 'v2.19.1', 'v3.0-beta.1'):
                result, _ = _check({'version': version, 'html_url': link})
                assert result['html_url'] in (LATEST, f'{REPO}/releases/tag/{version}'), (link, version)


NOT_VERSION_TAGS = [
    'v9.9/../../../../evil/repo',
    'v9.9/../../download/v9.9/BulkPDFGenerator.exe',
    'v9.9?x=1',
    'v9.9#frag',
    'v9.9 ',
    'v9.9\n',
    'v',
    'vicious',
    'v9..9',
    'v9.9.',
    'v1.2.3.4.5',
    'v9.9-',
    'v9.9-beta/../x',
    'v9.9%2F..',
    'V9.9',
    'v٩.٩',                      # digits, but not ASCII ones
    'v' + '9' * 200,
]


class TestTheTagIsChecked:

    @pytest.mark.parametrize('tag', NOT_VERSION_TAGS)
    def test_a_tag_that_is_not_a_version_is_never_reported_or_linked(self, tag):
        """The manifest is treated as unusable and the redirect is asked instead."""
        with patch('urllib.request.urlopen', side_effect=[
                _manifest({'version': tag, 'html_url': f'{REPO}/releases/tag/{tag}'}),
                _redirect(f'{REPO}/releases/tag/v2.7')]) as urlopen:
            result = check_for_update('v2.0')
        assert urlopen.call_count == 2
        assert result['status'] == 'update_available'
        assert result['latest'] == 'v2.7'
        assert result['html_url'] == f'{REPO}/releases/tag/v2.7'

    @pytest.mark.parametrize('tag', NOT_VERSION_TAGS)
    def test_and_when_the_redirect_is_no_better_the_check_fails_closed(self, tag):
        with patch('urllib.request.urlopen', side_effect=[
                _manifest({'version': tag}), _redirect(f'{REPO}/releases/tag/{tag}')]):
            result = check_for_update('v2.0')
        assert result['status'] == 'error'
        assert 'html_url' not in result and 'latest' not in result

    @pytest.mark.parametrize('version', [9.9, 99, None, ['v9.9'], {'tag': 'v9.9'}, True])
    def test_a_version_that_is_not_text_is_unusable(self, version):
        with patch('urllib.request.urlopen', side_effect=[
                _manifest({'version': version}), _redirect(f'{REPO}/releases/tag/v2.7')]):
            result = check_for_update('v2.0')
        assert result['latest'] == 'v2.7'

    @pytest.mark.parametrize('tag', ['v2', 'v2.6', 'v2.19.1', 'v2.19.1.4', 'v3.0-beta.1', 'v10.0-rc1'])
    def test_real_version_tags_are_accepted(self, tag):
        assert updates.is_release_tag(tag)
        assert updates.release_link(tag) == f'{REPO}/releases/tag/{tag}'
        result, urlopen = _check({'version': tag})
        assert urlopen.call_count == 1
        assert result['latest'] == tag
        assert result['html_url'] == f'{REPO}/releases/tag/{tag}'

    def test_release_link_falls_back_to_latest(self):
        for tag in NOT_VERSION_TAGS + [None, 5, '']:
            assert not updates.is_release_tag(tag)
            assert updates.release_link(tag) == LATEST

    def test_the_redirect_link_is_rebuilt_too(self):
        """A redirect that lands on another site still gives a link to this repo."""
        for landed in ('https://evil.example/releases/tag/v2.7',
                       'https://github.com/someone-else/fork/releases/tag/v2.7',
                       f'{REPO}/releases/tag/v2.7/'):
            with patch('urllib.request.urlopen', side_effect=[
                    urllib.error.HTTPError(LATEST, 404, 'Not Found', {}, None), _redirect(landed)]):
                result = check_for_update('v2.0')
            assert result['latest'] == 'v2.7'
            assert result['html_url'] in (LATEST, f'{REPO}/releases/tag/v2.7'), landed
            assert result['html_url'].startswith(REPO + '/releases/')


class TestWhatMustNotChange:

    def test_host_file_name_and_read_cap(self):
        result, urlopen = _check({'version': 'v9.9'})
        request = urlopen.call_args[0][0]
        assert request.full_url == f'{REPO}/releases/latest/download/latest.json'
        assert request.get_method() == 'GET'
        assert 'api.github.com' not in request.full_url
        urlopen.return_value.read.assert_called_once_with(4096)

    def test_the_version_key_is_still_the_one_read(self):
        result, _ = _check({'version': 'v9.9', 'tag_name': 'v1.0', 'tag': 'v1.0'})
        assert result['latest'] == 'v9.9'

    def test_the_head_fallback_is_unchanged(self):
        with patch('urllib.request.urlopen', side_effect=[
                urllib.error.HTTPError(LATEST, 404, 'Not Found', {}, None),
                _redirect(f'{REPO}/releases/tag/v2.7')]) as urlopen:
            result = check_for_update('v2.0')
        request = urlopen.call_args_list[1][0][0]
        assert request.full_url == LATEST and request.get_method() == 'HEAD'
        assert result == {'status': 'update_available', 'latest': 'v2.7',
                          'html_url': f'{REPO}/releases/tag/v2.7'}

    def test_pdf_generator_still_re_exports_the_same_functions(self):
        import pdf_generator
        assert pdf_generator.check_for_update is updates.check_for_update
        assert pdf_generator._should_check_for_update is updates._should_check_for_update
        assert pdf_generator._ssl_contexts is updates._ssl_contexts


# ── D2: the off switch ───────────────────────────────────────────────────────

class TestTheOffSwitch:

    def test_off_means_the_automatic_check_is_never_due(self):
        assert _should_check_for_update('', '2026-12-25', False) is False
        assert _should_check_for_update('2026-12-24', '2026-12-25', False) is False
        assert _should_check_for_update('garbage', '2026-12-25', enabled=False) is False

    def test_on_keeps_the_daily_rule(self):
        assert _should_check_for_update('', '2026-12-25', True) is True
        assert _should_check_for_update('2026-12-24', '2026-12-25', True) is True
        assert _should_check_for_update('2026-12-25', '2026-12-25', True) is False

    def test_the_two_argument_call_still_means_on(self):
        assert _should_check_for_update('', '2026-12-25') is True
        assert _should_check_for_update('2026-12-25', '2026-12-25') is False

    def test_only_a_real_false_switches_it_off(self):
        """A damaged value must not silently stop a school hearing about fixes."""
        for odd in (None, 0, '', 'false', []):
            assert _should_check_for_update('', '2026-12-25', odd) is True

    def test_it_reads_the_setting_as_the_app_will_pass_it(self):
        settings = AppSettings(templates_directory='/invented', update_check_enabled=False)
        assert _should_check_for_update(
            settings.last_update_check, '2026-12-25', settings.update_check_enabled) is False
        settings.update_check_enabled = True
        assert _should_check_for_update(
            settings.last_update_check, '2026-12-25', settings.update_check_enabled) is True

    def test_the_manual_check_does_not_look_at_the_switch(self):
        """check_for_update is what the button calls; it takes no settings."""
        result, urlopen = _check({'version': 'v9.9'})
        assert urlopen.call_count == 1
        assert result['status'] == 'update_available'
        import inspect
        assert list(inspect.signature(check_for_update).parameters) == ['current_version']
