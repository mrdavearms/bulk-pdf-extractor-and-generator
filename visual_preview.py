#!/usr/bin/env python3
"""
Visual Field Preview Module for Bulk PDF Generator v2.0
Handles PDF page rendering and field highlighting for visual preview.
"""

import hashlib
import os
import platform
from collections import OrderedDict
from typing import Optional
from PIL import Image
import fitz  # PyMuPDF

_MAX_CACHED_PAGES = 5  # Cap memory cache (~60 MB at 200 DPI)
_DISK_CACHE_MAX_BYTES = 200 * 1024 * 1024  # 200MB



def default_cache_dir(system: Optional[str] = None, env=None, home: Optional[str] = None) -> str:
    """Where preview images are cached: a local folder that is never synced.

    %LOCALAPPDATA% on Windows, ~/Library/Caches on macOS, $XDG_CACHE_HOME or
    ~/.cache elsewhere. Pure: it creates nothing (VisualPreviewGenerator makes
    the folder when it opens). The arguments exist for tests.
    """
    system = system or platform.system()
    env = os.environ if env is None else env
    home = home or os.path.expanduser('~')
    if system == 'Windows':
        base = env.get('LOCALAPPDATA') or os.path.join(home, 'AppData', 'Local')
    elif system == 'Darwin':
        base = os.path.join(home, 'Library', 'Caches')
    else:
        base = env.get('XDG_CACHE_HOME') or os.path.join(home, '.cache')
    return os.path.join(base, 'BulkPDFGenerator', 'preview_cache')


class VisualPreviewGenerator:
    """Generates visual previews of PDF pages with field highlighting."""

    def __init__(self, pdf_path: str, cache_dir: Optional[str] = None):
        self.pdf_path = pdf_path
        # Default to the local cache folder, never beside the PDF: that may
        # be a read-only network share or a synced folder.
        self.cache_dir = cache_dir or default_cache_dir()
        self.doc = None
        self._cached_pages = OrderedDict()  # LRU cache {cache_key: Image}

    def __enter__(self):
        """Open PDF document."""
        self.doc = fitz.open(self.pdf_path)
        # Ensure cache directory exists
        os.makedirs(self.cache_dir, exist_ok=True)
        _prune_disk_cache(self.cache_dir)
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        """Close PDF document."""
        if self.doc:
            self.doc.close()

    def _get_page_image(self, page_num: int, dpi: int) -> Image.Image:
        """
        Get or render a page as an image.

        Uses cache to avoid re-rendering.

        Args:
            page_num: 1-indexed page number
            dpi: Resolution for rendering

        Returns:
            PIL Image of the page
        """
        cache_key = f"{page_num}_{dpi}"

        # Check memory cache (LRU touch)
        if cache_key in self._cached_pages:
            self._cached_pages.move_to_end(cache_key)
            return self._cached_pages[cache_key]

        # Check disk cache. The key includes the file's size and modified time
        # as well as its path, so a revised form saved over last year's file
        # is rendered afresh instead of showing the old page.
        try:
            st = os.stat(self.pdf_path)
            pdf_identity = f"{self.pdf_path}|{st.st_size}|{st.st_mtime_ns}"
        except OSError:
            pdf_identity = self.pdf_path
        pdf_hash = hashlib.md5(pdf_identity.encode()).hexdigest()[:8]
        cache_filename = f"{pdf_hash}_page_{page_num}_dpi_{dpi}.png"
        cache_path = os.path.join(self.cache_dir, cache_filename)

        if os.path.exists(cache_path):
            try:
                img = Image.open(cache_path)
                img.load()  # Force full read into memory; releases file handle
                return self._remember(cache_key, img)
            except OSError:
                pass  # damaged cache file (e.g. crash mid-save) — re-render

        # Render from PDF
        page = self.doc.load_page(page_num - 1)  # 0-indexed
        pix = page.get_pixmap(dpi=dpi)

        # Convert to PIL Image
        img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)

        # Save to disk cache. The cache is optional: a read-only or full disk
        # must not stop the preview, and the temp-then-rename means a crash
        # mid-save never leaves a damaged PNG behind.
        try:
            tmp_path = cache_path + '.tmp'
            img.save(tmp_path, "PNG")
            os.replace(tmp_path, cache_path)
        except OSError:
            pass

        return self._remember(cache_key, img)

    def _remember(self, cache_key: str, img: Image.Image) -> Image.Image:
        """Keep a page in memory, evicting the least recently used over the cap.

        The one way into the memory cache, for pages rendered afresh and
        pages read back from disk alike.
        """
        self._cached_pages[cache_key] = img
        self._cached_pages.move_to_end(cache_key)
        while len(self._cached_pages) > _MAX_CACHED_PAGES:
            self._cached_pages.popitem(last=False)  # Evict oldest
        return img


def _prune_disk_cache(cache_dir: str, max_bytes: int = _DISK_CACHE_MAX_BYTES) -> None:
    """Evict oldest cache PNGs until total size ≤ max_bytes.

    Only touches files matching the cache naming pattern ('_page_' in name
    and '.png' extension) — leaves any user files in the cache dir alone.
    Safe against transient OSErrors (skips locked files).
    """
    if not os.path.isdir(cache_dir):
        return

    entries = []
    total = 0
    try:
        for name in os.listdir(cache_dir):
            if not (name.endswith('.png') and '_page_' in name):
                continue
            path = os.path.join(cache_dir, name)
            try:
                stat = os.stat(path)
            except OSError:
                continue
            entries.append((stat.st_mtime, stat.st_size, path))
            total += stat.st_size
    except OSError:
        return

    if total <= max_bytes:
        return

    # Oldest-first
    entries.sort(key=lambda e: e[0])
    for _, size, path in entries:
        if total <= max_bytes:
            break
        try:
            os.remove(path)
            total -= size
        except OSError:
            pass
