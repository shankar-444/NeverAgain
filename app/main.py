from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from typing import Literal
from . import memory as m
from .catalog import ROOT, CASES, INCIDENTS, TESTS, ENGINE, diff_for, TEST_HASH
from .agent import review, feedback, benchmark

app=FastAPI(title="NeverAgain",docs_url=None,redoc_url=None,openapi_url=None)

@app.middleware("http")
async def local_only(request: Request, call_next):
    # Local workstation demo only. Reject browser cross-origin mutations and DNS rebinding.
    host=request.headers.get("host","").split(":")[0]
    if host not in {"127.0.0.1","localhost","testserver"}:
        return JSONResponse({"detail":"Localhost only"},status_code=403)
    origin=request.headers.get("origin")
    if origin and origin not in {"http://"+request.headers.get("host",""),"https://"+request.headers.get("host","")}:
        return JSONResponse({"detail":"Cross-origin request blocked"},status_code=403)
    response=await call_next(request)
    response.headers["X-Content-Type-Options"]="nosniff"
    response.headers["Cache-Control"]="no-store"
    response.headers["Content-Security-Policy"]="default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'"
    return response

class Approval(BaseModel):
    reviewer: str = Field(min_length=1,max_length=80)
class Review(BaseModel):
    case_id: str
    strategy: Literal["memory","full","keyword","raw"]="memory"
class Rerun(BaseModel):
    run_id: str
class Feedback(BaseModel):
    run_id: str
    reviewer: str = Field(min_length=1,max_length=80)
class Evaluation(BaseModel):
    live: bool=False

def call(fn,*args,**kwargs):
    try: return fn(*args,**kwargs)
    except ValueError as e: raise HTTPException(400,str(e))
    except RuntimeError as e: raise HTTPException(409,str(e))

@app.get("/api/state")
def state():
    rec=[dict(i,cloud_retained=m.synced(i["id"])) for i in m.items("incidents")]
    return {"integration":m.status(),"runner":ENGINE,"suite_size":len(TESTS),"incidents":rec,
            "pending":[{k:i[k] for k in ("id","title","symptom","cause","fix","test","node")} for i in INCIDENTS if i["id"] not in {r["id"] for r in rec}],
            "runs":m.items("runs")[:30],"events":m.items("events"),
            "benchmarks":m.items("benchmarks")[:5],"cases":[{k:c[k] for k in ("id","title","description")} for c in CASES.values()]}

@app.get("/api/cases/{case_id}")
def case_detail(case_id:str):
    if case_id not in CASES: raise HTTPException(404,"Unknown case")
    return {"diff":diff_for(case_id),"title":CASES[case_id]["title"],"description":CASES[case_id]["description"]}

@app.post("/api/incidents/{incident_id}/approve")
def approve(incident_id:str, body:Approval): return call(m.verify_incident,incident_id,body.reviewer)

@app.post("/api/seed")
def seed(body:Approval):
    ids=["BUG-001","BUG-002","BUG-003"]
    if m.get("incidents","BUG-004"): ids.append("BUG-004")
    return [call(m.verify_incident,i,body.reviewer) for i in ids]

@app.post("/api/review")
def make_review(body:Review):
    if body.case_id not in CASES: raise HTTPException(404,"Unknown case")
    return call(review,body.case_id,body.strategy)

@app.post("/api/rerun")
def rerun(body:Rerun):
    r=m.get("runs",body.run_id)
    if not r or r["fixed"] or r["status"]!="regression": raise HTTPException(400,"Select a failed candidate review")
    if r["test_version"]!=TEST_HASH: raise HTTPException(409,"Test version changed; review again")
    return call(review,r["case_id"],r["strategy"],fixed=True,parent=r)

@app.post("/api/feedback")
def retain_feedback(body:Feedback): return call(feedback,body.run_id,body.reviewer)

@app.post("/api/benchmark")
def evaluate(body:Evaluation): return call(benchmark,body.live)

@app.get("/api/benchmark/{benchmark_id}")
def export(benchmark_id:str):
    b=m.get("benchmarks",benchmark_id)
    if not b: raise HTTPException(404,"Unknown benchmark")
    return JSONResponse(b,headers={"Content-Disposition":f'attachment; filename="neveragain-{benchmark_id}.json"'})

@app.get("/")
def home(): return FileResponse(ROOT/"app"/"web"/"index.html")
app.mount("/static",StaticFiles(directory=ROOT/"app"/"web"),name="static")
