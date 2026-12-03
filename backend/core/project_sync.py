"""Bounded, server-only recovery snapshots; SQLite remains authoritative."""
import gzip, hashlib, json, threading, os
from datetime import datetime, timezone
from core.database import get_db
from firebase_admin import firestore
from fastapi import APIRouter
from core.firebase_auth import uid_context

router = APIRouter(prefix='/api/recovery')
stop = threading.Event()
worker = None

def quote(s):
    return '"' + s.replace('"','""') + '"'

def snapshot(db, pid):
    tables = [r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")]
    data = {}
    for table in tables:
        cols = {r[1] for r in db.execute('PRAGMA table_info('+quote(table)+')')}
        if table == 'projects': where = 'id=?'
        elif 'project_id' in cols: where = 'project_id=?'
        else: continue
        data[table] = [dict(r) for r in db.execute('SELECT * FROM '+quote(table)+' WHERE '+where,(pid,))]
    for table, parent, key in [('scene_revisions','screenplay_scenes','scene_id'),('document_versions','documents','document_id'),('visual_image_history','visual_frames','frame_id')]:
        if table in tables and parent in data:
            data[table] = [dict(r) for r in db.execute('SELECT c.* FROM '+quote(table)+' c JOIN '+quote(parent)+' p ON c.'+quote(key)+'=p.id WHERE p.project_id=?',(pid,))]
    # Binary media and external files are not included in this text recovery copy.
    for rows in data.values():
        for row in rows:
            for k,v in row.items():
                if isinstance(v,bytes): row[k]=None
        rows.sort(key=lambda r:json.dumps(r,sort_keys=True,default=str))
    raw=json.dumps(data,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()
    return gzip.compress(raw,mtime=0), hashlib.sha256(raw).hexdigest()

def initialize_sync():
    global worker
    with get_db() as db:
        db.execute('CREATE TABLE IF NOT EXISTS recovery_status (project_id TEXT PRIMARY KEY, digest TEXT, state TEXT, updated TEXT)')
    stop.clear()
    worker=threading.Thread(target=loop,daemon=True,name='cinecrew-recovery'); worker.start()

def loop():
    while not stop.wait(15):
        try: sync_all()
        except Exception: print('[RECOVERY] Scan failed; will retry',flush=True)
        if stop.wait(105): break

def sync_all():
    with get_db() as db:
        projects=[tuple(r) for r in db.execute('SELECT id,owner_uid FROM projects WHERE owner_uid IS NOT NULL')]
    for pid,uid in projects:
        if stop.is_set(): break
        digest=None
        try:
            with get_db() as db:
                db.execute('BEGIN')
                if not db.execute('SELECT 1 FROM projects WHERE id=? AND owner_uid=?',(pid,uid)).fetchone(): continue
                payload,digest=snapshot(db,pid)
                old=db.execute('SELECT digest,state FROM recovery_status WHERE project_id=?',(pid,)).fetchone()
            if old and old[0]==digest and old[1]=='synced': continue
            if len(payload)>700000: state='too_large'
            else:
                firestore.client().collection('production_recovery').document(uid).collection('projects').document(pid).set({'schema':1,'sha256':digest,'payload':payload,'updated':firestore.SERVER_TIMESTAMP},timeout=15)
                state='synced'
        except Exception: state='retry_pending'
        with get_db() as db:
            db.execute('INSERT INTO recovery_status VALUES(?,?,?,?) ON CONFLICT(project_id) DO UPDATE SET digest=excluded.digest,state=excluded.state,updated=excluded.updated',(pid,digest,state,datetime.now(timezone.utc).isoformat()))

@router.get('/status')
def status():
    with get_db() as db:
        return {'projects':[dict(r) for r in db.execute('SELECT p.id,p.title,coalesce(s.state,\'pending\') state,s.updated FROM projects p LEFT JOIN recovery_status s ON p.id=s.project_id WHERE p.owner_uid=?',(uid_context.get(),))]}

def shutdown_sync():
    stop.set()
    if worker: worker.join(timeout=20)

# Explicit, non-overwriting recovery. Jobs and binary history are not replayed.
from fastapi import HTTPException
import io
import sqlite3

@router.get('/available')
def available():
    uid = uid_context.get()
    with get_db() as db:
        existing = {r[0] for r in db.execute('SELECT id FROM projects')}
    try:
        docs = firestore.client().collection('production_recovery').document(uid).collection('projects').limit(100).stream(timeout=15)
        return {'projects':[{'id':d.id} for d in docs if d.id not in existing]}
    except Exception:
        raise HTTPException(503,'Recovery service unavailable')

@router.post('/restore/{pid}')
def restore(pid: str):
    uid = uid_context.get()
    try:
        doc = firestore.client().collection('production_recovery').document(uid).collection('projects').document(pid).get(timeout=15).to_dict()
    except Exception:
        raise HTTPException(503,'Recovery service unavailable')
    if not doc: raise HTTPException(404,'Backup not found')
    try:
        if doc['schema'] != 1: raise ValueError()
        with gzip.GzipFile(fileobj=io.BytesIO(doc['payload'])) as f: raw=f.read(32_000_001)
        if len(raw)>32_000_000 or hashlib.sha256(raw).hexdigest()!=doc['sha256']: raise ValueError()
        data=json.loads(raw)
        if len(data['projects'])!=1 or data['projects'][0]['id']!=pid or data['projects'][0]['owner_uid']!=uid: raise ValueError()
    except Exception:
        raise HTTPException(422,'Invalid recovery snapshot')
    skipped=[]
    try:
        with get_db() as db:
            db.execute('BEGIN IMMEDIATE')
            if db.execute('SELECT 1 FROM projects WHERE id=?',(pid,)).fetchone(): raise HTTPException(409,'Project already exists; nothing overwritten')
            db.execute('PRAGMA defer_foreign_keys=ON')
            tables={r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            for table,rows in data.items():
                if table.endswith('_jobs') or table in ('recovery_status','visual_image_history'):
                    skipped.append(table); continue
                if not rows: continue
                if table not in tables: raise ValueError('Schema mismatch')
                cols={r[1] for r in db.execute('PRAGMA table_info('+quote(table)+')')}
                for row in rows:
                    if not set(row)<=cols: raise ValueError('Schema mismatch')
                    if table=='projects': pass
                    elif 'project_id' in cols:
                        if row.get('project_id')!=pid: raise ValueError('Project mismatch')
                    elif table in ('scene_revisions','document_versions'):
                        parent,key=('screenplay_scenes','scene_id') if table=='scene_revisions' else ('documents','document_id')
                        if row.get(key) not in {r['id'] for r in data.get(parent,[])}: raise ValueError('Parent mismatch')
                    else: raise ValueError('Unexpected table')
                    for fk in db.execute('PRAGMA foreign_key_list('+quote(table)+')'):
                        parent,child_col,parent_col=fk[2],fk[3],fk[4]
                        val=row.get(child_col)
                        if val is not None and not any(r.get(parent_col)==val for r in data.get(parent,[])): raise ValueError('External reference')
                    if table=='documents' and row.get('file_path'): raise ValueError('External files require manual recovery')
                    keys=list(row)
                    db.execute('INSERT INTO '+quote(table)+' ('+','.join(map(quote,keys))+') VALUES ('+','.join('?' for _ in keys)+')',[row[k] for k in keys])
            if db.execute('PRAGMA foreign_key_check').fetchone(): raise ValueError('Foreign key mismatch')
    except (sqlite3.Error,ValueError,KeyError,TypeError):
        raise HTTPException(409,'Recovery aborted safely: incompatible records, missing files or ID collision')
    return {'restored':pid,'skipped':skipped,'warning':'Text records only; images and running jobs are not restored.'}
