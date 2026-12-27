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
