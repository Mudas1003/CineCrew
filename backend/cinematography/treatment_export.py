from io import BytesIO
from xml.sax.saxutils import escape
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, PageBreak
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.lib import colors
from reportlab.graphics.shapes import Drawing, Rect, Circle, Line, String, Polygon
import math


def lighting_drawing(objects):
    d = Drawing(480, 300)
    d.add(Rect(0, 0, 480, 300, fillColor=colors.HexColor('#171717')))
    for x in range(0, 480, 30): d.add(Line(x,0,x,300,strokeColor=colors.HexColor('#333333')))
    for y in range(0, 300, 30): d.add(Line(0,y,480,y,strokeColor=colors.HexColor('#333333')))
    for o in objects:
        x,y = float(o['x'])*.75, 300-float(o['y'])*.75
        a = math.radians(float(o['angle']))
        c = colors.HexColor('#d4ab68')
        if o['kind'] in ('camera','key','fill','reflector','window','actor'):
            d.add(Line(x,y,x+35*math.cos(a),y-35*math.sin(a),strokeColor=c,strokeWidth=2))
        if o['kind']=='actor': d.add(Circle(x,y,10,fillColor=c,strokeColor=None))
        else: d.add(Rect(x-12,y-8,24,16,fillColor=c,strokeColor=None))
        d.add(String(x,y+13,str(o['label'])[:45],fontSize=8,fillColor=colors.white,textAnchor='middle'))
    return d


def export_treatment(title, plan, scene_number=None):
    out=BytesIO(); styles=getSampleStyleSheet(); story=[]
    def add(text,style='BodyText'):
        story.append(Paragraph(escape(str(text)).replace('\n','<br/>'),styles[style]))
    add(title,'Title'); add(f"Cinematography V{plan['version']} | Screenplay V{plan.get('source_screenplay_version','-')} | Director V{plan.get('source_director_version','-')}")
    if scene_number is None:
        add('Technical treatment','Heading1')
        for key,value in plan.get('technical_plan',{}).items():
            add(key.replace('_',' ').title(),'Heading2'); add(value)
    for scene in plan.get('scenes',[]):
        if scene_number is not None and scene['scene_number']!=scene_number: continue
        story.append(PageBreak()); add(f"Scene {scene['scene_number']} — {scene.get('title','')}",'Heading1'); add(scene.get('heading',''))
        if scene.get('lighting_layout'):
            add('Saved conceptual lighting layout (not to scale)','Heading2'); story.append(lighting_drawing(scene['lighting_layout']))
        else: add('No saved lighting layout.')
        if scene_number is None:
            for shot in scene.get('shots',[]):
                add(f"Shot {shot['shot_number']} — {shot.get('shot_size','')}",'Heading2')
                for key in ('camera','style','characters','props','action','blocking','dialogue'):
                    add(f"{key.title()}: {shot.get(key,'')}")
    def footer(c,doc):
        c.setFont('Helvetica',9); c.drawRightString(A4[0]-18*mm,12*mm,f'CineCrew | {doc.page}')
    SimpleDocTemplate(out,pagesize=A4,rightMargin=18*mm,leftMargin=18*mm,topMargin=18*mm,bottomMargin=20*mm).build(story,onFirstPage=footer,onLaterPages=footer)
    out.seek(0); return out
