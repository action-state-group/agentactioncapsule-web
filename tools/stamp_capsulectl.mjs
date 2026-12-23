#!/usr/bin/env node
// SPDX-License-Identifier: Apache-2.0
// The home page's install block names one capsulectl version. The image build stamps the newest
// published core release over it (Dockerfile), so nobody edits it by hand, and fails if it cannot.
//
//   node tools/stamp_capsulectl.mjs index.html          rewrite the version in the file
//   node tools/stamp_capsulectl.mjs --check <URL>       fail if the served page names another version
//
// CAPSULE_EVIDENCE overrides the release repository's URL (tests).
import { readFileSync, writeFileSync } from "node:fs";
import { pathToFileURL } from "node:url";

export const REPO = "https://github.com/action-state-group/capsule-evidence";
// A version is the whole token: v1.2.3-rc1 is not v1.2.3.
const BLOCK = /(capsule-evidence V=)v\d+\.\d+\.\d+(?![\w.+-])/g;
const LABEL = /(Install capsulectl )v\d+\.\d+\.\d+(?![\w.+-])/g;

const get = (fetch, url, opts) => fetch(url, { signal: AbortSignal.timeout(30_000), ...opts });

// The highest vX.Y.Z (no pre-release) tagged capsulectl/ whose SHA256SUMS is published. Only a 404
// moves on to an older tag: any other failure stops, so a lookup error never names an old release.
export async function newestRelease(repo = REPO, fetch = globalThis.fetch) {
  const refs = await get(fetch, `${repo}.git/info/refs?service=git-upload-pack`);
  if (!refs.ok) throw new Error(`listing ${repo} tags answered ${refs.status}`);
  const tags = new Set([...(await refs.text()).matchAll(/ refs\/tags\/capsulectl\/(v\d+\.\d+\.\d+)$/gm)].map((m) => m[1]));
  const key = (v) => v.slice(1).split(".").map(Number);
  const newestFirst = [...tags].sort((a, b) => {
    const [x, y] = [key(a), key(b)];
    return y[0] - x[0] || y[1] - x[1] || y[2] - x[2];
  });
  for (const v of newestFirst) {
    const url = `${repo}/releases/download/capsulectl%2F${v}/SHA256SUMS`;
    const res = await get(fetch, url, { method: "HEAD" });
    if (res.status === 200) return v;
    if (res.status !== 404) throw new Error(`${url} answered ${res.status}`);
  }
  throw new Error(`no published capsulectl release found in ${repo}`);
}

export function namedVersion(page) {
  const [block, label] = [BLOCK, LABEL].map((re) => [...page.matchAll(re)].map((m) => m[0].match(/v[\d.]+$/)[0]));
  if (block.length !== 1 || label.length !== 1 || block[0] !== label[0])
    throw new Error(`the page must name one capsulectl version, once in the install block and once in its label; found: block ${block.join(", ") || "none"}, label ${label.join(", ") || "none"}`);
  return block[0];
}

export function stamp(page, version) {
  namedVersion(page);
  return page.replace(BLOCK, `$1${version}`).replace(LABEL, `$1${version}`);
}

async function main([first, second]) {
  const repo = process.env.CAPSULE_EVIDENCE || REPO;
  const newest = await newestRelease(repo);
  if (first === "--check") {
    const res = await get(globalThis.fetch, second);
    if (!res.ok) throw new Error(`${second} answered ${res.status}`);
    const live = namedVersion(await res.text());
    if (live !== newest) throw new Error(`${second} installs capsulectl ${live}; the newest release is ${newest}: redeploy the site`);
    console.log(`${second} names the newest capsulectl release, ${newest}`);
  } else {
    writeFileSync(first, stamp(readFileSync(first, "utf8"), newest));
    console.log(`${first}: capsulectl ${newest}`);
  }
}

if (import.meta.url === pathToFileURL(process.argv[1]).href) {
  main(process.argv.slice(2)).catch((e) => {
    console.error(`stamp-capsulectl: ${e.message}`);
    process.exit(1);
  });
}
