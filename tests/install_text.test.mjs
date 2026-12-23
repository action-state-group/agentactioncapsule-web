// SPDX-License-Identifier: Apache-2.0
// The site's Go module and capsulectl install text names the released module path (#100) and one
// capsulectl version from the capsule-evidence repository (tools/stamp_capsulectl.mjs).
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync, mkdtempSync, mkdirSync, writeFileSync, chmodSync, existsSync, readdirSync, rmSync } from "node:fs";
import { spawnSync } from "node:child_process";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { namedVersion, newestRelease, stamp } from "../tools/stamp_capsulectl.mjs";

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

test("home names the Go module and one capsulectl version, the same in the page and its source", () => {
  const t = read("index.html");
  assert.match(t, /go get github\.com\/action-state-group\/capsule-evidence\/go</);
  const v = namedVersion(t);
  assert.equal(namedVersion(read("site-src/home.html")), v);
  assert.doesNotMatch(t, /latest release, checked|git ls-remote --tags/);
});

// Run the home page's step 1 block as a reader pastes it (HTML unescaped), with curl and shasum stubbed.
function runInstall(shell, { checksum }) {
  const html = read("index.html");
  const m = html.match(/<code>(R=https:\/\/github\.com\/action-state-group\/capsule-evidence V=[\s\S]*?)<\/code>/);
  assert.ok(m, "install block not found");
  const block = m[1].replace(/&lt;/g, "<").replace(/&gt;/g, ">").replace(/&quot;/g, '"').replace(/&#39;|&#x27;/g, "'").replace(/&amp;/g, "&");
  const dir = mkdtempSync(join(tmpdir(), "install-"));
  try {
    const bin = join(dir, "bin");
    mkdirSync(bin);
    const stub = (name, body) => { writeFileSync(join(bin, name), `#!/bin/sh\n${body}\n`); chmodSync(join(bin, name), 0o755); };
    stub("shasum", `exit ${checksum}`);
    stub("curl", `for a; do :; done; : > "$(basename "$a")"`);
    const r = spawnSync(shell, ["-c", block + "\n"], { cwd: dir, encoding: "utf8", env: { PATH: `${bin}:/usr/bin:/bin`, HOME: dir } });
    const downloaded = readdirSync(dir).filter((f) => f.startsWith("capsulectl-"));
    return { ...r, installed: existsSync(join(dir, ".local/bin/capsulectl")), downloaded };
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }
}

const shells = ["bash", "zsh"].filter((sh) => spawnSync(sh, ["-c", "true"]).status === 0);
for (const sh of shells) {
  test(`${sh}: install block installs the named version, and nothing on a checksum mismatch`, () => {
    const v = namedVersion(read("index.html"));
    const ok = runInstall(sh, { checksum: 0 });
    assert.equal(ok.status, 0, ok.stderr);
    assert.ok(ok.downloaded[0].startsWith(`capsulectl-${v}-`), ok.downloaded[0]);
    assert.equal(ok.installed, true);
    const bad = runInstall(sh, { checksum: 1 });
    assert.notEqual(bad.status, 0);
    assert.equal(bad.installed, false);
  });
}

// A release repository: `tags` are its capsulectl tags, `codes` what each SHA256SUMS answers.
const releases = (tags, codes, refsStatus = 200) => async (url) => {
  if (url.includes("info/refs"))
    return new Response(tags.map((t) => `003f0123456789abcdef0123456789abcdef01234567 refs/tags/capsulectl/${t}\n`).join("") + "0000", { status: refsStatus });
  const tag = url.match(/capsulectl%2F([^/]+)\//)[1];
  return new Response(null, { status: codes[tag] ?? 404 });
};

test("stamp picks the newest published final release", async () => {
  const pick = (tags, codes) => newestRelease("https://example.invalid/r", releases(tags, codes));
  assert.equal(await pick(["v0.1.9", "v0.1.10", "v0.2.0-rc1"], { "v0.1.9": 200, "v0.1.10": 200, "v0.2.0-rc1": 200 }), "v0.1.10");
  assert.equal(await pick(["v0.1.0", "v0.2.0"], { "v0.1.0": 200, "v0.2.0": 404 }), "v0.1.0");
});

test("stamp fails instead of naming an older release or none", async () => {
  const pick = (...a) => newestRelease("https://example.invalid/r", releases(...a));
  await assert.rejects(pick(["v0.1.0", "v0.2.0"], { "v0.1.0": 200, "v0.2.0": 500 }), /answered 500/);
  await assert.rejects(pick([], {}), /no published capsulectl release/);
  await assert.rejects(pick(["v0.2.0"], {}), /no published capsulectl release/);
  await assert.rejects(pick([], {}, 503), /answered 503/);
});

test("stamp rewrites both places, and fails on a page without them", () => {
  const t = read("index.html");
  const out = stamp(t, "v9.8.7");
  assert.equal(namedVersion(out), "v9.8.7");
  assert.equal(out.split("v9.8.7").length, 3);
  assert.equal(namedVersion(stamp(read("docs/verify-a-capsule.html"), "v9.8.7")), "v9.8.7");
  const bad = {
    "neither": "<p>no block</p>",
    "a pre-release in the block": "Install capsulectl v0.1.23 capsule-evidence V=v0.1.23-rc1",
    "two labels, no block": "Install capsulectl v0.1.23 Install capsulectl v0.1.23",
    "block and label differ": "Install capsulectl v0.1.23 capsule-evidence V=v0.1.22",
    "go install at latest": "go install github.com/action-state-group/capsule-evidence/capsulectl/cmd/capsulectl@latest",
    "go install from another module": "go install github.com/typo/capsule-evidence/capsulectl/cmd/capsulectl@v0.1.23",
    "two go install lines": "go install github.com/action-state-group/capsule-evidence/capsulectl/cmd/capsulectl@v0.1.23 ".repeat(2),
  };
  for (const [name, page] of Object.entries(bad)) assert.throws(() => stamp(page, "v9.8.7"), /must name one capsulectl version/, name);
});

test("verify page installs capsulectl at the home page's version and shows the full verify --store output", () => {
  const t = read("docs/verify-a-capsule.html");
  assert.equal(namedVersion(t), namedVersion(read("index.html")));
  assert.doesNotMatch(t, /capsulectl@latest/);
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
