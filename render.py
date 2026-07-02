"""Rasterise PDF pages and crop each Segment to a PNG.

The screenshot is the source of truth: we never re-parse math, we just cut the
right rectangle out of a high-DPI render. Segments that span a page break are
cropped per page and stacked vertically into a single tall PNG. All geometry is
taken from the shared :class:`detect.Profile` so detection and rendering agree.
"""

from __future__ import annotations

import os

import pypdfium2 as pdfium
from PIL import Image

from detect import HSC, Profile, Segment


def _fragments(seg: Segment, page_height: float, profile: Profile):
    """Yield (page_index, top_pts, bottom_pts) rectangles for a segment."""
    start_top = max(0.0, seg.start_top - profile.top_pad)
    if seg.end_top is None:
        yield (seg.start_page, start_top, page_height)
        return

    if seg.start_page == seg.end_page:
        yield (seg.start_page, start_top, seg.end_top)
        return

    yield (seg.start_page, start_top, page_height)
    for p in range(seg.start_page + 1, seg.end_page):
        yield (p, profile.content_top, page_height)
    if seg.end_top - profile.content_top >= profile.min_fragment_pts:
        yield (seg.end_page, profile.content_top, seg.end_top)


def render_segments(pdf_path: str, segments: list[Segment], out_dir: str,
                    dpi: int = 200, profile: Profile = HSC) -> list[str]:
    os.makedirs(out_dir, exist_ok=True)
    scale = dpi / 72.0
    pdf = pdfium.PdfDocument(pdf_path)
    page_cache: dict[int, Image.Image] = {}

    def page_image(i: int) -> Image.Image:
        if i not in page_cache:
            page = pdf[i]
            page_cache[i] = page.render(scale=scale).to_pil().convert("RGB")
        return page_cache[i]

    page_width, page_height = pdf[0].get_size()
    left_px = int(profile.crop_left * scale)
    right_px = int((page_width - profile.crop_right_pad) * scale)

    written: list[str] = []
    for seg in segments:
        tiles: list[Image.Image] = []
        for pi, top, bottom in _fragments(seg, page_height, profile):
            img = page_image(pi)
            box = (left_px, int(top * scale), right_px, int(bottom * scale))
            tiles.append(img.crop(box))

        if not tiles:
            continue
        if len(tiles) == 1:
            out = tiles[0]
        else:
            width = max(t.width for t in tiles)
            out = Image.new("RGB", (width, sum(t.height for t in tiles)), "white")
            y = 0
            for t in tiles:
                out.paste(t, (0, y))
                y += t.height

        path = os.path.join(out_dir, f"{seg.name}.png")
        out.save(path)
        written.append(path)

    return written
