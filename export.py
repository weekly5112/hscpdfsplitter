"""Compile matching question crops into a single PDF study booklet.

Selects questions by topic(s) and course from the tags, then lays each crop on
its own A4 page (scaled to fit, with a caption), grouped by topic. Mirrors the
Browse page's filter, so you can "download all questions of a type".

    python export.py --topics "complex numbers,integration" --match all --course 4U
    python export.py --topics vectors                       # any paper, any course
    python export.py --topics "combinatorics and binomial theorem" --course 3U -o combi.pdf
"""

from __future__ import annotations

import argparse
from pathlib import Path

from PIL import Image, ImageDraw

from gallery import _load_manifests, load_tags
from topics import TOPICS

A4 = (1240, 1754)          # portrait, ~150 dpi
MARGIN, CAP_H = 40, 34


def _topic_rank() -> dict[str, int]:
    order: list[str] = []
    for course in TOPICS:
        for t in TOPICS[course]:
            if t not in order:
                order.append(t)
    return {t: i for i, t in enumerate(order)}


def select(root: str, topics: list[str], match: str, course: str):
    """Return matching (title, name, tags, png_path), grouped by topic then paper."""
    tags = load_tags(root)
    sel = set(topics)
    rank = _topic_rank()
    rows = []
    for mf in _load_manifests(Path(root)):
        d, title, c = mf["dir"], mf["title"], (mf.get("course") or "")
        if course != "all" and c != course:
            continue
        for name in mf["segments"]:
            tl = tags.get(f"{d}/{name}") or ["other"]
            ts = set(tl)
            ok = (not sel or (sel <= ts if match == "all" else bool(sel & ts)))
            png = Path(root) / d / f"{name}.png"
            if ok and png.exists():
                rows.append((title, name, tl, png))
    rows.sort(key=lambda r: (min((rank.get(t, 99) for t in r[2]), default=99),
                             r[0], r[1]))
    return rows


def build_pdf(rows, out_path: str) -> int:
    pages = []
    for title, name, tl, png in rows:
        img = Image.open(png).convert("RGB")
        maxw, maxh = A4[0] - 2 * MARGIN, A4[1] - 2 * MARGIN - CAP_H
        scale = min(maxw / img.width, maxh / img.height, 1.0)
        img = img.resize((int(img.width * scale), int(img.height * scale)))
        page = Image.new("RGB", A4, "white")
        ImageDraw.Draw(page).text(
            (MARGIN, 12), f"{title}  ·  {name}  ·  {', '.join(tl)}", fill="#333")
        page.paste(img, (MARGIN, MARGIN + CAP_H))
        pages.append(page)
    if not pages:
        raise SystemExit("No matching questions.")
    pages[0].save(out_path, save_all=True, append_images=pages[1:])
    return len(pages)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--topics", default="",
                    help="comma-separated topics (empty = all questions)")
    ap.add_argument("--match", choices=["all", "any"], default="any",
                    help="questions matching ALL of the topics, or ANY (default)")
    ap.add_argument("--course", choices=["all", "4U", "3U"], default="all")
    ap.add_argument("--out", "-o", default="export.pdf")
    ap.add_argument("--root", default="output")
    args = ap.parse_args()

    topics = [t.strip() for t in args.topics.split(",") if t.strip()]
    rows = select(args.root, topics, args.match, args.course)
    n = build_pdf(rows, args.out)
    label = f"{args.match} of {topics}" if topics else "all questions"
    print(f"Wrote {n} questions ({label}, course={args.course}) to {args.out}")


if __name__ == "__main__":
    main()
