from io import BytesIO
from xml.sax.saxutils import escape
from reportlab.lib.pagesizes import A4
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, KeepTogether
from pydantic import BaseModel, Field, field_validator
from documentation.storage import create_document, update_document, get_document
from fastapi import HTTPException

CLAUSES = [
('Purpose and scope','The parties agree to cooperate in connection with the named production. The specific services, deliverables, dates, fees and any rights granted shall be established in a separate written engagement schedule accepted by both parties. This agreement does not itself require unspecified services.'),
('Responsibilities','Each party shall perform its agreed obligations with reasonable skill, care and professionalism, provide necessary information and promptly communicate any material difficulty affecting performance.'),
('Availability and changes','The parties shall coordinate availability and production requirements in advance. Material changes to scope, dates or deliverables require mutual written agreement. Neither party is obliged to accept unreasonable or unsafe changes.'),
('Compensation and expenses','Fees, payment milestones, taxes and reimbursable expenses shall be agreed in writing before work begins. Undisputed amounts shall be paid as agreed. Nothing in this agreement waives statutory wage or payment rights.'),
('Professional conduct','The parties shall maintain a respectful workplace, refrain from harassment, discrimination and unlawful conduct, and comply with reasonable production policies communicated in advance.'),
('Safety and welfare','Each party shall comply with applicable safety requirements. Unsafe work may be declined without retaliation. Necessary permissions, insurance and protective measures shall be arranged by the responsible party.'),
('Confidentiality','Nonpublic scripts, footage, commercial information and personal information received in confidence shall be protected and used only for agreed production purposes. This does not restrict lawful reporting, legal advice, required disclosure or information already lawfully public.'),
('Publicity and materials','Neither party shall publish confidential production materials or imply endorsement without permission. Publicity, likeness, voice and promotional usage rights require specific written consent where applicable.'),
('Intellectual property','Each party retains its pre-existing intellectual property. Ownership, licences, assignment, territory, duration, media and consideration for new work shall be specified separately in writing in accordance with applicable law. No blanket transfer is implied.'),
('Third-party rights','Each party shall disclose known restrictions on materials it supplies and obtain permissions for which it has expressly accepted responsibility. No party may knowingly supply unlawfully obtained material.'),
('Credits','Credits, where applicable, shall be agreed in writing, subject to applicable legal rights. Any material credit error shall be addressed reasonably.'),
('Property and information','Production property shall be used responsibly and returned when no longer required. Personal information shall be handled only for legitimate purposes and protected against unauthorized disclosure.'),
('Termination','Either party may terminate for a material breach not remedied within a reasonable period after written notice, or immediately where serious unlawful conduct or safety risks justify it. Accrued payment obligations and applicable statutory rights remain unaffected.'),
('Force majeure','A party affected by circumstances reasonably beyond its control shall notify the other promptly and take reasonable steps to reduce disruption. The parties shall agree any rescheduling or cancellation consequences in writing.'),
('Liability','Each party is responsible for loss attributable to its own breach or unlawful conduct to the extent provided by applicable law. Nothing excludes liability that cannot lawfully be excluded or creates an unlimited indemnity.'),
('Disputes and applicable law','The parties shall first attempt good-faith resolution. Applicable law and competent jurisdiction shall be determined under applicable legal rules unless separately agreed in writing. Mandatory statutory remedies remain available.'),
('Entire agreement and amendments','This agreement and mutually accepted written schedules form the agreed terms on their subject matter. Amendments require mutual written acceptance. An unenforceable provision shall not invalidate the remaining provisions where legally permissible.'),
('Acceptance','Each party confirms that it has read the agreement, had an opportunity to seek independent advice and voluntarily accepts the terms upon execution. The signatures and dates below are to be completed by the parties themselves.')]

# India-oriented drafting references; applicability depends on the facts.
TYPE_TERMS = {
    "Production Agreement": [("Engagement schedule", "Identify the services, dates, consideration and deliverables in a signed schedule before performance.")],
    "Actor Agreement": [("Performance and recording", "Specify character, shooting dates, rehearsals, dubbing and any additional services in the engagement schedule. Intimate or hazardous scenes require separate informed consent."), ("Performer's rights", "Specify recording, reproduction, distribution, publicity and permitted uses of the performance in writing, subject to applicable performer rights under sections 38, 38A and 38B of the Copyright Act, 1957. No synthetic voice or likeness use is authorized by this clause.")],
    "Crew Agreement": [("Technical services and deliverables", "Specify department, duties, working hours, equipment responsibilities, delivery formats and handover requirements in the engagement schedule. Applicable employment, wage and workplace protections remain unaffected."), ("Work product", "Identify ownership and any assignment or licence of copyrightable deliverables in a signed schedule consistent with sections 17, 18 and 19 of the Copyright Act, 1957, as applicable.")],
    "Director Agreement": [("Creative services", "Specify preparation, direction, post-production involvement, consultation and approval authority in the engagement schedule. Creative control and final cut are not implied."), ("Credit and rights", "Agree credit, deliverables and any copyright assignment or licence expressly in writing, subject to applicable provisions of the Copyright Act, 1957.")],
    "Location Agreement": [("Premises and access", "Identify the premises, authorized areas, dates, hours, access restrictions, fees and restoration obligations in a signed location schedule. The granting party must have authority to permit access."), ("Permissions and restoration", "Obtain applicable owner, municipal and filming permissions before entry. Record existing condition and agree responsibility for damage, utilities and restoration. This agreement does not itself grant a tenancy or unrestricted access.")],
    "Equipment Rental Agreement": [("Equipment and custody", "Record inventory, serial numbers, condition, rental period, charges, insurance and return arrangements in a signed schedule. Inspect equipment at handover and return."), ("Care and return", "The receiving party shall exercise reasonable care and return equipment as agreed, subject to applicable bailment provisions of the Indian Contract Act, 1872. Loss and damage shall be assessed on evidence and agreed terms, not automatic penalties.")],
    "Non-Disclosure Agreement": [("Confidential information", "Identify protected information, permitted recipients, purpose and confidentiality period in a signed schedule. Exclude information independently developed, already lawfully known or lawfully public."), ("Permitted disclosures", "Disclosures required by law and protected reporting remain permitted. On request, return or securely delete confidential material except lawful retention copies. No restriction on lawful trade or employment is implied.")],
    "Appearance Release": [("Consent and permitted use", "Identify the recorded appearance, project, media, territory, duration and consideration in a signed release schedule. Consent must be informed and voluntary; no unrelated advertising or synthetic likeness use is implied."), ("Capacity and privacy", "Obtain appropriate guardian consent and applicable permissions for minors. Respect applicable privacy and performer rights, including the Copyright Act, 1957 where relevant.")],
    "Music Rights Agreement": [("Rights clearance", "Identify composition, lyrics, sound recording, rights holders, synchronization and master-use permissions, media, territory, term and consideration in a signed rights schedule."), ("Copyright and royalties", "Any assignment or licence must comply with applicable provisions of the Copyright Act, 1957, including sections 18, 19, 30 and 30A where relevant. Statutory royalty entitlements are not waived. No rights are granted merely by naming this agreement.")],
}

class AgreementRequest(BaseModel):
    heading: str = Field(min_length=1,max_length=150)
    first_party: str = Field(min_length=1,max_length=200)
    second_party: str = Field(min_length=1,max_length=200)
    company: str = Field(default="",max_length=2000)
    first_address: str = Field(default="",max_length=2000)
    second_address: str = Field(default="",max_length=2000)
    execution_date: str = Field(default="",max_length=2000)
    engagement_dates: str = Field(default="",max_length=2000)
    remuneration: str = Field(default="",max_length=2000)
    deliverables: str = Field(default="",max_length=2000)
    expected_version: int | None = Field(default=None,ge=1)
    @field_validator('heading','first_party','second_party')
    @classmethod
    def clean(cls,v):
        if not v.strip(): raise ValueError('Required field')
        return v.strip()

def save_agreement(project_id, request, document_id=None):
    from core.database import get_db
    from documentation.storage import ensure_documentation_unlocked
    with get_db() as db:
        project=ensure_documentation_unlocked(db,project_id)
    if request.heading not in TYPE_TERMS: raise HTTPException(422, 'Select a supported agreement type')
    terms = [(h,t) for h,t in CLAUSES if h != 'Disputes and applicable law']
    terms.insert(-2, ('Governing law and disputes', 'This agreement is intended to be governed by Indian law, including the Indian Contract Act, 1872 where applicable. Parties shall first seek good-faith resolution; competent courts and mandatory statutory remedies remain available. Applicable stamp duty and execution requirements must be checked before signing.'))
    terms = terms[:3] + TYPE_TERMS[request.heading] + terms[3:]
    content={'template_version':2,'production':project['title'],'heading':request.heading,'first_party':request.first_party,'second_party':request.second_party,'clauses':[{'heading':h,'text':t} for h,t in terms]}
    content['engagement'] = {k:getattr(request,k) for k in ['company', 'first_address', 'second_address', 'execution_date', 'engagement_dates', 'remuneration', 'deliverables']}
    if document_id:
        current=get_document(project_id,document_id)
        if current['document_type']!='agreement' or current['content'].get('template_version') not in (1,2): raise HTTPException(409,'Not a universal agreement')
        if request.expected_version is None: raise HTTPException(422,'Expected version required')
        return update_document(project_id,document_id,request.expected_version,request.heading,content,'Agreement details updated')
    return create_document(project_id,'agreement',request.heading,content,'Production agreement draft')

def render_agreement(document):
    c=document['content']; styles=getSampleStyleSheet(); styles['BodyText'].fontSize=10; styles['BodyText'].leading=15
    flow=[]
    def p(s,style='BodyText'): return Paragraph(escape(str(s)),styles[style])
    flow.extend([p(c['heading'],'Title'),p(c['production'],'Heading2'),p('Between '+c['first_party']+' (First Party) and '+c['second_party']+' (Second Party).'),p('Effective upon execution by both parties. Complete any required engagement schedule before signing.'),Spacer(1,12)])
    details=c.get('engagement',{})
    if details.get('company'): flow.insert(0,p(details['company'],'Heading2'))
    flow.append(p('Engagement schedule (complete before signing)','Heading2'))
    for key in ['first_address','second_address','execution_date','engagement_dates','remuneration','deliverables']:
        flow.append(p(key.replace('_',' ').title()+': '+(details.get(key) or 'To be agreed in writing')))
    flow.append(Spacer(1,10))
    for i,clause in enumerate(c['clauses'],1):
        flow.append(KeepTogether([p(f'{i}. {clause["heading"]}','Heading3'),p(clause['text']),Spacer(1,7)]))
    flow.append(KeepTogether([p('Execution','Heading2'),Spacer(1,35),Table([[p('________________________'),p('________________________')],[p(c['first_party']),p(c['second_party'])],[p('First Party signature'),p('Second Party signature')],[p('Date: __________________'),p('Date: __________________')]],colWidths=[225,225])]))
    buf=BytesIO()
    def footer(canvas,doc):
        canvas.setFont('Helvetica',9); canvas.setFillColor(colors.grey); canvas.drawString(42,25,'CineCrew | Production agreement'); canvas.drawRightString(A4[0]-42,25,str(doc.page))
    SimpleDocTemplate(buf,pagesize=A4,leftMargin=48,rightMargin=48,topMargin=48,bottomMargin=48).build(flow,onFirstPage=footer,onLaterPages=footer)
    return buf.getvalue()
