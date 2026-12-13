// SPDX-License-Identifier: Apache-2.0
// The conformance page's data: a source's vector index (VECTORS.md), its set-to-test map
// (scripts/vector_sets.json) and a few vector excerpts, read from the source at its pinned commit
// and written to .sources/conformance.json for components/conformance.tsx. Nothing here is typed by
// hand: every table cell, command and excerpt is the source's own text.
//
// Node builtins only (pull-sources.mjs runs from the trusted base branch in CI).
import { readFileSync } from "node:fs";
import { join, posix } from "node:path";

// The page groups sets by the first verb in their row; request and respond share a group.
export const VERB_GROUPS = [
  ["record", ["record"]],
  ["request and respond", ["request", "respond"]],
  ["verify", ["verify"]],
  ["evaluate", ["evaluate"]],
  ["pack", ["pack"]],
  ["report", ["report"]],
];
export const LANGUAGES = [
  ["python", "Python"],
  ["ts", "TypeScript"],
  ["go", "Go"],
  ["rust", "Rust"],
];
const SET_HEADER = ["Set", "Owning specification", "Verbs", "Cases"];

// ---------------------------------------------------------------------------------------------
// Markdown, only as much as VECTORS.md uses: ## sections, paragraphs, pipe tables, fenced code,
// and inline code, links and bold.
// ---------------------------------------------------------------------------------------------
export function parseBlocks(md) {
  const lines = md.replace(/\r\n/g, "\n").split("\n");
  const sections = [{ heading: null, blocks: [] }];
  let i = 0;
  const cells = (l) => l.trim().replace(/^\|/, "").replace(/\|$/, "").split("|").map((c) => c.trim());
  while (i < lines.length) {
    const l = lines[i];
    if (/^#\s/.test(l) || /^<!--.*-->\s*$/.test(l) || !l.trim()) {
      i++;
    } else if (/^##\s/.test(l)) {
      sections.push({ heading: l.replace(/^##\s+/, "").trim(), blocks: [] });
      i++;
    } else if (/^```/.test(l)) {
      const lang = l.slice(3).trim();
      const body = [];
      for (i++; i < lines.length && !/^```/.test(lines[i]); i++) body.push(lines[i]);
      i++;
      sections.at(-1).blocks.push({ type: "code", lang, text: body.join("\n") });
    } else if (/^\|/.test(l)) {
      const rows = [];
      for (; i < lines.length && /^\|/.test(lines[i]); i++) rows.push(cells(lines[i]));
      const [head, sep, ...body] = rows;
      if (!sep || !sep.every((c) => /^:?-+:?$/.test(c))) throw new Error(`table without a separator row: ${l}`);
      sections.at(-1).blocks.push({ type: "table", head, rows: body });
    } else {
      const para = [];
      for (; i < lines.length && lines[i].trim() && !/^(#|\||```)/.test(lines[i]); i++) para.push(lines[i].trim());
      sections.at(-1).blocks.push({ type: "p", text: para.join(" ") });
    }
  }
  return sections;
}

// Inline markdown -> tokens [{t:"text"|"code"|"strong", v, href?}]. `resolve` maps a relative
// link target or a code span to a URL (or null).
export function inline(text, resolve) {
  const out = [];
  const re = /`([^`]+)`|\[([^\]]+)\]\(([^)\s]+)\)|\*\*([^*]+)\*\*/g;
  let last = 0;
  for (const m of text.matchAll(re)) {
    if (m.index > last) out.push({ t: "text", v: text.slice(last, m.index) });
    if (m[1] !== undefined) {
      const href = resolve.code(m[1]);
      out.push(href ? { t: "code", v: m[1], href } : { t: "code", v: m[1] });
    } else if (m[2] !== undefined) {
      const inner = inline(m[2], resolve);
      out.push({ t: "link", href: resolve.link(m[3]), v: inner });
    } else {
      out.push({ t: "strong", v: inline(m[4], resolve) });
    }
    last = m.index + m[0].length;
  }
  if (last < text.length) out.push({ t: "text", v: text.slice(last) });
  return out;
}

// ---------------------------------------------------------------------------------------------
// A verbatim excerpt: the whole lines of the file that hold the JSON value at `pointer`, so the
// excerpt is a byte-for-byte substring of the file and can be linked as #Lstart-Lend.
// ---------------------------------------------------------------------------------------------
export function jsonValueSpan(text, pointer) {
  const path = pointer === "" ? [] : pointer.replace(/^\//, "").split("/").map((p) => p.replace(/~1/g, "/").replace(/~0/g, "~"));
  let i = 0;
  const ws = () => {
    while (/\s/.test(text[i])) i++;
  };
  const skipString = () => {
    for (i++; text[i] !== '"'; i++) if (text[i] === "\\") i++;
    i++;
  };
  const readString = () => {
    const s = i;
    skipString();
    return JSON.parse(text.slice(s, i));
  };
  const skipValue = () => {
    ws();
    if (text[i] === '"') return skipString();
    if (text[i] === "{" || text[i] === "[") {
      let depth = 0;
      for (; i < text.length; i++) {
        const c = text[i];
        if (c === '"') {
          skipString();
          i--;
        } else if (c === "{" || c === "[") depth++;
        else if (c === "}" || c === "]") {
          depth--;
          if (depth === 0) {
            i++;
            return;
          }
        }
      }
      throw new Error("unterminated JSON value");
    }
    while (i < text.length && !/[\s,}\]]/.test(text[i])) i++;
  };
  ws();
  for (const key of path) {
    const open = text[i];
    if (open !== "{" && open !== "[") throw new Error(`${pointer}: ${key} is not inside an object or array`);
    i++;
    let found = false;
    for (let n = 0; ; n++) {
      ws();
      if (text[i] === "}" || text[i] === "]") break;
      let k = String(n);
      if (open === "{") {
        k = readString();
        ws();
        i++; // ':'
      }
      ws();
      if (k === key) {
        found = true;
        break;
      }
      skipValue();
      ws();
      if (text[i] === ",") i++;
    }
    if (!found) throw new Error(`${pointer}: no member ${JSON.stringify(key)}`);
  }
  ws();
  const start = i;
  skipValue();
  const end = i;
  const lineStart = text.lastIndexOf("\n", start - 1) + 1;
  let lineEnd = text.indexOf("\n", end);
  if (lineEnd < 0) lineEnd = text.length;
  const before = text.slice(0, lineStart);
  const first = before.split("\n").length;
  const excerpt = text.slice(lineStart, lineEnd);
  return { text: excerpt, first, last: first + excerpt.split("\n").length - 1, value: JSON.parse(text.slice(start, end)) };
}

// ---------------------------------------------------------------------------------------------
// Build
// ---------------------------------------------------------------------------------------------
export function buildVectorIndex({ dir, source, cfg, routeOf, draftRoutes, srcFiles, companySpecs = [] }) {
  const blob = (p) => `https://github.com/${source.repo}/blob/${source.ref}/${p}`;
  const tree = (p) => `https://github.com/${source.repo}/tree/${source.ref}/${p}`;
  const indexDir = posix.dirname(cfg.index) === "." ? "" : posix.dirname(cfg.index);
  const repoUrl = (p) => {
    const clean = p.replace(/\/$/, "");
    if (srcFiles.has(clean)) return blob(clean);
    if ([...srcFiles].some((f) => f.startsWith(clean + "/"))) return tree(clean);
    return null;
  };
  // a site page for a pulled file or draft revision, else the file at the pinned commit
  const target = (p) => {
    const [path, hash] = p.split("#");
    if (routeOf.has(path)) return routeOf.get(path) + (hash ? "#" + hash : "");
    return repoUrl(path);
  };
  const resolve = {
    link: (href) => {
      if (/^(?:[a-z][a-z0-9+.-]*:|#|\/\/)/i.test(href)) return href;
      const p = posix.normalize(posix.join(indexDir, href));
      const url = target(p);
      if (!url) throw new Error(`${cfg.index}: link ${href} names no file at ${source.ref}`);
      return url;
    },
    code: (v) => {
      const draft = v.match(/^(draft-[a-z0-9-]+?-\d\d)(?:#.*)?$/);
      if (draft) return draftRoutes.get(draft[1]) || null;
      if (/^(spec|vectors|scripts|schemas)\/\S+$/.test(v) || /^[a-z0-9-]+-vectors\/$/.test(v)) return target(v);
      return null;
    },
  };
  const md = readFileSync(join(dir, cfg.index), "utf8");
  const sections = parseBlocks(md);
  const map = JSON.parse(readFileSync(join(dir, cfg.sets), "utf8"));
  delete map._comment;

  // Sets of specs outside the proposal (docs-sources.json vectorIndex.excludeSets, path regexes) are left
  // off the page: no row, no link, no count.
  const excluded = (path) => (cfg.excludeSets || []).some((re) => new RegExp(re).test(path));
  for (const k of Object.keys(map)) if (excluded(k)) delete map[k];
  const sets = [];
  const notes = [];
  for (const sec of sections) {
    let isSetSection = false;
    for (const b of sec.blocks) {
      if (b.type !== "table" || b.head.join("|") !== SET_HEADER.join("|")) continue;
      isSetSection = true;
      for (const [set, spec, verbs, cases] of b.rows) {
        const path = set.match(/^`([^`]+)`$/)?.[1];
        if (!path) throw new Error(`${cfg.index}: set cell ${set} is not one code span`);
        if (excluded(path) || companySpecs.some((n) => spec.includes(n))) {
          delete map[path];
          continue;
        }
        if (!/^\d+$/.test(cases)) throw new Error(`${cfg.index}: ${path}: case count ${cases} is not a number`);
        const verbList = verbs.split(",").map((v) => v.trim());
        const group = VERB_GROUPS.find(([, vs]) => vs.includes(verbList[0]));
        if (!group) throw new Error(`${cfg.index}: ${path}: first verb ${verbList[0]} has no group`);
        const tests = map[path] || {};
        sets.push({
          path,
          href: repoUrl(path),
          section: sec.heading,
          group: group[0],
          spec: inline(spec, resolve),
          verbs: verbList,
          cases: Number(cases),
          languages: LANGUAGES.filter(([k]) => (tests[k] || []).length).map(([k]) => k),
        });
      }
    }
    if (isSetSection) for (const b of sec.blocks) if (b.type === "p") notes.push(inline(b.text, resolve));
  }
  const seen = new Set();
  for (const s of sets) {
    if (seen.has(s.path)) throw new Error(`${cfg.index}: set ${s.path} listed twice`);
    seen.add(s.path);
    if (!s.href) throw new Error(`${cfg.index}: set ${s.path} is not in ${source.repo} at ${source.ref}`);
  }
  for (const k of Object.keys(map)) if (!seen.has(k)) throw new Error(`${cfg.sets}: ${k} has no row in ${cfg.index}`);

  const blocksOf = (heading) => {
    const sec = sections.find((s) => s.heading === heading);
    if (!sec) throw new Error(`${cfg.index}: no section "${heading}"`);
    return sec.blocks.map((b) =>
      b.type === "p"
        ? { type: "p", v: inline(b.text, resolve) }
        : b.type === "table"
          ? { type: "table", head: b.head.map((c) => inline(c, resolve)), rows: b.rows.map((r) => r.map((c) => inline(c, resolve))) }
          : b,
    );
  };
  const commands = sections
    .find((s) => s.heading === cfg.runSection)
    .blocks.find((b) => b.type === "table" && b.head[0] === "Language")
    .rows.map(([language, cmd]) => ({ language, command: cmd.match(/^`([^`]+)`$/)[1] }));

  const samples = cfg.samples.map((x) => {
    const text = readFileSync(join(dir, x.path), "utf8");
    const span = jsonValueSpan(text, x.pointer || "");
    // the case this excerpt belongs to, named in the file's own words
    const caseMatch = (x.pointer || "").match(/^(\/cases\/\d+)\//);
    const kase = caseMatch ? jsonValueSpan(text, caseMatch[1]).value : null;
    return {
      id: x.id,
      path: x.path,
      pointer: x.pointer || "",
      href: `${blob(x.path)}#L${span.first}-L${span.last}`,
      lines: [span.first, span.last],
      case: kase ? { id: kase.id, about: kase.title || kase.description || null } : null,
      text: span.text,
    };
  });

  return {
    repo: source.repo,
    ref: source.ref,
    index: { path: cfg.index, href: blob(cfg.index) },
    sets_map: { path: cfg.sets, href: blob(cfg.sets) },
    intro: sections[0].blocks.filter((b) => b.type === "p").map((b) => inline(b.text, resolve)),
    run: blocksOf(cfg.runSection),
    commands,
    groups: VERB_GROUPS.map(([name]) => name),
    languages: LANGUAGES,
    sets,
    notes,
    total: { sets: sets.length, cases: sets.reduce((n, s) => n + s.cases, 0) },
    samples,
  };
}
