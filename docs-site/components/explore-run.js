// SPDX-License-Identifier: Apache-2.0
// The interactive capsule on /docs/explore: the hand-built page's script, unchanged, run once the
// markup in explore.tsx is on the page. Real SHA-256 (WebCrypto) over a simplified field list.
/* eslint-disable */
export function run() {
  "use strict";
  async function sha(s){var b=await crypto.subtle.digest("SHA-256",new TextEncoder().encode(s));return Array.from(new Uint8Array(b)).map(function(x){return x.toString(16).padStart(2,"0")}).join("");}
  function sid(h){return h.slice(0,6)+"…"+h.slice(-4);}

  /* ---- section 1: the capsule ---- */
  // The capsule in section 1 commits exactly the input/output shown in section 2 (their default text),
  // so the two sections describe one capsule. Money is an exact decimal string, as the spec requires.
  var raw={inp:document.getElementById("rawIn").defaultValue,out:document.getElementById("rawOut").defaultValue};
  var F=[
    {k:"operator",v:"4515…10de",ic:"who",ex:"Who is accountable: the tenant whose agent acted. The draft defines it as a string; this demo stores it hashed so no name is shown in the clear."},
    {k:"developer",v:"po-agent@v1",ic:"who",ex:"Which agent, at which version. Two agents — or two versions of one — are distinguishable in the record."},
    {k:"action_type",v:"decide",ic:"what",ex:"The class of capsule. <code>decide</code> = a decision that produced an effect (vs. an informational note)."},
    {k:"action / effect",v:"write_order → dispatched",ic:"what",ex:"What was done and its real outcome, with a confirmed-effect binding so the claim can be checked against the outcome that was recorded.",tamper:["write_order → cancelled","the effect was flipped to a different outcome"]},
    {k:"disposition",v:"executed",ic:"did",ex:"The may/did verdict — the heart of what the agent DID. Its <code>verdict_class</code> is one registered value: executed, blocked, denied, timeout, errored and the rest of the <a href=\"/docs/glossary#disposition\" style=\"color:var(--accent)\">disposition list</a>. It also records who disposed it (human, policy or counterparty) and whether a human was really in the loop.",tamper:["denied","the verdict was flipped from executed to denied"]},
    {k:"model",v:"claude-sonnet-4-6",ic:"how",ex:"Which model produced the action. Not a field the draft defines: capsule-evidence adds it (its seal() model argument), as an implementation may.",tamper:["gpt-4o","the model was misattributed"]},
    {k:"agent_input_digest",v:"…",ic:"in",ex:"The <em>whole</em> input the model saw for this action — system prompt, context, tool definitions, and the action's arguments — committed as one SHA-256 digest. A long or sensitive prompt is pinned exactly, without being stored. (See section 2 to edit what goes in.)",rv:"inp"},
    {k:"agent_output_digest",v:"…",ic:"out",ex:"The full output the model produced — its response, tool calls, and results — committed by digest too, however large. Content-private by construction: the proof travels, the data doesn't.",rv:"out"},
    {k:"assurance",v:"self_attested",ic:"trust",ex:"How far to trust it — the attestation, effect, and ledger modes. <code>self_attested</code> means only the producer vouches for it: nothing independent has checked it yet. It becomes <code>anchored</code> once a transparency log's receipt for it verifies. A verifier re-derives these modes from the bytes and flags any overclaim. See <a href=\"/docs/capsule\" style=\"color:var(--accent)\">levels of assurance</a>."},
    {k:"timestamp",v:"2026-06-27T14:02:08Z",ic:"when",ex:"When it happened — sealed at the moment of the action. Also orders the chain.",tamper:["2026-06-27T11:30:00Z","the timestamp was backdated"]},
    {k:"chain",v:"…",ic:"link",ex:"How this links to the producer's previous capsule — a <code>parent_capsule_id</code> (by digest) plus a registered relation. This one <code>follows</code> the approval; the later confirmation <code>confirms</code> it (section 3). The chain is part of what the seal covers."}
  ];
  var st={}; F.forEach(function(f){st[f.k]=f.v;});
  var sealed=null, hitKey=null;
  function canonOf(v){return F.map(function(f){return f.k+"="+v[f.k]}).join("|");}
  function canon(){return canonOf(st);}
  async function recompute(){
    var h=await sha(canon()); if(sealed===null) sealed=h; var ok=(h===sealed);
    var cap=document.getElementById("capId"); cap.textContent=sid(h); cap.style.color=ok?"var(--ink)":"var(--fail)";
    var pill=document.getElementById("pill");
    pill.style.background=ok?"var(--verify-soft)":"var(--fail-soft)"; pill.style.color=ok?"var(--verify)":"var(--fail)";
    document.getElementById("pdot").textContent=ok?"●":"✕"; document.getElementById("ptx").textContent=ok?"sealed · verifies":"tampered · seal broken";
  }
  function setPanel(k,b){document.getElementById("pkey").textContent=k;document.getElementById("pbody").innerHTML=b;}
  function render(){
    var el=document.getElementById("rows"); el.innerHTML="";
    F.forEach(function(f){
      var r=document.createElement("div"); r.className="row"+(f.k===hitKey?" hit":"");
      r.innerHTML='<span class="ic">'+f.ic+'</span><span class="k">'+f.k+'</span><span class="v">'+st[f.k]+'</span>';
      r.onclick=function(){var b=f.ex; if(f.rv){b+='<div class="reveal">raw: '+raw[f.rv].replace(/</g,"&lt;")+'<br><span class="ok">✓ re-hashes to '+st[f.k]+'</span></div>';} setPanel(f.k,b);};
      el.appendChild(r);
    });
  }
  var orig=null;
  document.getElementById("btnTamper").onclick=function(){
    if(orig===null){
      var cands=F.filter(function(f){return f.tamper;});
      var f=cands[Math.floor(Math.random()*cands.length)];
      orig={k:f.k,v:st[f.k]}; hitKey=f.k; st[f.k]=f.tamper[0];
      render(); recompute();
      setPanel("tamper", '<strong>'+f.k+'</strong> — '+f.tamper[1]+' (<code class="mono">'+orig.v+' → '+f.tamper[0]+'</code>). The recomputed <code class="mono">capsule_id</code> no longer matches the sealed one, so anyone re-hashing the record detects it. No signature needed: the hash <em>is</em> the seal. Press Tamper again to undo.');
      this.textContent="Undo tamper";
    } else {
      st[orig.k]=orig.v; orig=null; hitKey=null; render(); recompute();
      setPanel("what this records","Click any field, or press Tamper to change a realistic field and watch the seal break.");
      this.textContent="Tamper a field";
    }
  };
  document.getElementById("btnReset").onclick=async function(){
    F.forEach(function(f){st[f.k]=f.v;});
    // the two digest fields are computed from raw at init (not their "…" placeholder); restoring
    // them to f.v would leave canon() != the sealed baseline, so the seal would read broken forever.
    st["agent_input_digest"]=sid(await sha(raw.inp));
    st["agent_output_digest"]=sid(await sha(raw.out));
    orig=null; hitKey=null; document.getElementById("btnTamper").textContent="Tamper a field";
    render(); await recompute(); setPanel("what this records","Click any field to see what it records about what the agent did.");
  };

  /* ---- section 2: editable digests ---- */
  async function liveDig(){
    var i=document.getElementById("rawIn").value, o=document.getElementById("rawOut").value;
    document.getElementById("digIn").textContent = sid(await sha(i));
    document.getElementById("digOut").textContent = sid(await sha(o));
    document.getElementById("byIn").textContent = new TextEncoder().encode(i).length.toLocaleString()+" bytes";
    document.getElementById("byOut").textContent = new TextEncoder().encode(o).length.toLocaleString()+" bytes";
  }
  document.getElementById("rawIn").addEventListener("input",liveDig);
  document.getElementById("rawOut").addEventListener("input",liveDig);

  /* ---- sections 3 & 4: the chain + audit ----
     The middle capsule IS the capsule in section 1: same fields, same seal. */
  var CH=[
    {tag:"app",rel:"approval",t:"2026-06-27T14:01:55Z",who:"human:ops-lead",vk:"decision",verdict:"accept",relation:"",flip:"reject"},
    {tag:"exe",rel:"execution",t:"2026-06-27T14:02:08Z",who:"po-agent@v1",vk:"verdict",verdict:"executed",relation:"follows",flip:"denied",main:true},
    {tag:"con",rel:"confirmation",t:"2026-06-27T14:05:31Z",who:"po-agent@v1",vk:"effect",verdict:"confirmed",relation:"confirms",flip:"dispatched"}
  ];
  CH.forEach(function(c){c.verdict0=c.verdict;});  // originals, so Reset can restore the tampered field
  var base=null;  // section 1's untampered field values, snapshotted at init
  function chainVal(c){return c.parent? c.relation+" "+sid(c.parent) : "";}
  function chCanon(c){
    if(c.main){ var v=Object.assign({},base); v.disposition=c.verdict; v.chain=chainVal(c); return canonOf(v); }
    return ["act=write_order",c.vk+"="+c.verdict,"who="+c.who,"t="+c.t,"chain="+chainVal(c)].join("|");
  }
  var bundleTampered=false;
  async function sealChain(){
    var prev="";
    for(var i=0;i<CH.length;i++){ CH[i].parent=prev; CH[i].id=await sha(chCanon(CH[i])); CH[i].carried=CH[i].id; prev=CH[i].id; }
  }
  function renderChain(targetId, withVerdicts){
    var el=document.getElementById(targetId); el.innerHTML="";
    CH.forEach(function(c){
      var d=document.createElement("div"); d.className="ccard";
      var vr = withVerdicts && c.vr!==undefined ? '<div class="vr '+(c.vr?"ok":"no")+'">'+(c.vr?"✓ verifies — seal and link intact":"✕ "+c.why)+'</div>' : '';
      d.innerHTML='<div class="ct"><span class="tag '+c.tag+'">'+c.rel+'</span><span style="font-family:var(--mono);font-size:11px;color:var(--muted-2)">'+sid(c.carried)+'</span></div>'
        +'<div class="meta">when: '+c.t.replace("2026-06-27T","").replace("Z"," UTC")+'<br>who: '+c.who+'<br>'+c.vk+': '+c.verdict+'<br>chain: '+(c.parent?c.relation+" "+sid(c.parent):"— (first in stream)")+(c.main?'<br><span style="color:var(--accent)">= the capsule in section 1</span>':'')+'</div>'+vr;
      el.appendChild(d);
    });
  }
  document.getElementById("btnTamperBundle").onclick=function(){
    if(!bundleTampered){
      var c=CH[Math.floor(Math.random()*CH.length)]; c.verdict=c.flip;
      bundleTampered=true; this.textContent="(one is tampered)";
    }
    CH.forEach(function(c){c.vr=undefined;}); renderChain("auditCards",true); renderChain("chainCards",false);
    document.getElementById("auditSummary").innerHTML="A field in one capsule was changed. Press “Verify as the auditor” to see what an independent check finds.";
  };
  document.getElementById("btnResetBundle").onclick=async function(){
    bundleTampered=false; document.getElementById("btnTamperBundle").textContent="Tamper one in the bundle";
    CH.forEach(function(c){c.verdict=c.verdict0;});  // restore the tampered field, not just re-seal it
    await sealChain(); CH.forEach(function(c){c.vr=undefined;}); renderChain("auditCards",true); renderChain("chainCards",false);
    var s=document.getElementById("auditSummary"); s.style.color=""; s.textContent="Not yet verified. Press “Verify as the auditor”.";
  };
  document.getElementById("btnAudit").onclick=async function(){
    var prev="", okCount=0, sealBad=0, linkBad=0;
    for(var i=0;i<CH.length;i++){
      var c=CH[i];
      var sealOk=(await sha(chCanon(c))===c.carried);
      var linkOk=(c.parent===prev);
      c.vr = sealOk && linkOk; if(c.vr) okCount++;
      if(!sealOk) sealBad++; if(!linkOk) linkBad++;
      c.why = !sealOk ? "seal broken — contents changed after sealing" : (!linkOk ? "chain link broken — parent does not match" : "");
      prev=c.carried;
    }
    renderChain("auditCards",true);
    var s=document.getElementById("auditSummary");
    if(okCount===CH.length){ s.style.color="var(--verify)"; s.innerHTML="✓ "+okCount+"/"+CH.length+" verified · seals and chain links intact · no trust in the operator required — checked from the bytes alone."; }
    else { s.style.color="var(--fail)"; s.innerHTML="✕ "+okCount+"/"+CH.length+" verified · "+sealBad+" seal"+(sealBad===1?"":"s")+" broken · chain links "+(linkBad?"broken":"intact")+" — an independent auditor catches the change without trusting you."; }
  };

  (async function(){
    st["agent_input_digest"]=sid(await sha(raw.inp));
    st["agent_output_digest"]=sid(await sha(raw.out));
    // seal the approval first: the capsule in section 1 follows it
    CH[0].parent=""; CH[0].id=await sha(chCanon(CH[0]));
    st["chain"]="follows "+sid(CH[0].id);
    F.forEach(function(f){ if(f.k==="chain") f.v=st["chain"]; });
    base=Object.assign({},st);
    render(); await recompute(); await liveDig();
    await sealChain(); renderChain("chainCards",false); renderChain("auditCards",true);
  })();
}
