import os, base64, hmac, binascii, asyncio, json
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from typing import Literal
from . import memory as m
from .catalog import ROOT, CASES, INCIDENTS, TESTS, ENGINE, diff_for, TEST_HASH
from .agent import review, feedback, benchmark

app=FastAPI(title="NeverAgain",docs_url=None,redoc_url=None,openapi_url=None)
HOSTED = os.getenv("NEVERAGAIN_HOSTED") == "1" or os.getenv("RENDER") == "true"
HOSTNAME = os.getenv("RENDER_EXTERNAL_HOSTNAME","").lower()
DEMO_PASSWORD = os.getenv("NEVERAGAIN_DEMO_PASSWORD","")
MUTATIONS = asyncio.Lock()

def authorized(request):
    try:
        scheme, value = request.headers.get("authorization","").split(" ",1)
        decoded = base64.b64decode(value,validate=True)
        return scheme.lower()=="basic" and hmac.compare_digest(decoded, ("demo:"+DEMO_PASSWORD).encode())
    except (ValueError, binascii.Error):
        return False

@app.get("/healthz")
def health():
    return {"ok":True}

@app.middleware("http")
async def local_only(request: Request, call_next):
    # Local remains localhost-only. Hosted demo fails closed without a strong shared password.
    if request.url.path=="/healthz" and request.method=="GET":
        return await call_next(request)
    host=request.headers.get("host","").split(":")[0].lower()
    if HOSTED:
        if not HOSTNAME or len(DEMO_PASSWORD)<20:
            return JSONResponse({"detail":"Hosted demo configuration incomplete"},status_code=503)
        if host!=HOSTNAME:
            return JSONResponse({"detail":"Unexpected host"},status_code=403)
        if not authorized(request):
            return JSONResponse({"detail":"Demo sign-in required"},status_code=401,
                                headers={"WWW-Authenticate":'Basic realm="NeverAgain demo", charset="UTF-8"',"Cache-Control":"no-store"})
    elif host not in {"127.0.0.1","localhost","testserver"}:
        return JSONResponse({"detail":"Localhost only"},status_code=403)
    origin=request.headers.get("origin")
    mutation=request.method not in {"GET","HEAD","OPTIONS"}
    allowed={"https://"+request.headers.get("host","")} if HOSTED else {"http://"+request.headers.get("host",""),"https://"+request.headers.get("host","")}
    if (origin and origin not in allowed) or (HOSTED and mutation and origin not in allowed):
        return JSONResponse({"detail":"Cross-origin request blocked"},status_code=403)
    if HOSTED and mutation:
        # One compute/cloud action at a time; do not queue competing requests.
        if MUTATIONS.locked():
            return JSONResponse({"detail":"Another demo action is running"},status_code=429)
        async with MUTATIONS:
            response=await call_next(request)
    else:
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
class Analysis(BaseModel):
    run_id: str
class Evaluation(BaseModel):
    live: bool=False

def call(fn,*args,**kwargs):
    try: return fn(*args,**kwargs)
    except ValueError as e: raise HTTPException(400,str(e))
    except RuntimeError as e: raise HTTPException(409,str(e))

def saved_benchmark():
    # The separately published measured report is read-only, not a new hosted run.
    try:
        b=json.loads((ROOT/"benchmark_v2.json").read_text(encoding="utf-8-sig"))
        if b.get("selection_version")=="scope-v2" and b.get("test_version")==TEST_HASH and len(b.get("rows",[]))==12:
            return dict(b,archived=True)
    except (OSError,ValueError,TypeError,AttributeError):
        pass
    return None

@app.get("/api/state")
def state():
    rec=[dict(i,cloud_retained=m.synced(i["id"])) for i in m.items("incidents")]
    benchmarks=m.items("benchmarks")[:5]
    archived=saved_benchmark()
    if archived and not any(b["id"]==archived["id"] for b in benchmarks):
        benchmarks=(benchmarks+[archived])[:5]
    return {"integration":m.status(),"runner":ENGINE,"suite_size":len(TESTS),"incidents":rec,
            "pending":[{k:i[k] for k in ("id","title","symptom","cause","fix","test","node")} for i in INCIDENTS if i["id"] not in {r["id"] for r in rec}],
            "runs":m.items("runs")[:30],"events":m.items("events"),
            "benchmarks":benchmarks,"cases":[{k:c[k] for k in ("id","title","description")} for c in CASES.values()]}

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

@app.post("/api/analysis")
def analyze(body:Analysis):
    return call(m.explain_review,body.run_id)

@app.post("/api/benchmark")
def evaluate(body:Evaluation): return call(benchmark,body.live)

@app.get("/api/benchmark/{benchmark_id}")
def export(benchmark_id:str):
    b=m.get("benchmarks",benchmark_id)
    if not b:
        archived=saved_benchmark()
        if archived and archived["id"]==benchmark_id: b=archived
    if not b: raise HTTPException(404,"Unknown benchmark")
    return JSONResponse(b,headers={"Content-Disposition":f'attachment; filename="neveragain-{benchmark_id}.json"'})

@app.get("/")
def home(): return FileResponse(ROOT/"app"/"web"/"index.html")
app.mount("/static",StaticFiles(directory=ROOT/"app"/"web"),name="static")
