from io import BytesIO
from collections import defaultdict
from xml.sax.saxutils import escape
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle

def render_budget(document):
    c=document['content']; d=c.get('data',c); s=d.get('summary',{}); styles=getSampleStyleSheet(); flow=[]
    def p(v,style='BodyText'): return Paragraph(escape(str(v)),styles[style])
    def money(v): return f'{v:,.2f}'
    def table(headers,rows,widths):
        t=Table([[p(x) for x in headers]]+[[p(x) for x in row] for row in rows],colWidths=widths,repeatRows=1)
        t.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),colors.HexColor('#e5d5b7')),('ROWBACKGROUNDS',(0,1),(-1,-1),[colors.white,colors.HexColor('#f5f5f5')]),('VALIGN',(0,0),(-1,-1),'TOP'),('BOTTOMPADDING',(0,0),(-1,-1),7),('LINEBELOW',(0,0),(-1,0),.5,colors.grey)])); flow.extend([t,Spacer(1,12)])
    flow.extend([p('CINECREW / PRODUCTION FINANCE'),p(document['title'],'Title'),p(f"Version {document['version']} | {document['status']} | Amounts in INR"),Spacer(1,10)])
    budget=s.get('budget_inr',0); allocated=s.get('allocated_inr',0); committed=s.get('committed_inr',0); paid=s.get('paid_inr',0)
    table(['Budget','Allocated','Committed','Paid'],[[money(x) for x in (budget,allocated,committed,paid)]],[125]*4)
    table(['Outstanding','Remaining cash','Uncommitted budget'],[[money(committed-paid),money(budget-paid),money(budget-committed)]],[165,165,170])
    a=defaultdict(int); b=defaultdict(int); paid_cat=defaultdict(int)
    for r in d.get('production_budget_items',[]): a[r['category']]+=r['estimated_amount_paise']
    for r in d.get('payments',[]): b[r['category']]+=r['total_amount_paise']; paid_cat[r['category']]+=r['paid_amount_paise']
    rows=[]
    for k in sorted(a.keys()|b.keys()):
        rows.append([k.replace('_',' ').title(),money(a[k]/100),money(b[k]/100),money(paid_cat[k]/100),money((a[k]-b[k])/100)])
    rows.append(['TOTAL',money(sum(a.values())/100),money(sum(b.values())/100),money(sum(paid_cat.values())/100),money((sum(a.values())-sum(b.values()))/100)])
    flow.append(p('Category allocation and commitments','Heading2')); table(['Category','Allocated','Committed','Paid','Balance'],rows,[156,86,86,86,86])
    for k in sorted(b):
        if b[k]>a[k]: flow.append(p(f"Over allocation: {k.replace('_',' ').title()} by INR {money((b[k]-a[k])/100)}"))
    flow.append(p('Payment register','Heading2')); table(['Recipient / category','Committed','Paid','Outstanding'],[[r['recipient']+' / '+r['category'].replace('_',' '),money(r['total_amount_paise']/100),money(r['paid_amount_paise']/100),money((r['total_amount_paise']-r['paid_amount_paise'])/100)] for r in d.get('payments',[])],[230,90,90,90])
    buf=BytesIO()
    def footer(c,doc): c.setFont('Helvetica',8); c.drawString(48,24,'CineCrew | Financial snapshot'); c.drawRightString(A4[0]-48,24,str(doc.page))
    SimpleDocTemplate(buf,pagesize=A4,leftMargin=42,rightMargin=42,topMargin=36,bottomMargin=40).build(flow,onFirstPage=footer,onLaterPages=footer)
    return buf.getvalue()
