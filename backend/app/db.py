import os, sqlite3, json, uuid, time
DATA_DIR = os.getenv("DATA_DIR", os.path.join(os.path.dirname(__file__),"..","..","data"))
os.makedirs(DATA_DIR, exist_ok=True)
DB_PATH = os.path.join(DATA_DIR, "telecode.db")
def conn():
    c = sqlite3.connect(DB_PATH); c.row_factory = sqlite3.Row; return c
def init_db():
    c=conn()
    c.executescript("""
    CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY, username TEXT, first_name TEXT, created_at REAL);
    CREATE TABLE IF NOT EXISTS projects(id TEXT PRIMARY KEY, user_id INTEGER, name TEXT, created_at REAL, updated_at REAL);
    CREATE TABLE IF NOT EXISTS files(id INTEGER PRIMARY KEY AUTOINCREMENT, project_id TEXT, path TEXT, content TEXT, UNIQUE(project_id,path));
    CREATE TABLE IF NOT EXISTS shares(token TEXT PRIMARY KEY, snapshot TEXT, created_at REAL);
    """); c.commit(); c.close()
def create_project(user_id, name):
    pid=str(uuid.uuid4()); now=time.time(); c=conn(); c.execute("INSERT INTO projects VALUES(?,?,?,?,?)",(pid,user_id,name,now,now)); c.commit(); c.close(); return pid
def list_projects(user_id):
    c=conn(); rows=c.execute("SELECT * FROM projects WHERE user_id=? OR ? =0 ORDER BY updated_at DESC",(user_id,user_id)).fetchall(); c.close(); return [dict(r) for r in rows]
def get_project(pid):
    c=conn(); p=c.execute("SELECT * FROM projects WHERE id=?",(pid,)).fetchone()
    if not p: c.close(); return None
    files=c.execute("SELECT path,content FROM files WHERE project_id=?",(pid,)).fetchall(); c.close()
    d=dict(p); d["files"]=[dict(f) for f in files]; return d
def save_project(pid, name, files):
    c=conn(); c.execute("UPDATE projects SET name=?, updated_at=? WHERE id=?",(name,time.time(),pid)); c.execute("DELETE FROM files WHERE project_id=?",(pid,))
    for f in files: c.execute("INSERT INTO files(project_id,path,content) VALUES(?,?,?)",(pid,f["path"],f.get("content","")))
    c.commit(); c.close()
def delete_project(pid):
    c=conn(); c.execute("DELETE FROM projects WHERE id=?",(pid,)); c.execute("DELETE FROM files WHERE project_id=?",(pid,)); c.commit(); c.close()
def create_share(snapshot):
    token=uuid.uuid4().hex[:16]; c=conn(); c.execute("INSERT INTO shares VALUES(?,?,?)",(token,json.dumps(snapshot),time.time())); c.commit(); c.close(); return token
def get_share(token):
    c=conn(); r=c.execute("SELECT snapshot FROM shares WHERE token=?",(token,)).fetchone(); c.close()
    return json.loads(r["snapshot"]) if r else None
init_db()
