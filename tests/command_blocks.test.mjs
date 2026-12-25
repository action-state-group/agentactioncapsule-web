// SPDX-License-Identifier: Apache-2.0
// Every shell command box on the site runs as pasted into an interactive shell (u613). macOS's default
// zsh has no interactivecomments, so `cmd   # note` runs a command named `#` (or is a parse error) and the
// rest of the paste goes wrong. Comments go in the prose above the box, never in it.
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { execFileSync } from "node:child_process";

const root = new URL("../", import.meta.url);
const read = (p) => readFileSync(new URL(p, root), "utf8");
const tracked = (glob) =>
  execFileSync("git", ["ls-files", "-z", "--", glob], { cwd: root, encoding: "utf8" }).split("\0").filter(Boolean);

const decode = (s) =>
  s.replace(/<[^>]+>/g, "").replace(/&lt;/g, "<").replace(/&gt;/g, ">").replace(/&quot;/g, '"')
    .replace(/&#39;|&#x27;/g, "'").replace(/&hellip;/g, "…").replace(/&rsquo;/g, "’").replace(/&amp;/g, "&");

// Boxes that are not shell, matched on the <pre>'s attributes or the box's first line. One place, a reason
// each; anything else is a shell box.
const NOT_SHELL = [
  [/aria-label="Example output"/, "sample output, not something to paste"],
  [/^(from |import |@|def |print\()/, "Python (its # comments are Python's)"],
  [/^[{[]/, "JSON"],
  [/^[a-zA-Z]+:\s*$/, "YAML (agentgateway policy)"],
  [/^flowchart /, "a Mermaid chart"],
];

export function htmlBoxes(html) {
  return [...html.matchAll(/<pre([^>]*)>([\s\S]*?)<\/pre>/g)].map((m) => ({
    attrs: m[1],
    text: decode(m[2]),
    line: html.slice(0, m.index).split("\n").length,
  }));
}

export function mdxBoxes(mdx) {
  const out = [];
  for (const m of mdx.matchAll(/^```([\w-]*)\n([\s\S]*?)^```\s*$/gm)) {
    if (["", "bash", "sh", "shell", "zsh", "console"].includes(m[1]))
      out.push({ attrs: "", text: m[2], line: mdx.slice(0, m.index).split("\n").length, lang: m[1] });
  }
  return out;
}

const isShell = (box) => {
  const first = box.text.trimStart().split("\n")[0];
  return !NOT_SHELL.some(([re]) => re.test(box.attrs) || re.test(first));
};

// The lines of a box that hold a shell comment: a # that starts a word, outside quotes.
export function commentLines(text) {
  const hits = [];
  text.split("\n").forEach((ln, i) => {
    const bare = ln.replace(/'[^']*'/g, "''").replace(/"(?:\\.|[^"\\])*"/g, '""');
    if (/(^|\s)#/.test(bare)) hits.push(`${i + 1}: ${ln}`);
  });
  return hits;
}

test("the comment finder sees whole-line and trailing comments, not # inside quotes or ${#VAR}", () => {
  assert.deepEqual(commentLines("# a note\nls"), ["1: # a note"]);
  assert.deepEqual(commentLines('KEY=$(x | jq -r .k)   # keeps the key'), ['1: KEY=$(x | jq -r .k)   # keeps the key']);
  assert.deepEqual(commentLines("echo '# not a comment' \"#nor this\" ${#KEY} a#b"), []);
});

test("no shell command box on any page holds a # comment", () => {
  const found = [];
  let shellBoxes = 0;
  for (const p of tracked("*.html")) {
    for (const box of htmlBoxes(read(p)).filter(isShell)) {
      shellBoxes++;
      for (const hit of commentLines(box.text)) found.push(`${p}:${box.line} box line ${hit}`);
    }
  }
  for (const p of tracked("docs-site/content/*.mdx")) {
    for (const box of mdxBoxes(read(p)).filter(isShell)) {
      shellBoxes++;
      for (const hit of commentLines(box.text)) found.push(`${p}:${box.line} box line ${hit}`);
    }
  }
  assert.ok(shellBoxes >= 20, `only ${shellBoxes} shell boxes found: the scan is not reading the pages`);
  assert.deepEqual(found, [], "move these comments into the prose above the box");
});

test("the boxes home then the verify page run in one shell keep apart: own folder, own profile", () => {
  const home = htmlBoxes(read("index.html")).find((b) => b.text.includes("key generate --output producer.seed")).text;
  const verify = htmlBoxes(read("docs/verify-a-capsule.html")).find((b) => b.text.includes("key generate --output producer.seed")).text;
  const folder = (t) => t.match(/^mkdir -p (\S+) && cd \1$/m)?.[1];
  const profiles = (t) => [...t.matchAll(/--(?:name|profile) (\S+)/g)].map((m) => m[1]);
  assert.ok(folder(home) && folder(verify), "each block starts its own folder");
  assert.notEqual(folder(home), folder(verify));
  assert.equal(new Set(profiles(home)).size, 1);
  assert.equal(new Set(profiles(verify)).size, 1);
  assert.notEqual(profiles(home)[0], profiles(verify)[0]);
  assert.ok(home.indexOf("mkdir -p") < home.indexOf("key generate"), "home: folder before the key file");
  assert.ok(verify.indexOf("mkdir -p") < verify.indexOf("key generate"), "verify: folder before the key file");
});

test("the verify page puts go install's bin on PATH before the next capsulectl line", () => {
  const box = htmlBoxes(read("docs/verify-a-capsule.html")).find((b) => b.text.startsWith("go install ")).text.split("\n");
  assert.equal(box[1], 'export PATH="$(go env GOPATH)/bin:$PATH"');
  assert.ok(box.slice(2).some((l) => l.startsWith("capsulectl ") || l.includes("$(capsulectl ")));
});
