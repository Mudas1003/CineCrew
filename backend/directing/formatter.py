from io import BytesIO
from xml.sax.saxutils import escape
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, PageBreak
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from directing.vision import VISION_FIELDS
from directing.scene_direction import DIRECTION_FIELDS

def treatment_pdf(project,data,scene_number=None):
    buf=BytesIO(); styles=getSampleStyleSheet()
    styles['Heading2'].textColor=colors.HexColor('#795722')
    story=[]
    def p(text,style='BodyText'):
        story.append(Paragraph(escape(str(text)).replace('\n','<br/>'),styles[style]))
    def fields(obj,keys):
        for key in keys:
            if obj.get(key):
                p(key.replace('_',' ').title(),'Heading2'); p(obj[key]); story.append(Spacer(1,6))
    p('CINECREW / DIRECTOR’S DESK','Heading2'); p(project['title'],'Title'); p(f"Director treatment V{data['version']} | Screenplay V{data.get('source_screenplay_version','—')}")
    if scene_number is None:
        p('Creative Vision','Heading1'); fields(data['vision'],VISION_FIELDS)
    for s in data['scenes']:
        if scene_number is not None and s['scene_number']!=scene_number: continue
        if scene_number is None: story.append(PageBreak())
        p(f"Scene {s['scene_number']} — {s.get('title','')}",'Heading1'); p(s.get('heading','')); fields(s,DIRECTION_FIELDS)
    def footer(c,d):
        c.setFont('Helvetica',9); c.drawString(42,28,'CineCrew | Director treatment'); c.drawRightString(A4[0]-42,28,str(d.page))
    SimpleDocTemplate(buf,pagesize=A4,rightMargin=48,leftMargin=48,topMargin=48,bottomMargin=48).build(story,onFirstPage=footer,onLaterPages=footer)
    return buf.getvalue()
