import json
from copy import deepcopy
from fastapi import HTTPException
from core.llm import generate_response
from screenplay.utils import parse_ai_json
from directing.storage import get_director_context, get_director_treatment, save_director_treatment
from directing.vision import VISION_FIELDS
from directing.scene_direction import DIRECTION_FIELDS
from directing.jobs import load_job

async def update_treatment(project_id, expected_version, scene_number, feedback, fields):
    context = get_director_context(project_id)
    current = get_director_treatment(project_id)
    job = load_job(project_id)
    if job and job.get('status') in ('running','stopping'):
        raise HTTPException(409, 'Stop generation before editing.')
    if not current.get('version') or current['version'] != expected_version or current.get('source_screenplay_version') != context['screenplay']['version']:
        raise HTTPException(409, 'Treatment or approved screenplay changed. Refresh first.')
    vision, scenes = deepcopy(current['vision']), deepcopy(current['scenes'])
    target = vision if scene_number is None else next((s for s in scenes if s['scene_number']==scene_number), None)
    if target is None: raise HTTPException(404, 'Scene not found.')
    keys = VISION_FIELDS if scene_number is None else DIRECTION_FIELDS
    if fields is None:
        source = context['screenplay'] if scene_number is None else next(s for s in context['screenplay']['scenes'] if s['scene_number']==scene_number)
        prompt = json.dumps({'feedback':feedback,'approved_screenplay':source,'budget':context['project']['budget'],'vision':vision,'current':{k:target.get(k) for k in keys},'other_scene_notes':[{'scene_number':s['scene_number'],'continuity_notes':s.get('continuity_notes')} for s in scenes if s['scene_number']!=scene_number],'required_keys':keys},ensure_ascii=False)
        error = ''
        for attempt in range(2):
            try:
                raw = await generate_response('You are CineCrew director. Revise only requested direction, preserve screenplay and budget. Return JSON with all required keys as nonempty strings.',prompt+'\n'+error,max_tokens=3000,json_mode=True,context_size=8192,timeout=240,detailed=True,task='director_revision',profile='professional')
                fields = parse_ai_json(raw)
                if not isinstance(fields,dict) or set(fields)!=set(keys) or any(not isinstance(v,str) or not v.strip() for v in fields.values()): raise ValueError('Return all required fields as nonempty strings.')
                break
            except ValueError as exc:
                error=str(exc)
                fields=None
        if fields is None: raise HTTPException(422,error)
    if not fields or any(k not in keys or not isinstance(v,str) or not v.strip() or len(v)>12000 for k,v in fields.items()): raise HTTPException(422,'Invalid direction fields.')
    target.update({k:v.strip() for k,v in fields.items()})
    return save_director_treatment(project_id,context['screenplay']['version'],vision,scenes,expected_version,feedback or 'Manual direction edit')
