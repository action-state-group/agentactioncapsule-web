#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Checks on the site's own pages (tools/site_pages.py; sources in site-src/).

  1. in-step     each generated page equals what its source renders to now (run tools/build_docs.py)
  2. shape       sections in the order why, what, how..., faq; the first element in <main> is the why
                 part and it holds a figure (the first screen is a figure); 5 to 8 FAQ items (3 to 8 on the
                 home page, whose other questions are answered on the pages it links to: [aacorg-home-dedupe])
  3. words       visible words in <main> (an FAQ answer is hidden until opened, its question is not)
                 are at most the source's maxWords
  3b. quotes     a <pre> quoted from elsewhere carries data-source, a GitHub file at a full commit SHA; quoted
                 code is the source's text, so it is left out of the word count and the numbers ledger
  4. sentences   no paragraph, list item or FAQ answer runs over three sentences
  5. figures     every <img> in <main> is an SVG under figures/ that exists, with alt text that is one
                 sentence stating the figure's claim (8+ words, ends with a full stop); every SVG
                 figure carries <title> and <desc>; a <picture>'s narrow <source> is checked the same way
  5b. legible    every panel figure (figure.panel, anywhere on the page) and every figure with a narrow <source>
                 sets its smallest text at 11px or more in a 393px-wide window: the figure shown there (the narrow
                 <source> if it has one) is drawn 323px wide, as measured in Chrome, so its smallest font-size
                 times 323 over its viewBox width
  6. json-ld     each page has a FAQPage whose questions and answers equal the page's FAQ, and a
                 SoftwareSourceCode graph naming the six repositories
  7. home        the hero (above the fold) names the four verbs, and the page's own text names the four
                 questions; every <pre> command block in a harness tab names its source (data-source), and a
                 block marked data-adapted sits in a panel that says "Adapted from"; every tab controls a panel
                 and every panel names its tab; every number
                 on the home page, in its text and in the figures it shows, is in data/home-numbers.json
                 with the #80 sentence it comes from (and, when a local .p80.json snapshot of #80 is
                 present, that sentence is in it)
  8. words-out   "encrypted" (or "encrypt") appears nowhere on these pages or their figures
  8b. brand      the mascot appears on the home page only; no page loads a font from a third-party host
  9. listed      every page is a sitemapPages entry marked site (its twin and llms.txt line), and the
                 Dockerfile copies it into both the docs build and the served root

Exit 1 on any failure, listing every one.
"""
from __future__ import annotations

import html
import json
import pathlib
import re
import sys

sys.argv.append("--offline")  # build_docs reads the Datatracker snapshot, never the network, here
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import site_pages  # noqa: E402
import build_docs  # noqa: E402

ROOT = site_pages.ROOT
NARROW_COLUMN = 323  # px: a figure's rendered width in the why part of a page in a 393px-wide window (Chrome)
failures: list[str] = []


# A quoted block names where it came from: a GitHub file at a full commit SHA.
PINNED = r"https://github\.com/[\w.-]+/[\w.-]+/blob/[0-9a-f]{40}/[^\"]+"


def fail(check: str, msg: str) -> None:
    failures.append(f"{check}: {msg}")


def visible_text(main: str) -> str:
    # an FAQ answer is hidden until opened: keep the question, drop the answer
    main = site_pages.QA_RE.sub(lambda m: f" {m.group(1)} ", main)
    main = re.sub(r"<(script|style)\b.*?</\1>", " ", main, flags=re.S)
    # code quoted verbatim from a pinned commit is the source's text, not the page's
    main = re.sub(r"<pre\b[^>]*\bdata-source=\"" + PINNED + r"\"[^>]*>.*?</pre>", " ", main, flags=re.S)
    return site_pages.text_of(main)


def sentences(text: str) -> int:
    parts = re.split(r"(?<=[.!?])[\"”)]?\s+(?=[A-Z\"“(])", text.strip())
    return len([p for p in parts if p.strip()])


def numbers(text: str) -> set[str]:
    # a number that stands alone; digits inside a token such as a digest (7f2a91c0) or 1a are not a quantity
    return set(re.findall(r"(?<![\w.])\d+(?:[.,]\d+)*(?![\w])", text))


def main() -> int:
    chrome = build_docs.site_chrome()
    ledger = json.loads((ROOT / "data" / "home-numbers.json").read_text(encoding="utf-8"))["numbers"]
    p80 = ROOT / ".p80.json"
    p80_body = json.loads(p80.read_text(encoding="utf-8"))["body"] if p80.exists() else None
    counts = []
    for name in site_pages.PAGES:
        meta, body = site_pages.load(name)
        out, want = site_pages.render(name, chrome)
        where = out
        got = (ROOT / out).read_text(encoding="utf-8") if (ROOT / out).exists() else ""
        # 1. in-step
        if got != want:
            fail("in-step", f"{out} differs from what site-src/{name}.html renders; run python3 tools/build_docs.py")
        page = got or want
        m = re.search(r'<main id="main">(.*?)</main>', page, re.S)
        if not m:
            fail("shape", f"{where}: no <main>")
            continue
        main_html = m.group(1)
        # 2. shape
        parts = re.findall(r'<(?:section|header)\b[^>]*\bdata-part="([a-z]+)"', main_html)
        if not parts or parts[0] != "why":
            fail("shape", f"{where}: the first part is {parts[:1]}, not why")
        if parts[-1:] != ["faq"]:
            fail("shape", f"{where}: the last part is not the FAQ")
        order = {"why": 0, "what": 1, "how": 2, "faq": 3}
        ranks = [order.get(p, -1) for p in parts]
        if -1 in ranks or ranks != sorted(ranks) or {"why", "what", "how", "faq"} - set(parts):
            fail("shape", f"{where}: parts {parts} are not why, what, how..., faq")
        first = re.search(r'<(section|header)\b[^>]*data-part="why".*?</\1>', main_html, re.S)
        if not first or "<img" not in first.group(0):
            fail("shape", f"{where}: the why part (the first screen) holds no figure")
        qa = site_pages.faq_items(main_html)
        lo = 3 if name == "home" else 5
        if not lo <= len(qa) <= 8:
            fail("shape", f"{where}: {len(qa)} FAQ items, not {lo} to 8")
        # 3. words
        words = len(visible_text(main_html).split())
        counts.append((out, words, meta["maxWords"]))
        if words > meta["maxWords"]:
            fail("words", f"{where}: {words} visible words, over the {meta['maxWords']} maximum")
        for src in re.findall(r'<pre\b[^>]*\bdata-source="([^"]*)"', main_html):
            if not re.fullmatch(PINNED, src):
                fail("quotes", f"{where}: a quoted block's data-source is not a GitHub file at a full commit SHA: {src}")
        # 4. sentences
        for tag, inner in re.findall(r"<(p|li)\b[^>]*>(.*?)</\1>", main_html, re.S):
            n = sentences(site_pages.text_of(inner))
            if n > 3:
                fail("sentences", f"{where}: a <{tag}> of {n} sentences: \"{site_pages.text_of(inner)[:80]}…\"")
        # 5. figures
        svg_text = ""
        for img in re.findall(r"<img\b[^>]*>", main_html):
            src = (re.search(r'src="([^"]+)"', img) or [None, ""])[1]
            alt = html.unescape((re.search(r'alt="([^"]*)"', img) or [None, ""])[1])
            f = ROOT / src.lstrip("/")
            if not (src.startswith("/figures/") and src.endswith(".svg") and f.exists()):
                fail("figures", f"{where}: {src} is not an SVG under figures/ that exists")
                continue
            if len(alt.split()) < 8 or not alt.endswith(".") or sentences(alt) != 1:
                fail("figures", f"{where}: {src} alt is not one sentence stating its claim: {alt!r}")
            svg = f.read_text(encoding="utf-8")
            if "<title" not in svg or "<desc" not in svg:
                fail("figures", f"{src} has no <title> and <desc>")
            svg_text += " " + " ".join(html.unescape(t) for t in re.findall(r"<text\b[^>]*>(.*?)</text>", svg, re.S))
            svg_text += " " + " ".join(html.unescape(t) for t in re.findall(r"<(?:title|desc)\b[^>]*>(.*?)</(?:title|desc)>", svg, re.S))
        for src in re.findall(r'<source\b[^>]*srcset="([^"]+)"', main_html):
            f = ROOT / src.lstrip("/")
            if not (src.startswith("/figures/") and src.endswith(".svg") and f.exists()):
                fail("figures", f"{where}: <source> {src} is not an SVG under figures/ that exists")
            elif "<title" not in (svg := f.read_text(encoding="utf-8")) or "<desc" not in svg:
                fail("figures", f"{src} has no <title> and <desc>")
        # 5b. legible
        shown_figs = re.findall(r'<figure class="panel[^"]*">.*?</figure>', main_html, re.S)
        shown_figs += [p for p in re.findall(r"<picture>.*?</picture>", main_html, re.S) if not any(p in f for f in shown_figs)]
        for shown in shown_figs:
            narrow = re.search(r'<source\b[^>]*srcset="([^"]+)"', shown) or re.search(r'<img\b[^>]*src="([^"]+)"', shown)
            if not narrow:
                continue
            f = ROOT / narrow.group(1).lstrip("/")
            if not f.exists():
                continue
            svg = f.read_text(encoding="utf-8")
            vbw = float(re.search(r'viewBox="[\d.]+ [\d.]+ ([\d.]+)', svg).group(1))
            smallest = min(float(x) for x in re.findall(r"font-size:\s*([\d.]+)px", svg)) * NARROW_COLUMN / vbw
            if smallest < 11:
                fail("legible", f"{where}: {narrow.group(1)} sets text at {smallest:.1f}px in a 393px window (11px or more)")
        # 6. json-ld
        blocks = [json.loads(b) for b in re.findall(r'<script type="application/ld\+json">\s*(.*?)\s*</script>', page, re.S)]
        faqs = [b for b in blocks if b.get("@type") == "FAQPage"]
        code = [g for b in blocks for g in b.get("@graph", []) if g.get("@type") == "SoftwareSourceCode"]
        if len(faqs) != 1:
            fail("json-ld", f"{where}: {len(faqs)} FAQPage blocks, not 1")
        elif [(e["name"], e["acceptedAnswer"]["text"]) for e in faqs[0]["mainEntity"]] != qa:
            fail("json-ld", f"{where}: the FAQPage does not equal the page's FAQ")
        if sorted(g["name"] for g in code) != sorted(r[0] for r in site_pages.REPOS):
            fail("json-ld", f"{where}: SoftwareSourceCode does not name the six repositories")
        # the JSON-LD comes from REPOS, so REPOS is also held to the repository cards /specs shows:
        # a repository dropped from REPOS would otherwise leave the JSON-LD and REPOS equal, and the check silent
        if name == "specs":
            sec = re.search(r'<section\b[^>]*\bid="repositories".*?</section>', main_html, re.S)
            shown = re.findall(r'<a class="repo" href="https://github\.com/action-state-group/([\w.-]+)"', sec.group(0) if sec else "")
            if sorted(shown) != sorted(r[0] for r in site_pages.REPOS):
                fail("json-ld", f"{where}: the repository cards ({len(shown)}) and REPOS ({len(site_pages.REPOS)}) do not name the same repositories")
        # 7. home
        if name == "home":
            hero = first.group(0) if first else ""
            hero_text = visible_text(hero)
            page_text = visible_text(main_html)
            for w in ["RECORD", "ASK", "VERIFY", "SHOW"]:
                if not re.search(rf"\b{w}\b", hero_text):
                    fail("home", f"the hero does not name {w}")
            for w in ["CAN", "WHO", "WHAT", "AUDIT"]:
                if not re.search(rf"\b{w}\b", page_text):
                    fail("home", f"the page does not name {w}")
            panels = re.split(r'(?=<div class="tpanel)', main_html)[1:]
            tab_ids = re.findall(r'role="tab" id="([^"]+)" aria-controls="([^"]+)"', main_html)
            panel_ids = re.findall(r'role="tabpanel" id="([^"]+)" aria-labelledby="([^"]+)"', main_html)
            if not tab_ids or [(p, t) for t, p in tab_ids] != panel_ids:
                fail("home", f"the harness tabs {tab_ids} and panels {panel_ids} do not pair up")
            for (pid, _), panel in zip(panel_ids, panels):
                for block in re.findall(r'<pre class="term"[^>]*>', panel):
                    if "data-source=" not in block:
                        fail("home", f"{pid}: a command block names no data-source")
                    if " data-adapted" in block and "Adapted from" not in panel:
                        fail("home", f"{pid}: an adapted block, but the panel does not say it is adapted")
            shown = visible_text(main_html) + " " + svg_text
            for n in sorted(numbers(shown)):
                row = ledger.get(n)
                if not row:
                    fail("home", f"the number {n} is on the home page but not in data/home-numbers.json")
                elif p80_body is not None and row["source"] == "#80" and row["quote"] not in p80_body:
                    fail("home", f"data/home-numbers.json: the quote for {n} is not in the #80 snapshot")
        # 8b. brand: the mascot is on the home page only; fonts are self-hosted
        if name != "home" and re.search(r'class="(bird|mascot)"', page):
            fail("brand", f"{where}: the mascot is on a page other than home")
        if re.search(r"fonts\.(googleapis|gstatic)\.com", page):
            fail("brand", f"{where}: loads a font from a third-party host; the fonts are self-hosted under /fonts/")
        # 8. words-out
        for f_name, text in [(out, page)] + [(s, (ROOT / s.lstrip("/")).read_text(encoding="utf-8"))
                                             for s in re.findall(r'src="(/figures/[^"]+\.svg)"', main_html)]:
            if re.search(r"encrypt", text, re.I):
                fail("words-out", f"{f_name} says \"encrypt\": say signed and digest-committed")
    # 9. listed
    site_cfg = json.loads((ROOT / "docs-site" / "site.config.json").read_text(encoding="utf-8"))
    marked = {p["file"].removeprefix("../") for p in site_cfg.get("sitemapPages", []) if p.get("site")}
    copies = [l for l in (ROOT / "Dockerfile").read_text(encoding="utf-8").splitlines()
              if l.startswith("COPY index.html")]
    for name in site_pages.PAGES:
        out = site_pages.load(name)[0]["out"]
        if out not in marked:
            fail("listed", f"{out} is not a site.config.json sitemapPages entry marked site")
        if len(copies) != 2 or not all(re.search(rf"(?<![\w-]){re.escape(out)}(?![\w-])", l) for l in copies):
            fail("listed", f"{out} is not in both Dockerfile COPY lines that start with index.html")
    if failures:
        print(f"check-pages: {len(failures)} failure(s)\n  " + "\n  ".join(failures), file=sys.stderr)
        return 1
    print("check-pages: ok — " + "; ".join(f"{o} {w}/{mx} words" for o, w, mx in counts))
    return 0


if __name__ == "__main__":
    sys.exit(main())
