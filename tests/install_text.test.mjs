// SPDX-License-Identifier: Apache-2.0
// The site's Go module and capsulectl install text names the released module path and tags (#100):
// capsule-evidence/go at go/v0.8.0, capsulectl at capsulectl/v0.1.17 from the capsule-evidence repository.
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const read = (p) => readFileSync(new URL(`../${p}`, import.meta.url), "utf8");
const pages = ["index.html", "docs/verify-a-capsule.html"];

test("no page names the old capsulectl install source or the old Go module", () => {
  for (const p of pages) {
    const t = read(p);
    assert.doesNotMatch(t, /capsule-cli\/cmd\/capsulectl/, p);
    assert.doesNotMatch(t, /capsule-cli\/releases/, p);
    assert.doesNotMatch(t, /capsule-emit\/go/, p);
  }
});

test("home names the Go module and resolves the newest capsulectl release from capsule-evidence at run time", () => {
  const t = read("index.html");
  assert.match(t, /go get github\.com\/action-state-group\/capsule-evidence\/go</);
  assert.match(t, /git ls-remote --tags --refs https:\/\/github\.com\/action-state-group\/capsule-evidence \x27capsulectl\/v\*\x27/);
  assert.match(t, /\[ -n "\$V" \]/);
  assert.match(t, /capsule-evidence\/releases\/download\/capsulectl%2F\$V/);
  assert.doesNotMatch(t, /V=v0\.1\.17/);
});

test("verify page installs capsulectl at @latest and shows the full verify --store output", () => {
  const t = read("docs/verify-a-capsule.html");
  assert.match(t, /go install github\.com\/action-state-group\/capsule-evidence\/capsulectl\/cmd\/capsulectl@latest/);
  assert.match(t, /by provenance mode:/);
  assert.match(t, /ledger: INCOMPLETE: no signed checkpoint/);
});

test("quickstart shows the full verify --store output", () => {
  const t = read("docs-site/content/quickstart.mdx");
  assert.match(t, /by provenance mode:/);
  assert.match(t, /ledger: INCOMPLETE: no signed checkpoint/);
});

test("README does not call the Cloud Run deploy gated", () => {
  assert.doesNotMatch(read("README.md"), /gated|Steven only/);
});
