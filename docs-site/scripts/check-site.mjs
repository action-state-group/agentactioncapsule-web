#!/usr/bin/env node
// SPDX-License-Identifier: Apache-2.0
// Checks on the docs build, run after `npm run build` (CI: .github/workflows/docs-site.yml).
//
//   1. manifest   every source in docs-sources.json is pinned at a full 40-character SHA and allowlisted
//   2. no-copy    no line of a pulled source file (60+ characters) appears anywhere in the committed
//                 tree: repository pages reach the site only through the manifest
//   3. pulled     every pulled page is in the build, and every page in the provenance list names the
//                 manifest's repo and ref
//   4. outputs    llms.txt, llms-full.txt and a .md twin for every built page exist in out/, and none
//                 of them is committed
//   5. search     the Pagefind index exists and holds every built page
//   6. passthrough the verifier page is not built by Next (it is served byte-identical from docs/)
//   7. sitemap    out/sitemap.xml lists exactly every built page, passthrough page and sitemapPages
//                 entry, and no sitemap.xml is committed
//   8. fragments  each shared section (site.config.json fragments) is spliced into its page outside the
//                 docs exactly as the fragment file reads, so the generated copy cannot drift
//
// --no-git skips the two checks that read the git index (no-copy, committed outputs): the image
// build has no .git; CI runs them in full.
// Exit 1 on any failure, listing every one.
import { execFileSync } from "node:child_process";
import { existsSync, readFileSync, readdirSync, statSync } from "node:fs";
import { dirname, join, relative, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { validateManifest } from "./pull-sources.mjs";
import { builtPages } from "./pages.mjs";

const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const REPO = resolve(ROOT, "..");
const OUT = join(ROOT, "out");
const SITE = JSON.parse(readFileSync(join(ROOT, "site.config.json"), "utf8"));
const MANIFEST = JSON.parse(readFileSync(join(ROOT, "docs-sources.json"), "utf8"));
const PROV = JSON.parse(readFileSync(join(ROOT, ".sources", "provenance.json"), "utf8"));
const NO_GIT = process.argv.includes("--no-git");
const failures = [];
const fail = (check, msg) => failures.push(`${check}: ${msg}`);

// 1. manifest (nothing else can be checked against a manifest that does not validate)
for (const e of validateManifest(MANIFEST, SITE.sourceAllowlist || [])) fail("manifest", e);
if (failures.length) {
  console.error(`check-site: ${failures.length} failure(s)\n  ` + failures.join("\n  "));
  process.exit(1);
}

// 2. no-copy
const norm = (l) => l.replace(/\s+/g, " ").trim();
const tracked = (NO_GIT ? "" : execFileSync("git", ["ls-files", "-z"], { cwd: REPO }))
  .toString()
  .split("\0")
  .filter(Boolean)
  .filter((f) => !/\.(png|ico|jpg|jpeg|gif|webp|woff2?|pdf)$/i.test(f));
const committedLines = new Map();
for (const f of tracked) {
  const p = join(REPO, f);
  if (!existsSync(p) || statSync(p).isDirectory()) continue;
  for (const l of readFileSync(p, "utf8").split("\n")) {
    const n = norm(l);
    if (n.length >= 60 && !committedLines.has(n)) committedLines.set(n, f);
  }
}
let sourceLines = 0;
for (const s of NO_GIT ? [] : MANIFEST.sources) {
  const dir = join(ROOT, ".sources", `${s.id}-${s.ref}`);
  for (const pg of PROV.pages.filter((p) => p.repo === s.repo)) {
    // the source as written, and as this site renders it (references and anchors expanded)
    const raw = readFileSync(join(dir, pg.path), "utf8").split("\n");
    const rendered = readFileSync(join(ROOT, pg.file), "utf8").split("\n");
    for (const l of new Set([...raw, ...rendered])) {
      const n = norm(l);
      if (n.length < 60 || n.startsWith("> Rendered from ")) continue;
      sourceLines++;
      if (committedLines.has(n)) fail("no-copy", `${committedLines.get(n)} carries a line of ${s.repo}:${pg.path}: "${n.slice(0, 90)}…"`);
    }
  }
}

// 3. pulled
for (const pg of PROV.pages) {
  const src = MANIFEST.sources.find((s) => s.repo === pg.repo);
  if (!src || src.ref !== pg.ref) fail("pulled", `${pg.route} names ${pg.repo}@${pg.ref}, not the manifest's pin`);
  if (!existsSync(join(OUT, pg.route.replace(/^\//, "") + ".html"))) fail("pulled", `${pg.route} is not in the build`);
}

// 4. outputs
const pages = builtPages(OUT).map((r) => r + ".html");
for (const f of ["llms.txt", "llms-full.txt"]) if (!existsSync(join(OUT, f))) fail("outputs", `out/${f} missing`);
for (const pg of pages) if (!existsSync(join(OUT, pg.replace(/\.html$/, ".md")))) fail("outputs", `no twin for ${pg}`);
for (const pt of SITE.passthroughPages || []) if (!existsSync(join(OUT, pt.route + ".md"))) fail("outputs", `no twin for passthrough ${pt.route}`);
const committedOutputs = tracked.filter((f) => /(^|\/)(llms(-full)?\.txt|sitemap\.xml)$/.test(f) || f.startsWith("docs-site/out/"));
for (const f of committedOutputs) fail("outputs", `${f} is committed; it is a build output`);
const llms = existsSync(join(OUT, "llms.txt")) ? readFileSync(join(OUT, "llms.txt"), "utf8") : "";
for (const pg of pages) {
  const url = `${SITE.origin}${SITE.basePath}/${pg.replace(/\.html$/, ".md")}`;
  if (!llms.includes(`](${url})`)) fail("outputs", `llms.txt does not link ${url}`);
}

// 5. search
const entry = join(OUT, "_pagefind", "pagefind-entry.json");
if (!existsSync(entry)) fail("search", "out/_pagefind/pagefind-entry.json missing");
else {
  const e = JSON.parse(readFileSync(entry, "utf8"));
  const indexed = Object.values(e.languages || {}).reduce((n, l) => n + (l.page_count || 0), 0);
  // every page that opts into search (older draft revisions opt out with front matter searchable: false)
  const searchable = pages.filter((pg) => readFileSync(join(OUT, pg), "utf8").includes('<main data-pagefind-body="true">'));
  const archived = pages.filter((pg) => /(^|\/)archive\//.test(pg));
  if (indexed !== searchable.length) fail("search", `Pagefind indexed ${indexed} page(s), ${searchable.length} are searchable`);
  if (searchable.length !== pages.length - archived.length) fail("search", `${pages.length - archived.length} current page(s) should be searchable, ${searchable.length} are`);
}

// 6. passthrough
for (const pt of SITE.passthroughPages || []) {
  if (existsSync(join(OUT, pt.route + ".html"))) fail("passthrough", `${pt.route}.html is built by Next; it must come only from ${pt.file}`);
  if (!existsSync(resolve(ROOT, pt.file))) fail("passthrough", `${pt.file} missing`);
}

// 7. sitemap: expected URLs derived here, not by the generator
const smPath = join(OUT, "sitemap.xml");
let smCount = 0;
if (!existsSync(smPath)) fail("sitemap", "out/sitemap.xml missing");
else {
  const listed = [...readFileSync(smPath, "utf8").matchAll(/<loc>([^<]+)<\/loc>/g)].map((m) => m[1].replace(/&amp;/g, "&"));
  smCount = listed.length;
  const want = new Set();
  for (const pg of pages) {
    const r = pg.replace(/\.html$/, "");
    want.add(`${SITE.origin}${SITE.basePath}/${r === "index" ? "" : r.replace(/\/index$/, "")}`);
  }
  for (const p of [...(SITE.passthroughPages || []), ...(SITE.sitemapPages || [])]) {
    const m = readFileSync(resolve(ROOT, p.file), "utf8").match(/<link rel="canonical" href="([^"]+)"/);
    if (!m) fail("sitemap", `${p.file} declares no canonical URL`);
    else want.add(m[1]);
  }
  for (const u of want) if (!listed.includes(u)) fail("sitemap", `${u} is not in sitemap.xml`);
  for (const u of listed) if (!want.has(u)) fail("sitemap", `sitemap.xml lists ${u}, which is not a page of this site`);
  if (new Set(listed).size !== listed.length) fail("sitemap", "sitemap.xml lists a URL twice");
}

// 8. fragments: the copy tools/build_docs.py splices between <!--chrome:NAME--> markers
for (const f of SITE.fragments || []) {
  const frag = readFileSync(resolve(ROOT, f.file), "utf8").replace(/^(?:<!--[\s\S]*?-->\s*)+/, "");
  const page = readFileSync(resolve(ROOT, f.splicedInto), "utf8");
  const m = page.match(new RegExp(`<!--chrome:${f.marker}-->([\\s\\S]*?)<!--/chrome:${f.marker}-->`));
  if (!m) fail("fragments", `${f.splicedInto} has no chrome:${f.marker} block`);
  else if (m[1] !== frag) fail("fragments", `${f.splicedInto} chrome:${f.marker} differs from ${f.file}; run python3 tools/build_docs.py`);
}

if (failures.length) {
  console.error(`check-site: ${failures.length} failure(s)\n  ` + failures.join("\n  "));
  process.exit(1);
}
console.log(
  `check-site: ok${NO_GIT ? " (--no-git: no-copy and committed-output checks skipped)" : ""} — ${MANIFEST.sources.length} source(s) at full SHAs; ${sourceLines} source and rendered lines, none in the committed tree; ` +
    `${PROV.pages.length} pulled page(s) built; ${pages.length} page(s) with twins, all in llms.txt; Pagefind index present; passthrough intact; sitemap lists all ${smCount} URLs; ${(SITE.fragments || []).length} shared fragment(s) in step`,
);
