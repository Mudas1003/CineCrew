import os, platform, json
from urllib.request import urlopen
from typing import Literal
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from core.model_router import settings, save_settings
from core.ai_metrics import snapshot
from core.cloud_ai import key_status, cloud_response
from core.llm import create_llm
from core.model_router import validate_routes
import time
router = APIRouter(prefix="/api/ai-settings", tags=["AI Settings"])
class Config(BaseModel):
    routes: dict | None = None
    default_model: Literal["qwen2.5:1.5b", "qwen2.5:3b"]
    creative_model: Literal["qwen2.5:1.5b", "qwen2.5:3b"]
def installed():
    try:
        with urlopen("http://127.0.0.1:11434/api/tags", timeout=3) as response:
            return True, [m["name"] for m in json.load(response).get("models", [])]
    except (OSError, ValueError, KeyError): return False, []
@router.get("")
def get_config():
    online, models = installed()
    return {"settings": settings(), "keys_configured": key_status(), "online": online, "models": models, "cpu": platform.processor() or platform.machine(), "logical_cores": os.cpu_count(), "metrics": snapshot()}
@router.put("")
def update_config(config: Config):
    try: return save_settings(config.default_model, config.creative_model, config.routes)
    except ValueError as e: raise HTTPException(400, str(e))
class TestConfig(BaseModel):
    provider: str
    model: str
@router.post("/test")
async def test_model(config: TestConfig):
    try:
        route = validate_routes({"other":config.model_dump()})["other"]
        prompt = "Write four natural Roman Hindi dialogue exchanges between Kabir and Meera at a cafe. English action only. No translations."
        start = time.perf_counter()
        if route["provider"] == "ollama":
            response = await create_llm(model=route["model"], max_tokens=300, timeout=180).ainvoke(prompt)
        else:
            response = await cloud_response(route["provider"], route["model"], "Follow the requested language and format.", prompt, 300, False, 60)
        return {"seconds":round(time.perf_counter()-start,2),"sample":response.content,"finish":response.response_metadata.get("done_reason")}
    except Exception as e: raise HTTPException(400, str(e) if isinstance(e, ValueError) else "Model test failed; check backend and provider configuration")

from core.usage import summary, set_limit
from pydantic import Field
class UsageLimit(BaseModel):
    daily: int = Field(ge=0, le=100000)
@router.get("/usage")
def usage():
    return summary()
@router.put("/usage")
def update_usage(config: UsageLimit):
    set_limit(config.daily)
    return summary()

from core.image_provider import config as image_config, save_config as save_image_config, provider_status, generate_image, validate, ImageProviderError
import base64
@router.get('/image')
def image_settings(): return provider_status()
@router.put('/image')
def update_image_settings(value: dict):
    try: return save_image_config(value)
    except (ValueError, TypeError, AttributeError) as e: raise HTTPException(400,str(e))
@router.post('/image/test')
def test_image(value: dict):
    try:
        route=validate(value); start=time.monotonic()
        image=generate_image('Black and white pencil storyboard, empty cafe table beside a window, wide cinematic composition, no text.',route)
        return {'image':'data:image/jpeg;base64,'+base64.b64encode(image).decode(),'seconds':round(time.monotonic()-start,2)}
    except (ValueError, ImageProviderError) as e: raise HTTPException(400,str(e))
