import re, time, uuid, hashlib
from .catalog import CASES, TESTS, TEST_HASH, BASE_HASH, diff_for, run_tests, ids_for
from . import memory as m

def tokens(text): return set(re.findall(r"[a-z0-9]+",text.lower()))
def changed(diff): return "\n".join(x[1:] for x in diff.splitlines() if x.startswith(("+","-")) and not x.startswith(("+++","---")))

def local_pick(diff, records, aliases=True):
    # Hunk headings convey the function even if a changed line has no function name.
    content=changed(diff)+"\n"+"\n".join(x for x in diff.splitlines() if x.startswith("@@"))
    # For offline mode include a narrow context window from actual git diff.
    if aliases:
        scope=""
        scoped=[]
        for line in diff.splitlines():
            if line.startswith("@@"):
                scope=""
                continue
            if line.startswith(("+++","---","diff","index")): continue
            if re.match(r"^[ +\-]def ",line): scope=line[1:]
            if line.startswith(("+","-")): scoped.append(scope+" "+line[1:])
        content="\n".join(scoped)
    terms=tokens(content)
    scored=[]
    for i in records:
        vocab = i["aliases"] if aliases else [i["test"].removeprefix("test_")]
        score=sum(len(terms & tokens(v)) for v in vocab)
        if score: scored.append((score,i["id"],i))
    scored.sort(key=lambda x:(-x[0],x[1]))
    if not scored: return []
    return [x[2] for x in scored[:2] if x[0]>=max(1,scored[0][0]-1)]

def changed_functions(diff):
    """Nearest top-level definition in a trusted checkout diff, not a case label."""
    scope=None
    functions=set()
    complete=True
    for line in diff.splitlines():
        if line.startswith("@@"):
            match=re.search(r"@@.*?@@\s*def (\w+)\(",line)
            scope=match.group(1) if match else None
            continue
        if line.startswith(("+++","---","diff","index")): continue
        match=re.match(r"^[ +\-]def (\w+)\(",line)
        if match: scope=match.group(1)
        if line.startswith(("+","-")):
            if scope: functions.add(scope)
            else: complete=False
    return functions if complete else set()

def scoped_records(diff, records):
    functions=changed_functions(diff)
    # The first alias of every approved built-in incident is its actual function.
    return functions, [r for r in records if r.get("aliases") and r["aliases"][0] in functions]

def error_kind(exc):
    # No exception bodies, URLs, tokens or provider secrets in exported diagnostics.
    response=getattr(exc,"response",None)
    status=getattr(response,"status_code",None)
    return f"{type(exc).__name__} HTTP {status}" if isinstance(status,int) else type(exc).__name__

def review(case_id, strategy="memory", fixed=False, parent=None, records=None, persist=True, cloud=True):
    start=time.perf_counter()
    records=m.active_records() if records is None else records
    diff=diff_for(case_id,fixed)
    selection_diff=parent["diff"] if parent else diff
    facts=[]; notes=[]; usage={}; source=strategy; degraded=False; selection_path=strategy; selection_error=None
    chosen=[]
    before=m.CALLS
    if parent:
        chosen=[i for i in records if i["id"] in parent["incidents"]]
        ids=[t["test"] for t in parent["tests"]]
        source="verified rerun"
        reason="Re-executing the exact checks from the previous review against corrected code."
    elif strategy=="full":
        ids=list(TESTS); reason="Full reference suite; no memory selection."
    elif strategy=="keyword":
        chosen=local_pick(selection_diff,records,False)
        ids=ids_for(chosen); reason="Lexical overlap between changed lines and approved test names."
    elif strategy=="raw":
        if not (cloud and m.LIVE and m.GK): raise RuntimeError("Raw Groq baseline requires live mode and Groq")
        chosen,reason,usage=m.groq_pick(selection_diff,records,[])
        ids=ids_for(chosen); source="Groq + raw incidents"
    else:
        if cloud and m.LIVE:
            recalled,facts,state=m.recall(selection_diff,records)
            source=state
            if state=="hindsight":
                functions, scoped=scoped_records(selection_diff,recalled)
                _, registered=scoped_records(selection_diff,records)
                if functions and not registered:
                    chosen=[]
                    selection_path="scope_no_match"
                    reason="No approved incident covers the changed function(s): "+", ".join(sorted(functions))+". Full suite still required."
                elif functions and scoped and len(scoped)==1:
                    chosen=scoped
                    selection_path="hindsight_exact_scope"
                    reason="Hindsight recalled "+chosen[0]["id"]+"; approved function matches the changed scope. No extra model call needed."
                elif functions and not scoped:
                    chosen=registered
                    degraded=True
                    source="local fallback"
                    selection_path="recall_scope_miss"
                    notes.append("Hindsight did not recall the scoped approved lesson; using verified local registry.")
                    reason="Exact function match against locally approved records."
                elif recalled and m.GK:
                    candidates=scoped if functions else recalled
                    try:
                        chosen,reason,usage=m.groq_pick(selection_diff,candidates,facts)
                        selection_path="hindsight_groq"
                    except Exception as e:
                        degraded=True
                        selection_error=error_kind(e)
                        selection_path="ranking_fallback"
                        chosen=scoped if functions else local_pick(selection_diff,recalled)
                        notes.append("Groq ranking unavailable ("+selection_error+"); using scoped mapped checks only.")
                        reason="Conservative local relevance check of Hindsight-mapped records."
                else:
                    chosen=scoped if functions else []
                    selection_path="scope_only"
                    reason="No additional relevant approved checks could be selected."
                    if recalled and not m.GK:
                        degraded=True
                        notes.append("Groq not configured; only exact scoped matches are eligible.")
            else:
                degraded=True; source="local fallback"; selection_path="recall_fallback"; selection_error=state; notes.append("Hindsight recall unavailable; deterministic local fallback, not a live memory result.")
                chosen=local_pick(selection_diff,records)
                reason="Local registry alias matches."
        else:
            source="local registry"; degraded=True; selection_path="offline_registry"
            chosen=local_pick(selection_diff,records)
            reason="Offline alias matching against verified incident records; no Hindsight or Groq calls."
            notes.append("Offline mode: no semantic cloud recall.")
        ids=ids_for(chosen)
    runner=run_tests(case_id,ids,fixed) if ids else {"tests":[],"ms":0,"engine":"not run"}
    tests=runner["tests"]
    status="error" if any(t["status"]=="error" for t in tests) else "regression" if any(t["status"]=="fail" for t in tests) else "covered_pass" if tests else "unverified"
    result=dict(id=uuid.uuid4().hex[:12],created=m.now(),case_id=case_id,fixed=fixed,parent=parent["id"] if parent else None,
                strategy=strategy,source=source,degraded=degraded,selection_path=selection_path,selection_error=selection_error,diff=selection_diff if fixed and parent else diff,
                candidate_hash=hashlib.sha256((diff+BASE_HASH).encode()).hexdigest(),test_version=TEST_HASH,
                incidents=[i["id"] for i in chosen],facts=facts,reason=reason,notes=notes,tests=tests,
                total_tests=len(TESTS),status=status,runner=runner["engine"],test_ms=runner["ms"],
                wall_ms=round((time.perf_counter()-start)*1000,1),cloud_calls=m.CALLS-before,usage=usage)
    if persist: m.save("runs",result)
    return result

def feedback(run_id,reviewer):
    r=m.get("runs",run_id)
    if not r or not r["fixed"] or not r["parent"] or r["status"]!="covered_pass": raise ValueError("Requires a corrected passing rerun")
    old=m.get("runs",r["parent"])
    if not old or old["status"]!="regression" or old["case_id"]!=r["case_id"] or old["test_version"]!=r["test_version"]: raise ValueError("No matching failed run")
    passed={t["test"] for t in r["tests"] if t["status"]=="pass"}
    failed={t["test"] for t in old["tests"] if t["status"]=="fail"}
    if not failed or not failed<=passed: raise ValueError("Failed tests must pass")
    events=[]
    for i in m.active_records():
        if i["id"] not in old["incidents"] or i["test"] not in failed: continue
        key=f"feedback-{old['id']}-{i['id']}"
        with m.LOCK:
            item=m.save("events",dict(id=key,incident=i["id"],reviewer=reviewer,created=m.now(),failed_run=old["id"],passed_run=r["id"],test=i["test"],case_id=r["case_id"],description="Developer confirmed this historical regression was reproduced and corrected."))
            delivery=m.retain(key,f"NeverAgain checkout-lab verified feedback for {i['id']}: {i['title']}. Test {i['test']} failed on candidate {r['case_id']} and passed after restoration of verified fix. {i['fix']} Human reviewer confirmed. Event {key}.")
            events.append({"event":item,"delivery":delivery})
    if not events: raise ValueError("No approved incident linked to the failing checks; approve a new incident in Memory Library.")
    return events

def benchmark(live=False):
    """One frozen 12-case run. Initial 3 lessons only; held-out learning case isolated."""
    records=[i for i in m.active_records() if i["id"]!="BUG-004"]
    if len(records)!=3: raise ValueError("Approve the three historical incidents first.")
    strategies=["full","keyword","memory"]
    if live:
        if not (m.LIVE and m.HK and m.BANK and m.GK): raise ValueError("Live benchmark requires both configured APIs.")
        if m.CAP-m.CALLS<36: raise ValueError("Live benchmark needs up to 36 remaining request attempts; adjust cap intentionally after checking credits.")
        strategies=["full","keyword","raw","memory"]
    results=[]
    for cid,case in CASES.items():
        row={"case":cid,"kind":case["kind"],"expected_test":case["broken"],"runs":{}}
        for st in strategies:
            attempt_start=time.perf_counter(); attempts_before=m.CALLS
            try:
                r=review(cid,st,records=records,persist=False,cloud=live)
                row["runs"][st]={k:r[k] for k in ("status","source","degraded","wall_ms","test_ms","cloud_calls","usage","selection_path","selection_error","reason","notes","incidents")}
                row["runs"][st]["tests"]=[{"test":t["test"],"status":t["status"]} for t in r["tests"]]
            except Exception as e:
                row["runs"][st]={"status":"error","source":error_kind(e),"degraded":True,"wall_ms":round((time.perf_counter()-attempt_start)*1000,1),"test_ms":None,"tests":[],"cloud_calls":m.CALLS-attempts_before,"selection_error":error_kind(e)}
        results.append(row)
    summary={}
    for st in strategies:
        known=[r for r in results if r["kind"]=="known"]
        safe=[r for r in results if r["kind"]=="safe"]
        all_bad=[r for r in results if r["expected_test"]]
        def detected(r): return any(t["test"]==r["expected_test"] and t["status"]=="fail" for t in r["runs"][st]["tests"])
        summary[st]={"known_detected":sum(detected(r) for r in known),"known_total":len(known),
                     "all_detected":sum(detected(r) for r in all_bad),"all_total":len(all_bad),
                     "false_alerts":sum(r["runs"][st]["status"]=="regression" for r in safe),"safe_total":len(safe),
                     "misses":[r["case"] for r in all_bad if not detected(r)],
                     "tests":sum(len(r["runs"][st]["tests"]) for r in results),
                     "wall_ms":round(sum(r["runs"][st]["wall_ms"] or 0 for r in results),1),
                     "errors":sum(r["runs"][st]["status"]=="error" for r in results),
                     "degraded":sum(r["runs"][st]["degraded"] for r in results),
                     "cloud_calls":sum(r["runs"][st]["cloud_calls"] for r in results)}
    data=dict(id=uuid.uuid4().hex[:12],created=m.now(),live=live,rows=results,summary=summary,test_version=TEST_HASH,selection_version="scope-v2",
              caveat="Synthetic fixed 12-case set, one repeat. Four known regressions, four safe changes, two novel and two rewards changes. Offline registry matching is not Hindsight performance. Full suite remains required.")
    return m.save("benchmarks",data)
