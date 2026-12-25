// Run: node --test tests/*.test.mjs
// tools/google_tag.mjs: stamp a small served tree, check it passes, then break one page at a time
// (tag removed, tag doubled, another container ID, loader without its snippet, an untagged page
// tagged, a stale UNTAGGED entry) and check each fails on that page.
import test from "node:test";
import assert from "node:assert/strict";
import { mkdtempSync, mkdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import * as googleTag from "../tools/google_tag.mjs";
import { SITE_ID, TAG, UNTAGGED, check, stamp } from "../tools/google_tag.mjs";

// A made-up container ID: the repository names no other property's real one.
const OTHER = "GTM-TEST0000";
const wrongId = (rel) => `${rel}: container ID ${OTHER} is not this site's (${SITE_ID})`;

const PAGE = '<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><title>t</title></head><body>x</body></html>';

function tree() {
  const root = mkdtempSync(join(tmpdir(), "gtag-"));
  for (const rel of ["index.html", "404.html", "docs/index.html", ...UNTAGGED.map((u) => u.path)]) {
    mkdirSync(join(root, rel, ".."), { recursive: true });
    writeFileSync(join(root, rel), PAGE);
  }
  writeFileSync(join(root, "docs/page.md"), "# not HTML\n");
  return root;
}

function stamped() {
  const root = tree();
  const r = stamp(root);
  assert.deepEqual(r.failed, []);
  return root;
}

const edit = (root, rel, f) => writeFileSync(join(root, rel), f(readFileSync(join(root, rel), "utf8")));

test("a stamped tree passes; the tag is right after <head>, once", () => {
  const root = stamped();
  assert.deepEqual(check(root).failed, []);
  const html = readFileSync(join(root, "docs/index.html"), "utf8");
  assert.ok(html.startsWith(`<!DOCTYPE html><html lang="en"><head>\n${TAG}<meta`));
  for (const u of UNTAGGED) assert.equal(readFileSync(join(root, u.path), "utf8"), PAGE);
  rmSync(root, { recursive: true });
});

test("a page with the tag removed fails", () => {
  const root = stamped();
  edit(root, "404.html", () => PAGE);
  assert.deepEqual(check(root).failed, ["404.html: no Google tag"]);
  rmSync(root, { recursive: true });
});

test("a page with the tag doubled fails", () => {
  const root = stamped();
  edit(root, "docs/index.html", (h) => h.replace("<head>", `<head>\n${TAG}`));
  assert.deepEqual(check(root).failed, ["docs/index.html: 2 Google tags (want 1)"]);
  rmSync(root, { recursive: true });
});

test("a page with another container ID fails", () => {
  const root = stamped();
  edit(root, "index.html", (h) => h.replace(SITE_ID, OTHER));
  const { failed } = check(root);
  assert.ok(failed.includes(wrongId("index.html")), failed.join("\n"));
  rmSync(root, { recursive: true });
});

test("a page with the other ID beside its own fails", () => {
  const root = stamped();
  edit(root, "index.html", (h) => h.replace("</body>", `<!-- ${OTHER} --></body>`));
  assert.deepEqual(check(root).failed, [wrongId("index.html")]);
  rmSync(root, { recursive: true });
});

test("a page with the loader line but not the inline snippet fails", () => {
  const root = stamped();
  const snippet = TAG.slice(TAG.indexOf("\n") + 1);
  edit(root, "docs/index.html", (h) => h.replace(snippet, ""));
  assert.deepEqual(check(root).failed, ["docs/index.html: the loader line is not followed by the tag's inline snippet"]);
  rmSync(root, { recursive: true });
});

test("the module publishes no other container ID", () => {
  assert.equal("OTHER_IDS" in googleTag, false);
  const src = readFileSync(new URL("../tools/google_tag.mjs", import.meta.url), "utf8");
  assert.deepEqual([...new Set(src.match(/\bGTM-[A-Z0-9]{4,}\b/g))], [SITE_ID]);
});

test("the verifier and the explorer stay untagged", () => {
  const paths = UNTAGGED.map((u) => u.path);
  assert.ok(paths.includes("docs/verify-a-capsule.html"));
  assert.ok(paths.includes("docs/explore.html"));
  const root = stamped();
  for (const rel of ["docs/verify-a-capsule.html", "docs/explore.html"]) {
    assert.equal(readFileSync(join(root, rel), "utf8"), PAGE, rel);
    edit(root, rel, (h) => h.replace("<head>", `<head>\n${TAG}`));
    assert.ok(check(root).failed.includes(`${rel}: listed in UNTAGGED but carries a Google tag`), rel);
  }
  rmSync(root, { recursive: true });
});

test("an UNTAGGED page that carries the tag fails", () => {
  const root = stamped();
  const rel = UNTAGGED[0].path;
  edit(root, rel, (h) => h.replace("<head>", `<head>\n${TAG}`));
  assert.deepEqual(check(root).failed, [`${rel}: listed in UNTAGGED but carries a Google tag`]);
  rmSync(root, { recursive: true });
});

test("an UNTAGGED entry for a page no longer served fails", () => {
  const root = stamped();
  rmSync(join(root, UNTAGGED[0].path));
  assert.deepEqual(check(root).failed, [`${UNTAGGED[0].path}: listed in UNTAGGED but not served (remove the entry)`]);
  rmSync(root, { recursive: true });
});

test("stamp refuses a page with no <head>", () => {
  const root = tree();
  writeFileSync(join(root, "index.html"), "<p>fragment</p>");
  assert.deepEqual(stamp(root).failed, ["index.html: no <head> to put the tag after"]);
  rmSync(root, { recursive: true });
});

test("every UNTAGGED entry gives a reason", () => {
  for (const u of UNTAGGED) assert.ok(u.reason && u.reason.length > 20, u.path);
});
