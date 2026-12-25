// SPDX-License-Identifier: Apache-2.0
// The five figures of the Adopter guide (content/guide/*.mdx), drawn inline in the docs figure
// style (app/styles.css ".fig svg": the site palette through CSS variables, so both themes work).
// Each figure has a wide drawing (viewBox 720 wide) and a narrow one (340 wide); the window width
// picks one (styles.css, svg.fw and svg.fn). Both carry the same aria-label; scripts/ai-outputs.mjs
// writes it once into the page's markdown twin.
import type { ReactNode } from "react";

type Mk = { k: string; a: string; m: string };

function Svg({ id, label, w, h, narrow, children }: { id: string; label: string; w: number; h: number; narrow?: boolean; children: (mk: Mk) => ReactNode }) {
  const p = `${id}-${narrow ? "n" : "w"}`;
  const marker = (name: string, cls: string) => (
    <marker id={`${p}-${name}`} viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
      <path className={cls} d="M0 0L10 5L0 10z" />
    </marker>
  );
  return (
    <svg className={narrow ? "fn" : "fw"} data-variant={narrow ? "narrow" : "wide"} viewBox={`0 0 ${w} ${h}`} role="img" aria-label={label}>
      <defs>
        {marker("k", "ah")}
        {marker("a", "aha")}
        {marker("m", "ahm")}
      </defs>
      {children({ k: `url(#${p}-k)`, a: `url(#${p}-a)`, m: `url(#${p}-m)` })}
    </svg>
  );
}

function Figure({ id, label, wide, narrow, caption }: { id: string; label: string; wide: [number, number, (mk: Mk) => ReactNode]; narrow: [number, number, (mk: Mk) => ReactNode]; caption: ReactNode }) {
  return (
    <figure className="fig gfig" id={id}>
      <div className="sc">
        <Svg id={id} label={label} w={wide[0]} h={wide[1]}>
          {wide[2]}
        </Svg>
        <Svg id={id} label={label} w={narrow[0]} h={narrow[1]} narrow>
          {narrow[2]}
        </Svg>
      </div>
      <figcaption>{caption}</figcaption>
    </figure>
  );
}

// A box, a line of text (c: classes; a: anchor, default middle) and a line (e, s: end and start markers).
const B = ({ c = "b", x, y, w, h, rx = 8 }: { c?: string; x: number; y: number; w: number; h: number; rx?: number }) => <rect className={c} x={x} y={y} width={w} height={h} rx={rx} />;
const T = ({ c, x, y, a = "middle", children }: { c?: string; x: number; y: number; a?: "start" | "middle" | "end"; children: ReactNode }) => (
  <text className={c} x={x} y={y} textAnchor={a}>
    {children}
  </text>
);
const L = ({ c = "l", d, e, s }: { c?: string; d: string; e?: string; s?: string }) => <path className={c} d={d} markerEnd={e} markerStart={s} />;

// ---------------------------------------------------------------------------------------------
// 1. Where the four verbs sit

export function FigVerbs() {
  return (
    <Figure
      id="fig-verbs"
      label="Inside your system, your agent seals each action into a log on your disk with one call, and your endpoint reads that log to sign a reply or a refusal. Three things leave your system: a checkpoint to a witness, which never gets a record; a bundle file to a reader's verifier, which runs offline; and a signed reply to another party that asks for records."
      caption="Where the four verbs sit. Three things leave your system: a checkpoint, a bundle and a signed reply."
      wide={[
        720,
        372,
        (mk) => (
          <>
            <B c="s" x={10} y={10} w={410} h={352} rx={12} />
            <T c="hd" x={26} y={36} a="start">Your system</T>
            <B x={26} y={74} w={150} h={62} />
            <T c="hd" x={101} y={100}>Your agent</T>
            <T c="mu sm" x={101} y={120}>one call per action</T>
            <L c="la" d="M176 105 H224" e={mk.a} />
            <T c="act sm" x={200} y={96}>seal</T>
            <B c="a" x={228} y={40} w={184} h={130} />
            <T c="act" x={320} y={88}>Log on your disk</T>
            <T c="sm" x={320} y={110}>capsules, checkpoints</T>
            <T c="sm" x={320} y={128}>+ a private key file</T>
            <T c="vb" x={26} y={166} a="start">RECORD</T>
            <T c="mu sm" x={26} y={184} a="start">no network, no service</T>
            <B x={228} y={262} w={184} h={66} />
            <T c="hd" x={320} y={289}>Your endpoint</T>
            <T c="mu sm" x={320} y={309}>signs a reply or a refusal</T>
            <L d="M320 262 V174" e={mk.k} />
            <T c="mu sm" x={310} y={222} a="end">reads the log</T>

            <B x={540} y={28} w={170} h={64} />
            <T c="hd" x={625} y={54}>A witness</T>
            <T c="mu sm" x={625} y={74}>never gets a record</T>
            <L d="M412 60 H536" e={mk.k} />
            <T c="mu sm" x={480} y={52}>checkpoint only</T>

            <B x={540} y={118} w={170} h={64} />
            <T c="hd" x={625} y={144}>A reader's verifier</T>
            <T c="mu sm" x={625} y={164}>runs offline</T>
            <L d="M412 150 H536" e={mk.k} />
            <T c="mu sm" x={480} y={142}>bundle file</T>
            <T c="vb" x={480} y={170}>VERIFY, SHOW</T>

            <B x={540} y={258} w={170} h={74} />
            <T c="hd" x={625} y={290}>Another party</T>
            <T c="mu sm" x={625} y={310}>asks for records</T>
            <T c="vb" x={480} y={250}>ASK</T>
            <L d="M536 280 H416" e={mk.k} />
            <T c="mu sm" x={480} y={272}>request</T>
            <L d="M412 310 H536" e={mk.k} />
            <T c="mu sm" x={480} y={328}>reply</T>
          </>
        ),
      ]}
      narrow={[
        340,
        494,
        (mk) => (
          <>
            <B c="s" x={2} y={2} w={336} h={262} rx={12} />
            <T c="hd" x={16} y={26} a="start">Your system</T>
            <B x={16} y={40} w={308} h={48} />
            <T c="hd" x={170} y={60}>Your agent</T>
            <T c="mu sm" x={170} y={78}>one call per action</T>
            <L c="la" d="M170 88 V112" e={mk.a} />
            <T c="vb" x={160} y={105} a="end">RECORD</T>
            <T c="mu sm" x={180} y={105} a="start">no network, no service</T>
            <B c="a" x={16} y={116} w={308} h={66} />
            <T c="act" x={170} y={138}>Log on your disk</T>
            <T c="sm" x={170} y={157}>capsules, checkpoints</T>
            <T c="sm" x={170} y={173}>+ a private key file</T>
            <L d="M170 206 V186" e={mk.k} />
            <T c="mu sm" x={180} y={201} a="start">reads the log</T>
            <B x={16} y={206} w={308} h={48} />
            <T c="hd" x={170} y={226}>Your endpoint</T>
            <T c="mu sm" x={170} y={244}>signs a reply or a refusal</T>

            <L d="M20 264 V467" />
            <T c="mu sm" x={44} y={284} a="start">checkpoint only</T>
            <B x={44} y={292} w={294} h={46} />
            <T c="hd" x={191} y={311}>A witness</T>
            <T c="mu sm" x={191} y={328}>never gets a record</T>
            <L d="M20 315 H40" e={mk.k} />

            <T c="mu sm" x={44} y={360} a="start">bundle file</T>
            <T c="vb" x={338} y={360} a="end">VERIFY, SHOW</T>
            <B x={44} y={368} w={294} h={46} />
            <T c="hd" x={191} y={387}>A reader's verifier</T>
            <T c="mu sm" x={191} y={404}>runs offline</T>
            <L d="M20 391 H40" e={mk.k} />

            <T c="mu sm" x={44} y={436} a="start">request in, reply out</T>
            <T c="vb" x={338} y={436} a="end">ASK</T>
            <B x={44} y={444} w={294} h={46} />
            <T c="hd" x={191} y={463}>Another party</T>
            <T c="mu sm" x={191} y={480}>asks for records</T>
            <L d="M24 467 H40" e={mk.k} s={mk.k} />
          </>
        ),
      ]}
    />
  );
}

// ---------------------------------------------------------------------------------------------
// 2. The ASK exchange

export function FigAsk() {
  return (
    <Figure
      id="fig-ask"
      label="A requester in organization A gets the responder's manifest, then posts the request bytes (subject, coverage, nonce) to a responder in organization B. Exactly one of three outcomes follows: the evidence in a signed envelope, a signed refusal with one reason, or no reply in the waiting window, which the requester records itself as an absence. The requester verifies a reply offline under keys it already holds; the responder decides what to disclose and gives the same artifact to every asker it answers."
      caption="The ASK exchange. Two outcomes are signed replies. The third is no reply: the requester records that one itself."
      wide={[
        720,
        468,
        (mk) => (
          <>
            <L c="lm" d="M130 66 V180" />
            <L c="lm" d="M590 66 V180" />
            <L c="lm d" d="M360 8 V78" />
            <T c="mu sm" x={368} y={30} a="start">boundary</T>
            <B x={20} y={10} w={220} h={56} />
            <T c="hd" x={130} y={34}>Requester</T>
            <T c="mu sm" x={130} y={54}>organization A</T>
            <B x={480} y={10} w={220} h={56} />
            <T c="hd" x={590} y={34}>Responder</T>
            <T c="mu sm" x={590} y={54}>organization B</T>

            <T x={360} y={98}>GET the manifest: how to ask</T>
            <L d="M130 108 H586" e={mk.k} />
            <T x={360} y={142}>POST the request bytes: subject, coverage, nonce</T>
            <L d="M130 152 H586" e={mk.k} />

            <B c="a" x={40} y={174} w={640} h={200} rx={10} />
            <T c="act" x={360} y={200}>Exactly one of three outcomes</T>
            <T x={360} y={226}>1. The evidence, in a signed envelope</T>
            <L c="la" d="M590 236 H134" e={mk.a} />
            <T x={360} y={270}>2. A signed refusal, with one reason</T>
            <L c="la" d="M590 280 H134" e={mk.a} />
            <T x={360} y={314}>3. No reply arrives in the waiting window</T>
            <L c="lm d" d="M590 326 H384" />
            <T c="hd" x={372} y={331}>×</T>
            <T c="mu sm" x={360} y={358}>The requester records the absence itself. Nobody sends it.</T>

            <B c="s" x={20} y={394} w={330} h={64} />
            <T c="sm" x={185} y={421}>Verify the reply offline, under keys</T>
            <T c="sm" x={185} y={440}>already held. Record the outcome.</T>
            <B c="s" x={370} y={394} w={330} h={64} />
            <T c="sm" x={535} y={421}>Decide what to disclose. The same artifact</T>
            <T c="sm" x={535} y={440}>for every asker it answers. Record the reply.</T>
          </>
        ),
      ]}
      narrow={[
        340,
        536,
        (mk) => (
          <>
            <L c="lm" d="M67 50 V176" />
            <L c="lm" d="M273 50 V176" />
            <L c="lm d" d="M170 4 V52" />
            <T c="mu sm" x={170} y={68}>boundary</T>
            <B x={2} y={2} w={130} h={48} />
            <T c="hd" x={67} y={22}>Requester</T>
            <T c="mu sm" x={67} y={40}>organization A</T>
            <B x={208} y={2} w={130} h={48} />
            <T c="hd" x={273} y={22}>Responder</T>
            <T c="mu sm" x={273} y={40}>organization B</T>

            <T c="sm" x={170} y={90}>GET the manifest:</T>
            <T c="sm" x={170} y={106}>how to ask</T>
            <L d="M67 114 H269" e={mk.k} />
            <T c="sm" x={170} y={136}>POST the request bytes:</T>
            <T c="sm" x={170} y={152}>subject, coverage, nonce</T>
            <L d="M67 160 H269" e={mk.k} />

            <B c="a" x={2} y={176} w={336} h={206} rx={10} />
            <T c="act" x={170} y={200}>Exactly one of three outcomes</T>
            <T c="sm" x={170} y={226}>1. The evidence, in a signed envelope</T>
            <L c="la" d="M273 236 H71" e={mk.a} />
            <T c="sm" x={170} y={262}>2. A signed refusal, with one reason</T>
            <L c="la" d="M273 272 H71" e={mk.a} />
            <T c="sm" x={170} y={298}>3. No reply arrives in the waiting window</T>
            <L c="lm d" d="M273 310 H184" />
            <T c="hd" x={172} y={315}>×</T>
            <T c="mu sm" x={170} y={344}>The requester records the absence itself.</T>
            <T c="mu sm" x={170} y={362}>Nobody sends it.</T>

            <B c="s" x={2} y={394} w={336} h={66} />
            <T c="hd sm" x={16} y={414} a="start">Requester</T>
            <T c="sm" x={16} y={432} a="start">Verify the reply offline, under keys</T>
            <T c="sm" x={16} y={449} a="start">already held. Record the outcome.</T>
            <B c="s" x={2} y={468} w={336} h={66} />
            <T c="hd sm" x={16} y={488} a="start">Responder</T>
            <T c="sm" x={16} y={506} a="start">Decide what to disclose. The same artifact</T>
            <T c="sm" x={16} y={523} a="start">for every asker it answers. Record the reply.</T>
          </>
        ),
      ]}
    />
  );
}

// ---------------------------------------------------------------------------------------------
// 3. Use case (a): an auditor

export function FigAuditor() {
  return (
    <Figure
      id="fig-auditor"
      label="At Quillmere, the agent's owner, the agent seals records into a log of capsules, and the log's signed checkpoint goes out to a witness outside Quillmere, which sends a receipt back. Quillmere sends the auditor a bundle: records, checkpoint, proofs and any witness receipt. Quillmere's public keys and the witness's key reach the auditor by separate channels. The auditor's verifier runs offline and reports three things separately: checked and passed, checked and failed, and not checked, which is never a pass."
      caption="An auditor. The dashed lines are keys: they reach the auditor by a path that is not the bundle."
      wide={[
        720,
        402,
        (mk) => (
          <>
            <B c="s" x={10} y={10} w={320} h={250} rx={12} />
            <T c="hd" x={26} y={36} a="start">Quillmere, the agent's owner</T>
            <B x={26} y={56} w={84} h={46} />
            <T x={68} y={84}>Agent</T>
            <L d="M110 79 H156" e={mk.k} />
            <T c="mu sm" x={133} y={71}>seal</T>
            <B c="a" x={160} y={56} w={154} h={46} />
            <T x={237} y={84}>Log of capsules</T>
            <L d="M237 102 V160" e={mk.k} />
            <B x={160} y={164} w={154} h={46} />
            <T x={237} y={192}>Signed checkpoint</T>
            <L d="M237 214 V326" e={mk.k} s={mk.k} />
            <T c="mu sm" x={227} y={288} a="end">checkpoint out,</T>
            <T c="mu sm" x={227} y={306} a="end">receipt back</T>
            <B x={140} y={330} w={194} h={62} />
            <T c="hd" x={237} y={356}>Witness</T>
            <T c="mu sm" x={237} y={376}>outside Quillmere</T>

            <B c="s" x={430} y={10} w={280} h={358} rx={12} />
            <T c="hd" x={446} y={36} a="start">Auditor</T>
            <B c="g" x={446} y={56} w={248} h={46} />
            <T x={570} y={84}>Verifier, run offline</T>
            <L c="la" d="M314 79 H442" e={mk.a} />
            <T c="act sm" x={378} y={71}>bundle</T>
            <T c="sm" x={446} y={130} a="start">Bundle: records, checkpoint,</T>
            <T c="sm" x={446} y={148} a="start">proofs, any witness receipt</T>
            <T c="sm" x={446} y={182} a="start">Public keys arrive by</T>
            <T c="sm" x={446} y={200} a="start">separate channels</T>
            <L c="lm d" d="M314 187 H426" e={mk.m} />
            <T c="mu sm" x={370} y={179}>keys</T>
            <L c="lm d" d="M334 361 H426" e={mk.m} />
            <T c="mu sm" x={380} y={353}>witness key</T>
            <B x={446} y={226} w={248} h={112} />
            <T c="hd" x={460} y={252} a="start">Reports separately</T>
            <T c="sm" x={460} y={278} a="start">checked and passed</T>
            <T c="sm" x={460} y={300} a="start">checked and failed</T>
            <T c="sm" x={460} y={322} a="start">not checked (never a pass)</T>
          </>
        ),
      ]}
      narrow={[
        340,
        548,
        (mk) => (
          <>
            <B c="s" x={2} y={2} w={336} h={172} rx={12} />
            <T c="hd" x={16} y={26} a="start">Quillmere, the agent's owner</T>
            <B x={16} y={40} w={90} h={42} />
            <T x={61} y={66}>Agent</T>
            <L d="M106 61 H154" e={mk.k} />
            <T c="mu sm" x={130} y={53}>seal</T>
            <B c="a" x={158} y={40} w={166} h={42} />
            <T x={241} y={66}>Log of capsules</T>
            <L d="M241 82 V114" e={mk.k} />
            <B x={158} y={118} w={166} h={42} />
            <T x={241} y={144}>Signed checkpoint</T>

            <L d="M241 164 V214" e={mk.k} s={mk.k} />
            <T c="mu sm" x={231} y={190} a="end">checkpoint out,</T>
            <T c="mu sm" x={231} y={206} a="end">receipt back</T>
            <B x={158} y={218} w={166} h={46} />
            <T c="hd" x={241} y={238}>Witness</T>
            <T c="mu sm" x={241} y={256}>outside Quillmere</T>

            <L c="la" d="M26 174 V296" e={mk.a} />
            <T c="act sm" x={32} y={250} a="start">bundle</T>
            <L c="lm d" d="M92 174 V296" e={mk.m} />
            <T c="mu sm" x={98} y={280} a="start">keys</T>
            <L c="lm d" d="M241 264 V296" e={mk.m} />
            <T c="mu sm" x={251} y={285} a="start">witness key</T>

            <B c="s" x={2} y={300} w={336} h={246} rx={12} />
            <T c="hd" x={16} y={324} a="start">Auditor</T>
            <B c="g" x={16} y={336} w={308} h={40} />
            <T x={170} y={361}>Verifier, run offline</T>
            <T c="sm" x={16} y={398} a="start">Bundle: records, checkpoint, proofs,</T>
            <T c="sm" x={16} y={414} a="start">any witness receipt</T>
            <T c="sm" x={16} y={438} a="start">Public keys arrive by separate channels</T>
            <B x={16} y={450} w={308} h={84} />
            <T c="hd sm" x={28} y={470} a="start">Reports separately</T>
            <T c="sm" x={28} y={488} a="start">checked and passed</T>
            <T c="sm" x={28} y={505} a="start">checked and failed</T>
            <T c="sm" x={28} y={522} a="start">not checked (never a pass)</T>
          </>
        ),
      ]}
    />
  );
}

// ---------------------------------------------------------------------------------------------
// 4. Use case (b): another agent

export function FigAgents() {
  const log = (x: number, y: number, w: number, name: string) => (
    <>
      <B c="a" x={x} y={y} w={w} h={154} />
      <T c="act" x={x + w / 2} y={y + 24}>{name}</T>
      <B x={x + 12} y={y + 36} w={w - 24} h={52} />
      <T c="sm" x={x + w / 2} y={y + 58}>its own half of the refund,</T>
      <T c="sm" x={x + w / 2} y={y + 76}>citing the other half by digest</T>
      <T c="mu sm" x={x + w / 2} y={y + 112}>its own signing key,</T>
      <T c="mu sm" x={x + w / 2} y={y + 130}>its own checkpoints</T>
    </>
  );
  const nlog = (y: number, name: string) => (
    <>
      <B c="a" x={16} y={y} w={308} h={94} />
      <T c="act" x={170} y={y + 22}>{name}</T>
      <T c="sm" x={170} y={y + 41}>its own half of the refund,</T>
      <T c="sm" x={170} y={y + 57}>citing the other half by digest</T>
      <T c="mu sm" x={170} y={y + 79}>its own signing key, its own checkpoints</T>
    </>
  );
  return (
    <Figure
      id="fig-agents"
      label="Quillmere and Dunmarrow Pay each run an agent that seals its own half of a refund into its own log, with its own signing key and its own checkpoints, and each half cites the other by digest. Before dealing, the two exchange public keys each way. Then the refund happens between the agents. Afterwards either side may ask the other for its record and gets a signed reply, which it verifies offline under the keys exchanged before. A half that the counterparty holds can show an omission; it does not show that either record is true."
      caption="Another agent, as the posted draft describes it; the two-way ask was not run. Each log holds its own half, so each side can show what the other left out."
      wide={[
        720,
        392,
        (mk) => (
          <>
            <B c="s" x={10} y={10} w={270} h={300} rx={12} />
            <T c="hd" x={26} y={38} a="start">Quillmere</T>
            <B x={26} y={64} w={238} h={42} />
            <T x={145} y={90}>Support agent</T>
            <L d="M145 106 V136" e={mk.k} />
            <T c="mu sm" x={155} y={126} a="start">seal</T>
            {log(26, 140, 238, "Quillmere's log")}

            <B c="s" x={440} y={10} w={270} h={300} rx={12} />
            <T c="hd" x={456} y={38} a="start">Dunmarrow Pay</T>
            <B x={456} y={64} w={238} h={42} />
            <T x={575} y={90}>Payments agent</T>
            <L d="M575 106 V136" e={mk.k} />
            <T c="mu sm" x={585} y={126} a="start">seal</T>
            {log(456, 140, 238, "Dunmarrow Pay's log")}

            <T c="hd sm" x={360} y={26}>1. Before</T>
            <T c="mu sm" x={360} y={43}>public keys, each way</T>
            <L c="lm d" d="M288 54 H432" e={mk.m} s={mk.m} />
            <T c="hd sm" x={360} y={76}>2. The refund</T>
            <L d="M270 86 H450" e={mk.k} s={mk.k} />
            <T c="act sm" x={360} y={178}>3. After: ask</T>
            <L c="la" d="M264 190 H452" e={mk.a} />
            <L c="la" d="M456 222 H268" e={mk.a} />
            <T c="act sm" x={360} y={242}>signed reply</T>
            <T c="mu sm" x={360} y={272}>Either side may ask.</T>

            <T c="sm" x={360} y={338}>Each side verifies the other's reply offline, under the keys from step 1.</T>
            <T c="sm" x={360} y={358}>A half that the counterparty holds can show an omission.</T>
            <T c="sm" x={360} y={378}>It does not show that either record is true.</T>
          </>
        ),
      ]}
      narrow={[
        340,
        626,
        (mk) => (
          <>
            <B c="s" x={2} y={2} w={336} h={196} rx={12} />
            <T c="hd" x={16} y={26} a="start">Quillmere</T>
            <B x={16} y={36} w={308} h={34} />
            <T x={170} y={58}>Support agent</T>
            <L d="M170 70 V88" e={mk.k} />
            <T c="mu sm" x={180} y={84} a="start">seal</T>
            {nlog(92, "Quillmere's log")}

            <L c="lm d" d="M14 204 V312" e={mk.m} s={mk.m} />
            <T c="hd sm" x={22} y={244} a="start">1. Before</T>
            <T c="mu sm" x={22} y={262} a="start">public keys,</T>
            <T c="mu sm" x={22} y={278} a="start">each way</T>
            <L d="M112 204 V312" e={mk.k} s={mk.k} />
            <T c="hd sm" x={120} y={262} a="start">2. The refund</T>
            <L c="la" d="M222 202 V312" e={mk.a} />
            <L c="la" d="M233 314 V204" e={mk.a} />
            <T c="act sm" x={242} y={232} a="start">3. After: ask</T>
            <T c="act sm" x={242} y={250} a="start">signed reply</T>
            <T c="mu sm" x={242} y={276} a="start">Either side</T>
            <T c="mu sm" x={242} y={292} a="start">may ask.</T>

            <B c="s" x={2} y={318} w={336} h={196} rx={12} />
            <T c="hd" x={16} y={342} a="start">Dunmarrow Pay</T>
            <B x={16} y={352} w={308} h={34} />
            <T x={170} y={374}>Payments agent</T>
            <L d="M170 386 V404" e={mk.k} />
            <T c="mu sm" x={180} y={400} a="start">seal</T>
            {nlog(408, "Dunmarrow Pay's log")}

            <T c="sm" x={170} y={538}>Each side verifies the other's reply offline,</T>
            <T c="sm" x={170} y={554}>under the keys from step 1.</T>
            <T c="sm" x={170} y={578}>A half that the counterparty holds can show</T>
            <T c="sm" x={170} y={594}>an omission. It does not show that either</T>
            <T c="sm" x={170} y={610}>record is true.</T>
          </>
        ),
      ]}
    />
  );
}

// ---------------------------------------------------------------------------------------------
// 5. Use case (c): inside a closed ecosystem

export function FigEcosystem() {
  return (
    <Figure
      id="fig-ecosystem"
      label="Tarnwick Marketplace is one operator. Agents A, B and C each sign with their own party's key and write capsules in one form: the same fields, the same verifier, refusals included. The operator signs checkpoints of the log. Only two things leave the operator: checkpoints, never records, to a witness that the operator does not run, and a bundle to an outside reader, such as a dispute, a regulator or a partner, who verifies offline. When a record leaves, three things are unchanged: the record's bytes and its capsule_id, the verify command the reader runs, and what was admitted to the record. Three things change: the reader needs your public keys, an outside witness starts to matter, and you choose what content to disclose or withhold."
      caption="Inside a closed ecosystem. Only two lines leave the operator: checkpoints to a witness and a bundle to a reader."
      wide={[
        720,
        444,
        (mk) => (
          <>
            <B c="s" x={10} y={10} w={430} h={300} rx={12} />
            <T c="hd" x={26} y={36} a="start">Tarnwick Marketplace: one operator</T>
            {[
              [26, "Agent A"],
              [162, "Agent B"],
              [298, "Agent C"],
            ].map(([x, name]) => (
              <g key={name}>
                <B x={x as number} y={52} w={118} h={48} />
                <T x={(x as number) + 59} y={73}>{name}</T>
                <T c="mu sm" x={(x as number) + 59} y={91}>its party's key</T>
                <L d={`M${(x as number) + 59} 100 V132`} e={mk.k} />
              </g>
            ))}
            <B c="a" x={26} y={136} w={390} h={62} />
            <T c="act" x={221} y={161}>Capsules in one form</T>
            <T c="sm" x={221} y={182}>same fields, same verifier, refusals included</T>
            <L d="M111 198 V236" e={mk.k} />
            <B x={26} y={240} w={170} h={46} />
            <T x={111} y={268}>Signed checkpoints</T>

            <B x={540} y={112} w={170} h={110} />
            <T c="hd" x={625} y={138}>Outside reader</T>
            <T c="mu sm" x={625} y={162}>a dispute, a regulator,</T>
            <T c="mu sm" x={625} y={180}>a partner; verifies</T>
            <T c="mu sm" x={625} y={198}>offline</T>
            <L c="la" d="M416 167 H536" e={mk.a} />
            <T c="act sm" x={490} y={159}>bundle</T>

            <B x={540} y={232} w={170} h={74} />
            <T c="hd" x={625} y={256}>Witness</T>
            <T c="mu sm" x={625} y={277}>that the operator</T>
            <T c="mu sm" x={625} y={294}>does not run</T>
            <L d="M196 263 H536" e={mk.k} />
            <T c="mu sm" x={316} y={255}>checkpoints only, never records</T>

            <B x={10} y={326} w={345} h={108} />
            <T c="hd" x={24} y={352} a="start">When a record leaves: unchanged</T>
            <T c="sm" x={24} y={378} a="start">the record's bytes and its capsule_id</T>
            <T c="sm" x={24} y={398} a="start">the verify command the reader runs</T>
            <T c="sm" x={24} y={418} a="start">what was admitted to the record</T>
            <B x={365} y={326} w={345} h={108} />
            <T c="hd" x={379} y={352} a="start">When a record leaves: changed</T>
            <T c="sm" x={379} y={378} a="start">the reader needs your public keys</T>
            <T c="sm" x={379} y={398} a="start">an outside witness starts to matter</T>
            <T c="sm" x={379} y={418} a="start">you choose what content to disclose or withhold</T>
          </>
        ),
      ]}
      narrow={[
        340,
        646,
        (mk) => (
          <>
            <B c="s" x={2} y={2} w={336} h={262} rx={12} />
            <T c="hd" x={16} y={26} a="start">Tarnwick Marketplace: one operator</T>
            {[
              [14, "Agent A"],
              [120, "Agent B"],
              [226, "Agent C"],
            ].map(([x, name]) => (
              <g key={name}>
                <B x={x as number} y={38} w={100} h={50} />
                <T x={(x as number) + 50} y={59}>{name}</T>
                <T c="mu sm" x={(x as number) + 50} y={77}>its party's key</T>
                <L d={`M${(x as number) + 50} 88 V108`} e={mk.k} />
              </g>
            ))}
            <B c="a" x={14} y={112} w={312} h={64} />
            <T c="act" x={170} y={134}>Capsules in one form</T>
            <T c="sm" x={170} y={153}>same fields, same verifier,</T>
            <T c="sm" x={170} y={169}>refusals included</T>
            <L d="M90 176 V200" e={mk.k} />
            <B x={14} y={204} w={190} h={42} />
            <T x={109} y={230}>Signed checkpoints</T>

            <L d="M90 246 V326" e={mk.k} />
            <T c="mu sm" x={100} y={290} a="start">checkpoints only,</T>
            <T c="mu sm" x={100} y={306} a="start">never records</T>
            <L c="la" d="M270 176 V326" e={mk.a} />
            <T c="act sm" x={280} y={298} a="start">bundle</T>

            <B x={2} y={330} w={164} h={88} />
            <T c="hd" x={84} y={354}>Witness</T>
            <T c="mu sm" x={84} y={376}>that the operator</T>
            <T c="mu sm" x={84} y={392}>does not run</T>
            <B x={174} y={330} w={164} h={88} />
            <T c="hd" x={256} y={354}>Outside reader</T>
            <T c="mu sm" x={256} y={376}>a dispute, a regulator,</T>
            <T c="mu sm" x={256} y={392}>a partner; verifies</T>
            <T c="mu sm" x={256} y={408}>offline</T>

            <B x={2} y={430} w={336} h={92} />
            <T c="hd" x={14} y={452} a="start">When a record leaves: unchanged</T>
            <T c="sm" x={14} y={474} a="start">the record's bytes and its capsule_id</T>
            <T c="sm" x={14} y={492} a="start">the verify command the reader runs</T>
            <T c="sm" x={14} y={510} a="start">what was admitted to the record</T>
            <B x={2} y={532} w={336} h={112} />
            <T c="hd" x={14} y={554} a="start">When a record leaves: changed</T>
            <T c="sm" x={14} y={576} a="start">the reader needs your public keys</T>
            <T c="sm" x={14} y={594} a="start">an outside witness starts to matter</T>
            <T c="sm" x={14} y={612} a="start">you choose what content to disclose</T>
            <T c="sm" x={14} y={630} a="start">or withhold</T>
          </>
        ),
      ]}
    />
  );
}
