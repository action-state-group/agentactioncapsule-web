#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Generate the agentactioncapsule.org docs layer as self-contained static HTML.

HashiCorp-style concept/docs pages in the neutral design family (ink/paper/indigo,
Inter + IBM Plex Mono). Each output file is single-file and self-contained — no
build step or framework is required to serve them; this generator only keeps the
shared chrome (tokens, nav, footer, sidebar) DRY at authoring time.

Run:  python3 tools/build_docs.py            (reads draft revisions/status and the drafts that cite
                                              the family from the IETF Datatracker)
      python3 tools/build_docs.py --offline  (reuses data/datatracker.json from the last run)
Out:  docs/*.html  (one page per entry in PAGES, plus docs/index.html)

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

OUT = pathlib.Path(__file__).resolve().parent.parent / "docs"

DRAFT_URL = "https://datatracker.ietf.org/doc/draft-mih-scitt-agent-action-capsule/"
CPB_DRAFT_URL = "https://datatracker.ietf.org/doc/draft-mih-sokolov-scitt-payload-binding/"
ORG_URL = "https://github.com/action-state-group"
ANCHOR_URL = "https://witness.agentactioncapsule.org"
VERIFY_URL = "https://verify.agentactioncapsule.org"
CPB_SITE_URL = "https://canonicalpayloadbinding.org/"
IP_URL = "/ip"

# The quickstart is capsule-emit's, so it points into that library's own docs. Every other page is
# implementation-independent and points to the Implementations page instead.
CE_DOCS = "https://github.com/action-state-group/capsule-emit/blob/main/docs"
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
            f'implementation &amp; usage docs in <code>capsule-emit</code>: {links}</div>')

# Honest standards-status line, reused wherever status is relevant.
# NOTE: link text intentionally omits a hard-coded CPB revision number — CPB revises far more
# often than AAC (was -02, is -05 as of 2026-09), and a number here has gone stale twice. The
# href already points at the un-versioned Datatracker page, which always resolves to latest;
# keep the link text un-versioned too rather than re-adding a number that will rot again.
STATUS_NOTE = (
    "<strong>Status.</strong> The Agent Action Capsule profile "
    f'(<a class="ln" href="{DRAFT_URL}">draft-mih-scitt-agent-action-capsule</a>, latest revision on the Datatracker) '
    "is an individual IETF Internet-Draft — submitted for discussion, <em>not</em> "
    "adopted by a working group, and not a standard. A companion draft, the "
    "<strong>Canonical Payload Binding</strong> (CPB; titled <em>Canonicalization Declaration for SCITT Signed Statements</em> since -05) "
    f'(<a class="ln" href="{CPB_DRAFT_URL}">draft-mih-sokolov-scitt-payload-binding</a>, '
    "latest revision on the Datatracker; "
    f'<a class="ln" href="{CPB_SITE_URL}">site</a>), '
    "defines the shared canonicalization and digest-binding layer. Both build on the "
    'IETF SCITT Architecture (<a class="ln" href="https://www.rfc-editor.org/rfc/rfc9943">RFC&nbsp;9943</a>) '
    'and the COSE Receipts specification (<a class="ln" href="https://www.rfc-editor.org/rfc/rfc9942">RFC&nbsp;9942</a>, now published).'
)

# What is signed by default, stated once (2026-09-26 review: three pages disagreed). Settled from
# the spec (-05: capsule identity is independent of signing; Producer Envelopes are a MAY) and from
# capsule-emit's code (seal() always signs with a persisted per-ledger Ed25519 key; the only
# unsigned append is the separately named log() verb).
SIGNING_NOTE = (
    "A capsule's identity is its <code>capsule_id</code>, a SHA-256 over the canonical capsule, and it "
    "does not depend on any signature. The specification makes signing optional: a producer MAY add one "
    "or more <code>COSE_Sign1</code> Producer Envelopes over the <code>capsule_id</code>. The reference "
    'producer, <a class="ln" href="https://github.com/action-state-group/capsule-emit">capsule-emit</a>, '
    "signs every capsule it seals, by default, with a per-ledger Ed25519 key; its only unsigned path is "
    "the separately named <code>log()</code> call."
)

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
IMPLS = {i["id"]: i for i in SPECS["implementations"]}


def _posted(d: dict) -> dict | None:
    return DT["drafts"].get(d.get("name") or "")


def draft_status(dt: dict) -> str:
    stream = "individual" if dt["stream"] is None else f'{html.escape(dt["stream"])} stream'
    return f'{html.escape(dt["state"] or "")} Internet-Draft, {stream}; expires {dt["expires"]}'


def spec_rows_html() -> str:
    rows = []
    for d in SPECS["drafts"]:
        dt = _posted(d)
        dep = ' <span class="dep">dependency</span>' if d["role"] == "dependency" else ""
        if dt is None:
            rows.append(f'<tr><th>{d["short"]}{dep}</th><td colspan="4">Not yet posted to the Datatracker.</td></tr>')
            continue
        name = d["name"]
        vec = "<br>".join(f'<a class="ln" href="{u}">{label}</a>' for label, u in d["vectors"]) or "&mdash;"
        live = {i["id"]: i for i in SPECS["implementations"] if not i.get("archived")}
        imp = "<br>".join(f'<a class="ln" href="/docs/implementations.html#impl-{i}">{_repo_name(live[i])}</a>'
                          for i in d["impls"] if i in live) or "&mdash;"
        rows.append(
            f'<tr><th>{d["short"]}{dep}<div class="dname"><a class="ln" href="{DT_DOC}{name}/">{name}</a></div>'
            f'<div class="dtitle">{html.escape(dt["title"])}</div></th>'
            f'<td><code>-{dt["rev"]}</code><div class="dtitle">{dt["updated"]}</div></td>'
            f"<td>{draft_status(dt)}</td><td>{vec}</td><td>{imp}</td></tr>")
    return "\n    ".join(rows)


def _repo_name(i: dict) -> str:
    """Every row is named the same way: by its repository (owner/name), read from its first link."""
    return i["links"][0][1].removeprefix("https://github.com/")


def impl_rows_html() -> str:
    rows = []
    for i in sorted((i for i in SPECS["implementations"] if not i.get("archived")), key=lambda i: _repo_name(i).lower()):
        drafts = [d["short"] for d in SPECS["drafts"] if i["id"] in d["impls"] and _posted(d)]
        links = "<br>".join(f'<a class="ln" href="{u}">{label}{"" if u.startswith("/") else " &#x2197;"}</a>'
                            for label, u in i["links"])
        rows.append(f'<tr id="impl-{i["id"]}"><th>{_repo_name(i)}</th><td>{i["language"]}</td><td>{i["what"]}</td>'
                    f'<td>{", ".join(drafts) or "&mdash;"}</td><td>{links}</td></tr>')
    return "\n    ".join(rows)


def archived_impls_html() -> str:
    return ", ".join(f'<a class="ln" href="{i["links"][0][1]}">{_repo_name(i)}</a>'
                     for i in SPECS["implementations"] if i.get("archived"))


CITED = DT.get("cited_by") or {"fetched": DT["fetched"], "citers": {}}
CITED_N = len(CITED["citers"])
DRAFT_SHORT = {d["name"]: d["short"] for d in SPECS["drafts"] if d.get("name")}


def cited_by_lead() -> str:
    return (f'As of {CITED["fetched"]}, {CITED_N} Internet-Drafts by other authors cite drafts in this family '
            f'(read from the IETF Datatracker).')


def cited_rows_html() -> str:
    rows = []
    for name in sorted(CITED["citers"]):
        c = CITED["citers"][name]
        cited = "<br>".join(f'{DRAFT_SHORT.get(t, t)} <span class="dtitle">({CITE_RELS[r]})</span>'
                            for t, r in sorted(c["cites"].items(), key=lambda kv: DRAFT_SHORT.get(kv[0], kv[0])))
        rows.append(f'<tr><th><div class="dname"><a class="ln" href="{DT_DOC}{name}/">{name}</a></div></th>'
                    f'<td>{html.escape(c["title"])}</td><td>{cited}</td></tr>')
    return "\n    ".join(rows)


# The home page and the footer name four drafts, one per story, and link to the full set (PM design pass,
# 2026-11-28: thirteen rows on the home page read as a spec index).
HOME_DRAFTS = ["draft-mih-scitt-agent-action-capsule", "draft-mih-sato-agent-accountability-composition",
               "draft-mih-scitt-checkpointed-local-log", "draft-mih-agent-evidence-layer"]
FAMILY_N = sum(1 for d in SPECS["drafts"] if d["role"] == "family" and _posted(d))


def _home_drafts() -> list[dict]:
    by_name = {d["name"]: d for d in SPECS["drafts"] if d.get("name")}
    return [by_name[n] for n in HOME_DRAFTS if n in by_name and _posted(by_name[n])]


def spec_home_html() -> str:
    """The home page's drafts block: four drafts with revision and Datatracker status, and a link to all of them."""
    items = []
    for d in _home_drafts():
        dt = _posted(d)
        items.append(f'<li><span class="sp-short">{d["short"]}</span>'
                     f'<a href="{DT_DOC}{d["name"]}/">{d["name"]} <code>-{dt["rev"]}</code> &#x2197;</a>'
                     f'<span class="sp-st">{draft_status(dt)}</span></li>')
    return (
        '<h2 id="drafts">The drafts</h2>\n'
        "    <p>Individual Internet-Drafts, submitted for discussion: not adopted by a working group, and not standards. "
        f'Revision and status are read from the IETF Datatracker when the site is built (last read {DT["fetched"]} UTC).</p>\n'
        '    <ul class="spec-list">\n      ' + "\n      ".join(items) + "\n    </ul>\n"
        f'    <p><a class="more" href="/docs/specifications.html">All {FAMILY_N} drafts, with their test vectors &rarr;</a></p>')


def footer_drafts_html() -> str:
    links = [f'<a href="{DT_DOC}{d["name"]}/">{d["short"]} &#x2197;</a>' for d in _home_drafts()]
    return "\n          ".join(links + ['<a href="/docs/specifications.html">All specifications</a>'])


# ---------------------------------------------------------------------------
# Shared chrome
# ---------------------------------------------------------------------------
CSS = """
  :root{
    --ink:#0B0E14; --ink-2:#161B25; --paper:#FCFCFA; --paper-2:#F4F4F0;
    --line:#E3E3DC; --line-2:#2A313F;
    --muted:#5C6573; --muted-2:#6B7280;
    --accent:#3A5BD9; --accent-soft:#EAEEFC;
    --verify:#127A52; --verify-soft:#E6F2EC;
    --mono:'IBM Plex Mono',ui-monospace,SFMono-Regular,Menlo,monospace;
  }
  *{margin:0;padding:0;box-sizing:border-box}
  html{scroll-behavior:smooth}
  body{font-family:'Inter',system-ui,sans-serif;background:var(--paper);color:var(--ink);line-height:1.65;-webkit-font-smoothing:antialiased}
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
  pre.code .fn{color:#7FB4FF} pre.code .ok{color:#54D08A;font-weight:600}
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
    ("Stories", "The problem, then four stories", [
        ("problem", "/docs/problem.html", "The problem", "The problem",
         "An agent's own log is the only record of what it did, and nobody else can check it."),
        ("capsule", "/docs/capsule.html", "The capsule", "The capsule",
         "One record per action: what went in and what came out, by digest, with an id anyone can recompute."),
        ("composition", "/docs/composition.html", "Composition", "Composition",
         "Records from several parties join on a shared digest, so no one party's log has to speak for the others."),
        ("local-log", "/docs/local-log.html", "The checkpointed local log", "The checkpointed local log",
         "Each producer keeps its own append-only log and registers small signed checkpoints, so history can't be quietly rewritten."),
        ("evidence-layer", "/docs/evidence-layer.html", "The evidence layer", "The evidence layer",
         "Ask for evidence, get a bundle that says what it left out, reveal only what you choose, and settle with both sides' records."),
    ]),
    ("Walkthroughs", "Walkthroughs: real examples, slot by slot", [
        ("how-it-works", "/docs/how-it-works.html", "How it works", "How it works",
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
        ("quickstart", "/docs/quickstart.html", "Quickstart (capsule-emit)", "Quickstart (capsule-emit)",
         "Seal a first capsule with one implementation, capsule-emit, then verify it."),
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
    "index.html": ("standard", None),
    "ip.html": ("docs", "ip"),
    "docs/explore.html": ("verify", "explore"),
    "docs/log.html": ("verify", "log"),
    "extensions/a2a-task-evidence/v1/index.html": ("docs", None),
    "profiles/a2a-task-evidence/aac-cll-scitt/v1/index.html": ("docs", None),
}

# ---------------------------------------------------------------------------
# Shared chrome: header (with a mobile menu), sidebar, prev/next, footer
# ---------------------------------------------------------------------------
CHROME_CSS = """
  /* shared chrome (tools/build_docs.py) */
  nav{position:sticky;top:0;z-index:50;background:rgba(252,252,250,0.92);backdrop-filter:blur(10px);border-bottom:1px solid var(--line)}
  .nav-in{max-width:1140px;margin:0 auto;padding:14px 32px;display:flex;align-items:center;justify-content:space-between;gap:18px}
  .brand{display:flex;align-items:center;gap:10px;font-weight:600;font-size:15px;letter-spacing:-0.2px;text-decoration:none;color:var(--ink);white-space:nowrap}
  .brand .glyph{width:22px;height:22px;border:1.5px solid var(--ink);border-radius:5px;position:relative;flex-shrink:0}
  .brand .glyph::after{content:'';position:absolute;inset:4px;border-left:1.5px solid var(--accent);border-bottom:1.5px solid var(--accent);transform:rotate(-45deg) translate(1px,-1px)}
  .nav-links{display:flex;gap:22px;align-items:center}
  .nav-links a{font-size:13.5px;color:var(--muted);text-decoration:none;transition:color .15s;white-space:nowrap}
  .nav-links a:hover{color:var(--ink)}
  .nav-links a.active{color:var(--ink);font-weight:600}
  .nav-ghost{font-family:var(--mono);font-size:13px;border:1px solid var(--line);padding:7px 14px;border-radius:7px;color:var(--ink)!important}
  .nav-ghost:hover{border-color:var(--ink)}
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
    html.js .nav-ghost{border:none;padding:10px 0;font-family:inherit;font-size:15px}
  }
  @media(max-width:560px){ .wrap{padding-left:16px;padding-right:16px} footer{padding:36px 0 44px} .foot-cols{gap:28px} }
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


def nav_html(active: str) -> str:
    def a(key, href, label, extra=""):
        cls = ' class="active"' if key == active else ""
        return f'      <a{cls}{extra} href="{href}">{label}</a>'
    return "\n".join([
        '<nav aria-label="Site">',
        '  <div class="nav-in">',
        '    <a class="brand" href="/"><span class="glyph"></span> Agent Action Capsule</a>',
        '    <button class="nav-toggle" type="button" aria-expanded="false" aria-controls="nav-links"><span class="bars" aria-hidden="true"></span>Menu</button>',
        '    <div class="nav-links" id="nav-links">',
        a("docs", "/docs/", "Stories"),
        a("specifications", "/docs/specifications.html", "Specifications"),
        a("verify", "/docs/verify-a-capsule.html", "Verify"),
        a("implementations", "/docs/implementations.html", "Implementations"),
        a("governance", "/docs/governance.html", "Governance"),
        f'      <a class="nav-ghost" href="{ORG_URL}">Source &#x2197;</a>',
        "    </div>",
        "  </div>",
        "</nav>",
    ])


# One footer for every page (2026-09-26 review: there were four variants).
FOOTER = f"""<footer>
  <div class="wrap">
    <div class="foot-in">
      <div class="foot-brand">
        <a class="brand" href="/"><span class="glyph"></span> Agent Action Capsule</a>
        <p>An open, individual profile (an IETF Internet-Draft; not WG-adopted) built on the SCITT Architecture (<a href="https://www.rfc-editor.org/rfc/rfc9943" style="color:inherit">RFC&nbsp;9943</a>), for verifiable records of agent actions. Stewarded today by Action State Group, built to be donated to a neutral home.</p>
      </div>
      <div class="foot-cols">
        <div class="foot-col">
          <h2>Read</h2>
          <a href="/docs/">The four stories</a>
          <a href="/docs/specifications.html">Specifications</a>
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
          <a href="/talks/lf-aaif-scitt-aac-cll-cpb-2026-09-02.pdf">Talk slides (Sep 2026) &#x2197;</a>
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


def index_groups_html() -> str:
    out = []
    for _, heading, items in TOC:
        out.append(f'<div class="idx-group">\n  <h2>{heading}</h2>\n  <div class="cards">')
        for _, href, _, title, desc in items:
            out.append(f'    <a class="dcard" href="{href}"><div class="n">{title}</div><div class="d">{desc}</div></a>')
        out.append("  </div>\n</div>\n")
    return "\n".join(out)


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
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=IBM+Plex+Mono:wght@400;500;600&display=swap" rel="stylesheet">
<style>{css}</style>
{chrome_head}
</head>
<body>
<a class="skip" href="#main">Skip to content</a>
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
        chrome_head=_mark("head", CHROME_HEAD), nav=_mark("nav", nav_html(NAV_KEY.get(slug, "docs"))),
        footer=_mark("footer", FOOTER), chrome_js=_mark("js", CHROME_JS),
        sidebar=_mark("side", sidebar_html("index" if is_index else slug)),
        crumb=crumb, body=body, extra_head=head, extra_js=js,
        nxt="" if is_index else _mark("next", next_block(slug)),
    )


# ---------------------------------------------------------------------------
# Page content
# ---------------------------------------------------------------------------
PAGES = {}

PAGES["quickstart"] = dict(
    title="Quickstart: seal your first capsule",
    desc="Seal an agent action as a verifiable capsule with one seal() call, witness it via a transparency log, and verify the result. Copy-paste-runnable.",
    crumb="Guides",
    body="""
<h1>Quickstart: seal your first capsule</h1>
<p class="lede">From install to a signed, verified record in a few minutes &mdash; using <code>seal()</code>, the canonical one-call API &mdash; and to a witnessed one with one setting.</p>

<h2>1. Install</h2>
<pre class="code"><code>pip install capsule-emit</code></pre>

<div class="callout"><strong>Where you start matters.</strong> <code>seal()</code> signs by default, async and non-blocking &mdash; no signup, no key. Out of the box nothing leaves your process: you get a signed, structured record in a local ledger store you can verify offline, and your checkpoints stay self-attested until you name a witness. One config change, <code>CAPSULE_WITNESS_URL</code>, sends them to a witness when you&rsquo;re ready. See <a class="ln" href="https://agentactioncapsule.org/#adopt-ladder">the adoption ladder</a>.</div>

<h2>2. Seal an action</h2>
<p>Call <code>seal()</code> once at each consequential action &mdash; the payload is the first positional argument, never a keyword. <code>action</code>, <code>operator</code>, <code>developer</code>, and <code>agent_output</code> are what you'll always pass; <code>model</code>, <code>verdict</code>, and <code>effect</code> are optional (adapters fill in what they can &mdash; the MCP adapter, for example, sees the tool boundary, not the LLM, so pass <code>model</code> explicitly there if you want it sealed).</p>
<pre class="code"><code><span class="k">from</span> capsule_emit <span class="k">import</span> seal

<span class="k">def</span> place(vendor, total, po_number):  <span class="c"># stand-in for your tool logic</span>
    <span class="k">return</span> {<span class="s">"po_number"</span>: po_number, <span class="s">"status"</span>: <span class="s">"accepted"</span>}

result = place(<span class="s">"Frobozz Supply"</span>, <span class="s">"4210.00"</span>, <span class="s">"PO-0047"</span>)

cap = seal(
    {<span class="s">"vendor"</span>: <span class="s">"Frobozz Supply"</span>, <span class="s">"total"</span>: <span class="s">"4210.00"</span>},  <span class="c"># payload &mdash; first arg; monetary values are strings, not floats</span>
    action=<span class="s">"submit_order"</span>,
    operator=<span class="s">"acme-co"</span>,                <span class="c"># accountable tenant</span>
    developer=<span class="s">"po-agent@v1"</span>,           <span class="c"># agent identity + version</span>
    agent_output=result,
    model={<span class="s">"provider"</span>: <span class="s">"example-provider"</span>, <span class="s">"model_id"</span>: <span class="s">"example-model"</span>},
    verdict=<span class="s">"executed"</span>,               <span class="c"># a verdict_class: executed | blocked | denied | …</span>
    effect={<span class="s">"type"</span>: <span class="s">"submit_order"</span>, <span class="s">"status"</span>: <span class="s">"dispatched"</span>},
)
print(cap.capsule_id, cap.signature)   <span class="c"># sealed and signed; recorded in ./capsule-ledger/</span></code></pre>
<div class="callout"><strong>Adapter shortcut:</strong> if you use MCP, LangChain, CrewAI, or Goose, a thin adapter seals on every tool call &mdash; the fields above are what every adapter fills in automatically. See the <a class="ln" href="https://github.com/action-state-group/capsule-emit/tree/main/docs/adapters">capsule-emit adapter docs</a>.</div>

<h2>3. Where it's witnessed</h2>
<p>Every <code>seal()</code> folds the capsule into your ledger's checkpoint stream: roughly every 100 entries (or 15 minutes), a signed checkpoint of the whole ledger &mdash; never capsule content &mdash; is cut. Where it goes is your choice: with no witness named, it stays in your process, self-attested, and <code>seal()</code> prints a one-time notice saying so. Set <code>CAPSULE_WITNESS_URL</code> (or pass <code>witness_url=&hellip;</code>) to a witness you choose &mdash; the public one, a SCITT Transparency Service at <a class="ln" href="https://witness.agentactioncapsule.org">witness.agentactioncapsule.org</a> (<code>CAPSULE_WITNESS_URL=https://witness.agentactioncapsule.org</code>, no signup, no key), or your own. Set <code>CAPSULE_WITNESS=off</code> (or pass <code>witness=False</code>) to seal fully offline and silence the notice. The older per-capsule <em>anchor</em> channel (<code>cap.anchored</code>, <code>anchor=True</code> / <code>CAPSULE_ANCHOR=legacy-on</code>) is a legacy, explicit opt-in kept only as a rollback path &mdash; it has not been the default egress path since 0.5.0. See the <a class="ln" href="https://agentactioncapsule.org/#adopt-ladder">adoption ladder</a> for the full rung-by-rung path.</p>

<h2>4. Verify</h2>
<p>Each <code>seal()</code> also writes the sealed capsule to a ledger store directory, <code>./capsule-ledger/</code> by default (its signing key sits beside it as <code>capsule-ledger.signing_key.pem</code>) &mdash; that&rsquo;s what you verify, offline:</p>
<pre class="code"><code><span class="c"># verify the ledger store, offline &mdash; no keys or network needed</span>
capsule-emit verify --store ./capsule-ledger

  <span class="ok">VALID</span>

1/1 <span class="ok">VALID</span></code></pre>
<div class="callout warn"><strong>Two verify surfaces, not one:</strong> <code>agent-action-capsule verify</code> (the spec package's own CLI, bundled as a <code>capsule-emit</code> dependency) checks structural/digest conformance only. <code>capsule-emit verify</code> runs that same check <em>plus</em> the producer-envelope check: a capsule with an altered <code>signature</code> but an otherwise-untouched digest still reads <code>ok</code> under <code>agent-action-capsule verify</code> and fails <code>INVALID</code> under <code>capsule-emit verify</code>. Use <code>capsule-emit verify --store</code> for the full check.</div>
<h2>Adapters: seal from your framework</h2>
<p>You don&rsquo;t have to call <code>seal()</code> by hand. Thin adapters seal one capsule per tool call across the framework you already use &mdash; MCP / any callable (a decorator), LangChain / LangGraph (a callback), CrewAI (a tool wrap), and <strong>Goose</strong> (companion MCP server or <code>@emitter.tool()</code> decorator, verified against Goose v1.39.0). A gateway integration (<strong>agentgateway</strong>) seals at the chokepoint every consequential action flows through &mdash; one policy point instead of N integrations (via the gateway's <code>mcpGuardrails</code> ExtMcp hook). Any custom loop works via one call at the tool boundary. Per-framework guides: <a class="ln" href="https://github.com/action-state-group/capsule-emit/tree/main/docs/adapters">docs/adapters/</a> &mdash; including the <a class="ln" href="https://github.com/action-state-group/capsule-emit/blob/main/docs/adapters/goose.md">Goose extension</a> and the <a class="ln" href="https://github.com/action-state-group/capsule-emit/blob/main/docs/adapters/agentgateway.md">agentgateway adapter</a>.</p>
<div class="callout">Next: <a class="ln" href="/docs/verify-a-capsule.html">verify a capsule</a> in detail &mdash; the hosted verifier, command line, and what each check covers.</div>
""",
)

VERIFY_BUNDLE_CSS = """
.vb textarea{width:100%;min-height:150px;font-family:var(--mono);font-size:12.5px;line-height:1.5;padding:12px;border:1px solid var(--line);border-radius:10px;background:#fff;color:var(--ink);resize:vertical}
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
.vb-note{font-size:13.5px;color:var(--muted)}
"""

# A page-level policy: this page has no use for the network after it loads, so it forbids it.
VERIFY_BUNDLE_HEAD = (
    '\n<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; '
    "script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
    "font-src https://fonts.gstatic.com; img-src 'self' data:; connect-src 'none'; "
    "base-uri 'none'; form-action 'none'\">"
)

VERIFY_BUNDLE_JS = r"""
<script type="module" id="bundle-verify">
const $ = (id) => document.getElementById(id);
const text = $("vb-text"), run = $("vb-run"), out = $("vb-out"), file = $("vb-file");
const LABEL = {
  records: "Record identity", signatures: "Producer signatures", graph_closure: "Graph closure",
  checkpoint: "Signed checkpoint", interval_coverage: "Interval coverage",
  per_record_membership: "Per-record membership", disclosures: "Disclosures",
};
const COPY = {
  verified: ["Verified: intact, and signed by the keys it carries",
    "Every strict check passed, and each record’s producer signature holds under the key the record carries. That shows the records and the checkpoint are unchanged since they were signed. Whether those keys belong to who you expect is not checked here; use <code>capsulectl verify</code> with a pinned key. It does not cover any countersignatures or producer self-reports in the bundle, and it does not show that the agent did the right thing. Rows marked withheld were not checked."],
  failed: ["Failed",
    "At least one check failed: something in the bundle does not match what it claims. The rows below name what failed. Do not rely on it."],
  incomplete: ["Incomplete",
    "Nothing failed, but some checks could not be shown to hold (for example an unsigned record, or no signed checkpoint). This is not a pass."],
  "cannot-check": ["Can’t check signatures in this browser",
    "This browser, or the way this page was opened, cannot run the signature or digest checks this needs, so no verdict is possible here. This is not a failure of the bundle. Open this page over https in a current Chrome, Firefox or Safari, or run <code>capsulectl verify</code>."],
  "checking": ["Checking…", "Running the strict checks in this page."],
  "not-a-bundle": ["Nothing to verify", "The input is not valid JSON."],
  "not-an-evidence-bundle": ["Nothing to verify", "This is JSON, but not an Evidence Bundle (its <code>bundle_kind</code> and <code>bundle_version</code> are not those of <code>evidence-bundle/v2</code>). This is not a failed check."],
};
const LABEL2 = { witnesses: "Witness receipts", parent_witness: "Parent-log witness", category_coverage: "Category coverage" };
const esc = (v) => String(v).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
function show(state, result) {
  const [title, body] = COPY[state];
  const cls = state === "not-an-evidence-bundle" ? "not-a-bundle" : state;
  let html = '<div class="vb-state ' + cls + '"><h3>' + title + "</h3><p>" + body + "</p>";
  if (result && result.claims) {
    html += '<table class="vb-claims"><thead><tr><th>Check</th><th>Result</th><th>Findings</th></tr></thead><tbody>';
    for (const c of result.claims.concat(result.beside || [])) {
      html += "<tr><td>" + esc(LABEL[c.name] || LABEL2[c.name] || c.name) + '</td><td class="' + esc(c.status) + '">' + esc(c.status) + "</td><td>" +
        (c.findings.length ? c.findings.map((f) => "<code>" + esc(f) + "</code>").join(" ") : "&mdash;") + "</td></tr>";
    }
    html += '</tbody></table><p class="vb-note">Row names are the Evidence Bundle draft’s names for its checks; <a class="ln" href="/docs/evidence-layer.html">the evidence layer</a> explains the checks.</p>';
    const bad = result.records.filter((r) => !r.identityOk || r.signature !== "authored");
    if (bad.length) {
      html += '<p class="vb-note">Records without a verified signature: ' +
        bad.map((r) => "<code>" + esc(r.capsuleId.slice(0, 12)) + "&hellip;</code> (" + esc(r.signature) + ")").join(", ") + ".</p>";
    }
  }
  out.innerHTML = html + "</div>";
  out.hidden = false;
}
let lib, current = 0;
function reset() { current++; out.hidden = true; out.innerHTML = ""; }
async function load() {
  if (!lib) {
    const [v, c] = await Promise.all([import("./vendor/aac-bundle-verifier.js"), import("./vendor/bundle-check.js")]);
    lib = { check: (t) => c.checkBundleText(t, v) };
  }
  return lib;
}
run.addEventListener("click", async () => {
  const mine = ++current;
  run.disabled = true;
  show("checking");
  try {
    const { check } = await load();
    const r = await check(text.value);
    if (mine !== current) return;
    show(r.state === "not-a-bundle" && r.detail === "not-an-evidence-bundle" ? r.detail : r.state, r);
  } catch (e) {
    if (mine !== current) return;
    out.innerHTML = '<div class="vb-state not-a-bundle"><h3>The verifier did not run</h3><p>This page could not load or run its verifier (' + esc((e && e.message) || e) + '). That is not a verdict on your bundle. Use <code>capsulectl verify</code> instead.</p></div>';
    out.hidden = false;
  } finally {
    if (mine === current) run.disabled = false;
  }
});
text.addEventListener("input", () => { reset(); run.disabled = false; });
file.addEventListener("change", async () => {
  const f = file.files && file.files[0];
  if (!f) return;
  reset();
  run.disabled = true;
  const mine = current;
  try {
    const t = await f.text();
    if (mine === current) text.value = t;
  } finally {
    if (mine === current) run.disabled = false;
  }
});
$("vb-clear").addEventListener("click", () => { text.value = ""; file.value = ""; reset(); run.disabled = false; });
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
    <button type="button" id="vb-run">Verify bundle</button>
    <button type="button" id="vb-clear" class="alt">Clear</button>
  </div>
  <div class="vb-out" id="vb-out" role="status" aria-live="polite" hidden></div>
</div>
<p><strong>What this checks.</strong> Each record&rsquo;s identity (its digest recomputed from its bytes), each record&rsquo;s producer signature against the key the record carries, the signed checkpoint, graph closure, interval coverage and per-record membership proofs, the disclosures overlay, and category coverage where the bundle carries what it needs (otherwise shown as withheld, not passed). A bundle that passes all of them is <em>verified</em>; one that fails any is <em>failed</em>; one where nothing failed but something could not be shown is <em>incomplete</em>.</p>
<p><strong>What it does not check.</strong> That the signing key belongs to anyone you trust: this page does not know your pinned key, so use <code>capsulectl verify</code> with a profile for that. Bound original artifacts, which are not in the bundle. Witness receipts against trusted witness keys: this page supplies no witness directory, so no witness is trusted (a malformed receipt still fails the bundle). And whether what the records say is true or the agent did the right thing.</p>
<p><strong>When this browser cannot check signatures.</strong> Signature checking needs Ed25519 from the browser&rsquo;s own crypto, which is available only on secure pages (https) in a current browser. Where it is missing &mdash; a page opened from a file, or an in-app viewer on a phone &mdash; the result is <em>Can&rsquo;t check signatures in this browser</em>, never <em>failed</em>. The bundle may be fine; this page just cannot tell.</p>

<h2>Check a receipt or statement: the hosted verifier</h2>
<p>The hosted verifier checks a single receipt or signed statement, not an Evidence Bundle. Paste a receipt or statement (and a key, if you want the signature checked) and read the verdict and reasons. It is stateless &mdash; nothing you submit is stored.</p>
<div class="callout">Open <a class="ln" href="https://verify.agentactioncapsule.org">verify.agentactioncapsule.org</a>. The page runs the identical library you can install locally; for maximal privacy, verify locally instead.</div>

<h2>On the command line</h2>
<pre class="code"><code>pip install capsule-emit
capsule-emit verify --store ./capsule-ledger   <span class="c"># the ledger store seal() writes by default</span>

  <span class="ok">VALID</span>

1/1 <span class="ok">VALID</span></code></pre>
<p><code>capsule-emit verify</code> recomputes every capsule's digest and chain link with the reference verifier from <code>agent-action-capsule</code> (which ships as a dependency, and whose own <code>agent-action-capsule verify</code> runs that structural check alone) <em>and</em> checks each producer signature it finds. A tampered record prints <code>INVALID</code> and the command exits 1. Neither check needs the network.</p>

<h2>With the Go CLI: <code>capsulectl</code></h2>
<p>If you would rather not run Python, <code>capsulectl</code> is a standalone Go binary (built on capsule-emit&rsquo;s Go module, <code>capsule-emit/go</code>) that seals and verifies its own artifact records &mdash; it does not read the Python ledger store above, so use it end to end. Only pre-releases exist so far: <a class="ln" href="https://github.com/action-state-group/capsule-cli/releases">the latest pre-release</a> has binaries for Linux (amd64, arm64) and macOS (arm64), with a <code>SHA256SUMS</code> file and a Sigstore bundle. Or install it from source with Go 1.27 or later (the command below). Then create a profile that pins the producer's public key, seal a request (format in the <a class="ln" href="https://github.com/action-state-group/capsule-cli#seal-request-and-stored-artifact">capsule-cli README</a>), and verify:</p>
<pre class="code"><code>go install github.com/action-state-group/capsule-cli/cmd/capsulectl@latest
capsulectl key generate --output producer.seed        <span class="c"># prints the public key</span>
capsulectl profile create --name local --type jsonl --jsonl-path ./capsules \\
  --signing-key-file producer.seed --trusted-key PRODUCER_PUBLIC_KEY_HEX
echo '{"spec_version":"capsule-seal-request/v1","capsule":{"ActionID":"demo-1","ActionType":"fyi","Operator":"example-operator","Developer":"example-developer","Timestamp":"2026-09-27T12:00:00Z"},"payload":{"case":1}}' > request.json   <span class="c"># the README's example request</span>
capsulectl seal --profile local --request request.json --output artifact.json
capsulectl verify --profile local --capsule artifact.json

{"artifacts":{"payload":{"State":"present","Bound":true,"Verified":true}},
 "capsule_identity":"<span class="ok">passed</span>", &hellip;, "producer_signature_and_trust":"<span class="ok">passed</span>", &hellip;}</code></pre>
<p><code>capsulectl verify</code> recomputes the capsule's identity, checks the producer signature against the key your profile pins, and checks each bound original. A changed byte, or a producer key the profile does not trust, fails the check and the command exits non-zero. No network is needed.</p>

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
<p>Why each check exists is in the stories: <a class="ln" href="/docs/capsule.html">the capsule</a> (its id and signature) and <a class="ln" href="/docs/local-log.html">the checkpointed local log</a> (inclusion and consistency).</p>
""",
)

PAGES["governance"] = dict(
    title="Governance — how the project is run, and where it's headed",
    desc="The Agent Action Capsule is open and built to be donated. Stewarded today by Action State Group with the explicit intent to transfer the profile, trademark, and reference services to a neutral foundation. Governance modeled on Linux Foundation practice; co-maintainers welcome.",
    crumb="Project",
    body="""
<h1>Governance</h1>
<p class="lede">This project exists to produce a <strong>neutral, openly governed</strong> record layer for agent actions — and to give it away. This page states how it's run today, the principles it holds to, and the concrete path to a neutral home.</p>

<h2>Why governed this way</h2>
<p>Verifiable records of what AI agents do are infrastructure the whole ecosystem depends on. We think AI safety and open standards matter far too much for that layer to be controlled by any single company — so the design goal from day one is to donate it. The maintainers have stewarded openly and neutrally governed software before (the Presto Foundation, under the Linux Foundation), and this project is modeled on that practice.</p>

<h2>Principles</h2>
<table class="t">
  <tbody>
    <tr><th>Open</th><td>Apache-2.0 tooling; the specification under the IETF Trust's terms (BCP 78/79, code components under the Revised BSD License). Developed in public.</td></tr>
    <tr><th>Vendor-neutral</th><td>No required product; the specification favors no vendor. Any party can implement, run, and witness — including in their own environment.</td></tr>
    <tr><th>Verifiable</th><td>Decisions, like capsules, happen in the open: public issues, public PRs, public discussion.</td></tr>
    <tr><th>Donate by design</th><td>The profile, the trademark, and the reference services are intended to transfer to a neutral foundation as the ecosystem matures.</td></tr>
  </tbody>
</table>

<h2>Where it stands today</h2>
<p>The project is <strong>stewarded by Action State Group</strong>, which also operates the reference services (the public transparency log and the hosted verifier) for now. This is the honest current state: a single steward, structured to become neutral — not yet a multi-party foundation. We say so plainly rather than imply neutrality the structure doesn't yet have.</p>

<h2>Roles</h2>
<table class="t">
  <tbody>
    <tr><th>Contributors</th><td>Anyone who opens an issue or PR. Contributions are made under the DCO (sign-off); no CLA.</td></tr>
    <tr><th>Maintainers</th><td>Review and merge changes, cut releases, and steward each repo. Co-maintainers from other organizations are explicitly welcome — earning merge rights through sustained, quality contribution.</td></tr>
    <tr><th>Technical Steering (planned)</th><td>As independent maintainers join, a lightweight Technical Steering Committee will take over cross-repo decisions — the standard Linux-Foundation-style model.</td></tr>
  </tbody>
</table>

<h2>How decisions are made</h2>
<p>Changes happen by pull request and public discussion, with lazy consensus among maintainers; significant changes get an issue first. The <em>specification</em> evolves through the IETF process — it's an individual Internet-Draft (<a class="ln" href="https://datatracker.ietf.org/doc/draft-mih-scitt-agent-action-capsule/">draft-mih-scitt-agent-action-capsule</a>), and the goal is to bring it to the SCITT working group, where the WG — not this project — decides its standing.</p>

<h2>Conformance to the final standard</h2>
<p>The SCITT Architecture is published as <a class="ln" href="https://www.rfc-editor.org/rfc/rfc9943">RFC&nbsp;9943</a> and COSE Receipts as <a class="ln" href="https://www.rfc-editor.org/rfc/rfc9942">RFC&nbsp;9942</a>; related specifications, such as the CCF receipt profile and SCRAPI, are still Internet-Drafts. This profile is built to <strong>track them</strong>: as those specifications advance, the profile and its reference implementations will be updated to conform to the final versions, and any breaking changes will be versioned and documented. Building on it today should not strand you when the standard lands.</p>

<h2>The path to a neutral foundation</h2>
<p>Donation is a commitment, not just a hope. The intended sequence:</p>
<table class="t">
  <thead><tr><th>Trigger</th><th>What transfers</th></tr></thead>
  <tbody>
    <tr><th>Independent implementers + a stable profile</th><td>governance moves to a Technical Steering Committee with multi-org maintainers</td></tr>
    <tr><th>Foundation home selected</th><td>the <code>agentactioncapsule.org</code> domain, the &ldquo;Agent Action Capsule&rdquo; trademark, and the reference services transfer to the neutral home</td></tr>
    <tr><th>Spec adoption</th><td>change control of the profile follows the IETF process on WG adoption / RFC publication</td></tr>
  </tbody>
</table>
<p>Candidate homes are neutral, foundation-style bodies in the open-source / standards world; the specific home will be chosen with the community rather than announced unilaterally.</p>

<h2>Scope &amp; boundaries</h2>
<p>The open project is the <strong>record layer</strong>: the profile, the producer (with example constraint manifests), the verifier, and a witness service. Acting on declared constraints at runtime — <em>enforcement</em> — is a separate concern that composes with a policy gateway. The capsule records what happened; it does not gate. We call that boundary out so the boundary between the open record layer and runtime enforcement is explicit, not implied.</p>

<div class="callout">Want to help shape it? Open an issue or PR on <a class="ln" href="https://github.com/action-state-group">GitHub</a>, comment on the <a class="ln" href="https://datatracker.ietf.org/doc/draft-mih-scitt-agent-action-capsule/">draft</a>, or write <a class="ln" href="mailto:spec@actionstate.ai">spec@actionstate.ai</a>. Join the conversation on <a class="ln" href="https://github.com/action-state-group">GitHub</a>.</div>
""",
)

PAGES["glossary"] = dict(
    title="Glossary",
    desc="Definitions of the core terms: SCITT, COSE_Sign1, Signed Statement, Receipt, VDS, STH, inclusion proof, consistency proof.",
    crumb="Reference",
    body="""
<h1>Glossary</h1>
<p class="lede">The core vocabulary of the Agent Action Capsule and the transparency layer it builds on.</p>
<table class="t">
  <thead><tr><th>Term</th><th>Definition</th></tr></thead>
  <tbody>
    <tr><th>SCITT</th><td>Supply Chain Integrity, Transparency, and Trust &mdash; the IETF working group and architecture for registering signed statements in transparency services. Its Architecture is published as <a class="ln" href="https://www.rfc-editor.org/rfc/rfc9943">RFC&nbsp;9943</a> and COSE Receipts as <a class="ln" href="https://www.rfc-editor.org/rfc/rfc9942">RFC&nbsp;9942</a>; some related specifications, such as the CCF receipt profile, are still Internet-Drafts.</td></tr>
    <tr><th>SCITT profile</th><td>A specialization of the general SCITT signed-statement format for a domain. The Agent Action Capsule is the profile for <em>agent actions</em> &mdash; it builds on SCITT/COSE and interoperates with any SCITT transparency service, rather than being a separate standard.</td></tr>
    <tr><th>COSE</th><td>CBOR Object Signing and Encryption &mdash; the signature format used for statements and receipts.</td></tr>
    <tr><th>COSE_Sign1</th><td>A single-signer COSE structure: one signature over a protected header and payload. The envelope an Agent Action Capsule uses.</td></tr>
    <tr><th>Signed Statement</th><td>A COSE_Sign1 claim about something &mdash; here, an agent action. Here, the registration statement that carries a capsule&rsquo;s id.</td></tr>
    <tr><th>Agent Action Capsule</th><td>The profile in this project: a JSON record (<code>application/agent-action-capsule+json</code>) of one action and its input and output digests. Its 32-byte id is what a producer signs in a Producer Envelope and what is registered, as an <code>application/agent-action-capsule-id</code> Signed Statement.</td></tr>
    <tr><th>Transparency Service</th><td>A service that registers Signed Statements into an append-only log, issues receipts, and publishes tree heads and proofs.</td></tr>
    <tr><th>Transparency log</th><td>The public, append-only log a Transparency Service maintains. It is publicly readable &mdash; anyone can fetch its entries and verify any one of them; nothing is taken on trust.</td></tr>
    <tr><th>Ledger</th><td>Your <em>local</em> append-only trail of capsules (e.g. the <code>./capsule-ledger/</code> store directory <code>seal()</code> writes by default) &mdash; distinct from the public transparency log. The ledger is yours; the transparency log is the shared, witnessed record.</td></tr>
    <tr><th>Receipt</th><td>A signed proof, returned by a transparency service, that a statement was included in its log. Verifiable offline against the log key.</td></tr>
    <tr><th>VDS</th><td>Verifiable Data Structure &mdash; how a log proves inclusion and consistency. <code>vds=1</code> is RFC9162_SHA256; <code>vds=2</code> is CCF (ccf.v1).</td></tr>
    <tr><th>Inclusion proof</th><td>Evidence that a specific leaf is part of the log at a given size &mdash; answers &ldquo;is my record in the log?&rdquo;</td></tr>
    <tr><th>Consistency proof</th><td>Evidence that one tree head is an append-only extension of an earlier one &mdash; answers &ldquo;did the log stay honest?&rdquo;</td></tr>
    <tr><th>STH</th><td>Signed Tree Head &mdash; the log's current Merkle root and size, signed, so verifiers and auditors can pin its state.</td></tr>
    <tr><th>Merkle tree</th><td>A hash tree whose root commits to every leaf; the structure behind RFC&nbsp;9162 inclusion and consistency proofs.</td></tr>
    <tr><th>RFC 9162</th><td>Certificate Transparency 2.0 &mdash; the published RFC whose SHA-256 Merkle proofs back <code>vds=1</code>.</td></tr>
    <tr><th>CCF</th><td>Confidential Consortium Framework &mdash; an open-source confidential ledger framework whose receipts back <code>vds=2</code>.</td></tr>
    <tr id="disposition"><th>Disposition</th><td>How an action was disposed, recorded in every capsule &mdash; refusals included. Its <code>verdict_class</code> is one of the spec's registered values: <code>executed</code>, <code>blocked</code>, <code>hitl_dispatched</code>, <code>denied</code>, <code>timeout</code>, <code>errored</code>, <code>engine_failure</code>, <code>deferred</code>, <code>needs_decision</code>, <code>expired</code>, <code>escalated</code>, <code>resolved</code>, <code>epoch_boundary</code>. Its <code>decision</code> is <code>accept</code>, <code>reject</code>, <code>needs_input</code> or <code>deferred</code>, and its <code>approver</code> is <code>human</code>, <code>policy</code> or <code>counterparty</code>. <em>Confirmed</em> is not a verdict: it is an effect status (the result was observed), and <code>confirms</code> is a chain relation. This is the one list the site uses.</td></tr>
    <tr><th>Witness vs <code>anchored</code></th><td>On this site a <strong>witness</strong> is a SCITT Transparency Service that registers checkpoints under a <a class="ln" href="https://github.com/action-state-group/capsule-anchor/blob/main/OPERATOR_GUIDE.md#registration-policy">published consistency policy</a>: it registers a checkpoint only if it extends the last checkpoint it registered for the same log (CLL -02 &sect;4.5), and it returns a Receipt. The Receipt proves the checkpoint is in the service's log. It does not mean the service agrees with the records. RFC 9943 has no role called &ldquo;witness&rdquo;; the word is this site's name for the service, and &ldquo;witnessed&rdquo; means registered with one. <code>anchored</code> is the specification's name for an assurance tier: a record whose chain has been registered with a transparency log, backed by a receipt a verifier has checked. Same event, two vocabularies. The site avoids &ldquo;anchor&rdquo; as a verb because it collides with &ldquo;trust anchor&rdquo;. The service's source is still named <code>capsule-anchor</code>.</td></tr>
  </tbody>
</table>
""",
)

# Witness directory -- generated from data/witnesses.json, a copy of capsule-emit's root
# witnesses.json (the source of truth; rows are added there by pull request).
WITNESSES = json.loads((OUT.parent / "data" / "witnesses.json").read_text(encoding="utf-8"))["witnesses"]
BINDING_LABEL = {"cll": "CLL <code>POST /checkpoints</code>", "rekor": "Rekor <code>dsse</code> entry",
                 "scrapi": "SCRAPI <code>POST /entries</code>"}
BINDING_GRADES = {"cll": "the service's own label, if any: <code>countersigned-observed</code> or <code>mmr-verified</code>",
                  "rekor": "<code>countersigned-observed</code>",
                  "scrapi": "the receipt's own label, else <code>countersigned-observed</code>"}


def witness_rows_html() -> str:
    rows = []
    for w in sorted(WITNESSES, key=lambda r: (r["name"].casefold(), r["endpoint"])):
        e = html.escape
        binding = w.get("binding", "cll")
        keys = "<br>".join(f"<code>{e(k[:16])}&hellip;</code>" for k in w["key_ids"])
        rows.append(
            f'<tr><th>{e(w["name"])}</th><td><a class="ln" href="{e(w["endpoint"])}">{e(w["endpoint"])}</a></td>'
            f'<td>{BINDING_LABEL.get(binding, e(binding))}</td><td>{BINDING_GRADES.get(binding, "")}</td>'
            f'<td>{keys}</td><td>{e(w["since"])}</td></tr>')
    return "\n    ".join(rows)


PAGES["witnesses"] = dict(
    title="Witness directory",
    desc="Transparency services that accept a checkpointed-local-log checkpoint and return a receipt a verifier can check offline. Alphabetical; none privileged.",
    crumb="Reference",
    body=f"""
<h1>Witness directory</h1>
<p class="lede">A witness is a SCITT Transparency Service that registers checkpoints under a <a class="ln" href="https://github.com/action-state-group/capsule-anchor/blob/main/OPERATOR_GUIDE.md#registration-policy">published consistency policy</a> and returns a Receipt anyone can check offline. The list below is alphabetical by name and ordered by nothing else.</p>

<p>A Receipt shows that the checkpoint is included in that service&rsquo;s log. It does not mean the service agrees with anything the checkpointed log contains.</p>

<p>A checkpoint is witnessed more than once when it carries receipts from more than one operator. How many it needs is the <em>verifier's</em> choice: a policy such as &ldquo;two receipts, from two different operators&rdquo;, applied to the receipts that verify. No row is privileged: the reference verifier reads every row&rsquo;s keys the same way and has no key built in for any service. A verifier chooses which directory to use, and so which keys it accepts; being listed here is not that choice made for you.</p>

<table class="t">
  <thead><tr><th>Name</th><th>Endpoint</th><th>Binding</th><th>Receipt grades</th><th>Key ids</th><th>Since</th></tr></thead>
  <tbody>
    {witness_rows_html()}
  </tbody>
</table>

<h2>What a receipt grade says</h2>
<table class="t">
  <tbody>
    <tr><th><code>countersigned-observed</code></th><td>The service verified the checkpoint&rsquo;s signature and registered these exact bytes. It did not check the checkpoint against an earlier one from the same log. The name is the identifier the service emits in its Receipts; despite the word, it is not a second party&rsquo;s countersignature or co-signature: it records only what this one service checked.</td></tr>
    <tr><th><code>mmr-verified</code></th><td>The log is enrolled with the service, under a pinned key, as a native CLL log: an accumulator the service can check consistency proofs against. The checkpoint&rsquo;s signature verified under that key. A checkpoint that carries a consistency proof is registered only if the proof shows it extends the last checkpoint the service accepted for that log. The label itself does not say a proof was checked (the JSON form of a checkpoint never carries one); that is reported separately, as the continuity grade <code>continuity-witnessed</code>. The service does not hold the log&rsquo;s entries and does not rebuild its tree.</td></tr>
  </tbody>
</table>
<p>The grade is a label the service puts in its own Receipt, and a verifier reads it only from a Receipt that verifies. It says what that one service checked. Some Receipts carry no grade: the reference witness, <code>capsule-anchor</code>, grades only checkpoints from logs enrolled with it, <code>mmr-verified</code> for a native CLL log and <code>countersigned-observed</code> for a foreign one whose accumulator it cannot check, and never checks a consistency proof for a foreign log.</p>
<p>A grade is not a refusal. Under the <a class="ln" href="https://github.com/action-state-group/capsule-anchor/blob/main/OPERATOR_GUIDE.md#registration-policy">published policy</a>, a checkpoint from a log the service has never seen registers without a consistency check, because there is nothing yet to be consistent with. A later checkpoint that carries no consistency proof can also register, at a lower grade than one whose proof was checked, unless the service is set to refuse it. That is this service&rsquo;s own policy, and it is looser than CLL -02 &sect;4.5, under which such a checkpoint is refused. A checkpoint whose proof does not verify is refused.</p>
<p>A Rekor entry is always <code>countersigned-observed</code>: Rekor records that the bytes existed, signed by the log&rsquo;s key, at Rekor&rsquo;s integrated time, and never checks the log&rsquo;s consistency.</p>

<h2>Using more than one</h2>
<p>With <code>capsule-emit</code>, the binding is the URL's scheme, so one setting takes all three:</p>
<pre class="code"><code>export CAPSULE_WITNESS_URL="https://witness.example,rekor+https://rekor.sigstore.dev,scrapi+https://ts.example"</code></pre>
<p>Each checkpoint goes to each witness independently. One failing never blocks the others, and a failed one is retried later from the log itself.</p>

<h2>Adding a row</h2>
<p>Open a pull request that adds one row to <a class="ln" href="https://github.com/action-state-group/capsule-emit/blob/main/witnesses.json"><code>witnesses.json</code> &#x2197;</a> in <code>capsule-emit</code>, using its directory-row template. The fields are described in <a class="ln" href="https://github.com/action-state-group/capsule-emit/blob/main/docs/schemas/witnesses.schema.json">the schema &#x2197;</a>.</p>
""",
)

# Specifications -- generated from data/specifications.json + the Datatracker snapshot (see SPECS above).
PAGES["specifications"] = dict(
    title="Specifications",
    desc="The Agent Action Capsule Internet-Drafts: revision and status from the IETF Datatracker, test vectors, and the open-source implementations.",
    crumb="Reference",
    css="""
  table.t .dname{font-weight:400;font-family:var(--mono);font-size:12px;margin-top:4px;white-space:normal;word-break:break-all}
  table.t .dtitle{font-weight:400;font-size:12.5px;color:var(--muted);margin-top:2px;white-space:normal}
  table.t .dep{font-family:var(--mono);font-size:10px;letter-spacing:.06em;text-transform:uppercase;color:var(--muted);border:1px solid var(--line);border-radius:4px;padding:1px 5px;margin-left:4px}
  #spec-drafts th:first-child{min-width:220px}
""",
    body=f"""
<h1>Specifications</h1>
<p class="lede">The Internet-Drafts this site documents, the test vectors for each, and the open-source code that implements them.</p>

<p>Every draft here is an individual Internet-Draft submitted for discussion: not adopted by a working group, and not a standard. Revision and status are read from the <a class="ln" href="https://datatracker.ietf.org/">IETF Datatracker</a> when the site is built (last read {DT["fetched"]} UTC), so this page is never ahead of what is posted. A draft that has not been posted is listed without a link or a revision.</p>

<h2>Internet-Drafts</h2>
<table class="t" id="spec-drafts">
  <thead><tr><th>Draft</th><th>Revision</th><th>Status</th><th>Test vectors</th><th>Implementations</th></tr></thead>
  <tbody>
    {spec_rows_html()}
  </tbody>
</table>
<p>A row marked <em>dependency</em> is another author's draft that this family builds on; it is listed because the vectors here test against it.</p>

<h2 id="cited-by">Cited by other Internet-Drafts</h2>
<p>{cited_by_lead()} A citation is a reference in another individual draft; it is not an endorsement or adoption by that author or by any working group.</p>
<table class="t" id="spec-cited-by">
  <thead><tr><th>Citing draft</th><th>Title</th><th>Drafts in this family it cites</th></tr></thead>
  <tbody>
    {cited_rows_html()}
  </tbody>
</table>
<p>Read from the references the Datatracker parsed from each citing draft&rsquo;s latest revision (last read {CITED["fetched"]} UTC). Not counted: the family&rsquo;s own drafts, and a citation by a draft that shares an author with the draft it cites. A draft that names another only in its text, not in its references, is not seen.</p>

<h2>Implementations</h2>
<p>Who implements each draft, listed the same way for everyone, is on the <a class="ln" href="/docs/implementations.html">Implementations</a> page.</p>
""",
)

# ---------------------------------------------------------------------------
# The path: the problem, then four stories (capsule, composition, local log, evidence layer).
# Each story runs problem -> how the specification answers it -> a real run -> a figure.
# Figures are inline SVG drawn in the site palette, so they need no image files and follow the
# page's colours. On a phone a figure keeps its drawn width and scrolls inside its own frame, so
# its labels stay at a readable size instead of shrinking with the screen.
# Every real-run fact names its source: a repository path at a commit, or a run made for this page.
# ---------------------------------------------------------------------------
def dt_link(name: str, label: str | None = None) -> str:
    return f'<a class="ln" href="{DT_DOC}{name}/">{label or name}</a>'


STORY_CSS = """
  .fig{margin:10px 0 28px;border:1px solid var(--line);border-radius:12px;background:#fff;padding:18px 18px 14px}
  .fig .sc{overflow-x:auto;-webkit-overflow-scrolling:touch}
  .fig svg{display:block;width:100%;height:auto}
  .fig img{display:block;width:100%;height:auto}
  .fig figcaption{font-size:14px;color:var(--muted);margin-top:12px;max-width:65ch}
  .fig svg text{font-family:'Inter',system-ui,sans-serif;font-size:15px;fill:var(--ink)}
  .fig svg .mono{font-family:var(--mono);font-size:14px}
  .fig svg .mu{fill:var(--muted)}
  .fig svg .hd{font-weight:600}
  .fig svg .okt{fill:var(--verify);font-weight:600}
  .fig svg .act{fill:var(--accent);font-weight:600}
  .fig svg .b{fill:#fff;stroke:var(--ink);stroke-width:1.5}
  .fig svg .s{fill:var(--paper-2);stroke:var(--line);stroke-width:1.5}
  .fig svg .g{fill:var(--verify-soft);stroke:var(--verify);stroke-width:1.5}
  .fig svg .a{fill:var(--accent-soft);stroke:var(--accent);stroke-width:1.5}
  .fig svg .l{stroke:var(--ink);stroke-width:1.5;fill:none}
  .fig svg .lm{stroke:var(--muted-2);stroke-width:1.5;fill:none}
  .fig svg .d{stroke-dasharray:5 4}
  .fig svg .ah{fill:var(--ink)}
  .run{border-left:2px solid var(--verify);padding:2px 0 2px 18px;margin:8px 0 20px}
  .run p:last-child{margin-bottom:0}
  table.legs th{white-space:nowrap}
  .src{font-size:13px;color:var(--muted);overflow-wrap:anywhere}
  @media(max-width:640px){ .fig svg,.fig img{min-width:720px} .fig{padding:14px 12px 12px} }
"""

ARROW_DEFS = ('<defs><marker id="ah" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" '
              'orient="auto-start-reverse"><path class="ah" d="M0 0L10 5L0 10z"/></marker></defs>')


def figure(svg: str, caption: str, label: str) -> str:
    return (f'<figure class="fig"><div class="sc">{svg}</div>'
            f'<figcaption>{caption}</figcaption></figure>').replace("ARIA", label)


# --- The problem --------------------------------------------------------------------------------
FIG_PROBLEM = f"""<svg viewBox="0 0 720 270" role="img" aria-label="ARIA">{ARROW_DEFS}
  <rect class="b" x="20" y="30" width="276" height="180" rx="10"/>
  <text class="hd" x="40" y="60">The agent's operator</text>
  <rect class="s" x="40" y="78" width="240" height="30" rx="5"/><text class="mono" x="52" y="98">log line: paid 1000</text>
  <rect class="s" x="40" y="116" width="240" height="30" rx="5"/><text class="mono" x="52" y="136">log line: served model X</text>
  <rect class="s" x="40" y="154" width="240" height="30" rx="5"/><text class="mono" x="52" y="174">log line: 23:04 UTC</text>
  <path class="l" d="M302 120 H442" marker-end="url(#ah)"/>
  <text x="312" y="108">"Here's what</text><text x="312" y="146">my agent did."</text>
  <rect class="a" x="450" y="30" width="250" height="180" rx="10"/>
  <text class="hd" x="470" y="60">Someone who wasn't there</text>
  <text class="mu" x="470" y="84">a counterparty, an auditor,</text>
  <text class="mu" x="470" y="104">another agent</text>
  <text x="470" y="140">Was a line edited later?</text>
  <text x="470" y="166">Is anything missing?</text>
  <text x="470" y="192">Did it happen then?</text>
  <text class="mu" x="20" y="250">The only record is the operator's own, so every answer on the right is "trust me".</text>
</svg>"""

PAGES["problem"] = dict(
    title="The problem",
    desc="An agent acts, and the only record of what it did is its operator's own log, which nobody else can check.",
    crumb="The problem",
    css=STORY_CSS,
    body=f"""
<h1>The problem: an agent's own account is the only record</h1>
<p class="lede">An agent pays, books, sends or answers. Later someone else has to rely on what it did. All they have is the operator's log, and a log is the operator's word.</p>

<h2>The problem</h2>
<p>Logs are written by the party being asked about. A line can be edited after the fact, left out, or written with the wrong time, and the reader can't tell. Sharing the log to settle a question usually means sharing far more than the question needs: prompts, payloads, other customers' work.</p>
<p>It gets worse when agents work for different organisations. Two sides of one exchange each keep their own log. When they disagree, it is one log against the other, and there is nothing a third party can check.</p>

<h2>What the specifications do about it</h2>
<p>They don't make a log true. They make what was recorded checkable by someone who trusts neither side, from the bytes, offline. The four stories each take one piece:</p>
<ol>
  <li><a class="ln" href="/docs/capsule.html">The capsule</a>: one record per action, committing to its content by digest, with an id anyone can recompute.</li>
  <li><a class="ln" href="/docs/composition.html">Composition</a>: records from several parties join on a shared digest.</li>
  <li><a class="ln" href="/docs/local-log.html">The checkpointed local log</a>: an append-only history whose checkpoints are registered somewhere the producer doesn't control.</li>
  <li><a class="ln" href="/docs/evidence-layer.html">The evidence layer</a>: asking for evidence, answering with a bundle, revealing only part of it, and settling a payment from both sides' records.</li>
</ol>

<h2>On a real run</h2>
<div class="run">
<p>A demo node on a shared inference mesh served one request and sealed a record of it. The record says the node <code>mesh-node-demo-1</code> served <code>capsule-emit-poc/tiny-fixture-model:Q4_K_XL</code> at <code>2026-09-03T07:23:31.301211Z</code>. All three are the node's own word. What a check can add is narrower and firmer: the record's id recomputes from its bytes, the response digest is sealed with the request digest, and the record sits in the node's signed log. Which model ran, and whether the answer was right, stay open. No record check covers them.</p>
<p class="src">Source: <code>action-state-group/capsule-emit-mesh</code>, <code>ledger-checkpoint-demo/capsules.jsonl</code> line 1, at commit <code>8500e254a02bd6f5e145ab2d471a0f997cf2fa5a</code>.</p>
</div>

{figure(FIG_PROBLEM, "One party holds the only record. The questions a reader needs answered can't be answered from it.", "The agent's operator holds the only log and tells someone who wasn't there what the agent did. That person can't tell whether a line was edited, whether anything is missing, or whether the time is right.")}

""",
)


# --- 1. The capsule -----------------------------------------------------------------------------
FIG_CAPSULE = f"""<svg viewBox="0 0 720 290" role="img" aria-label="ARIA">{ARROW_DEFS}
  <rect class="s" x="20" y="30" width="150" height="46" rx="8"/><text x="36" y="59">request body</text>
  <rect class="s" x="20" y="110" width="150" height="46" rx="8"/><text x="36" y="139">completion body</text>
  <text class="mu" x="20" y="186">stay with the producer</text>
  <path class="l" d="M172 53 H194" marker-end="url(#ah)"/><path class="l" d="M172 133 H194" marker-end="url(#ah)"/>
  <rect class="b" x="200" y="30" width="160" height="46" rx="23"/><text class="mono" x="216" y="58">request_digest</text>
  <rect class="b" x="200" y="110" width="160" height="46" rx="23"/><text class="mono" x="212" y="138">response_digest</text>
  <text class="mono mu" x="200" y="186">SHA-256 over JCS</text>
  <path class="l" d="M362 53 H392" marker-end="url(#ah)"/><path class="l" d="M362 133 H392" marker-end="url(#ah)"/>
  <rect class="a" x="398" y="20" width="164" height="190" rx="10"/>
  <text class="hd" x="412" y="46">Capsule</text>
  <text class="mono" x="412" y="72">effect.type</text>
  <text class="mono" x="412" y="94">status</text>
  <text class="mono" x="412" y="116">request_digest</text>
  <text class="mono" x="412" y="138">response_digest</text>
  <text class="mono" x="412" y="160">operator, time</text>
  <text class="mono act" x="412" y="192">capsule_id</text>
  <path class="l" d="M564 115 H586" marker-end="url(#ah)"/>
  <rect class="g" x="590" y="20" width="112" height="190" rx="10"/>
  <text class="hd" x="604" y="46">Verifier</text>
  <text class="okt" x="604" y="80">&#x2713; id</text><text class="mu" x="604" y="100">recomputed</text>
  <text class="okt" x="604" y="134">&#x2713; signature</text><text class="mu" x="604" y="154">if present</text>
  <text class="okt" x="604" y="188">&#x2713; digests</text>
  <text class="mono" x="20" y="246">capsule_id = SHA-256( JCS( capsule without capsule_id ) )</text>
  <text class="mu" x="20" y="274">A producer may sign capsule_id in a COSE_Sign1 envelope. The signature is not part of the id.</text>
</svg>"""

PAGES["capsule"] = dict(
    title="The capsule",
    desc="One record per agent action: content committed by digest, an id anyone can recompute, and an optional signature.",
    crumb="Story 1 of 4",
    css=STORY_CSS,
    body=f"""
<h1>The capsule: a record of one action that anyone can check</h1>
<p class="lede">An Agent Action Capsule is a small JSON record of one agent action and how it came out, including refusals and timeouts. It holds digests of what went in and what came out, never the content, and its id is a hash of its own bytes.</p>

<h2>The problem</h2>
<p>A log line can change after it was written, and nobody downstream can tell. Sharing the line to make a point means sharing what's in it. A reader needs a record whose edits show, which they can check without seeing private content.</p>

<h2>How the specification answers it</h2>
<ul>
  <li><strong>Content by digest.</strong> The capsule carries <code>request_digest</code> and <code>response_digest</code>, SHA-256 over the canonical (JCS, RFC&nbsp;8785) form. The bodies stay with the producer. Whoever holds a body can rehash it and compare.</li>
  <li><strong>An id anyone can recompute.</strong> <code>capsule_id</code> is SHA-256 over the canonical capsule with <code>capsule_id</code> removed. A verifier recomputes it and never trusts the carried value.</li>
  <li><strong>Signing is separate.</strong> A producer may sign the 32-byte id in a COSE_Sign1 Producer Envelope. Adding or replacing a signature never changes the id. A valid signature shows which key signed, not who holds the key.</li>
  <li><strong>No label without evidence.</strong> A capsule that says <code>confirmed</code> must carry the response digest. A verifier re-derives the assurance level from what's in the bytes and reports overclaims.</li>
</ul>
<p>The capsule is a SCITT Signed Statement profile, so it travels through any SCITT Transparency Service (RFC&nbsp;9943) and its receipts (RFC&nbsp;9942).</p>

<h2>On a real run</h2>
<div class="run">
<p>An independent verifier, written by another organisation from the draft text alone (revision <code>-05</code>) before it read any expected value, using only the Python standard library, was run against the published capsule vectors (agent-action-capsule <code>v0.6.0</code>). It recomputed the same <code>capsule_id</code> on 94 of 94 cases and gave the expected result on 91 of 94. Two of the differences were cases where a vector contradicts a rule the text states. That is the point of a second implementation: it found them.</p>
<p class="src">Source: <a class="ln" href="https://github.com/Assault-Consulting/Palimpsests/blob/main/docs/interop/aac-verification-run-2/RUN-RECORD.md">Assault-Consulting/Palimpsests, run record &#x2197;</a>. Vectors: <a class="ln" href="https://github.com/action-state-group/agent-action-capsule/tree/main/vectors">agent-action-capsule/vectors &#x2197;</a>.</p>
</div>

{figure(FIG_CAPSULE, "The bodies stay local. Their digests go into the capsule, the capsule's id is a hash of the capsule, and a verifier recomputes all of it from the bytes.", "A request body and a completion body stay with the producer. Each is hashed into a digest. The digests go into a capsule with its effect type, status, operator and time. The capsule id is the SHA-256 of the capsule without the id. A verifier recomputes the id, checks a signature if present, and checks the digests.")}

<h2>What it does not show</h2>
<p>That the action happened in the world as described, that every action was recorded, or who holds the signing key. A capsule shows this action was recorded in this form. The next stories cover the rest: who else recorded it, and whether the history around it was kept intact.</p>

<h2>Read the draft</h2>
<p>{dt_link("draft-mih-scitt-agent-action-capsule")} &middot; {dt_link("draft-mih-scitt-agent-action-capsule-sel-disc", "selective disclosure")} &middot; <a class="ln" href="/docs/verify-a-capsule.html">verify a capsule yourself</a> &middot; <a class="ln" href="/docs/explore.html">explore one field by field</a></p>
""",
)


# --- 2. Composition -----------------------------------------------------------------------------
FIG_COMPOSITION = f"""<svg viewBox="0 0 720 330" role="img" aria-label="ARIA">{ARROW_DEFS}
  <rect class="a" x="20" y="20" width="250" height="124" rx="10"/>
  <text class="hd" x="38" y="46">Requester's capsule</text>
  <text class="mono mu" x="38" y="70">key 801b5d57&#x2026;</text>
  <text class="mono" x="38" y="98">request_digest 3670c98d&#x2026;</text>
  <text class="mono" x="38" y="122">response_digest f96206ab&#x2026;</text>
  <rect class="a" x="450" y="20" width="250" height="124" rx="10"/>
  <text class="hd" x="468" y="46">Provider's capsule</text>
  <text class="mono mu" x="468" y="70">key 75860843&#x2026;</text>
  <text class="mono" x="468" y="98">request_digest 3670c98d&#x2026;</text>
  <text class="mono" x="468" y="122">response_digest f96206ab&#x2026;</text>
  <rect class="s" x="290" y="34" width="140" height="40" rx="8"/><text x="303" y="59">authorization</text>
  <rect class="s" x="290" y="88" width="140" height="40" rx="8"/><text x="303" y="113">identity</text>
  <path class="lm d" d="M290 54 H272" marker-end="url(#ah)"/><path class="lm d" d="M430 108 H448" marker-end="url(#ah)"/>
  <path class="l" d="M145 146 V196 H340" marker-end="url(#ah)"/><path class="l" d="M575 146 V196 H380" marker-end="url(#ah)"/>
  <rect class="g" x="200" y="206" width="320" height="76" rx="10"/>
  <text class="hd" x="218" y="232">A verifier who trusts neither side</text>
  <text class="okt" x="218" y="258">&#x2713; same digests, two different keys</text>
  <text class="mu" x="20" y="314">Dashed: other layers' evidence, cited by digest in a capsule's references, never copied in.</text>
</svg>"""

PAGES["composition"] = dict(
    title="Composition",
    desc="Records from several parties compose on a shared digest: each side seals only its own half, and a verifier derives whether they agree.",
    crumb="Story 2 of 4",
    css=STORY_CSS,
    body=f"""
<h1>Composition: records from several parties, joined by digest</h1>
<p class="lede">One capsule is one party's record. Most exchanges have two or more parties, plus the layers around them: identity, authorization, payment. Composition is how their records join without any one of them speaking for the others.</p>

<h2>The problem</h2>
<p>If one side records both halves of an exchange, it's still one side's account. And the layers that decide who an agent is, or whether it may act, already exist. Copying their evidence into one record would duplicate it and make it that record's claim.</p>

<h2>How the specifications answer it</h2>
<ul>
  <li><strong>Each side seals its own half.</strong> Under bilateral attestation, the requester records what it asked for and the performer records what it did, each under its own key. Neither record says whether they agree.</li>
  <li><strong>A verifier derives agreement.</strong> It compares the bound fields across the two records. For a payment, the settlement-records draft gives <code>agreed</code>, a <code>mismatch</code> naming the field that differs, or <code>unjoined</code> when the two can&rsquo;t be compared. Under bilateral attestation, a half with no counterpart is an orphan: a defined state, not an error.</li>
  <li><strong>Other layers are cited, not absorbed.</strong> A capsule's <code>references</code> commit to another artifact's digest (an authorization grant, a policy decision, a credential) and say why it's cited. The artifact stays where it lives.</li>
  <li><strong>One digest everyone can compute.</strong> The Canonical Payload Binding (CPB) has each payload profile declare its canonicalization by a registered identifier, so independent records can show they committed to the same bytes. The composition draft names three digest roles and requires each profile to state which bytes each one covers.</li>
</ul>

<h2>On a real run</h2>
<div class="run">
<p>Two nodes ran one live exchange on 2026-10-01, both running the same producer software. Each kept its own file. The requester's capsule and the provider's capsule carry the same <code>request_digest</code> (<code>3670c98d6f9d026e3902531c114b0b6f6369ca6bfdc2e6da57613d0bd61bb040</code>) and the same <code>response_digest</code> (<code>f96206ab6366acb7189a6ed2cb22f7d6ff071547ca631fd1529accb710a2ff70</code>), signed under two different keys (<code>801b5d574bb2bceca9f1fa4d7ce7f2149c0ba0212568b5242ced6b18205b7d47</code> and <code>75860843f3f857871dbdc5b2638d9bee7cb913041677379720b2187bd7e8220a</code>). Neither party can change its half without the halves no longer matching.</p>
<p class="src">Source: <code>action-state-group/capsule-emit</code>, <code>test-vectors/evidence-file/two-node-requester.json</code> and <code>two-node-provider.json</code>, at commit <code>d51a934ebf9d3efa3c86e7f27aaafe2bc06ac05d</code>. Digests and keys read from both files for this page.</p>
<p>Composition across slots has been run by others too. Two from-scratch adapters, one TypeScript and one Python, re-ran a cross-slot composition pack pinned to the composition draft <code>-00</code>, and all 27 cases reproduced their pinned expectations. The repository records it as a run, not a conformance verdict.</p>
<p class="src">Source: <a class="ln" href="https://github.com/Agent-Authority-Conformance/aps-conformance-suite/blob/main/interop/mih-sato-composition-00/README.md">aps-conformance-suite, composition run &#x2197;</a>, on a pack published by <a class="ln" href="https://github.com/emiliaprotocol/emilia-protocol/tree/main/examples/composition/cross-slot-conformance-v1">emilia-protocol &#x2197;</a>.</p>
</div>

{figure(FIG_COMPOSITION, "Two nodes, two keys, one exchange. A verifier who trusts neither checks that both halves bind the same digests. Other layers are cited by digest.", "The requester's capsule and the provider's capsule each carry the same request digest and response digest under different keys. Authorization and identity evidence is cited by digest. Both capsules feed a verifier who trusts neither side, which finds the same digests under two different keys.")}

<h2>What it does not show</h2>
<p>That either side's observation is true. Agreement on a digest is agreement about the digest. Whether a key belongs to the party it claims is the verifier's own key policy. And when the halves disagree, the records show the disagreement. They don't say who is right.</p>

<h2>Read the drafts</h2>
<p>{dt_link("draft-mih-agent-bilateral-attestation", "bilateral attestation")} &middot; {dt_link("draft-mih-sato-agent-accountability-composition", "composition")} &middot; {dt_link("draft-mih-sokolov-scitt-payload-binding", "CPB (canonicalization declaration)")} (<a class="ln" href="{CPB_SITE_URL}">its own site &#x2197;</a>)</p>
""",
)


# --- 3. The checkpointed local log --------------------------------------------------------------
def _mmr_node(x, y, n, peak=False):
    cls = "a" if peak else "b"
    return (f'<circle class="{cls}" cx="{x}" cy="{y}" r="15"/>'
            f'<text class="mono" x="{x}" y="{y + 5}" text-anchor="middle">{n}</text>')


FIG_CLL = f"""<svg viewBox="0 0 720 320" role="img" aria-label="ARIA">{ARROW_DEFS}
  <text class="hd" x="20" y="30">The producer's own log</text>
  <path class="lm" d="M50 196 L70 156 L90 196 M150 196 L170 156 L190 196 M70 156 L120 116 L170 156 M250 196 L270 156 L290 196"/>
  {_mmr_node(50, 196, 0)}{_mmr_node(90, 196, 1)}{_mmr_node(150, 196, 3)}{_mmr_node(190, 196, 4)}
  {_mmr_node(250, 196, 7)}{_mmr_node(290, 196, 8)}{_mmr_node(340, 196, 10, True)}
  {_mmr_node(70, 156, 2)}{_mmr_node(170, 156, 5)}{_mmr_node(270, 156, 9, True)}{_mmr_node(120, 116, 6, True)}
  <text class="mu" x="20" y="240">7 entries, 11 nodes. Peaks 6, 9, 10.</text>
  <path class="lm d" d="M20 256 H370"/><text class="mu" x="20" y="280">The entries never leave the producer.</text>
  <path class="l" d="M366 150 H388" marker-end="url(#ah)"/>
  <rect class="a" x="394" y="44" width="174" height="200" rx="10"/>
  <text class="hd" x="410" y="70">Signed checkpoint</text>
  <text class="mono" x="410" y="98">log_size 11</text>
  <text class="mono" x="410" y="120">leaf_count 7</text>
  <text class="mono" x="410" y="142">commitment: peaks</text>
  <text class="mono" x="410" y="164">prev_size 4</text>
  <text class="mono" x="410" y="186">prev_commitment</text>
  <text class="mono" x="410" y="208">consistency_proof</text>
  <path class="l" d="M570 144 H584" marker-end="url(#ah)"/>
  <rect class="g" x="590" y="44" width="126" height="200" rx="10"/>
  <text class="hd" x="602" y="70">Witness</text>
  <text class="mu" x="602" y="96">a Transparency</text><text class="mu" x="602" y="116">Service</text>
  <text class="okt" x="602" y="150">&#x2713; extends</text><text class="okt" x="602" y="170">size 4</text>
  <text x="602" y="204">returns a</text><text x="602" y="224">receipt</text>
</svg>"""

PAGES["local-log"] = dict(
    title="The checkpointed local log",
    desc="Each producer keeps its own append-only Merkle Mountain Range log and registers small signed checkpoints, so its history can be checked without the entries leaving.",
    crumb="Story 3 of 4",
    css=STORY_CSS,
    body=f"""
<h1>The checkpointed local log: history that can't be quietly rewritten</h1>
<p class="lede">A capsule shows one record wasn't edited. It doesn't show the history around it: whether a record was dropped, swapped or backdated. The Checkpointed Local Log (CLL) is an append-only log each producer keeps for itself. Small signed checkpoints are registered with a service the producer doesn't run.</p>

<h2>The problem</h2>
<p>A producer controls its own log. It could rewrite last month, or show one history to one party and another to someone else. The usual fix, sending every record to a central log as it's made, is costly at volume and publishes what should stay private.</p>

<h2>How the specification answers it</h2>
<ul>
  <li><strong>An append-only tree.</strong> The log is a Merkle Mountain Range, exactly the MMR receipt profile's structure. An inclusion proof shows an entry sits at a position. A consistency proof shows a later state extends an earlier one without changing it.</li>
  <li><strong>Small signed checkpoints.</strong> From time to time the producer signs a checkpoint: the log's size, its commitment (the peaks), and the previous checkpoint it extends, with the consistency proof inside the signed payload.</li>
  <li><strong>Register the checkpoint, keep the entries.</strong> Only the checkpoint goes to a Transparency Service. A service that applies a consistency policy refuses a checkpoint that doesn't extend the last one it holds for that log, and returns a receipt for one that does.</li>
  <li><strong>One log, one identity.</strong> The pair of issuer and subject names the log, and every continuity check keys on it. A log under a new name starts with no history behind it, and a verifier can see that it has none.</li>
</ul>

<h2>On a real run</h2>
<div class="run">
<p>The TRACE Registry, a public append-only registry run by its own project, uses CLL for its checkpoint layer. Its first checkpoint was registered with the public witness at <code>witness.agentactioncapsule.org</code>, and the receipt is published in the registry. With the registry's own verifier, <code>trace-verify</code> 0.4.2, at registry commit <code>4ae8c491ee1a2063b01780021dd31abe3f5560f9</code>, three commands each exit 0: a claim is in its batch under a valid signature, the checkpoint chain matches the raw entries, and the receipt covers checkpoint 1 under the two pinned public keys. A claim with one field changed fails the first. A receipt checked against a different witness key fails the third. The receipt check also says what it does not establish: for this capture, a witness time and the registry's continuity both read false.</p>
<p class="src">Source: <a class="ln" href="https://github.com/agentrust-io/trace-registry">agentrust-io/trace-registry &#x2197;</a>, its <a class="ln" href="https://github.com/agentrust-io/trace-registry/blob/main/docs/mmr-checkpoint.md">CLL conformance statement &#x2197;</a>. The evidence packet for checkpoint 1 is in the registry under <code>docs/evidence/witness-2026-09-07/</code>.</p>
<p>Another organisation wrote its own conformance cases for CLL <code>-02</code> checkpoint verification and the consistency policy, with a Python checker and a separate Go reader that has its own CBOR decoder: <a class="ln" href="https://github.com/probityai/agent-evidence-vectors">probityai/agent-evidence-vectors &#x2197;</a>.</p>
</div>

{figure(FIG_CLL, "Seven entries make an eleven-node tree with three peaks. The signed checkpoint commits to the peaks and names the checkpoint it extends. A witness sees only the checkpoint.", "A Merkle Mountain Range with seven entries and eleven nodes, peaks at positions 6, 9 and 10, stays on the producer's machine. A signed checkpoint carries log size 11, leaf count 7, the peaks as commitment, previous size 4, the previous commitment and a consistency proof. A witness checks that it extends size 4 and returns a receipt.")}

<h2>What it does not show</h2>
<p>That an entry's content is true, or that the producer logged everything it did. The time in a checkpoint is the producer's word. The bound comes from a receipt that carries a signed registration time. A fork shown to someone else is caught only by comparing checkpoints, or by registering them with services that keep state.</p>

<h2>Read the drafts</h2>
<p>{dt_link("draft-mih-scitt-checkpointed-local-log", "checkpointed local log")} &middot; {dt_link("draft-bryce-cose-receipts-mmr-profile", "MMR receipt profile")} (another author's draft this one builds on) &middot; <a class="ln" href="/docs/witnesses.html">witness directory</a></p>
""",
)


SHARED_FIG_ALT = ("One agent order between a buyer's side and a seller's side. Each side keeps its own record, its receipt, "
                  "and holds the other side's signed half. Nobody sits in the middle. Anyone verifies both halves offline.")


def receipt_half_verify_html(h: str = "h2") -> str:
    """The receipt / other half / verify mechanism, its figure and its limits (one copy, used by the story)."""
    return f"""<{h} id="receipt-other-half-verify">The receipt, the other half, and verify</{h}>
<p>The <strong>capsule is the receipt</strong>: each side seals its own record of an agent order. The <strong>bilateral record is the other half</strong>: the counterparty's signed record of the same order, which each side keeps. <strong>Verify</strong> is the <a class="ln" href="{VERIFY_URL}">public verifier</a> and the <a class="ln" href="https://github.com/action-state-group/agent-action-capsule/tree/main/vectors">test vectors</a>: anyone can check both halves offline. Nothing sits in the middle.</p>
<figure class="fig"><div class="sc"><img src="/figures/receipt-other-half-verify.svg" width="720" height="400" alt="{SHARED_FIG_ALT}"></div>
<figcaption>One agent order. Each side keeps its half, the counterparty holds the other, anyone verifies, nobody in the middle.</figcaption></figure>
<p><strong>What it settles.</strong> A record invented after the fact: both halves were sealed, and their checkpoints registered, before any dispute. A term denied later: the other side holds the signed half.</p>
<p><strong>What it doesn't.</strong> A false statement made at the time is still false once it's signed. A signature shows who said it, not that it is true. Who is behind a key is the verifier's own policy, not something the record settles. And it can't show something both sides left out.</p>
"""


# --- 4. The evidence layer ----------------------------------------------------------------------
FIG_EVIDENCE = f"""<svg viewBox="0 0 720 400" role="img" aria-label="ARIA">{ARROW_DEFS}
  <rect class="b" x="20" y="20" width="200" height="150" rx="10"/>
  <text class="hd" x="38" y="48">Asker</text>
  <text class="mu" x="38" y="72">a counterparty or</text><text class="mu" x="38" y="92">an auditor</text>
  <text class="okt" x="38" y="132">&#x2713; verifies offline</text><text class="mu" x="38" y="152">under pinned keys</text>
  <rect class="b" x="500" y="20" width="200" height="150" rx="10"/>
  <text class="hd" x="518" y="48">Holder</text>
  <text class="mu" x="518" y="72">its own capsules</text><text class="mu" x="518" y="92">in its own log</text>
  <path class="l" d="M222 60 H496" marker-end="url(#ah)"/>
  <text x="236" y="50">1 &#xB7; Evidence Request</text>
  <path class="l" d="M496 130 H226" marker-end="url(#ah)"/>
  <text x="236" y="120">2 &#xB7; Evidence Bundle, or a</text><text x="236" y="152">signed refusal with one reason</text>
  <rect class="a" x="160" y="190" width="400" height="110" rx="10"/>
  <text class="hd" x="178" y="216">Inside the bundle</text>
  <text x="178" y="240">records, proofs, the signed checkpoint</text>
  <text x="178" y="262">completeness: closure, coverage, membership</text>
  <text x="178" y="284">disclosure: each field REVEALED or WITHHELD</text>
  <rect class="s" x="20" y="320" width="200" height="60" rx="8"/><text class="mono" x="36" y="346">payer leg</text><text class="mono" x="36" y="368">1000</text>
  <rect class="s" x="250" y="320" width="200" height="60" rx="8"/><text class="mono" x="266" y="346">payee leg</text><text class="mono" x="266" y="368">995 + fee 5</text>
  <path class="l" d="M452 350 H486" marker-end="url(#ah)"/>
  <rect class="g" x="492" y="320" width="208" height="60" rx="8"/><text class="okt" x="508" y="346">agreed</text><text class="mu" x="508" y="368">derived, never stated</text>
</svg>"""

PAGES["evidence-layer"] = dict(
    title="The evidence layer",
    desc="Ask for evidence, answer with a bundle that states what it left out, reveal only some fields, and settle a payment from both sides' records.",
    crumb="Story 4 of 4",
    css=STORY_CSS,
    body=f"""
<h1>The evidence layer: ask, answer, reveal, settle</h1>
<p class="lede">The first three stories make records checkable. The evidence layer is how they're used between parties: one side asks for evidence, the other answers in a form anyone can check, reveals only what it chooses, and a payment settles from both sides' records.</p>

<h2>The problem</h2>
<p>Ask an operator for evidence today and you get what they choose to send, in whatever shape. You can't tell what was left out. Showing one fact often means handing over everything around it. A payment dispute is still my log against yours.</p>

<h2>How the specifications answer it</h2>
<p>Five verbs carry it: record, ask, show, verify, check.</p>
<ul>
  <li><strong>Record.</strong> Every act is sealed as a capsule into the holder's own checkpointed log (stories 1 and 3).</li>
  <li><strong>Ask.</strong> An Evidence Request names a subject (one record, a range, a whole history), the coverage it needs and how fresh. A holder answers with an artifact, or with a signed refusal carrying exactly one registered reason. A refusal is an answer too.</li>
  <li><strong>Show.</strong> The answer is an Evidence Bundle: the records unchanged, the records they cite, the proofs that place each one in the log, and the signed checkpoint. It states completeness as three separate claims (citation closure, interval coverage, per-record membership), and declares anything missing. A disclosure overlay reveals single fields. Every other field reads WITHHELD, and the signature over the record still checks.</li>
  <li><strong>Verify.</strong> The asker checks the bundle offline under keys it pinned, and gets each claim reported on its own.</li>
  <li><strong>Check.</strong> For a payment, each side seals only its own leg. The verifier derives whether they agree, to the unit, with the receive fee accounted for. No leg states the outcome.</li>
</ul>

<h2>On a real run</h2>
<div class="run">
<p>For this page we ran the guide examples of one implementation, EvidenceBook, from its main branch (commit <code>5e231e2acfeb9f02f85acd95e5c2119b7a7c0c14</code>, Go 1.27.4). Two books, <code>alice</code> and <code>bob</code>. Alice records an act and signs a checkpoint. Bob sends an Evidence Request for her full history. Alice answers him as a stranger, with no transport authentication. Bob checks the reply under Alice's pinned keys and records it. The outcome is <code>artifact</code>. Alice's own health check reports the checkpoint <code>present</code> and its witness status <code>unwitnessed</code>: that run registered nothing, and the result says so.</p>
<p>The same run sent 22 malformed requests from the request vectors. All 22 were refused with the reason the vector expects, and each refusal is signed over the digest of the request bytes as received.</p>
<p class="src">Source: <a class="ln" href="https://github.com/action-state-group/evidencebook">action-state-group/evidencebook &#x2197;</a>, <code>example_guide_test.go</code> (<code>Example_joinTheLoop</code>, <code>ExampleBook_Respond</code>): <code>go test -run 'ExampleBook_Respond$|Example_joinTheLoop$' -v .</code> &rarr; both PASS, run 2026-11-29.</p>
<p>Settlement, from the conformance vectors: a payer's leg says it sent 1000, and the payee's leg says it received 995 with a receive fee of 5. A verifier derives <code>agreed</code>. In the sibling vector the payee's leg states a receive fee of 0, and the verifier derives <code>mismatch</code> with <code>amount</code> named as the field that differs. With no fee stated at all, the pair is <code>unjoined</code>.</p>
<p class="src">Source: <code>action-state-group/agent-action-capsule</code>, <code>vectors/settlement/cases.json</code>, at commit <code>2ef8aeb49e2334e24c404bd62d3fdb161770873c</code>.</p>
</div>

{receipt_half_verify_html()}
{figure(FIG_EVIDENCE, "The asker asks, the holder answers with a bundle or a signed refusal, and the asker verifies offline. Below: a payment settles from two legs, and the verifier derives the result.", "An asker sends an Evidence Request to a holder. The holder returns an Evidence Bundle or a signed refusal with one reason. The bundle holds records, proofs and the signed checkpoint, three completeness claims, and a disclosure overlay where each field is revealed or withheld. The asker verifies it offline under pinned keys. Below, a payer leg of 1000 and a payee leg of 995 plus a fee of 5 lead to the derived state agreed.")}

<h2>What it does not show</h2>
<p>Anything beyond the depth a bundle declares, or what a withheld field contains. Coverage and membership checked against a checkpoint nobody registered are only relative to that checkpoint, and the bundle says so. Settlement agreement is about the payment: whether a fee was fair, or the delivered work good, is outside it.</p>

<h2>Read the drafts</h2>
<p>{dt_link("draft-mih-agent-evidence-request", "Evidence Request")} &middot; {dt_link("draft-mih-zhang-agent-disclosure-bundle", "Evidence Bundle")} &middot; {dt_link("draft-mih-agent-disclosure-envelope", "disclosure envelope")} &middot; {dt_link("draft-mih-agent-settlement-records", "settlement records")} &middot; {dt_link("draft-mih-agent-evidence-layer", "evidence layer")}</p>
""",
)


# --- Walkthroughs -------------------------------------------------------------------------------
# Real examples, each read through the composition draft's four slots (CAN, WHO, WHAT, AUDIT;
# draft-mih-sato-agent-accountability-composition-02 §6) and the five verbs of the evidence layer.
# A slot the example does not fill is said to be empty, not filled in by guess.
COMP_DRAFT = "draft-mih-sato-agent-accountability-composition"


def legs_html(rows: list[tuple[str, str, str]]) -> str:
    """rows: (slot, the question, what answers it in this example)."""
    body = "\n    ".join(f"<tr><th>{s}</th><td>{q}</td><td>{a}</td></tr>" for s, q, a in rows)
    return ('<table class="t legs">\n  <thead><tr><th>Slot</th><th>The question</th><th>In this example</th></tr></thead>\n'
            f"  <tbody>\n    {body}\n  </tbody>\n</table>")


Q_CAN = "Was the agent permitted to act?"
Q_WHO = "Which accountable human authorized this exact action?"
Q_WHAT = "What outcome was recorded at the effect boundary?"
Q_AUDIT = "Did the runtime enforce correctly, in order?"

WALK_NOTE = (f'<p class="src">The four slots are the composition draft&rsquo;s ({dt_link(COMP_DRAFT)}, section 6). Each slot is '
             "answered by its own profile and joins the others on a shared subject digest of the action, or through a signed "
             "cross-reference between their own digests. A digest match is a join "
             "key. It does not by itself show that anything recorded is true.</p>")

PAGES["how-it-works"] = dict(
    css=STORY_CSS,
    title="How it works",
    desc="Both sides of a capsule: the organisation records at the moment of the action, and later someone who wasn't there asks and checks.",
    crumb="Walkthrough",
    body=f"""
<h1>How it works: record now, check later</h1>
<p class="lede">A capsule has two sides. The organisation whose agent acts records at the moment of the action. Later, someone who wasn't there asks for part of it and checks the answer on their own machine.</p>

<h2>Creating capsules</h2>
<ol>
  <li><strong>Record at the boundary.</strong> Each consequential action is sealed where it leaves the agent. The capsule carries digests of the inputs and outputs; the content stays with the organisation.</li>
  <li><strong>Keep the other side's half.</strong> When a counterparty sends its own signed record, the organisation keeps those exact bytes. It never re-signs them, so the record stays theirs.</li>
  <li><strong>Checkpoint and register.</strong> The local log chains every entry. A small signed checkpoint goes to a Transparency Service, whose receipt, when it carries a signed time, bounds the date. Nothing else leaves.</li>
</ol>

<h2>Using capsules</h2>
<ol>
  <li><strong>Ask.</strong> Someone entitled to the truth sends an Evidence Request for one record, a range or a history.</li>
  <li><strong>Show.</strong> The organisation answers with an Evidence Bundle, or a signed refusal with one reason. Fields it doesn't reveal read WITHHELD.</li>
  <li><strong>Verify and check.</strong> The asker recomputes every id, signature and proof offline, then judges the result against whatever rules apply.</li>
</ol>
<p>A real run of exactly this loop, between two independent books, is on the <a class="ln" href="/docs/evidence-layer.html">evidence layer</a> page.</p>

<h2>The four slots</h2>
{legs_html([
    ("CAN", Q_CAN, "The policy or obligation the action ran under. The capsule cites it by digest in its references; it isn't copied in."),
    ("WHO", Q_WHO, "A named person's approval, where there is one, recorded by its own profile and cited by digest. Many agent actions have none, and the record says so."),
    ("WHAT", Q_WHAT, "The capsule: request and response digests, effect type and status, sealed when the action left the agent."),
    ("AUDIT", Q_AUDIT, "The gate's own decision, sealed as an ordinary record before the effect, and the checkpoint chain that fixes the order."),
])}
{WALK_NOTE}

<h2>What it does not show</h2>
<p>That an action was right, or that the organisation recorded everything it did. The record shows what was recorded, when, by which key, and that it wasn't changed afterwards.</p>
""",
)

PAGES["how-it-composes"] = dict(
    css=STORY_CSS,
    title="How it composes",
    desc="The capsule answers one slot, WHAT. Authorization, named-human approval and runtime audit are answered by their own profiles and joined by digest.",
    crumb="Walkthrough",
    body=f"""
<h1>How it composes with your stack</h1>
<p class="lede">The capsule answers one question: what the agent did. Identity, authorization and runtime enforcement already have their own layers. Each one keeps its own record, and they join on a digest of the action.</p>

<h2>The four slots</h2>
{legs_html([
    ("CAN", Q_CAN, "An authorization or policy profile (a mandate, a grant, a policy decision)."),
    ("WHO", Q_WHO, "A named-human authorization profile, separate from the agent that acted."),
    ("WHAT", Q_WHAT, "The Agent Action Capsule."),
    ("AUDIT", Q_AUDIT, "A runtime or gate profile: what the runtime enforced, in causal order."),
])}
{WALK_NOTE}

<h2>How the capsule joins the others</h2>
<p>A capsule's <code>references</code> carry the digest of another layer's artifact and say why it is cited. A verifier recomputes the digest from the artifact it is shown and checks the binding. The artifact itself stays where it lives. The Canonical Payload Binding ({dt_link("draft-mih-sokolov-scitt-payload-binding", "CPB")}) has each payload profile declare its canonicalization by a registered identifier, so independent records can show they committed to the same bytes.</p>

<h2>On a real run</h2>
<div class="run">
<p>Another project published a composition pack pinned to the capsule draft <code>-02</code> and Composition <code>-00</code>: a vector that walks one action through four records, ending in a capsule, with an independent verifier of the capsule rules, plus a cross-slot conformance pack. Two from-scratch adapters by a third organisation, one TypeScript and one Python, re-ran the cross-slot pack, and all 27 cases reproduced their pinned expectations.</p>
<p class="src">Sources: <a class="ln" href="https://github.com/emiliaprotocol/emilia-protocol/tree/main/examples/composition/cross-slot-conformance-v1">emilia-protocol, cross-slot pack &#x2197;</a> &middot; <a class="ln" href="https://github.com/Agent-Authority-Conformance/aps-conformance-suite/blob/main/interop/mih-sato-composition-00/README.md">aps-conformance-suite, composition run &#x2197;</a></p>
</div>
<p>The <a class="ln" href="/docs/composition.html">composition story</a> shows the other kind of join: two parties' halves of one exchange.</p>
""",
)

PAGES["a2a-ap2-example"] = dict(
    css=STORY_CSS,
    title="A2A + AP2 example",
    desc="An A2A callee seals a capsule on every AP2 payment action: the mandate is the may, the capsule is the did, and a refusal is sealed too.",
    crumb="Walkthrough",
    body=f"""
<h1>A2A + AP2: the mandate is the may, the capsule is the did</h1>
<p class="lede">An agent called over A2A is asked to pay under an AP2 CartMandate. The mandate says what the caller permitted. The capsule the callee seals says what it actually did, including when it refused.</p>

<h2>The four slots</h2>
{legs_html([
    ("CAN", Q_CAN, "The AP2 CartMandate: the caller permitted this payment, up to an amount, to a payee. The capsule carries its digest as <code>agent_input_digest</code>."),
    ("WHO", Q_WHO, "Empty in this example. The approver is a policy (<code>approver: policy</code>), not a named person."),
    ("WHAT", Q_WHAT, "The callee's capsule: <code>effect.type</code> <code>send_payment</code>, status <code>dispatched</code> then <code>confirmed</code>, with the payment result's digest as <code>response_digest</code>."),
    ("AUDIT", Q_AUDIT, "The spend-limit gate: an over-limit request is sealed as <code>verdict_class: blocked</code> with <code>effect.status: planned</code>. It never reached the payment network, and the capsule is the sealed evidence that it was tried."),
])}
{WALK_NOTE}

<h2>As the evidence layer</h2>
<ul>
  <li><strong>Record.</strong> Two capsules on the approved path, one at dispatch and one at confirmation, chained with <code>relation: confirms</code>. One capsule on the refused path.</li>
  <li><strong>Ask and show.</strong> The caller, or an auditor, asks for the payment's records and gets them as a bundle. The mandate and payment details travel only as digests unless the callee reveals them.</li>
  <li><strong>Verify.</strong> Anyone recomputes the ids and signatures, and checks the mandate digest against a mandate they hold.</li>
</ul>

<h2>The code</h2>
<p>The example is one implementation&rsquo;s, in <a class="ln" href="https://github.com/action-state-group/capsule-emit/tree/main/examples/a2a-ap2">capsule-emit/examples/a2a-ap2 &#x2197;</a>. How to run it is in that folder&rsquo;s README.</p>

<h2>What it does not show</h2>
<p>That the mandate was valid under AP2's own rules. AP2 checks that. The capsule shows which mandate the callee acted on, and what it did.</p>
""",
)

PAGES["case-study-mesh-llm"] = dict(
    css=STORY_CSS,
    title="Mesh-LLM walkthrough",
    desc="A network of strangers' machines serving inference: each node seals every exchange it serves or asks for, and both sides seal their settlement legs.",
    crumb="Walkthrough",
    body=f"""
<h1>Mesh-LLM: records for strangers' machines</h1>
<p class="lede">Mesh-LLM joins ordinary machines, mostly strangers' computers, into a shared inference network. A requester sends a prompt and a provider serves it on its own hardware. No central operator runs the mesh, and by design nobody keeps a central ledger.</p>

<h2>The gap</h2>
<p>Everything a node says about itself is a claim: which model, at what precision, on what hardware. Without a record, a dispute is one party's logs against the other's, and the design rules out a platform that keeps the ledger.</p>

<h2>The four slots</h2>
{legs_html([
    ("CAN", Q_CAN, "The requester's request and, for a paid exchange, the terms of the invoice it pays."),
    ("WHO", Q_WHO, "Empty. Nodes run unattended, and no named person approves each exchange."),
    ("WHAT", Q_WHAT, "A capsule per exchange, on each node's own disk, for every exchange it serves or asks for. From plugin <code>v0.1.16</code> a failed exchange is sealed too, labelled FAILED, with no price."),
    ("AUDIT", Q_AUDIT, "Each node's hash-chained local record, and both sides' settlement-record legs beside the payment trail, so a verifier can derive whether they agree."),
])}
{WALK_NOTE}

<h2>As the evidence layer</h2>
<ul>
  <li><strong>Record.</strong> The <a class="ln" href="https://github.com/Mesh-LLM/capsules-plugin">capsules plugin &#x2197;</a> seals on the node, at the moment of serving, on an unmodified mesh-llm 0.77 or newer. An exchange confirmed by the other side needs 0.78 or later.</li>
  <li><strong>Show.</strong> The node's console gets an Evidence page: each paid exchange's charge and who paid, read from the records the node sealed. It saves the receipt as a page that checks itself with no network.</li>
  <li><strong>Check.</strong> From plugin <code>v0.1.4</code>, for two answers to one request at temperature 0, which a client marks as a pair, the plugin compares them word by word. A difference is grounds to look, not a verdict: different hardware can differ honestly. A matching pair doesn't show which model ran.</li>
</ul>
<p class="src">Source: <a class="ln" href="https://github.com/Mesh-LLM/capsules-plugin/blob/v0.1.16/CHANGELOG.md">capsules-plugin CHANGELOG at v0.1.16 &#x2197;</a>. The <a class="ln" href="/docs/problem.html">problem page</a> shows one sealed record from a demo node, and the <a class="ln" href="/docs/composition.html">composition story</a> shows both halves of one live exchange.</p>

<h2>What it does not show</h2>
<p>That a node served the model it named, or that an answer was right. The record says which key said what, and when. Settling a content dispute takes a second answer or a referee.</p>
<p class="src">A technology walkthrough of how the record layer applies to one decentralized network's stated problem. Not an endorsement or a commercial relationship.</p>
""",
)


# --- Implementations ----------------------------------------------------------------------------
# One list, every implementation the same way: named by its repository, alphabetical, each claim one
# the linked files show. Rows come from data/specifications.json; archived repositories are left out
# of the table and named in one line below it.
ADAPTERS = ["Goose", "MCP", "LangChain", "CrewAI", "Hermes", "agentgateway", "ADK", "Agno", "Dapr Agents",
            "LiteLLM", "LlamaIndex", "Microsoft Agent Framework", "OpenAI Agents", "Strands"]

PAGES["implementations"] = dict(
    title="Implementations",
    desc="Every implementation of the Agent Action Capsule drafts we know of, listed the same way and linked to its source.",
    crumb="Build on it",
    css="""
  table.t .dtitle{font-weight:400;font-size:12.5px;color:var(--muted);margin-top:2px;white-space:normal}
  #impls th:first-child{min-width:190px;white-space:normal;overflow-wrap:anywhere}
""",
    body=f"""
<h1>Implementations</h1>
<p class="lede">Code that implements one of the drafts, runs their vectors, or interoperates with another implementation. Listed alphabetically by repository, all the same way. A row states only what its linked files show. It is not an endorsement by anyone.</p>

<p>Start from a row's repository. Its README says what it is, how to install it and how to run it. The shared test vectors are the fastest way to check your own: <a class="ln" href="https://github.com/action-state-group/agent-action-capsule/tree/main/vectors">capsule vectors &#x2197;</a>, <a class="ln" href="https://github.com/action-state-group/checkpointed-local-log">CLL vectors &#x2197;</a>, <a class="ln" href="https://github.com/action-state-group/scitt-payload-binding">CPB vectors &#x2197;</a> and the SCITT working group's <a class="ln" href="https://github.com/ietf-wg-scitt/examples/tree/main/test-vectors/scitt-cose">receipt examples &#x2197;</a>.</p>

<table class="t" id="impls">
  <thead><tr><th>Repository</th><th>Language</th><th>What it does</th><th>Drafts</th><th>Source</th></tr></thead>
  <tbody>
    {impl_rows_html()}
  </tbody>
</table>
<p>Archived, and continued inside another row's repository: {archived_impls_html()}.</p>

<h2 id="adapters">Framework adapters</h2>
<p>Adapters that seal a capsule from inside an agent framework, by implementation. Add yours the same way as a row.</p>
<ul>
  <li><a class="ln" href="https://github.com/action-state-group/capsule-emit">action-state-group/capsule-emit</a>: {", ".join(ADAPTERS)}. Docs and examples are in that repository; its <a class="ln" href="/docs/quickstart.html">quickstart</a> is on this site.</li>
</ul>

<h2>Add yours</h2>
<p>Implemented one of these drafts? Open a pull request on <a class="ln" href="https://github.com/action-state-group/agentactioncapsule-web">this site&rsquo;s repository</a> that adds a row to <code>data/specifications.json</code>, linking the public code.</p>
""",
)


# Docs index (overview)
INDEX_BODY = f"""
<h1>The problem, then four stories</h1>
<p class="lede">Read them in order. Each one starts from a problem, shows how the specification answers it, shows it working on a real run, and ends on a figure.</p>

{index_groups_html()}
<div class="callout">{STATUS_NOTE}</div>
"""


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    # index
    (OUT / "index.html").write_text(
        render("index", "Documentation", "Concepts and guides for the Agent Action Capsule, the open profile for verifiable records of agent actions.",
               "Docs", INDEX_BODY, is_index=True), encoding="utf-8")
    n = 1
    for slug in ORDER:
        if slug not in PAGES:
            continue  # hand-written page (e.g. explore.html) — sidebar links to it but it is not generated
        p = PAGES[slug]
        body = p["body"] + go_deeper_html(slug)
        (OUT / f"{slug}.html").write_text(
            render(slug, p["title"], p["desc"], p["crumb"], body, css=p.get("css", ""), head=p.get("head", ""), js=p.get("js", "")), encoding="utf-8")
        n += 1
    # hand-written pages: splice in the same header, sidebar, prev/next and footer
    for rel, (active, key) in HAND_PAGES.items():
        rechrome(rel, active, key)
    home = OUT.parent / "index.html"
    home_html = _splice(home.read_text(encoding="utf-8"), "specs", spec_home_html(), None)
    home.write_text(_splice(home_html, "halves", receipt_half_verify_html(), None), encoding="utf-8")
    print(f"wrote {n} files to {OUT}; re-chromed {len(HAND_PAGES)} hand-written pages")


if __name__ == "__main__":
    main()
