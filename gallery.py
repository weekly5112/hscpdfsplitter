"""Generate self-contained HTML galleries for the cropped question PNGs.

Plain files, no server. Three ways to browse, all rebuilt from per-paper
manifests (paper.json) plus the shared, hand-editable tags file (tags.json):

  * per-paper  output/<paper>/index.html      grouped by question
  * by-question output/by-question.html        same question across all papers
  * by-topic    output/by-topic.html           every question of a given topic

Call :func:`rebuild_all` after images or tags change to regenerate everything.
"""

from __future__ import annotations

import html
import json
import re
from pathlib import Path

from topics import TOPICS, color

_NAME_RE = re.compile(r"Q(\d+)([a-z]?)$")
MANIFEST = "paper.json"
TAGS_FILE = "tags.json"

_CSS = """
:root { --bg:#f6f7f9; --card:#fff; --line:#e3e6ea; --ink:#1c2024; --muted:#68727d; --accent:#2f6fed; }
* { box-sizing:border-box; }
body { margin:0; font:15px/1.5 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif; color:var(--ink); background:var(--bg); }
header { position:sticky; top:0; z-index:5; background:rgba(255,255,255,.92); backdrop-filter:blur(6px); border-bottom:1px solid var(--line); padding:14px 22px; }
header h1 { margin:0; font-size:18px; }
header .sub { color:var(--muted); font-size:13px; margin-top:2px; }
header .sub a { color:var(--accent); text-decoration:none; }
nav { display:flex; flex-wrap:wrap; gap:6px; margin-top:10px; }
nav a { text-decoration:none; font-size:13px; color:var(--ink); background:#eef1f5; border:1px solid var(--line); border-radius:999px; padding:3px 11px; }
nav a:hover { background:var(--accent); color:#fff; border-color:var(--accent); }
main { padding:22px; max-width:1200px; margin:0 auto; }
section { margin-bottom:34px; scroll-margin-top:130px; }
section h2 { font-size:16px; margin:0 0 12px; padding-bottom:6px; border-bottom:2px solid var(--line); }
.grid { display:grid; gap:16px; grid-template-columns:repeat(auto-fill,minmax(300px,1fr)); }
figure { margin:0; background:var(--card); border:1px solid var(--line); border-radius:10px; overflow:hidden; box-shadow:0 1px 2px rgba(0,0,0,.04); }
figure img { display:block; width:100%; height:auto; cursor:zoom-in; background:#fff; }
figcaption { font-size:13px; color:var(--muted); padding:7px 12px; border-top:1px solid var(--line); display:flex; align-items:center; justify-content:space-between; gap:8px; }
.badge { color:#fff; font-size:11px; font-weight:600; border-radius:999px; padding:2px 8px; white-space:nowrap; }
.badges { display:flex; flex-wrap:wrap; gap:4px; justify-content:flex-end; }
.paperrow { margin-bottom:16px; } .paperrow h3 { font-size:14px; color:var(--muted); margin:0 0 8px; }
.empty { color:var(--muted); }
.hide { display:none !important; }
.coursebar { display:flex; gap:8px; margin-top:12px; }
.coursebar button { font:15px inherit; font-weight:700; cursor:pointer; background:#eef1f5;
  color:var(--ink); border:1px solid var(--line); border-radius:8px; padding:7px 22px; }
.coursebar button.on { background:var(--accent); color:#fff; border-color:var(--accent); }
.chips { display:flex; flex-wrap:wrap; gap:6px; margin-top:10px; }
.chips button { font:13px inherit; cursor:pointer; background:#eef1f5; color:var(--ink);
  border:1px solid var(--line); border-radius:999px; padding:3px 11px; }
.chips button.on { background:var(--c); color:#fff; border-color:var(--c); }
.count { color:var(--muted); font-size:13px; margin-top:10px; }
.export { margin-top:10px; font-size:13px; color:var(--muted); }
.export code { display:inline-block; margin-top:4px; background:#1c2024; color:#e6edf3;
  padding:6px 10px; border-radius:6px; font-size:12.5px; user-select:all; }
#lb { position:fixed; inset:0; background:rgba(15,18,22,.9); display:none; align-items:center; justify-content:center; z-index:50; cursor:zoom-out; }
#lb img { max-width:94vw; max-height:92vh; box-shadow:0 8px 40px rgba(0,0,0,.5); background:#fff; }
#lb .cap { position:fixed; bottom:16px; left:0; right:0; text-align:center; color:#dfe3e8; font-size:14px; }
a.paper { display:block; padding:14px 16px; background:var(--card); border:1px solid var(--line); border-radius:10px; text-decoration:none; color:var(--ink); margin-bottom:10px; }
a.paper:hover { border-color:var(--accent); } a.paper .n { color:var(--muted); font-size:13px; }
"""

_JS = """
const imgs=[...document.querySelectorAll('.grid img')];
const lb=document.getElementById('lb'), lbImg=lb.querySelector('img'), lbCap=lb.querySelector('.cap');
let idx=-1;
function show(i){ idx=(i+imgs.length)%imgs.length; const e=imgs[idx];
  lbImg.src=e.src; lbCap.textContent=e.dataset.label||''; lb.style.display='flex'; }
imgs.forEach((e,i)=>e.addEventListener('click',()=>show(i)));
lb.addEventListener('click',()=>lb.style.display='none');
document.addEventListener('keydown',e=>{ if(lb.style.display!=='flex')return;
  if(e.key==='Escape')lb.style.display='none';
  if(e.key==='ArrowRight')show(idx+1); if(e.key==='ArrowLeft')show(idx-1); });

const cbar=document.querySelector('.coursebar');
if(cbar){
  function applyCourse(c){
    document.querySelectorAll('figure[data-course]').forEach(f=>
      f.classList.toggle('hide', !(c==='all'||f.dataset.course===c)));
    document.querySelectorAll('.paperrow').forEach(r=>
      r.classList.toggle('hide', !r.querySelector('figure:not(.hide)')));
    document.querySelectorAll('main>section').forEach(s=>{
      const n=s.querySelectorAll('figure:not(.hide)').length;
      s.classList.toggle('hide', n===0);
      const sc=s.querySelector('.cnt'); if(sc) sc.textContent=n;
      const nav=document.querySelector('nav a[href="#'+s.id+'"]');
      if(nav){ nav.classList.toggle('hide', n===0);
        const nc=nav.querySelector('.cnt'); if(nc) nc.textContent=n; }
    });
  }
  cbar.querySelectorAll('button').forEach(b=>b.onclick=()=>{
    cbar.querySelectorAll('button').forEach(x=>x.classList.remove('on'));
    b.classList.add('on'); applyCourse(b.dataset.c); });
}
"""


# --------------------------------------------------------------------------- #
# manifest + tags I/O
# --------------------------------------------------------------------------- #
def write_manifest(out_dir: str, title: str, school: str, year: str | None,
                   course: str | None, source: str, seg_names: list[str]) -> None:
    data = {"title": title, "school": school, "year": year, "course": course,
            "source": source, "segments": seg_names}
    (Path(out_dir) / MANIFEST).write_text(json.dumps(data, indent=2), "utf-8")


def _load_manifests(root: Path) -> list[dict]:
    out = []
    for sub in sorted(p for p in root.iterdir() if p.is_dir()):
        mf = sub / MANIFEST
        if mf.exists():
            d = json.loads(mf.read_text("utf-8"))
            d["dir"] = sub.name
            out.append(d)
    return out


def load_tags(root_dir: str) -> dict[str, list[str]]:
    """Load tags, normalising each value to a list (older files stored a str)."""
    path = Path(root_dir) / TAGS_FILE
    if not path.exists():
        return {}
    raw = json.loads(path.read_text("utf-8"))
    return {k: (v if isinstance(v, list) else [v]) for k, v in raw.items()}


def save_tags(root_dir: str, tags: dict[str, list[str]]) -> None:
    (Path(root_dir) / TAGS_FILE).write_text(
        json.dumps(dict(sorted(tags.items())), indent=2), "utf-8")


# --------------------------------------------------------------------------- #
# html building blocks
# --------------------------------------------------------------------------- #
def _badges(topics: list[str]) -> str:
    return "".join(f'<span class="badge" style="background:{color(t)}">'
                   f'{html.escape(t)}</span>' for t in topics)


def _figure(src: str, caption: str, topics: list[str], zoom_label: str,
            course: str = "") -> str:
    return (f'<figure data-course="{html.escape(course, quote=True)}" '
            f'data-topics="{html.escape("|".join(topics), quote=True)}">'
            f'<img src="{html.escape(src, quote=True)}" loading="lazy" '
            f'data-label="{html.escape(zoom_label)}"><figcaption>'
            f'<span>{html.escape(caption)}</span><span class="badges">'
            f'{_badges(topics)}</span></figcaption></figure>')


_COURSE_BAR = ('<div class="coursebar"><button data-c="all" class="on">All</button>'
               '<button data-c="4U">4U</button>'
               '<button data-c="3U">3U</button></div>')


def _doc(title: str, subhtml: str, nav: str, main: str, lightbox: bool,
         controls: str = "") -> str:
    lb = ('<div id="lb"><img alt=""><div class="cap"></div></div>'
          f'<script>{_JS}</script>') if lightbox else ""
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{html.escape(title)}</title><style>{_CSS}</style></head>
<body><header><h1>{html.escape(title)}</h1><div class="sub">{subhtml}</div>
{controls}{f'<nav>{nav}</nav>' if nav else ''}</header>
<main>{main}</main>{lb}</body></html>
"""


def _group(seg_names: list[str]):
    """Return (mcq_cards, long_sections); cards are (label, segname)."""
    order: list[int] = []
    letters: dict[int, list[tuple[str, str]]] = {}
    singles: dict[int, str] = {}
    for name in seg_names:
        m = _NAME_RE.match(name)
        if not m:
            continue
        q, letter = int(m.group(1)), m.group(2)
        if q not in order:
            order.append(q)
        if letter:
            letters.setdefault(q, []).append((f"({letter})", name))
        else:
            singles[q] = name
    mcq = [(f"Q{q}", singles[q]) for q in order if q in singles and q not in letters]
    longs = [(q, letters[q]) for q in order if q in letters]
    return mcq, longs


# --------------------------------------------------------------------------- #
# the three views
# --------------------------------------------------------------------------- #
def write_paper_gallery(out_dir: str, dir_name: str, title: str,
                        seg_names: list[str], tags: dict[str, str]) -> str:
    mcq, longs = _group(seg_names)

    def cards(items):
        cells = [_figure(f"{name}.png", label,
                         tags.get(f"{dir_name}/{name}") or [], f"{title} {label}")
                 for label, name in items]
        return '<div class="grid">' + "".join(cells) + "</div>"

    nav, body = [], []
    if mcq:
        nav.append(f'<a href="#section-i">Q1–{mcq[-1][0]}</a>')
        body.append('<section id="section-i"><h2>Section I &middot; Multiple choice</h2>'
                    + cards(mcq) + "</section>")
    for q, items in longs:
        nav.append(f'<a href="#q{q}">Q{q}</a>')
        body.append(f'<section id="q{q}"><h2>Question {q}</h2>{cards(items)}</section>')
    if not body:
        body.append('<p class="empty">No questions detected for this paper.</p>')

    sub = ('<a href="../index.html">&larr; all papers</a> &middot; '
           f'{len(seg_names)} images &middot; click to zoom (&larr;/&rarr;, Esc)')
    doc = _doc(title, sub, "".join(nav), "".join(body), lightbox=True)
    path = Path(out_dir) / "index.html"
    path.write_text(doc, "utf-8")
    return str(path)


def write_by_question(root_dir: str, tags: dict[str, str]) -> str:
    root = Path(root_dir)
    by_q: dict[int, list[tuple[str, str, str, list]]] = {}
    for mf in _load_manifests(root):
        grouped: dict[int, list] = {}
        for name in mf["segments"]:
            m = _NAME_RE.match(name)
            if not m:
                continue
            q, letter = int(m.group(1)), m.group(2)
            label = f"({letter})" if letter else f"Q{q}"
            grouped.setdefault(q, []).append((label, name))
        for q, items in grouped.items():
            by_q.setdefault(q, []).append(
                (mf["title"], mf["dir"], mf.get("course") or "", items))

    nav, body = [], []
    for q in sorted(by_q):
        nav.append(f'<a href="#q{q}">Q{q}</a>')
        blocks = []
        for title, d, course, items in by_q[q]:
            cells = "".join(
                _figure(f"{d}/{name}.png", label, tags.get(f"{d}/{name}") or [],
                        f"{title} {label}", course) for label, name in items)
            blocks.append(f'<div class="paperrow"><h3>{html.escape(title)}</h3>'
                          f'<div class="grid">{cells}</div></div>')
        body.append(f'<section id="q{q}"><h2>Question {q}</h2>{"".join(blocks)}</section>')

    main = "".join(body) or '<p class="empty">No papers yet.</p>'
    sub = '<a href="index.html">&larr; all papers</a> &middot; click to zoom'
    doc = _doc("By question · all papers", sub, "".join(nav), main,
               lightbox=True, controls=_COURSE_BAR)
    path = root / "by-question.html"
    path.write_text(doc, "utf-8")
    return str(path)


def _topic_order() -> list[str]:
    seen: list[str] = []
    for course in TOPICS:
        for t in TOPICS[course]:
            if t not in seen:
                seen.append(t)
    if "other" in seen:
        seen.remove("other")
        seen.append("other")
    return seen


def write_by_topic(root_dir: str, tags: dict[str, str]) -> str:
    root = Path(root_dir)
    mans = _load_manifests(root)
    title_by_dir = {mf["dir"]: mf["title"] for mf in mans}
    course_by_dir = {mf["dir"]: (mf.get("course") or "") for mf in mans}

    # topic -> [(caption, src, all_topics, course)]
    by_topic: dict[str, list[tuple[str, str, list, str]]] = {}
    for key, topic_list in tags.items():
        d, _, name = key.partition("/")
        if not name or d not in title_by_dir:
            continue
        caption = f"{title_by_dir[d]} · {name}"
        for topic in topic_list:
            by_topic.setdefault(topic, []).append(
                (caption, f"{d}/{name}.png", topic_list, course_by_dir[d]))

    nav, body = [], []
    for topic in _topic_order():
        items = by_topic.get(topic)
        if not items:
            continue
        anchor = re.sub(r"[^a-z0-9]+", "-", topic.lower())
        nav.append(f'<a href="#{anchor}" style="border-color:{color(topic)}">'
                   f'{html.escape(topic)} (<span class="cnt">{len(items)}</span>)</a>')
        cells = "".join(_figure(src, cap.split(" · ")[0], tlist, cap, course)
                        for cap, src, tlist, course in sorted(items))
        body.append(f'<section id="{anchor}"><h2>{html.escape(topic)} '
                    f'&middot; <span class="cnt">{len(items)}</span></h2>'
                    f'<div class="grid">{cells}</div></section>')

    main = "".join(body) or ('<p class="empty">No topics tagged yet — run '
                             '<code>python tag.py</code>.</p>')
    sub = '<a href="index.html">&larr; all papers</a> &middot; grouped by topic'
    doc = _doc("By topic · all papers", sub, "".join(nav), main,
               lightbox=True, controls=_COURSE_BAR)
    path = root / "by-topic.html"
    path.write_text(doc, "utf-8")
    return str(path)


_ROOT_JS = """
const list=document.getElementById('papers');
let filter='all', sort='year';
function seton(sel,btn){document.querySelectorAll(sel).forEach(x=>x.classList.remove('on'));btn.classList.add('on');}
function apply(){
  const cards=[...list.querySelectorAll('.paper')];
  cards.forEach(c=>c.style.display=(filter==='all'||c.dataset.course===filter)?'':'none');
  const vis=cards.filter(c=>c.style.display!=='none');
  const byYear=(a,b)=>(b.dataset.year||'').localeCompare(a.dataset.year||'')||a.dataset.school.localeCompare(b.dataset.school);
  const bySchool=(a,b)=>a.dataset.school.localeCompare(b.dataset.school)||(b.dataset.year||'').localeCompare(a.dataset.year||'');
  vis.sort(sort==='year'?byYear:bySchool).forEach(c=>list.appendChild(c));
}
document.querySelectorAll('[data-f]').forEach(b=>b.onclick=()=>{filter=b.dataset.f;seton('[data-f]',b);apply();});
document.querySelectorAll('[data-s]').forEach(b=>b.onclick=()=>{sort=b.dataset.s;seton('[data-s]',b);apply();});
apply();
"""


_BROWSE_JS = """
const cards=[...document.querySelectorAll('#grid figure')];
let course='all', mode='and'; const sel=new Set();
function on(s,el){document.querySelectorAll(s).forEach(x=>x.classList.remove('on'));el.classList.add('on');}
function cmd(){
  const parts=['python export.py','--topics \"'+[...sel].join(',')+'\"'];
  if(mode==='and') parts.push('--match all');
  if(course!=='all') parts.push('--course '+course);
  parts.push('-o export.pdf');
  document.getElementById('cmd').textContent=parts.join(' ');}
function apply(){let n=0;cards.forEach(c=>{
  const cok=course==='all'||c.dataset.course===course;
  const cts=(c.dataset.topics||'').split('|');
  const tok=sel.size===0||(mode==='and'?[...sel].every(t=>cts.includes(t)):[...sel].some(t=>cts.includes(t)));
  const s=cok&&tok;c.classList.toggle('hide',!s);if(s)n++;});
  document.getElementById('count').textContent=n+' questions'+(sel.size?' · '+[...sel].join(mode==='and'?' AND ':' OR '):'');
  cmd();}
document.querySelectorAll('.cbtn').forEach(b=>b.onclick=()=>{course=b.dataset.c;on('.cbtn',b);apply();});
document.querySelectorAll('.mbtn').forEach(b=>b.onclick=()=>{mode=b.dataset.m;on('.mbtn',b);apply();});
document.querySelectorAll('.chips button').forEach(b=>b.onclick=()=>{const t=b.dataset.t;
  if(sel.has(t)){sel.delete(t);b.classList.remove('on');}else{sel.add(t);b.classList.add('on');}apply();});
const lb=document.getElementById('lb'),li=lb.querySelector('img'),lc=lb.querySelector('.cap');let idx=-1;
function vis(){return cards.filter(c=>!c.classList.contains('hide')).map(c=>c.querySelector('img'));}
function show(i){const v=vis();idx=(i+v.length)%v.length;li.src=v[idx].src;lc.textContent=v[idx].dataset.label||'';lb.style.display='flex';}
cards.forEach(c=>c.querySelector('img').addEventListener('click',()=>show(vis().indexOf(c.querySelector('img')))));
lb.addEventListener('click',()=>lb.style.display='none');
document.addEventListener('keydown',e=>{if(lb.style.display!=='flex')return;
  if(e.key==='Escape')lb.style.display='none';if(e.key==='ArrowRight')show(idx+1);if(e.key==='ArrowLeft')show(idx-1);});
apply();
"""


def write_browse(root_dir: str, tags: dict[str, list[str]]) -> str:
    """Flat list of every question (one card each) with a multi-tag chip filter.

    Pick several topic chips to show questions matching all of them (AND) or any
    of them (OR); combine with the course filter.
    """
    root = Path(root_dir)
    present: set[str] = set()
    cells = []
    for mf in _load_manifests(root):
        d, title, course = mf["dir"], mf["title"], mf.get("course") or ""
        for name in mf["segments"]:
            tl = tags.get(f"{d}/{name}") or ["other"]
            present.update(tl)
            cells.append(_figure(f"{d}/{name}.png", f"{title} · {name}", tl,
                                 f"{title} {name}", course))

    chips = "".join(
        f'<button data-t="{html.escape(t, quote=True)}" style="--c:{color(t)}">'
        f'{html.escape(t)}</button>'
        for t in _topic_order() if t in present)
    controls = (
        '<div class="coursebar"><span>Course:</span>'
        '<button class="cbtn on" data-c="all">All</button>'
        '<button class="cbtn" data-c="4U">4U</button>'
        '<button class="cbtn" data-c="3U">3U</button>'
        '<span>Match:</span>'
        '<button class="mbtn on" data-m="and">All tags</button>'
        '<button class="mbtn" data-m="or">Any tag</button></div>'
        f'<div class="chips">{chips}</div><div class="count" id="count"></div>'
        '<div class="export">Download these as a PDF &mdash; run in the project '
        'folder:<br><code id="cmd"></code></div>')

    doc = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Browse by tags</title><style>{_CSS}</style></head>
<body><header><h1>Browse &middot; filter by tags</h1>
<div class="sub"><a href="index.html">&larr; all papers</a> &middot; pick chips to
combine tags &middot; click an image to zoom</div>{controls}</header>
<main><div class="grid" id="grid">{''.join(cells)}</div></main>
<div id="lb"><img alt=""><div class="cap"></div></div>
<script>{_BROWSE_JS}</script></body></html>
"""
    path = root / "browse.html"
    path.write_text(doc, "utf-8")
    return str(path)


def write_root_index(root_dir: str) -> str:
    root = Path(root_dir)
    entries, courses = [], set()
    for mf in _load_manifests(root):
        d = mf["dir"]
        if not (root / d / "index.html").exists():
            continue
        n = len(mf["segments"])
        school = mf.get("school") or mf["title"]
        year = mf.get("year") or ""
        c = mf.get("course") or ""
        if c:
            courses.add(c)
        meta = " &middot; ".join(x for x in (year, c, f"{n} images") if x)
        entries.append(
            f'<a class="paper" data-course="{html.escape(c, quote=True)}" '
            f'data-year="{html.escape(year, quote=True)}" '
            f'data-school="{html.escape(school, quote=True)}" '
            f'href="{html.escape(d)}/index.html"><b>{html.escape(school)}</b> '
            f'<span class="n">&middot; {meta}</span></a>')

    fbtns = ('<button data-f="all" class="on">All</button>'
             + "".join(f'<button data-f="{c}">{c}</button>' for c in sorted(courses)))
    controls = (f'<div class="controls"><span>Course:</span>{fbtns}'
                '<span>Sort:</span><button data-s="year" class="on">Year</button>'
                '<button data-s="school">School</button></div>') if entries else ""
    papers = (f'{controls}<div id="papers">{"".join(entries)}</div>'
              if entries else '<p class="empty">No paper galleries yet.</p>')
    main = (
        '<a class="paper" href="by-question.html"><b>By question</b>'
        '<span class="n">&middot; compare the same question across papers</span></a>'
        '<a class="paper" href="by-topic.html"><b>By topic</b>'
        '<span class="n">&middot; all questions of one topic, across papers</span></a>'
        '<a class="paper" href="browse.html"><b>Browse by tags</b>'
        '<span class="n">&middot; filter by multiple topics (AND/OR) + course</span></a>'
        '<div style="height:16px"></div>' + papers)
    body = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Past papers</title><style>{_CSS}
.controls {{ display:flex; flex-wrap:wrap; align-items:center; gap:6px; margin-bottom:14px; }}
.controls span {{ color:var(--muted); font-size:13px; margin:0 2px 0 8px; }}
.controls button {{ font:13px inherit; cursor:pointer; background:#eef1f5; color:var(--ink);
  border:1px solid var(--line); border-radius:999px; padding:3px 11px; }}
.controls button.on {{ background:var(--accent); color:#fff; border-color:var(--accent); }}
</style></head>
<body><header><h1>Past papers</h1>
<div class="sub">{len(entries)} paper(s)</div></header>
<main>{main}</main>
<script>{_ROOT_JS}</script></body></html>
"""
    path = root / "index.html"
    path.write_text(body, "utf-8")
    return str(path)


def rebuild_all(root_dir: str) -> None:
    """Regenerate every gallery from the manifests + current tags."""
    root = Path(root_dir)
    tags = load_tags(root_dir)
    for mf in _load_manifests(root):
        write_paper_gallery(str(root / mf["dir"]), mf["dir"], mf["title"],
                            mf["segments"], tags)
    write_by_question(root_dir, tags)
    write_by_topic(root_dir, tags)
    write_browse(root_dir, tags)
    write_root_index(root_dir)
