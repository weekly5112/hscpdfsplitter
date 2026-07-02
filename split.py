"""Split a past-paper PDF into one image per question / subpart.

Detection (boundaries) and rendering (cropping) are separate stages so a future
text-transcription mode can run over the same crops without touching detection.
Format-specific knobs live in detect.Profile; the defaults target the HSC family
(text-layer papers with the usual Section I / Section II layout).

By default each paper renders into output/<paper name>/ alongside a browsable
index.html gallery (grouped by question); a root output/index.html links them all.

Usage:
    python split.py "papers/paper 2.pdf"              # -> output/paper 2/
    python split.py "papers/paper 2.pdf" --out foo    # custom output dir
    python split.py "papers/paper 2.pdf" --dry-run    # detect + validate only
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

from detect import detect, detect_course, parse_meta, validate
from gallery import rebuild_all, write_manifest
from ocr import ensure_text_layer
from render import render_segments


def _confidence(segments, warnings) -> str:
    """How much to trust the split: 'none' (nothing found), 'low' (found but
    validation flagged gaps/dupes/etc), or 'high' (found, no warnings).

    This doubles as an OCR sanity check: garbled OCR yields missing or
    out-of-sequence questions, which validate() reports, dropping us to 'low'."""
    if not segments:
        return "none"
    return "low" if warnings else "high"


def _summary(segments) -> str:
    """One-line rollup, e.g. 'Section I: Q1-Q10   Q11(a-e)  Q12(a-f) ...'."""
    order: list[str] = []
    subs: dict[str, list[str]] = {}
    for s in segments:
        m = re.match(r"Q(\d+)([a-z]?)$", s.name)
        if not m:
            order.append(s.name)
            continue
        q, letter = "Q" + m.group(1), m.group(2)
        if q not in subs:
            subs[q] = []
            order.append(q)
        if letter:
            subs[q].append(letter)
    parts = []
    for q in order:
        letters = subs.get(q, [])
        parts.append(f"{q}({letters[0]}-{letters[-1]})" if letters else q)
    return "  ".join(parts)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("pdf", help="input PDF (a past paper)")
    ap.add_argument("--out", default=None,
                    help="output directory (default: output/<paper name>)")
    ap.add_argument("--dpi", type=int, default=200, help="render resolution")
    ap.add_argument("--dry-run", action="store_true",
                    help="detect and validate only, without rendering")
    ap.add_argument("--force", action="store_true",
                    help="render even when the split looks low-confidence")
    args = ap.parse_args()

    title = Path(args.pdf).stem
    out_dir = Path(args.out) if args.out else Path("output") / title

    pdf_path = args.pdf
    segments = detect(pdf_path)
    warnings = validate(segments)
    conf = _confidence(segments, warnings)

    # Only reach for OCR when the paper didn't already split cleanly — this
    # targets scanned / image-only papers without risking a good text-layer
    # split (a diagram page's OCR could otherwise inject spurious markers).
    if conf != "high":
        ocr_path = ensure_text_layer(args.pdf)
        if ocr_path != args.pdf:
            pdf_path = ocr_path
            segments = detect(pdf_path)
            warnings = validate(segments)
            conf = _confidence(segments, warnings)

    print(f"Detected {len(segments)} segments")
    if segments:
        print("  " + _summary(segments))
    for w in warnings:
        print(f"  ⚠  {w}")

    if args.dry_run:
        for seg in segments:
            end = ("EOP" if seg.end_top is None
                   else f"p{seg.end_page}@{seg.end_top:.0f}")
            print(f"    {seg.name:6s} p{seg.start_page}@{seg.start_top:.0f} -> {end}")
        return

    if conf == "none":
        sys.exit("Nothing to render — no questions detected.")
    if conf == "low" and not args.force:
        sys.exit("Split looks low-confidence (see warnings above); skipping "
                 "render. Re-run with --force to screenshot anyway.")

    school, year, name_course = parse_meta(title)
    course = detect_course(pdf_path) or name_course
    written = render_segments(pdf_path, segments, str(out_dir), dpi=args.dpi)
    write_manifest(str(out_dir), title, school, year, course, args.pdf,
                   [s.name for s in segments])
    rebuild_all(str(out_dir.parent))
    print(f"Wrote {len(written)} images to {out_dir}/  "
          f"(school: {school}, year: {year or '?'}, course: {course or '?'})")
    print(f"Galleries rebuilt under {out_dir.parent}/ "
          f"(index.html, by-question.html, by-topic.html)")
    print("Tip: run  python tag.py  to auto-suggest topics.")


if __name__ == "__main__":
    main()
