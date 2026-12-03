import asyncio
import json
import time
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from typing import Literal
from core.database import get_db
from screenplay.storage import get_project_data, save_initial_screenplay
from screenplay.story_bible import generate_story_bible
from screenplay.outline import generate_scene_outline
from screenplay.writer import write_screenplay_scene
from screenplay.planner import calculate_screenplay_plan

router = APIRouter(prefix='/api/projects', tags=['Screenplay Jobs'])
tasks = {}

class JobRequest(BaseModel):
    mode: Literal['quick','professional'] = 'professional'
    regenerate: bool = False
    instructions: str = ''

def init_jobs():
    with get_db() as db:
        db.execute('''CREATE TABLE IF NOT EXISTS screenplay_jobs (
            project_id TEXT PRIMARY KEY REFERENCES projects(id) ON DELETE CASCADE,
            payload TEXT NOT NULL)''')
        for row in db.execute('SELECT * FROM screenplay_jobs').fetchall():
            job = json.loads(row['payload'])
            if job['status'] in ('running','stopping'):
                job.update(status='paused', error='Server restarted. Resume to continue.')
                db.execute('UPDATE screenplay_jobs SET payload=? WHERE project_id=?', (json.dumps(job,ensure_ascii=False),row['project_id']))

def load(pid):
    with get_db() as db:
        row=db.execute('SELECT payload FROM screenplay_jobs WHERE project_id=?',(pid,)).fetchone()
    return json.loads(row['payload']) if row else None

def save(pid, job):
    with get_db() as db:
        db.execute('INSERT INTO screenplay_jobs VALUES (?,?) ON CONFLICT(project_id) DO UPDATE SET payload=excluded.payload',(pid,json.dumps(job,ensure_ascii=False)))

def published(pid):
    with get_db() as db:
        return db.execute("SELECT 1 FROM department_versions WHERE project_id=? AND department='screenwriter' LIMIT 1",(pid,)).fetchone() is not None

async def worker(pid, project, job):
    try:
        if not job['story_bible']:
            job['stage']='Story bible'; save(pid,job)
            job['story_bible']=await generate_story_bible(project); save(pid,job)
        if not job['outline']:
            job['stage']='Scene outline'; save(pid,job)
            job['outline']=await generate_scene_outline(project,job['story_bible']); save(pid,job)
        outline=job['outline']
        for i in range(len(job['scenes']),len(outline)):
            job['stage']=f'Writing scene {i+1} of {len(outline)}'; save(pid,job)
            def checkpoint_update(value):
                job['beat_checkpoint']=value
                job['stage']=f"Writing scene {i+1} of {len(outline)} · beat {value['completed']}/{value['total']} saved"
                save(pid,job)
            scene=await write_screenplay_scene(project,job['story_bible'],outline[i],
                previous_scenes=[{'scene_number':s['scene_number'],'summary':s['continuity_summary']} for s in job['scenes']],
                next_scene=outline[i+1] if i+1<len(outline) else None,mode=job['mode'],checkpoint=job.get('beat_checkpoint'),on_checkpoint=checkpoint_update)
            job['scenes'].append(scene); job.pop('beat_checkpoint',None); save(pid,job)
        save_initial_screenplay(pid,job['story_bible'],outline,job['scenes'],expected_version=job.get('expected_version'),feedback='Regenerated screenplay' if job.get('expected_version') is not None else 'Initial screenplay generation')
        job.update(status='completed',stage='Ready for review',error='')
    except asyncio.CancelledError:
        job.update(status='paused',stage='Paused',error='')
    except Exception as exc:
        job.update(status='failed',error=str(exc))
    finally:
        save(pid,job)

@router.get('/{pid}/screenplay/job')
async def status(pid:str):
    get_project_data(pid)
    job=load(pid)
    return {'data':job}

@router.post('/{pid}/screenplay/job/start',status_code=202)
async def start(pid:str, request:JobRequest):
    project=get_project_data(pid)
    if any(not t.done() for t in tasks.values()): raise HTTPException(409,'Another screenplay job is running.')
    job=load(pid)
    if request.regenerate:
        with get_db() as db:
            version=db.execute("SELECT current_version FROM department_states WHERE project_id=? AND department='screenwriter'",(pid,)).fetchone()[0]
        job=dict(mode=request.mode,story_bible=None,outline=[],scenes=[],total=calculate_screenplay_plan(project['runtime'])['target_scene_count'],expected_version=version,instructions=request.instructions[:4000])
    elif published(pid) and (not job or job.get('expected_version') is None or job['status']=='completed'):
        raise HTTPException(409,'Use regenerate to create a new draft.')
    if not job:
        job=dict(mode=request.mode,story_bible=None,outline=[],scenes=[],total=calculate_screenplay_plan(project['runtime'])['target_scene_count'])
    project['creative_instructions']=(project.get('creative_instructions') or '')+'\n'+job.get('instructions','')
    job.update(status='running',stage='Starting',error=''); save(pid,job)
    tasks[pid]=asyncio.create_task(worker(pid,project,job))
    return {'data':job}

@router.post('/{pid}/screenplay/job/stop')
async def stop(pid:str):
    task=tasks.get(pid)
    if task and not task.done():
        task.cancel()
        try: await task
        except asyncio.CancelledError: pass
    job=load(pid)
    if job and job['status']=='running':
        job.update(status='paused',stage='Paused'); save(pid,job)
    return {'data':job}

async def shutdown_jobs():
    active=[t for t in tasks.values() if not t.done()]
    for t in active: t.cancel()
    if active: await asyncio.gather(*active,return_exceptions=True)
