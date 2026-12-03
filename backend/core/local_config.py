"""Load local secrets before AI modules import; environment takes precedence."""
import os
from pathlib import Path

def load_local_config():
    path=Path(__file__).resolve().parent.parent / '.env.local'
    if not path.exists(): return
    allowed={'GEMINI_API_KEY','POLLINATIONS_API_KEY','GROQ_API_KEY','OPENROUTER_API_KEY','HF_TOKEN','CINECREW_GEMINI_MODEL','CINECREW_ADMIN_UID','CINECREW_ALLOWED_ORIGINS','CINECREW_SECURE_COOKIE','CINECREW_PRODUCTION','CINECREW_DATA_DIR','CINECREW_DOCUMENTS_DIR','FIREBASE_PROJECT_ID','GOOGLE_APPLICATION_CREDENTIALS','CINECREW_IMAGE_PROVIDER','CINECREW_IMAGE_MODEL'}
    for line in path.read_text(encoding='utf-8-sig').splitlines():
        key,sep,value=line.partition('=')
        if sep and key.strip() in allowed and value.strip(): os.environ.setdefault(key.strip(),value.strip().strip('"').strip("'"))
