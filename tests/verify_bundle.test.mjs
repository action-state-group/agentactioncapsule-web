// Run: node --test tests/*.test.mjs
// Fixtures are cases from vectors/bundle/strict in agent-action-capsule (ts/v0.14.0 era; the witness cases are from ts/v0.23.1).
import test from "node:test";
import assert from "node:assert/strict";
import { createHash, generateKeyPairSync } from "node:crypto";
import { readFileSync } from "node:fs";
import * as lib from "../docs/vendor/aac-bundle-verifier.js";
import { checkBundleText, readPublicKey } from "../docs/vendor/bundle-check.js";

const read = (p) => readFileSync(new URL(p, import.meta.url), "utf8");
const valid = read("./fixtures/strict-valid-current-form.json");
// The same kind of bundle under a checkpoint in the form of draft -01; it carries a number.
const earlier = read("./fixtures/strict-valid-bundle.json");
const check = (text) => checkBundleText(text, lib);

async function withoutCrypto(replacement, fn) {
  const saved = Object.getOwnPropertyDescriptor(globalThis, "crypto");
  Object.defineProperty(globalThis, "crypto", { value: replacement, configurable: true, writable: true });
  try {
    return await fn();
  } finally {
    Object.defineProperty(globalThis, "crypto", saved);
  }
}

test("a strict-valid bundle is verified, signatures claim passing", async () => {
  const r = await check(valid);
  assert.equal(r.state, "verified");
  assert.equal(r.claims.find((c) => c.name === "signatures").status, "pass");
  assert.ok(r.records.length > 0 && r.records.every((x) => x.signature === "authored" && x.identityOk));
  assert.equal((await check(earlier)).state, "earlier-form");
});

test("a one-byte change to any record signature fails", async () => {
  const bundle = JSON.parse(valid);
  for (let i = 0; i < bundle.records.length; i++) {
    const copy = JSON.parse(valid);
    const sig = copy.records[i].signature;
    const at = sig.length - 2;
    copy.records[i].signature = sig.slice(0, at) + (sig[at] === "0" ? "1" : "0") + sig.slice(at + 1);
    const r = await check(JSON.stringify(copy));
    assert.equal(r.state, "failed", `record ${i}`);
    assert.equal(r.records[i].signature, "invalid", `record ${i}`);
  }
});

test("an unsigned record is incomplete, not verified", async () => {
  const r = await check(read("./fixtures/strict-incomplete-unsigned-record.json"));
  assert.equal(r.state, "incomplete");
});

test("with crypto.subtle removed the valid bundle is cannot-check, not failed", async () => {
  const r = await withoutCrypto({}, () => check(valid));
  assert.deepEqual(r, { state: "cannot-check", detail: "ed25519" });
});

test("with no crypto object at all the valid bundle is cannot-check", async () => {
  const r = await withoutCrypto(undefined, () => check(valid));
  assert.equal(r.state, "cannot-check");
});

test("a subtle without Ed25519 is cannot-check, not failed", async () => {
  const real = globalThis.crypto.subtle;
  const noEd25519 = {
    subtle: new Proxy(real, {
      get(target, prop) {
        if (prop === "importKey") {
          return (fmt, key, algo, ...rest) => {
            if (algo?.name === "Ed25519") return Promise.reject(Object.assign(new Error("no"), { name: "NotSupportedError" }));
            return target.importKey(fmt, key, algo, ...rest);
          };
        }
        const v = target[prop];
        return typeof v === "function" ? v.bind(target) : v;
      },
    }),
  };
  const r = await withoutCrypto(noEd25519, () => check(valid));
  assert.equal(r.state, "cannot-check");
});

test("input that is not JSON is not-a-bundle", async () => {
  assert.equal((await check("{nope")).state, "not-a-bundle");
});

test("JSON that is not an evidence bundle is nothing to verify, not failed", async () => {
  assert.deepEqual(await check("[]"), { state: "not-a-bundle", detail: "not-an-evidence-bundle" });
  assert.equal((await check("{}")).detail, "not-an-evidence-bundle");
});

test("a changed number spelling is not normalised away (1 -> 1.0 must not verify)", async () => {
  const respelled = earlier.replace('"seq": 1,', '"seq": 1.0,');
  assert.notEqual(respelled, earlier);
  const r = await check(respelled);
  assert.notEqual(r.state, "verified");
});

test("a failure outside the seven claims is shown, so a failed verdict is never above an all-pass table", async () => {
  const b = JSON.parse(valid);
  b.checkpoint.witnesses = [{}];
  const r = await check(JSON.stringify(b));
  assert.equal(r.state, "failed");
  assert.ok(r.claims.every((c) => c.status === "pass"), "all seven claims pass");
  const w = r.beside.find((x) => x.name === "witnesses");
  assert.equal(w.status, "fail");
  assert.ok(w.findings.length > 0);
});

test("category coverage that was not checked is withheld, never a green pass", async () => {
  const props = lib.CATEGORY_COVERAGE_PROPERTIES;
  const coverage = Object.fromEntries(props.map((p, i) => [p, i === 0 ? "PASS" : i % 2 ? "NOT_CHECKED" : "INCONCLUSIVE"]));
  const stub = {
    ...lib,
    decodeFragment: () => ({}),
    verifyBundle: async () => ({
      categoryCoverage: coverage,
      strict: { verdict: "VALID", kindOk: true, claims: [{ name: "signatures", status: "pass", findings: [] }], witnesses: null, parentWitness: null, records: [] },
    }),
  };
  const r = await checkBundleText("{}", stub);
  const row = r.beside.find((x) => x.name === "category_coverage");
  assert.equal(row.status, "withheld");
  assert.ok(row.findings.length > 0 && row.findings.every((f) => /=(NOT_CHECKED|INCONCLUSIVE)$/.test(f)));
});

test("the vendored verifier matches its recorded SHA-256", () => {
  const rec = JSON.parse(read("../docs/vendor/aac-bundle-verifier.json"));
  const sha = createHash("sha256").update(readFileSync(new URL("../docs/vendor/aac-bundle-verifier.js", import.meta.url))).digest("hex");
  assert.equal(sha, rec.sha256);
  assert.match(rec.version, /^\d+\.\d+\.\d+$/);
});

test("nothing that reads the bundle can send it anywhere", () => {
  const page = read("../docs/verify-a-capsule.html");
  assert.match(page, /Content-Security-Policy" content="[^"]*connect-src 'none'/);
  for (const file of ["../docs/vendor/bundle-check.js", "../docs/vendor/aac-bundle-verifier.js"]) {
    assert.doesNotMatch(read(file), /\bfetch\s*\(|XMLHttpRequest|sendBeacon|WebSocket|EventSource/, file);
  }
  const inline = [...page.matchAll(/<script type="module" id="bundle-verify">([\s\S]*?)<\/script>/g)].map((m) => m[1]).join("\n");
  assert.ok(inline.length > 0, "page verify script present");
  assert.doesNotMatch(inline, /\bfetch\s*\(|XMLHttpRequest|sendBeacon|WebSocket|EventSource/);
});

const pem = (key, type) => key.export({ type, format: "pem" });

test("an Ed25519 public key is matched with the key the record names", async () => {
  const bundle = JSON.parse(valid);
  const raw = Buffer.from(bundle.records[0].key_id, "hex");
  const own = `-----BEGIN PUBLIC KEY-----\n${Buffer.concat([Buffer.from("302a300506032b6570032100", "hex"), raw]).toString("base64")}\n-----END PUBLIC KEY-----\n`;
  const r = await checkBundleText(valid, lib, own);
  assert.equal(r.state, "verified");
  assert.ok(r.keys.byGiven > 0);
  const upper = structuredClone(bundle);
  for (const x of upper.records) x.key_id = x.key_id.toUpperCase();
  const spelled = await checkBundleText(JSON.stringify(upper), lib, own);
  assert.notEqual(spelled.state, "other-key");
  assert.equal(spelled.keys.byGiven, r.keys.byGiven);
  const another = pem(generateKeyPairSync("ed25519").publicKey, "spki");
  assert.equal((await checkBundleText(valid, lib, another)).state, "other-key");
});

test("a private key is refused by its first line, and text that is no public key stops the check", async () => {
  const secret = pem(generateKeyPairSync("ed25519").privateKey, "pkcs8");
  for (const t of [secret, secret.slice(0, 40), "-----BEGIN ENCRYPTED PRIVATE KEY-----\nx", `note\n${secret}`]) {
    assert.equal(readPublicKey(t), "private");
    assert.deepEqual(await checkBundleText(valid, lib, t), { state: "bad-key", detail: "private" });
  }
  const der = pem(generateKeyPairSync("ed25519").publicKey, "spki");
  for (const t of ["abc", der.replace("MCow", "MCox"), der + der, "-----BEGIN PUBLIC KEY-----\n%%\n-----END PUBLIC KEY-----"]) {
    assert.deepEqual(await checkBundleText(valid, lib, t), { state: "bad-key", detail: "unreadable" });
  }
  assert.equal(readPublicKey(" \n"), null);
});

test("the page drops a private key from either field and file button, and never shows it", async () => {
  const page = read("../docs/verify-a-capsule.html").match(/<script type="module" id="bundle-verify">([\s\S]*?)<\/script>/)[1];
  const secret = pem(generateKeyPairSync("ed25519").privateKey, "pkcs8");
  const body = secret.split("\n")[1];
  const els = {};
  const el = (id) => (els[id] ??= { value: "", textContent: "", hidden: false, innerHTML: "", disabled: false, handlers: {}, files: [], addEventListener(t, f) { this.handlers[t] = f; } });
  await new (Object.getPrototypeOf(async () => {}).constructor)("document", page)({ getElementById: el });
  const clean = (what) => {
    assert.match(el("vb-key-note").textContent, /^That is a private key\./, what);
    assert.equal(el("vb-key-note").hidden, false, what);
    for (const e of Object.values(els)) assert.ok(!`${e.value}${e.textContent}${e.innerHTML}`.includes(body), what);
  };
  for (const [id, before] of [["vb-key", ""], ["vb-text", ""], ["vb-key", "{ "], ["vb-key", "{\"a\":1}\n"]]) {
    el(id).value = before + secret;
    el(id).handlers.input();
    clean(id);
    assert.equal(el(id).value, "");
  }
  for (const id of ["vb-key-file", "vb-file"]) {
    const sizes = [];
    const blob = new Blob([secret]);
    const f = { size: blob.size, slice: (a, b) => (sizes.push(b), blob.slice(a, b)), text: () => assert.fail("read whole"), arrayBuffer: () => assert.fail("read whole") };
    el("vb-key-note").textContent = "";
    el(id).files = [f];
    el(id).value = "C:\\fakepath\\key.pem";
    await el(id).handlers.change();
    clean(id);
    assert.deepEqual(sizes, [32]);
    assert.equal(el(id).value, "");
    assert.equal(el("vb-run").disabled, false);
  }
  const pub = pem(generateKeyPairSync("ed25519").publicKey, "spki");
  el("vb-key-file").files = [new Blob([pub])];
  await el("vb-key-file").handlers.change();
  assert.equal(el("vb-key").value, pub);
  assert.equal(el("vb-key-note").hidden, true);
});

test("a checkpoint is matched by the key that signed it, also when the file's copy names none", async () => {
  const bundle = JSON.parse(read("./fixtures/mldsa-carried-key.json"));
  delete bundle.checkpoint.key_id;
  const r = await checkBundleText(JSON.stringify(bundle), lib, read("./fixtures/mldsa-producer.pub.pem"));
  assert.equal(r.claims.find((c) => c.name === "checkpoint").status, "pass");
  // Only the checkpoint, here Ed25519 and with no key id beside it, is under the given key.
  const ed = JSON.parse(read("./fixtures/ed25519-checkpoint.json"));
  const id = Buffer.from(ed.checkpoint.key_id, "hex");
  delete ed.checkpoint.key_id;
  const stub = { ...lib, verifyBundle: async (b, o) => {
    const out = await lib.verifyBundle(b, o);
    return { ...out, strict: { ...out.strict, records: out.strict.records.map((x) => ({ ...x, keyId: "0".repeat(64) })) } };
  } };
  const own = `-----BEGIN PUBLIC KEY-----\n${Buffer.concat([Buffer.from("302a300506032b6570032100", "hex"), id]).toString("base64")}\n-----END PUBLIC KEY-----\n`;
  const e = await checkBundleText(JSON.stringify(ed), stub, own);
  assert.equal(e.keys.byGiven, 0);
  assert.equal(e.state, "incomplete");
});

test("a file still being read for one field survives a change to the other, and Verify waits for it", async () => {
  const page = read("../docs/verify-a-capsule.html").match(/<script type="module" id="bundle-verify">([\s\S]*?)<\/script>/)[1];
  const els = {};
  const el = (id) => (els[id] ??= { value: "", textContent: "", hidden: false, innerHTML: "", disabled: false, handlers: {}, files: [], addEventListener(t, f) { this.handlers[t] = f; } });
  await new (Object.getPrototypeOf(async () => {}).constructor)("document", page)({ getElementById: el });
  const slow = (body) => {
    let go;
    const gate = new Promise((ok) => { go = ok; });
    const blob = new Blob([body]);
    return { go, size: blob.size, slice: (a, b) => blob.slice(a, b), arrayBuffer: () => gate.then(() => blob.arrayBuffer()), text: () => gate.then(() => blob.text()) };
  };
  const pub = pem(generateKeyPairSync("ed25519").publicKey, "spki");
  const [bundle, key] = [slow("{\"new\":1}"), slow(pub)];
  el("vb-text").value = "old";
  el("vb-file").files = [bundle];
  el("vb-key-file").files = [key];
  const first = el("vb-file").handlers.change();
  assert.equal(el("vb-text").value, "", "the old bundle is not left to be verified");
  el("vb-key").handlers.input();
  assert.equal(el("vb-run").disabled, true);
  const second = el("vb-key-file").handlers.change();
  bundle.go();
  await first;
  assert.equal(el("vb-text").value, '{"new":1}');
  assert.equal(el("vb-run").disabled, true, "the key is still being read");
  key.go();
  await second;
  assert.equal(el("vb-key").value, pub);
  assert.equal(el("vb-run").disabled, false);
  // A later change to the same field, or Clear, wins over a read under way.
  const late = slow("{\"late\":1}");
  el("vb-file").files = [late];
  const third = el("vb-file").handlers.change();
  el("vb-clear").handlers.click();
  late.go();
  await third;
  assert.equal(el("vb-text").value, "");
  assert.equal(el("vb-run").disabled, false);
});
