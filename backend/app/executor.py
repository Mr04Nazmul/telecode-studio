import os, time, base64, tempfile, subprocess, resource, shutil
import httpx
from .languages import LANGUAGES, normalize

MAX_EXEC = int(os.getenv("MAX_EXEC_SECONDS","5"))
MAX_MEM_MB = int(os.getenv("MAX_MEMORY_MB","256"))
MAX_OUT = 65536

def _limits():
    resource.setrlimit(resource.RLIMIT_CPU, (MAX_EXEC+1, MAX_EXEC+1))
    resource.setrlimit(resource.RLIMIT_AS, (MAX_MEM_MB*1024*1024, MAX_MEM_MB*1024*1024))
    resource.setrlimit(resource.RLIMIT_FSIZE, (1024*1024, 1024*1024))
    # NOTE: RLIMIT_NPROC is intentionally NOT set — it counts all processes of the
    # host user, so a low value breaks Node.js thread creation and gcc on shared hosts.

def _run_cmd(cmd, cwd, stdin, timeout):
    start=time.time()
    try:
        p=subprocess.run(cmd, cwd=cwd, input=stdin.encode(), capture_output=True, timeout=timeout, preexec_fn=_limits, env={"PATH":os.environ.get("PATH","/usr/bin:/bin:/usr/local/bin"),"HOME":cwd,"LANG":"C.UTF-8"})
        return p, int((time.time()-start)*1000)
    except subprocess.TimeoutExpired as e:
        return e, int((time.time()-start)*1000)

async def execute_judge0(lang_key, code, stdin):
    cfg=LANGUAGES[lang_key]
    url=os.getenv("JUDGE0_URL","https://ce.judge0.com").rstrip("/")
    payload={"language_id":cfg["judge0_id"],"source_code":base64.b64encode(code.encode()).decode(),"stdin":base64.b64encode((stdin or "").encode()).decode()}
    headers={}
    if os.getenv("JUDGE0_AUTH_TOKEN"): headers["X-Auth-Token"]=os.getenv("JUDGE0_AUTH_TOKEN")
    async with httpx.AsyncClient(timeout=30) as client:
        r=await client.post(f"{url}/submissions?wait=true&base64_encoded=true", json=payload, headers=headers)
        r.raise_for_status(); d=r.json()
    def dec(x):
        try: return base64.b64decode(x).decode(errors="replace") if x else ""
        except Exception: return x or ""
    status=d.get("status",{}).get("description","Unknown")
    return {"stdout":dec(d.get("stdout"))[:MAX_OUT],"stderr":dec(d.get("stderr"))[:MAX_OUT],"compile_output":dec(d.get("compile_output"))[:MAX_OUT],"status":status,"time_ms":int(float(d.get("time") or 0)*1000),"memory_kb":d.get("memory"),"exit_code":d.get("exit_code")}

def execute_local(lang_key, code, stdin, files=None):
    cfg=LANGUAGES[lang_key]
    tmp=tempfile.mkdtemp(prefix="telecode-")
    try:
        main_file=os.path.join(tmp, f"main.{cfg['extension']}")
        if files:
            for f in files:
                p=os.path.join(tmp, os.path.normpath(f["path"]))
                if not p.startswith(tmp): continue
                os.makedirs(os.path.dirname(p), exist_ok=True)
                open(p,"w").write(f.get("content",""))
            # find main-like file
            for cand in files:
                if cand["path"].startswith("main."): main_file=os.path.join(tmp,cand["path"]); break
            else:
                if files: main_file=os.path.join(tmp, files[0]["path"])
        else:
            open(main_file,"w").write(code)
        compile_output=""
        if cfg.get("compile"):
            cmd=[c.replace("{file}",main_file).replace("{dir}",tmp) for c in cfg["compile"]]
            # check tool exists
            if shutil.which(cmd[0]) is None and cmd[0] not in ("npx",):
                return {"stdout":"","stderr":f"Compiler not found locally: {cmd[0]}. Use Judge0 mode.","compile_output":"","status":"runtime_error","time_ms":0,"memory_kb":None,"exit_code":127}
            res, elapsed = _run_cmd(cmd, tmp, "", MAX_EXEC+10)
            if isinstance(res, subprocess.TimeoutExpired):
                return {"stdout":"","stderr":"Compilation timed out","compile_output":"","status":"timeout","time_ms":elapsed,"memory_kb":None,"exit_code":None}
            compile_output=(res.stdout+res.stderr).decode(errors="replace")[:MAX_OUT]
            if res.returncode!=0:
                return {"stdout":"","stderr":"","compile_output":compile_output,"status":"compile_error","time_ms":elapsed,"memory_kb":None,"exit_code":res.returncode}
        run_cmd=[c.replace("{file}",main_file).replace("{dir}",tmp) for c in cfg["run"]]
        if shutil.which(run_cmd[0]) is None and not os.path.exists(run_cmd[0]):
            return {"stdout":"","stderr":f"Runtime not found locally: {run_cmd[0]}. Use Judge0 mode (EXECUTOR_MODE=judge0).","compile_output":compile_output,"status":"runtime_error","time_ms":0,"memory_kb":None,"exit_code":127}
        res, elapsed = _run_cmd(run_cmd, tmp, stdin or "", MAX_EXEC)
        if isinstance(res, subprocess.TimeoutExpired):
            out=(res.stdout or b"").decode(errors="replace")[:MAX_OUT] if res.stdout else ""
            return {"stdout":out,"stderr":"Execution timed out","compile_output":compile_output,"status":"timeout","time_ms":elapsed,"memory_kb":None,"exit_code":None}
        try:
            usage=resource.getrusage(resource.RUSAGE_CHILDREN); mem=usage.ru_maxrss
        except Exception: mem=None
        status="success" if res.returncode==0 else "runtime_error"
        return {"stdout":res.stdout.decode(errors="replace")[:MAX_OUT],"stderr":res.stderr.decode(errors="replace")[:MAX_OUT],"compile_output":compile_output,"status":status,"time_ms":elapsed,"memory_kb":mem,"exit_code":res.returncode}
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

async def execute_code(language, code, stdin="", files=None):
    key=normalize(language); cfg=LANGUAGES.get(key)
    if not cfg: return {"stdout":"","stderr":f"Unsupported language: {language}","compile_output":"","status":"error","time_ms":0,"memory_kb":None,"exit_code":None}
    if cfg.get("preview"):
        html=code
        if files:
            idx=[f for f in files if f["path"].endswith("index.html")]
            if idx: html=idx[0]["content"]
        return {"stdout":"","stderr":"","compile_output":"","status":"preview","time_ms":0,"memory_kb":None,"exit_code":0,"preview_html":html}
    mode=os.getenv("EXECUTOR_MODE","auto").lower()
    use_judge = mode=="judge0" or (mode=="auto" and not cfg.get("local"))
    if use_judge and cfg.get("judge0_id"):
        try: return await execute_judge0(key, code, stdin)
        except Exception as e:
            if cfg.get("local"): return execute_local(key, code, stdin, files)
            return {"stdout":"","stderr":f"Judge0 error: {e}","compile_output":"","status":"runtime_error","time_ms":0,"memory_kb":None,"exit_code":None}
    return execute_local(key, code, stdin, files)
