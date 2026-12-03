"""Optional OpenAI-compatible image endpoint; no credentials stored in source."""
import os, json, base64, urllib.request, urllib.error

class ImageProviderError(RuntimeError):
    pass

from core.database import get_db
import threading, time, re
_lock = threading.Lock()
_last = {}
PROVIDERS = ('manual','gemini','huggingface','pollinations','endpoint')
def config():
    with get_db() as db:
        db.execute('CREATE TABLE IF NOT EXISTS image_config (id INTEGER PRIMARY KEY, content TEXT NOT NULL)')
        row=db.execute('SELECT content FROM image_config WHERE id=1').fetchone()
    if row: return json.loads(row[0])
    return {'provider':os.getenv('CINECREW_IMAGE_PROVIDER') or ('endpoint' if os.getenv('CINECREW_IMAGE_URL') else 'manual'),'model':os.getenv('CINECREW_IMAGE_MODEL',''),'fallback':None}
def validate(route):
    provider=route.get('provider'); model=route.get('model','').strip()
    if provider not in PROVIDERS or (provider!='manual' and not re.fullmatch(r'[A-Za-z0-9._/-]{1,200}',model)):
        raise ValueError('Select a valid provider and exact model ID.')
    return {'provider':provider,'model':model}
def save_config(value):
    route=validate(value); route['fallback']=validate(value['fallback']) if value.get('fallback') else None
    if route['fallback'] and (route['fallback']['provider']=='manual' or route['provider']=='manual' or route['fallback']==validate(route)):
        raise ValueError('Choose a different automatic backup route.')
    with get_db() as db:
        db.execute('CREATE TABLE IF NOT EXISTS image_config (id INTEGER PRIMARY KEY, content TEXT NOT NULL)')
        db.execute('INSERT INTO image_config VALUES(1,?) ON CONFLICT(id) DO UPDATE SET content=excluded.content',(json.dumps(route),))
    return route

def ready(route):
    p=route['provider']
    return bool(route['model'] and {'gemini':os.getenv('GEMINI_API_KEY'),'huggingface':os.getenv('HF_TOKEN'),'pollinations':os.getenv('POLLINATIONS_API_KEY'),'endpoint':os.getenv('CINECREW_IMAGE_URL')}.get(p))
def provider_status():
    route=config()
    return {**route,'configured':ready(route),'backup_configured':bool(route.get('fallback') and ready(route['fallback']))}

class RemoteError(ImageProviderError):
    def __init__(self, provider, code):
        self.code=code
        super().__init__(f'{provider} HTTP {code}: '+('Quota or rate limit reached. Check provider dashboard; do not repeatedly retry.' if code==429 else 'Check provider access, model and service availability.'))

def fetch(url, headers, body=None):
    req=urllib.request.Request(url,headers=headers,data=json.dumps(body).encode() if body is not None else None)
    with urllib.request.urlopen(req,timeout=180) as r:
        raw=r.read(24*1024*1024+1)
    if len(raw)>24*1024*1024: raise ValueError('response too large')
    return raw

def normalize(raw):
    import io
    from PIL import Image
    with Image.open(io.BytesIO(raw)) as im:
        if im.width*im.height>16000000: raise ValueError('image too large')
        im.thumbnail((1920,1920)); buf=io.BytesIO(); im.convert('RGB').save(buf,format='JPEG',quality=90)
        return buf.getvalue()

def request_image(route,prompt):
    from urllib.parse import quote, urlencode
    p,m=route['provider'],route['model']; headers={'Content-Type':'application/json'}
    if p=='gemini':
        headers['x-goog-api-key']=os.environ['GEMINI_API_KEY']
        raw=fetch('https://generativelanguage.googleapis.com/v1beta/models/'+quote(m,safe='')+':generateContent',headers,{'contents':[{'parts':[{'text':prompt}]}],'generationConfig':{'responseModalities':['TEXT','IMAGE']}})
        for c in json.loads(raw).get('candidates',[]):
            for part in c.get('content',{}).get('parts',[]):
                inline=part.get('inlineData') or part.get('inline_data') or {}
                if inline.get('data'): return normalize(base64.b64decode(inline['data'],validate=True))
        raise ImageProviderError('Gemini returned no image.')
    if p=='huggingface':
        headers['Authorization']='Bearer '+os.environ['HF_TOKEN']
        return normalize(fetch('https://router.huggingface.co/hf-inference/models/'+quote(m,safe='/'),headers,{'inputs':prompt}))
    if p=='pollinations':
        headers['Authorization']='Bearer '+os.environ['POLLINATIONS_API_KEY']
        return normalize(fetch('https://gen.pollinations.ai/image/'+quote(prompt,safe='')+'?'+urlencode({'model':m,'width':1024,'height':576}),headers))
    if p=='endpoint':
        if os.getenv('CINECREW_IMAGE_KEY'): headers['Authorization']='Bearer '+os.environ['CINECREW_IMAGE_KEY']
        raw=fetch(os.environ['CINECREW_IMAGE_URL'],headers,{'model':m,'prompt':prompt,'n':1,'size':os.getenv('CINECREW_IMAGE_SIZE','1024x1024'),'response_format':'b64_json'})
        return normalize(base64.b64decode(json.loads(raw)['data'][0]['b64_json'],validate=True))
    raise ImageProviderError('Manual mode: copy prompt and upload an image.')

def attempt(route,prompt,number):
    from core.usage import reserve, finish
    if not ready(route): raise ImageProviderError('Image provider credentials or model missing. Configure backend environment first.')
    p=route['provider']; key=(p,route['model'])
    with _lock:
        time.sleep(max(0, 5-(time.monotonic()-_last.get(key,0))))
        try: ident=reserve(p,route['model'],'storyboard','image',number)
        except ValueError as e: raise ImageProviderError(str(e)) from None
        start=time.monotonic(); status='failed'
        try:
            result=request_image(route,prompt); status='success'; return result
        except urllib.error.HTTPError as e: raise RemoteError(p,e.code) from None
        except (OSError,ValueError,KeyError,IndexError,TypeError): raise ImageProviderError(f'{p} unavailable or returned an invalid image.') from None
        finally:
            _last[key]=time.monotonic(); finish(ident,status,time.monotonic()-start)

def generate_image(prompt, route=None):
    if not prompt.strip() or len(prompt)>12000: raise ImageProviderError('Invalid image prompt.')
    route=route or config()
    try: return attempt(route,prompt,1)
    except RemoteError as e:
        backup=route.get('fallback')
        if backup and e.code in (429,500,502,503,504): return attempt(backup,prompt,2)
        raise
