import json
import io
import base64
from fastapi import Request
from PIL import Image
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Image as PDFImage, KeepTogether
from reportlab.lib.styles import getSampleStyleSheet
from xml.sax.saxutils import escape
import uuid
import threading
from fastapi import APIRouter, HTTPException, Response
from pydantic import BaseModel, Field
from typing import Literal
from core.database import get_db
from core.image_provider import provider_status, generate_image, ImageProviderError
from cinematography.storage import read_context

router = APIRouter(prefix='/api/projects', tags=['Visual Storyboard'])
_generation_lock = threading.Lock()

def dump(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True)

def init(db):
    db.execute('''CREATE TABLE IF NOT EXISTS visual_settings (
        project_id TEXT PRIMARY KEY REFERENCES projects(id) ON DELETE CASCADE,
        content TEXT NOT NULL)''')
    db.execute('''CREATE TABLE IF NOT EXISTS visual_frames (
        id TEXT PRIMARY KEY, project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
        source_version INTEGER NOT NULL, scene_number INTEGER NOT NULL, shot_id TEXT NOT NULL,
        shot_number INTEGER NOT NULL, source TEXT NOT NULL, prompt TEXT NOT NULL DEFAULT '',
        image BLOB, image_prompt TEXT, revision INTEGER NOT NULL DEFAULT 0,
        UNIQUE(project_id, source_version, scene_number, shot_id))''')

def archive_image(db, fid):
    db.execute("""CREATE TABLE IF NOT EXISTS visual_image_history (
        id INTEGER PRIMARY KEY, frame_id TEXT NOT NULL REFERENCES visual_frames(id) ON DELETE CASCADE,
        image BLOB NOT NULL, image_prompt TEXT, created_at TEXT DEFAULT CURRENT_TIMESTAMP)""")
    db.execute('INSERT INTO visual_image_history(frame_id,image,image_prompt) SELECT id,image,image_prompt FROM visual_frames WHERE id=? AND image IS NOT NULL',(fid,))

class Character(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    appearance: str = Field(default='', max_length=700)
    costume: str = Field(default='', max_length=500)

class Settings(BaseModel):
    style: Literal['pencil sketch','cinematic realism','monochrome','colour concept art'] = 'pencil sketch'
    aspect_ratio: Literal['16:9','4:3','1:1','2.39:1'] = '16:9'
    visual_notes: str = Field(default='', max_length=1000)
    characters: list[Character] = Field(default_factory=list, max_length=20)

class Prompt(BaseModel):
    prompt: str = Field(default='', max_length=10000)

class SceneRequest(BaseModel):
    scene_number: int = Field(ge=1)
    limit: int = Field(default=1, ge=1, le=4)


def approved(db, project_id):
    context = read_context(db, project_id)
    state = context['department']
    if state['status'] != 'approved':
        raise HTTPException(409, 'Approve cinematography first.')
    version = state['approved_version']
    row = db.execute("SELECT content FROM department_versions WHERE project_id=? AND department='cinematographer' AND version=?", (project_id,version)).fetchone()
    if not row: raise HTTPException(409, 'Approved shot list missing.')
    plan = json.loads(row['content'])
    if plan.get('source_screenplay_version') != context['screenplay']['version'] or plan.get('source_director_version') != context['treatment']['version']:
        raise HTTPException(409, 'Approved shot list is outdated.')
    return version, plan, context

def settings(db, pid):
    row = db.execute('SELECT content FROM visual_settings WHERE project_id=?',(pid,)).fetchone()
    return json.loads(row['content']) if row else Settings().model_dump()

def make_prompt(source, config):
    refs = [c for c in config['characters'] if c['name'].casefold() in str(source['shot'].get('characters','')).casefold()]
    return ('Single film storyboard frame. No captions, lettering or panels. '
        f"Style: {config['style']}. Compose for {config['aspect_ratio']}. "
        f"Shot and scene: {dump(source)}. Character continuity: {dump(refs)}. "
        f"Visual notes: {config['visual_notes']}. Preserve approved framing, blocking and action.")[:12000]

def sync(db, pid):
    version, plan, context = approved(db,pid)
    directions = {s['scene_number']:s for s in context['treatment']['scenes']}
    headings = {s['scene_number']:s.get('heading','') for s in context['screenplay']['scenes']}
    for scene in plan['scenes']:
        n=scene['scene_number']; direction=directions.get(n,{})
        for i, shot in enumerate(scene['shots'],1):
            source={'heading':headings.get(n,''),'shot':{k:shot.get(k,'') for k in ('shot_size','camera','style','characters','props','action','blocking')},'direction':{k:direction.get(k,'') for k in ('costumes','makeup_and_hair','set_design','lighting_mood','visual_approach')}}
            db.execute('INSERT OR IGNORE INTO visual_frames(id,project_id,source_version,scene_number,shot_id,shot_number,source) VALUES(?,?,?,?,?,?,?)',(str(uuid.uuid4()),pid,version,n,str(shot['id']),i,dump(source)))
    return version,plan

def frame_data(row, config):
    result=dict(row); source=json.loads(result['source']); result['source']=source
    result['effective_prompt']=result['prompt'] or make_prompt(source,config)
    result['has_image']=bool(result.pop('has_image'))
    result['image_stale']=result['has_image'] and result['image_prompt']!=result['effective_prompt']
    result.pop('image_prompt',None)
    return result

FIELDS='id,project_id,source_version,scene_number,shot_id,shot_number,source,prompt,image_prompt,revision,image IS NOT NULL AS has_image'

def get_frame(db,pid,fid,version):
    row=db.execute(f'SELECT {FIELDS} FROM visual_frames WHERE project_id=? AND id=? AND source_version=?',(pid,fid,version)).fetchone()
    if not row: raise HTTPException(404,'Frame not found in current approved version. Synchronize first.')
    return frame_data(row,settings(db,pid))

@router.get('/{project_id}/visual-storyboard')
@router.post('/{project_id}/visual-storyboard/sync')
def read_storyboard(project_id:str):
    with get_db() as db:
        init(db); version,plan=sync(db,project_id); config=settings(db,project_id)
        rows=db.execute(f'SELECT {FIELDS} FROM visual_frames WHERE project_id=? AND source_version=? ORDER BY scene_number,shot_number',(project_id,version)).fetchall()
        result = {'source_version':version,'scenes':plan['scenes'],'frames':[frame_data(r,config) for r in rows],'settings':config}
    # Close the storyboard write transaction before provider_status opens another connection.
    result['provider'] = provider_status()
    return result

@router.put('/{project_id}/visual-storyboard/settings')
def save_settings(project_id:str, request:Settings):
    with get_db() as db:
        init(db); approved(db,project_id)
        names=[c.name.strip().casefold() for c in request.characters]
        if '' in names or len(set(names))!=len(names): raise HTTPException(422,'Character names must be unique and nonblank.')
        config=request.model_dump()
        db.execute('INSERT INTO visual_settings VALUES(?,?) ON CONFLICT(project_id) DO UPDATE SET content=excluded.content',(project_id,dump(config)))
        return config

@router.put('/{project_id}/visual-storyboard/frames/{frame_id}/prompt')
def save_prompt(project_id:str,frame_id:str,request:Prompt):
    with get_db() as db:
        init(db); version,_,_=approved(db,project_id); get_frame(db,project_id,frame_id,version)
        db.execute('UPDATE visual_frames SET prompt=?,revision=revision+1 WHERE id=?',(request.prompt.strip(),frame_id))
        return get_frame(db,project_id,frame_id,version)

def generate_one(pid,fid):
    with get_db() as db:
        init(db); version,_,_=approved(db,pid); frame=get_frame(db,pid,fid,version)
    try: image=generate_image(frame['effective_prompt'])
    except ImageProviderError as exc: raise HTTPException(503,str(exc)) from None
    with get_db() as db:
        db.execute('BEGIN IMMEDIATE'); current,_,_=approved(db,pid)
        if current!=version: raise HTTPException(409,'Approved version changed during generation.')
        latest=get_frame(db,pid,fid,version)
        if latest['revision']!=frame['revision'] or latest['effective_prompt']!=frame['effective_prompt']:
            raise HTTPException(409,'Frame changed during generation.')
        archive_image(db,fid)
        db.execute('UPDATE visual_frames SET image=?,image_prompt=?,revision=revision+1 WHERE id=?',(image,frame['effective_prompt'],fid))
        return get_frame(db,pid,fid,version)

@router.post('/{project_id}/visual-storyboard/frames/{frame_id}/generate')
def generate_frame(project_id:str,frame_id:str):
    if not _generation_lock.acquire(blocking=False): raise HTTPException(409,'Image generation already running.')
    try: return generate_one(project_id,frame_id)
    finally: _generation_lock.release()

@router.post('/{project_id}/visual-storyboard/generate-scene')
def generate_scene(project_id:str,request:SceneRequest):
    if not _generation_lock.acquire(blocking=False): raise HTTPException(409,'Image generation already running.')
    try:
        with get_db() as db:
            init(db); version,_=sync(db,project_id)
            rows=db.execute('SELECT id FROM visual_frames WHERE project_id=? AND source_version=? AND scene_number=? AND image IS NULL ORDER BY shot_number LIMIT ?',(project_id,version,request.scene_number,request.limit)).fetchall()
        results=[]
        for row in rows:
            try: results.append(generate_one(project_id,row['id']))
            except HTTPException as exc: return {'completed':results,'error':exc.detail}
        return {'completed':results,'error':None}
    finally: _generation_lock.release()

@router.get('/{project_id}/visual-storyboard/frames/{frame_id}/image')
def read_image(project_id:str,frame_id:str):
    with get_db() as db:
        init(db); version,_,_=approved(db,project_id)
        row=db.execute('SELECT image FROM visual_frames WHERE project_id=? AND source_version=? AND id=?',(project_id,version,frame_id)).fetchone()
        if not row or not row['image']: raise HTTPException(404,'Image not generated.')
        data=row['image']
        return Response(data,media_type='image/png' if data.startswith(b'\x89PNG') else 'image/jpeg',headers={'Cache-Control':'no-store'})

@router.put('/{project_id}/visual-storyboard/frames/{frame_id}/upload')
async def upload_frame(project_id:str,frame_id:str,request:Request):
    raw=bytearray()
    async for chunk in request.stream():
        raw.extend(chunk)
        if len(raw)>10*1024*1024: raise HTTPException(413,'Maximum image size is 10 MB.')
    try:
        with Image.open(io.BytesIO(raw)) as im:
            if im.format not in ('JPEG','PNG') or im.width*im.height>16000000: raise ValueError()
            im.thumbnail((1920,1920)); out=io.BytesIO(); im.convert('RGB').save(out,format='JPEG',quality=88)
    except Exception: raise HTTPException(415,'Use a valid JPEG or PNG, up to 16 megapixels.') from None
    with get_db() as db:
        init(db); db.commit(); db.execute('BEGIN IMMEDIATE'); version,_,_=approved(db,project_id); frame=get_frame(db,project_id,frame_id,version)
        archive_image(db,frame_id)
        db.execute('UPDATE visual_frames SET image=?,image_prompt=?,revision=revision+1 WHERE id=?',(out.getvalue(),frame['effective_prompt'],frame_id))
        return get_frame(db,project_id,frame_id,version)

@router.get('/{project_id}/visual-storyboard/frames/{frame_id}/history')
def history(project_id:str,frame_id:str):
    with get_db() as db:
        init(db); version,_,_=approved(db,project_id); get_frame(db,project_id,frame_id,version)
        db.execute("CREATE TABLE IF NOT EXISTS visual_image_history (id INTEGER PRIMARY KEY, frame_id TEXT NOT NULL REFERENCES visual_frames(id) ON DELETE CASCADE,image BLOB NOT NULL,image_prompt TEXT,created_at TEXT DEFAULT CURRENT_TIMESTAMP)")
        return [dict(r) for r in db.execute('SELECT id,created_at FROM visual_image_history WHERE frame_id=? ORDER BY id DESC',(frame_id,))]

@router.post('/{project_id}/visual-storyboard/frames/{frame_id}/history/{history_id}/restore')
def restore(project_id:str,frame_id:str,history_id:int):
    with get_db() as db:
        init(db); db.commit(); db.execute('BEGIN IMMEDIATE'); version,_,_=approved(db,project_id); get_frame(db,project_id,frame_id,version)
        db.execute("CREATE TABLE IF NOT EXISTS visual_image_history (id INTEGER PRIMARY KEY, frame_id TEXT NOT NULL REFERENCES visual_frames(id) ON DELETE CASCADE,image BLOB NOT NULL,image_prompt TEXT,created_at TEXT DEFAULT CURRENT_TIMESTAMP)")
        row=db.execute('SELECT image,image_prompt FROM visual_image_history WHERE id=? AND frame_id=?',(history_id,frame_id)).fetchone()
        if not row: raise HTTPException(404,'Revision not found.')
        archive_image(db,frame_id)
        db.execute('UPDATE visual_frames SET image=?,image_prompt=?,revision=revision+1 WHERE id=?',(row['image'],row['image_prompt'],frame_id))
        return get_frame(db,project_id,frame_id,version)

def storyboard_pdf(project_id):
    with get_db() as db:
        init(db); version,_=sync(db,project_id); config=settings(db,project_id)
        title=db.execute('SELECT title FROM projects WHERE id=?',(project_id,)).fetchone()['title']
        rows=db.execute('SELECT * FROM visual_frames WHERE project_id=? AND source_version=? ORDER BY scene_number,shot_number',(project_id,version)).fetchall()
    out=io.BytesIO(); styles=getSampleStyleSheet(); story=[Paragraph(escape(title)+' — Storyboard',styles['Title']),Paragraph(f'Approved shot list V{version}',styles['Normal'])]
    for row in rows:
        source=json.loads(row['source']); shot=source['shot']; block=[Spacer(1,14),Paragraph(escape(f"Scene {row['scene_number']} / Shot {row['shot_number']} — {shot.get('shot_size','')}"),styles['Heading2'])]
        if row['image']:
            pic=PDFImage(io.BytesIO(row['image'])); scale=min(450/pic.imageWidth,250/pic.imageHeight); pic.drawWidth=pic.imageWidth*scale; pic.drawHeight=pic.imageHeight*scale; block.append(pic)
            if row['image_prompt']!=(row['prompt'] or make_prompt(source,config)): block.append(Paragraph('Image outdated — review required',styles['Normal']))
        else: block.append(Paragraph('Image pending',styles['Normal']))
        block.append(Paragraph(escape(str(shot.get('action',''))),styles['BodyText'])); story.extend(block)
    SimpleDocTemplate(out).build(story); return out.getvalue()

@router.get('/{project_id}/visual-storyboard/pdf')
def export_storyboard(project_id:str):
    return Response(storyboard_pdf(project_id),media_type='application/pdf',headers={'Content-Disposition':'attachment; filename="CineCrew_Storyboard.pdf"'})

@router.post('/{project_id}/visual-storyboard/publish')
def publish_storyboard(project_id:str):
    from documentation.storage import ensure_documentation_unlocked, fetch_document, save_version
    data=storyboard_pdf(project_id)
    if len(data)>10*1024*1024: raise HTTPException(413,'PDF exceeds 10 MB. Download directly instead.')
    with get_db() as db:
        ensure_documentation_unlocked(db,project_id); doc_id=str(uuid.uuid4())
        db.execute("INSERT INTO documents(id,project_id,document_type,title,content,origin,status) VALUES(?,?,?,?,?,'upload','draft')",(doc_id,project_id,'storyboard','Storyboard snapshot',json.dumps({'pdf_base64':base64.b64encode(data).decode('ascii')})))
        save_version(db,fetch_document(db,project_id,doc_id)); return {'id':doc_id}
