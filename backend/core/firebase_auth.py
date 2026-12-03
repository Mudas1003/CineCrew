import os
import json
from core.deployment import allowed_origins
from pathlib import Path
from datetime import timedelta
from contextvars import ContextVar
import firebase_admin
from firebase_admin import auth, credentials, firestore
from fastapi import Request, HTTPException, APIRouter
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from core.database import get_db
from starlette.concurrency import run_in_threadpool

uid_context = ContextVar("uid", default=None)
router = APIRouter(prefix="/api/session")
COOKIE = "cinecrew_session"

def admin(uid):
    return bool(uid and uid == os.getenv("CINECREW_ADMIN_UID"))

def initialize():
    if not firebase_admin._apps:
        raw = os.getenv("FIREBASE_SERVICE_ACCOUNT_JSON")
        path = os.getenv("GOOGLE_APPLICATION_CREDENTIALS") or str(Path(__file__).resolve().parent.parent / "firebase-service-account.json")
        project = os.getenv("FIREBASE_PROJECT_ID", "cinecrew-95dda")
        try:
            credential = credentials.Certificate(json.loads(raw) if raw else path)
            if credential.project_id != project:
                raise ValueError("Firebase project mismatch")
        except Exception:
            raise RuntimeError("Firebase service account configuration is invalid or missing") from None
        firebase_admin.initialize_app(credential, {"projectId": project})
    with get_db() as db:
        cols = {r[1] for r in db.execute("PRAGMA table_info(projects)")}
        if "owner_uid" not in cols:
            db.execute("ALTER TABLE projects ADD COLUMN owner_uid TEXT")
        db.execute("CREATE INDEX IF NOT EXISTS idx_project_owner ON projects(owner_uid)")
        owner = os.getenv("CINECREW_ADMIN_UID")
        if owner:
            db.execute("UPDATE projects SET owner_uid=? WHERE owner_uid IS NULL", (owner,))
        db.execute("CREATE TABLE IF NOT EXISTS user_workspace (uid TEXT PRIMARY KEY, project_id TEXT, page TEXT NOT NULL)")

def verify(cookie):
    return auth.verify_session_cookie(cookie, check_revoked=True)["uid"]

def owned(uid, pid):
    with get_db() as db:
        return db.execute("SELECT 1 FROM projects WHERE id=? AND owner_uid=?", (pid,uid)).fetchone() is not None

async def guard(request, call_next):
    path = request.url.path.rstrip("/")
    if not path.startswith("/api/") or request.method == "OPTIONS":
        return await call_next(request)
    if request.method not in ("GET", "HEAD", "OPTIONS"):
        origin = request.headers.get("origin")
        allowed = allowed_origins()
        if origin not in allowed:
            return JSONResponse({"detail":"Origin not allowed"},403)
    if path in ("/api/session/login", "/api/session/logout"):
        return await call_next(request)
    try:
        uid = await run_in_threadpool(verify, request.cookies.get(COOKIE, ""))
    except Exception:
        return JSONResponse({"detail":"Sign in again"},401)
    if path.startswith("/api/projects/") and path != "/api/projects/documents/types":
        pid = path.split("/")[3]
        if not await run_in_threadpool(owned, uid, pid):
            return JSONResponse({"detail":"Production not found"},404)
    elif path.startswith("/api/ai-settings") and not admin(uid):
        return JSONResponse({"detail":"Administrator only"},403)
    token = uid_context.set(uid)
    try:
        return await call_next(request)
    finally:
        uid_context.reset(token)

class Login(BaseModel):
    token: str

@router.post("/login")
def login(value: Login):
    try:
        claims = auth.verify_id_token(value.token, check_revoked=True)
        if claims.get("firebase", {}).get("sign_in_provider") != "google.com":
            raise ValueError("Google login required")
        cookie = auth.create_session_cookie(value.token, expires_in=timedelta(days=5))
    except Exception:
        raise HTTPException(401,"Google session could not be verified")
    response = JSONResponse({"uid":claims["uid"], "admin":admin(claims["uid"])})
    response.set_cookie(COOKIE,cookie,max_age=432000,httponly=True,samesite="lax",secure=os.getenv("CINECREW_SECURE_COOKIE")=="1",path="/")
    return response

@router.post("/logout")
def logout():
    response=JSONResponse({"ok":True}); response.delete_cookie(COOKIE,path="/",secure=os.getenv("CINECREW_SECURE_COOKIE")=="1",httponly=True,samesite="lax"); return response

class Workspace(BaseModel):
    project_id: str | None = None
    page: str = "Overview"

@router.get("/workspace")
def workspace():
    uid=uid_context.get()
    with get_db() as db:
        row=db.execute("SELECT project_id,page FROM user_workspace WHERE uid=?",(uid,)).fetchone()
    if row: return dict(row)
    try:
        data=firestore.client().collection("workspaces").document(uid).get(timeout=5).to_dict() or {}
        pid=data.get("project_id")
        return {"project_id":pid if pid and owned(uid,pid) else None,"page":data.get("page","Overview")}
    except Exception:
        return {"project_id":None,"page":"Overview"}

@router.put("/workspace")
def save_workspace(value: Workspace):
    uid=uid_context.get()
    if value.project_id and not owned(uid,value.project_id): raise HTTPException(404,"Production not found")
    data={"project_id":value.project_id,"page":value.page[:100]}
    with get_db() as db:
        db.execute("INSERT INTO user_workspace(uid,project_id,page) VALUES(?,?,?) ON CONFLICT(uid) DO UPDATE SET project_id=excluded.project_id,page=excluded.page",(uid,data["project_id"],data["page"]))
    try:
        firestore.client().collection("workspaces").document(uid).set(data,timeout=5)
        return {"saved":True,"synced":True}
    except Exception:
        return {"saved":True,"synced":False}
