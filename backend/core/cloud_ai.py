import asyncio
import os
import time
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from types import SimpleNamespace
import httpx
from core.usage import reserve, finish

ENDPOINTS = {"gemini":"https://generativelanguage.googleapis.com/v1beta/openai/chat/completions", "groq":"https://api.groq.com/openai/v1/chat/completions", "openrouter":"https://openrouter.ai/api/v1/chat/completions"}
KEYS = {"gemini":"GEMINI_API_KEY", "groq":"GROQ_API_KEY", "openrouter":"OPENROUTER_API_KEY"}
RETRYABLE = {408, 429, 500, 502, 503, 504}

class CloudUnavailable(ValueError):
    pass

def key_status():
    return {p:bool(os.getenv(k)) for p,k in KEYS.items()}

def retry_delay(response, attempt):
    delay = 2 ** (attempt + 1)
    raw = response.headers.get('Retry-After') if response is not None else None
    if raw:
        try:
            delay = max(delay, float(raw))
        except ValueError:
            try:
                delay = max(delay, (parsedate_to_datetime(raw) - datetime.now(timezone.utc)).total_seconds())
            except (ValueError, TypeError, OverflowError):
                pass
    return delay

def error_message(provider, status):
    messages = {400:'Invalid request or unsupported model configuration.', 401:'API key rejected; check backend credentials.', 403:'Access denied; check project permissions.', 404:'Model or endpoint unavailable; verify the model ID.', 429:'Rate limit or quota exceeded; check provider usage and retry later.', 402:'Provider requires credits or billing; check account settings.'}
    return f'{provider} HTTP {status}: {messages.get(status, "Temporary provider failure; retry later." if status in RETRYABLE else "Provider rejected the request.")}'

async def cloud_response(provider, model, system, prompt, max_tokens, json_mode, timeout, task="test"):
    if provider not in KEYS:
        raise ValueError('Unsupported cloud provider')
    key = os.getenv(KEYS[provider])
    if not key:
        raise ValueError(f'Set {KEYS[provider]} in backend/.env.local or the backend terminal and restart')
    payload = {'model':model,'messages':[{'role':'system','content':system},{'role':'user','content':prompt}],'max_tokens':max_tokens,'temperature':0.1 if json_mode else 0.3}
    if json_mode:
        payload['response_format']={'type':'json_object'}
    deadline = time.monotonic() + float(timeout)
    async with httpx.AsyncClient(follow_redirects=False) as client:
        for attempt in range(3):
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise ValueError(f'{provider}: cloud request time budget exhausted')
            usage_id = reserve(provider, model, task, "text", attempt+1)
            started = time.monotonic()
            response = None
            try:
                response = await asyncio.wait_for(client.post(ENDPOINTS[provider],headers={'Authorization':f'Bearer {key}'},json=payload,timeout=remaining), timeout=remaining)
            except asyncio.CancelledError:
                finish(usage_id, "cancelled", time.monotonic()-started)
                raise
            except (httpx.ConnectError, httpx.ConnectTimeout):
                finish(usage_id, "failed", time.monotonic()-started)
                message = f'{provider}: connection failed'
            except (httpx.HTTPError, asyncio.TimeoutError):
                finish(usage_id, "failed", time.monotonic()-started)
                raise ValueError(f'{provider}: request interrupted or timed out; generation may have been processed. Retry manually.') from None
            else:
                if response.status_code == 200:
                    try:
                        data = response.json(); choice = data['choices'][0]; usage = data.get('usage') or {}
                        content = choice['message'].get('content')
                        if not isinstance(content,str) or not content.strip():
                            raise ValueError('Empty content')
                        finish(usage_id, "success", time.monotonic()-started, usage.get("prompt_tokens"), usage.get("completion_tokens"))
                        return SimpleNamespace(content=content,response_metadata={'done_reason':choice.get('finish_reason'),'eval_count':usage.get('completion_tokens',0),'prompt_eval_count':usage.get('prompt_tokens',0)})
                    except (KeyError, IndexError, TypeError, ValueError, AttributeError):
                        finish(usage_id, "failed", time.monotonic()-started)
                        raise ValueError(f'{provider}: empty or unsupported response') from None
                finish(usage_id, "failed", time.monotonic()-started)
                message = error_message(provider,response.status_code)
                if response.status_code not in RETRYABLE:
                    raise ValueError(message)
            delay = retry_delay(response,attempt)
            if attempt == 2 or delay > 30 or time.monotonic() + delay >= deadline:
                raise CloudUnavailable(message + f' (attempt {attempt+1}/3; retry stopped)')
            print(f'[CLOUD RETRY] {provider}/{model}: attempt {attempt+1}/3 failed; retry in {delay:.1f}s',flush=True)
            await asyncio.sleep(delay)
