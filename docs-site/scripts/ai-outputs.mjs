#!/usr/bin/env node
// SPDX-License-Identifier: Apache-2.0
// Postbuild: the AI-friendly outputs, generated from the built site, never committed.
//
//   out/<route>.md     a markdown twin of every page (served at the page URL + ".md")
//   out/llms.txt       an index in the llms.txt format, linking every twin
//   out/llms-full.txt  every twin concatenated
//
// A page pulled from another repository gets its pulled markdown as its twin (front matter
// dropped). A page written here, and a passthrough page, gets markdown converted from its built
// HTML, so a table or figure generated at build time is in the twin as it is on the page.
import { existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import TurndownService from "turndown";
import { gfm } from "turndown-plugin-gfm";
import { builtPages } from "./pages.mjs";

const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const OUT = join(ROOT, "out");
const SITE = JSON.parse(readFileSync(join(ROOT, "site.config.json"), "utf8"));
const MANIFEST = JSON.parse(readFileSync(join(ROOT, "docs-sources.json"), "utf8"));
const PROVENANCE = JSON.parse(readFileSync(join(ROOT, ".sources", "provenance.json"), "utf8"));
const META = (await import(join(ROOT, "content", "_meta.js"))).default;
// Pages not built by Next (the image build stamps only their capsulectl version), with their twins made here too.
const PASSTHROUGH = (SITE.passthroughPages || []).map((p) => ({ ...p, file: resolve(ROOT, p.file) }));
// The site's own pages at the root (tools/site_pages.py; sitemapPages entries marked "site"). Each
// twin goes to out/_site/<path>.md, served at the root beside its page (/why -> /why.md, / -> /index.md),
// and the page names that URL in its <link rel="alternate" type="text/markdown">.
const SITE_PAGES = (SITE.sitemapPages || []).filter((p) => p.site).map((p) => resolve(ROOT, p.file));

const base = `${SITE.origin}${SITE.basePath}`;
const twinUrl = (route) => `${base}/${route}.md`;

// --- HTML -> markdown -------------------------------------------------------------------------
const td = new TurndownService({ headingStyle: "atx", codeBlockStyle: "fenced", bulletListMarker: "-" });
td.use(gfm);
td.remove(["script", "style", "noscript", "button", "template"]);
td.addRule("permalink", { filter: (n) => n.nodeName === "A" && /subheading-anchor/.test(n.getAttribute("class") || ""), replacement: () => "" });
td.addRule("svg", {
  filter: (n) => n.nodeName.toLowerCase() === "svg",
  replacement: (_, n) => {
    // a figure drawn twice, wide and narrow (components/guide-figures.tsx), is described once
    const label = n.getAttribute("data-variant") === "narrow" ? "" : n.getAttribute("aria-label");
    return label ? `\n\n[Figure: ${label}]\n\n` : "";
  },
});
td.addRule("pre", {
  filter: (n) => n.nodeName === "PRE",
  replacement: (_, n) => "\n\n```\n" + n.textContent.replace(/\n$/, "") + "\n```\n\n",
});
td.addRule("absolute-links", {
  filter: (n) => n.nodeName === "A" && n.getAttribute("href"),
  replacement: (content, n) => {
    let href = n.getAttribute("href");
    if (href.startsWith("/") && !href.startsWith("//")) href = SITE.origin + href;
    return content.trim() ? `[${content.trim()}](${href})` : "";
  },
});

function htmlTwin(html, container) {
  let body;
  if (container === "main") {
    const m = html.match(/<main(?: data-pagefind-body="true")?>([\s\S]*?)<\/main>/);
    if (!m) throw new Error("no <main> in a built page");
    body = m[1];
  } else {
    const m = html.match(/<article>([\s\S]*?)<\/article>/);
    if (!m) throw new Error("no <article> in a passthrough page");
    body = m[1].replace(/<!--chrome:next-->[\s\S]*?<!--\/chrome:next-->/, "").replace(/<div class="crumb">[\s\S]*?<\/div>/, "");
  }
  return td.turndown(body).replace(/\n{3,}/g, "\n\n").trim() + "\n";
}

function stripFrontMatter(md) {
  return md.replace(/^---\n[\s\S]*?\n---\n/, "").trim() + "\n";
}

function frontMatterField(md, key) {
  const m = md.match(new RegExp(`^${key}:\\s*(".*")\\s*$`, "m"));
  return m ? JSON.parse(m[1]) : null;
}

// --- the pages ----------------------------------------------------------------------------------

const pulled = new Map(PROVENANCE.pages.map((p) => [p.route.replace(/^\//, ""), p]));
const pages = [];
for (const route of builtPages(OUT)) {
  const html = readFileSync(join(OUT, route + ".html"), "utf8");
  const title = route === "index" ? "Overview" : (html.match(/<title>([^<]*)<\/title>/) || [])[1]?.replace(/\s*·\s*Agent Action Capsule$/, "").replace(/&amp;/g, "&").replace(/&#x27;/g, "'") || route;
  const p = pulled.get(route);
  let md, description = (html.match(/<meta name="description" content="([^"]*)"/) || [])[1] || "";
  if (p) {
    const src = readFileSync(join(ROOT, p.file), "utf8");
    md = stripFrontMatter(src);
  } else {
    md = `# ${title}\n\n` + htmlTwin(html, "main").replace(/^#\s+.*\n+/, "");
  }
  pages.push({ route, title, description: description.replace(/&#x27;/g, "'").replace(/&quot;/g, '"').replace(/&amp;/g, "&"), md, pulled: p });
}
for (const pt of PASSTHROUGH) {
  const html = readFileSync(pt.file, "utf8");
  pages.push({ route: pt.route, title: pt.title, description: pt.description || "", md: `# ${pt.title}\n\n` + htmlTwin(html, "article").replace(/^#\s+.*\n+/, "") });
}

const sitePages = [];
for (const file of SITE_PAGES) {
  const html = readFileSync(file, "utf8");
  const attr = (re) => ((html.match(re) || [])[1] || "").replace(/&#x27;|&#39;/g, "'").replace(/&quot;/g, '"').replace(/&amp;/g, "&");
  const twin = attr(/<link rel="alternate" type="text\/markdown" href="([^"]+)"/);
  if (!twin.startsWith(SITE.origin + "/")) throw new Error(`${file}: no markdown twin link`);
  const m = html.match(/<main id="main">([\s\S]*?)<\/main>/);
  if (!m) throw new Error(`${file}: no <main id="main">`);
  const title = attr(/<meta property="og:title" content="([^"]*)"/);
  const md = td.turndown(m[1]).replace(/\n{3,}/g, "\n\n").trim() + "\n";
  sitePages.push({ twin, title, description: attr(/<meta name="description" content="([^"]*)"/), md });
  const out = join(OUT, "_site", twin.slice(SITE.origin.length + 1));
  mkdirSync(dirname(out), { recursive: true });
  writeFileSync(out, `<!-- ${twin} -->\n\n` + md);
}

for (const pg of pages) {
  const header = pg.pulled
    ? `<!-- ${twinUrl(pg.route)} · rendered from ${pg.pulled.repo} ${pg.pulled.path} at ${pg.pulled.ref} -->\n\n`
    : `<!-- ${twinUrl(pg.route)} -->\n\n`;
  writeFileSync(join(OUT, pg.route + ".md"), header + pg.md);
}

// --- llms.txt: sidebar order for this site's pages, then each pulled mount -----------------------
const byRoute = new Map(pages.map((p) => [p.route, p]));
const line = (p) => `- [${p.title}](${twinUrl(p.route)})${p.description ? `: ${p.description}` : ""}`;
const sections = [];
let current = { heading: "Docs", items: [] };
const mountRoutes = new Set();
for (const s of MANIFEST.sources) for (const m of s.mounts) mountRoutes.add(m.to);
for (const [key, val] of Object.entries(META)) {
  if (val && typeof val === "object" && val.type === "separator") {
    if (current.items.length) sections.push(current);
    current = { heading: val.title, items: [] };
    continue;
  }
  if (mountRoutes.has(key)) continue;
  const p = byRoute.get(key);
  if (p) current.items.push(line(p));
  // a folder of pages (content/<key>/, with its own _meta.js): its pages follow it, in that order
  const sub = join(ROOT, "content", key, "_meta.js");
  if (existsSync(sub)) {
    for (const k of Object.keys((await import(sub)).default)) {
      const sp = byRoute.get(`${key}/${k}`);
      if (sp) current.items.push(line(sp));
    }
  }
}
if (current.items.length) sections.push(current);
for (const s of MANIFEST.sources) {
  for (const m of s.mounts) {
    const mine = pages.filter((p) => p.pulled && p.route.startsWith(m.to + "/"));
    const current = mine.filter((p) => !p.route.startsWith(m.to + "/archive/")).map(line);
    const archive = mine.filter((p) => p.route.startsWith(m.to + "/archive/")).map(line);
    if (current.length) sections.push({ heading: `${m.title} (from ${s.repo} at ${s.ref})`, items: current });
    if (archive.length) sections.push({ heading: `${m.title}: older revisions`, items: archive });
  }
}
// the site's own pages first: they are where a reader starts
if (sitePages.length) sections.unshift({ heading: "The site", items: sitePages.map((p) => `- [${p.title}](${p.twin})${p.description ? `: ${p.description}` : ""}`) });
const listed = new Set(sections.flatMap((s) => s.items));
const missing = pages.filter((p) => !listed.has(line(p)));
if (missing.length) sections.push({ heading: "Other pages", items: missing.map(line) });

const L = SITE.llms;
const llms = [
  `# ${L.title}`,
  "",
  `> ${L.summary}`,
  "",
  L.twinNote,
  "",
  ...sections.flatMap((s) => [`## ${s.heading}`, ...s.items, ""]),
  `## ${L.notesHeading}`,
  L.notes,
  "",
].join("\n");
writeFileSync(join(OUT, "llms.txt"), llms);

const full = [`# ${L.title}`, "", `> ${L.summary}`, ""];
// Older draft revisions are linked from llms.txt but left out of the full text: the latest
// revision of each draft is in it, and the archive would multiply its size several times over.
for (const p of sitePages) full.push("", "---", "", `<!-- ${p.twin} -->`, "", p.md.trim(), "");
for (const p of pages.filter((p) => !/(^|\/)archive\//.test(p.route))) full.push("", "---", "", `<!-- ${twinUrl(p.route)} -->`, "", p.md.trim(), "");
writeFileSync(join(OUT, "llms-full.txt"), full.join("\n"));

console.log(`ai-outputs: ${pages.length} .md twins and ${sitePages.length} site-page twins, llms.txt (${sections.length} sections), llms-full.txt (${(full.join("\n").length / 1024).toFixed(0)} KiB)`);
if (!existsSync(join(OUT, "llms.txt"))) process.exit(1);
