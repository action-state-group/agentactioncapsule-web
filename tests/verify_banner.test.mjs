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
async function banner(input, src = script) {
  const els = {};
  const el = (id) => (els[id] ??= { id, value: "", hidden: false, innerHTML: "", disabled: false, handlers: {}, files: [], addEventListener(t, f) { this.handlers[t] = f; } });
  const document = { getElementById: el };
  await new (Object.getPrototypeOf(async () => {}).constructor)("document", src)(document);
  el("vb-text").value = input;
  await el("vb-run").handlers.click();
  const out = el("vb-out").innerHTML;
  const m = out.match(/^<div class="vb-state ([^"]+)"><h3>(.*?)<\/h3><p>(.*?)<\/p>/s);
  assert.ok(m, `no banner in: ${out.slice(0, 200)}`);
  return { cls: m[1], title: m[2], body: m[3], out };
}

const NO_RECEIPT = "No outside witness has vouched for this log: the bundle carries no witness receipt.";
const HAS_RECEIPT = /^<strong>A witness receipt came with this log, but this page could not check it\. A bad receipt would look the same here\. To check it, use <code>capsulectl verify --bundle<\/code> with <code>--witness-directory<\/code>\.<\/strong> /;

test("a bundle with no witness receipt says no outside witness vouched, and the title lists what was not checked", async () => {
  const b = await banner(fx("strict-valid-bundle.json"));
  assert.equal(b.cls, "verified");
  assert.equal(b.title, "Verified: intact, and signed by the keys it carries. Not checked: Witness receipts");
  assert.ok(b.body.startsWith(`<strong>${NO_RECEIPT}</strong> Every check that ran passed, and each record`));
  assert.doesNotMatch(b.body, /Every strict check passed|Rows marked withheld/);
});

test("a bundle carrying a good witness receipt, checked without the witness directory, says it could not be checked", async () => {
  const c = witnessCases.find((x) => x.id === "pos-witness-cll");
  const b = await banner(JSON.stringify(c.bundle));
  assert.equal(b.cls, "verified");
  assert.match(b.body, HAS_RECEIPT);
  assert.match(b.title, /Not checked: Witness receipts/);
  assert.doesNotMatch(b.body, /no witness receipt/);
});

test("the bad-signature -19 receipt looks like a good one on this page, and the banner says so", async () => {
  const c = witnessCases.find((x) => x.id === "neg-witness-cll-alg-19-bad-signature");
  const b = await banner(JSON.stringify(c.bundle));
  assert.equal(b.cls, "verified");
  assert.match(b.body, HAS_RECEIPT);
  assert.doesNotMatch(b.body, /Every strict check passed/);
});

test("an incomplete bundle says which rows are not shown to hold, and keeps its Incomplete title", async () => {
  const b = await banner(fx("strict-incomplete-unsigned-record.json"));
  assert.equal(b.cls, "incomplete");
  assert.equal(b.title, "Incomplete");
  assert.match(b.body, /^<strong>No outside witness has vouched[^<]*Not shown to hold: Producer signatures\.<\/strong> /);
});

test("a failed bundle with a withheld row names it in the banner", async () => {
  const bundle = JSON.parse(fx("strict-valid-bundle.json"));
  bundle.records[0].signature = "00";
  const b = await banner(JSON.stringify(bundle));
  assert.equal(b.cls, "failed");
  assert.equal(b.title, "Failed");
  assert.ok(b.body.startsWith("At least one check failed"), "the failure comes first");
  assert.ok(b.body.endsWith(`<strong>${NO_RECEIPT}</strong>`));
});

test("without a witness directory the page does not look inside a receipt: only a missing, empty or non-base64 one fails", async () => {
  const c = witnessCases.find((x) => x.id === "pos-witness-cll");
  const withReceipt = async (v) => {
    const bundle = JSON.parse(JSON.stringify(c.bundle));
    if (v === undefined) delete bundle.checkpoint.witnesses[0].receipt_b64;
    else bundle.checkpoint.witnesses[0].receipt_b64 = v;
    return banner(JSON.stringify(bundle));
  };
  for (const v of [undefined, "", "!!!notbase64"]) assert.equal((await withReceipt(v)).cls, "failed", `receipt ${JSON.stringify(v)} fails`);
  // base64 of "hello" is not a receipt at all, yet it reads as unverifiable, like a bad signature does.
  assert.equal((await withReceipt("aGVsbG8=")).cls, "verified");
  const bad = await banner(JSON.stringify(witnessCases.find((x) => x.id === "neg-witness-cll-alg-19-bad-signature").bundle));
  assert.equal(bad.cls, "verified");
});

test("the results table says not checked for a withheld row, and the page prose does not say withheld", async () => {
  const b = await banner(fx("strict-valid-bundle.json"));
  assert.match(b.out, /<td class="withheld">not checked<\/td>/);
  assert.doesNotMatch(b.out, />withheld</);
  // Page prose outside the script and styles: the explanatory paragraphs no longer say withheld.
  const prose = html.replace(/<(script|style)[\s\S]*?<\/\1>/g, "");
  assert.doesNotMatch(prose, /withheld/i);
});

test("a bundle with no withheld row keeps the plain banner", async () => {
  // Same page script with a stub verifier that reports every row as passed.
  const stubbed = script.replace(
    /const \[v, c\] = await Promise\.all\(\[import\(([^)]*)\), import\(([^)]*)\)\]\);\n\s*lib = \{[^\n]*\n/,
    (_, a, bImp) => `const c = await import(${bImp});
    const v = { decodeFragment: () => ({}), verifyBundle: async () => ({ strict: { kindOk: true, verdict: "VALID", claims: [{ name: "signatures", status: "pass", findings: [] }], witnesses: null, parentWitness: null, records: [] } }) };
    lib = { check: (t) => c.checkBundleText(t, v) };\n`,
  );
  assert.notEqual(stubbed, script, "stub patch applied");
  const b = await banner("{}", stubbed);
  assert.equal(b.cls, "verified");
  assert.equal(b.title, "Verified: intact, and signed by the keys it carries");
  assert.doesNotMatch(b.body, /Withheld, not checked/);
});
