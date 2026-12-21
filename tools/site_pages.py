#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""The site's own pages (home, /how-it-works, /why, /attacks): one template, four sources.

Each page is written in site-src/<name>.html: a meta comment, then the body as sections, each of
which carries data-part="why|what|how|faq" (the same shape on every page). This module renders
each source into a full page at the repository root (index.html for the home page) with the shared
head, header, footer and two JSON-LD blocks: a FAQPage read from the page's own FAQ, and a
SoftwareSourceCode graph naming the six repositories. tools/build_docs.py calls render_all();
tools/check_pages.py checks the result.

Source format:
    <!--meta
    {"title": "...", "description": "...", "path": "/why", "out": "why.html", "maxWords": 350, "nav": "why"}
    -->
    <section data-part="why" ...> ... </section>
    ...
    <section data-part="faq"> <details class="qa"><summary>Q?</summary><p>A.</p></details> ... </section>

NEUTRALITY: these pages are the standard's site. No product or business content; every sentence
and number follows aaif/project-proposals#80.
"""
from __future__ import annotations

import html
import json
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parent.parent
SRC = ROOT / "site-src"
ORIGIN = "https://agentactioncapsule.org"
# Order is the order of the sources' build and of /llms.txt's "Site" section.
PAGES = ["home", "how-it-works", "why", "attacks", "specs", "nist-agent-identity"]
PROPOSAL_URL = "https://github.com/aaif/project-proposals/issues/80"

# The six repositories of the proposal (aaif/project-proposals#80, "GitHub Repository URL") and the
# verb each serves there ("Four verbs, six repositories").
REPOS = [
    ("capsule-evidence", "Apache-2.0", "RECORD, ASK (the store library) and SHOW (a viewer)"),
    ("agent-action-capsule", "BSD-3-Clause", "ASK (the Evidence Request) and VERIFY (verifiers, conformance vectors)"),
    ("checkpointed-local-log", "BSD-3-Clause", "VERIFY (an append-only log whose signed checkpoints go to witnesses)"),
    ("scitt-cose", "Apache-2.0", "VERIFY (COSE receipts) and SHOW (a viewer)"),
    ("scitt-payload-binding", "BSD-3-Clause", "VERIFY (payload binding)"),
    ("capsule-anchor", "Apache-2.0", "VERIFY (a deployable SCITT Transparency Service that witnesses checkpoints)"),
]

META_RE = re.compile(r"\A<!--meta\s*(\{.*?\})\s*-->\s*", re.S)
QA_RE = re.compile(r'<details class="qa"[^>]*>\s*<summary>(.*?)</summary>(.*?)</details>', re.S)
TAG_RE = re.compile(r"<[^>]+>")


def text_of(fragment: str) -> str:
    """Plain text of an HTML fragment, whitespace collapsed."""
    return re.sub(r"\s+", " ", html.unescape(TAG_RE.sub(" ", fragment))).strip()


def load(name: str) -> tuple[dict, str]:
    raw = (SRC / f"{name}.html").read_text(encoding="utf-8")
    m = META_RE.match(raw)
    if not m:
        raise SystemExit(f"site-src/{name}.html: no <!--meta {{...}} --> block at the top")
    return json.loads(m.group(1)), raw[m.end():]


def faq_items(body: str) -> list[tuple[str, str]]:
    return [(text_of(q), text_of(a)) for q, a in QA_RE.findall(body)]


def json_ld(meta: dict, body: str) -> str:
    url = ORIGIN + meta["path"]
    faq = {
        "@context": "https://schema.org",
        "@type": "FAQPage",
        "url": url,
        "mainEntity": [{"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}}
                       for q, a in faq_items(body)],
    }
    code = {
        "@context": "https://schema.org",
        "@graph": [{
            "@type": "SoftwareSourceCode",
            "name": name,
            "codeRepository": f"https://github.com/action-state-group/{name}",
            "license": f"https://spdx.org/licenses/{lic}.html",
            "description": f"Agent Action Capsule: {role}.",
            "isPartOf": {"@type": "CreativeWork", "name": "Agent Action Capsule", "url": ORIGIN + "/"},
        } for name, lic, role in REPOS],
    }
    dump = lambda o: json.dumps(o, ensure_ascii=False, indent=1).replace("</", "<\\/")
    return (f'<script type="application/ld+json">\n{dump(faq)}\n</script>\n'
            f'<script type="application/ld+json">\n{dump(code)}\n</script>')


# The site's one palette and type (brand draft 1), used by these pages and, through tools/build_docs.py, by every
# chromed page. Ground #0B0E14, Capsule green #2BD4A4 (on dark), Deep green #0B8F6C (the mark and graphics on light).
# Deep green is 4.07:1 on white, under AA for body text, so text in green uses its darker shade #07614A (7.4:1),
# and grey text is #3A424E (10:1).
PALETTE = """
  :root{
    --ink:#0B0E14; --ink-2:#161B25; --paper:#FFFFFF; --paper-2:#EEF1EA;
    --line:#B4BAC1; --line-2:#2A313F;
    --muted:#3A424E; --muted-2:#3A424E;
    --brand:#0B8F6C; --capsule:#2BD4A4;
    --accent:#07614A; --accent-soft:#D8EFE6;
    --verify:#07614A; --verify-soft:#D8EFE6;
    --warn:#7A4600; --warn-soft:#FBF1E1;
    --sans:'Inter',system-ui,-apple-system,'Segoe UI',sans-serif;
    --display:'Space Grotesk','Inter',system-ui,sans-serif;
    --mono:'IBM Plex Mono',ui-monospace,SFMono-Regular,Menlo,monospace;
    --ease:cubic-bezier(.23,1,.32,1);
  }
  h1,h2,h3{font-family:var(--display);font-weight:700}"""

PAGE_CSS = PALETTE + """
  *{margin:0;padding:0;box-sizing:border-box}
  html{scroll-behavior:smooth}
  body{font-family:var(--sans);background:var(--paper);color:var(--ink);line-height:1.6;-webkit-font-smoothing:antialiased}
  a{color:inherit}
  .skip{position:absolute;left:8px;top:-48px;z-index:100;background:var(--ink);color:var(--paper);padding:9px 16px;border-radius:8px;text-decoration:none;transition:top 160ms var(--ease)}
  .skip:focus{top:8px}
  .wrap{max-width:1140px;margin:0 auto;padding:0 32px}
  code{font-family:var(--mono);font-size:.88em;background:var(--paper-2);border:1px solid var(--line);border-radius:5px;padding:1px 6px;overflow-wrap:anywhere}
  h1,h2,h3{text-wrap:balance} p,li{text-wrap:pretty}
  a.ln{color:var(--accent);text-decoration:none;font-weight:500}
  a.ln:hover{text-decoration:underline}

  /* page head: Why */
  .hero{padding:56px 0 48px;border-bottom:1px solid var(--line)}
  .hero-grid{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1.05fr);gap:48px;align-items:center}
  .hero.solo .hero-grid{grid-template-columns:minmax(0,1fr)}
  .hero h1{font-size:clamp(30px,4.4vw,50px);line-height:1.08;letter-spacing:-1.4px;font-weight:700;max-width:20ch}
  .hero .sub{font-size:clamp(16px,1.5vw,18.5px);color:var(--muted);max-width:52ch;margin:18px 0 0}
  .chiprow{display:flex;flex-wrap:wrap;align-items:center;gap:8px 12px;margin-top:16px}
  .chiprow .lbl{color:var(--muted);font-size:14px;font-weight:500;min-width:7.5em}
  .chips{display:flex;flex-wrap:wrap;gap:8px;list-style:none;margin:0;align-items:center}
  .chips li{font-family:var(--mono);font-size:13px;font-weight:600;letter-spacing:.5px;border:1.5px solid var(--ink);border-radius:999px;padding:4px 12px;background:#fff}
  .chips li.on{background:var(--accent);border-color:var(--accent);color:#fff}
  .chips.flow{gap:8px 22px}
  .chips.flow li{position:relative}
  .chips.flow li+li::before{content:"\\2192";position:absolute;left:-16px;top:50%;transform:translateY(-52%);color:var(--muted-2);font-weight:400}
  .ctas{display:flex;gap:12px;flex-wrap:wrap;margin-top:26px}
  .btn{display:inline-block;text-decoration:none;font-weight:600;font-size:15px;padding:11px 18px;border-radius:9px;border:1px solid var(--ink);transition:transform 160ms var(--ease),background-color 160ms var(--ease)}
  .btn:active{transform:scale(.97)}
  .btn.p{background:var(--ink);color:var(--paper)} .btn.p:hover{background:var(--ink-2)}
  .btn.s{background:transparent;color:var(--ink)} .btn.s:hover{background:var(--paper-2)}

  /* figures */
  figure.fig{margin:0;border:1px solid var(--line);border-radius:14px;background:#fff;padding:14px}
  figure.fig img{display:block;width:100%;height:auto}
  figure.fig figcaption{font-size:13.5px;color:var(--muted);margin-top:10px;max-width:64ch}
  .fig-wide{margin-top:26px}
  /* use-case cards, Sealed / Asked / Verified (/why #use-cases) */
  .cases{list-style:none;display:grid;grid-template-columns:repeat(auto-fit,minmax(300px,1fr));gap:16px;margin-top:22px}
  section.part .more{margin-top:18px}
  .cases>li{background:#fff;border:1.5px solid var(--line);border-radius:14px;padding:20px 20px 18px}
  section.part .cases h3{font-size:19px;line-height:1.3;margin:0 0 14px}
  .cases dl{display:grid;gap:10px;margin:0}
  .cases dl>div{border-left:3px solid var(--line);padding:2px 0 2px 12px}
  .cases dt{font-family:var(--mono);font-size:12px;font-weight:600;letter-spacing:1px;text-transform:uppercase;color:var(--muted)}
  .cases dd{margin:2px 0 0;font-size:15.5px;line-height:1.45}
  .cases dl>div:nth-child(1){border-color:var(--ink)} .cases dl>div:nth-child(1) dt{color:var(--ink)}
  .cases dl>div:nth-child(2){border-color:#6B7480}
  .cases dl>div:nth-child(3){border-color:var(--brand)} .cases dl>div:nth-child(3) dt{color:var(--accent)}
  @media(max-width:1000px){ .cases{grid-template-columns:minmax(0,1fr)} }
  @media(max-width:640px){ .cases>li{padding:16px 14px} }
  /* the four-verbs figure (2026-12-20): four panels across; stacked, and no wider than it reads, at 900px and under */
  .verbsfig{padding:18px}
  @media(max-width:900px){ .verbsfig{max-width:440px;margin-left:auto;margin-right:auto} }
  .panels{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1.35fr);gap:24px;margin-top:34px;align-items:stretch}
  .panel{border-radius:14px;padding:16px 18px 18px;margin:0}
  .panel img{display:block;width:100%;height:auto;margin-top:8px}
  @media(max-width:640px){.panel picture img{max-width:420px;margin-inline:auto}}
  .panel .plab{font-family:var(--mono);font-size:12.5px;font-weight:600;letter-spacing:1px;text-transform:uppercase}
  .panel figcaption{font-size:14.5px;margin-top:10px;max-width:60ch}
  .panel.bad{background:#FEF3F2;border:1.5px solid #F6D0CB} .panel.bad .plab{color:#B42318}
  .panel.good{background:#F1F8F4;border:1.5px solid #C4E3D3} .panel.good .plab{color:var(--verify)}
  .panel.good b{color:var(--verify)}
  .panel .pcap{font-size:14.5px;margin-top:10px;max-width:60ch}

  /* /nist-agent-identity (2026-12-21): the line naming where a reader came from, the quoted tenet, the split figure */
  .eyebrow{font-family:var(--mono);font-size:13px;font-weight:600;letter-spacing:.6px;text-transform:uppercase;color:var(--accent);margin:0 0 14px}
  .nist-hero h1{max-width:22ch}
  .nist-hero .hero-grid{grid-template-columns:minmax(0,.85fr) minmax(0,1.15fr);gap:40px}
  .nist-fig{padding:16px}
  blockquote.quote{margin:14px 0 10px;padding:4px 0 4px 18px;border-left:4px solid var(--brand);max-width:60ch}
  section.part blockquote.quote p{font-family:var(--display);font-size:clamp(19px,2vw,24px);line-height:1.35;font-weight:500;margin:0}
  section.part p.cite{font-size:14.5px;max-width:72ch}
  @media(max-width:960px){ .nist-hero .hero-grid{grid-template-columns:minmax(0,1fr);gap:22px} }
  @media(max-width:640px){ .nist-fig{padding:10px} }
  /* the tenet-10 notice links to this page, so it is hidden here; the post-quantum notice stays */
  body:has(.nist-hero) .site-banner[aria-label="Site notice: NIST agent identity"]{display:none}

  /* sections */
  section.part{padding:56px 0;border-bottom:1px solid var(--line)}
  section.part h2{font-size:clamp(23px,2.4vw,30px);letter-spacing:-0.5px;line-height:1.2;font-weight:700;margin-bottom:10px}
  section.part h3{font-size:17px;font-weight:600;margin:0 0 6px;letter-spacing:-0.2px}
  section.part p{max-width:66ch;margin-bottom:12px}
  .lead{font-size:17.5px;max-width:64ch}
  .muted{color:var(--muted)}
  .grid4{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:14px;list-style:none;margin-top:22px}
  .grid3{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:14px;list-style:none;margin-top:22px}
  .grid2{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:14px;list-style:none;margin-top:22px}
  .tile{border:1px solid var(--line);border-radius:12px;background:#fff;padding:16px 16px 14px;display:flex;flex-direction:column;gap:6px}
  .tile .k{font-family:var(--mono);font-size:13px;font-weight:600;letter-spacing:.8px;color:var(--accent)}
  .tile .d{font-size:15px}
  .tile .r{font-family:var(--mono);font-size:12px;color:var(--muted);margin-top:auto;padding-top:6px;overflow-wrap:anywhere}
  .tile.on{border-color:var(--accent);background:var(--accent-soft)}
  .tile svg{width:28px;height:28px;flex-shrink:0}
  .badges{display:flex;flex-wrap:wrap;gap:8px;list-style:none;margin:16px 0 0}
  .badges li{font-family:var(--mono);font-size:12.5px;border:1px solid var(--line);background:var(--paper-2);border-radius:6px;padding:3px 9px}
  .rows{list-style:none;margin-top:18px;border-top:1px solid var(--line);max-width:860px}
  .rows li{display:grid;grid-template-columns:minmax(150px,.9fr) minmax(0,2fr);gap:4px 20px;padding:11px 0;border-bottom:1px solid var(--line);font-size:15px;align-items:baseline}
  .rows li>:first-child{font-weight:600}
  .rows .muted{font-size:14px}
  /* a row of links, each a 44px target with its own space, so no padded area covers a neighbour (turn 5) */
  main p.linkrow{display:flex;flex-wrap:wrap;column-gap:28px;margin-top:6px}
  main p.linkrow a.ln{display:flex;align-items:center;min-height:44px;padding:0;margin:0}
  /* phones: each repository link in a tile or a row is its own 44px line (turn 5) */
  @media(max-width:860px){ .tile .r{display:flex;flex-direction:column;font-size:0} .tile .r a{display:flex;align-items:center;min-height:44px;font-size:13px} .rows li>a:first-child{display:flex;align-items:center;min-height:44px} }
  .not{list-style:none;margin-top:14px;display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:6px 28px;max-width:860px}
  .not li{padding-left:22px;position:relative;font-size:15px}
  .not li::before{content:"\\2715";position:absolute;left:0;color:var(--muted-2);font-size:13px;top:1px}
  .split{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:40px;align-items:start}
  .ans{border-left:3px solid var(--accent);padding-left:14px}
  .ans.ok{border-color:var(--verify)} .ans.warn{border-color:var(--warn)}
  pre.term{background:var(--ink);color:#E8ECF4;border-radius:12px;padding:16px 18px;overflow-x:auto;font-family:var(--mono);font-size:13px;line-height:1.65;margin:12px 0 0;white-space:pre}
  pre.term .ok{color:var(--capsule);font-weight:600} pre.term .c{color:#7E8AA0}
  pre.term code{background:none;border:0;padding:0;color:inherit;font-size:inherit;overflow-wrap:normal}
  /* home: the definition and the four-step sequence */
  .defs{display:grid;grid-template-columns:1fr 1fr;gap:18px;max-width:960px}
  .def{margin:0;padding:18px 20px;border-radius:12px;border:1px solid var(--line);background:#fff;font-size:17px;line-height:1.5}
  .def p{margin:0} .def .src{margin-top:8px;font-size:13px;color:var(--muted)}
  .def.ours{border-color:var(--brand);background:var(--accent-soft);font-weight:500}
  .steps{list-style:none;margin:0;padding:0;display:grid;grid-template-columns:1fr 1fr;gap:18px;counter-reset:st}
  .steps li{counter-increment:st}
  .steps figcaption{margin-top:8px;font-size:14.5px;color:var(--muted)}
  .steps figcaption::before{content:counter(st) ". ";font-family:var(--mono);color:var(--accent);font-weight:600}
  @media (max-width:720px){.defs,.steps{grid-template-columns:1fr}}

  /* attacks */
  .attack{padding:20px 0;border-top:1px solid var(--line);max-width:860px}
  .attack h3{margin-bottom:4px}
  /* vector lines (turn 6): one full-width item each, its link a 44px block; a path wraps only at a slash */
  .attack .vec{list-style:none;font-size:14px;color:var(--muted);margin-top:8px;border-top:1px solid var(--line)}
  .attack .vec li{padding:0 0 8px;border-bottom:1px solid var(--line)}
  .attack .vec a{display:flex;align-items:center;min-height:44px}
  .attack .vec code{font-size:12px;overflow-wrap:normal;word-break:normal}
  .attack .vec .seg{white-space:nowrap}
  .tag{display:inline-block;font-family:var(--mono);font-size:11.5px;letter-spacing:.5px;text-transform:uppercase;border-radius:5px;padding:1px 7px;margin-left:6px;vertical-align:2px}
  .tag.full{background:var(--verify-soft);color:var(--verify)}
  .tag.part{background:var(--warn-soft);color:var(--warn)}
  .tag.none{background:var(--paper-2);color:var(--muted)}

  /* specs */
  .dt{width:100%;border-collapse:collapse;font-size:14.5px;margin-top:14px;max-width:960px}
  .dt th,.dt td{text-align:left;padding:10px 12px 10px 0;border-bottom:1px solid var(--line);vertical-align:baseline}
  .dt th{font-family:var(--mono);font-size:12px;letter-spacing:.5px;text-transform:uppercase;color:var(--muted);font-weight:500}
  .dt td:first-child a{font-family:var(--mono);font-size:13px;overflow-wrap:anywhere}
  .dt td.m{color:var(--muted);white-space:nowrap}
  .tw{overflow-x:auto}
  /* phones (turn 6): each draft is a block, its name a 44px link that wraps only after a hyphen, then rev, date, short name */
  @media(max-width:640px){
    .tw:has(.dt){overflow:visible}
    .dt thead{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0)}
    .dt,.dt tbody,.dt tr{display:block;width:auto}
    .dt tr{border-bottom:1px solid var(--line);padding:0 0 10px}
    .dt td{display:inline;padding:0;border:0}
    .dt td:first-child{display:block}
    .dt td:first-child a{display:flex;align-items:center;min-height:44px;overflow-wrap:normal;word-break:normal}
    .dt td:nth-child(n+3)::before{content:" \\00B7  ";color:var(--muted)}
  }

  /* FAQ */
  .faq{max-width:780px;margin-top:14px;border-top:1px solid var(--line)}
  details.qa{border-bottom:1px solid var(--line)}
  details.qa summary{cursor:pointer;list-style:none;padding:14px 28px 14px 0;font-weight:600;font-size:16px;position:relative}
  details.qa summary::-webkit-details-marker{display:none}
  details.qa summary::after{content:"+";position:absolute;right:4px;top:12px;font-weight:400;font-size:20px;color:var(--muted)}
  details.qa[open] summary::after{content:"\\2212"}
  details.qa p{padding:0 0 14px;color:var(--muted);max-width:68ch}
  details.qa summary:focus-visible,a:focus-visible,.btn:focus-visible{outline:2px solid var(--accent);outline-offset:3px;border-radius:6px}

  @media(max-width:960px){
    .hero-grid,.split,.panels{grid-template-columns:minmax(0,1fr);gap:20px}
    .grid4{grid-template-columns:repeat(2,minmax(0,1fr))}
    .grid3{grid-template-columns:minmax(0,1fr)}
  }
  @media(max-width:640px){
    .wrap{padding:0 18px}
    .hero{padding:32px 0 36px}
    section.part{padding:40px 0}
    .grid2,.not{grid-template-columns:minmax(0,1fr)}
    .rows li{grid-template-columns:minmax(0,1fr)}
    .chips li{font-size:12px;padding:3px 10px}
    .chiprow{gap:6px 12px}
    .chiprow .lbl{width:100%;font-size:13px}
    .chips.flow{gap:6px 20px}
  }
  @media(max-width:400px){ .grid4{grid-template-columns:minmax(0,1fr)} }
  @media(prefers-reduced-motion:reduce){ *{transition:none!important;scroll-behavior:auto!important} }
"""

# Home only, added after PAGE_CSS on that page.
# Components moved off the home page in [aacorg-home-dedupe], with the values they had there: each is styled only on
# the page that now shows it (the walk-through of what RECORD seals on /how-it-works#compose, the repository cards
# on /specs#repositories).
COMPOSE_CSS = """
  .silos{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:12px;list-style:none;margin-top:18px}
  .silos li{background:#fff;border:1.5px solid var(--line);border-radius:12px;padding:13px 14px;font-weight:600;font-size:15px}
  .silos b{display:block;font-family:var(--mono);font-size:13px;letter-spacing:.8px;color:var(--accent)}
  .silos span{display:block;border:1.5px dashed #B42318;border-radius:8px;padding:7px 10px;margin-top:10px;font-size:13.5px;font-weight:500}
  .silos code{display:block;background:none;border:0;padding:0;color:#B42318;font-size:13px;font-weight:400}
  section.part .nojoin{max-width:none;text-align:center;color:#B42318;font-size:17px;font-weight:600;margin:10px 0 26px}
  .digest{display:grid;grid-template-columns:minmax(0,1.25fr) 84px minmax(0,1fr);align-items:center;margin-bottom:18px}
  .digest .act{background:#fff;border:1.5px solid var(--line);border-radius:14px;padding:16px 18px}
  .digest .act p{font-size:14.5px;color:var(--muted);margin-bottom:8px} .digest .act b{font-family:var(--mono);color:var(--accent)}
  .digest pre{font-family:var(--mono);font-size:13.5px;line-height:1.55;overflow-x:auto}
  .digest .arrow{text-align:center;font-family:var(--mono);font-size:12.5px;color:var(--muted);line-height:1.3}
  .digest .arrow span{display:block;font-size:26px;color:var(--ink)}
  .digest .ad{background:var(--ink);border-radius:14px;padding:20px 22px;color:#C9D2DC;font-size:14.5px}
  .digest .ad p{margin:0} .digest .ad .t{font-family:var(--mono);font-size:12.5px;font-weight:600;letter-spacing:1px;text-transform:uppercase;color:var(--capsule)}
  .digest .ad .h{font-family:var(--mono);font-size:24px;font-weight:600;color:#fff;margin:2px 0 6px}
  .steps.from2{counter-reset:st 1}
  .steps.from2 .fig{height:100%;display:flex;flex-direction:column}
  .steps.from2 figcaption{order:-1;margin:0 0 10px;font-size:15px;font-weight:500;color:var(--ink);max-width:none}
  #model-asks .badges+p{margin-top:14px}
  section.part .slot{margin:18px 0 0;max-width:none;background:var(--accent);color:#fff;border-radius:12px;padding:16px 20px;font-size:17px}
  @media(max-width:1000px){ .silos{grid-template-columns:repeat(2,minmax(0,1fr))} }
  @media(max-width:640px){
    .silos{gap:8px} .silos li{padding:11px 10px;font-size:14px} .silos span{padding:6px 8px}
    .digest{grid-template-columns:minmax(0,1fr);gap:8px}
    .digest .act{padding:14px} .digest pre{font-size:13px}
    .digest .arrow span{display:inline-block;transform:rotate(90deg);margin-right:10px;font-size:20px;vertical-align:-3px}
  }
"""

REPOS_CSS = """
  .repos{list-style:none;display:grid;grid-template-columns:repeat(6,minmax(0,1fr));gap:14px;margin-top:18px}
  .repos li{grid-column:span 2}
  .repo{display:grid;grid-template-columns:auto 1fr;gap:4px 9px;align-content:start;align-items:center;height:100%;background:#fff;border:1.5px solid var(--line);border-radius:12px;padding:16px 18px;text-decoration:none;transition:border-color 160ms var(--ease)}
  .repo:hover{border-color:var(--brand)}
  .repo svg{fill:var(--muted)}
  section.part .repo h3{font-family:var(--mono);font-size:15px;margin:0;color:var(--accent);letter-spacing:0;overflow-wrap:anywhere}
  .repo .d{grid-column:1/-1;font-size:15.5px;color:var(--muted);line-height:1.5;margin:2px 0 8px}
  .langs-dot{grid-column:1/-1;list-style:none;display:flex;flex-wrap:wrap;gap:4px 14px;font-size:13px;color:var(--muted)}
  .langs-dot i{display:inline-block;width:10px;height:10px;border-radius:50%;margin-right:5px;vertical-align:-1px}
  .repo .lic{grid-column:1/-1;font-size:13px;color:var(--muted)}
  @media(max-width:1000px){ .repos li{grid-column:span 3} }
  @media(max-width:640px){ .repos li{grid-column:1/-1} }
"""

PAGE_EXTRA_CSS = {"how-it-works": COMPOSE_CSS, "specs": REPOS_CSS}

HOME_CSS = """
  .home-hero{padding:34px 0 40px}
  .home-hero .hero-grid{grid-template-columns:minmax(0,1fr) minmax(0,1.12fr);gap:40px}
  .home-hero h1{font-size:clamp(32px,3.7vw,46px);letter-spacing:-1.2px}
  .home-hero .sub{font-size:17px;line-height:1.5;margin-top:14px}
  .home-hero .ctas{margin-top:20px;gap:10px}
  .home-hero .badges{margin-top:18px}
  .home-hero .badges li{background:#fff;font-size:12px}
  .home-hero .panel{padding:14px 14px 16px}
  .kick{display:inline-block;font-size:13px;font-weight:600;color:var(--accent);background:var(--accent-soft);border:1px solid #B5E0D2;border-radius:999px;padding:3px 12px;margin-bottom:12px}
  section.part .eyebrow{font-family:var(--mono);font-size:12.5px;font-weight:600;letter-spacing:1.4px;text-transform:uppercase;color:var(--accent);margin-bottom:8px}
  section.part .lede{color:var(--muted);font-size:16.5px;max-width:76ch;margin-bottom:22px}
  .lede b{color:var(--ink)}
  #start,#protocol,#where,#how,#existing,#involved,#faq{scroll-margin-top:58px}

  /* getting started: one tab per harness; with no script every panel is shown, under its own heading */
  .start{background:#F1F4EF}
  .ev{color:var(--brand)}
  .tabs{display:flex;flex-wrap:wrap;gap:6px}
  html:not(.js) .tabs{display:none}
  .tabs button{font-family:var(--mono);font-size:13.5px;font-weight:600;color:#454D5A;background:#E1E6DD;border:0;border-radius:10px 10px 0 0;padding:11px 16px;cursor:pointer;transition:background-color 160ms var(--ease)}
  .tabs button:hover{background:#D3DACE;color:var(--ink)}
  .tabs button[aria-selected=true]{background:var(--ink);color:#fff}
  .harness button:focus-visible,.harness pre:focus-visible{outline:2px solid var(--brand);outline-offset:2px}
  .tpanel{display:grid;grid-template-columns:minmax(0,1.75fr) minmax(0,1fr);gap:18px;background:var(--ink);color:#E8ECF4;border-radius:14px;padding:20px}
  html.js .tpanel{display:none;border-radius:0 14px 14px 14px}
  html.js .tpanel.on{display:grid}
  html:not(.js) .tpanel{margin-bottom:14px}
  .tpanel .ph{grid-column:1/-1;margin:0}
  html.js .tpanel .ph{display:none}
  .tpanel p{margin:0}
  section.part .tpanel .st{font-size:13.5px;color:#B7C0CD;margin:16px 0 8px;padding-right:72px}
  section.part .tpanel .st:first-child{margin-top:0}
  .st b{display:inline-block;font-family:var(--mono);font-size:12px;color:var(--ink);background:var(--capsule);border-radius:5px;padding:0 7px;margin-right:6px}
  .tpanel pre.term{margin:0;background:#141A24;border:1px solid #232C3A;border-radius:10px;padding:12px 14px;font-size:12.5px;line-height:1.6}
  section.part .tpanel .from{font-size:12.5px;color:#97A2B3;margin:12px 0 0;max-width:none}
  .tpanel a.ln{color:var(--capsule)}
  .tpanel a:focus-visible{outline-color:var(--capsule)}
  .cp{position:relative}
  .cp button{position:absolute;top:-31px;right:0;font-family:var(--sans);font-size:12px;font-weight:600;color:#DCE3EC;background:#252F3E;border:1px solid #3A4658;border-radius:6px;padding:3px 9px;cursor:pointer}
  .cp button:hover{background:#334054}
  .tside{display:flex;flex-direction:column;gap:12px}
  .tk{background:#16202B;border-radius:10px;padding:14px 15px;font-size:14px;line-height:1.5;color:#C9D2DC}
  .tk h4{font-family:var(--mono);font-size:12px;letter-spacing:1px;text-transform:uppercase;font-weight:600;color:var(--capsule);margin-bottom:6px}
  section.part .tk p{margin:0}
  section.part .tk p+p{margin-top:8px}
  .tk pre.term{margin-top:10px}
  .tk code{white-space:nowrap;background:#0B0E14;border-color:#2C3846;color:#E8ECF4}
  .tk .term code{background:none;white-space:inherit}
  .tk .cp pre.term{white-space:pre-wrap;overflow-wrap:anywhere}
  .hn{display:flex;flex-wrap:wrap;gap:6px;list-style:none;margin-top:8px}
  .hn a{display:block;font-size:12.5px;color:#E8ECF4;text-decoration:none;border:1px solid #33404F;border-radius:999px;padding:2px 10px}
  .hn a:hover{border-color:var(--capsule);color:var(--capsule)}
  .pkgs{display:grid;grid-template-columns:212px 1fr 232px 1fr;gap:12px;list-style:none;margin-top:14px}
  .pkgs li{background:#fff;border:1px solid var(--line);border-radius:10px;padding:11px 14px}
  .pkgs a{display:block;font-weight:600;font-size:14.5px;text-decoration:none;margin-bottom:2px}
  .pkgs a:hover{color:var(--accent);text-decoration:underline}
  .pkgs code{display:block;background:none;border:0;padding:0;font-size:12.5px;line-height:1.5}
  section.part .pkgnote{font-size:13px;color:var(--muted);margin:10px 0 0;max-width:none}

  /* the protocol */
  #evidence{margin-top:20px;scroll-margin-top:80px}
  #evidence .defs{margin-top:10px;max-width:none}
  /* onward lines: what moved off this page, and where it went; the old section ids sit on the lines */
  #protocol figure.verbsfig{margin-top:24px}
  /* #how without its figure: the line beside "What it is not", both on one row */
  #how .wrap>.howcol{align-self:center}
  section.part .howcol p{margin-top:6px}
  .onward{list-style:none;margin-top:26px;border-top:1.5px solid var(--line)}
  .onward li{display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:4px 20px;padding:12px 0;border-bottom:1.5px solid var(--line);scroll-margin-top:58px}
  .onward b{font-size:17px;font-weight:600}
  .onward a.ln{display:inline-flex;align-items:center;min-height:44px;font-size:16px;white-space:nowrap}
  .plab{font-family:var(--mono);font-size:12.5px;font-weight:600;letter-spacing:1px;text-transform:uppercase}
  figure.fig .plab{color:var(--ink);font-size:12.5px;margin:0 0 12px}

  .cards5{list-style:none;display:grid;grid-template-columns:repeat(5,minmax(0,1fr));gap:12px;margin-top:16px}
  .contrib a:hover{border-color:var(--brand)}
  .cards5 .card{background:#fff;border:1px solid var(--line);border-radius:12px;padding:15px 16px;font-size:14px;line-height:1.5}
  .cards5 .card>a{display:block;font-weight:600;font-size:15.5px;margin-bottom:4px}
  .cards5 .disc{display:block;margin-top:8px;font-size:13px;color:var(--warn)}
  .contrib{list-style:none;display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:14px}
  .contrib a{display:block;height:100%;background:var(--ink);color:#fff;border:1px solid var(--ink);border-radius:12px;padding:18px;text-decoration:none;transition:border-color 160ms var(--ease)}
  .contrib a b{display:block;font-size:16.5px;margin-bottom:4px}
  .contrib a b::after{content:" \\2192";color:var(--capsule)}
  .contrib span{font-size:14.5px;color:#B7C0CD;line-height:1.5;display:block}

  @media(max-width:1000px){
    .home-hero .hero-grid{grid-template-columns:minmax(0,1fr);gap:22px}
    .home-hero .panel{max-width:680px}
    .tpanel{grid-template-columns:minmax(0,1fr)}
    .pkgs,.contrib{grid-template-columns:repeat(2,minmax(0,1fr))}
    .cards5{grid-template-columns:repeat(2,minmax(0,1fr))}
  }
  @media(max-width:640px){
    .home-hero{padding:22px 0 32px}
    .home-hero .plab{font-size:11px;letter-spacing:.4px}
    .home-hero .ctas .btn{padding:10px 14px;font-size:14.5px}
    .tabs{margin-bottom:8px} .tabs button{border-radius:999px;font-size:12.5px;padding:9px 13px}
    html.js .tpanel,.tpanel{border-radius:12px;padding:14px 12px}
    .tpanel pre.term{font-size:12px}
    .pkgs,.cards5,.contrib{grid-template-columns:minmax(0,1fr)}
  }
  /* Contrast and rhythm (2026-12-15): white, black, tint and green bands in turn, so no divider lines.
     The mascot stands on the hero figure and again on the closing band, facing the copy (brand draft 1: never in
     place of the mark, which stays in the nav). */
  .ev{color:#087A5B}
  .home-hero{padding:52px 0 64px;border-bottom:0}
  .home-hero .hero-grid{grid-template-columns:minmax(0,1fr) minmax(0,1.06fr);gap:26px 48px}
  .headline{grid-column:1/-1}
  .home-hero h1{font-size:clamp(32px,5.3vw,74px);line-height:1.02;letter-spacing:-.04em;max-width:none}
  .home-hero h1 .ev{display:block}
  .home-hero .sub{font-size:18.5px;color:#252C37;margin-top:0}
  .home-hero .btn{font-size:17px;padding:14px 24px;border-width:2px}
  .home-hero .badges li{border-color:#6B7480;font-weight:500}
  .kick{border-color:var(--accent);font-size:14px}
  .stage{position:relative}
  .home-hero .panel{border:2px solid var(--accent);background:#EAF6F0;padding:18px}
  .mascot{position:absolute;bottom:100%;right:20px;margin:0}
  .mascot svg{display:block;width:230px;height:auto;margin-bottom:-12px}
  .mascot figcaption{position:absolute;right:216px;bottom:10px;white-space:nowrap;font-family:var(--mono);font-size:13px;color:#252C37}
  section.part{padding:76px 0;border-bottom:0}
  section.part h2{font-size:clamp(28px,3.2vw,42px);letter-spacing:-.028em;line-height:1.1;margin-bottom:14px}
  section.part .lede{font-size:18px}
  section.part .eyebrow{font-size:13.5px}
  #start{background:var(--ink);color:#fff}
  #start .eyebrow,#start .ev{color:var(--capsule)}
  section.part#start .lede,section.part#start .pkgnote{color:#D5DCE5}
  #start .pkgs{margin:0} #start .pkgs li{border:0;color:var(--ink)}
  #start .harness{margin-top:30px}
  .tabs button{background:#2A3444;color:#E8ECF4}
  .tabs button:hover{background:#3B475A;color:#fff}
  .tabs button[aria-selected=true]{background:var(--capsule);color:var(--ink)}
  .tpanel{background:#151B26;border:1px solid #3B475A}
  .tpanel pre.term{background:var(--ink);border-color:#3B475A}
  section.part .tpanel .st{color:#E8ECF4;font-size:15px}
  section.part .tpanel .from{color:#C3CCD8}
  .tk{background:#202A39;color:#E8ECF4} .hn a{border-color:#66758A}
  #protocol,#where{background:var(--paper-2)}
  .def,.cards5 .card,figure.fig{border-width:1.5px}
  .cards5 .card{font-size:15.5px}
  #how .wrap{display:grid;grid-template-columns:minmax(0,1.1fr) minmax(0,1fr);gap:16px 48px;align-items:start}
  #how .wrap>*{grid-column:1;margin:0}
  #how .wrap>.notcol{grid-column:2;grid-row:1;background:var(--ink);color:#fff;border-radius:16px;padding:28px 32px 32px}
  section.part .notcol h3{font-size:24px;margin-bottom:8px}
  .notcol .not{grid-template-columns:minmax(0,1fr);gap:13px} .notcol .not li{font-size:18px;padding-left:30px}
  .notcol .not li::before{color:#FF8D7A;font-size:17px;font-weight:700}
  section.part#faq{padding-bottom:0}
  .faqgrid{display:grid;grid-template-columns:minmax(0,1.15fr) minmax(0,1fr);gap:56px}
  .faqgrid>div{padding-bottom:76px}
  .faqgrid aside{display:flex;flex-direction:column}
  section.part .faqgrid aside h2{font-size:26px;letter-spacing:-.5px}
  .perch{display:block;width:230px;height:auto;margin:auto 0 -1px;align-self:flex-end}
  details.qa summary{font-size:18px}
  #involved{background:var(--accent);color:#fff}
  #involved .eyebrow{color:#8FF0D0} section.part#involved .lede{color:#fff}
  .contrib a{border:0} .contrib span{color:#E1E7EE}
  #involved a:focus-visible{outline-color:#fff}
  #involved+footer,main:has(#involved)+footer{border-top:0}
  @media(max-width:1000px){
    .home-hero .hero-grid,#how .wrap,.faqgrid{grid-template-columns:minmax(0,1fr)}
    #how .wrap>.notcol{grid-column:1;grid-row:auto}
    .stage{max-width:680px;margin-top:150px}
    .faqgrid{gap:0} .faqgrid>div{padding-bottom:32px}
    .perch{margin-top:20px}
  }
  @media(max-width:640px){
    .home-hero{padding:24px 0 36px}
    .home-hero .ctas .btn{font-size:16px;padding:12px 18px}
    .stage{margin-top:92px}
    .home-hero .panel{padding:14px 12px}
    .mascot{right:6px} .mascot svg{width:150px;margin-bottom:-8px} .mascot figcaption{right:146px;bottom:8px;font-size:12px}
    section.part{padding:48px 0}
    #how .wrap>.notcol{padding:22px 20px 24px}
    .perch{width:160px}
  }
  /* Hill-climb turn 1 (2026-12-20): the problem stated in the first screen, above the fix (aaif/project-proposals#80,
     Project Description), and every control at least 44 px on a phone. */
  .home-hero .prob{font-size:18.5px;line-height:1.5;color:var(--ink);max-width:52ch;margin:0 0 14px;padding:0 0 14px;border-bottom:1.5px solid var(--line)}
  .home-hero .lbl{display:block;font-family:var(--mono);font-size:12.5px;font-weight:600;letter-spacing:1.2px;text-transform:uppercase;margin-bottom:4px}
  .home-hero .prob .lbl{color:#B42318}
  .home-hero .sub .lbl{color:var(--accent)}
  .tabs button{min-height:44px}
  @media(max-width:640px){
    .kick{font-size:12px;padding:3px 10px}
    .home-hero .prob,.home-hero .sub{font-size:17px}
    .pkgs a{display:flex;align-items:center;min-height:44px;margin:-6px 0 0}
    section.part .tpanel .st{padding-right:76px;margin-bottom:12px}
    .cp button{top:-50px;min-height:44px;min-width:60px}
    .hn{gap:8px}
    .hn a{display:flex;align-items:center;min-height:44px;padding:0 14px;font-size:13.5px}
    .cards5 .card>a{display:flex;align-items:center;min-height:44px;margin:-10px 0 0}
  }
  /* Hill-climb turn 2 (2026-12-20): a three-step start (install, seal, verify) ahead of the harness tabs; a visible
     path for AI agents (llms.txt, this page as Markdown, the skill); six repositories (aaif/project-proposals#80). */
  .vh{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0);white-space:nowrap}
  .home-hero .agents{display:flex;flex-wrap:wrap;align-items:center;gap:8px;margin:16px 0 0;max-width:none}
  .home-hero .agents .lbl{width:100%;color:var(--muted);margin:0}
  .agents a{display:inline-flex;align-items:center;min-height:36px;padding:0 12px;font-family:var(--mono);font-size:13px;font-weight:600;color:var(--accent);background:var(--accent-soft);border:1.5px solid var(--accent);border-radius:8px;text-decoration:none}
  .agents a:hover{background:#C5E8DA}
  .three{list-style:none;display:grid;grid-template-columns:minmax(0,1fr);gap:18px;margin-top:6px}
  .three>li{position:relative;background:#151B26;border:1px solid #3B475A;border-radius:14px;padding:18px 20px;display:flex;flex-direction:column;gap:12px;min-width:0}
  .three>li+li::before{content:"";position:absolute;left:33px;top:-19px;width:2px;height:18px;background:var(--capsule)}
  section.part .three h3{font-size:19px;color:#fff;margin:0;display:flex;align-items:center;gap:10px}
  #start .three .pkgs{margin:0}
  #start .three .pkgs code{overflow-wrap:anywhere}
  section.part .three .pkgnote,section.part .three .from{font-size:13.5px;color:#C3CCD8;margin:0;max-width:none}
  .three .from code{background:#0B0E14;border-color:#3B475A;color:#E8ECF4;white-space:nowrap}
  .three .from a.ln{color:var(--capsule)}
  .three pre.term{margin:0;background:var(--ink);border:1px solid #3B475A;border-radius:10px;padding:12px 14px;font-size:12px;line-height:1.6}
  .three .cp button{top:-38px}
  .three .s3 pre.term{white-space:pre-wrap;overflow-wrap:anywhere}
  section.part .orh{font-size:20px;color:#fff;margin:40px 0 14px}
  #start .harness{margin-top:0}
  @media(max-width:640px){
    .agents a{min-height:44px}
    .three>li{padding:14px 12px}
    .three>li+li::before{left:25px}
    .three .cp button{top:-50px}
  }
  /* Hill-climb turn 3 (2026-12-20): one Python path (numbers drawn by CSS, so the Markdown twin reads "1. Install"),
     the other languages folded away, Copy on every install line, and no silently clipped code: a visible scrollbar,
     plus a fade and a "scroll" cue while a line runs past the edge. */
  .three{counter-reset:step}
  .three>li{counter-increment:step}
  section.part .three h3::before{content:counter(step);display:inline-grid;place-items:center;width:28px;height:28px;flex-shrink:0;font-family:var(--mono);font-size:14px;color:var(--ink);background:var(--capsule);border-radius:7px}
  section.part .orh.py{margin:6px 0 14px}
  .three details.other summary{cursor:pointer;display:flex;align-items:center;min-height:44px;font-size:14px;font-weight:600;color:#E8ECF4}
  .three details.other summary{list-style:none;gap:8px}
  .three details.other summary::-webkit-details-marker{display:none}
  .three details.other summary::before{content:"+";display:inline-grid;place-items:center;width:20px;height:20px;border:1.5px solid #66758A;border-radius:5px;font-family:var(--mono);font-size:14px;line-height:1;color:var(--capsule)}
  .three details.other[open] summary::before{content:"\\2212"}
  .three details.other summary:focus-visible{outline:2px solid var(--capsule);outline-offset:2px;border-radius:6px}
  #start .three .pkgs{grid-template-columns:repeat(3,minmax(0,1fr));margin:4px 0 0}
  .three details.other .pkgnote{margin-top:10px}
  #start .pkgs li{position:relative;padding-right:68px}
  .pkgs .cpk{position:absolute;top:8px;right:8px;min-height:32px;font-size:12px;font-weight:600;color:var(--ink);background:var(--paper-2);border:1px solid var(--line);border-radius:6px;padding:0 10px;cursor:pointer}
  .pkgs .cpk:hover{background:#DDE3DA}
  #start pre.term{scrollbar-width:thin;scrollbar-color:#66758A #1C2430}
  #start pre.term::-webkit-scrollbar{height:10px}
  #start pre.term::-webkit-scrollbar-track{background:#1C2430;border-radius:0 0 10px 10px}
  #start pre.term::-webkit-scrollbar-thumb{background:#66758A;border-radius:6px;border:2px solid #1C2430}
  .cp.ovf:not(.end)::before{content:"";position:absolute;top:1px;right:1px;height:calc(100% - 28px);width:56px;border-radius:0 10px 10px 0;background:linear-gradient(90deg,rgba(11,14,20,0),var(--ink) 75%);pointer-events:none;z-index:1}
  .cp .sh{display:none}
  section.part .cp.ovf .sh{display:block;margin:6px 0 0;max-width:none;text-align:right;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;font-family:var(--mono);font-size:12px;line-height:20px;color:#9FE8CF}
  section.part .cp.ovf .sh::after{content:" \\2192"}
  @media(max-width:1000px){ #start .three .pkgs{grid-template-columns:minmax(0,1fr)} }
  /* the hero ends cleanly at the fold: the agent row fully inside the first screen at 1280x800 and 393x852 */
  .home-hero{padding-top:36px}
  .home-hero .hero-grid{row-gap:18px}
  .kick{margin-bottom:8px}
  .home-hero .prob{margin-bottom:10px;padding-bottom:10px}
  .home-hero .lbl{margin-bottom:2px}
  .home-hero .ctas{margin-top:16px}
  .home-hero .agents{margin-top:14px}
  .home-hero .badges{margin-top:30px}
  /* Hill-climb turn 4 (2026-12-20): use cases as cards (sealed, asked, verified) and a comparison table, both from
     aaif/project-proposals#80; the ASK figure keeps its closing line, now beside it. */
  #compare .tw{margin-top:22px;border:1.5px solid var(--line);border-radius:14px;background:#fff}
  .cmp{width:100%;border-collapse:collapse;font-size:15.5px}
  .cmp th,.cmp td{text-align:left;vertical-align:top;padding:14px 18px;border-bottom:1px solid var(--line)}
  .cmp thead th{font-family:var(--mono);font-size:12px;font-weight:600;letter-spacing:1px;text-transform:uppercase;color:var(--muted);background:var(--paper-2)}
  .cmp thead th:first-child{border-radius:13px 0 0 0} .cmp thead th:last-child{border-radius:0 13px 0 0}
  .cmp tbody th{font-weight:600;width:28%}
  .cmp td:last-child{color:#7A2E22}
  .cmp tr.us th,.cmp tr.us td{background:var(--accent-soft);border-bottom:0}
  .cmp tr.us th{color:var(--accent);border-radius:0 0 0 13px} .cmp tr.us td:last-child{color:var(--ink);border-radius:0 0 13px 0}
  @media(max-width:640px){
    #compare .tw{border:0;background:none}
    .cmp,.cmp tbody,.cmp tr,.cmp th,.cmp td{display:block;width:auto}
    .cmp thead{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0)}
    .cmp tr{background:#fff;border:1.5px solid var(--line);border-radius:12px;margin-bottom:10px;overflow:hidden}
    .cmp tbody th{width:auto;padding:12px 14px 4px;border:0}
    .cmp td{padding:4px 14px 10px;border:0}
    .cmp td::before{content:attr(data-label);display:block;font-family:var(--mono);font-size:11.5px;font-weight:600;letter-spacing:.8px;text-transform:uppercase;color:var(--muted)}
    .cmp tr.us{border-color:var(--brand)}
    .cmp tr.us th,.cmp tr.us td:last-child{border-radius:0}
  }
  @media(max-width:640px){ .pkgs .cpk{min-height:44px;min-width:56px;top:50%;transform:translateY(-50%)} .home-hero .badges{margin-top:42px} }
"""

HEAD = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>{title}</title>
<meta name="description" content="{desc}">
<link rel="canonical" href="{url}">
<link rel="alternate" type="text/markdown" href="{twin}">
<meta property="og:type" content="website">
<meta property="og:site_name" content="Agent Action Capsule">
<meta property="og:title" content="{title}">
<meta property="og:description" content="{desc}">
<meta property="og:url" content="{url}">
<meta property="og:image" content="https://agentactioncapsule.org/og-image.png">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="{title}">
<meta name="twitter:description" content="{desc}">
<meta name="twitter:image" content="https://agentactioncapsule.org/og-image.png">
<meta name="theme-color" content="#0B0E14">
<link rel="icon" href="/favicon.ico" sizes="any">
<link rel="icon" type="image/png" sizes="32x32" href="/favicon-32.png">
<link rel="apple-touch-icon" href="/apple-touch-icon.png">
<link rel="stylesheet" href="/fonts/fonts.css">
<style>{css}</style>
{ld}
{chrome_head}
</head>
<body>
<!-- Generated by tools/build_docs.py from site-src/{name}.html: edit the source, not this file. -->
<a class="skip" href="#main">Skip to content</a>
{banner}
{nav}
<main id="main">
{body}
</main>
{footer}
{chrome_js}
</body>
</html>
"""


def twin_path(meta: dict) -> str:
    return "/index.md" if meta["path"] == "/" else meta["path"] + ".md"


def render(name: str, chrome: dict) -> tuple[str, str]:
    """(output file relative to the repository root, the page's HTML)."""
    meta, body = load(name)
    # data blocks the build computes (the drafts table, read from the Datatracker snapshot)
    body = re.sub(r"<!--data:([a-z-]+)-->", lambda m: chrome["data"][m.group(1)], body)
    page = HEAD.format(
        title=html.escape(meta["title"], quote=True), desc=html.escape(meta["description"], quote=True),
        url=ORIGIN + meta["path"], twin=ORIGIN + twin_path(meta), css=PAGE_CSS + (HOME_CSS if name == "home" else "") + PAGE_EXTRA_CSS.get(name, ""), ld=json_ld(meta, body),
        name=name, body=body.strip(), **{k: v(meta) if callable(v) else v for k, v in chrome.items() if k != "data"},
    )
    return meta["out"], page


def render_all(chrome: dict) -> list[str]:
    outs = []
    for name in PAGES:
        out, page = render(name, chrome)
        (ROOT / out).write_text(page, encoding="utf-8")
        outs.append(out)
    return outs
