"""Conservative import: preserve text, flag ambiguous lines for review."""
import base64, re
from io import BytesIO
from pathlib import Path

def extract_text(filename, encoded):
    if len(encoded)>14_000_000: raise ValueError("Maximum file size is 10 MB")
    raw=base64.b64decode(encoded, validate=True)
    if len(raw)>10_000_000: raise ValueError("Maximum file size is 10 MB")
    ext=Path(filename).suffix.lower()
    if ext in {'.txt','.fountain'}: text=raw.decode('utf-8-sig')
    elif ext=='.docx':
        from docx import Document
        text='\n'.join(p.text for p in Document(BytesIO(raw)).paragraphs)
    elif ext=='.pdf':
        from pypdf import PdfReader
        reader=PdfReader(BytesIO(raw))
        if len(reader.pages)>300: raise ValueError('Maximum 300 pages')
        text='\n'.join(p.extract_text() or '' for p in reader.pages)
    else: raise ValueError('Supported files: TXT, Fountain, DOCX, PDF')
    if not text.strip(): raise ValueError('No extractable text; scanned PDFs need OCR')
    if len(text)>500000: raise ValueError('Script text too long')
    return text

def parse_import(text):
    scenes=[]; warnings=[]; scene=None; speaker=False
    for raw in text.splitlines():
        line=raw.strip()
        if not line: speaker=False; continue
        if re.match(r'^(?:\d+[. ]+)?(?:INT\.?/EXT\.?|EXT\.?/INT\.?|INT\.|EXT\.|I/E\.)\s',line,re.I):
            scene={'scene_number':len(scenes)+1,'heading':re.sub(r'^\d+[. ]+','',line).upper(),'blocks':[]}; scenes.append(scene); speaker=False; continue
        if scene is None:
            scene={'scene_number':1,'heading':'INT./EXT. LOCATION TO BE CONFIRMED','blocks':[]}; scenes.append(scene); warnings.append('Missing initial scene heading; review placeholder.')
        blocks=scene['blocks']
        m=re.match(r'^([A-Za-z][A-Za-z .\-]{0,35}):\s+(.+)$',line)
        if m and m.group(1).upper() not in {'ACTION','CAMERA','NOTE','TITLE'}:
            blocks.extend([{'type':'character','text':m.group(1).upper()},{'type':'dialogue','text':m.group(2)}]); speaker=True
        elif line.upper().endswith(' TO:') or line.upper() in {'FADE OUT.','FADE IN:'}: blocks.append({'type':'transition','text':line.upper()}); speaker=False
        elif line.isupper() and re.fullmatch(r'[A-Z][A-Z .\-]{0,35}(?: \(V.O.\)| \(O.S.\))?',line) and len(line.split())<=4:
            blocks.append({'type':'character','text':line}); speaker=True
        elif speaker and line.startswith('(') and line.endswith(')'): blocks.append({'type':'parenthetical','text':line[1:-1]})
        else: blocks.append({'type':'dialogue' if speaker else 'action','text':line})
    if not scenes: raise ValueError('Empty screenplay')
    warnings.append('Automatic classification is approximate; review speaker cues, title text and scene headings before export.')
    return scenes,warnings
