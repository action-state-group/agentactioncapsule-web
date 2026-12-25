// Run: node --test tests/*.test.mjs
// Notes for the people working on the site must not reach the served pages (u623, u624). An MDX
// comment `{/* ... */}` is not dropped: it lands in the built HTML, the .txt and the page payload. So
// no docs-site content file may hold one, and no source page may hold a note marker.
import test from "node:test";
import assert from "node:assert/strict";
import { readdirSync, readFileSync, statSync } from "node:fs";
import { join, relative } from "node:path";

const ROOT = new URL("..", import.meta.url).pathname;
const MARKER = /\b(?:STEVEN|TODO|FIXME|XXX|INTERNAL|REVIEWER?)\s*:/;

function files(dir, keep) {
  const out = [];
  for (const name of readdirSync(dir)) {
    if (name === "node_modules" || name.startsWith(".")) continue;
    const p = join(dir, name);
    if (statSync(p).isDirectory()) out.push(...files(p, keep));
    else if (keep(name)) out.push(p);
  }
  return out;
}

export function mdxComments(text) {
  return [...text.matchAll(/\{\/\*/g)].length;
}

export function noteMarkers(text) {
  return text.split("\n").filter((line) => MARKER.test(line)).length;
}

const content = files(join(ROOT, "docs-site/content"), (n) => /\.(mdx?|jsx?)$/.test(n));
const pages = files(join(ROOT, "site-src"), (n) => n.endsWith(".html")).concat(
  readdirSync(ROOT).filter((n) => n.endsWith(".html")).map((n) => join(ROOT, n)),
);

test("no MDX comment in any docs-site content file", () => {
  assert.ok(content.length > 0, "found no docs-site content to scan");
  const bad = content.filter((p) => mdxComments(readFileSync(p, "utf8")) > 0).map((p) => relative(ROOT, p));
  assert.deepEqual(bad, [], "an MDX comment is served with the page: put the note on the PR instead");
});

test("no note marker in docs-site content or a source page", () => {
  const bad = content.concat(pages).filter((p) => noteMarkers(readFileSync(p, "utf8")) > 0).map((p) => relative(ROOT, p));
  assert.deepEqual(bad, [], "a note for the team is served with the page: put it on the PR instead");
});

test("the checks catch what they are for", () => {
  assert.equal(mdxComments("# Privacy\n\n{/* STEVEN: a note */}\n\ntext"), 1);
  assert.equal(mdxComments("# Privacy\n\nplain text with a {brace} and /* not mdx */"), 0);
  assert.equal(noteMarkers("<!-- STEVEN: decide this -->"), 1);
  assert.equal(noteMarkers("TODO: later"), 1);
  assert.equal(noteMarkers("Reviewers check the record."), 0);
  assert.equal(noteMarkers("To do this, run the block."), 0);
});
