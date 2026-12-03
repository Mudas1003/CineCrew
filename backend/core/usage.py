"""Local cloud attempt ledger. No prompts or credentials stored."""
import sqlite3
from datetime import datetime, timezone
from core.database import DATABASE_PATH



def connect():
    db = sqlite3.connect(DATABASE_PATH, timeout=30)
    db.row_factory = sqlite3.Row
    db.execute("CREATE TABLE IF NOT EXISTS ai_usage (id INTEGER PRIMARY KEY, created TEXT NOT NULL, provider TEXT, model TEXT, task TEXT, kind TEXT, attempt INTEGER, status TEXT, seconds REAL, input_tokens INTEGER, output_tokens INTEGER)")
    db.execute("CREATE TABLE IF NOT EXISTS ai_usage_limit (id INTEGER PRIMARY KEY CHECK(id=1), daily INTEGER NOT NULL)")
    return db

def reserve(provider, model, task, kind, attempt):
    now = datetime.now(timezone.utc).isoformat()
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        limit = db.execute("SELECT daily FROM ai_usage_limit WHERE id=1").fetchone()
        count = db.execute("SELECT count(*) FROM ai_usage WHERE substr(created,1,10)=?", (now[:10],)).fetchone()[0]
        if limit and limit[0] and count >= limit[0]:
            raise ValueError("CineCrew daily cloud request limit reached (UTC).")
        return db.execute("INSERT INTO ai_usage(created,provider,model,task,kind,attempt,status) VALUES(?,?,?,?,?,?,?)", (now,provider,model,task,kind,attempt,'started')).lastrowid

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
