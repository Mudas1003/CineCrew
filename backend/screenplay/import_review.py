import json, re
from copy import deepcopy
from core.llm import generate_response
from screenplay.writer import validate_screenplay_scene
from screenplay.storage import save_initial_screenplay, get_project_data
from screenplay.jobs import tasks, load, save
from fastapi import HTTPException

async def correct_scene(scene, language):
    result=deepcopy(scene)
    changes=[]
    for i,b in enumerate(result['blocks']):
        if b['type'] not in ('action','dialogue','parenthetical'): continue
        original=b['text']
        if len(original)>3000: continue
        prompt=json.dumps({'language':language if b['type']=='dialogue' else 'original language','text':original},ensure_ascii=False)
        raw=await generate_response('Proofreader. Correct only grammar, spelling and punctuation. Preserve meaning, language, names, slang and script. Return JSON with one key text.',prompt,max_tokens=min(1200,max(128,len(original)//2+100)),json_mode=True,context_size=4096,task='general')
        try:
            corrected=json.loads(raw)['text']
            if not isinstance(corrected,str) or not corrected.strip() or len(corrected)>max(100,len(original)*2): continue
        except (ValueError,KeyError,TypeError): continue
        if corrected!=original: changes.append({'index':i,'original':original,'corrected':corrected}); b['text']=corrected
    return {'scene':result,'changes':changes}

def publish_import(pid, scenes, expected_version):
    if any(not t.done() for t in tasks.values()): raise HTTPException(409,'Stop active screenplay generation first.')
    project=get_project_data(pid)
    if not scenes or len(scenes)>300: raise ValueError('Provide 1–300 scenes.')
    outline=[]; names=set(); clean=[]
    for i,source in enumerate(scenes,1):
        blocks=[{'type':b['type'],'text':b['text']} for b in source['blocks']]
        duration=int(source.get('estimated_duration') or max(1,round(project['runtime']*60/len(scenes))))
        if not 1<=duration<=36000: raise ValueError('Invalid scene duration.')
        summary=source.get('continuity_summary') or 'Imported scene; review continuity against original script.'
        scene=validate_screenplay_scene({'scene_number':i,'heading':source['heading'].upper(),'title':source['heading'],'blocks':blocks,'continuity_summary':summary,'estimated_duration':duration})
        chars=scene['quality_metrics']['speakers']; names.update(chars)
        outline.append({'scene_number':i,'heading':scene['heading'],'title':scene['title'],'characters':chars,'summary':summary,'objective':'Refer to imported scene','conflict':'Review original scene','emotional_beat':'Review original scene','ending_beat':summary,'target_duration_seconds':duration,'act':1})
        clean.append(scene)
    bible={'logline':project['story'],'synopsis':project['story'],'theme':'Review imported screenplay','tone':project['genre'],'characters':[{'name':n,'role':'Imported character','personality':'Review script','motivation':'Review script','conflict':'Review script','arc':'Review script','speaking_style':'As written'} for n in sorted(names)],'locations':[{'name':s['heading'],'description':'Imported scene location'} for s in clean],'ending':clean[-1]['continuity_summary'],'continuity_rules':['Preserve original screenplay events and character identities.']}
    result=save_initial_screenplay(pid,bible,outline,clean,expected_version=expected_version,feedback='Imported screenplay')
    job=load(pid)
    if job: job.update(status='completed',stage='Imported draft ready',error=''); save(pid,job)
    return result
