"use strict";
const $=id=>document.getElementById(id);
let state=null, activeRun=null, busy=false, selectionVersion=0;
const esc=s=>String(s??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const label=s=>({regression:"Regression found",covered_pass:"Covered checks passed",unverified:"Review incomplete",error:"Execution error",pass:"PASS",fail:"FAIL"}[s]||s);
const cls=s=>["regression","fail","error"].includes(s)?"fail":["covered_pass","pass"].includes(s)?"pass":"warn";
const pill=s=>'<span class="pill '+cls(s)+'">'+esc(label(s))+'</span>';
const ms=n=>n==null?"—":n>=1000?(n/1000).toFixed(2)+" s":Math.round(n)+" ms";
async function api(path,body){
  const response=await fetch("/api/"+path,body===undefined?{}:{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(body)});
  const data=await response.json();if(!response.ok)throw Error(typeof data.detail==="string"?data.detail:"Request failed");return data;
}
function notice(s){$("notice").textContent=s;$("notice").classList.remove("hidden");clearTimeout(notice.t);notice.t=setTimeout(()=>$("notice").classList.add("hidden"),7000)}
async function work(fn){
  if(busy)return;busy=true;document.querySelectorAll("button").forEach(b=>b.disabled=true);
  try{await fn()}catch(e){notice(e.message)}finally{busy=false;document.querySelectorAll("button").forEach(b=>b.disabled=false);controls()}
}
function page(name){
  document.querySelectorAll(".page").forEach(p=>p.classList.toggle("hidden",p.id!==name));
  document.querySelectorAll(".nav").forEach(b=>b.classList.toggle("active",b.dataset.page===name));
  $("crumb").textContent={review:"Review change",memory:"Memory library",evaluation:"Evaluation"}[name];
}
document.querySelectorAll(".nav").forEach(b=>b.addEventListener("click",()=>page(b.dataset.page)));
function controls(){
  if(!state)return;
  const live=state.integration.live_enabled&&state.integration.hindsight_configured&&state.integration.groq_configured;
  $("live-benchmark").disabled=busy||!live;
  if($("explain"))$("explain").disabled=busy||!state.integration.live_enabled||!state.integration.groq_configured;
  $("strategy").querySelector('[value="raw"]').disabled=!live;
  $("seed").textContent=state.incidents.filter(i=>i.id!=="BUG-004").length===3?(state.integration.live_enabled?"Sync verified lessons":"Lessons initialized"):"Initialize 3 verified lessons";
  $("seed-memory").textContent=$("seed").textContent;
  if(!state.integration.live_enabled&&state.incidents.filter(i=>i.id!=="BUG-004").length===3){$("seed").disabled=true;$("seed-memory").disabled=true}
}
async function refresh(){
  state=await api("state");
  const i=state.integration;
  $("mode-dot").classList.toggle("live",i.live_enabled&&i.hindsight_configured);
  $("mode-label").textContent=i.live_enabled?(i.hindsight_configured?"Live mode enabled":"Live configuration incomplete"):"Offline mode";
  $("mode-detail").textContent=i.live_enabled?"Cloud attempts "+i.cloud_calls+"/"+i.cloud_cap:"Local verified registry";
  $("runner-label").textContent=state.runner+" · "+state.suite_size+" checks";
  $("memory-count").textContent=state.incidents.length;
  $("stat-memory").textContent=state.incidents.length;$("stat-tests").textContent=state.suite_size;
  $("stat-runs").textContent=state.runs.length+ (state.runs.length===30?"+":"");
  $("stat-fails").textContent=state.runs.filter(r=>r.status==="regression").length;
  const selected=$("case").value;
  $("case").innerHTML=state.cases.map(c=>'<option value="'+esc(c.id)+'">'+esc(c.title)+'</option>').join("");
  if(state.cases.some(c=>c.id===selected))$("case").value=selected;
  $("history").innerHTML=state.runs.length?state.runs.map(r=>'<div class="row-item"><div><strong>'+esc(state.cases.find(c=>c.id===r.case_id)?.title||r.case_id)+(r.fixed?" · corrected":"")+'</strong><p>'+esc(r.source)+' · '+esc(r.id)+' · '+r.tests.length+' checks</p></div><div class="actions">'+pill(r.status)+' <button class="secondary" data-open="'+esc(r.id)+'">Open</button></div></div>').join(""):'<p class="muted">No review history yet.</p>';
  document.querySelectorAll("[data-open]").forEach(b=>b.onclick=()=>{activeRun=state.runs.find(r=>r.id===b.dataset.open);renderRun(activeRun);page("review")});
  $("incident-count").textContent=state.incidents.length+" verified";
  $("incident-list").innerHTML=state.incidents.length?state.incidents.map(i=>'<article class="incident-card"><span class="pill pass">'+esc(i.id)+' · verified</span> <span class="pill">'+(i.cloud_retained?"Hindsight retained":"Local record")+'</span><h3>'+esc(i.title)+'</h3><p>'+esc(i.symptom)+'</p><div class="detail-grid"><div><small>Root cause</small><p>'+esc(i.cause)+'</p></div><div><small>Verified fix</small><p>'+esc(i.fix)+'</p></div></div><small>Approved check</small><code>'+esc(i.node)+'</code><details><summary>Verification evidence and failed approach</summary><p>'+esc(i.failed_attempt)+'</p><p>Exception: '+esc(i.exception)+'</p><p>Approved by '+esc(i.reviewer)+' · '+esc(i.verified_at)+'</p><pre class="code-output">'+esc(i.evidence.buggy.tests[0].output)+'</pre><pre class="code-output">'+esc(i.evidence.fixed.tests[0].output)+'</pre></details></article>').join(""):'<p>Initialize the three historical lessons to establish verified memory.</p>';
  $("pending-list").innerHTML=state.pending.length?state.pending.map(i=>'<div class="incident-card"><span class="pill warn">'+esc(i.id)+' · pending</span><h3>'+esc(i.title)+'</h3><p>'+esc(i.symptom)+'</p><code>'+esc(i.node)+'</code><div class="actions"><button class="secondary" data-approve="'+esc(i.id)+'">Verify & approve</button></div></div>').join(""):'<p>All built-in lessons have been verified.</p>';
  document.querySelectorAll("[data-approve]").forEach(b=>b.onclick=()=>work(async()=>{notice("Verifying original and corrected fixtures…");const result=await api("incidents/"+b.dataset.approve+"/approve",{reviewer:$("reviewer").value.trim()||"Developer"});await refresh();notice("Lesson verified · "+result.delivery.state)}));
  $("event-list").innerHTML=state.events.length?state.events.map(e=>'<div class="row-item"><div><strong>'+esc(e.incident)+' · '+esc(e.test)+'</strong><p>'+esc(e.description)+' · '+esc(e.reviewer)+'</p></div><span class="pill pass">Recorded</span></div>').join(""):"<p>No feedback recorded yet.</p>";
  if(state.benchmarks.length)renderBenchmark(state.benchmarks[0]);
  controls();
}
async function renderDiff(){
  const version=++selectionVersion;
  const c=await api("cases/"+encodeURIComponent($("case").value));
  if(version!==selectionVersion)return;
  $("case-description").textContent=c.description;
  const lines=c.diff.split("\n");$("diff").innerHTML=lines.map(line=>'<div class="'+(line.startsWith("+")&&!line.startsWith("+++")?"add":line.startsWith("-")&&!line.startsWith("---")?"del":line.startsWith("@@")||line.startsWith("diff")||line.startsWith("index")?"meta":"")+'">'+esc(line||" ")+'</div>').join("");
  $("diff-count").textContent="+"+lines.filter(s=>s.startsWith("+")&&!s.startsWith("+++")).length+" / −"+lines.filter(s=>s.startsWith("-")&&!s.startsWith("---")).length;
}
$("case").onchange=()=>renderDiff().catch(e=>notice(e.message));
async function seed(){await work(async()=>{notice("Verifying fail/pass tests and retaining lessons…");const results=await api("seed",{reviewer:$("reviewer").value.trim()||"Developer"});await refresh();notice(results.map(r=>r.incident.id+": "+r.delivery.state).join(" · "))})}
$("seed").onclick=seed;$("seed-memory").onclick=seed;
function renderRun(r){
  activeRun=r;$("report-tag").className="pill "+cls(r.status);$("report-tag").textContent=label(r.status);
  const refs=r.incidents.map(id=>{let i=state.incidents.find(i=>i.id===id);return '<div class="incident-ref"><b>'+esc(id)+'</b><span>'+esc(i?.title||id)+'</span></div>'}).join("");
  const statusMessage={regression:"A trusted test reproduced a broken behavior.",covered_pass:"Only the selected behavior passed. This is not a release approval.",unverified:"No approved test was selected. Run the full suite or verify a new incident.",error:"At least one check could not complete. Review is incomplete."}[r.status];
  $("report").className="report-body";
  $("report").innerHTML='<div class="report-summary"><strong>'+esc(label(r.status))+'</strong><p>'+esc(statusMessage)+'</p><div class="result-metrics"><span>'+r.tests.length+'/'+r.total_tests+' checks</span><span>'+ms(r.wall_ms)+' end-to-end</span><span>'+esc(r.source)+'</span></div></div>'+
    '<div class="subhead">1 · Recalled incidents</div>'+(refs||'<p>No linked incidents.</p>')+
    (r.facts.length?'<details><summary>Hindsight returned '+r.facts.length+' fact(s)</summary><pre class="code-output">'+esc(r.facts.join("\n\n"))+'</pre></details>':'')+
    '<div class="subhead">2 · Selection rationale</div><p>'+esc(r.reason)+'</p>'+r.notes.map(n=>'<p class="warning">'+esc(n)+'</p>').join("")+
    '<div class="subhead">3 · Test evidence</div>'+(r.tests.length?r.tests.map(t=>'<div class="testline"><code>'+esc(t.test)+'</code>'+pill(t.status)+'</div>').join("")+'<details '+(r.status==="regression"?"open":"")+'><summary>Runner output · '+ms(r.test_ms)+'</summary><pre class="code-output">'+esc(r.tests[0].output)+'</pre></details>':'<p>No test executed.</p>')+
    '<div class="actions">'+(!r.fixed&&r.status==="regression"?'<button class="primary" id="rerun">Restore verified fixture & rerun</button>':'')+(r.fixed&&r.status==="covered_pass"&&r.incidents.length?'<button class="primary" id="feedback">Confirm & retain feedback</button>':'')+'</div>'+
    '<div class="subhead">4 · Optional AI analysis</div><p>Groq explains the recorded evidence; it does not decide the verdict.</p><div class="actions"><button class="secondary" id="explain">Explain with Groq</button></div><div id="analysis-result" aria-live="polite"></div>';
  $("explain").disabled=!(state.integration.live_enabled&&state.integration.groq_configured);
  $("explain").onclick=()=>work(async()=>{const a=await api("analysis",{run_id:r.id});await refresh();if(activeRun?.id===r.id&&$("analysis-result"))$("analysis-result").innerHTML='<div class="incident-card"><span class="pill">'+esc(a.source)+' · '+esc(a.model)+'</span><p>'+esc(a.explanation)+'</p><small>Recommended next step</small><p>'+esc(a.recommendation)+'</p><small>Limitations</small><p>'+esc(a.limitation)+'</p></div>';notice("AI explanation ready")});
  if($("rerun"))$("rerun").onclick=()=>work(async()=>{const fixed=await api("rerun",{run_id:r.id});await refresh();renderRun(fixed);notice("Corrected fixture rerun complete")});
  if($("feedback"))$("feedback").onclick=()=>work(async()=>{const feedback=await api("feedback",{run_id:r.id,reviewer:$("reviewer").value.trim()||"Developer"});await refresh();notice(feedback.map(f=>f.event.incident+": "+f.delivery.state).join(" · "))});
}
$("run").onclick=()=>work(async()=>{const caseId=$("case").value;const strategy=$("strategy").value;$("report-tag").textContent="Running";$("report").className="report-empty";$("report").innerHTML="<h3>Review in progress</h3><p>Reading Git diff, selecting checks and measuring the result…</p>";try{const r=await api("review",{case_id:caseId,strategy});await refresh();renderRun(r)}catch(e){$("report-tag").textContent="Error";$("report").textContent=e.message;throw e}});
const method={full:"Full suite",keyword:"Keyword",raw:"Groq + raw incidents",memory:"NeverAgain"};
function renderBenchmark(b){
  $("bench-results").className="";
  $("bench-results").innerHTML='<p>'+esc((b.archived?"Archived measured run · not executed on this server · ":"")+(b.live?"Live-requested comparison (inspect degraded counts)":"Offline comparison · local registry, not Hindsight performance"))+'</p><div class="table-scroll"><table><thead><tr><th>Method</th><th>Known caught</th><th>All defects</th><th>False alerts</th><th>Tests run</th><th>Wall time</th><th>Errors / degraded</th></tr></thead><tbody>'+Object.entries(b.summary).map(([key,v])=>'<tr><td><b>'+esc(method[key])+'</b></td><td>'+v.known_detected+'/'+v.known_total+'</td><td>'+v.all_detected+'/'+v.all_total+'</td><td>'+v.false_alerts+'/'+v.safe_total+'</td><td>'+v.tests+'</td><td>'+ms(v.wall_ms)+'</td><td>'+v.errors+' / '+v.degraded+'</td></tr>').join("")+'</tbody></table></div><p>'+esc(b.caveat)+'</p><details><summary>Per-change results and misses</summary><div class="table-scroll"><table><thead><tr><th>Change</th><th>Ground truth</th>'+Object.keys(b.summary).map(k=>'<th>'+esc(method[k])+'</th>').join("")+'</tr></thead><tbody>'+b.rows.map(r=>'<tr><td>'+esc(r.case)+'</td><td>'+esc(r.kind)+'</td>'+Object.keys(b.summary).map(k=>'<td>'+pill(r.runs[k].status)+' '+r.runs[k].tests.length+' tests</td>').join("")+'</tr>').join("")+'</tbody></table></div></details><div class="actions"><a class="export" href="/api/benchmark/'+esc(b.id)+'" download>Export measured JSON ↓</a></div>';
}
async function bench(live){await work(async()=>{notice("Running 12 changes × "+(live?4:3)+" methods. Please wait…");const b=await api("benchmark",{live});await refresh();renderBenchmark(b);notice("Measured benchmark completed")})}
$("benchmark").onclick=()=>bench(false);
$("live-benchmark").onclick=()=>{if(confirm("This uses up to 36 Hindsight and Groq requests. Check remaining credits first. Continue?"))bench(true)};
refresh().then(renderDiff).catch(e=>notice(e.message));
