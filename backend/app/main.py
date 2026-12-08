import os, io, zipfile, json, subprocess, tempfile, shutil
from fastapi import FastAPI, Depends, HTTPException, UploadFile, File, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse, JSONResponse
from pydantic import BaseModel
from typing import Optional, List
import httpx
from .languages import LANGUAGES
from .executor import execute_code, execute_local
from .auth import get_current_user
from . import db

app = FastAPI(title="TeleCode Studio", version="1.0.0")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_credentials=True, allow_methods=["*"], allow_headers=["*"])

class FileIn(BaseModel):
    path: str; content: str = ""
class ExecuteIn(BaseModel):
    language: str; code: str = ""; stdin: str = ""; files: Optional[List[FileIn]] = None
class ProjectIn(BaseModel):
    name: str = "Untitled"; files: List[FileIn] = []
class ShareIn(BaseModel):
    project_id: Optional[str] = None; code: Optional[str] = None; language: Optional[str] = None; files: Optional[List[FileIn]] = None
class GithubIn(BaseModel):
    repo_url: str
class AIIn(BaseModel):
    code: str = ""; language: str = "python"; prompt: str = ""

@app.get("/health")
def health(): return {"status":"ok","service":"TeleCode Studio"}

@app.get("/api/languages")
def languages():
    return [{"id":k,"name":v["name"],"judge0_id":v["judge0_id"],"extension":v["extension"],"monaco":v["monaco"],"local":v["local"],"preview":bool(v.get("preview"))} for k,v in LANGUAGES.items()]

@app.post("/api/execute")
async def execute(body: ExecuteIn):
    files=[f.model_dump() for f in body.files] if body.files else None
    return await execute_code(body.language, body.code, body.stdin, files)

@app.post("/api/terminal/run")
async def terminal_run(body: ExecuteIn):
    files=[f.model_dump() for f in body.files] if body.files else None
    return await execute_code(body.language, body.code, body.stdin, files)

@app.post("/api/projects")
def create_proj(body: ProjectIn, user=Depends(get_current_user)):
    pid=db.create_project(user.get("id",0), body.name)
    db.save_project(pid, body.name, [f.model_dump() for f in body.files])
    return db.get_project(pid)

@app.get("/api/projects")
def list_proj(user=Depends(get_current_user)): return db.list_projects(user.get("id",0))

@app.get("/api/projects/{pid}")
def get_proj(pid: str):
    p=db.get_project(pid)
    if not p: raise HTTPException(404,"Project not found")
    return p

@app.put("/api/projects/{pid}")
def put_proj(pid: str, body: ProjectIn):
    if not db.get_project(pid): raise HTTPException(404,"Project not found")
    db.save_project(pid, body.name, [f.model_dump() for f in body.files]); return db.get_project(pid)

@app.delete("/api/projects/{pid}")
def del_proj(pid: str): db.delete_project(pid); return {"ok":True}

@app.post("/api/projects/{pid}/export")
def export_proj(pid: str):
    p=db.get_project(pid)
    if not p: raise HTTPException(404,"Project not found")
    buf=io.BytesIO()
    with zipfile.ZipFile(buf,"w",zipfile.ZIP_DEFLATED) as z:
        for f in p["files"]: z.writestr(f["path"], f["content"])
    buf.seek(0)
    return StreamingResponse(buf, media_type="application/zip", headers={"Content-Disposition":f'attachment; filename="{p["name"]}.zip"'})

@app.post("/api/import/zip")
async def import_zip(file: UploadFile = File(...), user=Depends(get_current_user)):
    data=await file.read()
    if len(data)>10*1024*1024: raise HTTPException(413,"ZIP too large (max 10MB)")
    try: z=zipfile.ZipFile(io.BytesIO(data))
    except Exception: raise HTTPException(400,"Invalid ZIP")
    files=[]
    for name in z.namelist():
        if name.endswith("/"): continue
        if sum(len(x) for x in files)>2*1024*1024: break
        files.append({"path":name,"content":z.read(name).decode(errors="replace")})
    pid=db.create_project(user.get("id",0), file.filename.replace(".zip","") or "Imported")
    db.save_project(pid, file.filename.replace(".zip",""), files); return db.get_project(pid)

@app.post("/api/import/github")
async def import_github(body: GithubIn, user=Depends(get_current_user)):
    url=body.repo_url.strip()
    if "github.com" not in url: raise HTTPException(400,"Only github.com URLs supported")
    tmp=tempfile.mkdtemp()
    try:
        token=os.getenv("GITHUB_TOKEN","")
        cloned=False
        if shutil.which("git"):
            env=dict(os.environ)
            clone_url=url
            if token and "https://" in url: clone_url=url.replace("https://", f"https://{token}@")
            r=subprocess.run(["git","clone","--depth","1",clone_url,tmp+"/repo"], capture_output=True, timeout=60, env=env)
            cloned=(r.returncode==0)
            if not cloned and token=="":
                raise HTTPException(400, "Clone failed — repo may be private. Set GITHUB_TOKEN for authorized private repos. Error: "+r.stderr.decode(errors='replace')[:500])
            if not cloned: raise HTTPException(400, "Clone failed: "+r.stderr.decode(errors='replace')[:500])
        else:
            # codeload fallback
            parts=url.rstrip("/").replace(".git","").split("github.com/")[-1]
            async with httpx.AsyncClient(timeout=60, follow_redirects=True) as c:
                headers={"Authorization":f"token {token}"} if token else {}
                resp=await c.get(f"https://codeload.github.com/{parts}/zip/refs/heads/main", headers=headers)
                if resp.status_code!=200: raise HTTPException(400,f"GitHub download failed {resp.status_code} — private repo needs GITHUB_TOKEN")
                z=zipfile.ZipFile(io.BytesIO(resp.content)); z.extractall(tmp+"/repo")
        base=tmp+"/repo"
        files=[]; total=0
        for root,dirs,fnames in os.walk(base):
            if ".git" in root: continue
            dirs[:]=[d for d in dirs if d not in (".git","node_modules","__pycache__")]
            for fn in fnames:
                p=os.path.join(root,fn); rel=os.path.relpath(p,base); total+=os.path.getsize(p)
                if total>5*1024*1024: raise HTTPException(413,"Repo too large (max 5MB imported)")
                try: files.append({"path":rel,"content":open(p,errors="replace").read()})
                except Exception: pass
        name=parts.split("/")[-1] if "/" in url else "GitHub Project"
        pid=db.create_project(user.get("id",0), name); db.save_project(pid,name,files); return db.get_project(pid)
    finally: shutil.rmtree(tmp, ignore_errors=True)

@app.post("/api/share")
def share(body: ShareIn):
    if body.project_id:
        p=db.get_project(body.project_id)
        if not p: raise HTTPException(404,"Project not found")
        snap=p
    else: snap={"language":body.language,"code":body.code,"files":[f.model_dump() for f in body.files] if body.files else []}
    token=db.create_share(snap); return {"token":token,"url":f"/s/{token}"}

@app.get("/api/share/{token}")
def get_share(token: str):
    s=db.get_share(token)
    if not s: raise HTTPException(404,"Share not found")
    return s

@app.post("/api/ai/assist")
async def ai_assist(body: AIIn):
    prompt=f"Language: {body.language}\nCode:\n{body.code}\n\nRequest: {body.prompt}"
    if os.getenv("OPENAI_API_KEY"):
        async with httpx.AsyncClient(timeout=60) as c:
            r=await c.post("https://api.openai.com/v1/chat/completions", headers={"Authorization":f"Bearer {os.getenv('OPENAI_API_KEY')}"}, json={"model":os.getenv("OPENAI_MODEL","gpt-4o-mini"),"messages":[{"role":"user","content":prompt}]})
            r.raise_for_status(); return {"result":r.json()["choices"][0]["message"]["content"],"provider":"openai"}
    if os.getenv("GEMINI_API_KEY"):
        key=os.getenv("GEMINI_API_KEY")
        async with httpx.AsyncClient(timeout=60) as c:
            r=await c.post(f"https://generativelanguage.googleapis.com/v1beta/models/gemini-1.5-flash:generateContent?key={key}", json={"contents":[{"parts":[{"text":prompt}]}]})
            r.raise_for_status(); return {"result":r.json()["candidates"][0]["content"]["parts"][0]["text"],"provider":"gemini"}
    if os.getenv("GROQ_API_KEY"):
        async with httpx.AsyncClient(timeout=60) as c:
            r=await c.post("https://api.groq.com/openai/v1/chat/completions", headers={"Authorization":f"Bearer {os.getenv('GROQ_API_KEY')}"}, json={"model":"llama-3.3-70b-versatile","messages":[{"role":"user","content":prompt}]})
            r.raise_for_status(); return {"result":r.json()["choices"][0]["message"]["content"],"provider":"groq"}
    return JSONResponse(status_code=501, content={"detail":"AI not configured — set OPENAI_API_KEY, GEMINI_API_KEY or GROQ_API_KEY"})

@app.websocket("/ws/terminal")
async def ws_terminal(ws: WebSocket):
    await ws.accept()
    try:
        while True:
            data=await ws.receive_json()
            lang=data.get("language","python"); code=data.get("code",""); stdin=data.get("stdin","")
            files=data.get("files")
            await ws.send_json({"type":"status","data":"running"})
            # Local streaming attempt for simple cases, else execute
            result=await execute_code(lang, code, stdin, files)
            for line in (result.get("stdout") or "").splitlines(): await ws.send_json({"type":"stdout","data":line})
            for line in (result.get("stderr") or "").splitlines(): await ws.send_json({"type":"stderr","data":line})
            if result.get("compile_output"): await ws.send_json({"type":"stderr","data":result["compile_output"]})
            await ws.send_json({"type":"done","data":result})
    except WebSocketDisconnect: pass
    except Exception as e:
        try: await ws.send_json({"type":"error","data":str(e)})
        except Exception: pass


# Serve built Mini App frontend (same-origin) when a dist build is present
import os as _os
from fastapi.staticfiles import StaticFiles as _SF
_DIST = _os.getenv("FRONTEND_DIST") or _os.path.join(_os.path.dirname(__file__), "..", "..", "frontend", "dist")
if _os.path.isdir(_DIST):
    app.mount("/", _SF(directory=_DIST, html=True), name="frontend")
