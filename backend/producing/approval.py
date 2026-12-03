import json
from fastapi import HTTPException
from producing.storage import read_producer_context
from producing.budget import build_budget_response


def build_review(db, project_id):
    context = read_producer_context(db, project_id)
    state = context['department']
    version = state['current_version']
    record = db.execute("SELECT content FROM department_versions WHERE project_id=? AND department='producer' AND version=?", (project_id, version)).fetchone()
    saved = json.loads(record['content']) if record else {}
    budget = build_budget_response(db, project_id)
    checks = [
        ('Current production plan', bool(saved.get('plan'))),
        ('Current screenplay version', saved.get('source_screenplay_version') == context['screenplay']['version']),
        ('Current director version', saved.get('source_director_version') == context['treatment']['version']),
        ('Current cinematography version', saved.get('source_cinematography_version') == context['cinematography']['version']),
        ('Budget allocation within limit', not budget['allocation_over_budget']),
        ('Plan ready for approval', state['status'] == 'review'),
    ]
    warnings = []
    if budget['over_budget']:
        warnings.append('Financial commitments exceed the project budget.')
    if budget['unallocated_budget'] > 0:
        warnings.append('Some budget remains unallocated.')
    if budget['total_outstanding'] > 0:
        warnings.append('Outstanding payments remain.')
    job = db.execute("SELECT payload FROM producer_jobs WHERE project_id=?", (project_id,)).fetchone()
    active = bool(job and json.loads(job['payload']).get('status') in ('running', 'stopping'))
    checks.append(('No active generation', not active))
    return {'version': version, 'status': state['status'], 'checks': [{'label': label, 'passed': passed} for label, passed in checks], 'warnings': warnings, 'can_approve': all(passed for _, passed in checks)}


def validate_producer_approval(db, project_id):
    review = build_review(db, project_id)
    if not review['can_approve']:
        raise HTTPException(409, 'Approval blocked: ' + '; '.join(c['label'] for c in review['checks'] if not c['passed']))
