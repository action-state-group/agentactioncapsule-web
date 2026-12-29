#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Generate the agentactioncapsule.org pages that sit outside the Nextra docs build.

The docs themselves are MDX in docs-site/ (Nextra), built into /docs/ at image build time. This
generator keeps the rest in the same neutral design family (ink/paper/indigo, Inter + IBM Plex
Mono) and keeps their shared chrome (tokens, nav, footer, sidebar) DRY at authoring time: the home
page, /ip, the extension and profile pages, and the in-page bundle verifier, which stays a
self-contained page because its Content-Security-Policy blocks every network connection. It also
refreshes data/datatracker.json, which the docs' specification tables and draft pages read.

Run:  python3 tools/build_docs.py            (reads draft revisions/status and the drafts that cite
                                              the family from the IETF Datatracker)
      python3 tools/build_docs.py --offline  (reuses data/datatracker.json from the last run)
Out:  docs/verify-a-capsule.html, plus the chrome and data blocks spliced into the hand-written pages

NEUTRALITY: these pages are neutral substrate only. No product or business content.
Standards status is stated honestly
(individual Internet-Draft; SCITT Architecture = RFC 9943; COSE Receipts = RFC 9942,
published; the CCF receipt profile is still an Internet-Draft).
"""
from __future__ import annotations

import datetime
import html
import json
import pathlib
import re
import sys
import urllib.error
import urllib.request

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import site_pages  # noqa: E402  (tools/site_pages.py)

OUT = pathlib.Path(__file__).resolve().parent.parent / "docs"

ORG_URL = "https://github.com/action-state-group"
ANCHOR_URL = "https://witness.agentactioncapsule.org"
VERIFY_URL = "https://verify.agentactioncapsule.org"
CPB_SITE_URL = "https://canonicalpayloadbinding.org/"
IP_URL = "/ip"
PROPOSAL_URL = "https://github.com/aaif/project-proposals/issues/80"

# The quickstart is capsule-evidence's, so it points into that library's own docs. Every other page is
# implementation-independent and points to the Implementations page instead.
CE_DOCS = "https://github.com/action-state-group/capsule-evidence/blob/main/docs"
GO_DEEPER = {
    "quickstart": [("Tutorial: your first capsule", f"{CE_DOCS}/tutorials/01-your-first-capsule.md"),
                   ("Confirming &amp; chaining", f"{CE_DOCS}/tutorials/02-confirming-and-chaining.md")],
}


def go_deeper_html(slug: str) -> str:
    items = GO_DEEPER.get(slug)
    if not items:
        return ""
    links = " &middot; ".join(f'<a class="ln" href="{u}">{label} &#x2197;</a>' for label, u in items)
    return ('<div class="callout deeper"><strong>Go deeper</strong> &mdash; '
            f'implementation &amp; usage docs in <code>capsule-evidence</code>: {links}</div>')

# ---------------------------------------------------------------------------
# Specifications: the Internet-Draft set, generated. data/specifications.json is the hand-kept part
# (draft names, vectors, implementations). Revision, title and status are NEVER typed by hand: they
# are read from the IETF Datatracker API here, at build time, and snapshotted to
# data/datatracker.json (--offline reuses that snapshot). A draft the Datatracker does not return is
# shown as "not yet posted", with no link and no revision.
# ---------------------------------------------------------------------------
SPECS = json.loads((OUT.parent / "data" / "specifications.json").read_text(encoding="utf-8"))
DT_SNAPSHOT = OUT.parent / "data" / "datatracker.json"
DT_API = "https://datatracker.ietf.org/api/v1"
DT_DOC = "https://datatracker.ietf.org/doc/"


def _dt_get(path: str) -> dict | None:
    url = f"{DT_API}{path}?format=json" if path.startswith("/") else f"{path}?format=json"
    try:
        with urllib.request.urlopen(url, timeout=30) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return None
        raise


def fetch_datatracker() -> dict:
    states: dict[str, dict] = {}
    drafts = {}
    for d in SPECS["drafts"]:
        name = d.get("name")
        if not name:
            continue
        doc = _dt_get(f"/doc/document/{name}/")
        if doc is None or doc.get("type") != "/api/v1/name/doctypename/draft/":
            continue
        draft_state = None
        for uri in doc["states"]:
            st = states.get(uri) or states.setdefault(uri, _dt_get(DT_API.rsplit("/api/v1", 1)[0] + uri))
            if st["type"] == "/api/v1/doc/statetype/draft/":
                draft_state = st["name"]
        stream = _dt_get(DT_API.rsplit("/api/v1", 1)[0] + doc["stream"])["name"] if doc.get("stream") else None
        drafts[name] = {"rev": doc["rev"], "title": doc["title"], "state": draft_state, "stream": stream,
                        "expires": (doc.get("expires") or "")[:10], "updated": (doc.get("time") or "")[:10]}
    today = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d")
    snap = {"_comment": "Generated by tools/build_docs.py from the IETF Datatracker API. Do not edit.",
            "fetched": today, "drafts": drafts, "cited_by": fetch_cited_by(today)}
    DT_SNAPSHOT.write_text(json.dumps(snap, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return snap


def _dt_list(path: str) -> list[dict]:
    """Every object of a Datatracker list endpoint, following its pagination."""
    out: list[dict] = []
    url: str | None = f"{DT_API}{path}&format=json"
    while url:
        with urllib.request.urlopen(url, timeout=30) as r:
            page = json.load(r)
        out += page["objects"]
        nxt = page["meta"].get("next")
        url = DT_API.rsplit("/api/v1", 1)[0] + nxt if nxt else None
    return out


def _uri_name(uri: str) -> str:
    return uri.rstrip("/").rsplit("/", 1)[1]


CITE_RELS = {"refnorm": "normative", "refinfo": "informative"}


def fetch_cited_by(fetched: str) -> dict:
    """Internet-Drafts by other authors that cite a family draft, from the Datatracker's parsed references.

    For each family draft in data/specifications.json, the relateddocument rows whose target it is and whose
    relationship is refnorm or refinfo. A citing document is left out when its name is draft-mih-* (the
    family itself), and a citation is left out when the citing draft shares a Datatracker person id with
    the authors of the draft it cites; both rules are computed here, never typed as names.
    """
    authors: dict[str, list[str]] = {}

    def people(name: str) -> list[str]:
        if name not in authors:
            rows = _dt_list(f"/doc/documentauthor/?document__name={name}&limit=100")
            authors[name] = sorted({_uri_name(o["person"]) for o in rows}, key=int)
        return authors[name]

    cites: dict[str, dict[str, str]] = {}
    excluded: dict[str, dict[str, str]] = {}
    for d in SPECS["drafts"]:
        target = d.get("name")
        if d["role"] != "family" or not target:
            continue
        for o in _dt_list(f"/doc/relateddocument/?target__name={target}&limit=500"):
            rel = _uri_name(o["relationship"])
            if rel not in CITE_RELS:
                continue
            src = _uri_name(o["source"])
            if src.startswith("draft-mih-"):
                continue
            if set(people(src)) & set(people(target)):
                excluded.setdefault(src, {})[target] = "shares an author with the cited draft"
                continue
            cites.setdefault(src, {})[target] = rel
    citers = {}
    for name in sorted(cites):
        doc = _dt_get(f"/doc/document/{name}/")
        if doc is None or doc.get("type") != "/api/v1/name/doctypename/draft/":
            continue
        stream = _dt_get(DT_API.rsplit("/api/v1", 1)[0] + doc["stream"])["name"] if doc.get("stream") else None
        citers[name] = {"title": doc["title"], "rev": doc["rev"], "stream": stream,
                        "authors": people(name), "cites": cites[name]}
    return {"_comment": "Drafts by other authors citing a family draft (relateddocument refnorm/refinfo). "
                        "authors are Datatracker person ids. excluded lists citations left out because the "
                        "citing draft shares a person id with the authors of the draft it cites.",
            "fetched": fetched, "citers": citers, "excluded": excluded}


DT = (json.loads(DT_SNAPSHOT.read_text(encoding="utf-8")) if "--offline" in sys.argv
      else fetch_datatracker())


def _posted(d: dict) -> dict | None:
    return DT["drafts"].get(d.get("name") or "")


# The footer names four drafts and links to the full set (design pass, 2026-11-28: thirteen rows read
# as a spec index).
HOME_DRAFTS = ["draft-mih-scitt-agent-action-capsule", "draft-mih-sato-agent-accountability-composition",
               "draft-mih-scitt-checkpointed-local-log", "draft-mih-agent-evidence-layer"]


def _home_drafts() -> list[dict]:
    by_name = {d["name"]: d for d in SPECS["drafts"] if d.get("name")}
    return [by_name[n] for n in HOME_DRAFTS if n in by_name and _posted(by_name[n])]


def footer_drafts_html() -> str:
    links = [f'<a href="{DT_DOC}{d["name"]}/">{d["short"]} &#x2197;</a>' for d in _home_drafts()]
    return "\n          ".join(links + ['<a href="/specs">All specifications</a>'])


# ---------------------------------------------------------------------------
# Shared chrome
# ---------------------------------------------------------------------------
CSS = site_pages.PALETTE + """
  *{margin:0;padding:0;box-sizing:border-box}
  html{scroll-behavior:smooth}
  body{font-family:var(--sans);background:var(--paper);color:var(--ink);line-height:1.65;-webkit-font-smoothing:antialiased}
  a{color:inherit}
  .sr-only{position:absolute;width:1px;height:1px;padding:0;margin:-1px;overflow:hidden;clip:rect(0,0,0,0);border:0}
  .skip{position:absolute;left:8px;top:-48px;z-index:100;background:var(--ink);color:var(--paper);padding:9px 16px;border-radius:8px;text-decoration:none;transition:top .15s}
  .skip:focus{top:8px}
  .wrap{max-width:1140px;margin:0 auto;padding:0 32px}
  .mono{font-family:var(--mono)}

  /* DOCS SHELL */
  .docs{display:grid;grid-template-columns:236px 1fr;gap:52px;padding:40px 0 64px}

  /* ARTICLE */
  article{min-width:0;max-width:760px}
  .crumb{font-family:var(--mono);font-size:12px;letter-spacing:.5px;text-transform:uppercase;color:var(--accent);margin-bottom:12px}
  article h1{font-size:clamp(28px,4vw,40px);letter-spacing:-1px;line-height:1.1;font-weight:700;margin-bottom:14px}
  article .lede{font-size:18px;color:var(--muted);margin-bottom:30px;line-height:1.6}
  article h2{font-size:23px;letter-spacing:-0.4px;font-weight:700;margin:38px 0 12px;padding-top:8px}
  article h3{font-size:17px;font-weight:600;margin:24px 0 8px}
  article p{margin-bottom:14px}
  article p,article li,article .lede,.callout,.fig figcaption{max-width:66ch}
  article p,article li,.fig figcaption{text-wrap:pretty}
  article h1,article h2,article h3{text-wrap:balance}
  article ul,article ol{margin:0 0 16px 22px}
  article li{margin-bottom:7px}
  article a.ln{color:var(--accent);text-decoration:none}
  article a.ln:hover{text-decoration:underline}
  code{font-family:var(--mono);font-size:.88em;background:var(--paper-2);border:1px solid var(--line);border-radius:5px;padding:1px 6px;overflow-wrap:anywhere}
  pre.code{background:var(--ink);color:#E8ECF4;border-radius:12px;padding:20px;overflow-x:auto;white-space:pre-wrap;overflow-wrap:anywhere;font-family:var(--mono);font-size:13px;line-height:1.7;border:1px solid var(--line-2);margin:6px 0 18px}
  pre.code code{background:none;border:none;padding:0;font-size:inherit;color:inherit}
  pre.code .c{color:#7E8AA0} pre.code .s{color:#9DE2B8} pre.code .k{color:#C58AF9}
  pre.code .fn{color:#7FB4FF} pre.code .ok{color:var(--capsule);font-weight:600}
  .tw{overflow-x:auto;-webkit-overflow-scrolling:touch;margin:6px 0 20px;border:1px solid var(--line);border-radius:10px}
  table.t{border-collapse:collapse;width:100%;font-size:13.5px}
  table.t th,table.t td{padding:11px 14px;text-align:left;vertical-align:top;border-bottom:1px solid var(--line)}
  table.t thead th{font-family:var(--mono);font-size:12px;letter-spacing:.06em;text-transform:uppercase;color:var(--muted);background:var(--paper-2)}
  table.t tbody th{font-weight:600;white-space:nowrap}
  table.t tbody td{color:var(--muted)}
  table.t tr:last-child th,table.t tr:last-child td{border-bottom:none}
  .callout{background:var(--paper-2);border:1px solid var(--line);border-radius:8px;padding:14px 18px;font-size:14px;margin:6px 0 20px}
  .callout.warn{background:var(--verify-soft)}
  .callout.deeper{background:var(--verify-soft)}

  /* DOCS INDEX CARDS */
  .idx-group{margin-bottom:34px}
  .idx-group h2{font-size:15px;font-family:var(--mono);letter-spacing:1px;text-transform:uppercase;color:var(--muted-2);margin-bottom:14px;font-weight:500}
  .idx-group .note{font-size:14px;color:var(--muted);line-height:1.6;margin:-6px 0 14px}
  .cards{display:grid;grid-template-columns:repeat(2,1fr);gap:14px}
  .dcard{border:1px solid var(--line);border-radius:12px;padding:20px 22px;background:#fff;text-decoration:none;transition:border-color 160ms cubic-bezier(.23,1,.32,1),transform 160ms cubic-bezier(.23,1,.32,1);display:block}
  .dcard:hover{border-color:var(--ink);transform:translateY(-2px)}
  .dcard .n{font-size:16px;font-weight:600;letter-spacing:-0.2px;margin-bottom:6px}
  .dcard .d{font-size:13.5px;color:var(--muted)}


  @media(max-width:900px){ .cards{grid-template-columns:1fr} }
"""

# ---------------------------------------------------------------------------
# One table of contents. The docs sidebar, prev/next and the docs index are all built from it, so
# a page cannot be in one and missing from another (2026-09-26 review: the index was missing five
# pages, and hand-written pages carried their own, drifting copies of the sidebar and footer).
# (group, index heading, [(key, href, sidebar title, card title, card description)])
# ---------------------------------------------------------------------------
TOC = [
    ("Walkthroughs", "Walkthroughs: real examples, slot by slot", [
        ("how-it-works", "/docs/how-it-works.html", "A record, then a check", "A record, then a check",
         "Record at the moment of the action; later, someone who wasn't there asks and checks."),
        ("how-it-composes", "/docs/how-it-composes.html", "How it composes", "How it composes",
         "The capsule answers WHAT. CAN, WHO and AUDIT are their own profiles, joined by digest."),
        ("a2a-ap2-example", "/docs/a2a-ap2-example.html", "A2A + AP2 example", "A2A + AP2 example",
         "The mandate is the may, the capsule is the did, and a refusal is sealed too."),
        ("case-study-mesh-llm", "/docs/case-study-mesh-llm.html", "Mesh-LLM", "Mesh-LLM",
         "Strangers' machines serving inference: every exchange sealed on the node that served it."),
    ]),
    ("Check", "Check it yourself", [
        ("verify-a-capsule", "/docs/verify-a-capsule.html", "Verify a capsule", "Verify a capsule",
         "In the browser, on the command line, or as a library. Same checks everywhere."),
        ("explore", "/docs/explore.html", "Explore a capsule", "Explore a capsule",
         "Click each field, change what goes into a digest, and watch the check fail."),
        ("log", "/docs/log.html", "The public log, live", "The public log, live",
         "The public transparency log as it runs: entries, the latest checkpoint and recent records."),
        ("witnesses", "/docs/witnesses.html", "Witness directory", "Witness directory",
         "Services that accept a checkpoint and return a receipt you can check offline. Alphabetical, none privileged."),
    ]),
    ("Build", "Build on it", [
        ("implementations", "/docs/implementations.html", "Implementations", "Implementations",
         "Every implementation we know of, listed the same way, each linked to its source."),
        ("quickstart", "/docs/quickstart.html", "Quickstart (capsule-evidence)", "Quickstart (capsule-evidence)",
         "Seal a first capsule with one implementation, capsule-evidence, then verify it."),
    ]),
    ("Reference", "Reference", [
        ("specifications", "/docs/specifications.html", "Specifications", "Specifications",
         "Every Internet-Draft in the family, with its revision and status from the IETF Datatracker and its test vectors."),
        ("glossary", "/docs/glossary.html", "Glossary", "Glossary",
         "SCITT, COSE_Sign1, receipt, inclusion and consistency proofs, and the rest, in one place."),
    ]),
    ("Project", "Project", [
        ("governance", "/docs/governance.html", "Governance", "Governance",
         "Open, and built to be donated to a neutral foundation."),
        ("ip", IP_URL, "Patent posture", "Patent posture",
         "The specifications are unencumbered: the provisional applications were expressly abandoned, and no license is required."),
    ]),
]
TOC_ENTRIES = [e for _, _, items in TOC for e in items]
ORDER = [e[0] for e in TOC_ENTRIES]
HREF = {e[0]: e[1] for e in TOC_ENTRIES}
SHORT = {e[0]: e[2] for e in TOC_ENTRIES}

# Hand-written pages that take the shared chrome at build time: path -> (active nav item, TOC key).
# The build rewrites only what sits between <!--chrome:NAME--> markers (added on first run), so the
# page bodies stay hand-written while the header, sidebar, prev/next and footer come from here.
HAND_PAGES = {
    "ip.html": ("docs", "ip"),
    "extensions/a2a-task-evidence/v1/index.html": ("docs", None),
    "profiles/a2a-task-evidence/aac-cll-scitt/v1/index.html": ("docs", None),
}

# ---------------------------------------------------------------------------
# Shared chrome: header (with a mobile menu), sidebar, prev/next, footer
# ---------------------------------------------------------------------------
CHROME_CSS = """
  /* shared chrome (tools/build_docs.py) */
  nav{position:sticky;top:0;z-index:50;background:rgba(255,255,255,0.94);backdrop-filter:blur(10px);border-bottom:1px solid var(--line)}
  .nav-in{max-width:1140px;margin:0 auto;padding:14px 32px;display:flex;align-items:center;justify-content:space-between;gap:18px}
  .brand{display:flex;align-items:center;gap:10px;font-weight:600;font-size:15px;letter-spacing:-0.2px;text-decoration:none;color:var(--ink);white-space:nowrap}
  .brand{font-family:var(--display);font-weight:700}
  .brand .glyph{width:34px;height:16px;flex-shrink:0;display:block}
  .nav-links{display:flex;gap:22px;align-items:center}
  .nav-links a{font-size:13.5px;color:var(--muted);text-decoration:none;transition:color .15s;white-space:nowrap}
  .nav-links a:hover{color:var(--ink)}
  .nav-links a.active{color:var(--ink);font-weight:600}
  .nav-ghost{display:inline-flex;align-items:center;gap:7px;font-weight:600;border:1.5px solid var(--ink);padding:6px 12px;border-radius:7px;color:var(--ink)!important}
  .nav-ghost:hover{background:var(--paper-2)}
  .nav-toggle{display:none;align-items:center;gap:8px;font:inherit;font-size:13.5px;color:var(--ink);background:transparent;border:1px solid var(--line);border-radius:7px;padding:6px 12px;cursor:pointer}
  .nav-toggle .bars{width:14px;height:10px;border-top:1.5px solid currentColor;border-bottom:1.5px solid currentColor;position:relative}
  .nav-toggle .bars::after{content:'';position:absolute;left:0;right:0;top:3.5px;border-top:1.5px solid currentColor}
  .side-d{position:sticky;top:78px;align-self:start;max-height:calc(100vh - 96px);overflow-y:auto}
  .side-d>summary{display:none}
  .side-d .side{position:static;max-height:none;overflow:visible;background:none;border:none;backdrop-filter:none;padding:0}
  .side h2{font-weight:700;line-height:inherit;padding:0;border:0;margin-top:0;font-family:var(--mono);font-size:11px;letter-spacing:1px;text-transform:uppercase;color:var(--muted-2);margin:20px 0 10px}
  .side h2:first-child{margin-top:0}
  .side a{display:block;font-size:14px;color:var(--muted);text-decoration:none;padding:5px 0 5px 12px;border-left:2px solid var(--line);transition:color 120ms cubic-bezier(.23,1,.32,1),border-color 120ms cubic-bezier(.23,1,.32,1)}
  .side a:hover{color:var(--ink);border-left-color:var(--muted-2)}
  .side a.active{color:var(--accent);border-left-color:var(--accent);font-weight:600}
  .next{display:flex;justify-content:space-between;gap:16px;margin-top:48px;padding-top:24px;border-top:1px solid var(--line);flex-wrap:wrap}
  .next a{flex:1;min-width:200px;border:1px solid var(--line);border-radius:12px;padding:16px 18px;text-decoration:none;transition:border-color .15s}
  .next a:hover{border-color:var(--ink)}
  .next .dir{font-family:var(--mono);font-size:11px;letter-spacing:1px;text-transform:uppercase;color:var(--muted-2);margin-bottom:5px}
  .next .ttl{font-size:15px;font-weight:600;color:var(--ink)}
  .next a.n{text-align:right}
  footer{padding:48px 0 56px;border-top:1px solid var(--line)}
  .foot-in{display:flex;justify-content:space-between;gap:24px;flex-wrap:wrap;align-items:flex-start}
  .foot-brand{max-width:38ch}
  .foot-brand p{font-size:13px;color:var(--muted);margin-top:12px}
  .foot-cols{display:flex;gap:48px;flex-wrap:wrap}
  .foot-col h2{font-weight:700;line-height:inherit;padding:0;border:0;margin-top:0;font-family:var(--mono);font-size:11px;letter-spacing:1px;text-transform:uppercase;color:var(--muted-2);margin-bottom:14px}
  .foot-col a{display:block;font-size:13.5px;color:var(--muted);text-decoration:none;margin-bottom:9px}
  .foot-col a:hover{color:var(--ink)}
  .foot-note{margin-top:40px;padding-top:24px;border-top:1px solid var(--line);font-size:12.5px;color:var(--muted-2);font-family:var(--mono)}
  @media(max-width:900px){
    .docs{grid-template-columns:1fr;gap:20px}
    .side-d{position:static;max-height:none;overflow:visible;border:1px solid var(--line);border-radius:10px;padding:0 14px}
    .side-d>summary{display:block;cursor:pointer;padding:11px 0;font-family:var(--mono);font-size:12px;letter-spacing:1px;text-transform:uppercase;color:var(--muted)}
    .side-d .side{display:flex;flex-wrap:wrap;gap:6px 16px;padding-bottom:14px}
    .side-d .side h2{font-weight:700;line-height:inherit;padding:0;border:0;margin-top:0;width:100%;margin:8px 0 2px}
    .side-d .side a{border-left:none;padding:3px 0}
  }
  @media(max-width:860px){
    .nav-in{padding:12px 16px;flex-wrap:wrap;gap:10px}
    .nav-links{flex-wrap:wrap;gap:6px 16px;overflow:visible}
    html.js .nav-toggle{display:inline-flex}
    html.js .nav-links{display:none;width:100%;flex-direction:column;align-items:stretch;gap:0;padding:4px 0 8px}
    html.js .nav-links.open{display:flex}
    html.js .nav-links a{display:block;padding:10px 0;font-size:15px}
    html.js .nav-links a:not(.nav-ghost){display:block}
    html.js .nav-links a.nav-ghost{display:inline-flex;border:none;padding:10px 0;font-size:15px}
  }
  @media(max-width:560px){ .wrap{padding-left:16px;padding-right:16px} footer{padding:36px 0 44px} .foot-cols{gap:28px} }
  /* Tap targets (hill-climb turn 1, 2026-12-20): every nav and footer control at least 44 px on a touch screen. */
  @media(max-width:860px){
    .brand{min-height:44px}
    .nav-toggle{min-height:44px;padding:0 14px}
    html.js .nav-links a,html.js .nav-links a.nav-ghost{display:flex;align-items:center;min-height:44px;padding:0}
    .foot-cols{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:24px 20px;width:100%}
    .foot-col a{display:flex;align-items:center;min-height:44px;margin:0;overflow-wrap:anywhere;line-height:1.3}
    .foot-col h2{margin-bottom:4px}
    /* turn 3: a link inside running text gets a 44 px tall tap area without moving the text around it */
    /* position + z-index: the padded area must sit above the neighbouring lines, or their text takes the tap (hit-tested, turn 4) */
    main p:not(.agents) a,footer p a{display:inline-block;position:relative;z-index:1;padding:13px 8px;margin:-13px -8px}
  }
"""

CHROME_HEAD = (
    "<script>document.documentElement.className+=' js';</script>\n"
    f"<style>{CHROME_CSS}</style>"
)

CHROME_JS = """<script>
(function(){
  var t=document.querySelector('.nav-toggle'), l=document.getElementById('nav-links');
  if(t&&l){ t.addEventListener('click',function(){ var o=l.classList.toggle('open'); t.setAttribute('aria-expanded',o?'true':'false'); }); }
  if(window.matchMedia&&window.matchMedia('(max-width:900px)').matches){
    document.querySelectorAll('details.side-d').forEach(function(d){ d.open=false; });
  }
})();
</script>"""


GITHUB_ICON = ('<svg viewBox="0 0 16 16" width="15" height="15" fill="currentColor" aria-hidden="true">'
               '<path d="M8 0C3.58 0 0 3.58 0 8c0 3.54 2.29 6.53 5.47 7.59.4.07.55-.17.55-.38v-1.33c-2.23.48-2.7-1.07-2.7-1.07-.36-.92-.89-1.17-.89-1.17-.73-.5.05-.49.05-.49.81.06 1.23.83 1.23.83.72 1.23 1.88.87 2.34.67.07-.52.28-.87.51-1.07-1.78-.2-3.64-.89-3.64-3.95 0-.87.31-1.59.82-2.15-.08-.2-.36-1.02.08-2.12 0 0 .67-.21 2.2.82a7.6 7.6 0 0 1 4 0c1.53-1.04 2.2-.82 2.2-.82.44 1.1.16 1.92.08 2.12.51.56.82 1.27.82 2.15 0 3.07-1.87 3.75-3.65 3.95.29.25.54.73.54 1.48v2.2c0 .21.15.46.55.38A8 8 0 0 0 16 8c0-4.42-3.58-8-8-8z"/></svg>')


def nav_html(active: str) -> str:
    def a(key, href, label, extra=""):
        cls = ' class="active"' if key == active else ""
        return f'      <a{cls}{extra} href="{href}">{label}</a>'
    return "\n".join([
        '<nav aria-label="Site">',
        '  <div class="nav-in">',
        '    <a class="brand" href="/"><img class="glyph" src="/mark.svg" width="34" height="16" alt=""> Agent Action Capsule</a>',
        '    <button class="nav-toggle" type="button" aria-expanded="false" aria-controls="nav-links"><span class="bars" aria-hidden="true"></span>Menu</button>',
        '    <div class="nav-links" id="nav-links">',
        a("how", "/how-it-works", "How it works"),
        a("why", "/why", "Why"),
        a("attacks", "/attacks", "Attacks"),
        a("try", "/try", "Try it"),
        a("specifications", "/specs", "Specifications"),
        a("implementations", "/docs/implementations.html", "Implementations"),
        f'      <a class="nav-ghost" href="{ORG_URL}">{GITHUB_ICON}GitHub</a>',
        "    </div>",
        "  </div>",
        "</nav>",
    ])


# One footer for every page (2026-09-26 review: there were four variants).
FOOTER = f"""<footer>
  <div class="wrap">
    <div class="foot-in">
      <div class="foot-brand">
        <a class="brand" href="/"><img class="glyph" src="/mark.svg" width="34" height="16" alt=""> Agent Action Capsule</a>
        <p>An open, individual profile (an IETF Internet-Draft; not WG-adopted) built on the SCITT Architecture (<a href="https://www.rfc-editor.org/rfc/rfc9943" style="color:inherit">RFC&nbsp;9943</a>), for verifiable records of agent actions. Stewarded today by Action State Group, built to be donated to a neutral home.</p>
      </div>
      <div class="foot-cols">
        <div class="foot-col">
          <h2>Read</h2>
          <a href="/how-it-works">How it works</a>
          <a href="/why">Why</a>
          <a href="/attacks">Attacks</a>
          <a href="/specs">Specifications</a>
          <a href="/docs/glossary.html">Glossary</a>
          <a href="{CPB_SITE_URL}">CPB: Canonicalization Declaration &#x2197;</a>
        </div>
        <div class="foot-col">
          <h2>Internet-Drafts</h2>
          {footer_drafts_html()}
        </div>
        <div class="foot-col">
          <h2>Services</h2>
          <a href="{ANCHOR_URL}">Transparency Log</a>
          <a href="{VERIFY_URL}">Verifier</a>
        </div>
        <div class="foot-col">
          <h2>Build</h2>
          <a href="/docs/implementations.html">Implementations</a>
          <a href="https://github.com/action-state-group/agent-action-capsule/tree/main/vectors">Capsule test vectors &#x2197;</a>
          <a href="https://github.com/ietf-wg-scitt/examples/tree/main/test-vectors/scitt-cose">SCITT receipt vectors (WG) &#x2197;</a>
          <a href="{ORG_URL}">Source on GitHub &#x2197;</a>
        </div>
        <div class="foot-col">
          <h2>Project</h2>
          <a href="/docs/governance.html">Governance</a>
          <a href="{IP_URL}">Patent posture</a>
          <a href="{PROPOSAL_URL}">AAIF proposal #80 &#x2197;</a>
          <a href="/talks/lf-aaif-scitt-aac-cll-cpb-2026-09-02.pdf">Talk slides (Sep 2026) &#x2197;</a>
        </div>
        <div class="foot-col">
          <h2>For AI agents</h2>
          <a href="/llms.txt">llms.txt</a>
          <a href="/llms-full.txt">llms-full.txt</a>
          <a href="/sitemap.xml">sitemap.xml</a>
        </div>
      </div>
    </div>
    <div class="foot-note">Open source &middot; built to be donated &middot; agentactioncapsule.org</div>
  </div>
</footer>"""


def sidebar_html(active: str) -> str:
    ov_cls = ' class="active"' if active == "index" else ""
    out = ['<details class="side-d" open><summary>Docs menu</summary>', '<nav class="side" aria-label="Docs">',
           '<h2>Documentation</h2>', f'<a href="/docs/"{ov_cls}>Overview</a>']
    for label, _, items in TOC:
        out.append(f"<h2>{label}</h2>")
        for key, href, short, _, _ in items:
            cls = ' class="active"' if key == active else ""
            out.append(f'<a href="{href}"{cls}>{short}</a>')
    out += ["</nav>", "</details>"]
    return "\n".join(out)


def next_block(key: str) -> str:
    if key not in ORDER:
        return ""
    i = ORDER.index(key)
    if i > 0:
        p = ORDER[i - 1]
        prev_a = (f'<a class="p" href="{HREF[p]}"><div class="dir">&#8592; Previous</div>'
                  f'<div class="ttl">{SHORT[p]}</div></a>')
    else:
        prev_a = ('<a class="p" href="/docs/"><div class="dir">&#8592; Previous</div>'
                  '<div class="ttl">Overview</div></a>')
    nxt_a = ""
    if i < len(ORDER) - 1:
        n = ORDER[i + 1]
        nxt_a = (f'<a class="n" href="{HREF[n]}"><div class="dir">Next &#8594;</div>'
                 f'<div class="ttl">{SHORT[n]}</div></a>')
    return f'<div class="next">{prev_a}{nxt_a}</div>'


def _mark(name: str, content: str) -> str:
    return f"<!--chrome:{name}-->{content}<!--/chrome:{name}-->"


def _splice(html: str, name: str, content: str, legacy: str | None, insert_before: str | None = None) -> str:
    """Replace the marked region NAME; on first run, replace the legacy element or insert."""
    block = _mark(name, content)
    marked = re.compile(rf"<!--chrome:{name}-->.*?<!--/chrome:{name}-->", re.S)
    if marked.search(html):
        return marked.sub(lambda m: block, html, count=1)
    if legacy:
        m = re.search(legacy, html, re.S)
        if m:
            return html[:m.start()] + block + html[m.end():]
    if insert_before and insert_before in html:
        i = html.index(insert_before)
        return html[:i] + block + "\n" + html[i:]
    raise SystemExit(f"chrome: cannot place {name!r}")


def rechrome(rel: str, active: str, key: str | None) -> None:
    path = OUT.parent / rel
    html = path.read_text(encoding="utf-8")
    html = _splice(html, "head", CHROME_HEAD, None, insert_before="</head>")
    html = _splice(html, "nav", nav_html(active), r'<nav>\s*<div class="nav-in">.*?</nav>')
    html = _splice(html, "banner", banner_html(), None, insert_before="<!--chrome:nav-->")
    has_side = 'class="side"' in html or "<!--chrome:side-->" in html
    if has_side:
        html = _splice(html, "side", sidebar_html(key or ""), r'<nav class="side"[^>]*>.*?</nav>')
        html = _splice(html, "next", next_block(key or ""), r'<div class="next">.*?</a></div>',
                       insert_before="</article>")
    html = _splice(html, "footer", FOOTER, r"<footer>.*?</footer>")
    html = _splice(html, "js", CHROME_JS, None, insert_before="</body>")
    path.write_text(html, encoding="utf-8")


PAGE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">{extra_head}
<title>{title} &mdash; Agent Action Capsule docs</title>
<meta name="description" content="{desc}">
<link rel="canonical" href="{url}">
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
{chrome_head}
</head>
<body>
<a class="skip" href="#main">Skip to content</a>
{banner}
{nav}
<main class="wrap" id="main">
  <div class="docs">
    {sidebar}
    <article>
      <div class="crumb">{crumb}</div>
      {body}
      {nxt}
    </article>
  </div>
</main>
{footer}
{chrome_js}{extra_js}
</body>
</html>
"""


def wrap_tables(body: str) -> str:
    # Every table.t sits in a horizontal scroller so a wide table scrolls inside itself instead of
    # widening the page on a phone (2026-09-26 review: 12 pages overflowed at 375px).
    return re.sub(r'(<table class="t".*?</table>)', r'<div class="tw">\1</div>', body, flags=re.S)


NAV_KEY = {"specifications": "specifications", "verify-a-capsule": "verify", "witnesses": "verify",
           "implementations": "implementations", "quickstart": "implementations", "governance": "governance"}


def render(slug, title, desc, crumb, body, *, is_index=False, css="", head="", js=""):
    body = wrap_tables(body)
    url = "https://agentactioncapsule.org/docs/" if is_index else f"https://agentactioncapsule.org/docs/{slug}.html"
    return PAGE.format(
        title=title, desc=desc, css=CSS + css, url=url,
        chrome_head=_mark("head", CHROME_HEAD), banner=_mark("banner", banner_html()),
        nav=_mark("nav", nav_html(NAV_KEY.get(slug, "docs"))),
        footer=_mark("footer", FOOTER), chrome_js=_mark("js", CHROME_JS),
        sidebar=_mark("side", sidebar_html("index" if is_index else slug)),
        crumb=crumb, body=body, extra_head=head, extra_js=js,
        nxt="" if is_index else _mark("next", next_block(slug)),
    )


# ---------------------------------------------------------------------------
# Page content
# ---------------------------------------------------------------------------
PAGES = {}


VERIFY_BUNDLE_CSS = """
.vb textarea{width:100%;min-height:150px;font-family:var(--mono);font-size:12.5px;line-height:1.5;padding:12px;border:1px solid var(--line);border-radius:10px;background:#fff;color:var(--ink);resize:vertical}
.vb textarea.key{min-height:64px}
.vb-label{display:block;font-size:14.5px;font-weight:600;margin:14px 0 2px}
.vb-key-note{font-size:14px;color:#B42318;margin:8px 0}
.vb .row{display:flex;flex-wrap:wrap;gap:10px;align-items:center;margin:10px 0}
.vb button{font:inherit;font-size:14px;font-weight:600;padding:9px 18px;border-radius:8px;border:1px solid var(--ink);background:var(--ink);color:var(--paper);cursor:pointer}
.vb button.alt{background:transparent;color:var(--ink)}
.vb button:disabled{opacity:.5;cursor:default}
.vb-out{margin:16px 0 8px}
.vb-out[hidden]{display:none}
.vb-state{border:1px solid var(--line);border-left-width:4px;border-radius:10px;padding:14px 18px;background:#fff}
.vb-state h3{margin:0 0 6px;font-size:17px}
.vb-state p{margin:0 0 8px;font-size:14.5px}
.vb-state.verified{border-left-color:var(--verify);background:var(--verify-soft)}
.vb-state.failed{border-left-color:#B42318;background:#FDECEA}
.vb-state.incomplete,.vb-state.cannot-check{border-left-color:#B7791F;background:#FDF6E3}
.vb-state.not-a-bundle,.vb-state.checking{border-left-color:var(--muted-2)}
.vb-claims{width:100%;border-collapse:collapse;font-size:13.5px;margin-top:10px}
.vb-claims th,.vb-claims td{text-align:left;padding:6px 10px;border-top:1px solid var(--line);vertical-align:top}
.vb-claims th{font-family:var(--mono);font-size:11px;letter-spacing:.06em;text-transform:uppercase;color:var(--muted)}
.vb-claims .pass{color:var(--verify);font-weight:600}
.vb-claims .fail{color:#B42318;font-weight:600}
.vb-claims .withheld{color:#8A5A00;font-weight:600}
.vb-claims code{overflow-wrap:anywhere}
.vb-gloss{display:block;color:var(--muted);overflow-wrap:anywhere;margin:2px 0 6px}
.vb-note{font-size:13.5px;color:var(--muted)}
"""

# A page-level policy: this page has no use for the network after it loads, so it forbids it.
VERIFY_BUNDLE_HEAD = (
    '\n<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; '
    "script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; "
    "font-src 'self'; img-src 'self' data:; connect-src 'none'; "
    "base-uri 'none'; form-action 'none'\">"
)

VERIFY_BUNDLE_JS = r"""
<script type="module" id="bundle-verify">
const $ = (id) => document.getElementById(id);
const text = $("vb-text"), run = $("vb-run"), out = $("vb-out"), file = $("vb-file");
const keyText = $("vb-key"), keyFile = $("vb-key-file"), keyNote = $("vb-key-note");
const dirFile = $("vb-dir-file"), dirNote = $("vb-dir-note");
const LABEL = {
  records: "Record identity", signatures: "Producer signatures", graph_closure: "Graph closure",
  checkpoint: "Signed checkpoint", interval_coverage: "Interval coverage",
  per_record_membership: "Per-record membership", disclosures: "Disclosures",
};
const COPY = {
  verified: ["Verified: intact, and signed by the keys it carries",
    "Every check that ran passed, and each record’s producer signature holds under the key the record carries. That shows the records and the checkpoint are unchanged since they were signed. Whether those keys belong to who you expect is not checked here; use <code>capsulectl verify</code> with a pinned key. It does not cover any countersignatures or producer self-reports in the bundle, and it does not show that the agent did the right thing."],
  "earlier-form": ["Valid: intact, and signed by the keys it carries", ""],
  failed: ["Failed",
    "At least one check failed: something in the bundle does not match what it claims. The rows below name what failed. Do not rely on it."],
  incomplete: ["Incomplete: nothing failed, but part of it could not be checked",
    "This is not a pass for the whole file."],
  "other-key": ["Not signed under the public key you gave",
    "Nothing in this file that this page could check is signed under the public key you gave. Do not take the file as coming from the holder of that key."],
  "bad-key": ["Nothing was checked", "The text in the public key field is not a public key this page can read. Use the producer’s public key file (the one ending in <code>.pub.pem</code>), or clear the field."],
  "bad-directory": ["Nothing was checked", "That file is not a witness directory this page can read. No receipt was checked."],
  "cannot-check": ["Can’t check signatures in this browser",
    "This browser, or the way this page was opened, cannot run the signature or digest checks this needs, so no verdict is possible here. This is not a failure of the bundle. Open this page over https in a current Chrome, Firefox or Safari, or run <code>capsulectl verify</code>."],
  "checking": ["Checking…", "Running the strict checks in this page."],
  "not-a-bundle": ["Nothing to verify", "The input is not valid JSON."],
  "byte-order-mark": ["Nothing to verify", "The input starts with a byte-order mark, an invisible character some editors add. Save the file as UTF-8 without a BOM and try again. This is not a failed check."],
  "not-an-evidence-bundle": ["Nothing to verify", "This is JSON, but not an Evidence Bundle (its <code>bundle_kind</code> and <code>bundle_version</code> are not those of <code>evidence-bundle/v2</code>). This is not a failed check."],
};
COPY["earlier-form"][1] = COPY.verified[1];
const EARLIER = "The log’s checkpoint is in an earlier form. Its signature checks, but coverage and place in the log are not independently verified.";
const LABEL2 = { witnesses: "Witness receipts", parent_witness: "Parent-log witness", category_coverage: "Category coverage" };
const PRIVATE_KEY = "That is a private key. This page did not use it and removed it from the field. Never share it. Use the producer’s public key file, the one ending in .pub.pem.";
const NOT_A_DIRECTORY = "That file is not a witness directory this page can read. No receipt was checked.";
const NOT_A_KEY = "That file is not a public key this page can read. Use the producer’s public key file, the one ending in .pub.pem.";
const BY_GIVEN = "Pass, under the public key you gave. That shows who signed only if you know whose key it is.";
const BY_CARRIED = "Pass, under a key this file brings with it. That shows nothing was changed since it was signed, not who signed it.";
const esc = (v) => String(v).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
// One sentence per finding code (issue #117). "…" is the id after the colon; a code with no sentence stays bare.
const UNCHECKABLE = "This check did not run here.";
const RESTS_ON_EARLIER = "This rests on a checkpoint in an earlier form, so it is not independently verified.";
const BAD_POSITION = "The log position given for record … is missing or not valid.";
const BAD_STATEMENT = "The file’s statement of which records it includes is not consistent.";
const GLOSS = {
  witness_receipt_absent: "No outside witness receipt is in this file.",
  witness_unverified: "A witness receipt is in this file, and this page did not check it.",
  witness_receipt_invalid: "The witness receipt from … does not verify.",
  checkpoint_signature_absent: "The log checkpoint carries no signature.",
  checkpoint_signature_invalid: "The checkpoint’s signature does not verify.",
  checkpoint_signature_malformed: "The checkpoint’s signature cannot be read.",
  checkpoint_earlier_form: "This checkpoint is in the earlier form of draft -01. Its signature and its claims are valid, but it is not verified under the current checkpoint format.",
  checkpoint_claims_not_deterministic: "The signed checkpoint is not encoded the one required way.",
  checkpoint_authentication_invalid: "The checkpoint could not be authenticated: its signature is malformed or does not verify, or a stated copy of its fields differs from the signed one.",
  checkpoint_verifier_unavailable: "This check did not run here: the checkpoint’s signature could not be checked.",
  checkpoint_unverified: "This rests on the log checkpoint, and this page did not verify the checkpoint’s signature.",
  checkpoint_field_mismatch: "The file’s copy of the checkpoint’s … differs from the signed one.",
  completeness_certificate_invalid: "The file’s completeness certificate, which holds the proofs that place its records in the log, is malformed or does not match the signed checkpoint.",
  completeness_verifier_unavailable: UNCHECKABLE,
  membership_verifier_unavailable: UNCHECKABLE,
  completeness_evidence_absent: "The file does not carry both a checkpoint and the proofs that place its records in the log.",
  completeness_malformed: "The file’s statement of what it covers cannot be read.",
  leaf_format_invalid: "The file names a log entry format that this verifier does not know.",
  range_proof_invalid: "The proof that these records are an unbroken run of the log does not hold.",
  membership_proof_invalid: "The proof that record … is in the log does not hold.",
  membership_record_missing: "Nothing in this file accounts for log position ….",
  membership_seq_duplicate: "Two records claim log position ….",
  membership_record_unknown: "The file’s log-position entry for record … is not properly written, or is for a record it does not carry.",
  membership_record_unbound: "Record … is in this file with no valid log position.",
  membership_coordinates_missing: BAD_POSITION,
  membership_coordinates_invalid: BAD_POSITION,
  record_identity_invalid: "Record … does not match its own id, or its id is not valid.",
  record_malformed: "A record in this file cannot be read.",
  record_duplicate: "Record … appears twice.",
  citation_dangling: "A record cites …, which is not in this file and is not listed as left out.",
  root_not_supplied_with_matching_identity: "The record this file is about is not in it, or does not match its id.",
  declared_incomplete: "The file itself says some records are left out.",
  records_mode_mismatch: BAD_STATEMENT,
  closure_depth_invalid: BAD_STATEMENT,
  missing_malformed: BAD_STATEMENT,
  missing_duplicate: BAD_STATEMENT,
  no_records: "The file holds no records.",
  selection_not_checkable: "The producer chose which records to include, so this page cannot tell whether others were left out.",
  bundle_version_or_kind_invalid: "This is not a bundle version this check reads.",
  non_record_leaf_type_unsupported: "Log position … holds an entry of a kind this page cannot check.",
  non_record_leaf_mismatch: "The entry at log position … does not match the log.",
  empty_history_carries: "The file says it is an empty history but carries ….",
  empty_history_completeness_invalid: "The file says it is an empty history, but its statement of what it covers does not fit one.",
};
function gloss(finding, emptyHistory) {
  const i = finding.indexOf(":");
  const code = i < 0 ? finding : finding.slice(0, i), id = i < 0 ? "" : finding.slice(i + 1);
  if (code === "checkpoint_authentication_invalid" && emptyHistory) return "The file’s checkpoint or its signature is malformed.";
  // A short number here is a place in the list of records, not a record’s id (an id is 64 hex digits).
  if (code === "record_identity_invalid" && /^\d{0,63}$/.test(id)) return "A record in this file has no valid id.";
  let words = Object.hasOwn(GLOSS, code) ? GLOSS[code] : "";
  if (!words && code.startsWith("non_record_leaf_")) words = "A log entry that is not a record is malformed or has a wrong position.";
  if (words.includes("…") && !id) return "";
  return words.replace("…", () => id);
}
// The words beside the two rows that rest on a key: which key a signature held under, or which is missing.
function keyWords(name, status, keys) {
  if (!keys) return [];
  const missing = (ids) => (keys.given
    ? "Not checked: the public key you gave is not the producer’s public key named here (key id " + ids.join(", ") + ")."
    : "Not checked: this page was not given the producer’s public key (key id " + ids.join(", ") + "). Add the producer’s public key file (the one ending in .pub.pem) to check it.");
  if (name === "checkpoint") return keys.checkpointMissing ? [missing([keys.checkpointMissing])] : [];
  if (name !== "signatures") return [];
  const words = [];
  const mixed = keys.byGiven && keys.byCarried;
  if (status === "pass" && keys.byGiven) words.push((mixed ? keys.byGiven + " of " + (keys.byGiven + keys.byCarried) + " records: " : "") + BY_GIVEN);
  if (status === "pass" && keys.byCarried) words.push((mixed ? keys.byCarried + " of " + (keys.byGiven + keys.byCarried) + " records: " : "") + BY_CARRIED);
  if (status === "pass" && keys.given && !keys.byGiven) words.push("The public key you gave is not the one these records name.");
  if (keys.missing.length) words.push(missing(keys.missing));
  return words;
}
function show(state, result) {
  let [title, body] = COPY[state];
  const keys = result && result.keys;
  if (state === "bad-key" && result.detail === "private") body = PRIVATE_KEY;
  if ((state === "verified" || state === "earlier-form") && keys && keys.byGiven) {
    title = title.replace("intact, and signed by the keys it carries", keys.byCarried
      ? "intact and signed; only some records are under the public key you gave"
      : "intact, and signed under the public key you gave");
    body = keys.byCarried
      ? body.replace("the key the record carries", "the public key you gave or a key this file brings with it")
      : body.replace("the key the record carries", "the public key you gave").replace("Whether those keys belong to who you expect is not checked here; use <code>capsulectl verify</code> with a pinned key.", "That shows who signed only if you know whose key it is.");
  }
  // What rests on a checkpoint in an earlier form carries the label, and is never named as a plain pass.
  const labelled = result && result.claims ? result.claims.concat(result.beside || []).filter((c) => c.status === "pass" && c.findings.includes("checkpoint_earlier_form")) : [];
  const cls = state === "earlier-form" ? "incomplete" : state === "not-an-evidence-bundle" || state === "byte-order-mark" ? "not-a-bundle" : state;
  // Name every withheld row in the banner itself, so a green or amber state never reads as every check ran.
  const rows = result && result.claims ? result.claims.concat(result.beside || []).filter((c) => c.status === "withheld") : [];
  if (rows.length || labelled.length) {
    const label = (c) => esc(LABEL[c.name] || LABEL2[c.name] || c.name);
    const leads = result.claims.some((c) => c.findings.includes("checkpoint_earlier_form")) ? [EARLIER] : [];
    const open = labelled.filter((c) => c.name !== "checkpoint");
    if (state === "earlier-form" && open.length) title += ". Not independently verified: " + open.map(label).join(", ");
    const w = rows.find((c) => c.name === "witnesses");
    if (w) leads.push(w.findings.includes("witness_receipt_absent")
      ? "No outside witness has vouched for this log: the bundle carries no witness receipt."
      : !result.directoryGiven
        ? "A witness receipt came with this log and was not checked, because no witness directory was given. A bad receipt would look the same here. Add a witness directory to check it."
        : (w.receipts || []).some((r) => r.unlisted)
          ? "A witness receipt came with this log and was not checked: the directory you gave has no key for that witness. A bad receipt would look the same here."
          : "A witness receipt came with this log and was not checked. A bad receipt would look the same here.");
    const held = result.claims.filter((c) => c.status === "pass" && !labelled.includes(c));
    if (state !== "failed" && state !== "verified" && state !== "earlier-form" && held.length) leads.push("Passed: " + held.map(label).join(", ") + ".");
    const rest = rows.filter((c) => c !== w);
    if (rest.length) leads.push("Not shown to hold: " + rest.map(label).join(", ") + ".");
    const lead = "<strong>" + leads.join(" ") + "</strong>";
    // A failed bundle leads with the failure, which is what the reader must act on.
    body = state === "failed" ? body + " " + lead : lead + " " + body;
    if (rows.length && (state === "verified" || state === "earlier-form")) title += ". Not checked: " + rows.map(label).join(", ");
  }
  let html = '<div class="vb-state ' + cls + '"><h3>' + title + "</h3><p>" + body + "</p>";
  if (result && result.claims) {
    html += '<table class="vb-claims"><thead><tr><th>Check</th><th>Result</th><th>Findings</th></tr></thead><tbody>';
    // An empty history has no records and no root; with a root kept, the verifier says it is not there.
    const emptyHistory = result.records.length === 0 && !result.claims.some((c) => c.findings.includes("root_not_supplied_with_matching_identity"));
    for (const c of result.claims.concat(result.beside || [])) {
      const named = (c.receipts || []).filter((r) => r.witness).map((r) => r.witness + ": " + (r.status === "pass" ? "ok" : r.status === "withheld" ? "not checked" : r.status));
      const words = keyWords(c.name, c.status, keys).concat(named).map((w) => '<span class="vb-gloss">' + esc(w) + "</span>").join("");
      const earlier = labelled.includes(c);
      html += "<tr><td>" + esc(LABEL[c.name] || LABEL2[c.name] || c.name) + '</td><td class="' + (earlier ? "withheld" : esc(c.status)) + '">' + (earlier ? "earlier form" : c.status === "withheld" ? "not checked" : esc(c.status)) + "</td><td>" +
        words + (c.findings.length ? c.findings.map((f) => {
          const words = f === "checkpoint_earlier_form" && c.name !== "checkpoint" ? RESTS_ON_EARLIER : gloss(f, emptyHistory);
          return "<code>" + esc(f) + "</code>" + (words ? '<span class="vb-gloss">' + esc(words) + "</span>" : "");
        }).join(" ") : words ? "" : "&mdash;") + "</td></tr>";
    }
    html += '</tbody></table><p class="vb-note">Row names are the Evidence Bundle draft’s names for its checks; <a class="ln" href="/how-it-works#ask">the evidence layer</a> explains the checks.</p>';
    const bad = result.records.filter((r) => !r.identityOk || r.signature !== "authored");
    if (bad.length) {
      html += '<p class="vb-note">Records without a verified signature: ' +
        bad.map((r) => "<code>" + esc(r.capsuleId.slice(0, 12)) + "&hellip;</code> (" + esc(r.signature) + ")").join(", ") + ".</p>";
    }
  }
  out.innerHTML = html + "</div>";
  out.hidden = false;
}
let lib, current = 0, reading = 0;
// The chosen witness directory's text; it has no field of its own, only the file picker.
const dirText = { value: "" };
const turn = new Map([[text, 0], [keyText, 0], [dirText, 0]]);
function reset() { current++; out.hidden = true; out.innerHTML = ""; run.disabled = reading > 0; }
async function load() {
  if (!lib) {
    const [v, c] = await Promise.all([import("./vendor/aac-bundle-verifier.js"), import("./vendor/bundle-check.js")]);
    lib = { check: (t, k, d) => c.checkBundleText(t, v, k, d), readDirectory: c.readDirectory };
  }
  return lib;
}
run.addEventListener("click", async () => {
  const mine = ++current;
  run.disabled = true;
  show("checking");
  try {
    const { check } = await load();
    const r = await check(text.value, keyText.value, dirText.value);
    if (mine !== current) return;
    show(r.state === "not-a-bundle" && r.detail !== "not-json" ? r.detail : r.state, r);
  } catch (e) {
    if (mine !== current) return;
    out.innerHTML = '<div class="vb-state not-a-bundle"><h3>The verifier did not run</h3><p>This page could not load or run its verifier (' + esc((e && e.message) || e) + '). That is not a verdict on your bundle. Use <code>capsulectl verify</code> instead.</p></div>';
    out.hidden = false;
  } finally {
    if (mine === current) run.disabled = reading > 0;
  }
});
// A private key is never kept or shown, whichever field it lands in. Of a file, only the start is
// read first: 32 bytes hold "-----BEGIN ENCRYPTED PRIVATE KEY" and none of a key's secret part.
const holdsPrivate = (t) => /-----BEGIN [A-Z0-9 ]*PRIVATE KEY/.test(t);
const startsPrivate = (t) => /^[^{]*-----BEGIN [A-Z0-9 ]*PRIVATE KEY/.test(t);
const startOf = async (f) => new TextDecoder().decode(await f.slice(0, 32).arrayBuffer());
function tell(words, note = keyNote) { note.textContent = words; note.hidden = !words; }
function onText(field, picker) {
  turn.set(field, turn.get(field) + 1);
  reset(); tell("");
  // Anywhere in the key field; at the start of the bundle field, since a bundle may quote such a line.
  if (field === keyText ? holdsPrivate(field.value) : startsPrivate(field.value)) { field.value = ""; picker.value = ""; tell(PRIVATE_KEY); }
}
text.addEventListener("input", () => onText(text, file));
keyText.addEventListener("input", () => onText(keyText, keyFile));
// Put a chosen file's text in its field. Each field has its own turn, so a change to one never drops
// a file still being read for the other, and Verify waits for every read.
async function onFile(field, picker, read, note = keyNote) {
  const f = picker.files && picker.files[0];
  if (!f) return;
  const mine = turn.get(field) + 1;
  turn.set(field, mine);
  field.value = "";
  reading++;
  reset(); tell("", note);
  let t = "", refusal = "";
  try {
    if (startsPrivate(await startOf(f))) refusal = PRIVATE_KEY;
    else [t, refusal] = await read(f);
    if (field === keyText ? holdsPrivate(t) : startsPrivate(t)) [t, refusal] = ["", PRIVATE_KEY];
  } catch {
    refusal = "This page could not read that file.";
  } finally {
    reading--;
    if (mine === turn.get(field)) {
      field.value = refusal ? "" : t;
      if (refusal) { picker.value = ""; tell(refusal, note); }
    }
    run.disabled = reading > 0;
  }
}
// A public key file is at most a few kB; anything larger is another file.
keyFile.addEventListener("change", () => onFile(keyText, keyFile, async (f) => {
  const t = f.size > 20000 ? "" : await f.text();
  return holdsPrivate(t) ? ["", PRIVATE_KEY] : /^\s*-----BEGIN PUBLIC KEY-----/.test(t) ? [t, ""] : ["", NOT_A_KEY];
}));
// Keep a byte-order mark, which f.text() drops: the verifier refuses a file that starts with one.
file.addEventListener("change", () => onFile(text, file, async (f) =>
  [new TextDecoder("utf-8", { ignoreBOM: true }).decode(await f.arrayBuffer()), ""]));
// The whole file is checked before it is used.
dirFile.addEventListener("change", () => onFile(dirText, dirFile, async (f) => {
  // The command's limit and its reading: at most 12 MiB, valid UTF-8, a byte-order mark kept (and refused).
  if (f.size > 12 * 1024 * 1024) return ["", NOT_A_DIRECTORY];
  let t;
  try {
    t = new TextDecoder("utf-8", { fatal: true, ignoreBOM: true }).decode(await f.arrayBuffer());
  } catch {
    return ["", NOT_A_DIRECTORY];
  }
  const { readDirectory } = await load();
  const directory = readDirectory(t);
  return directory && directory !== "unreadable" ? [t, ""] : ["", NOT_A_DIRECTORY];
}, dirNote));
$("vb-clear").addEventListener("click", () => {
  for (const field of turn.keys()) { turn.set(field, turn.get(field) + 1); field.value = ""; }
  file.value = ""; keyFile.value = ""; dirFile.value = ""; tell(""); tell("", dirNote); reset();
});
$("vb-form").hidden = false;
</script>
"""

PAGES["verify-a-capsule"] = dict(
    title="Verify a capsule",
    desc="Verify an Agent Action Capsule or Evidence Bundle: in this page with producer signatures, with the hosted receipt verifier, on the command line, or as a library — all running the same open-source checks.",
    crumb="Guides",
    css=VERIFY_BUNDLE_CSS,
    head=VERIFY_BUNDLE_HEAD,
    js=VERIFY_BUNDLE_JS,
    body="""
<h1>Verify a capsule</h1>
<p class="lede">Anyone holding a capsule, an Evidence Bundle or a receipt can verify it &mdash; in the browser, on the command line, or as a library. Every path uses an open-source verifier built to the same specification. The command line checks a ledger &mdash; digests, chain links, and producer signatures. This page checks an Evidence Bundle in the browser, producer signatures included. The hosted verifier checks a receipt or signed statement &mdash; the signature and the inclusion proof.</p>

<h2 id="verify-a-bundle">Verify a bundle in this page</h2>
<p>Paste an Evidence Bundle (JSON) or choose its file. The strict verifier from the <code>agent-action-capsule</code> package runs here, in your browser. The bundle is not uploaded: the code that reads it is the vendored, hash-checked verifier plus a short script on this page, and none of it makes a network request. The page&rsquo;s content security policy allows no network connections (<code>connect-src 'none'</code>).</p>
<noscript><div class="callout">This check needs JavaScript. Without it, use <code>capsulectl verify</code> below.</div></noscript>
<div class="vb" id="vb-form" hidden>
  <label for="vb-text" class="sr-only">Evidence Bundle JSON</label>
  <textarea id="vb-text" spellcheck="false" placeholder="Paste an Evidence Bundle (JSON) here"></textarea>
  <div class="row">
    <input type="file" id="vb-file" accept=".json,application/json" aria-label="Choose a bundle file">
  </div>
  <label for="vb-key" class="vb-label">Producer&rsquo;s public key (optional)</label>
  <p class="vb-note">Paste it or choose its file, the one ending in <code>.pub.pem</code>. Get it from the producer, not from whoever sent you the bundle. It stays in this page.</p>
  <textarea id="vb-key" class="key" spellcheck="false" autocomplete="off" placeholder="-----BEGIN PUBLIC KEY-----"></textarea>
  <p class="vb-key-note" id="vb-key-note" role="alert" hidden></p>
  <div class="row">
    <input type="file" id="vb-key-file" accept=".pem" aria-label="Choose a public key file">
  </div>
  <label for="vb-dir-file" class="vb-label">Witness directory (optional)</label>
  <p class="vb-note" id="vb-dir-help">A <code>witnesses.json</code> file naming the witnesses and keys whose receipts to check. Without it no receipt is checked. You can use your own file, or a published one such as <a class="ln" href="https://github.com/action-state-group/capsule-evidence/blob/main/witnesses.json">the file kept in the capsule-evidence repository</a>. A passing receipt shows that a key your file lists for that witness signed for this checkpoint; whether you rely on that witness, and on that file, is your choice.</p>
  <div class="row">
    <input type="file" id="vb-dir-file" accept=".json,application/json" aria-describedby="vb-dir-help">
  </div>
  <p class="vb-key-note" id="vb-dir-note" role="alert" hidden></p>
  <div class="row">
    <button type="button" id="vb-run">Verify bundle</button>
    <button type="button" id="vb-clear" class="alt">Clear</button>
  </div>
  <div class="vb-out" id="vb-out" role="status" aria-live="polite" hidden></div>
</div>
<p><strong>What this checks.</strong> Each record&rsquo;s identity (its digest recomputed from its bytes), each record&rsquo;s producer signature and the signed checkpoint, under the public key you give or a key the file brings with it, graph closure, interval coverage and per-record membership proofs, the disclosures overlay, and category coverage where the bundle carries what it needs (otherwise shown as not checked, not passed). A bundle that passes all of them is <em>verified</em>; one that fails any is <em>failed</em>; one where nothing failed but something could not be shown is <em>incomplete</em>. One that passes on a log checkpoint in the earlier form of draft -01 is called <em>valid</em>, not verified, because its coverage and place in the log are not independently verified. If you give a public key and nothing in the bundle is signed under it, the result says that instead, even when every check passes. Witness receipts and category coverage can be left unchecked without making a bundle incomplete, and so can the parent-log witness, unless what is missing is the key of its checkpoint. Any other row that is not checked makes it incomplete. Rows that are not checked are named at the top of the result.</p>
<p><strong>What it does not check.</strong> That the signing key belongs to anyone you trust: this page says whether a signature holds under a key, never whose key it is. Bound original artifacts, which are not in the bundle. Witness receipts, unless you give a witness directory: this page carries none of its own. A witness entry whose receipt is missing, empty or not base64 still fails the bundle. Any other receipt from a witness your directory does not name, even one with a bad signature or one that is not a receipt at all, cannot be told from a good one here, which is why the result names witness receipts as not checked. And whether what the records say is true or the agent did the right thing.</p>
<p><strong>When this browser cannot check signatures.</strong> Signature checking needs Ed25519 from the browser&rsquo;s own crypto, which is available only on secure pages (https) in a current browser. Where it is missing &mdash; a page opened from a file, or an in-app viewer on a phone &mdash; the result is <em>Can&rsquo;t check signatures in this browser</em>, never <em>failed</em>. The bundle may be fine; this page just cannot tell. ML-DSA signatures, which capsule-evidence makes by default, are checked with the browser&rsquo;s own ML-DSA where it has one, and otherwise with <code>@noble/post-quantum</code>, a JavaScript library inside this page&rsquo;s verifier that has not been independently audited.</p>

<h2>Check a receipt or statement: the hosted verifier</h2>
<p>The hosted verifier checks a single receipt or signed statement, not an Evidence Bundle. Paste a receipt or statement (and a key, if you want the signature checked) and read the verdict and reasons. It is stateless &mdash; nothing you submit is stored.</p>
<div class="callout">Open <a class="ln" href="https://verify.agentactioncapsule.org">verify.agentactioncapsule.org</a>. Action State Group runs it as a free community service. The page runs the identical library you can install locally; for maximal privacy, verify locally instead.</div>

<h2>On the command line</h2>
<pre class="code"><code>pip install capsule-evidence
capsule-evidence verify --store ./capsule-ledger   <span class="c"># the ledger store seal() writes by default</span>

  <span class="ok">VALID</span>  [contemporaneous; provenance not declared]

1/1 <span class="ok">VALID</span>
by provenance mode:
  contemporaneous: 1/1 <span class="ok">VALID</span>
by declared provenance:
  not declared: 1/1 <span class="ok">VALID</span>
key thumbprint 76b04a82632aad330f1785f98d74e3d8b3919caa44eca30148d3cd29b49ccc56: signature verifies against a key supplied with the record — this shows the bytes are unaltered since signing, not who signed them
ledger: INCOMPLETE: no signed checkpoint; deletion and reordering were not checked; 1 record(s) are not covered</code></pre>
<p>Example output from a pinned run of <code>capsule-evidence</code> 0.23.0 on a one-record store sealed with <code>CAPSULE_WITNESS=off</code>. The ledger line reads <code>INCOMPLETE</code> because that store has no signed checkpoint yet; the record itself is <code>VALID</code>. The thumbprint is that run&rsquo;s key and differs on yours.</p>
<p><code>capsule-evidence verify</code> recomputes every capsule's digest and chain link with the reference verifier from <code>agent-action-capsule</code> (which ships as a dependency, and whose own <code>agent-action-capsule verify</code> runs that structural check alone) <em>and</em> checks each producer signature it finds. A tampered record prints <code>INVALID</code> and the command exits 1. Neither check needs the network.</p>

<h2>With the Go CLI: <code>capsulectl</code></h2>
<p>If you would rather not run Python, <code>capsulectl</code> is a standalone Go binary (released from the capsule-evidence repository) that seals and verifies its own artifact records &mdash; it does not read the Python ledger store above, so use it end to end. The <a class="ln" href="https://github.com/action-state-group/capsule-evidence/releases">capsulectl releases</a> (tags that start with <code>capsulectl/v</code>) have binaries for Linux (amd64, arm64) and macOS on Apple silicon (arm64), with a <code>SHA256SUMS</code> file and a Sigstore bundle. These commands work in a new <code>capsule-demo.*</code> folder under the current one and leave your own <code>capsulectl</code> and its profiles alone. They download the newest release, check it against <code>SHA256SUMS</code>, make two keys, record one action, and write and verify a bundle:</p>
<pre class="code"><code>(
set -e
DEMO=$(mktemp -d "$PWD/capsule-demo.XXXXXX")
cd "$DEMO"
export XDG_CONFIG_HOME="$PWD/config"

RELEASES=$(curl -fsSL "https://api.github.com/repos/action-state-group/capsule-evidence/releases?per_page=100")
TAG=$(printf '%s\\n' "$RELEASES" |
  sed -n 's/.*"tag_name": *"\\(capsulectl\\/v[^"]*\\)".*/\\1/p' | head -n 1)
BIN=capsulectl-${TAG#capsulectl/}-$(uname -s | tr '[:upper:]' '[:lower:]')-$(uname -m | sed 's/x86_64/amd64/;s/aarch64/arm64/')
URL=https://github.com/action-state-group/capsule-evidence/releases/download/$TAG
curl -fsSLO "$URL/$BIN"
curl -fsSLO "$URL/SHA256SUMS"
awk -v f="$BIN" '$2 == f { print; n = 1 } END { exit !n }' SHA256SUMS &gt; capsulectl.sha256
if command -v sha256sum &gt; /dev/null; then sha256sum -c capsulectl.sha256; else shasum -a 256 -c capsulectl.sha256; fi
chmod +x "$BIN"
mv "$BIN" capsulectl
export PATH="$PWD:$PATH"

SIGNING_PUBLIC_KEY=$(capsulectl key generate -o signing.seed | sed -n 's/.*"public_key":"\\([0-9a-f]*\\)".*/\\1/p')
CHECKPOINT_PUBLIC_KEY=$(capsulectl key generate -o checkpoint.seed | sed -n 's/.*"public_key":"\\([0-9a-f]*\\)".*/\\1/p')
capsulectl profile create --name demo --type jsonl --jsonl-path "$PWD/store" --log-id demo-log \\
  --log store --operator "example-operator" \\
  --signing-key-file "$PWD/signing.seed" --trusted-key "$SIGNING_PUBLIC_KEY" \\
  --checkpoint-signing-key-file "$PWD/checkpoint.seed" --checkpoint-trusted-key "$CHECKPOINT_PUBLIC_KEY"
capsulectl store init --profile demo

cat &gt; seal.json &lt;&lt;JSON
{"spec_version": "capsule-seal-request/v1",
 "capsule": {"ActionID": "demo-1", "ActionType": "fyi", "Operator": "example-operator",
             "Developer": "example-developer", "Timestamp": "$(date -u +%Y-%m-%dT%H:%M:%SZ)"},
 "payload": {"case": 1}}
JSON
CAPSULE_ID=$(capsulectl publish --profile demo --request seal.json | sed -n 's/.*"capsule_id":"\\([0-9a-f]*\\)".*/\\1/p')
capsulectl cll checkpoint create --profile demo
capsulectl bundle --profile demo --root "$CAPSULE_ID" --out bundle.json
capsulectl verify --bundle bundle.json
echo "bundle: $PWD/bundle.json"
)</code></pre>
<p>The last two lines (the first shortened here) are the check's result and the bundle's path. The notice about older readers before them is expected.</p>
<pre class="code"><code>{"bundle_digest":"352c5be4&hellip;", &hellip;, "checkpoint":{"status":"pass", &hellip;}, &hellip;, "verdict":"<span class="ok">VALID</span>", &hellip;}
bundle: /home/you/capsule-demo.k3Jq9a/bundle.json</code></pre>
<p><code>capsulectl verify --bundle</code> checks that the bundle is intact and that its records are in the log its checkpoint signs. It checks the signatures, not whose keys made them. Paste that <code>bundle.json</code> into the check above to run it in your browser; a changed byte fails it. Keep the two <code>.seed</code> files private.</p>

<h2>As a library</h2>
<p>With <a class="ln" href="https://github.com/action-state-group/scitt-cose">scitt-cose</a>: <code>receipt</code> is the receipt bytes, <code>leaf</code> the hex entry it covers, and <code>log_key</code> the log's public key (PEM). The scitt-cose README builds all three end to end.</p>
<pre class="code"><code><span class="k">from</span> scitt_cose <span class="k">import</span> verify_receipt

r = verify_receipt(receipt, leaf_entry_hex=leaf,
                   log_public_key_pem=log_key)
<span class="k">print</span>(r.ok)   <span class="c"># -> </span><span class="ok">True</span></code></pre>

<h2>What a pass means</h2>
<ul>
  <li>The signature is intact and made by the stated issuer key.</li>
  <li>The leaf is included under the receipt's signed root. Its tree size and position are authenticated only against a tree head you already trust.</li>
  <li>Optionally, the log has stayed append-only between two tree heads (consistency).</li>
</ul>
<p>Why each check exists is in the stories: <a class="ln" href="/how-it-works#record">the capsule</a> (its id and signature) and <a class="ln" href="/how-it-works#verify">the checkpointed local log</a> (inclusion and consistency).</p>
""",
)

# ---------------------------------------------------------------------------
# Retired URLs: data/redirects.json is the one list; the nginx map between the markers is generated here.
# ---------------------------------------------------------------------------
REDIRECTS = OUT.parent / "data" / "redirects.json"
NGINX = OUT.parent / "nginx.conf"
MAP_BEGIN = "# BEGIN retired URLs: generated by tools/build_docs.py from data/redirects.json; do not edit"
MAP_END = "# END retired URLs"


def redirect_rules() -> list[tuple[str, str, str]]:
    """(group, from, to) for every rule, in file order."""
    data = json.loads(REDIRECTS.read_text(encoding="utf-8"))
    return [(g["name"], r["from"], r["to"]) for g in data["groups"] for r in g["rules"]]


def nginx_map() -> str:
    lines = [MAP_BEGIN, "map $uri $retired_to {", '    default "";']
    group = None
    for g, frm, to in redirect_rules():
        if g != group:
            lines.append(f"    # {g}")
            group = g
        esc = re.sub(r"([.^$*+?()\[\]{}|\\])", r"\\\1", frm)
        lines.append(f'    ~^{esc}(\\.html|\\.md|/|/index\\.html)?$ "{to}";')
    lines += ["}", MAP_END]
    return "\n".join(lines)


def write_nginx_map() -> None:
    conf = NGINX.read_text(encoding="utf-8")
    block = re.compile(re.escape(MAP_BEGIN) + r".*?" + re.escape(MAP_END), re.S)
    if not block.search(conf):
        raise SystemExit("nginx.conf: no generated retired-URL block")
    NGINX.write_text(block.sub(lambda m: nginx_map(), conf, count=1), encoding="utf-8")


# The site-wide banner (one line, above the header of every served page). Its one copy is the fragment
# file; docs-site renders the same file above the navbar of every /docs page (app/layout.tsx).
FRAGMENT_BANNER = OUT.parent / "fragments" / "site-banner.html"
PAGE_404 = OUT.parent / "404.html"


def banner_html() -> str:
    """The site-wide banner, read from its fragment (leading comments dropped)."""
    return re.sub(r"\A(?:<!--.*?-->\s*)+", "", FRAGMENT_BANNER.read_text(encoding="utf-8"), flags=re.S)


def main():
    # The docs pages are MDX in docs-site/ (Nextra), built into /docs/. This generator keeps the pages
    # outside it: the home page, /ip, the extension and profile pages, 404.html, and the in-page verifier
    # (docs/verify-a-capsule.html), which is served next to the Nextra build because
    # its Content-Security-Policy blocks every network connection. It also refreshes
    # data/datatracker.json, which docs-site's tables and draft pages read.
    for slug, p in PAGES.items():
        body = p["body"] + go_deeper_html(slug)
        (OUT / f"{slug}.html").write_text(
            render(slug, p["title"], p["desc"], p["crumb"], body, css=p.get("css", ""), head=p.get("head", ""), js=p.get("js", "")), encoding="utf-8")
    # hand-written pages: splice in the same header, sidebar, prev/next and footer
    for rel, (active, key) in HAND_PAGES.items():
        rechrome(rel, active, key)
    # 404.html carries no other chrome; it gets the banner above its message
    PAGE_404.write_text(_splice(PAGE_404.read_text(encoding="utf-8"), "banner", banner_html(), None,
                                insert_before="<main>"), encoding="utf-8")
    write_nginx_map()
    # the site's own pages (home, /how-it-works, /why, /attacks): one template, sources in site-src/
    outs = site_pages.render_all(site_chrome())
    print(f"wrote {len(PAGES)} docs page(s) to {OUT}; re-chromed {len(HAND_PAGES)} hand-written pages; "
          f"rendered {len(outs)} site page(s): {', '.join(outs)}")


def site_chrome() -> dict:
    """The shared header, footer and script for tools/site_pages.py's template, and its data blocks."""
    return {"chrome_head": _mark("head", CHROME_HEAD), "banner": _mark("banner", banner_html()),
            "nav": lambda meta: _mark("nav", nav_html(meta["nav"])),
            "footer": _mark("footer", FOOTER), "chrome_js": _mark("js", CHROME_JS),
            "data": {"drafts": specs_drafts_html()}}


def specs_drafts_html() -> str:
    """/specs: the family's Internet-Drafts the Datatracker returns, with revision, date and state; the count is
    the number of rows, never typed."""
    rows = []
    for d in SPECS["drafts"]:
        dt = _posted(d)
        if d.get("role") != "family" or not dt:
            continue
        rows.append(f'<tr><td><a class="ln" href="{DT_DOC}{d["name"]}/">{d["name"]}</a></td>'
                    f'<td class="m">-{dt["rev"]}</td><td class="m">{dt["updated"]}</td><td>{html.escape(d["short"])}</td></tr>')
    return (f'<p class="muted">{len(rows)} Internet-Drafts, read from the IETF Datatracker on {DT["fetched"]}. '
            "Each is an individual draft, not a working-group document.</p>\n"
            '    <div class="tw"><table class="dt"><thead><tr><th>Internet-Draft</th><th>Rev</th><th>Updated</th>'
            "<th>Short name</th></tr></thead><tbody>\n      " + "\n      ".join(rows) + "\n    </tbody></table></div>")


if __name__ == "__main__":
    main()
