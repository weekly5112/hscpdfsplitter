"""Recover a text layer for scanned / image-only papers via OCRmyPDF.

``detect.py`` only trusts a PDF's text layer, so scanned papers produce zero
segments (NOTES.md #2). This module runs OCRmyPDF (Tesseract) over any paper
that contains full-page scans, adding an *invisible* text layer over the
original page image. The page rasters are untouched, so ``render.py`` still cuts
the same pixels — detection just gains coordinates to work from. Papers that
already have a full text layer are returned unchanged, and OCR'd copies are
cached (keyed on the source's size+mtime) so re-runs are cheap.

Requires the ``ocrmypdf`` CLI (pip) plus its Ghostscript and Tesseract system
deps. If ``ocrmypdf`` isn't on PATH we warn and fall back to the original PDF
(so a fully-scanned paper simply detects as 0 segments, as before).
"""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

import pdfplumber

MIN_WORDS = 5        # a page with fewer real words counts as "no text layer"
IMAGE_COVER = 0.5    # image this fraction of the page => full-page scan, not blank
CACHE_DIR = Path(".ocr_cache")


def _page_is_scanned(page) -> bool:
    """True if a page carries a full-page image but (almost) no text.

    The image test distinguishes a genuine scan from an intentionally blank
    page (BLANK PAGE fillers), which also have no words but no big image."""
    if len(page.extract_words()) >= MIN_WORDS:
        return False
    page_area = float(page.width) * float(page.height)
    if not page_area:
        return False
    return any((img["width"] * img["height"]) / page_area >= IMAGE_COVER
               for img in page.images)


def scanned_page_count(pdf_path: str) -> tuple[int, int]:
    """Return (scanned_pages, total_pages) for a PDF."""
    with pdfplumber.open(pdf_path) as pdf:
        pages = pdf.pages
        return sum(_page_is_scanned(p) for p in pages), len(pages)


def _cache_path(src: Path) -> Path:
    st = src.stat()
    return CACHE_DIR / f"{src.stem}.{st.st_size}-{int(st.st_mtime)}.ocr.pdf"


def ensure_text_layer(pdf_path: str, *, verbose: bool = True) -> str:
    """Return a path to a PDF with a usable text layer.

    Fully-text papers are returned as-is. Papers with scanned pages are run
    through OCRmyPDF (``--skip-text`` leaves existing-text pages untouched, so
    mixed papers like NEAP — image questions, text solutions — are handled) and
    the cached OCR'd copy is returned. On any failure the original path is
    returned so the caller degrades gracefully."""
    src = Path(pdf_path)
    scanned, total = scanned_page_count(pdf_path)
    if scanned == 0:
        return pdf_path

    if shutil.which("ocrmypdf") is None:
        if verbose:
            print(f"  ⚠  {scanned}/{total} pages are scanned but ocrmypdf is not "
                  "installed — leaving as image-only.")
        return pdf_path

    cached = _cache_path(src)
    if cached.exists():
        if verbose:
            print(f"  OCR: using cached text layer for {scanned}/{total} scanned "
                  f"page(s) ({cached.name})")
        return str(cached)

    CACHE_DIR.mkdir(exist_ok=True)
    # Clear stale OCR outputs for this stem (older size/mtime keys).
    for old in CACHE_DIR.glob(f"{src.stem}.*.ocr.pdf"):
        old.unlink()

    if verbose:
        print(f"  OCR: adding text layer to {scanned}/{total} scanned page(s) "
              "via ocrmypdf (Tesseract)…")
    try:
        # --output-type pdf: skip PDF/A conversion (we only need a text layer),
        # which also avoids ColorConversionNeededError on papers with an unusual
        # color space and keeps the original page rasters untouched.
        subprocess.run(
            ["ocrmypdf", "--skip-text", "--output-type", "pdf", "--quiet",
             str(src), str(cached)],
            check=True,
        )
    except subprocess.CalledProcessError as e:
        if verbose:
            print(f"  ⚠  ocrmypdf failed (exit {e.returncode}); "
                  "leaving as image-only.", file=sys.stderr)
        cached.unlink(missing_ok=True)
        return pdf_path
    return str(cached)


if __name__ == "__main__":
    path = sys.argv[1] if len(sys.argv) > 1 else "paper.pdf"
    scanned, total = scanned_page_count(path)
    print(f"{scanned}/{total} scanned pages")
    print("->", ensure_text_layer(path))
