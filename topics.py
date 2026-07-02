"""Topic taxonomies and keyword auto-suggestion.

Per-course topic lists plus ordered keyword patterns. Suggestion is best-effort
and meant to *bootstrap* tags.json — the first (highest-priority) pattern that
matches a question's text wins, and anything unmatched falls back to "other".
You then correct the misses by hand. Patterns run on the (partly garbled) text
extracted from each question region, so they lean on plain topic words that
survive extraction rather than on math symbols.
"""

from __future__ import annotations

import re

# Ordered specific -> generic. Order matters: the first match wins. Text comes
# out with spaces often stripped ("itsvectorequation"), so patterns avoid \b
# word boundaries and lean on substrings / distinctive tokens (e.g. "θ").
_KEYWORDS: dict[str, list[tuple[str, str]]] = {
    "4U": [
        # Complex (strong signals) OUTRANKS vectors: a complex-vectors question
        # (Argand diagram with vectors) should read as complex-primary. These
        # signals never fire on a plain vector component.
        ("complex numbers", r"complex|argand|imaginary|non-?\s*real|modulus|"
                            r"conjugate|de\s*moivre|roots of unity|argument of|iθ|"
                            r"\bcis\b|mod\s*-?\s*arg|isin|x\s*\+\s*iy|\biy\b|"
                            r"i\d{3,}|\bre\s*\(|\bim\s*\(|\|[zw]\|"),  # Re( Im( |z|
        # Vectors: 3D geometry rarely says "vector"; the j/k unit vectors
        # disambiguate component form ("5i+3j") from a bare complex "5i".
        ("vectors", r"vector|perpendicular|dot product|scalar product|"
                    r"projection of|sphere|tetrahedron|collinear|vertices|"
                    r"vertex|midpoint|cartesian equation|angle between|"
                    r"two lines|\bskew\b|\bparallel\b|vector equation|"  # vector lines
                    r"parametri|"                          # parametric curve r(t)
                    r"\blines?\b[^.\n]{0,50}(intersect|meet)\b|"
                    r"\bi\s*[+\-][^.\n]{0,15}\bj\b|"       # i+..j component form
                    r"\(\s*-?\d[\d.]*\s*,\s*-?\d[\d.]*\s*,\s*-?\d[\d.]*\s*\)"),  # 3D point (1,0,1)
        ("mechanics", r"simple harmonic|shm|resisted|terminal velocit|"
                      r"accelerat|velocit|\bspeed\b|m/s|particle|newton|"
                      r"momentum|displacement|projectile|angle of projection|"
                      r"pulley|\btension\b|friction|inextensible|\bstring\b|"
                      r"\bmass"),  # motion + forces
        ("proof", r"prove|proof|implication|induction|contradiction|negation|converse|"
                  r"contrapositive|logically equivalent|counterexample|"
                  r"irrational|divisible|no\s+(integer|solution|such|real|rational|value|prime|natural)|"
                  r"does\s+there\s+exist|"
                  r"for all\s+(even|odd|positive|natural|real|integer|the)|(show that|prove)[^.\n]{0,50}for all"),
        # Integral signs (∫ ⌠ ⌡ ∮) survive extraction even when "dx" doesn't.
        ("integration", r"integr|[∫⌠⌡∮]|primitive|antiderivative|partial fraction|"
                        r"substitut|by parts|reduction|dx|dt\b|dθ"),
        # Complex (weak/ambiguous signals: z=, z2, 16i, 2iz) ranks BELOW every
        # current topic — an integration "let z=" substitution or "∫ z2 dz" reads
        # as its real topic; only a lone weak signal with no other match is complex.
        ("complex numbers", r"\d\s*i(?![a-z])|\d\s*i[zw]\b|\+\s*i\b|\bz\s*=|z\d|z\^"),
        # Pre-2020 (old syllabus) topics folded into one bucket. Placed last so
        # the five current topics win; this only catches what they don't.
        ("old syllabus",
            r"conic|ellipse|hyperbola|parabola|directrix|eccentric|foci|"
            r"latus rectum|asymptot|"                              # conics
            r"volume|cross-?section|cylindrical shell|slicing|"    # volumes
            r"polynomial|remainder theorem|factor theorem|"
            r"sum of the roots|product of the roots|multiple root|"  # polynomials
            r"sketch|graph|reciprocal|"                            # graphs
            r"cyclic|circle geometry|chord|binomial|"
            r"arithmetic series|geometric series|"
            r"probability|permutation|combination|at random|"
            r"dice|deck of|playing cards"),                        # harder 3U
    ],
    "3U": [
        ("induction", r"induction|prove.*for all|for all positive integers|"
                      r"divisible by|assume.*true"),
        ("differential equations", r"differential equation|rate of|"
                                   r"law of cooling|exponential (growth|decay)|"
                                   r"logistic|separable"),
        ("projectile motion", r"projectile|projected|angle of projection|"
                              r"trajectory|metres above|initial velocity|"
                              r"horizontally"),
        ("polynomials", r"polynomial|remainder theorem|factor theorem|"
                        r"sum of the roots|product of the roots|multiple root|"
                        r"\bmonic\b|leading coefficient|\bdivisor\b"),
        # Combinatorics & binomial THEOREM (not the binomial distribution, which
        # is statistics — hence "binomial theorem/expansion/coefficient" only).
        ("combinatorics and binomial theorem",
            r"permutation|combination|binomial theorem|binomial expansion|"
            r"binomial coefficient|pascal|pigeonhole|factorial|arrangements?|"
            r"how many ways|number of ways|\bchoose\b|\bncr\b|\bnpr\b|"
            r"expansion of|coefficient of|\d\s*c\s*\d|\bnc\d"),  # (..)^n, coeff of x^k, nCr
        ("statistics", r"probability|binomial distribution|bernoulli|"
                       r"normal distribution|standard deviation|random variable|"
                       r"expected value|distribut|sample"),           # distribution/distributed
        ("trigonometry", r"t-?formula|auxiliary angle|double angle|"
                         r"prove.*identity|exact value|trig|sinθ|cosθ|tanθ|"
                         r"sin\^?2|cos\^?2|secθ|cosecθ|cotθ|"
                         r"(sin|cos|tan)\s*[−\-]\s*1|arcsin|arccos|arctan"),  # inverse trig
        ("vectors", r"vector|perpendicular|magnitude|dot product|projection of"),
        ("functions", r"\bdomain\b|inverse function|\bf\s*[−\-]\s*1|"
                      r"absolute value|reciprocal|composite function|"
                      r"even function|odd function|one[\s-]?to[\s-]?one"),
        ("curve sketching using the derivative and optimisation",
            r"sketch|stationary point|point of inflection|concav|"
            r"maximum|minimum|optimis|increasing|decreasing|turning point|"
            r"nature of|first derivative|second derivative"),
        ("calculus", r"integr|differentiat|derivative|primitive|antiderivative|"
                     r"[∫⌠⌡∮]|dx|dt\b|dθ|area under|volume"),
    ],
}

# Every valid topic per course, in display order (auto-suggest never invents
# topics outside this list; "other" is the catch-all).
TOPICS: dict[str, list[str]] = {
    course: [t for t, _ in pats] + ["other"] for course, pats in _KEYWORDS.items()
}

# Stable colours for badges (shared concepts reuse a colour across courses).
COLORS: dict[str, str] = {
    "complex numbers": "#7c3aed",
    "proof": "#db2777",
    "induction": "#db2777",
    "vectors": "#2563eb",
    "integration": "#059669",
    "calculus": "#059669",
    "mechanics": "#ea580c",
    "projectile motion": "#ea580c",
    "differential equations": "#0891b2",
    "trigonometry": "#ca8a04",
    "statistics": "#9333ea",
    "polynomials": "#dc2626",
    "combinatorics and binomial theorem": "#0d9488",
    "functions": "#4338ca",
    "curve sketching using the derivative and optimisation": "#16a34a",
    "old syllabus": "#57534e",
    "other": "#6b7280",
}

_COMPILED = {c: [(t, re.compile(p, re.I)) for t, p in pats]
             for c, pats in _KEYWORDS.items()}

# "Strong" (topic-specific) signals used to add SECONDARY tags. They omit the
# generic/ambiguous tokens that are fine for picking a primary but would smear a
# topic onto unrelated questions: proof drops bare "prove"; complex drops bare
# "5i"/"i+" (which are really vector components). Topics without an override reuse
# their full pattern (already specific enough).
_STRONG_OVERRIDES: dict[str, dict[str, str]] = {
    "4U": {
        "proof": r"proof|implication|induction|contradiction|negation|converse|"
                 r"counterexample|irrational|divisible|no\s+(integer|solution|such|real|rational|value|prime|natural)|"
                 r"does\s+there\s+exist|"
                 r"for all\s+(even|odd|positive|natural|real|integer|the)|(show that|prove)[^.\n]{0,50}for all",
        # Secondary complex signal drops z (ambiguous with the 3D z-coordinate):
        # requires genuinely complex-specific notation/words.
        "complex numbers": r"complex|argand|imaginary|non-?\s*real|modulus|"
                           r"conjugate|de\s*moivre|roots of unity|argument of|iθ|"
                           r"\bcis\b|mod\s*-?\s*arg|isin|x\s*\+\s*iy|\biy\b|"
                           r"i\d{3,}|\bre\s*\(|\bim\s*\(|\|[zw]\|",
    },
}
_STRONG = {
    course: {t: re.compile(_STRONG_OVERRIDES.get(course, {}).get(t, p), re.I)
             for t, p in pats}
    for course, pats in _KEYWORDS.items()
}

# Catch-alls never act as a secondary tag.
_NOT_SECONDARY = {"other", "old syllabus"}
_MAX_TAGS = 3

# Topic pairs that shouldn't co-occur: if both are tagged, keep only the winner.
# (complex+integration is handled by ordering, not here — see _KEYWORDS.)
_CONFLICTS = [
    (frozenset({"complex numbers", "mechanics"}), "mechanics"),
    (frozenset({"integration", "vectors"}), "vectors"),
]


def suggest_topics(text: str, course: str | None, allow_old: bool = True,
                   allow_vectors: bool = True) -> list[str]:
    """Topics for a question: a primary (ordered first match) plus any secondary
    topics with a strong specific signal. Returns ['other'] if nothing matches.

    ``allow_old=False`` forbids the "old syllabus" bucket (it only applies to
    pre-2020 papers). ``allow_vectors=False`` is the mirror for pre-2020 papers,
    where vectors is not in the syllabus: a vectors match is remapped to "old
    syllabus" (those are old geometry questions), and vectors is never secondary.
    """
    pats = _COMPILED.get(course or "", [])
    primary = None
    for t, pat in pats:
        if t == "old syllabus" and not allow_old:
            continue
        if pat.search(text):
            primary = "old syllabus" if (t == "vectors" and not allow_vectors) else t
            break
    if primary is None:
        return ["other"]

    tags = [primary]
    if primary != "other":
        strong = _STRONG.get(course or "", {})
        for topic, _ in pats:                       # keep priority order
            if topic in tags or topic in _NOT_SECONDARY:
                continue
            if topic == "vectors" and not allow_vectors:
                continue
            if strong[topic].search(text):
                tags.append(topic)
                if len(tags) >= _MAX_TAGS:
                    break

    for pair, winner in _CONFLICTS:              # collapse incompatible pairs
        if pair <= set(tags):
            tags = [t for t in tags if t == winner or t not in pair]
    return tags


def suggest_topic(text: str, course: str | None) -> str:
    """Primary topic only (kept for callers that want a single label)."""
    return suggest_topics(text, course)[0]


def color(topic: str) -> str:
    return COLORS.get(topic, "#6b7280")
