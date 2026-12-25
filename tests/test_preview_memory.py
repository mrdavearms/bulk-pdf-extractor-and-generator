"""Preview memory cap and cache location (visual_preview.py).

A page read back from the disk cache used to be added to the in-memory cache
and returned before the eviction code ran, so the cap only applied to pages
rendered afresh: 20 pages of a form already seen stayed in memory at once.
"""
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent.parent))

import fitz

import visual_preview
from visual_preview import VisualPreviewGenerator, _MAX_CACHED_PAGES, default_cache_dir

PAGES = 20


def _build_pdf(path, pages=PAGES):
    doc = fitz.open()
    for i in range(pages):
        doc.new_page().insert_text((72, 72), f'Page {i + 1}')
    doc.save(path)
    doc.close()


class TestMemoryCap(unittest.TestCase):

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.pdf = os.path.join(self._tmp.name, 'form.pdf')
        self.cache = os.path.join(self._tmp.name, 'cache')
        _build_pdf(self.pdf)

    def _load_all(self, gen):
        for page in range(1, PAGES + 1):
            gen._get_page_image(page, 72)

    def test_cap_applies_to_pages_rendered_afresh(self):
        with VisualPreviewGenerator(self.pdf, self.cache) as gen:
            self._load_all(gen)
            self.assertLessEqual(len(gen._cached_pages), _MAX_CACHED_PAGES)

    def test_cap_applies_to_pages_read_from_the_disk_cache(self):
        with VisualPreviewGenerator(self.pdf, self.cache) as gen:
            self._load_all(gen)          # fills the disk cache
        self.assertEqual(len(os.listdir(self.cache)), PAGES)

        with VisualPreviewGenerator(self.pdf, self.cache) as gen:
            # Every page must now come from disk: rendering would be a bug in the test.
            with mock.patch.object(gen.doc, 'load_page',
                                   side_effect=AssertionError('rendered, not read from disk')):
                self._load_all(gen)
            self.assertLessEqual(len(gen._cached_pages), _MAX_CACHED_PAGES)
            # The pages kept are the most recently used ones.
            self.assertEqual(list(gen._cached_pages),
                             [f'{p}_72' for p in range(PAGES - _MAX_CACHED_PAGES + 1, PAGES + 1)])

    def test_reusing_a_page_keeps_it_in_memory(self):
        with VisualPreviewGenerator(self.pdf, self.cache) as gen:
            first = gen._get_page_image(1, 72)
            for page in range(2, _MAX_CACHED_PAGES + 1):
                gen._get_page_image(page, 72)
            self.assertIs(gen._get_page_image(1, 72), first)   # touch page 1
            gen._get_page_image(_MAX_CACHED_PAGES + 1, 72)      # evicts page 2, not page 1
            self.assertIn('1_72', gen._cached_pages)
            self.assertNotIn('2_72', gen._cached_pages)


class TestDefaultCacheDir(unittest.TestCase):
    """The cache belongs in a local, non-synced folder, never under Documents."""

    def test_windows_uses_localappdata(self):
        env = {'LOCALAPPDATA': r'C:\Users\t\AppData\Local'}
        got = default_cache_dir('Windows', env, home=r'C:\Users\t')
        self.assertEqual(got, os.path.join(r'C:\Users\t\AppData\Local',
                                           'BulkPDFGenerator', 'preview_cache'))

    def test_windows_without_localappdata_stays_out_of_documents(self):
        got = default_cache_dir('Windows', {}, home=r'C:\Users\t')
        self.assertEqual(got, os.path.join(r'C:\Users\t', 'AppData', 'Local',
                                           'BulkPDFGenerator', 'preview_cache'))

    def test_macos_uses_library_caches(self):
        got = default_cache_dir('Darwin', {}, home='/Users/t')
        self.assertEqual(got.replace(os.sep, '/'), '/Users/t/Library/Caches/BulkPDFGenerator/preview_cache')

    def test_linux_uses_xdg_cache_home(self):
        got = default_cache_dir('Linux', {'XDG_CACHE_HOME': '/var/cache/t'}, home='/home/t')
        self.assertEqual(got.replace(os.sep, '/'), '/var/cache/t/BulkPDFGenerator/preview_cache')

    def test_linux_falls_back_to_dot_cache(self):
        got = default_cache_dir('Linux', {}, home='/home/t')
        self.assertEqual(got.replace(os.sep, '/'), '/home/t/.cache/BulkPDFGenerator/preview_cache')

    def test_never_under_documents_or_a_synced_folder(self):
        for system in ('Windows', 'Darwin', 'Linux'):
            got = default_cache_dir(system, {}, home=os.path.join('home', 'OneDrive - School'))
            self.assertNotIn('Documents', got)

    def test_defaults_describe_this_machine(self):
        self.assertTrue(default_cache_dir().endswith(
            os.path.join('BulkPDFGenerator', 'preview_cache')))

    def test_generator_falls_back_to_it_when_no_folder_is_given(self):
        gen = VisualPreviewGenerator('unused.pdf')
        self.assertEqual(gen.cache_dir, default_cache_dir())

    def test_helper_creates_nothing(self):
        with tempfile.TemporaryDirectory() as home:
            default_cache_dir('Linux', {}, home=home)
            self.assertEqual(os.listdir(home), [])


if __name__ == '__main__':
    unittest.main()
