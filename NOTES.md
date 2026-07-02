# Notes — known issues & next-session backlog

State: 96 paper folders, ~2,838 tagged questions. Tagger pipeline (in priority):
keyword match → NFKC normalise (math-italic 𝑑𝑥→dx) → OCR fallback (Tesseract, on
crops that would be "other") → conflict resolution. Rules are year-aware.

Run: `python split.py "papers/X.pdf"` then `python tag.py --ocr`
Re-tag everything: `python tag.py --retag --ocr` (OCR cached in output/ocr_cache.json)

---

## 1. Two-column layout papers  ← biggest open bug
Example: **Blacktown Boys 2024 4U** (also check others in the 2024 batch).

Symptom: subparts come out duplicated (`Q11a,b,c,d, Q11a,b,c,d`) and segments
mix content from both columns → wrong crops AND wrong tags (e.g. Q11c merged a
left-column "vector equation" with a right-column "acceleration of a particle").

Root cause: `detect.py` assumes single-column, top-to-bottom reading, so it
interleaves the two columns by vertical position. Marker x0 clusters reveal it,
e.g. p7 has markers at x0≈69 (left col) and x0≈476 (right col).

Fix (detect.py): detect a two-column layout (bimodal x0 distribution of left-margin
markers), then walk each column top-to-bottom independently and concatenate in
reading order (left col fully, then right col). render.py crops also need to be
column-aware. Non-trivial — do it properly.

## 1b. Render clipping: next question's display equation intrudes above its label
Example: **Sydney Grammar 2020 4U Q12a** — its crop shows a clipped fragment of
Q12b's ∫₀^{π/2}…dx at the bottom. Q12a's own content is complete (ends ~top 180);
Q12b's display integral (rows ~189–204, high x0) sits ABOVE Q12b's "(b)" label
(top 206), so the crop [77,206] slices through it.

Can't fix by whitespace trim: the gap between Q12a's last line and the intruding
integral is only ~9pt (smaller than normal line spacing). Blanket bottom-trim
would clip legit content (diagrams, display eqns running to the boundary) on other
questions. Proper fix = reading-order/layout analysis (same bucket as two-column):
recognise that a leading display equation belongs to the NEXT question (whose text
label is below it) and set this segment's end to the equation's top, not the label.
Affects both the crop AND the render.py bottom boundary.

## 2. Scanned / image-only papers (no text layer)  → OCR fallback added
`ocr.py` gives scanned papers a text layer via OCRmyPDF (Tesseract), so the
existing detector can see them. Wired into split.py as a *fallback*: detect on
the original first, and only OCR when the split isn't already high-confidence
(protects good text-layer papers from spurious markers off a diagram page).
`--skip-text` leaves existing-text pages untouched, so mixed papers (NEAP:
image questions + text solutions) work. OCR'd copies cached in `.ocr_cache/`
(keyed on source size+mtime). Deps: `ocrmypdf` (pip, in venv) + ghostscript
(brew) + tesseract (already present).

Confidence gate (`split._confidence`): render only when segments found AND
validate() is clean ('high'); 'low' (gaps/dupes) or 'none' → skip render with a
message. `--force` renders anyway. This doubles as an OCR sanity check: garbled
OCR → missing/out-of-sequence questions → validate warns → we don't emit crops.

Uses `--output-type pdf` (not PDF/A): avoids ColorConversionNeededError on
papers with an unusual color space (NEAP 2024, Merewether 2025) and is faster.

Full sweep of the 51 papers with ≥1 scanned page (see below):
- 27 split cleanly from native text WITHOUT OCR (flagged only for incidental
  diagram/image pages) — the two-pass design correctly leaves these alone.
- 24 lacked a usable native-text split → OCR attempted:
    - 1 fully recovered, auto-renders: Normanhurst 2025 4U (0 → 31 clean segs).
    - 16 partial (low: content found, gaps/dupes) — MOSTLY bug #1 (two-column
      4U papers: 20-33 segs detected but interleaved). Renderable via --force.
    - 7 still 0 usable: NEAP 2024, Baulkham Hills 2025 4U, CSSA 2025 4U,
      Independent 2025 3U, PEM 2025 4U, Penrith 2025 4U, Sydney Grammar 2004.
So the ceiling on scanned-paper recovery is now bug #1, not OCR quality:
fixing two-column detection should promote a big chunk of the 16 low → high.

## 3. Flat-image math Tesseract can't read  → pix2tex or vision
Example: **Gosford 2024 Q14b** = `∫ x³/(x²+2x+5) dx`. Math is a flat embedded
image; Tesseract renders `∫`→`|` and drops `dx`, so it stays "other".
This is the residual "other" ceiling (~260 left). Next tier:
- pix2tex / LaTeX-OCR (local, math-specific, reads ∫→\int; heavy: PyTorch ~1–2GB), or
- vision API (Claude) on just the "other" crops (small per-image cost).

## 4. complex + integration = ~52 remaining
Down from 117 after moving the weak complex tier below integration. The remaining
are all strong-complex-backed (De Moivre-style complex integrals) — mostly
legit, but worth a spot-check if it still feels high.

## Done / handled (for reference)
- Formats: HSC (numeric, no-dot; pre-2020 = Q1–8 no MCQ), NSB/SG school trials,
  word-form "QUESTION TWELVE" and "Question 12.".
- Sequence-aware MCQ detection; solutions-section stop (Solutions/Marking headings,
  backwards numbering, Section I reappearing).
- Year rules: old syllabus = pre-2020 only; vectors = 2020+ only (pre-2020 vectors
  → old syllabus).
- Multi-tag (primary + strong secondaries, cap 3). Conflict pairs collapsed:
  complex+mechanics→mechanics, integration+vectors→vectors.
- Boundary-bleed protection: trim 9pt off segment bottom for tagging text so a
  neighbouring question's first line / tall display operator (∫, fraction) doesn't
  leak in (tag.py `_BLEED_PAD`).
- Complex signals: words, z=/z2, 16i, 2iz, 2+i, +i, mod-arg, isin, non-real,
  roots of unity. 3D coord triples (1,0,1) and vector-line phrases (two lines,
  parallel, skew, vector equation, lines intersect) → vectors.
