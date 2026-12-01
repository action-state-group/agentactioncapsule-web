// SPDX-License-Identifier: Apache-2.0
// The live public-log view on /docs/log: the hand-built page's script, unchanged except that it
// returns its refresh timer so the component can stop it. Reads witness.agentactioncapsule.org's
// public, read-only endpoints from the browser.
/* eslint-disable */
export function run() {
  "use strict";
  var WITNESS="https://witness.agentactioncapsule.org";
  var seen={};
  function sid(h){return h?(h.slice(0,8)+"…"+h.slice(-6)):"";}
  function fmt(ts){try{var d=new Date(ts);return d.toISOString().replace("T"," ").replace(/\..*/," UTC");}catch(e){return String(ts);}}
  function dateOnly(ts){try{return new Date(ts).toISOString().slice(0,10);}catch(e){return String(ts);}}

  function showLive(){document.getElementById("stats").style.display="grid";document.getElementById("live").style.display="block";document.getElementById("fallback").style.display="none";document.getElementById("liveword").textContent="live · public log";}
  function showFallback(){
    document.getElementById("stats").style.display="none";document.getElementById("live").style.display="none";
    document.getElementById("fallback").style.display="block";document.getElementById("liveword").textContent="public log";
    document.getElementById("fbTitle").textContent="The log is live — open it on the transparency service";
    document.getElementById("fbBody").innerHTML="The live feed couldn't load here yet (the witness service doesn't permit cross-origin reads from this page). The log is public and running now — open it directly at <a href=\""+WITNESS+"\">witness.agentactioncapsule.org ↗</a>, or check any receipt at <a href=\"https://verify.agentactioncapsule.org\">verify.agentactioncapsule.org ↗</a>.";
  }

  function renderFeed(entries){
    var feed=document.getElementById("feed"); feed.innerHTML="";
    entries.slice().sort(function(a,b){return b.log_index-a.log_index;}).slice(0,25).forEach(function(e){
      var fresh = seen[e.log_index]===undefined;
      seen[e.log_index]=true;
      var r=document.createElement("div"); r.className="frow"+(fresh?" fresh":"");
      r.innerHTML='<span class="idx">#'+e.log_index+'</span>'
        +'<span class="h">'+sid(e.payload_hash)+'</span>'
        +'<span class="kind">'+(e.kind||"entry")+'</span>'
        +'<span class="t">'+fmt(e.logged_at)+'</span>';
      feed.appendChild(r);
      if(fresh){ setTimeout(function(){ r.classList.remove("fresh"); }, 1500); }
    });
  }

  async function tick(){
    try{
      var sthR=await fetch(WITNESS+"/anchor/sth",{cache:"no-store"});
      if(!sthR.ok) throw new Error("sth "+sthR.status);
      var sth=await sthR.json();
      var logR=await fetch(WITNESS+"/anchor/transparency-log",{cache:"no-store"});
      var entries = logR.ok ? await logR.json() : [];
      showLive();
      document.getElementById("sEntries").textContent=(sth.tree_size||0).toLocaleString();
      document.getElementById("sCheck").textContent=fmt(sth.timestamp);
      document.getElementById("sRoot").textContent="root "+sid(sth.root_hash);
      if(entries.length){
        var first=entries.slice().sort(function(a,b){return a.log_index-b.log_index;})[0];
        document.getElementById("sSince").textContent=dateOnly(first.logged_at);
        renderFeed(entries);
      }
      document.getElementById("updated").textContent="updated "+new Date().toISOString().slice(11,19)+" UTC";
    }catch(e){
      showFallback();
    }
  }
  tick();
  return setInterval(tick, 20000);
}
