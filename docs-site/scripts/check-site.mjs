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
//   6. passthrough the verifier page is not built by Next (it is served from docs/, with only its capsulectl version stamped)
//   7. sitemap    out/sitemap.xml lists exactly every built page, passthrough page and sitemapPages
//                 entry, and no sitemap.xml is committed
//   8. fragments  each shared section (site.config.json fragments) is spliced into its pages outside the
//                 docs exactly as the fragment file reads, so the generated copy cannot drift; the
//                 site-wide banner (everyPage) is also on every HTML file the docs build writes, and
//                 on every page served outside it
//   9. conformance the conformance page shows the pinned commit, one table row per set in the pulled
//                 index, and each vector excerpt byte for byte as the lines of the pulled file it names
//  10. listing    every data/specifications.json implementation row has a first link; a row with no
//                 public source ("source": "none") has a name and a vector_run whose output is that
//                 link; a vector_run names sets of the pulled index, a tag or full SHA, a draft
//                 revision and an https output
//  11. runs       every data/specifications.json run has an implementer, its approved statement, drafts with
//                 their revisions, https vector and record links, and commits with full SHAs;
//                 /docs/implementations shows one list under the Independent implementations heading, with
//                 one entry per run, each statement byte for byte as the data holds it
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

for (const s of NO_GIT ? [] : MANIFEST.sources) {
  const dir = join(ROOT, ".sources", `${s.id}-${s.ref}`);
  for (const inp of (PROV.inputs || []).filter((p) => p.repo === s.repo)) {
    for (const l of new Set(readFileSync(join(dir, inp.path), "utf8").split("\n"))) {
      const n = norm(l);
      if (n.length < 60) continue;
      sourceLines++;
      if (committedLines.has(n)) fail("no-copy", `${committedLines.get(n)} carries a line of ${s.repo}:${inp.path}: "${n.slice(0, 90)}…"`);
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
// the site's own pages (sitemapPages marked site): a twin in out/_site/, served at the root beside the page
const sitePages = (SITE.sitemapPages || []).filter((p) => p.site).map((p) => p.file.replace(/^\.\.\//, "").replace(/\.html$/, ".md"));
for (const md of sitePages) {
  if (!existsSync(join(OUT, "_site", md))) fail("outputs", `no twin for the site page ${md.replace(/\.md$/, ".html")}`);
  if (!llms.includes(`](${SITE.origin}/${md})`)) fail("outputs", `llms.txt does not link ${SITE.origin}/${md}`);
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

// 8. fragments: the copy tools/build_docs.py splices between <!--chrome:NAME--> markers. An everyPage
// fragment (the site-wide banner) must also be on every HTML file of the docs build, and its
// splicedInto must name every page served outside it, so a new page cannot ship without it.
const allHtml = (dir) => readdirSync(dir).flatMap((n) => {
  const p = join(dir, n);
  if (statSync(p).isDirectory()) return n.startsWith("_") ? [] : allHtml(p);
  return n.endsWith(".html") ? [p] : [];
});
let everyPageCount = 0;
for (const f of SITE.fragments || []) {
  const frag = readFileSync(resolve(ROOT, f.file), "utf8").replace(/^(?:<!--[\s\S]*?-->\s*)+/, "");
  const targets = [].concat(f.splicedInto);
  for (const t of targets) {
    const page = readFileSync(resolve(ROOT, t), "utf8");
    const m = page.match(new RegExp(`<!--chrome:${f.marker}-->([\\s\\S]*?)<!--/chrome:${f.marker}-->`));
    if (!m) fail("fragments", `${t} has no chrome:${f.marker} block`);
    else if (m[1] !== frag) fail("fragments", `${t} chrome:${f.marker} differs from ${f.file}; run python3 tools/build_docs.py`);
  }
  if (f.everyPage) {
    const outside = [...(SITE.passthroughPages || []), ...(SITE.sitemapPages || [])].map((p) => p.file);
    if (SITE.notFoundPage) outside.push(SITE.notFoundPage);
    for (const o of outside) if (!targets.some((t) => resolve(ROOT, t) === resolve(ROOT, o))) fail("fragments", `${f.file} is on every page, but splicedInto does not name ${o}`);
    const body = frag.trim();
    for (const h of existsSync(OUT) ? allHtml(OUT) : []) {
      everyPageCount++;
      if (!readFileSync(h, "utf8").includes(body)) fail("fragments", `${relative(ROOT, h)} does not carry ${f.file}`);
    }
  }
}

// 9. conformance
const vsrc = MANIFEST.sources.find((x) => x.vectorIndex);
let conf = null;
if (vsrc) {
  const cpath = join(ROOT, ".sources", "conformance.json");
  const page = join(OUT, vsrc.vectorIndex.page + ".html");
  if (!existsSync(cpath)) fail("conformance", ".sources/conformance.json missing; run npm run pull");
  else if (!existsSync(page)) fail("conformance", `${vsrc.vectorIndex.page}.html is not in the build`);
  else {
    conf = JSON.parse(readFileSync(cpath, "utf8"));
    const html = readFileSync(page, "utf8");
    // React's text escaping
    const esc = (t) => t.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;").replace(/'/g, "&#x27;");
    if (conf.ref !== vsrc.ref || conf.repo !== vsrc.repo) fail("conformance", `conformance.json is ${conf.repo}@${conf.ref}, the manifest pins ${vsrc.repo}@${vsrc.ref}`);
    // an anchor inside an anchor is invalid HTML; the browser splits it and the page fails to hydrate
    if (/<a [^>]*>(?:(?!<\/a>)[\s\S])*?<a /.test(html.match(/<main[\s\S]*<\/main>/)?.[0] || "")) fail("conformance", "the page nests a link inside a link");
    if (!html.includes(`<code>${vsrc.ref}</code>`)) fail("conformance", `the page does not show the pinned commit ${vsrc.ref}`);
    const rows = [...html.matchAll(/<table class="t vsets"[\s\S]*?<\/table>/g)].map((m) => [...m[0].matchAll(/<tr><th><a [^>]*><code>([\s\S]*?)<\/code><\/a><\/th>(?:<td>[\s\S]*?<\/td>){2}<td class="num">([\d,]+)<\/td>/g)]).flat();
    const shown = new Map(rows.map((m) => [m[1].replace(/<[^>]*>/g, ""), Number(m[2].replace(/,/g, ""))]));
    if (rows.length !== conf.sets.length) fail("conformance", `the page has ${rows.length} set row(s), the index ${conf.sets.length}`);
    for (const st of conf.sets) if (shown.get(st.path) !== st.cases) fail("conformance", `${st.path}: page shows ${shown.get(st.path)} case(s), the index ${st.cases}`);
    const dir = join(ROOT, ".sources", `${vsrc.id}-${vsrc.ref}`);
    for (const x of vsrc.vectorIndex.samples) {
      const sm = conf.samples.find((y) => y.id === x.id);
      if (!sm) {
        fail("conformance", `sample ${x.id} missing from conformance.json`);
        continue;
      }
      const lines = readFileSync(join(dir, x.path), "utf8").split("\n").slice(sm.lines[0] - 1, sm.lines[1]).join("\n");
      if (sm.path !== x.path || sm.text !== lines) fail("conformance", `sample ${x.id} is not lines ${sm.lines[0]}-${sm.lines[1]} of ${x.path} byte for byte`);
      if (!html.includes(`<code>${esc(sm.text)}</code>`)) fail("conformance", `the page does not show sample ${x.id} verbatim`);
    }
  }
}

// 10. listing
const SPECS = JSON.parse(readFileSync(join(REPO, "data", "specifications.json"), "utf8"));
const setPaths = new Set((conf?.sets || []).map((x) => x.path));
const HTTPS = /^https:\/\/[^\s"<>]+$/;
let runs = 0;
for (const i of SPECS.implementations || []) {
  const where = `implementation ${JSON.stringify(i.id)}`;
  if (!Array.isArray(i.links) || !i.links.length || !HTTPS.test(i.links[0][1] || "")) fail("listing", `${where}: no https first link`);
  if (i.source !== undefined && i.source !== "none") fail("listing", `${where}: source is "none" or absent`);
  if (i.source === "none") {
    if (typeof i.name !== "string" || !i.name.trim()) fail("listing", `${where}: a row with no public source needs a name`);
    if (!i.vector_run) fail("listing", `${where}: a row with no public source needs a vector_run`);
    else if (i.links?.[0]?.[1] !== i.vector_run.output) fail("listing", `${where}: its first link must be its vector run output`);
  }
  const r = i.vector_run;
  if (!r) continue;
  runs++;
  if (!/^[0-9a-f]{40}$/.test(r.at || "") && !/^[A-Za-z0-9._/-]*v\d+\.\d+\.\d+$/.test(r.at || "")) fail("listing", `${where}: vector_run.at ${JSON.stringify(r.at)} is not a tag or a full commit SHA`);
  if (!/^draft-[a-z0-9-]+-\d\d$/.test(r.rev || "")) fail("listing", `${where}: vector_run.rev ${JSON.stringify(r.rev)} is not a draft name with its revision`);
  if (!HTTPS.test(r.output || "")) fail("listing", `${where}: vector_run.output is not an https URL`);
  if (!Array.isArray(r.sets) || !r.sets.length) fail("listing", `${where}: vector_run.sets is empty`);
  for (const x of r.sets || []) if (!setPaths.has(x)) fail("listing", `${where}: vector_run names ${x}, not a set of the pulled index`);
}

// 11. runs: other parties' published vector runs, each in the implementer's approved words
const RUNS = SPECS.runs || [];
const httpsLinks = (ls) => Array.isArray(ls) && ls.length > 0 && ls.every((l) => Array.isArray(l) && typeof l[0] === "string" && l[0].trim() && HTTPS.test(l[1] || ""));
const text = (t) => typeof t === "string" && t.trim().length > 0;
RUNS.forEach((r, n) => {
  const where = `run ${n} (${JSON.stringify(r.implementer)})`;
  if (!text(r.implementer)) fail("runs", `${where}: no implementer`);
  if (!text(r.statement)) fail("runs", `${where}: no statement`);
  if (r.disclosure !== undefined && !text(r.disclosure)) fail("runs", `${where}: an empty disclosure`);
  if (!Array.isArray(r.drafts) || !r.drafts.length || !r.drafts.every((d) => /^draft-[a-z0-9-]+-\d\d$/.test(d))) fail("runs", `${where}: drafts must each be a draft name with its revision`);
  if (!httpsLinks(r.vectors)) fail("runs", `${where}: vectors must be labelled https links`);
  if (!Array.isArray(r.commits) || !r.commits.length || !r.commits.every((c) => /^[A-Za-z0-9_.-]+\/[A-Za-z0-9_.-]+$/.test(c?.repo || "") && /^[0-9a-f]{40}$/.test(c?.sha || ""))) fail("runs", `${where}: commits need repo owner/name and a full 40-character SHA`);
  if (!httpsLinks(r.record)) fail("runs", `${where}: record must be labelled https links to the public run record`);
});
{
  const page = join(OUT, "implementations.html");
  if (!existsSync(page)) fail("runs", "implementations.html is not in the build");
  else {
    const html = readFileSync(page, "utf8");
    // React's text escaping, as in check 9
    const esc = (t) => t.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;").replace(/'/g, "&#x27;");
    const lists = [...html.matchAll(/<ul class="runs" role="list">([\s\S]*?)<\/ul>/g)];
    const counts = lists.map((m) => (m[1].match(/<li class="run">/g) || []).length);
    if (counts.join() !== String(RUNS.length)) fail("runs", `the page shows run list(s) ${JSON.stringify(counts)}, the data one list of ${RUNS.length}`);
    const iInd = html.indexOf('id="independent"');
    // the list sits in the #independent section: after its heading and before the next h2/h3
    const next = iInd >= 0 ? html.slice(iInd).search(/<h[23][\s>]/) : -1;
    const end = next >= 0 ? iInd + next : html.length;
    if (!(iInd >= 0 && lists.length === 1 && lists[0].index > iInd && lists[0].index < end)) fail("runs", "the run list must sit in the Independent implementations section, before the next heading");
    // card n shows run n's implementer and run n's statement, so two statements swapped between cards fail
    const cards = lists.length ? lists[0][1].split('<li class="run">').slice(1) : [];
    RUNS.forEach((r, n) => {
      const c = cards[n] || "";
      if (text(r.implementer) && !c.includes(`<p class="run-who">${esc(r.implementer)}</p>`)) fail("runs", `card ${n}: does not show the implementer ${JSON.stringify(r.implementer)}`);
      if (text(r.statement) && !c.includes(`<p class="run-statement">${esc(r.statement)}</p>`)) fail("runs", `card ${n} (${JSON.stringify(r.implementer)}): its statement is not on its card byte for byte`);
    });
  }
}

if (failures.length) {
  console.error(`check-site: ${failures.length} failure(s)\n  ` + failures.join("\n  "));
  process.exit(1);
}
console.log(
  `check-site: ok${NO_GIT ? " (--no-git: no-copy and committed-output checks skipped)" : ""} — ${MANIFEST.sources.length} source(s) at full SHAs; ${sourceLines} source and rendered lines, none in the committed tree; ` +
    `${PROV.pages.length} pulled page(s) built; ${pages.length} page(s) and ${sitePages.length} site page(s) with twins, all in llms.txt; Pagefind index present; passthrough intact; sitemap lists all ${smCount} URLs; ${(SITE.fragments || []).length} shared fragment(s) in step, the banner on ${everyPageCount} built HTML file(s) and every page outside the build; ` +
    `conformance page: ${conf ? `${conf.sets.length} sets, ${conf.samples.length} excerpts byte for byte` : "none"}; ${(SPECS.implementations || []).length} implementation row(s), ${runs} with a vector run; ${RUNS.length} published run(s), each statement byte for byte`,
);
