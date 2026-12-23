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

// Run the page on a bundle and return the rendered results.
async function render(input) {
  const src = script.replace(/import\("\.\/vendor\/([\w-]+\.js)"\)/g, (_, f) => `import(${JSON.stringify(new URL(`../docs/vendor/${f}`, import.meta.url).href)})`);
  const els = {};
  const el = (id) => (els[id] ??= { value: "", hidden: false, innerHTML: "", disabled: false, handlers: {}, files: [], addEventListener(t, f) { this.handlers[t] = f; } });
  await new (Object.getPrototypeOf(async () => {}).constructor)("document", src)({ getElementById: el });
  el("vb-text").value = input;
  await el("vb-run").handlers.click();
  return el("vb-out").innerHTML;
}
const valid = () => JSON.parse(readFileSync(new URL("./fixtures/strict-valid-bundle.json", import.meta.url), "utf8"));
const EMPTY = "The file’s checkpoint or its signature is malformed.";

test("records emptied with the root kept is not called an empty history", async () => {
  const b = valid();
  b.records = [];
  b.checkpoint.cose = "AAAA";
  const out = await render(JSON.stringify(b));
  assert.match(out, /root_not_supplied_with_matching_identity/);
  assert.ok(!out.includes(EMPTY), out);
});

test("an id of 64 digits is a record's id, and an empty one is not", () => {
  const id = "1".repeat(64);
  assert.equal(gloss(`record_identity_invalid:${id}`), `Record ${id} does not match its own id, or its id is not valid.`);
  assert.equal(gloss("record_identity_invalid:"), "A record in this file has no valid id.");
});
