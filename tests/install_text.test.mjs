// SPDX-License-Identifier: Apache-2.0
// The site's Go module and capsulectl install text names the released module path and tags (#100):
// capsule-evidence/go at go/v0.8.0, capsulectl at capsulectl/v0.1.17 from the capsule-evidence repository.
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync, mkdtempSync, mkdirSync, writeFileSync, chmodSync, existsSync, readdirSync, rmSync } from "node:fs";
import { spawnSync } from "node:child_process";
import { tmpdir } from "node:os";
import { join } from "node:path";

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

test("home names the Go module and resolves the newest capsulectl release from capsule-evidence at run time", () => {
  const t = read("index.html");
  assert.match(t, /go get github\.com\/action-state-group\/capsule-evidence\/go</);
  assert.match(t, /git ls-remote --tags --refs \$R \x27capsulectl\/v\*\x27/);
  assert.match(t, /http_code.*releases\/download\/capsulectl%2F\$t\/SHA256SUMS/);
  assert.match(t, /\[ "\$c" = 404 \] \|\| break/);
  assert.doesNotMatch(t, /V=v0\.1\.17/);
  assert.match(t, /Couldn(&#39;|&#x27;|')t find a capsulectl release to download, so nothing was installed\. Check your connection to GitHub and try again\./);
});

// Run the home page's step 1 block as a reader pastes it (HTML unescaped), with git and curl stubbed:
// `tags` is what git ls-remote prints, `codes` maps a tag to curl's http_code ("ERR" = a transport error).
const MSG = "Couldn't find a capsulectl release to download, so nothing was installed. Check your connection to GitHub and try again.";
function runInstall(shell, { tags, codes }) {
  const html = read("index.html");
  const m = html.match(/<code>(R=https:\/\/github\.com\/action-state-group\/capsule-evidence V= &amp;&amp;[\s\S]*?)<\/code>/);
  assert.ok(m, "install block not found");
  const block = m[1].replace(/&lt;/g, "<").replace(/&gt;/g, ">").replace(/&quot;/g, '"').replace(/&#39;|&#x27;/g, "'").replace(/&amp;/g, "&");
  const dir = mkdtempSync(join(tmpdir(), "install-"));
  try {
    const bin = join(dir, "bin");
    mkdirSync(bin);
    const stub = (name, body) => { writeFileSync(join(bin, name), `#!/bin/sh\n${body}\n`); chmodSync(join(bin, name), 0o755); };
    writeFileSync(join(dir, "tags"), tags.map((t) => `deadbeef\trefs/tags/capsulectl/${t}`).join("\n") + "\n");
    writeFileSync(join(dir, "codes"), Object.entries(codes).map(([t, c]) => `${t} ${c}`).join("\n") + "\n");
    stub("git", `cat "${dir}/tags"`);
    stub("shasum", "exit 0");
    stub("curl", `case "$*" in *http_code*) t=$(printf %s "$*" | sed 's#.*capsulectl%2F\\([^/]*\\)/.*#\\1#'); c=$(awk -v t="$t" '$1==t{print $2}' "${dir}/codes"); [ "$c" = ERR ] && exit 7; printf %s "$c";; *) for a; do :; done; : > "$(basename "$a")";; esac`);
    const r = spawnSync(shell, ["-c", block + "\n"], { cwd: dir, encoding: "utf8", env: { PATH: `${bin}:/usr/bin:/bin`, HOME: dir } });
    // The binary the block downloaded names the release it selected.
    const downloaded = readdirSync(dir).filter((f) => f.startsWith("capsulectl-"));
    return { ...r, installed: existsSync(join(dir, ".local/bin/capsulectl")), downloaded };
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }
}

const shells = ["bash", "zsh"].filter((sh) => spawnSync(sh, ["-c", "true"]).status === 0);
for (const sh of shells) {
  test(`${sh}: install block stops with one reason and installs nothing when no release is selected`, () => {
    const cases = {
      "non-200/404 code": { tags: ["v0.2.0"], codes: { "v0.2.0": "500" } },
      "curl transport error": { tags: ["v0.2.0"], codes: { "v0.2.0": "ERR" } },
      "empty ls-remote": { tags: [], codes: {} },
      "every tag 404": { tags: ["v0.2.0", "v0.1.0"], codes: { "v0.2.0": "404", "v0.1.0": "404" } },
    };
    for (const [name, c] of Object.entries(cases)) {
      const r = runInstall(sh, c);
      assert.notEqual(r.status, 0, name);
      assert.equal(r.stderr.trim(), MSG, name);
      assert.equal(r.installed, false, name);
    }
  });

  test(`${sh}: install block selects a release with no message`, () => {
    const cases = [
      [{ "v0.2.0": "200" }, "v0.2.0"],
      [{ "v0.2.0": "404", "v0.1.0": "200" }, "v0.1.0"],
    ];
    for (const [codes, want] of cases) {
      const r = runInstall(sh, { tags: ["v0.2.0", "v0.1.0"], codes });
      assert.equal(r.downloaded.length, 1, JSON.stringify(r.downloaded));
      assert.ok(r.downloaded[0].startsWith(`capsulectl-${want}-`), `${r.downloaded[0]} should be ${want}`);
      assert.equal(r.status, 0, r.stderr);
      assert.doesNotMatch(r.stderr, /nothing was installed/);
      assert.equal(r.installed, true);
    }
  });
}

test("verify page installs capsulectl at @latest and shows the full verify --store output", () => {
  const t = read("docs/verify-a-capsule.html");
  assert.match(t, /go install github\.com\/action-state-group\/capsule-evidence\/capsulectl\/cmd\/capsulectl@latest/);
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
