# pdf-question-splitter

Split past-paper PDFs into one image per question (and subpart), auto-tag each
question by topic, and browse the whole collection through a set of
self-contained HTML galleries — no server required.

Built for NSW HSC Extension 1 / Extension 2 maths papers, but the boundary
detection is generic enough for any similarly structured exam paper.

## What it does

1. **Split** — render each PDF page and crop out every question / subpart into
   its own PNG, driven by left-margin marker detection.
2. **Tag** — suggest a topic for each crop via keyword matching, Unicode
   normalisation, and a Tesseract OCR fallback for image-only papers.
3. **Browse** — regenerate three HTML views over the crops:
   - `output/<paper>/index.html` — one paper, grouped by question
   - `output/by-question.html` — the same question number across all papers
   - `output/by-topic.html` — every question of a given topic
4. **Export** — compile the crops matching a set of topics into a single PDF
   study booklet.

## Requirements

- Python 3.10+
- [Tesseract](https://github.com/tesseract-ocr/tesseract) on `PATH` (for the OCR
  fallback) and [OCRmyPDF](https://ocrmypdf.readthedocs.io/) (for scanned papers)

```bash
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

## Usage

```bash
# 1. Split a paper into per-question PNGs under output/<paper>/
python split.py "papers/Some School 2025 4U.pdf"

# 2. Auto-tag every question by topic (--ocr enables the Tesseract fallback)
python tag.py --ocr

# 3. Rebuild the galleries (also done automatically by split/tag)
python -c "import gallery; gallery.rebuild_all('output')"

# 4. Optionally export a topic-filtered booklet
python export.py --topics "integration,complex" --course 4U -o booklet.pdf
```

Then open `output/index.html` in a browser.

`tags.json` (written under `output/`) is hand-editable — fix a wrong tag there
and re-run the gallery build to regenerate the views.

## Layout

| File | Role |
|------|------|
| `split.py` | Top-level: PDF → per-question PNGs |
| `detect.py` | Left-margin marker / boundary detection |
| `render.py` | Rasterise pages and crop each segment to PNG |
| `tag.py` | Auto-suggest topics, write `tags.json` |
| `topics.py` | Topic taxonomies and keyword rules |
| `ocr.py` | OCR text-layer recovery for scanned papers |
| `gallery.py` | Generate the self-contained HTML galleries |
| `export.py` | Compile matching crops into a study-booklet PDF |

## Note

The input PDFs (`papers/`) and all generated output (`output/`, `.ocr_cache/`)
are intentionally not tracked in this repository — only the code is published.
Point it at your own papers to build your own gallery.
