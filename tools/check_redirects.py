#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Checks on retired URLs (data/redirects.json), run after the docs build (docs-site/out/ must exist).

  1. in-step    nginx.conf's generated block equals what tools/build_docs.py writes from the data file
  2. old URLs   every URL of the last live sitemap (data/sitemap-2026-12-08.txt) is either still served
                (in the new docs-site/out/sitemap.xml) or matched by exactly one rule
  3. targets    every rule's target exists: a site path the new sitemap lists, or an external URL recorded
                in data/redirects-external.json with HTTP 200; no target is itself a retired URL (no chains)
  4. company    the spec-company group names exactly the companySpecs list, and each goes to /specs
  5. off-site   no companySpecs name appears in a served page, the sitemap, llms.txt, llms-full.txt, a .md
                twin or a figure

  python3 tools/check_redirects.py                    the checks
  python3 tools/check_redirects.py --record-external  HEAD every external target once and record the
                                                      status in data/redirects-external.json (network)
Exit 1 on any failure, listing every one.
"""
from __future__ import annotations

import datetime
import json
import pathlib
import re
import sys
import urllib.error
import urllib.parse
import urllib.request

sys.argv.append("--offline")  # build_docs reads the Datatracker snapshot, never the network, here
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import build_docs  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "docs-site" / "out"
ORIGIN = "https://agentactioncapsule.org"
DATA = json.loads((ROOT / "data" / "redirects.json").read_text(encoding="utf-8"))
EXTERNAL = ROOT / "data" / "redirects-external.json"
OLD = ROOT / "data" / "sitemap-2026-12-08.txt"
# Pages served outside the docs build (the root pages, /ip, the extension and profile pages, the verifier).
SERVED_OUTSIDE = ["index.html", "how-it-works.html", "why.html", "attacks.html", "specs.html", "nist-agent-identity.html", "ip.html", "404.html",
                  "docs/verify-a-capsule.html", "extensions", "profiles", "figures"]
failures: list[str] = []


def fail(check: str, msg: str) -> None:
    failures.append(f"{check}: {msg}")


def norm(path: str) -> str:
    """A site path as nginx resolves it: no origin, no fragment, no .html, no trailing slash."""
    path = path.removeprefix(ORIGIN).split("#", 1)[0] or "/"
    path = re.sub(r"(/index)?\.html$", "", path)
    return path.rstrip("/") or "/"


def matches(rule_from: str, path: str) -> bool:
    return re.fullmatch(re.escape(rule_from) + r"(\.html|\.md|/|/index\.html)?", path) is not None


def record_external(rules) -> int:
    seen = {}
    for _, _, to in rules:
        if to.startswith("http") and to not in seen:
            req = urllib.request.Request(to, method="HEAD", headers={"User-Agent": "agentactioncapsule-web redirect check"})
            try:
                with urllib.request.urlopen(req, timeout=30) as r:
                    seen[to] = r.status
            except urllib.error.HTTPError as e:
                seen[to] = e.code
    today = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d")
    EXTERNAL.write_text(json.dumps({"_comment": "HEAD status of every external redirect target, recorded by "
                                    "tools/check_redirects.py --record-external. Re-record when data/redirects.json changes.",
                                    "checked": today, "status": dict(sorted(seen.items()))}, indent=2) + "\n", encoding="utf-8")
    bad = {u: s for u, s in seen.items() if s != 200}
    print(f"recorded {len(seen)} external target(s) on {today}; not 200: {bad or 'none'}")
    return 1 if bad else 0


def main() -> int:
    rules = build_docs.redirect_rules()
    if "--record-external" in sys.argv:
        return record_external(rules)
    # 1. in-step
    conf = build_docs.NGINX.read_text(encoding="utf-8")
    if build_docs.nginx_map() not in conf:
        fail("in-step", "nginx.conf's retired-URL block differs from data/redirects.json; run python3 tools/build_docs.py")
    sm = OUT / "sitemap.xml"
    if not sm.exists():
        fail("old URLs", "docs-site/out/sitemap.xml is missing: build the docs first")
        return report()
    served = {norm(u) for u in re.findall(r"<loc>([^<]+)</loc>", sm.read_text(encoding="utf-8"))}
    # 2. old URLs
    for url in OLD.read_text(encoding="utf-8").split():
        path = urllib.parse.urlsplit(url).path or "/"
        hits = [r for r in rules if matches(r[1], path)]
        if norm(path) in served:
            if hits:
                fail("old URLs", f"{path} is still served and also retired by {hits[0][1]}")
        elif len(hits) != 1:
            fail("old URLs", f"{path} is neither served nor matched by exactly one rule ({len(hits)} match)")
    # 3. targets
    ext = json.loads(EXTERNAL.read_text(encoding="utf-8"))["status"] if EXTERNAL.exists() else {}
    for group, frm, to in rules:
        if to.startswith("http"):
            if ext.get(to) != 200:
                fail("targets", f"{frm} -> {to}: not recorded with HTTP 200 (run --record-external)")
        else:
            if norm(to) not in served:
                fail("targets", f"{frm} -> {to}: the target is not a page the new sitemap lists")
            if any(matches(r[1], to.split("#", 1)[0]) for r in rules):
                fail("targets", f"{frm} -> {to}: the target is itself retired (a chain)")
    # 4. company
    names = DATA["companySpecs"]
    company = [(f, t) for g, f, t in rules if g == "spec-company"]
    if sorted(f.rsplit("/", 1)[1] for f, _ in company) != sorted(names):
        fail("company", "the spec-company group does not name exactly the companySpecs list")
    for f, t in company:
        if t != "/specs":
            fail("company", f"{f} goes to {t}, not /specs")
    # 5. off-site
    files = [p for p in OUT.rglob("*") if p.is_file() and p.suffix in {".html", ".md", ".txt", ".xml", ".json"}
             and "_pagefind" not in p.parts]
    for rel in SERVED_OUTSIDE:
        p = ROOT / rel
        files += [q for q in p.rglob("*") if q.is_file() and q.suffix in {".html", ".svg"}] if p.is_dir() else [p]
    pattern = re.compile("|".join(re.escape(n) for n in names))
    for p in files:
        m = pattern.search(p.read_text(encoding="utf-8", errors="replace"))
        if m:
            fail("off-site", f"{p.relative_to(ROOT)} names {m.group(0)}, a specification outside the proposal")
    return report(len(rules), len(files))


def report(n_rules: int = 0, n_files: int = 0) -> int:
    if failures:
        print(f"check-redirects: {len(failures)} failure(s)\n  " + "\n  ".join(failures), file=sys.stderr)
        return 1
    print(f"check-redirects: ok — {n_rules} rules in step with nginx.conf; every URL of {OLD.name} served or "
          f"redirected to a target that exists; {len(DATA['companySpecs'])} company-side names in no served file "
          f"({n_files} scanned)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
