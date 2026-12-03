// SPDX-License-Identifier: Apache-2.0
// The conformance page's generated parts. Every table cell, command and excerpt comes from
// .sources/conformance.json, which scripts/pull-sources.mjs (scripts/vector-index.mjs) writes from the
// source pinned in docs-sources.json; nothing here is typed by hand.
import type { ReactNode } from "react";
import data from "../.sources/conformance.json";
import dtSnap from "../../data/datatracker.json";

type Tok = { t: "text" | "code" | "link" | "strong"; v: string | Tok[]; href?: string };
type Block = { type: "p"; v: Tok[] } | { type: "table"; head: Tok[][]; rows: Tok[][][] } | { type: "code"; lang: string; text: string };
type VSet = { path: string; href: string; group: string; spec: Tok[]; verbs: string[]; cases: number; languages: string[] };
type Sample = { id: string; path: string; pointer: string; href: string; lines: [number, number]; case: { id: string; about: string | null } | null; text: string };
type Data = {
  repo: string;
  ref: string;
  index: { path: string; href: string };
  sets_map: { path: string; href: string };
  intro: Tok[][];
  run: Block[];
  groups: string[];
  languages: [string, string][];
  sets: VSet[];
  notes: Tok[][];
  total: { sets: number; cases: number };
  samples: Sample[];
};
const D = data as unknown as Data;
const DT = (dtSnap as unknown as { drafts: Record<string, { rev: string; updated: string; title: string }> }).drafts;

// inLink: inside a link's text, where a code span's own link would nest one anchor in another
function Inline({ toks, inLink = false }: { toks: Tok[]; inLink?: boolean }): ReactNode {
  return toks.map((k, i) => {
    const inner = typeof k.v === "string" ? k.v : <Inline toks={k.v} inLink={inLink || k.t === "link"} />;
    if (k.t === "text") return inner;
    if (k.t === "strong") return <strong key={i}>{inner}</strong>;
    const external = k.href && !k.href.startsWith("/");
    if (k.t === "code")
      return k.href && !inLink ? (
        <a key={i} className="ln" href={k.href}>
          <code>{inner}</code>
        </a>
      ) : (
        <code key={i}>{inner}</code>
      );
    return (
      <a key={i} className="ln" href={k.href}>
        {inner}
        {external ? " ↗" : ""}
      </a>
    );
  });
}

const fmt = (n: number) => n.toLocaleString("en-US");

export function VectorSource() {
  return (
    <p className="src">
      Generated from{" "}
      <a className="ln" href={D.index.href}>
        <code>{D.index.path}</code> ↗
      </a>{" "}
      and{" "}
      <a className="ln" href={D.sets_map.href}>
        <code>{D.sets_map.path}</code> ↗
      </a>{" "}
      in <code>{D.repo}</code> at commit <code>{D.ref}</code>. The repository is the source of record; this page changes only when the
      site&apos;s pinned commit does.
    </p>
  );
}

export function VectorIntro() {
  return (
    <div className="gen">
      {D.intro.map((p, i) => (
        <p key={i}>
          <Inline toks={p} />
        </p>
      ))}
    </div>
  );
}

export function VectorTotals() {
  return (
    <>
      {fmt(D.total.sets)} sets, {fmt(D.total.cases)} cases
    </>
  );
}

export function VectorCommit() {
  return <code>{D.ref}</code>;
}

export function VectorSets({ group }: { group: string }) {
  if (!D.groups.includes(group)) throw new Error(`VectorSets: no group ${group}`);
  const rows = D.sets.filter((s) => s.group === group);
  const cases = rows.reduce((n, s) => n + s.cases, 0);
  return (
    <div className="tw">
      <table className="t vsets" data-group={group}>
        <caption>
          {rows.length} {rows.length === 1 ? "set" : "sets"}, {fmt(cases)} cases
        </caption>
        <thead>
          <tr>
            <th>Set</th>
            <th>Owning specification</th>
            <th>Verbs</th>
            <th className="num">Cases</th>
            <th>Tests in</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((s) => (
            <tr key={s.path}>
              <th>
                <a className="ln" href={s.href}>
                  <code>
                    {s.path.split(/(?<=\/)/).map((part, n) => (
                      <span key={n}>
                        {n ? <wbr /> : null}
                        {part}
                      </span>
                    ))}
                  </code>
                </a>
              </th>
              <td>
                <Inline toks={s.spec} />
              </td>
              <td>{s.verbs.join(", ")}</td>
              <td className="num">{fmt(s.cases)}</td>
              <td>{s.languages.length ? D.languages.filter(([k]) => s.languages.includes(k)).map(([, n]) => n).join(", ") : "none"}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function VectorNotes() {
  return (
    <div className="gen">
      {D.notes.map((p, i) => (
        <p key={i}>
          <Inline toks={p} />
        </p>
      ))}
    </div>
  );
}

function BlockView({ b }: { b: Block }) {
  if (b.type === "p")
    return (
      <p>
        <Inline toks={b.v} />
      </p>
    );
  if (b.type === "code")
    return (
      <pre className="vsample">
        <code>{b.text}</code>
      </pre>
    );
  return (
    <div className="tw">
      <table className="t">
        <thead>
          <tr>
            {b.head.map((c, i) => (
              <th key={i}>
                <Inline toks={c} />
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {b.rows.map((r, i) => (
            <tr key={i}>
              {r.map((c, j) => (
                <td key={j}>
                  <Inline toks={c} />
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function VectorRun() {
  return (
    <div className="gen">
      {D.run.map((b, i) => (
        <BlockView key={i} b={b} />
      ))}
    </div>
  );
}

export function VectorSample({ id }: { id: string }) {
  const s = D.samples.find((x) => x.id === id);
  if (!s) throw new Error(`VectorSample: no sample ${id} in docs-sources.json`);
  return (
    <figure className="vfig" id={`sample-${s.id}`}>
      <figcaption>
        <a className="ln" href={s.href}>
          <code>{s.path}</code>, lines {s.lines[0]}–{s.lines[1]} ↗
        </a>
        {s.pointer ? (
          <>
            {" "}
            (the value at <code>{s.pointer}</code>)
          </>
        ) : (
          " (the whole file)"
        )}
        {s.case ? (
          <>
            , case <code>{s.case.id}</code>
            {s.case.about ? <>: {s.case.about}</> : null}
          </>
        ) : null}
      </figcaption>
      <pre className="vsample">
        <code>{s.text}</code>
      </pre>
    </figure>
  );
}

// The conformance Internet-Draft as the Datatracker lists it (data/datatracker.json), never a later text.
export function PostedDraft({ name }: { name: string }) {
  const d = DT[name];
  if (!d) throw new Error(`PostedDraft: ${name} is not in data/datatracker.json`);
  return (
    <>
      <a className="ln" href={`https://datatracker.ietf.org/doc/${name}/${d.rev}/`}>
        <code>
          {name}-{d.rev}
        </code>{" "}
        ↗
      </a>{" "}
      (<em>{d.title}</em>, as posted on the IETF Datatracker, dated {d.updated})
    </>
  );
}
