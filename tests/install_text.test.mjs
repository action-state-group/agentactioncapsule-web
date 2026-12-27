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
  const bad = {
    "neither": "<p>no block</p>",
    "a pre-release in the block": "Install capsulectl v0.1.23 capsule-evidence V=v0.1.23-rc1",
    "two labels, no block": "Install capsulectl v0.1.23 Install capsulectl v0.1.23",
    "block and label differ": "Install capsulectl v0.1.23 capsule-evidence V=v0.1.22",
  };
  for (const [name, page] of Object.entries(bad)) assert.throws(() => stamp(page, "v9.8.7"), /must name one capsulectl version/, name);
});

test("verify page's capsulectl block looks up the newest tag, fills its own keys and ends in a bundle", () => {
  const t = read("docs/verify-a-capsule.html");
  const block = t.slice(t.indexOf("<h2>With the Go CLI"), t.indexOf("<h2>As a library"));
  assert.match(block, /RELEASES=\$\(curl [^\n]*capsule-evidence\/releases/);
  assert.doesNotMatch(block, /v\d+\.\d+\.\d+|PUBLIC_KEY_HEX|@latest/);
  assert.match(block, /--trusted-key "\$SIGNING_PUBLIC_KEY"/);
  assert.match(block, /capsulectl verify --bundle bundle\.json/);
  assert.match(t, /by provenance mode:/);
  assert.match(t, /ledger: INCOMPLETE: no signed checkpoint/);
});

// Run the verify page's block as a reader pastes it, with curl, the checksum tools and capsulectl stubbed.
function runDemo(shell, { checksum, runs = 1 }) {
  const html = read("docs/verify-a-capsule.html");
  const code = [...html.matchAll(/<pre class="code"><code>([\s\S]*?)<\/code><\/pre>/g)].map((m) => m[1]).find((c) => c.includes("RELEASES="));
  assert.ok(code, "capsulectl block not found");
  const block = code.replace(/&lt;/g, "<").replace(/&gt;/g, ">").replace(/&amp;/g, "&");
  const dir = mkdtempSync(join(tmpdir(), "demo-"));
  try {
    const bin = join(dir, "bin");
    mkdirSync(bin);
    const stub = (name, body) => { writeFileSync(join(bin, name), `#!/bin/sh\n${body}\n`); chmodSync(join(bin, name), 0o755); };
    stub("shasum", `exit ${checksum}`);
    stub("sha256sum", `exit ${checksum}`);
    stub("curl", `for a; do :; done
case "$a" in
  *api.github.com*) echo '  "tag_name": "capsulectl/v9.8.7",' ;;
  */SHA256SUMS) for p in darwin-arm64 linux-amd64 linux-arm64 darwin-amd64; do echo "0  capsulectl-v9.8.7-$p"; done > SHA256SUMS ;;
  *) printf '#!/bin/sh\\necho "$XDG_CONFIG_HOME $*" >> "${dir}/calls"\\n' > "$(basename "$a")" ;;
esac`);
    mkdirSync(join(dir, ".local/bin"), { recursive: true });
    writeFileSync(join(dir, ".local/bin/capsulectl"), "the reader's own");
    let r;
    for (let i = 0; i < runs; i++) r = spawnSync(shell, ["-c", block + "\n"], { cwd: dir, encoding: "utf8", env: { PATH: `${bin}:/usr/bin:/bin`, HOME: dir } });
    const own = readFileSync(join(dir, ".local/bin/capsulectl"), "utf8");
    const calls = existsSync(join(dir, "calls")) ? readFileSync(join(dir, "calls"), "utf8") : "";
    return { ...r, calls, own };
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }
}

for (const sh of shells) {
  test(`${sh}: the verify page's block ends in verify --bundle with its own config, and runs nothing on a checksum mismatch`, () => {
    const ok = runDemo(sh, { checksum: 0, runs: 2 });
    assert.equal(ok.status, 0, ok.stderr);
    assert.match(ok.calls, /capsule-demo\.\w+\/config bundle --profile demo .*--out bundle\.json\n.*verify --bundle bundle\.json\n$/);
    assert.match(ok.stdout, /^bundle: .*capsule-demo\.\w+\/bundle\.json$/m);
    assert.equal(ok.own, "the reader's own");
    const bad = runDemo(sh, { checksum: 1 });
    assert.notEqual(bad.status, 0);
    assert.equal(bad.calls, "");
  });
}

test("quickstart shows the full verify --store output", () => {
  const t = read("docs-site/content/quickstart.mdx");
  assert.match(t, /by provenance mode:/);
  assert.match(t, /ledger: INCOMPLETE: no signed checkpoint/);
});

test("README does not call the Cloud Run deploy gated", () => {
  assert.doesNotMatch(read("README.md"), /gated|Steven only/);
});
