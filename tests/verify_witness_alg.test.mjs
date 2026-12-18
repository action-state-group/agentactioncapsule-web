// Run: node --test tests/*.test.mjs
// Witness receipts with COSE alg -8 and -19 (Ed25519) through the vendored verifier. Fixtures are the
// strict-corpus cases pos-witness-cll (-8), pos-witness-cll-alg-19 (-19) and
// neg-witness-cll-alg-19-bad-signature from vectors/bundle/strict in agent-action-capsule (ts/v0.23.1),
// run with the options that corpus's own test uses (strict, the corpus witness directory).
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import * as lib from "../docs/vendor/aac-bundle-verifier.js";

const fx = JSON.parse(readFileSync(new URL("./fixtures/strict-witness-cases.json", import.meta.url), "utf8"));
const byId = (id) => fx.cases.find((c) => c.id === id);
const run = (id, withDirectory = true) =>
  lib.verifyBundle(byId(id).bundle, {
    strict: true,
    requireSignature: byId(id).options.require_signature,
    ...(withDirectory ? { witnessDirectory: fx.witness_directory } : {}),
  });

for (const [id, label] of [
  ["pos-witness-cll", "-8"],
  ["pos-witness-cll-alg-19", "-19"],
]) {
  test(`a bundle with a ${label} witness receipt passes the witness check`, async () => {
    const { strict } = await run(id);
    assert.equal(strict.verdict, byId(id).expect.verdict);
    assert.equal(strict.witnesses.status, "pass");
    assert.deepEqual(strict.witnesses.findings, []);
    assert.equal(strict.witnesses.receipts[0].status, "pass");
  });

  test(`a ${label} witness receipt is withheld, not passed, without the witness directory`, async () => {
    const { strict } = await run(id, false);
    assert.equal(strict.verdict, "VALID");
    assert.equal(strict.witnesses.status, "withheld");
    assert.equal(strict.witnesses.receipts[0].status, "withheld");
  });
}

test("a -19 witness receipt with a bad signature fails", async () => {
  const id = "neg-witness-cll-alg-19-bad-signature";
  const { strict } = await run(id);
  assert.equal(strict.verdict, byId(id).expect.verdict);
  assert.equal(strict.witnesses.status, "fail");
  assert.deepEqual(strict.witnesses.findings, byId(id).expect.witnesses.findings);
});
