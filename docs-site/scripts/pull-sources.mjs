#!/usr/bin/env node
// SPDX-License-Identifier: Apache-2.0
// Pull every page that lives in another repository, at the commit docs-sources.json pins.
//
// The manifest is the only way repository content reaches this site: a repo edit plus a SHA bump
// in docs-sources.json changes a page; nothing here is hand-copied. Output goes to content/<mount>/
// (gitignored) and .sources/provenance.json (read by scripts/ai-outputs.mjs).
//
// Node builtins and the system `tar` only, no npm dependencies, so a CI job can run the trusted
// base branch's copy of this script against a pull request's manifest without installing anything.
//
// Usage: node scripts/pull-sources.mjs [--manifest docs-sources.json] [--out content] [--check-only]
//   --check-only  validate the manifest (full SHAs, allowlisted repos) and exit; no network.
import { execFileSync } from "node:child_process";
import { existsSync, mkdirSync, readFileSync, readdirSync, rmSync, statSync, writeFileSync } from "node:fs";
import { dirname, join, posix, relative, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { buildVectorIndex } from "./vector-index.mjs";

const HERE = dirname(fileURLToPath(import.meta.url));
const ROOT = resolve(HERE, "..");
const args = process.argv.slice(2);
const opt = (name, dflt) => {
  const i = args.indexOf(name);
  return i >= 0 ? args[i + 1] : dflt;
};
const MANIFEST = resolve(opt("--manifest", join(ROOT, "docs-sources.json")));
const OUT = resolve(opt("--out", join(ROOT, "content")));
const CACHE = join(ROOT, ".sources");
const SITE = JSON.parse(readFileSync(join(ROOT, "site.config.json"), "utf8"));
const DATATRACKER = join(ROOT, "..", "data", "datatracker.json");
// The specifications outside the proposal (one list, in data/redirects.json): no page, link or vector set of theirs.
const REDIRECTS = join(ROOT, "..", "data", "redirects.json");

const FULL_SHA = /^[0-9a-f]{40}$/;
const REPO = /^[A-Za-z0-9_.-]+\/[A-Za-z0-9_.-]+$/;
const MOUNT = /^[a-z][a-z0-9-]*$/;

function fail(msg) {
  console.error(`pull-sources: ${msg}`);
  process.exit(1);
}

// ---------------------------------------------------------------------------------------------
// Manifest
// ---------------------------------------------------------------------------------------------
export function validateManifest(manifest, allowlist) {
  const errors = [];
  const mounts = new Set();
  if (!Array.isArray(manifest.sources) || manifest.sources.length === 0) errors.push("no sources");
  for (const r of manifest.retiredMounts || []) if (!MOUNT.test(r)) errors.push(`retiredMounts: ${JSON.stringify(r)} is not a lowercase slug`);
  for (const s of manifest.sources || []) {
    const where = `source ${JSON.stringify(s.id)}`;
    if (!REPO.test(s.repo || "")) errors.push(`${where}: repo must be owner/name`);
    if (!allowlist.includes(s.repo)) errors.push(`${where}: ${s.repo} is not in site.config.json sourceAllowlist`);
    if (!FULL_SHA.test(s.ref || "")) errors.push(`${where}: ref must be a full 40-character commit SHA, got ${JSON.stringify(s.ref)}`);
    for (const m of s.mounts || []) {
      if (!MOUNT.test(m.to || "")) errors.push(`${where}: mount "to" must be a lowercase slug`);
      if (!["drafts", "markdown"].includes(m.kind)) errors.push(`${where}: mount kind must be drafts or markdown`);
      if (typeof m.from !== "string" || m.from.includes("..") || m.from.startsWith("/")) errors.push(`${where}: bad mount "from"`);
      if (mounts.has(m.to)) errors.push(`${where}: mount ${m.to} used twice`);
      mounts.add(m.to);
    }
    const v = s.vectorIndex;
    if (v) {
      const relPath = (x) => typeof x === "string" && x.length > 0 && !x.includes("..") && !x.startsWith("/");
      if (!MOUNT.test(v.page || "")) errors.push(`${where}: vectorIndex.page must be a lowercase slug`);
      for (const k of ["index", "sets"]) if (!relPath(v[k])) errors.push(`${where}: bad vectorIndex.${k}`);
      if (typeof v.runSection !== "string") errors.push(`${where}: vectorIndex.runSection must name a section`);
      if (v.excludeSets !== undefined && !(Array.isArray(v.excludeSets) && v.excludeSets.every((x) => typeof x === "string" && x.length > 0)))
        errors.push(`${where}: vectorIndex.excludeSets must be a list of path patterns`);
      const ids = new Set();
      for (const x of v.samples || []) {
        if (!/^[a-z][a-z0-9-]*$/.test(x.id || "") || ids.has(x.id)) errors.push(`${where}: vectorIndex sample id ${JSON.stringify(x.id)} missing or repeated`);
        ids.add(x.id);
        if (!relPath(x.path)) errors.push(`${where}: bad vectorIndex sample path ${JSON.stringify(x.path)}`);
        if (x.pointer !== undefined && !/^\/\S*$/.test(x.pointer)) errors.push(`${where}: vectorIndex sample pointer must be a JSON pointer`);
      }
    }
  }
  if ((manifest.sources || []).filter((s) => s.vectorIndex).length > 1) errors.push("only one source may carry vectorIndex");
  return errors;
}

// ---------------------------------------------------------------------------------------------
// Fetch: one tarball per source at its pinned commit, cached by SHA.
// ---------------------------------------------------------------------------------------------
async function fetchSource(s) {
  const dir = join(CACHE, `${s.id}-${s.ref}`);
  if (existsSync(join(dir, ".complete"))) return dir;
  rmSync(dir, { recursive: true, force: true });
  mkdirSync(dir, { recursive: true });
  const url = `https://codeload.github.com/${s.repo}/tar.gz/${s.ref}`;
  const res = await fetch(url);
  if (!res.ok) fail(`${url}: HTTP ${res.status}`);
  const tgz = join(CACHE, `${s.id}-${s.ref}.tar.gz`);
  writeFileSync(tgz, Buffer.from(await res.arrayBuffer()));
  // GitHub names the top directory <name>-<sha>; strip it. The listing is checked first so an
  // archive whose top directory is not that commit is refused rather than unpacked.
  const top = `${s.repo.split("/")[1]}-${s.ref}/`;
  const listing = execFileSync("tar", ["-tzf", tgz], { maxBuffer: 1 << 28 }).toString().split("\n").filter(Boolean);
  const bad = listing.find((p) => !p.startsWith(top) || p.split("/").includes(".."));
  if (bad) fail(`${url}: unexpected archive entry ${JSON.stringify(bad)} (want everything under ${top})`);
  execFileSync("tar", ["-xzf", tgz, "-C", dir, "--strip-components=1"]);
  rmSync(tgz);
  writeFileSync(join(dir, ".complete"), s.ref + "\n");
  return dir;
}

function walk(dir, base = dir) {
  const out = [];
  for (const name of readdirSync(dir)) {
    const p = join(dir, name);
    const st = statSync(p);
    if (st.isDirectory()) out.push(...walk(p, base));
    else out.push(relative(base, p).split("\\").join("/"));
  }
  return out;
}

// ---------------------------------------------------------------------------------------------
// Transform helpers
// ---------------------------------------------------------------------------------------------
const blobUrl = (s, path) => `https://github.com/${s.repo}/blob/${s.ref}/${path}`;
// Where an edit belongs: the file on the source repository's default branch (then bump the pin).
const editUrl = (s, path) => `https://github.com/${s.repo}/blob/HEAD/${path}`;
const treeUrl = (s, path) => `https://github.com/${s.repo}/tree/${s.ref}/${path}`;

function firstHeading(md) {
  const m = md.match(/^#\s+(.+?)\s*$/m);
  return m ? m[1].replace(/\s*\{#[^}]*\}\s*$/, "").trim() : null;
}

function yamlString(s) {
  return typeof s === "boolean" ? String(s) : JSON.stringify(s);
}

function frontMatter(fields) {
  return ["---", ...Object.entries(fields).map(([k, v]) => `${k}: ${yamlString(v)}`), "---", ""].join("\n");
}

function banner(s, path) {
  return `> Rendered from [\`${path}\`](${blobUrl(s, path)}) in \`${s.repo}\` at commit \`${s.ref}\`. ` +
    `The repository is the source of record; this page changes only when the site's pinned commit does.\n`;
}

// Rewrite relative links: to another pulled page -> its site route; anything else -> GitHub at the
// pinned commit. Absolute URLs, mailto: and in-page anchors are left alone. Code spans and fenced
// blocks are not touched.
function rewriteLinks(md, s, srcPath, routeOf, srcFiles) {
  const fenced = md.split(/(^```[\s\S]*?^```\s*$|^~~~[\s\S]*?^~~~\s*$)/m);
  return fenced
    .map((chunk, i) => {
      if (i % 2 === 1) return chunk;
      return chunk.replace(/(!?\[[^\]\n]*\]\()([^)\s]+)((?:\s+"[^"]*")?\))/g, (all, pre, href, post) => {
        if (/^(?:[a-z][a-z0-9+.-]*:|#|\/\/)/i.test(href)) return all;
        const [pathPart, hash = ""] = href.split("#");
        const target = posix.normalize(posix.join(posix.dirname(srcPath), decodeURI(pathPart)));
        if (target.startsWith("..")) return all;
        const route = routeOf.get(target);  // site-absolute (see mdx-components.tsx)
        if (route && !pre.startsWith("!")) return `${pre}${route}${hash ? "#" + hash : ""}${post}`;
        const isDir = !srcFiles.has(target) && [...srcFiles].some((f) => f.startsWith(target + "/"));
        const url = isDir ? treeUrl(s, target) : blobUrl(s, target);
        return `${pre}${url}${hash ? "#" + hash : ""}${post}`;
      });
    })
    .join("");
}

// kramdown-rfc source -> CommonMark. The draft text is untouched; only the authoring syntax that
// kramdown-rfc expands at render time is expanded here.
const BCP14 =
  'The key words "MUST", "MUST NOT", "REQUIRED", "SHALL", "SHALL NOT", "SHOULD", "SHOULD NOT", ' +
  '"RECOMMENDED", "NOT RECOMMENDED", "MAY", and "OPTIONAL" in this document are to be interpreted as ' +
  "described in BCP 14 [RFC2119] [RFC8174] when, and only when, they appear in all capitals, as shown here.";

function refUrl(key) {
  let m = key.match(/^RFC0*(\d+)$/i);
  if (m) return `https://www.rfc-editor.org/rfc/rfc${m[1]}`;
  m = key.match(/^I-D\.(.+)$/);
  if (m) return `https://datatracker.ietf.org/doc/draft-${m[1]}/`;
  m = key.match(/^BCP0*(\d+)$/i);
  if (m) return `https://www.rfc-editor.org/info/bcp${m[1]}`;
  return null;
}

function parseKramdownFrontMatter(yaml) {
  // Only what the page needs: scalar title/docname/date, author names, and the reference keys.
  const get = (k) => {
    const m = yaml.match(new RegExp(`^${k}:\\s*"?(.*?)"?\\s*$`, "m"));
    return m ? m[1] : null;
  };
  const authors = [...yaml.matchAll(/^\s+-?\s*name:\s*(.+?)\s*$/gm)];
  const section = (name) => {
    const m = yaml.match(new RegExp(`^${name}:\\s*\\n((?:[ \\t]+.*\\n?|\\s*\\n)*)`, "m"));
    if (!m) return [];
    return [...m[1].matchAll(/^ {2}([A-Za-z0-9.@_-]+):/gm)].map((x) => x[1]);
  };
  // author names are only the ones under author:, not those inside reference entries
  const authorBlock = yaml.match(/^author:\s*\n((?:[ \t]+.*\n?)*)/m);
  const names = authorBlock ? [...authorBlock[1].matchAll(/^\s+name:\s*(.+?)\s*$/gm)].map((m) => m[1]) : [];
  void authors;
  return {
    title: get("title"),
    docname: get("docname"),
    date: get("date"),
    authors: names,
    normative: section("normative"),
    informative: section("informative"),
  };
}

export function transformDraft(raw, ctx) {
  // Front matter ends at the next "---" line; kramdown-rfc also lets "--- abstract" close it.
  const m = raw.replace(/\r\n/g, "\n").match(/^---\n([\s\S]*?)\n(---(?:[ \t]+\S.*)?)\n([\s\S]*)$/);
  if (!m) throw new Error(`${ctx.path}: no kramdown-rfc front matter`);
  const fm = parseKramdownFrontMatter(m[1]);
  let body = (m[2] === "---" ? "" : m[2] + "\n") + m[3];
  // section anchors: "# Heading {#anchor}" -> remember the heading text for {{anchor}} references
  const anchors = new Map();
  for (const h of body.matchAll(/^#+\s+(.+?)\s*\{#([A-Za-z0-9_-]+)\}\s*$/gm)) anchors.set(h[2], h[1].trim());
  const cite = (key, bare = false) => {
    if (anchors.has(key)) return `[${anchors.get(key)}](#${key})`;
    const url = refUrl(key);
    const label = bare ? key : `[${key}]`;
    return url ? `[${label}](${url})` : label;
  };
  const fences = body.split(/(^```[\s\S]*?^```\s*$|^~~~[\s\S]*?^~~~\s*$)/m);
  body = fences
    .map((chunk, i) => {
      if (i % 2 === 1) return chunk;
      return chunk
        // heading levels first: kramdown-rfc "#" is a top-level section; the page title is the only h1
        .replace(/^(#+)(\s)/gm, "#$1$2")
        // kramdown heading ids "{#x}" -> Nextra's "[#x]"
        .replace(/^(#+\s.*?)\s*\{#([A-Za-z0-9_-]+)\}\s*$/gm, "$1 [#$2]")
        .replace(/^---\s+abstract\s*$/m, "## Abstract")
        .replace(/^---\s+note_(\S+)\s*$/gm, (_, n) => `## ${n.replace(/_/g, " ")}`)
        .replace(/^---\s+(middle|back)\s*$/gm, "")
        .replace(/^\{::boilerplate\s+bcp14(?:-tagged)?\}\s*$/gm, BCP14)
        .replace(/^\{::[^}]*\}\s*$/gm, "")
        .replace(/^\{:[^}]*\}\s*$/gm, "")
        .replace(/\{:[^}\n]*\}/g, "")
        .replace(/\{\{([^}\n]+)\}\}/g, (all, inner) => {
          // {{KEY}}, {{!KEY}} / {{?KEY}} (normative / informative), {{-KEY}} (no brackets),
          // {{Section N of KEY}}, {{KEY, Section N}}
          let m = inner.match(/^(Section|Appendix)\s+([\w.]+)\s+of\s+(\S+)$/);
          if (m) return `${m[1]} ${m[2]} of ${cite(m[3])}`;
          m = inner.match(/^(\S+?),\s*(Section|Appendix)\s+([\w.]+)$/);
          if (m) return `${cite(m[1])}, ${m[2]} ${m[3]}`;
          m = inner.match(/^([!?-]?)(\S+)$/);
          if (m) return cite(m[2], m[1] === "-");
          return all;
        });
    })
    .join("");
  const refs = (label, keys) =>
    keys.length
      ? `\n## ${label}\n\n` + keys.map((k) => (refUrl(k) ? `- [${k}](${refUrl(k)})` : `- ${k}`)).join("\n") + "\n"
      : "";
  const dt = ctx.datatracker[ctx.base];
  const rev = ctx.rev;
  const posted = dt && dt.rev;
  if (ctx.isLatest && posted && posted > rev)
    throw new Error(`${ctx.base}: the Datatracker has -${posted} but the source only -${rev}; this repository is not its source of record (exclude it in docs-sources.json)`);
  const meta = [
    `**${fm.docname || ctx.base + "-" + rev}**`,
    fm.date ? `dated ${fm.date}` : null,
    fm.authors.length ? `by ${fm.authors.join(", ")}` : null,
  ]
    .filter(Boolean)
    .join(" · ");
  const status = [
    `An individual Internet-Draft, not adopted by an IETF working group. The canonical copy is on the [IETF Datatracker](https://datatracker.ietf.org/doc/${ctx.base}/${ctx.isLatest ? "" : rev + "/"}).`,
    !posted ? "The Datatracker snapshot this build read does not list it yet." : null,
    posted && posted !== rev
      ? `The Datatracker's current revision is -${posted}; this page renders -${rev} from the repository.`
      : null,
    !ctx.isLatest ? `This is an older revision. The latest is [-${ctx.latestRev}](${SITE.basePath}/drafts/${ctx.base}).` : null,
  ]
    .filter(Boolean)
    .join(" ");
  const title = fm.title || ctx.base;
  return (
    // Older revisions stay out of search: the latest revision answers a query, the archive repeats it.
    frontMatter({ title, sidebarTitle: ctx.sidebarTitle, description: `${ctx.base}-${rev}: ${title}`, editUrl: editUrl(ctx.source, ctx.path), ...(ctx.isLatest ? {} : { searchable: false }) }) +
    `# ${title}\n\n${meta}\n\n${status}\n\n` +
    banner(ctx.source, ctx.path) +
    "\n" +
    body.trim() +
    "\n" +
    refs("Normative References", fm.normative) +
    refs("Informative References", fm.informative)
  );
}

export function transformMarkdown(raw, ctx) {
  const title = firstHeading(raw) || ctx.path.split("/").pop().replace(/\.md$/, "");
  let body = rewriteLinks(raw, ctx.source, ctx.path, ctx.routeOf, ctx.srcFiles).replace(
    /^(#+\s.*?)\s*\{#([A-Za-z0-9_-]+)\}\s*$/gm,
    "$1 [#$2]",
  );
  // the banner goes right under the page's own h1 (or first, if it has none)
  const h1 = body.match(/^#\s+.+$/m);
  body = h1
    ? body.slice(0, h1.index + h1[0].length) + "\n\n" + banner(ctx.source, ctx.path) + body.slice(h1.index + h1[0].length)
    : `# ${title}\n\n${banner(ctx.source, ctx.path)}\n${body}`;
  return frontMatter({ title, sidebarTitle: title, editUrl: editUrl(ctx.source, ctx.path) }) + body;
}

// ---------------------------------------------------------------------------------------------
// Main
// ---------------------------------------------------------------------------------------------
async function main() {
  const manifest = JSON.parse(readFileSync(MANIFEST, "utf8"));
  const errors = validateManifest(manifest, SITE.sourceAllowlist || []);
  if (errors.length) fail("manifest invalid:\n  " + errors.join("\n  "));
  if (args.includes("--check-only")) {
    console.log(`pull-sources: manifest ok (${manifest.sources.length} source(s), every ref a full SHA)`);
    return;
  }
  const datatracker = existsSync(DATATRACKER) ? JSON.parse(readFileSync(DATATRACKER, "utf8")).drafts || {} : {};
  const provenance = { manifest: relative(ROOT, MANIFEST), pages: [], inputs: [] };
  mkdirSync(CACHE, { recursive: true });
  // --out exists even when no page is pulled, so a caller that scans it (the CI scans) finds a directory.
  mkdirSync(OUT, { recursive: true });
  // Mounts that were pulled once and are retired: their directories may linger in a checkout that built
  // before, and Next would build them again, so they go first.
  for (const r of manifest.retiredMounts || []) rmSync(join(OUT, r), { recursive: true, force: true });

  for (const s of manifest.sources) {
    const dir = await fetchSource(s);
    const srcFiles = new Set(walk(dir));
    // Pass 1: decide every page's route, so links between pulled pages resolve.
    const plan = [];
    for (const m of s.mounts) {
      rmSync(join(OUT, m.to), { recursive: true, force: true });
      const prefix = m.from ? m.from.replace(/\/$/, "") + "/" : "";
      const exclude = (m.exclude || []).map((r) => new RegExp(r));
      const files = [...srcFiles]
        .filter((f) => f.startsWith(prefix) && f.endsWith(".md"))
        .filter((f) => !exclude.some((r) => r.test(f.slice(prefix.length))));
      if (m.kind === "drafts") {
        const byBase = new Map();
        for (const f of files) {
          const mm = f.slice(prefix.length).match(/^(draft-[a-z0-9-]+?)-(\d\d)\.md$/);
          if (!mm) continue;
          if (!byBase.has(mm[1])) byBase.set(mm[1], []);
          byBase.get(mm[1]).push({ f, rev: mm[2] });
        }
        for (const [base, revs] of [...byBase].sort()) {
          revs.sort((a, b) => a.rev.localeCompare(b.rev));
          const latest = revs[revs.length - 1].rev;
          for (const { f, rev } of revs) {
            const isLatest = rev === latest;
            const out = isLatest ? `${m.to}/${base}.md` : `${m.to}/archive/${base}-${rev}.md`;
            plan.push({ kind: "drafts", f, out, base, rev, isLatest, latestRev: latest });
          }
        }
      } else {
        for (const f of files) {
          let rel = f.slice(prefix.length);
          rel = rel.replace(/(^|\/)README\.md$/i, "$1index.md");
          plan.push({ kind: "markdown", f, out: `${m.to}/${rel}` });
        }
      }
    }
    const routeOf = new Map(plan.map((p) => [p.f, SITE.basePath + "/" + p.out.replace(/(\/index)?\.md$/, "")]));

    // Pass 2: write the pages.
    for (const p of plan) {
      const raw = readFileSync(join(dir, p.f), "utf8");
      const ctx = { source: s, path: p.f, routeOf, srcFiles, datatracker, ...p };
      let text;
      if (p.kind === "drafts") {
        ctx.sidebarTitle = p.isLatest ? `${p.base.replace(/^draft-/, "")} (-${p.rev})` : `${p.base.replace(/^draft-/, "")}-${p.rev}`;
        text = transformDraft(raw, ctx);
      } else {
        text = transformMarkdown(raw, ctx);
      }
      const dest = join(OUT, p.out);
      mkdirSync(dirname(dest), { recursive: true });
      writeFileSync(dest, text);
      p.title = ctx.sidebarTitle || JSON.parse(text.match(/^title:\s*(".*")$/m)[1]);
      provenance.pages.push({
        route: "/" + p.out.replace(/(\/index)?\.md$/, ""),
        file: relative(ROOT, dest),
        repo: s.repo,
        ref: s.ref,
        path: p.f,
        title: (text.match(/^title:\s*(".*")$/m) || [])[1] ? JSON.parse(text.match(/^title:\s*(".*")$/m)[1]) : p.f,
      });
    }

    // The conformance page's tables and excerpts (components/conformance.tsx reads them).
    if (s.vectorIndex) {
      const draftRoutes = new Map(
        plan.filter((p) => p.kind === "drafts").map((p) => [`${p.base}-${p.rev}`, routeOf.get(p.f)]),
      );
      const data = buildVectorIndex({ dir, source: s, cfg: s.vectorIndex, routeOf, draftRoutes, srcFiles, companySpecs: existsSync(REDIRECTS) ? JSON.parse(readFileSync(REDIRECTS, "utf8")).companySpecs || [] : [] });
      writeFileSync(join(CACHE, "conformance.json"), JSON.stringify(data, null, 2) + "\n");
      for (const path of [s.vectorIndex.index, s.vectorIndex.sets, ...s.vectorIndex.samples.map((x) => x.path)])
        provenance.inputs.push({ route: "/" + s.vectorIndex.page, repo: s.repo, ref: s.ref, path });
      console.log(`pull-sources: ${data.total.sets} vector set(s), ${data.total.cases} case(s), ${data.samples.length} excerpt(s) -> .sources/conformance.json`);
    }

    // Sidebar order and labels for each mount.
    for (const m of s.mounts) {
      writeMeta(join(OUT, m.to), m, plan.filter((p) => p.out.startsWith(m.to + "/")));
    }
  }
  writeFileSync(join(CACHE, "provenance.json"), JSON.stringify(provenance, null, 2) + "\n");
  console.log(`pull-sources: ${provenance.pages.length} page(s) from ${manifest.sources.length} source(s) -> ${relative(ROOT, OUT)}/`);
}

// _meta.js per directory: drafts first by name with the archive folder last; other mounts keep
// the filesystem order Nextra would use, with index first.
function writeMeta(dir, mount, pages) {
  const dirs = new Map();
  for (const p of pages) {
    const rel = p.out.slice(mount.to.length + 1);
    const d = posix.dirname(rel);
    if (!dirs.has(d)) dirs.set(d, []);
    dirs.get(d).push([posix.basename(rel, ".md"), p.title]);
    // make sure parent directories get a _meta too
    let up = posix.dirname(d);
    while (d !== "." && !dirs.has(up)) {
      dirs.set(up, []);
      if (up === ".") break;
      up = posix.dirname(up);
    }
  }
  for (const [d, names] of dirs) {
    const subdirs = [...dirs.keys()].filter((x) => x !== d && posix.dirname(x) === d).map((x) => posix.basename(x));
    const entries = {};
    const idx = names.find(([n]) => n === "index");
    if (idx) entries.index = idx[1];
    for (const [n, t] of names.sort((a, b) => a[0].localeCompare(b[0]))) if (n !== "index") entries[n] = t;
    for (const sd of subdirs.sort()) entries[sd] = mount.kind === "drafts" && sd === "archive" ? "Archive: older revisions" : sd;
    const body = Object.entries(entries)
      .map(([k, v]) => `  ${JSON.stringify(k)}: ${JSON.stringify(v)},`)
      .join("\n");
    const target = join(dir, d === "." ? "" : d, "_meta.js");
    mkdirSync(dirname(target), { recursive: true });
    writeFileSync(target, `// Generated by scripts/pull-sources.mjs. Do not edit.\nexport default {\n${body}\n};\n`);
  }
}

if (import.meta.url === `file://${process.argv[1]}`) {
  main().catch((e) => fail(e.stack || String(e)));
}
