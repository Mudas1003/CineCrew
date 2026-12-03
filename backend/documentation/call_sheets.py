from io import BytesIO
from xml.sax.saxutils import escape
from fastapi import HTTPException
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
from core.database import get_db
from documentation.storage import ensure_documentation_unlocked, create_document, update_document, get_document
from producing.schedule import get_schedule


def call_sheet_sources(project_id):
    with get_db() as db:
        project = ensure_documentation_unlocked(db, project_id)
        members = [dict(r) for r in db.execute('SELECT id,name,role,member_type,character_name,department,phone,status FROM crew_members WHERE project_id=? ORDER BY name',(project_id,))]
        bookings = [dict(r) for r in db.execute('SELECT title,booking_type,address,start_date,end_date,status FROM production_bookings WHERE project_id=?',(project_id,))]
    return {'title':project['title'],'days':get_schedule(project_id)['days'],'members':members,'bookings':bookings}


def render_call_sheet(document):
    d=document['content']; styles=getSampleStyleSheet(); flow=[]
    def p(v, style='BodyText'):
        v=str(v or '—')
        try: v.encode('cp1252')
        except UnicodeEncodeError: raise ValueError('Native-script PDF font support is not configured.')
        return Paragraph(escape(v).replace('\n','<br/>'),styles[style])
    def table(headers, rows, widths):
        flow.append(Table([[p(x) for x in headers]]+[[p(x) for x in row] for row in rows],colWidths=widths,repeatRows=1,style=TableStyle([('BACKGROUND',(0,0),(-1,0),colors.HexColor('#e5d5b7')),('VALIGN',(0,0),(-1,-1),'TOP'),('GRID',(0,0),(-1,-1),.35,colors.HexColor('#bbbbbb')),('ROWBACKGROUNDS',(0,1),(-1,-1),[colors.white,colors.HexColor('#f5f5f5')])]))) 
        flow.append(Spacer(1,12))
    flow.extend([p(d.get('production_title'),'Title'),p(document['title'],'Heading1'),p(f"DRAFT • Version {document['version']}"),Spacer(1,8)])
    if d.get('company'): flow.insert(0,p(d['company'],'Heading2'))
    if d.get('day_number'): flow.append(p('Shooting day '+str(d['day_number'])))
    from datetime import date
    try: shoot_date=date.fromisoformat(d.get('shoot_date','')).strftime('%d %B %Y')
    except (ValueError,TypeError): shoot_date=d.get('shoot_date')
    table(['Shoot date','General call','Estimated wrap'],[[shoot_date,d.get('call_time'),d.get('wrap_time')]],[160,160,160])
    for key,label in [('location','Location / address'),('parking','Parking and access'),('contacts','Key production contacts'),('director_contact','Director'),('producer_contact','Producer'),('ad_contact','Assistant director'),('hospital','Nearest hospital / emergency contacts'),('hospital_name','Hospital name'),('hospital_address','Hospital address'),('emergency_number','Emergency number')]:
        if d.get(key): flow.extend([p(label,'Heading3'),p(d.get(key))])
    flow.append(p('Shooting schedule','Heading2'))
    table(['Time','Scene','Activity / location'],[[r.get('time'),r.get('scene'),r.get('activity')] for r in d.get('activities',[])],[95,55,330])
    for kind,label in [('cast','Cast reporting'),('crew','Crew reporting')]:
        flow.append(p(label,'Heading2'))
        table(['Name','Role / character','Call','Instructions'],[[r.get('name'),r.get('role'),r.get('call'),r.get('notes')] for r in d.get(kind,[])],[125,125,65,165])
    for key,label in [('equipment','Equipment / props / costumes'),('notes','Special instructions')]:
        flow.extend([p(label,'Heading2'),p(d.get(key))])
    buf=BytesIO()
    def footer(c,doc):
        c.setFont('Helvetica',8); c.drawString(48,24,'CineCrew | Verify details before circulation'); c.drawRightString(A4[0]-48,24,str(doc.page))
    SimpleDocTemplate(buf,pagesize=A4,leftMargin=48,rightMargin=48,topMargin=36,bottomMargin=40).build(flow,onFirstPage=footer,onLaterPages=footer)
    return buf.getvalue()
