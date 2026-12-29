// Run: node --test tests/*.test.mjs
// The witness directory input on docs/verify-a-capsule.html (issue #141): the generated page's own
// script against a stub DOM, choosing a directory file and clicking Verify.
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const html = readFileSync(new URL("../docs/verify-a-capsule.html", import.meta.url), "utf8");
const script = html.match(/<script type="module" id="bundle-verify">([\s\S]*?)<\/script>/)[1]
  .replace(/import\("\.\/vendor\/([\w-]+\.js)"\)/g, (_, f) => `import(${JSON.stringify(new URL(`../docs/vendor/${f}`, import.meta.url).href)})`);
const fx = JSON.parse(readFileSync(new URL("./fixtures/strict-witness-cases.json", import.meta.url), "utf8"));
const bundle = (id) => JSON.stringify(fx.cases.find((c) => c.id === id).bundle);
const DIRECTORY = JSON.stringify(fx.witness_directory);
const OTHER = JSON.stringify({ directory_version: "1", witnesses: [fx.witness_directory.witnesses[1]] });

async function run(input, directory) {
  const els = {};
  const el = (id) => (els[id] ??= { id, value: "", hidden: false, textContent: "", innerHTML: "", disabled: false, handlers: {}, files: [], addEventListener(t, f) { this.handlers[t] = f; } });
  await new (Object.getPrototypeOf(async () => {}).constructor)("document", script)({ getElementById: el });
  el("vb-text").value = input;
  if (directory !== undefined) {
    el("vb-dir-file").files = [new Blob([directory])];
    await el("vb-dir-file").handlers.change();
  }
  await el("vb-run").handlers.click();
  return { out: el("vb-out").innerHTML, note: el("vb-dir-note").textContent, el };
}
const row = (out) => out.match(/<tr><td>Witness receipts<\/td><td class="(\w+)">([^<]*)</).slice(1);
const banner = (out) => out.match(/^<div class="vb-state [^"]+"><h3>.*?<\/h3><p>(.*?)<\/p>/s)[1];

test("a receipt under a key in the chosen directory passes", async () => {
  const { out, note } = await run(bundle("pos-witness-cll"), DIRECTORY);
  assert.deepEqual(row(out), ["pass", "pass"]);
  assert.doesNotMatch(banner(out), /witness receipt came/);
  assert.equal(note, "");
});

test("a bad receipt under a listed key fails", async () => {
  const { out } = await run(bundle("neg-witness-cll-alg-19-bad-signature"), DIRECTORY);
  assert.deepEqual(row(out), ["fail", "fail"]);
  assert.match(out, /^<div class="vb-state failed">/);
});

test("a witness the directory does not name stays not checked and is named", async () => {
  const { out } = await run(bundle("pos-witness-cll"), OTHER);
  assert.deepEqual(row(out), ["withheld", "not checked"]);
  assert.match(banner(out), /the directory you gave has no key for that witness\. A bad receipt would look the same here\./);
  assert.match(out, /witness_unverified:https:\/\/cll-witness\.example/);
});

test("with no directory, the receipt is not checked and the page says why", async () => {
  const { out } = await run(bundle("pos-witness-cll"));
  assert.deepEqual(row(out), ["withheld", "not checked"]);
  assert.match(banner(out), /was not checked, because no witness directory was given\./);
});

for (const text of ["not json", "{}", "null", '{"witnesses":[1]}', '{"witnesses":[{"key_ids":"x"}]}']) {
  test(`a file that is not a directory is refused: ${text}`, async () => {
    const { out, note, el } = await run(bundle("pos-witness-cll"), text);
    assert.equal(note, "That file is not a witness directory this page can read. No receipt was checked.");
    assert.equal(el("vb-dir-note").hidden, false);
    assert.match(banner(out), /no witness directory was given/);
  });
}

test("Clear drops the chosen directory", async () => {
  const r = await run(bundle("pos-witness-cll"), DIRECTORY);
  r.el("vb-clear").handlers.click();
  r.el("vb-text").value = bundle("pos-witness-cll");
  await r.el("vb-run").handlers.click();
  assert.deepEqual(row(r.el("vb-out").innerHTML), ["withheld", "not checked"]);
});

test("a bare array of rows is read, as capsulectl reads it", async () => {
  const { out } = await run(bundle("pos-witness-cll"), JSON.stringify(fx.witness_directory.witnesses));
  assert.deepEqual(row(out), ["pass", "pass"]);
});

test("a row with a null binding is not read as a cll row, as capsulectl reads it", async () => {
  const rows = fx.witness_directory.witnesses.map((r) => ({ ...r, binding: null }));
  const { out } = await run(bundle("pos-witness-cll"), JSON.stringify({ witnesses: rows }));
  assert.deepEqual(row(out), ["withheld", "not checked"]);
});

const fixture = (n) => readFileSync(new URL(`./fixtures/${n}`, import.meta.url), "utf8");

test("a receipt over an earlier-form checkpoint is labelled earlier form, not a plain pass", async () => {
  const { out } = await run(fixture("witnessed-earlier-form.json"), fixture("witnessed-earlier-form-directory.json"));
  assert.deepEqual(row(out), ["withheld", "earlier form"]);
  assert.match(out, /https:\/\/local\.example: ok</);
});

test("the row names each witness as the bundle states it", async () => {
  const passed = await run(bundle("pos-witness-cll"), DIRECTORY);
  assert.match(passed.out, /https:\/\/cll-witness\.example: ok</);
  const unknown = await run(bundle("pos-witness-cll"), OTHER);
  assert.match(unknown.out, /https:\/\/cll-witness\.example: not checked</);
});

test("the directory is read for this visit only and the page still allows no network", () => {
  assert.doesNotMatch(script, /localStorage|sessionStorage|indexedDB|document\.cookie|\bcaches\b|fetch\(|XMLHttpRequest|sendBeacon|WebSocket/);
  assert.match(html, /connect-src 'none'/);
});

test("a null key list is unusable, not absent, as capsulectl reads it", async () => {
  const rows = fx.witness_directory.witnesses.map((r) => ({ ...r, public_keys: null }));
  const { out } = await run(bundle("pos-witness-cll"), JSON.stringify({ witnesses: rows }));
  assert.deepEqual(row(out), ["withheld", "not checked"]);
  assert.doesNotMatch(banner(out), /has no key for that witness/);
});

test("a receipt not checked for another reason is not blamed on the directory", async () => {
  const b = JSON.parse(bundle("pos-witness-cll"));
  b.checkpoint.witnesses[0].is_stub = true;
  const { out } = await run(JSON.stringify(b), DIRECTORY);
  assert.deepEqual(row(out), ["withheld", "not checked"]);
  assert.doesNotMatch(banner(out), /has no key for that witness/);
  assert.match(banner(out), /was not checked\. A bad receipt would look the same here\./);
});

for (const [name, bytes] of [
  ["a byte-order mark", "\uFEFF" + DIRECTORY],
  ["invalid UTF-8 in a row's name", Buffer.from(JSON.stringify({ witnesses: [{ ...fx.witness_directory.witnesses[0], name: "\u00ff" }] }), "latin1")],
  ["an unpaired surrogate in an overwritten member", '{"witnesses":[{"name":"\\ud800","name":"a"}]}'],
  ["an unpaired surrogate", '{"witnesses":[{"name":"\\ud800"}]}'],
  ["more than 12 MiB", DIRECTORY + " ".repeat(12 * 1024 * 1024)],
]) {
  test(`a directory with ${name} is refused, as capsulectl refuses it`, async () => {
    const { note } = await run(bundle("pos-witness-cll"), bytes);
    assert.match(note, /^That file is not a witness directory/);
  });
}

test("a directory under 12 MiB is read", async () => {
  const { out } = await run(bundle("pos-witness-cll"), DIRECTORY + " ".repeat(2 * 1024 * 1024));
  assert.deepEqual(row(out), ["pass", "pass"]);
});

test("a paired surrogate and an escaped backslash are read", async () => {
  const named = DIRECTORY.replace('"CLL witness"', '"\\ud83d\\ude00 \\\\ud800"');
  assert.notEqual(named, DIRECTORY);
  const { out } = await run(bundle("pos-witness-cll"), named);
  assert.deepEqual(row(out), ["pass", "pass"]);
});
