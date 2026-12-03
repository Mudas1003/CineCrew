from core.database import get_db
from documentation.storage import ensure_documentation_unlocked
from documentation.sync import sync_single_document

REPORTS = {
 'budget': ('Budget Report', ['production_budget_items','payments']),
 'payments': ('Payment Report', ['payments','payment_transactions']),
 'crew_directory': ('Cast & Crew Directory', ['crew_members']),
 'bookings': ('Booking Report', ['production_bookings']),
 'schedule': ('Shooting Schedule', ['production_shooting_days','production_schedule_items','production_personnel_calls']),
}

def sync_reports(project_id):
    with get_db() as db:
        db.execute('BEGIN IMMEDIATE')
        project = ensure_documentation_unlocked(db, project_id)
        results = []
        for kind,(title,tables) in REPORTS.items():
            data = {}
            for table in tables:
                data[table] = [dict(r) for r in db.execute(f'SELECT * FROM {table} WHERE project_id=? ORDER BY rowid',(project_id,))]
            if kind == 'budget':
                allocated = sum(r['estimated_amount_paise'] for r in data['production_budget_items'])
                committed = sum(r['total_amount_paise'] for r in data['payments'])
                paid = sum(r['paid_amount_paise'] for r in data['payments'])
                data['summary'] = {'budget_inr':project['budget'],'allocated_inr':allocated/100,'committed_inr':committed/100,'paid_inr':paid/100,'outstanding_inr':(committed-paid)/100,'remaining_cash_inr':project['budget']-paid/100}
            results.append(sync_single_document(db,project,{'department':'producer','document_type':kind,'title':title},{'version':None,'content':data}))
        return {'documents':[r['document'] for r in results]}
