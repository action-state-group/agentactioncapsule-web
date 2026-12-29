// Turns the strict verifyBundle result into the outcomes the "Verify a bundle" section shows.
// Pure logic with no DOM and no network, so Node tests and the page run the same code.
//
//   verified      strict verdict VALID and the signatures claim passed
//   earlier-form  as verified, but the log's checkpoint is in the draft -01 form, so what rests on
//                 it is not independently verified (Evidence Bundle draft -05, Completeness)
//   failed        strict verdict INVALID for an Evidence Bundle
//   incomplete    strict verdict INCOMPLETE (nothing failed, something could not be shown)
//   cannot-check  this browser cannot do Ed25519 (or SHA-256), so no strict verdict exists;
//                 never a failure
//   not-a-bundle  the input is not JSON, or is JSON but not an Evidence Bundle: nothing to
//                 verify, not a verdict (`detail` says which)
//   other-key     nothing failed, but the public key given signed nothing in the bundle
//   bad-key       the text given as the public key is not one (`detail`: "private" or
//                 "unreadable"): nothing was checked
//   bad-directory the text given as the witness directory is not one: nothing was checked
//
// Witness receipts are checked only under the directory the reader gives, as with `capsulectl verify
// --witness-directory`. The page carries no directory of its own.
//
// `lib` is the vendored module: { verifyBundle, Ed25519UnavailableError, decodeFragment,
// categoryCoverageFails, CATEGORY_COVERAGE_PROPERTIES, coseKeyThumbprint }.

// The DER that comes before the key bytes in the "BEGIN PUBLIC KEY" file of each key type a record
// can be signed with, and the verifier's own fields for that key (COSE key type, algorithm, curve).
const PUBLIC_KEYS = [
  { prefix: "302a300506032b6570032100", size: 32, kty: 1, alg: -8, crv: 6 }, // Ed25519
  { prefix: "308207b2300b0609608648016503040312038207a100", size: 1952, kty: 7, alg: -49, crv: 0 }, // ML-DSA-65
  { prefix: "30820a32300b060960864801650304031303820a2100", size: 2592, kty: 7, alg: -50, crv: 0 }, // ML-DSA-87
];
const hex = (bytes) => Array.from(bytes, (b) => b.toString(16).padStart(2, "0")).join("");

// True for the text, or the first bytes, of a private key file. Callers drop the text when it is.
export const isPrivateKey = (text) => /-----BEGIN [A-Z0-9 ]*PRIVATE KEY/.test(text);

// A PEM public key as { kty, alg, crv, pub }; null for empty text; "private" or "unreadable" otherwise.
export function readPublicKey(text) {
  if (isPrivateKey(text)) return "private";
  if (!text.trim()) return null;
  const pem = text.trim().match(/^-----BEGIN PUBLIC KEY-----([A-Za-z0-9+/=\s]+)-----END PUBLIC KEY-----$/);
  if (!pem) return "unreadable";
  let der;
  try {
    der = Uint8Array.from(atob(pem[1].replace(/\s/g, "")), (c) => c.charCodeAt(0));
  } catch {
    return "unreadable";
  }
  for (const { prefix, size, kty, alg, crv } of PUBLIC_KEYS) {
    const start = prefix.length / 2;
    if (der.length === start + size && hex(der.subarray(0, start)) === prefix) return { kty, alg, crv, pub: der.slice(start) };
  }
  return "unreadable";
}

// The ids a record or a checkpoint can name this key by: the key itself for Ed25519, else its
// COSE Key Thumbprint.
async function keyIds(key, lib) {
  if (key.kty === 1) return [hex(key.pub)];
  const prints = await Promise.all((key.alg === -50 ? ["SHA-256", "SHA-384"] : ["SHA-256"]).map((h) => lib.coseKeyThumbprint(key, h)));
  return prints.filter(Boolean).map(hex);
}

// An unpaired UTF-16 surrogate escape anywhere in the text, which capsulectl refuses. Read from the
// text, since parsing drops the earlier of two members with the same name.
const LONE_SURROGATE = /\\u[dD][89abAB][0-9a-fA-F]{2}(?!\\u[dD][c-fC-F][0-9a-fA-F]{2})|(?<!\\u[dD][89abAB][0-9a-fA-F]{2})\\u[dD][c-fC-F][0-9a-fA-F]{2}/;
const loneSurrogate = (text) => LONE_SURROGATE.test(text.replace(/\\\\/g, "  "));

// A witness directory in the witnesses.json format ({"witnesses": [rows]} or a bare array of rows, as
// capsulectl reads it); null for empty text; "unreadable" otherwise.
export function readDirectory(text) {
  if (text === "") return null;
  let value;
  try {
    value = JSON.parse(text);
  } catch {
    return "unreadable";
  }
  const rows = Array.isArray(value) ? value : value?.witnesses;
  const strings = (v) => v === undefined || v === null || (Array.isArray(v) && v.every((x) => typeof x === "string"));
  const isRow = (r) => r !== null && typeof r === "object" && !Array.isArray(r) &&
    ["name", "endpoint", "binding"].every((k) => r[k] === undefined || r[k] === null || typeof r[k] === "string") &&
    strings(r.key_ids) && strings(r.public_keys);
  if (!Array.isArray(rows) || !rows.every(isRow)) return "unreadable";
  // Rows are passed on as written: the command reads a null list as unusable, not as absent.
  return loneSurrogate(text) ? "unreadable" : { directory_version: "1", witnesses: rows };
}

const claim = (result, name) => result.strict.claims.find((c) => c.name === name);

export async function checkBundleText(text, lib, keyText = "", directoryText = "") {
  const key = readPublicKey(keyText);
  if (typeof key === "string") return { state: "bad-key", detail: key };
  const directory = readDirectory(directoryText);
  if (directory === "unreadable") return { state: "bad-directory" };
  let bundle;
  try {
    // The package's own reader (the one behind its bundle URL fragments): it keeps number spelling,
    // so 1.0 stays distinct from 1, which JSON.parse would silently normalise before the verifier
    // sees it. It takes unpadded base64url over the UTF-8 text.
    const bytes = new TextEncoder().encode(text);
    let binary = "";
    for (let i = 0; i < bytes.length; i += 0x8000) binary += String.fromCharCode(...bytes.subarray(i, i + 0x8000));
    bundle = lib.decodeFragment(btoa(binary).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, ""));
  } catch (error) {
    // The reader refuses a leading byte-order mark; say so, since the reader of the page cannot see it.
    return { state: "not-a-bundle", detail: text.startsWith("\uFEFF") ? "byte-order-mark" : "not-json" };
  }
  let result;
  let ids = [];
  const stated = bundle?.checkpoint;
  try {
    if (key) ids = await keyIds(key, lib);
    const options = {
      strict: true,
      ...(key?.kty === 7 ? { candidateKeys: [key] } : {}),
      ...(directory ? { witnessDirectory: directory } : {}),
    };
    result = await lib.verifyBundle(bundle, options);
    // The checkpoint is checked under the given key only when it did not check without it: with any
    // key given, the verifier no longer checks an Ed25519 checkpoint under the key it carries.
    if (key?.kty === 7 && claim(result, "checkpoint")?.findings.includes("checkpoint_unverified")) {
      const again = await lib.verifyBundle(bundle, { ...options, checkpointKeys: [{ logId: stated.log_id, publicKey: key.pub }] });
      if (claim(again, "checkpoint").status !== "withheld") result = again;
    }
  } catch (error) {
    if (error instanceof lib.Ed25519UnavailableError || error?.name === "Ed25519UnavailableError") {
      return { state: "cannot-check", detail: "ed25519" };
    }
    if (error?.name === "Sha256UnavailableError") {
      return { state: "cannot-check", detail: "sha256" };
    }
    throw error;
  }
  const strict = result.strict;
  if (!strict.kindOk) return { state: "not-a-bundle", detail: "not-an-evidence-bundle" };
  const claims = strict.claims.map((c) => ({ name: c.name, status: c.status, findings: [...c.findings] }));
  // Results that change the verdict without being one of the claims: a failing one must be shown,
  // or a "failed" verdict would sit above an all-pass table.
  const beside = [];
  if (strict.witnesses) {
    // Each receipt's witness, in the file's order, as the command lists them.
    const receipts = (strict.witnesses.receipts ?? []).map((r) => ({
      witness: r.tsUrl, status: r.status, unlisted: r.reason === "not checked: no directory row for this witness",
    }));
    beside.push({ name: "witnesses", status: strict.witnesses.status, findings: [...strict.witnesses.findings], receipts });
  }
  if (strict.parentWitness) {
    beside.push({ name: "parent_witness", status: strict.parentWitness.status, findings: [...(strict.parentWitness.findings ?? [])] });
  }
  const coverage = result.categoryCoverage ?? null;
  if (coverage) {
    // Per-property values (PASS, FAIL, NOT_PRESENT, NOT_CHECKED, INCONCLUSIVE). With the inputs this
    // page has, some properties are expected to be NOT_CHECKED or INCONCLUSIVE: show that as
    // withheld, never as a pass.
    const shown = lib.CATEGORY_COVERAGE_PROPERTIES.filter((p) => coverage[p] !== "PASS" && coverage[p] !== "NOT_PRESENT");
    beside.push({
      name: "category_coverage",
      status: lib.categoryCoverageFails(coverage) ? "fail" : shown.length ? "withheld" : "pass",
      findings: shown.map((p) => `${p}=${coverage[p]}`),
    });
  }
  const signatures = claims.find((c) => c.name === "signatures");
  // Which key each signature held under, for the words beside the rows. An ML-DSA record names its
  // key only by thumbprint, so without the key nothing can be said about it (`missing`).
  const keys = { given: Boolean(key), byGiven: 0, byCarried: 0, missing: [], checkpointMissing: null };
  for (const r of strict.records) {
    if (r.signature === "authored") {
      if (r.keySource === "caller" || (!r.keySource && ids.includes(r.keyId?.toLowerCase()))) keys.byGiven++;
      else keys.byCarried++;
    } else if (r.signature === "unchecked" && r.kid && !keys.missing.includes(r.kid)) keys.missing.push(r.kid);
  }
  if (claim(result, "checkpoint")?.findings.includes("checkpoint_unverified") && /^[0-9a-f]{64,96}$/i.test(stated?.key_id)) keys.checkpointMissing = stated.key_id;
  // The signed checkpoint's own key id, present only when its signature held.
  const givenUsed = keys.byGiven > 0 || ids.includes(strict.signedCheckpoint?.key_id);
  let state;
  if (strict.verdict === "INVALID") state = "failed";
  else if (strict.verdict === "VALID" && signatures?.status === "pass") {
    state = claims.some((c) => c.findings.includes("checkpoint_earlier_form")) ? "earlier-form" : "verified";
  }
  else state = "incomplete";
  if (key && !givenUsed && state !== "failed") state = "other-key";
  return {
    state,
    keys,
    directoryGiven: Boolean(directory),
    claims,
    beside,
    records: strict.records.map((r) => ({
      capsuleId: r.capsuleId,
      identityOk: r.identityOk,
      signature: r.signature,
      messages: [...r.messages],
    })),
  };
}
