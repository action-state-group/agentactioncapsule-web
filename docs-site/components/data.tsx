// SPDX-License-Identifier: Apache-2.0
// Tables generated from this repository's data files at build time, never typed into a page:
//   data/specifications.json  drafts, vectors and implementations (hand-kept)
//   data/datatracker.json     revision, title and status, read from the IETF Datatracker by
//                             tools/build_docs.py (refreshed online, reused with --offline)
//   data/witnesses.json       a copy of capsule-evidence's witnesses.json (tools/check_witness_directory.py)
// Ports of spec_rows_html, impl_rows_html, cited_rows_html and witness_rows_html from the former
// generator, so the rendered rows are the same.
import specs from "../../data/specifications.json";
import dtSnap from "../../data/datatracker.json";
import witnessDir from "../../data/witnesses.json";

type Link = [string, string];
type Draft = { name: string | null; short: string; role: string; vectors: Link[]; impls: string[] };
// vector_run: a result stated as /docs/conformance#state says, citing the runner output.
type VectorRun = { at: string; rev: string; sets: string[]; output: string };
// source "none": no public source; the row's first link is its published vector run output.
type Impl = { id: string; name?: string; source?: "none"; language: string; what: string; links: Link[]; vector_run?: VectorRun; archived?: boolean };
type Posted = { rev: string; title: string; state: string | null; stream: string | null; expires: string; updated: string };
type Citer = { title: string; cites: Record<string, string> };

const DRAFTS = specs.drafts as Draft[];
const IMPLS = specs.implementations as Impl[];
const DT = dtSnap as unknown as {
  fetched: string;
  drafts: Record<string, Posted>;
  cited_by?: { fetched: string; citers: Record<string, Citer> };
};
const DT_DOC = "https://datatracker.ietf.org/doc/";
const CITE_RELS: Record<string, string> = { refnorm: "normative", refinfo: "informative" };

const posted = (d: Draft): Posted | undefined => (d.name ? DT.drafts[d.name] : undefined);
const repoName = (i: Impl) => (i.source === "none" ? i.name! : i.links[0][1].replace(/^https:\/\/github\.com\//, ""));
const liveImpls = () => IMPLS.filter((i) => !i.archived);

function draftStatus(dt: Posted) {
  const stream = dt.stream === null ? "individual" : `${dt.stream} stream`;
  return `${dt.state || ""} Internet-Draft, ${stream}; expires ${dt.expires}`;
}

function joinBr(nodes: React.ReactNode[]) {
  if (!nodes.length) return "—";
  return nodes.flatMap((n, i) => (i ? [<br key={`b${i}`} />, n] : [n]));
}

export function DatatrackerFetched() {
  return <>{DT.fetched}</>;
}

export function SpecDrafts() {
  const live = new Map(liveImpls().map((i) => [i.id, i]));
  return (
    <table className="t" id="spec-drafts">
      <thead>
        <tr>
          <th>Draft</th>
          <th>Revision</th>
          <th>Status</th>
          <th>Test vectors</th>
          <th>Implementations</th>
        </tr>
      </thead>
      <tbody>
        {DRAFTS.map((d) => {
          const dt = posted(d);
          const dep = d.role === "dependency" ? <span className="dep">dependency</span> : null;
          if (!dt)
            return (
              <tr key={d.short}>
                <th>
                  {d.short}
                  {dep && <> {dep}</>}
                </th>
                <td colSpan={4}>Not yet posted to the Datatracker.</td>
              </tr>
            );
          return (
            <tr key={d.short}>
              <th>
                {d.short}
                {dep && <> {dep}</>}
                <div className="dname">
                  <a className="ln" href={`${DT_DOC}${d.name}/`}>
                    {d.name}
                  </a>
                </div>
                <div className="dtitle">{dt.title}</div>
              </th>
              <td>
                <code>-{dt.rev}</code>
                <div className="dtitle">{dt.updated}</div>
              </td>
              <td>{draftStatus(dt)}</td>
              <td>
                {joinBr(
                  d.vectors.map(([label, u]) => (
                    <a key={u} className="ln" href={u}>
                      {label}
                    </a>
                  )),
                )}
              </td>
              <td>
                {joinBr(
                  d.impls
                    .filter((i) => live.has(i))
                    .map((i) => (
                      <a key={i} className="ln" href={`/docs/implementations#impl-${i}`}>
                        {repoName(live.get(i)!)}
                      </a>
                    )),
                )}
              </td>
            </tr>
          );
        })}
      </tbody>
    </table>
  );
}

const CITED = DT.cited_by || { fetched: DT.fetched, citers: {} };
const SHORT = new Map(DRAFTS.filter((d) => d.name).map((d) => [d.name as string, d.short]));

export function CitedByLead() {
  return (
    <>
      As of {CITED.fetched}, {Object.keys(CITED.citers).length} Internet-Drafts by other authors cite drafts in this
      family (read from the IETF Datatracker).
    </>
  );
}

export function CitedByFetched() {
  return <>{CITED.fetched}</>;
}

export function CitedBy() {
  return (
    <table className="t" id="spec-cited-by">
      <thead>
        <tr>
          <th>Citing draft</th>
          <th>Title</th>
          <th>Drafts in this family it cites</th>
        </tr>
      </thead>
      <tbody>
        {Object.keys(CITED.citers)
          .sort()
          .map((name) => {
            const c = CITED.citers[name];
            const cites = Object.entries(c.cites).sort(([a], [b]) =>
              (SHORT.get(a) || a) < (SHORT.get(b) || b) ? -1 : 1,
            );
            return (
              <tr key={name}>
                <th>
                  <div className="dname">
                    <a className="ln" href={`${DT_DOC}${name}/`}>
                      {name}
                    </a>
                  </div>
                </th>
                <td>{c.title}</td>
                <td>
                  {joinBr(
                    cites.map(([t, r]) => (
                      <span key={t}>
                        {SHORT.get(t) || t} <span className="dtitle">({CITE_RELS[r]})</span>
                      </span>
                    )),
                  )}
                </td>
              </tr>
            );
          })}
      </tbody>
    </table>
  );
}

function VectorRunLine({ run }: { run: VectorRun }) {
  return (
    <span className="impl-run">
      Vector sets run:{" "}
      {run.sets.map((x, n) => (
        <span key={x}>
          {n ? ", " : ""}
          <code>{x}</code>
        </span>
      ))}{" "}
      at agent-action-capsule <code>{run.at}</code>, <code>{run.rev}</code>.{" "}
      <a className="ln" href={run.output}>
        Runner output ↗
      </a>
    </span>
  );
}

export function Implementations() {
  const rows = liveImpls().sort((a, b) => (repoName(a).toLowerCase() < repoName(b).toLowerCase() ? -1 : 1));
  return (
    <table className="t" id="impls">
      <thead>
        <tr>
          <th>Implementation</th>
          <th>Language</th>
          <th>What it does</th>
          <th>Drafts</th>
          <th>Source</th>
        </tr>
      </thead>
      <tbody>
        {rows.map((i) => {
          const drafts = DRAFTS.filter((d) => d.impls.includes(i.id) && posted(d)).map((d) => d.short);
          return (
            <tr key={i.id} id={`impl-${i.id}`}>
              <th>
                {repoName(i)}
                {i.source === "none" ? <span className="impl-note">vector run output, no public source</span> : null}
              </th>
              <td>{i.language}</td>
              <td>
                {/* trusted repository data: data/specifications.json carries inline markup */}
                <span dangerouslySetInnerHTML={{ __html: i.what }} />
                {i.vector_run ? <VectorRunLine run={i.vector_run} /> : null}
              </td>
              <td>{drafts.join(", ") || "—"}</td>
              <td>
                {joinBr(
                  i.links.map(([label, u]) => (
                    <a key={u} className="ln" href={u}>
                      {label}
                      {u.startsWith("/") ? "" : " ↗"}
                    </a>
                  )),
                )}
              </td>
            </tr>
          );
        })}
      </tbody>
    </table>
  );
}

// A vector run another party published (data/specifications.json "runs"). The statement is the implementer's
// approved sentence and is rendered as plain text, exactly as written; the fields below it add no claim to it.
type Run = {
  implementer: string;
  statement: string;
  disclosure?: string;
  drafts: string[];
  vectors: Link[];
  commits: { repo: string; sha: string }[];
  record: Link[];
};
const RUNS = ((specs as unknown as { runs?: Run[] }).runs || []) as Run[];

// draft-name-NN -> its Datatracker page at that revision
const draftHref = (d: string) => `${DT_DOC}${d.replace(/-(\d\d)$/, "/$1/")}`;

function links(ls: Link[]) {
  return joinBr(
    ls.map(([label, u]) => (
      <a key={u} className="ln" href={u}>
        {label} ↗
      </a>
    )),
  );
}

export function Runs() {
  return (
    <ul className="runs" role="list">
      {RUNS.map((r, i) => (
        <li key={`${r.implementer}-${i}`} className="run">
          <p className="run-who">{r.implementer}</p>
          <p className="run-statement">{r.statement}</p>
          <dl>
            <dt>Drafts</dt>
            <dd>
              {joinBr(
                r.drafts.map((d) => (
                  <a key={d} className="ln" href={draftHref(d)}>
                    <code>{d}</code> ↗
                  </a>
                )),
              )}
            </dd>
            <dt>Vectors</dt>
            <dd>{links(r.vectors)}</dd>
            <dt>Commits</dt>
            <dd>
              {joinBr(
                r.commits.map((c) => (
                  <span key={c.sha}>
                    {c.repo} <code>{c.sha}</code>
                  </span>
                )),
              )}
            </dd>
            <dt>Record</dt>
            <dd>{links(r.record)}</dd>
          </dl>
          {r.disclosure ? <p className="run-disc">{`Disclosure: ${r.disclosure}`}</p> : null}
        </li>
      ))}
    </ul>
  );
}

export function ArchivedImplementations() {
  const rows = IMPLS.filter((i) => i.archived);
  return (
    <>
      {rows.map((i, n) => (
        <span key={i.id}>
          {n ? ", " : ""}
          <a className="ln" href={i.links[0][1]}>
            {repoName(i)}
          </a>
        </span>
      ))}
    </>
  );
}

type Witness = { name: string; endpoint: string; binding?: string; key_ids: string[]; since: string };
const BINDING_LABEL: Record<string, React.ReactNode> = {
  cll: (
    <>
      CLL <code>POST /checkpoints</code>
    </>
  ),
  rekor: (
    <>
      Rekor <code>dsse</code> entry
    </>
  ),
  scrapi: (
    <>
      SCRAPI <code>POST /entries</code>
    </>
  ),
};
const BINDING_GRADES: Record<string, React.ReactNode> = {
  cll: (
    <>
      the service&rsquo;s own label, if any: <code>countersigned-observed</code> or <code>mmr-verified</code>
    </>
  ),
  rekor: <code>countersigned-observed</code>,
  scrapi: (
    <>
      the receipt&rsquo;s own label, else <code>countersigned-observed</code>
    </>
  ),
};

export function Witnesses() {
  const rows = [...(witnessDir.witnesses as Witness[])].sort((a, b) => {
    const ka = a.name.toLocaleLowerCase(), kb = b.name.toLocaleLowerCase();
    return ka < kb ? -1 : ka > kb ? 1 : a.endpoint < b.endpoint ? -1 : 1;
  });
  return (
    <table className="t" id="witness-directory">
      <thead>
        <tr>
          <th>Name</th>
          <th>Endpoint</th>
          <th>Binding</th>
          <th>Receipt grades</th>
          <th>Key ids</th>
          <th>Since</th>
        </tr>
      </thead>
      <tbody>
        {rows.map((w) => {
          const binding = w.binding || "cll";
          return (
            <tr key={w.name + w.endpoint}>
              <th>{w.name}</th>
              <td>
                <a className="ln" href={w.endpoint}>
                  {w.endpoint}
                </a>
              </td>
              <td>{BINDING_LABEL[binding] ?? binding}</td>
              <td>{BINDING_GRADES[binding] ?? ""}</td>
              <td>{joinBr(w.key_ids.map((k) => <code key={k}>{k.slice(0, 16)}…</code>))}</td>
              <td>{w.since}</td>
            </tr>
          );
        })}
      </tbody>
    </table>
  );
}
