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
async function banner(input, src = script, key = "") {
  const els = {};
  const el = (id) => (els[id] ??= { id, value: "", hidden: false, innerHTML: "", disabled: false, handlers: {}, files: [], addEventListener(t, f) { this.handlers[t] = f; } });
  const document = { getElementById: el };
  await new (Object.getPrototypeOf(async () => {}).constructor)("document", src)(document);
  el("vb-text").value = input;
  el("vb-key").value = key;
  await el("vb-run").handlers.click();
  const out = el("vb-out").innerHTML;
  const m = out.match(/^<div class="vb-state ([^"]+)"><h3>(.*?)<\/h3><p>(.*?)<\/p>/s);
  assert.ok(m, `no banner in: ${out.slice(0, 200)}`);
  return { cls: m[1], title: m[2], body: m[3], out };
}

const NO_RECEIPT = "No outside witness has vouched for this log: the bundle carries no witness receipt.";
const EARLIER = "The log’s checkpoint is in an earlier form. Its signature checks, but coverage and place in the log are not independently verified.";
const HAS_RECEIPT = /^<strong>A witness receipt came with this log, but this page could not check it\. A bad receipt would look the same here\. To check it, use <code>capsulectl verify --bundle<\/code> with <code>--witness-directory<\/code>\.<\/strong> /;

test("a bundle with no witness receipt says no outside witness vouched, and the title lists what was not checked", async () => {
  const b = await banner(fx("strict-valid-current-form.json"));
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

test("an incomplete bundle says which rows are not shown to hold, and says Incomplete in the title", async () => {
  const b = await banner(fx("strict-incomplete-unsigned-record.json"));
  assert.equal(b.cls, "incomplete");
  assert.equal(b.title, "Incomplete: nothing failed, but part of it could not be checked");
  assert.match(b.body, /^<strong>The log’s checkpoint is in an earlier form\.[^<]*No outside witness has vouched[^<]*Passed: Record identity, Graph closure\. Not shown to hold: Producer signatures\.<\/strong> /);
});

test("a failed bundle with a withheld row names it in the banner", async () => {
  const bundle = JSON.parse(fx("strict-valid-bundle.json"));
  bundle.records[0].signature = "00";
  const b = await banner(JSON.stringify(bundle));
  assert.equal(b.cls, "failed");
  assert.equal(b.title, "Failed");
  assert.ok(b.body.startsWith("At least one check failed"), "the failure comes first");
  assert.ok(b.body.endsWith(`<strong>${EARLIER} ${NO_RECEIPT}</strong>`));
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

// The next four use a record that the published capsule-evidence 0.26.0 made with its defaults (an
// ML-DSA key, `capsule-evidence bundle --record`): what a newcomer brings to this page (AAC issue 1207).
const GIVEN = "Pass, under the public key you gave. That shows who signed only if you know whose key it is.";
const CARRIED = "Pass, under a key this file brings with it. That shows nothing was changed since it was signed, not who signed it.";
const row = (out, label) => out.match(new RegExp(`<tr><td>${label}</td>(.*?)</tr>`, "s"))[1];
const producer = fx("mldsa-producer.pub.pem"), other = fx("mldsa-other.pub.pem");

test("a default record with its producer's key reads as the command line does: only the selection and the witness are open", async () => {
  const b = await banner(fx("mldsa-carried-key.json"), script, producer);
  assert.equal(b.title, "Incomplete: nothing failed, but part of it could not be checked");
  assert.match(b.body, /Passed: Record identity, Producer signatures, Graph closure\. Not shown to hold: Interval coverage\.<\/strong>/);
  assert.ok(row(b.out, "Producer signatures").includes(GIVEN));
  assert.match(row(b.out, "Signed checkpoint"), /^<td class="withheld">earlier form.*earlier form of draft -01/s);
});

test("without the key, the row says whose public key is missing, and never that the browser cannot check", async () => {
  const carried = await banner(fx("mldsa-carried-key.json"));
  assert.ok(row(carried.out, "Producer signatures").includes(CARRIED));
  assert.match(row(carried.out, "Signed checkpoint"), /not given the producer’s public key \(key id 7e913d61[0-9a-f]{56}\)\. Add the producer’s public key file \(the one ending in \.pub\.pem\)/);
  const none = await banner(fx("mldsa-no-key.json"));
  assert.match(row(none.out, "Producer signatures"), /^<td class="withheld">not checked.*not given the producer’s public key \(key id 7e913d61/s);
  assert.ok(row((await banner(fx("mldsa-no-key.json"), script, producer)).out, "Producer signatures").includes(GIVEN));
});

test("another producer's key is named in the title, and does not take the result away from an Ed25519 checkpoint", async () => {
  for (const f of ["mldsa-carried-key.json", "mldsa-no-key.json", "ed25519-checkpoint.json"]) {
    const b = await banner(fx(f), script, other);
    assert.equal(b.title, "Not signed under the public key you gave", f);
    assert.ok(!b.out.includes(GIVEN), f);
  }
  assert.match(row((await banner(fx("ed25519-checkpoint.json"), script, other)).out, "Signed checkpoint"), /^<td class="withheld">earlier form/);
  assert.equal((await banner(fx("strict-valid-bundle.json"), script, other)).title, "Not signed under the public key you gave");
});

test("a changed record fails, whichever key is given", async () => {
  const changed = fx("mldsa-carried-key.json").replace('"developer":"agent-refund-desk-01"', '"developer":"agent-refund-desk-99"');
  assert.notEqual(changed, fx("mldsa-carried-key.json"));
  for (const k of ["", producer, other]) assert.equal((await banner(changed, script, k)).title, "Failed");
});

test("when only some records are signed under the given key, the title and both rows say so", async () => {
  const stubbed = script.replace(/const \[v, c\] = await[^\n]*\n\s*lib = \{[^\n]*\n/, () => `lib = { check: async () => ({ state: "verified", keys: { given: true, byGiven: 1, byCarried: 2, missing: [], checkpointMissing: null }, claims: [{ name: "signatures", status: "pass", findings: [] }], beside: [], records: [] }) };\n`);
  assert.notEqual(stubbed, script, "stub patch applied");
  const b = await banner("{}", stubbed);
  assert.equal(b.title, "Verified: intact and signed; only some records are under the public key you gave");
  assert.match(b.body, /holds under the public key you gave or a key this file brings with it/);
  assert.ok(b.out.includes(`1 of 3 records: ${GIVEN}`) && b.out.includes(`2 of 3 records: ${CARRIED}`));
});

// What the newcomer starter kit exports: one whole stretch of a log, under a checkpoint in the form
// of draft -01, which capsule-evidence 0.26.0 writes. The command says VALID.
test("a whole stretch under an earlier-form checkpoint is Valid, never Verified, and its three rows carry the label", async () => {
  const b = await banner(fx("kit-original.json"), script, fx("kit-producer.pub.pem"));
  assert.equal(b.title, "Valid: intact, and signed under the public key you gave. Not independently verified: Interval coverage, Per-record membership. Not checked: Witness receipts");
  assert.equal(b.cls, "incomplete");
  assert.ok(b.body.startsWith(`<strong>${EARLIER} `), b.body);
  for (const label of ["Signed checkpoint", "Interval coverage", "Per-record membership"]) {
    assert.match(row(b.out, label), /^<td class="withheld">earlier form<\/td><td>.*<code>checkpoint_earlier_form<\/code>/s, label);
  }
  for (const label of ["Interval coverage", "Per-record membership"]) assert.match(row(b.out, label), /so it is not independently verified\./, label);
  assert.doesNotMatch(b.out, /[Vv]erified: intact/);
  const changed = fx("kit-original.json").replace('"developer":"agent-shop-chat-01"', '"developer":"agent-shop-chat-02"');
  assert.notEqual(changed, fx("kit-original.json"));
  assert.equal((await banner(changed, script, fx("kit-producer.pub.pem"))).title, "Failed");
});
