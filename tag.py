"""Auto-suggest a topic for every question and write output/tags.json.

Reads each paper's manifest, re-detects question regions, extracts the (partly
garbled but keyword-bearing) text of each one, and picks a topic via
topics.suggest_topic using the paper's course taxonomy. Existing entries in
tags.json are preserved — so your hand edits are never clobbered; only untagged
questions are filled in. Then all galleries are rebuilt so badges and the
by-topic view reflect the new tags.

    python tag.py                # fill missing tags, keep edits
    python tag.py --retag        # re-suggest everything (overwrites)
    python tag.py --retag --ocr  # OCR the crop for any 'other' and retry

--ocr recovers math that is embedded as an image (so the PDF text layer misses
it) by running Tesseract on the crop PNG. It only runs for questions that would
otherwise be 'other', and caches results in output/ocr_cache.json so reruns are
fast. Requires the tesseract binary (brew install tesseract).

Afterwards, open output/tags.json and fix any wrong guesses, then rerun to
rebuild (or run: python -c "import gallery; gallery.rebuild_all('output')").
"""

from __future__ import annotations

import argparse
import json
import unicodedata
from collections import Counter
from pathlib import Path

import pdfplumber

from detect import HSC, detect, _segment_spans
from gallery import _load_manifests, load_tags, rebuild_all, save_tags
from topics import suggest_topics

OCR_CACHE = "ocr_cache.json"


def _normalise(text: str) -> str:
    """NFKC-fold then lowercase. NFKC maps Unicode math-italic letters (𝑑𝑥, 𝑧)
    — common in rendered math — to plain ASCII (dx, z) so keywords match."""
    return unicodedata.normalize("NFKC", text).lower()


_BLEED_PAD = 9  # points trimmed off a segment's bottom so the next question's
                # first line -- including a tall display operator (∫, fraction)
                # that sits several points above its label -- doesn't bleed into
                # this question's tagging text


def _segment_text(pdf, seg, page_height: float, content_top: float) -> str:
    """Concatenate the words inside a segment's region, normalised."""
    parts: list[str] = []
    for pi, top, bottom in _segment_spans(seg, page_height, content_top):
        for w in pdf.pages[pi].extract_words():
            if top - 3 <= w["top"] < bottom - _BLEED_PAD:
                parts.append(w["text"])
    return _normalise(" ".join(parts))


def _make_ocr_reader(root: Path):
    """Return read(dir, name) -> cached lowercase OCR text of that crop PNG.

    Lazily OCRs each crop with Tesseract and caches to output/ocr_cache.json;
    call read("", "", flush=True) at the end to persist new entries.
    """
    import pytesseract
    from PIL import Image

    path = root / OCR_CACHE
    cache = json.loads(path.read_text("utf-8")) if path.exists() else {}
    dirty = [False]

    def read(d: str, name: str, flush: bool = False) -> str:
        if flush:
            if dirty[0]:
                path.write_text(json.dumps(cache, indent=2), "utf-8")
            return ""
        key = f"{d}/{name}"
        if key not in cache:
            png = root / d / f"{name}.png"
            try:
                cache[key] = _normalise(pytesseract.image_to_string(Image.open(png)))
            except Exception as exc:                      # noqa: BLE001
                print(f"  ! OCR failed for {key}: {exc}")
                cache[key] = ""
            dirty[0] = True
        return cache[key]

    return read


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", default="output", help="output root (default: output)")
    ap.add_argument("--retag", action="store_true",
                    help="re-suggest all questions, overwriting existing tags")
    ap.add_argument("--ocr", action="store_true",
                    help="OCR the crop for questions that would be 'other'")
    args = ap.parse_args()

    root = Path(args.out)
    if not root.exists():
        raise SystemExit(f"{root}/ not found — run split.py first.")

    ocr_reader = _make_ocr_reader(root) if args.ocr else None
    tags = load_tags(args.out)
    added = ocr_rescued = 0
    counts: Counter[str] = Counter()

    for mf in _load_manifests(root):
        source, course, d = mf.get("source"), mf.get("course"), mf["dir"]
        if not source or not Path(source).exists():
            print(f"  ! skipping {d}: source PDF missing ({source})")
            continue
        year = mf.get("year")
        modern = bool(year and str(year).isdigit() and int(year) >= 2020)
        allow_old = not modern            # old syllabus: pre-2020 only
        allow_vectors = modern            # vectors: 2020+ only
        segments = detect(source)
        with pdfplumber.open(source) as pdf:
            ph = float(pdf.pages[0].height)
            for seg in segments:
                key = f"{d}/{seg.name}"
                if key in tags and not args.retag:
                    continue
                topics = suggest_topics(
                    _segment_text(pdf, seg, ph, HSC.content_top),
                    course, allow_old, allow_vectors)
                if topics == ["other"] and ocr_reader is not None:
                    ocr_text = ocr_reader(d, seg.name)
                    if ocr_text:
                        alt = suggest_topics(ocr_text, course, allow_old, allow_vectors)
                        if alt != ["other"]:
                            topics = alt
                            ocr_rescued += 1
                tags[key] = topics
                counts.update(topics)
                added += 1

    if ocr_reader is not None:
        ocr_reader("", "", flush=True)

    save_tags(args.out, tags)
    rebuild_all(args.out)

    print(f"Tagged {added} question(s); {len(tags)} total in {root/'tags.json'}")
    if ocr_reader is not None:
        print(f"OCR rescued {ocr_rescued} previously-'other' question(s)")
    for topic, n in counts.most_common():
        print(f"  {n:3d}  {topic}")
    if counts.get("other"):
        print(f"\nReview the {counts['other']} 'other' entries (and any wrong "
              f"guesses) in {root/'tags.json'}, then rerun tag.py to rebuild.")
    print("Open output/by-topic.html to browse by topic.")


if __name__ == "__main__":
    main()
