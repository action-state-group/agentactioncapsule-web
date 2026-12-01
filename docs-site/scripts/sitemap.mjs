#!/usr/bin/env node
// SPDX-License-Identifier: Apache-2.0
// Postbuild: out/sitemap.xml, served at /sitemap.xml (robots.txt points there). Never committed.
//
// It lists every page the site serves: each page Next built (pulled pages included), each
// passthrough page, and the pages outside the docs (site.config.json sitemapPages). A page that
// declares <link rel="canonical"> is listed at that URL; a built page, which declares none, at its
// clean route (the form the site's own links use). No lastmod: the image build has no git
// history to take a true date from, and a wrong date is worse than none.
import { existsSync, readFileSync, writeFileSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { builtPages } from "./pages.mjs";

const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const OUT = join(ROOT, "out");
const SITE = JSON.parse(readFileSync(join(ROOT, "site.config.json"), "utf8"));

const canonical = (html) => (html.match(/<link rel="canonical" href="([^"]+)"/) || [])[1];
const esc = (s) => s.replace(/&/g, "&amp;").replace(/</g, "&lt;");

export function sitemapUrls() {
  const urls = [];
  for (const route of builtPages(OUT)) {
    const html = readFileSync(join(OUT, route + ".html"), "utf8");
    const clean = route === "index" ? "/" : "/" + route.replace(/\/index$/, "");
    urls.push(canonical(html) || `${SITE.origin}${SITE.basePath}${clean}`);
  }
  for (const p of [...(SITE.passthroughPages || []), ...(SITE.sitemapPages || [])]) {
    const file = resolve(ROOT, p.file);
    if (!existsSync(file)) throw new Error(`sitemap: ${p.file} not found`);
    const url = canonical(readFileSync(file, "utf8"));
    if (!url) throw new Error(`sitemap: ${p.file} declares no rel=canonical`);
    urls.push(url);
  }
  const dup = urls.find((u, i) => urls.indexOf(u) !== i);
  if (dup) throw new Error(`sitemap: ${dup} listed twice`);
  return urls;
}

if (import.meta.url === `file://${process.argv[1]}`) {
  const urls = sitemapUrls();
  writeFileSync(
    join(OUT, "sitemap.xml"),
    '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' +
      urls.map((u) => `  <url><loc>${esc(u)}</loc></url>`).join("\n") +
      "\n</urlset>\n",
  );
  console.log(`sitemap: ${urls.length} URLs`);
}
