from io import BytesIO
from xml.sax.saxutils import escape
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer
from screenplay.formatter import create_screenplay_pdf
from cinematography.exporter import export_shotlist_pdf

HIDDEN = {'id','project_id','payment_id','day_id','member_id','source_fingerprint','file_path'}

def render_pdf(document):
    content = document['content']; kind = document['document_type']
    project = content.get('project',{}); data = content.get('data',content)
    if kind == 'budget':
        from documentation.budget_pdf import render_budget
        return render_budget(document)
    if kind == 'agreement' and content.get('template_version') in (1, 2):
        from documentation.agreements import render_agreement
        return render_agreement(document)
    if kind == 'call_sheet' and content.get('template_version') == 1:
        from documentation.call_sheets import render_call_sheet
        return render_call_sheet(document)
    if kind == 'screenplay':
        return create_screenplay_pdf(project,data,export_type='shooting')
    if kind == 'shot_list':
        return export_shotlist_pdf(project,data).getvalue()
    if kind == 'lighting_diagrams':
        data = {'technical_plan':data.get('technical_plan',{}), 'scene_lighting':[{'scene_number':s.get('scene_number'), 'heading':s.get('heading'), **{k:v for k,v in s.items() if 'light' in k.lower()}} for s in data.get('scenes',[])]}
    styles = getSampleStyleSheet(); styles['Title'].textColor=colors.HexColor('#8B6935')
    flow=[]
    def add(value,style='BodyText'):
        value=str(value)
        try: value.encode('cp1252')
        except UnicodeEncodeError: raise ValueError('Native-script PDF font support is not configured. Original content remains available in the data preview.')
        flow.append(Paragraph(escape(value).replace('\n','<br/>'),styles[style])); flow.append(Spacer(1,5))
    def walk(value,depth=0):
        if isinstance(value,dict):
            for k,v in value.items():
                if k in HIDDEN: continue
                label=k.replace('_',' ').title()
                if isinstance(v,(dict,list)):
                    add(label,'Heading2' if depth==0 else 'Heading3'); walk(v,depth+1)
                else:
                    if k.endswith('_paise') and isinstance(v,(int,float)): label=label.replace('Paise','INR'); v=f'{v/100:,.2f}'
                    add(f'{label}: {v if v is not None else "Not specified"}')
        elif isinstance(value,list):
            if not value: add('No records.')
            for i,v in enumerate(value,1):
                if isinstance(v,dict): add(f'Record {i}','Heading3')
                walk(v,depth+1)
        else: add(value)
    add(document['title'],'Title'); add(f"Document version {document['version']} | {document['status']}")
    walk(data)
    buf=BytesIO()
    def footer(canvas,doc):
        canvas.setFont('Helvetica',9); canvas.drawString(42,24,'CineCrew Production Studio'); canvas.drawRightString(A4[0]-42,24,f'Page {doc.page}')
    SimpleDocTemplate(buf,pagesize=A4,title=document['title']).build(flow,onFirstPage=footer,onLaterPages=footer)
    return buf.getvalue()
