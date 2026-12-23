// Run: node --test tests/*.test.mjs
// Each finding code in the results table has one plain sentence under it (issue #117). The page's own
// gloss() is read from the generated page, so the test cannot drift from what a reader is shown.
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const html = readFileSync(new URL("../docs/verify-a-capsule.html", import.meta.url), "utf8");
const script = html.match(/<script type="module" id="bundle-verify">([\s\S]*?)<\/script>/)[1];
const block = script.slice(script.indexOf("const UNCHECKABLE"), script.indexOf("\nfunction show("));
const { GLOSS, gloss } = new Function(`${block}; return { GLOSS, gloss };`)();

test("every listed code has a sentence, with and without an id", () => {
  for (const code of Object.keys(GLOSS)) {
    const s = gloss(`${code}:abc`);
    assert.ok(s.endsWith("."), `${code}: ${s}`);
    assert.ok(!s.includes("…"), `${code}: ${s}`);
  }
});

test("the id is put in as given, including one that looks like a replacement pattern", () => {
  assert.equal(gloss("record_duplicate:$&x"), "Record $&x appears twice.");
  assert.equal(gloss("witness_unverified:https://w.example"), GLOSS.witness_unverified);
});

test("a code with no sentence, an inherited name and a missing id stay bare", () => {
  assert.equal(gloss("something_new"), "");
  assert.equal(gloss("constructor"), "");
  assert.equal(gloss("record_duplicate"), "");
});

test("the two cases that read differently", () => {
  assert.equal(gloss("record_identity_invalid:3"), "A record in this file has no valid id.");
  assert.equal(gloss("checkpoint_authentication_invalid", true), "The file’s checkpoint or its signature is malformed.");
  assert.equal(gloss("non_record_leaf_seq_invalid:2"), "A log entry that is not a record is malformed or has a wrong position.");
});

test("the sentence is escaped where it is put in the table", () => {
  assert.match(script, /'<span class="vb-gloss">' \+ esc\(words\) \+ "<\/span>"/);
});
