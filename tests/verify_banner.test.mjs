// Run: node --test tests/*.test.mjs
// The banner on docs/verify-a-capsule.html must name every withheld row (issue #111). This runs the
// generated page's own module script against a stub DOM, clicks Run on real fixtures and asserts
// the banner (the h3 and the first paragraph, which come before the results table that repeats the
// row names), so a banner that omits the rows cannot pass on the table's text.
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const html = readFileSync(new URL("../docs/verify-a-capsule.html", import.meta.url), "utf8");
const script = html.match(/<script type="module" id="bundle-verify">([\s\S]*?)<\/script>/)[1]
  .replace(/import\("\.\/vendor\/([\w-]+\.js)"\)/g, (_, f) => `import(${JSON.stringify(new URL(`../docs/vendor/${f}`, import.meta.url).href)})`);
const fx = (n) => readFileSync(new URL(`./fixtures/${n}`, import.meta.url), "utf8");
const witnessCases = JSON.parse(fx("strict-witness-cases.json")).cases;

// Run the page script with `input` in the textarea; returns the banner { title, body, cls }.
async function banner(input) {
  const els = {};
  const el = (id) => (els[id] ??= { id, value: "", hidden: false, innerHTML: "", disabled: false, handlers: {}, files: [], addEventListener(t, f) { this.handlers[t] = f; } });
  const document = { getElementById: el };
  await new (Object.getPrototypeOf(async () => {}).constructor)("document", script)(document);
  el("vb-text").value = input;
  await el("vb-run").handlers.click();
  const out = el("vb-out").innerHTML;
  const m = out.match(/^<div class="vb-state ([^"]+)"><h3>(.*?)<\/h3><p>(.*?)<\/p>/s);
  assert.ok(m, `no banner in: ${out.slice(0, 200)}`);
  return { cls: m[1], title: m[2], body: m[3], out };
}

test("a good receipt bundle without the witness directory names the withheld witness row", async () => {
  const b = await banner(fx("strict-valid-bundle.json"));
  assert.equal(b.cls, "verified");
  assert.match(b.title, /withheld/i);
  assert.match(b.body, /^<strong>Withheld, not checked: [^<]*Witness receipts \(this bundle has none, and this page cannot check them without a witness directory\)/);
  assert.doesNotMatch(b.body, /Every strict check passed/);
});

test("a bundle carrying a good witness receipt, checked without the witness directory, names Witness receipts as withheld", async () => {
  const c = witnessCases.find((x) => x.id === "pos-witness-cll");
  const b = await banner(JSON.stringify(c.bundle));
  assert.equal(b.cls, "verified");
  assert.match(b.body, /^<strong>Withheld, not checked: Witness receipts\./);
  assert.doesNotMatch(b.body, /this bundle has none/);
});

test("the bad-signature -19 receipt bundle shows withheld in the banner, not a plain green pass", async () => {
  const c = witnessCases.find((x) => x.id === "neg-witness-cll-alg-19-bad-signature");
  const b = await banner(JSON.stringify(c.bundle));
  assert.match(b.title + b.body, /withheld/i);
  assert.doesNotMatch(b.body, /Every strict check passed/);
  assert.match(b.body, /Witness receipts/);
});

test("an incomplete bundle names all its withheld rows in the banner", async () => {
  const b = await banner(fx("strict-incomplete-unsigned-record.json"));
  assert.equal(b.cls, "incomplete");
  assert.match(b.body, /^<strong>Withheld, not checked: [^<]*Producer signatures[^<]*Witness receipts/);
});

test("a failed bundle with a withheld row names it in the banner", async () => {
  const bundle = JSON.parse(fx("strict-valid-bundle.json"));
  bundle.records[0].signature = "00";
  const b = await banner(JSON.stringify(bundle));
  assert.equal(b.cls, "failed");
  assert.match(b.body, /^<strong>Withheld, not checked: [^<]*Witness receipts/);
});

test("a bundle with no withheld row keeps the plain banner", async () => {
  // Same bundle with a stub verifier that reports every row as passed.
  const stubbed = script.replace(
    /const \[v, c\] = await Promise\.all\(\[import\(([^)]*)\), import\(([^)]*)\)\]\);\n\s*lib = \{[^\n]*\n/,
    (_, a, bImp) => `const c = await import(${bImp});
    const v = { decodeFragment: () => ({}), verifyBundle: async () => ({ strict: { kindOk: true, verdict: "VALID", claims: [{ name: "signatures", status: "pass", findings: [] }], witnesses: null, parentWitness: null, records: [] } }) };
    lib = { check: (t) => c.checkBundleText(t, v) };\n`,
  );
  assert.notEqual(stubbed, script, "stub patch applied");
  const els = {};
  const el = (id) => (els[id] ??= { value: "", hidden: false, innerHTML: "", handlers: {}, addEventListener(t, f) { this.handlers[t] = f; } });
  await new (Object.getPrototypeOf(async () => {}).constructor)("document", stubbed)({ getElementById: el });
  el("vb-text").value = "{}";
  await el("vb-run").handlers.click();
  const out = el("vb-out").innerHTML;
  assert.match(out, /<h3>Verified: intact, and signed by the keys it carries<\/h3>/);
  assert.doesNotMatch(out, /Withheld, not checked/);
});
