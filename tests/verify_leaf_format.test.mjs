// Run: node --test tests/*.test.mjs
// One Bundle per log entry hash: the range cases pos-leaf-mmr-profile-01-range and
// pos-leaf-cll-02-named from vectors/bundle/certificate-mode in agent-action-capsule (ts/v0.24.0).
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import * as lib from "../docs/vendor/aac-bundle-verifier.js";
import { checkBundleText } from "../docs/vendor/bundle-check.js";

for (const name of ["leaf-mmr-profile-01-bundle", "leaf-cll-02-bundle"]) {
  const text = readFileSync(new URL(`./fixtures/${name}.json`, import.meta.url), "utf8");
  const membership = (r) => r.claims.find((c) => c.name === "per_record_membership").status;

  test(`${name}: verified`, async () => {
    const r = await checkBundleText(text, lib);
    assert.equal(r.state, "verified");
    assert.equal(membership(r), "pass");
  });

  test(`${name}: an altered copy fails`, async () => {
    const bundle = JSON.parse(text);
    bundle.records[0].operator += "-altered";
    const r = await checkBundleText(JSON.stringify(bundle), lib);
    assert.equal(r.state, "failed");
    assert.equal(membership(r), "fail");
  });
}

const load = (name) => JSON.parse(readFileSync(new URL(`./fixtures/${name}.json`, import.meta.url), "utf8"));
const named = load("leaf-mmr-profile-01-bundle");
const older = load("leaf-cll-02-bundle");
const run = (bundle) => checkBundleText(JSON.stringify(bundle), lib);
const findings = (r) => r.claims.flatMap((c) => c.findings);
const withLeaf = (bundle, leaf) => {
  const copy = structuredClone(bundle);
  if (leaf === undefined) delete copy.completeness_certificate.leaf;
  else copy.completeness_certificate.leaf = leaf;
  return copy;
};

test("an unknown entry format fails with leaf_format_invalid", async () => {
  const r = await run(withLeaf(named, "something-else"));
  assert.equal(r.state, "failed");
  assert.ok(findings(r).some((f) => f.startsWith("leaf_format_invalid")), findings(r).join());
});

test("the wrong known format fails", async () => {
  assert.equal((await run(withLeaf(named, "cll-02"))).state, "failed");
  assert.equal((await run(withLeaf(older, "mmr-profile-01"))).state, "failed");
});

test("no named format means the older one", async () => {
  assert.equal((await run(withLeaf(older, undefined))).state, "verified");
});

test("a byte-order mark is refused, pasted or uploaded", async () => {
  const r = await checkBundleText("\ufeff" + JSON.stringify(older), lib);
  assert.equal(r.state, "not-a-bundle");
  assert.equal(r.detail, "byte-order-mark");
  assert.equal((await checkBundleText("{", lib)).detail, "not-json");
  const page = readFileSync(new URL("../docs/verify-a-capsule.html", import.meta.url), "utf8");
  assert.match(page, /new TextDecoder\("utf-8", \{ ignoreBOM: true \}\)\.decode\(await f\.arrayBuffer\(\)\)/);
});
