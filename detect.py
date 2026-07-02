"""Boundary detection for past-paper PDFs.

We don't trust the garbled math text that comes out of subset-embedded fonts.
We only trust the *labels* ("1.", "QUESTION TWELVE", "(a)") and, crucially,
their on-page coordinates. This module turns a PDF into an ordered list of
``Segment`` objects describing where each question / subpart begins and ends,
including across page breaks. Rendering (cropping to images) is a separate step.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

import pdfplumber

# The default patterns below define the HSC family. They are wired into the
# Profile dataclass (further down); tune per-paper by overriding Profile fields
# rather than editing these. Some papers extract with spaces stripped
# ("EndofSectionI"), so patterns use \s* between words rather than literal spaces.

# MCQ marker at line start, two dialects:
#   "1." / "8." / "3. Which..."   (school trials: number + dot)
#   "1 Which" / "10 Three"        (NESA: number + space + capitalised text)
# The [A-Z] guard stops "10 marks" / "90 marks" from matching the space form.
RE_MCQ = re.compile(r"^(10|[1-9])(?:\.(?:\s|$)|\s+[A-Z])")

# Long-question header, three dialects:
#   word form -> "QUESTION TWELVE"            (Sydney Grammar)
#   "Question12. (15 marks)"                  (NSB: no space, trailing dot)
#   "Question 11 (16 marks)"                  (NESA: space, no dot)
# The negative lookahead rejects the cover marks-table ("Question 1-10 11 ...")
# by refusing a number followed by a hyphen or another digit.
WORD_TO_NUM = {
    "ELEVEN": "11", "TWELVE": "12", "THIRTEEN": "13", "FOURTEEN": "14",
    "FIFTEEN": "15", "SIXTEEN": "16", "SEVENTEEN": "17", "EIGHTEEN": "18",
    "ONE": "1", "TWO": "2", "THREE": "3", "FOUR": "4", "FIVE": "5",
    "SIX": "6", "SEVEN": "7", "EIGHT": "8", "NINE": "9", "TEN": "10",
}
RE_QUESTION_WORD = re.compile(r"^QUESTION\s+([A-Z]+)\b")
RE_QUESTION_NUM = re.compile(r"^Question\s*(\d{1,2})(?![-\d])", re.I)

# Subparts at line start, "(a)" or "a)" (open paren optional), letters a..h.
RE_SUBPART = re.compile(r"^\(?([a-h])\)")

# The paper ends here; everything after (blank booklets, worked solutions) is
# ignored. Anchored to line start so it only fires on a standalone marker, not a
# sentence like "... provided at the end of the examination.". Besides the
# explicit end-of-paper line, a Solutions / Marking Guidelines heading marks the
# start of an appended answers section.
RE_STOP = re.compile(
    r"^(?:End\s*of\s*(?:the\s*)?(?:Exam(?:ination)?|Paper)"
    r"|(?:Suggested\s+|Worked\s+|Sample\s+)?Solutions?\b"
    r"|Marking\s+(?:Guidelines|Scheme|Criteria)"
    r"|Sample\s+Answers)",
    re.I,
)

# "Section I" (not "Section II"). A reappearance after Section II has begun means
# we have run into a solutions section that restarts the paper.
RE_SECTION_I = re.compile(r"^Section\s*(?:I(?!I)|1)\b", re.I)

# Running footer ("... Page 6 ...", "- 4 -"). Only trusted in the bottom band of
# a page (Profile.footer_zone) so "page N" in question text isn't mistaken for one.
RE_FOOTER = re.compile(r"Page\s*\d+\b|^\s*[-–]\s*\d+\s*[-–]\s*$", re.I)

# Trailing divider / footer lines that mark the end of a question's content.
# A segment is cropped to the first of these that appears after it, so section
# breaks and "continues on next page" footers don't bleed in.
RE_BOILERPLATE = re.compile(
    r"End\s*of\s*Section"
    r"|continues\s*(?:on|in)\b"
    r"|^\s*Section\s*(?:I|II|III|ONE|TWO|THREE)\b"
    r"|BLANK\s*PAGE",
    re.I,
)


@dataclass(frozen=True)
class Profile:
    """All format-specific knobs in one place.

    Defaults target the HSC family: Section I MCQs numbered ``N.``, Section II
    headers ``Question N.`` or ``QUESTION <WORD>``, subparts ``(a)``..., and the
    usual divider/footer wording. For a paper that deviates, construct a Profile
    with the offending fields overridden and pass it to :func:`detect` /
    :func:`render.render_segments` — no code change needed.
    """
    # Geometry, in PDF points (1/72 inch) unless noted.
    left_margin_max_x0: float = 105.0  # markers must start left of this x
    content_top: float = 62.0          # top of the body area (below page header)
    footer_zone: float = 0.90          # footers only trusted below this * height
    crop_left: float = 35.0            # left edge kept when cropping
    crop_right_pad: float = 28.0       # right margin trimmed when cropping
    top_pad: float = 7.0               # padding above a segment's first line
    min_fragment_pts: float = 18.0     # skip continuation slivers thinner than

    # Label / divider patterns.
    mcq: re.Pattern = RE_MCQ
    question_word: re.Pattern = RE_QUESTION_WORD
    question_num: re.Pattern = RE_QUESTION_NUM
    subpart: re.Pattern = RE_SUBPART
    stop: re.Pattern = RE_STOP
    footer: re.Pattern = RE_FOOTER
    boilerplate: re.Pattern = RE_BOILERPLATE
    word_to_num: dict[str, str] = field(default_factory=lambda: dict(WORD_TO_NUM))

    def question_id(self, text: str) -> str | None:
        """Question id for a Section II header line, or None."""
        m = self.question_word.match(text)
        if m:
            return self.word_to_num.get(m.group(1).upper())
        m = self.question_num.match(text)
        if m:
            return m.group(1)
        return None


# The default profile. Import and copy-with-overrides for unusual papers.
HSC = Profile()


@dataclass
class Marker:
    level: int          # 0 = question/MCQ, 1 = subpart
    qid: str            # "1".."16"
    sub: str | None     # "a".."d" or None
    page: int           # 0-based page index
    top: float          # distance from top of page, in PDF points

    @property
    def name(self) -> str:
        return f"Q{self.qid}{self.sub or ''}"


@dataclass
class Segment:
    """A croppable region, possibly spanning multiple pages."""
    name: str
    start_page: int
    start_top: float
    end_page: int
    end_top: float


def detect_course(pdf_path: str) -> str | None:
    """Return '4U', '3U', or None by reading the paper's front matter."""
    with pdfplumber.open(pdf_path) as pdf:
        text = " ".join((p.extract_text() or "") for p in pdf.pages[:2])
    if re.search(r"Extension\s*2", text, re.I):
        return "4U"
    if re.search(r"Extension\s*1", text, re.I):
        return "3U"
    return None


_RE_YEAR = re.compile(r"\b(20\d{2})\b")
_RE_COURSE_NAME = re.compile(r"\b([34])\s*U\b|Extension\s*([12])", re.I)


def parse_meta(stem: str) -> tuple[str, str | None, str | None]:
    """Pull (school, year, course) out of a filename stem.

    Convention is "<School> <Year> <Course>" (e.g. "Sydney Grammar 2025 4U"),
    but this is order-agnostic: it finds a 20xx year and a 3U/4U/Extension token
    anywhere, and treats whatever remains as the school name.
    """
    course = None
    cm = _RE_COURSE_NAME.search(stem)
    if cm:
        course = f"{cm.group(1)}U" if cm.group(1) else {"1": "3U", "2": "4U"}[cm.group(2)]
    ym = _RE_YEAR.search(stem)
    year = ym.group(1) if ym else None

    school = stem
    for token in (ym.group(0) if ym else None, cm.group(0) if cm else None):
        if token:
            school = school.replace(token, " ")
    school = re.sub(r"\s+", " ", school).strip(" -_") or stem
    return school, year, course


def _lines_with_bbox(page) -> list[tuple[float, float, str]]:
    """Group words into visual lines. Returns (top, x0, text) sorted by top."""
    words = page.extract_words(use_text_flow=False, keep_blank_chars=False)
    rows: dict[int, list] = {}
    for w in words:
        key = round(w["top"] / 2)  # bucket by ~2pt bands to merge a line
        rows.setdefault(key, []).append(w)
    out = []
    for key in sorted(rows):
        ws = sorted(rows[key], key=lambda w: w["x0"])
        text = " ".join(w["text"] for w in ws)
        x0 = min(w["x0"] for w in ws)
        top = min(w["top"] for w in ws)
        out.append((top, x0, text))
    return out


def find_markers(pdf_path: str, profile: Profile = HSC):
    """Scan the question section for markers, boilerplate lines and geometry.

    Returns ``(markers, boilerplate, page_height)`` where ``boilerplate`` maps a
    page index to the tops of trailing divider/footer lines on it. Stops at the
    end-of-paper marker (so blank booklets and the solutions section are
    excluded) and de-duplicates repeated question running headers.
    """
    markers: list[Marker] = []
    boilerplate: dict[int, list[float]] = {}
    current_qid: str | None = None
    next_mcq = 1            # the MCQ number we expect to see next (1..10)
    mcq_active = False      # True once the MCQ run has started
    max_qnum = 0            # highest top-level number accepted so far

    with pdfplumber.open(pdf_path) as pdf:
        page_height = float(pdf.pages[0].height)
        for pi, page in enumerate(pdf.pages):
            stop = False
            for top, x0, text in _lines_with_bbox(page):
                t = text.strip()

                if profile.boilerplate.search(t):
                    boilerplate.setdefault(pi, []).append(top)
                elif top > page_height * profile.footer_zone and profile.footer.search(t):
                    boilerplate.setdefault(pi, []).append(top)

                if profile.stop.search(t):
                    boilerplate.setdefault(pi, []).append(top)  # trim last seg
                    stop = True
                    break

                # A "Section I" heading reappearing after Section II started is a
                # solutions section restarting the paper -> stop.
                if max_qnum >= 11 and RE_SECTION_I.match(t):
                    boilerplate.setdefault(pi, []).append(top)
                    stop = True
                    break

                if x0 > profile.left_margin_max_x0:
                    continue

                qid = profile.question_id(t)
                if qid:
                    if qid == current_qid:
                        continue  # repeated running header -> continuation
                    if int(qid) < max_qnum:
                        stop = True  # numbering went backwards -> solutions
                        break
                    current_qid = qid
                    max_qnum = max(max_qnum, int(qid))
                    markers.append(Marker(0, qid, None, pi, top))
                    continue

                # MCQs run 1..10 in strict sequence. Start the run only on a
                # confident match (number + dot, or + capitalised text); once
                # running, accept the next expected number even if it is bare or
                # followed by lowercase math ("9 q 2p"). Requiring == next_mcq
                # also rejects stray numeric lines ("10 marks", "9 kg").
                if next_mcq <= 10:
                    lead = re.match(r"(10|[1-9])(?!\d)", t)
                    if lead and int(lead.group(1)) == next_mcq and (
                            mcq_active or profile.mcq.match(t)):
                        current_qid = str(next_mcq)
                        max_qnum = max(max_qnum, next_mcq)
                        markers.append(Marker(0, current_qid, None, pi, top))
                        next_mcq += 1
                        mcq_active = True
                        continue

                m = profile.subpart.match(t)
                if m and current_qid is not None:
                    markers.append(Marker(1, current_qid, m.group(1), pi, top))
                    continue
            if stop:
                break

    return markers, boilerplate, page_height


def build_segments(markers: list[Marker]) -> list[Segment]:
    """Convert markers into croppable segments at (a)/(b) granularity.

    A question with subparts emits one segment per subpart; the first subpart
    absorbs the question header (so the "QUESTION X" stem is never lost). A
    question without subparts (MCQ) emits a single segment. Each segment runs
    until the next emitted segment begins.
    """
    # Identify which questions have subparts.
    has_sub: dict[str, bool] = {}
    for mk in markers:
        if mk.level == 1:
            has_sub[mk.qid] = True
        else:
            has_sub.setdefault(mk.qid, False)

    # Choose the markers that actually start an output segment, remembering the
    # question header position so the first subpart can absorb it.
    emit: list[tuple[str, int, float]] = []  # (name, start_page, start_top)
    pending_header: tuple[int, float] | None = None
    for mk in markers:
        if mk.level == 0:
            if has_sub[mk.qid]:
                pending_header = (mk.page, mk.top)  # wait for first subpart
            else:
                emit.append((mk.name, mk.page, mk.top))
                pending_header = None
        else:  # subpart
            if pending_header is not None:
                start_page, start_top = pending_header
                pending_header = None
            else:
                start_page, start_top = mk.page, mk.top
            emit.append((mk.name, start_page, start_top))

    segments: list[Segment] = []
    for i, (name, sp, st) in enumerate(emit):
        if i + 1 < len(emit):
            _, ep, et = emit[i + 1]
        else:
            ep, et = sp, None  # last segment: render to end of its start page
        segments.append(Segment(name, sp, st, ep, et))
    return segments


def _segment_spans(seg: Segment, page_height: float, content_top: float):
    """Yield (page, top, bottom) rectangles a segment covers, in reading order.

    Mirrors render._fragments so boilerplate clamping sees the same geometry.
    """
    if seg.end_top is None:
        yield (seg.start_page, seg.start_top, page_height)
        return
    if seg.start_page == seg.end_page:
        yield (seg.start_page, seg.start_top, seg.end_top)
        return
    yield (seg.start_page, seg.start_top, page_height)
    for p in range(seg.start_page + 1, seg.end_page):
        yield (p, content_top, page_height)
    yield (seg.end_page, content_top, seg.end_top)


def _clamp_to_boilerplate(seg: Segment, boilerplate: dict[int, list[float]],
                          page_height: float, content_top: float) -> Segment:
    """Shorten a segment to the first boilerplate line that falls inside it."""
    for page, top, bottom in _segment_spans(seg, page_height, content_top):
        hits = sorted(t for t in boilerplate.get(page, []) if top <= t < bottom)
        if hits:
            return Segment(seg.name, seg.start_page, seg.start_top, page, hits[0])
    return seg


_NAME_RE = re.compile(r"Q(\d+)([a-z]?)$")


def validate(segments: list[Segment]) -> list[str]:
    """Return human-readable warnings about a suspicious detection result.

    Durability across unseen papers comes from *noticing* when parsing went
    wrong (a missing question, a duplicate, nothing found) rather than silently
    emitting a wrong set of crops.
    """
    if not segments:
        return ["No questions detected — the PDF may be image-only (scanned) "
                "or use a layout the profile doesn't cover."]

    warnings: list[str] = []

    names = [s.name for s in segments]
    dupes = sorted({n for n in names if names.count(n) > 1})
    if dupes:
        warnings.append("Duplicate segments (likely mis-detection): "
                        + ", ".join(dupes))

    qids: list[int] = []
    subs: dict[int, list[str]] = {}
    for name in names:
        m = _NAME_RE.match(name)
        if not m:
            continue
        q, letter = int(m.group(1)), m.group(2)
        if q not in qids:
            qids.append(q)
        if letter:
            subs.setdefault(q, []).append(letter)

    if qids:
        missing = [q for q in range(min(qids), max(qids) + 1) if q not in qids]
        if missing:
            warnings.append("Gap in question numbering: missing "
                            + ", ".join(f"Q{q}" for q in missing))

    for q in sorted(subs):
        letters = sorted(subs[q])
        expected = [chr(ord("a") + i) for i in range(len(letters))]
        if letters != expected:
            warnings.append(f"Q{q}: subparts not consecutive from (a): "
                            f"got ({', '.join(letters)})")

    return warnings


def detect(pdf_path: str, profile: Profile = HSC) -> list[Segment]:
    markers, boilerplate, page_height = find_markers(pdf_path, profile)
    segments = build_segments(markers)
    return [_clamp_to_boilerplate(s, boilerplate, page_height, profile.content_top)
            for s in segments]


if __name__ == "__main__":
    import sys
    for seg in detect(sys.argv[1] if len(sys.argv) > 1 else "paper.pdf"):
        end = f"p{seg.end_page} top={seg.end_top}" if seg.end_top is not None else "EOP"
        print(f"{seg.name:6s} p{seg.start_page} top={seg.start_top:6.1f} -> {end}")
