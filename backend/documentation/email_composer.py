import json
import uuid
from fastapi import HTTPException
from core.database import get_db
from core.llm import generate_response
from documentation.storage import ensure_documentation_unlocked


def init_email_composer():
    with get_db() as db:
        db.execute('''CREATE TABLE IF NOT EXISTS email_drafts (
            id TEXT PRIMARY KEY, project_id TEXT NOT NULL,
            payload TEXT NOT NULL, updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(project_id) REFERENCES projects(id) ON DELETE CASCADE)''')
    print('[EMAIL] Draft storage ready.')


def context(project_id, document_ids=()):
    with get_db() as db:
        project = ensure_documentation_unlocked(db, project_id)
        people = [dict(r) for r in db.execute('SELECT id,name,role,email FROM crew_members WHERE project_id=? ORDER BY name', (project_id,))]
        documents = [dict(r) for r in db.execute('SELECT id,title,version FROM documents WHERE project_id=? ORDER BY title', (project_id,))]
        selected = [d for d in documents if d['id'] in document_ids]
        if len(selected) != len(set(document_ids)):
            raise HTTPException(400, 'Invalid document selection.')
        return project, people, documents, selected


async def compose(project_id, data):
    project, _, _, selected = context(project_id, data['document_ids'])
    facts = dict(sender_name=data.get('sender_name',''),sender_title=data.get('sender_title',''),project=project['title'], recipient=data['recipient'], purpose=data['purpose'], tone=data['tone'], instructions=data['instructions'], intended_attachments=[d['title'] for d in selected])
    prompt = ('Draft a professional production email in English. Return JSON with subject and body strings only. '
              'Use only supplied facts. Never invent dates, amounts, commitments or claim an email was sent. '
              'Use square bracket placeholders for essential missing facts. Mention attachments only if listed, as intended attachments. '
              'Keep body under 120 words unless the instructions require more detail. Data: ' + json.dumps(facts, ensure_ascii=False, separators=(",", ":")))
    try:
        raw = await generate_response('Production email writer', prompt, max_tokens=512, json_mode=True, context_size=2048, timeout=180, detailed=True, task="email_draft", profile="quick")
        result = json.loads(raw)
        if not all(isinstance(result.get(k), str) and result[k].strip() for k in ('subject','body')):
            raise ValueError('Invalid draft')
        return {**data, 'subject': result['subject'].strip(), 'body': result['body'].strip()}
    except Exception as exc:
        raise HTTPException(502, 'AI could not generate a valid email. Check the configured provider or write the draft manually.') from exc


def drafts(project_id):
    with get_db() as db:
        ensure_documentation_unlocked(db, project_id)
        return [{**json.loads(r['payload']), 'id':r['id'], 'updated_at':r['updated_at']} for r in db.execute('SELECT * FROM email_drafts WHERE project_id=? ORDER BY updated_at DESC,id', (project_id,))]


def save(project_id, data, draft_id=None):
    context(project_id, data['document_ids'])
    with get_db() as db:
        db.execute('BEGIN IMMEDIATE')
        ensure_documentation_unlocked(db, project_id)
        payload = json.dumps(data, ensure_ascii=False)
        if draft_id:
            cursor = db.execute('UPDATE email_drafts SET payload=?,updated_at=CURRENT_TIMESTAMP WHERE id=? AND project_id=?', (payload,draft_id,project_id))
            if not cursor.rowcount: raise HTTPException(404,'Draft not found.')
        else:
            draft_id = str(uuid.uuid4())
            db.execute('INSERT INTO email_drafts(id,project_id,payload) VALUES(?,?,?)',(draft_id,project_id,payload))
        return {**data,'id':draft_id}


def delete(project_id, draft_id):
    with get_db() as db:
        ensure_documentation_unlocked(db, project_id)
        if not db.execute('DELETE FROM email_drafts WHERE project_id=? AND id=?',(project_id,draft_id)).rowcount:
            raise HTTPException(404,'Draft not found.')
    return {'deleted':True}
