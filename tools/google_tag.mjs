#!/usr/bin/env node
// SPDX-License-Identifier: Apache-2.0
// The Google tag: one copy, stamped into every served HTML page by the image build (Dockerfile,
// "tagged" stage), never written into a page by hand. The check enumerates the served tree and
// fails if a page has no tag, more than one, a loader without its inline snippet, or any container
// ID but this site's.
//
//   node tools/google_tag.mjs stamp <root>   insert the tag right after <head> in every .html under root
//   node tools/google_tag.mjs check <root>   fail unless every .html under root carries it exactly once
//
// Pages kept untagged are listed in UNTAGGED, each with its reason; nowhere else.
import { readFileSync, readdirSync, writeFileSync } from "node:fs";
import { join, relative, sep } from "node:path";
import { pathToFileURL } from "node:url";

export const SITE_ID = "GTM-KCTX9NSD";

// Served paths (relative to the web root) that carry no tag.
export const UNTAGGED = [
  {
    path: "docs/verify-a-capsule.html",
    reason: "The in-page verifier sends nothing: its Content-Security-Policy is connect-src 'none' (asserted by tests/verify_bundle.test.mjs); everything it loads (fonts, icons, two scripts from docs/vendor/) is same-origin.",
  },
  {
    path: "docs/explore.html",
    reason: "The explorer's own text promises \"nothing is sent anywhere\" (docs-site/content/explore.mdx).",
  },
];

export const TAG = `<script async src="https://www.googletagmanager.com/gtm.js?id=${SITE_ID}"></script>
<script>
  window.dataLayer = window.dataLayer || [];
  function gtag(){dataLayer.push(arguments);}
  gtag('js', new Date());
</script>
`;

const HEAD = /<head(?:\s[^>]*)?>/i;
const LOADER = /googletagmanager\.com\/gtm\.js/g;
const ANY_ID = /\bGTM-[A-Z0-9]{4,}\b/g;

export function htmlFiles(root) {
  const out = [];
  const walk = (dir) => {
    for (const e of readdirSync(dir, { withFileTypes: true })) {
      const p = join(dir, e.name);
      if (e.isDirectory()) walk(p);
      else if (/\.html?$/i.test(e.name)) out.push(relative(root, p).split(sep).join("/"));
    }
  };
  walk(root);
  return out.sort();
}

const untagged = new Set(UNTAGGED.map((u) => u.path));

export function stampHtml(html) {
  const m = HEAD.exec(html);
  if (!m) return null;
  const at = m.index + m[0].length;
  return `${html.slice(0, at)}\n${TAG}${html.slice(at)}`;
}

// Problems with one page's HTML, as strings; empty means it passes.
export function problems(rel, html) {
  const out = [];
  const loaders = (html.match(LOADER) || []).length;
  const ids = html.match(ANY_ID) || [];
  for (const id of new Set(ids)) {
    if (id !== SITE_ID) out.push(`container ID ${id} is not this site's (${SITE_ID})`);
  }
  if (untagged.has(rel)) {
    if (loaders || ids.length) out.push("listed in UNTAGGED but carries a Google tag");
    return out;
  }
  if (loaders === 0) out.push("no Google tag");
  if (loaders > 1) out.push(`${loaders} Google tags (want 1)`);
  const own = ids.filter((id) => id === SITE_ID).length;
  if (loaders === 1 && own !== 1) out.push(`the tag names ${SITE_ID} ${own} times (want 1)`);
  const m = HEAD.exec(html);
  if (loaders === 1 && m && !html.slice(m.index + m[0].length).trimStart().startsWith(TAG.split("\n")[0])) {
    out.push("the tag is not the first thing after <head>");
  }
  if (loaders === 1 && !html.includes(TAG)) out.push("the loader line is not followed by the tag's inline snippet");
  return out;
}

export function stamp(root) {
  const failed = [];
  let n = 0;
  for (const rel of htmlFiles(root)) {
    if (untagged.has(rel)) continue;
    const p = join(root, rel);
    const next = stampHtml(readFileSync(p, "utf8"));
    if (next === null) failed.push(`${rel}: no <head> to put the tag after`);
    else { writeFileSync(p, next); n += 1; }
  }
  return { n, failed };
}

export function check(root) {
  const files = htmlFiles(root);
  const failed = [];
  for (const rel of files) {
    for (const p of problems(rel, readFileSync(join(root, rel), "utf8"))) failed.push(`${rel}: ${p}`);
  }
  const present = new Set(files);
  for (const u of UNTAGGED) if (!present.has(u.path)) failed.push(`${u.path}: listed in UNTAGGED but not served (remove the entry)`);
  return { n: files.length, failed };
}

if (import.meta.url === pathToFileURL(process.argv[1] ?? "").href) {
  const [cmd, root] = process.argv.slice(2);
  if (!["stamp", "check"].includes(cmd) || !root) {
    console.error("usage: google_tag.mjs stamp|check <root>");
    process.exit(2);
  }
  const { n, failed } = cmd === "stamp" ? stamp(root) : check(root);
  for (const f of failed) console.error(`google-tag: ${f}`);
  if (failed.length) process.exit(1);
  console.log(cmd === "stamp"
    ? `google-tag: stamped ${n} page(s); ${UNTAGGED.length} kept untagged`
    : `google-tag: ${n} page(s) checked; ${n - UNTAGGED.length} carry ${SITE_ID} once; ${UNTAGGED.length} untagged as listed`);
}
