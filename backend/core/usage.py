"""Local cloud attempt ledger. No prompts or credentials stored."""
import sqlite3
from datetime import datetime, timezone
from core.database import DATABASE_PATH



def connect():
    db = sqlite3.connect(DATABASE_PATH, timeout=30)
    db.row_factory = sqlite3.Row
    db.execute("CREATE TABLE IF NOT EXISTS ai_usage (id INTEGER PRIMARY KEY, created TEXT NOT NULL, provider TEXT, model TEXT, task TEXT, kind TEXT, attempt INTEGER, status TEXT, seconds REAL, input_tokens INTEGER, output_tokens INTEGER)")
    db.execute("CREATE TABLE IF NOT EXISTS ai_usage_limit (id INTEGER PRIMARY KEY CHECK(id=1), daily INTEGER NOT NULL)")
    if "owner_uid" not in {r[1] for r in db.execute("PRAGMA table_info(ai_usage)")}:
        try: db.execute("ALTER TABLE ai_usage ADD COLUMN owner_uid TEXT")
        except sqlite3.OperationalError:
            if "owner_uid" not in {r[1] for r in db.execute("PRAGMA table_info(ai_usage)")}: raise
    db.commit()
    return db

def reserve(provider, model, task, kind, attempt):
    from core.firebase_auth import uid_context
    uid = uid_context.get()
    if not uid: raise ValueError("Authenticated user required for cloud generation.")
    now = datetime.now(timezone.utc).isoformat()
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        limit = db.execute("SELECT daily FROM ai_usage_limit WHERE id=1").fetchone()
        count = db.execute("SELECT count(*) FROM ai_usage WHERE substr(created,1,10)=?", (now[:10],)).fetchone()[0]
        if limit and limit[0] and count >= limit[0]:
            raise ValueError("CineCrew daily cloud request limit reached (UTC).")
        allowance = limits(db,uid)[1 if kind == "image" else 0]
        used = db.execute("SELECT count(*) FROM ai_usage WHERE owner_uid=? AND kind=? AND substr(created,1,10)=?",(uid,kind,now[:10])).fetchone()[0]
        if used >= allowance: raise ValueError(f"Daily {kind} allowance reached (UTC).")
        return db.execute("INSERT INTO ai_usage(created,provider,model,task,kind,attempt,status,owner_uid) VALUES(?,?,?,?,?,?,?,?)", (now,provider,model,task,kind,attempt,'started',uid)).lastrowid

def finish(id, status, seconds, input_tokens=None, output_tokens=None):
    with connect() as db:
        db.execute("UPDATE ai_usage SET status=?,seconds=?,input_tokens=?,output_tokens=? WHERE id=?", (status,seconds,input_tokens,output_tokens,id))

def set_limit(daily):
    with connect() as db:
        db.execute("INSERT INTO ai_usage_limit VALUES(1,?) ON CONFLICT(id) DO UPDATE SET daily=excluded.daily", (daily,))

def summary():
    today=datetime.now(timezone.utc).date().isoformat()
    with connect() as db:
        limit=db.execute("SELECT daily FROM ai_usage_limit WHERE id=1").fetchone()
        rows=db.execute("SELECT provider,model,task,kind,count(*) requests,sum(status='success') successes,sum(status='failed') failures,sum(status='started') unfinished,sum(attempt>1) retries,sum(input_tokens) input_tokens,sum(output_tokens) output_tokens,round(avg(seconds),2) avg_seconds FROM ai_usage WHERE substr(created,1,7)=? GROUP BY provider,model,task,kind",(today[:7],)).fetchall()
        days=db.execute("SELECT substr(created,1,10) day,count(*) requests FROM ai_usage GROUP BY day ORDER BY day DESC LIMIT 31").fetchall()
        return dict(daily_limit=limit[0] if limit else 0,today=sum(r['requests'] for r in days if r['day']==today),groups=[dict(r) for r in rows],days=[dict(r) for r in days])

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
router=APIRouter(prefix='/api/allowances')

def limits(db,uid):
    db.execute('CREATE TABLE IF NOT EXISTS user_allowances (uid TEXT PRIMARY KEY, text_limit INTEGER NOT NULL, image_limit INTEGER NOT NULL)')
    row=db.execute('SELECT text_limit,image_limit FROM user_allowances WHERE uid=?',(uid,)).fetchone()
    return tuple(row) if row else (100,10)

@router.get('')
def personal():
    from core.firebase_auth import uid_context
    uid=uid_context.get(); today=datetime.now(timezone.utc).date().isoformat()
    with connect() as db:
        t,i=limits(db,uid)
        counts={r[0]:r[1] for r in db.execute('SELECT kind,count(*) FROM ai_usage WHERE owner_uid=? AND substr(created,1,10)=? GROUP BY kind',(uid,today))}
    return {'text':{'limit':t,'used':counts.get('text',0)},'image':{'limit':i,'used':counts.get('image',0)},'day':today}

class Allowance(BaseModel):
    uid: str = Field(min_length=1,max_length=128)
    text_limit: int = Field(ge=0,le=10000)
    image_limit: int = Field(ge=0,le=10000)
    global_limit: int = Field(ge=1,le=100000)

@router.put('')
def configure(value:Allowance):
    from core.firebase_auth import uid_context,admin
    if not admin(uid_context.get()): raise HTTPException(403,'Administrator only')
    with connect() as db:
        limits(db,value.uid)
        db.execute('INSERT INTO user_allowances VALUES(?,?,?) ON CONFLICT(uid) DO UPDATE SET text_limit=excluded.text_limit,image_limit=excluded.image_limit',(value.uid,value.text_limit,value.image_limit))
        db.execute('INSERT INTO ai_usage_limit VALUES(1,?) ON CONFLICT(id) DO UPDATE SET daily=excluded.daily',(value.global_limit,))
    return {'saved':True}
