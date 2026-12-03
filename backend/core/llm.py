import time
from core.ai_metrics import record
import asyncio
import os
import json
from core.response_cache import response_cache

from core.model_router import resolve_route
from core.cloud_ai import cloud_response, CloudUnavailable

from langchain_ollama import ChatOllama
from langchain_core.messages import SystemMessage, HumanMessage


MODEL_NAME = os.getenv("CINECREW_MODEL", "qwen2.5:1.5b")
_generation_lock = asyncio.Lock()


def create_llm(
    max_tokens=256,
    json_mode=False,
    context_size=2048,
    timeout=180,
    model=None
):

    settings = {
        "model": model or MODEL_NAME,
        "temperature": 0.1 if json_mode else 0.3,
        "num_predict": max_tokens,
        "num_ctx": context_size,
        "keep_alive": "10m",
        "num_thread": 2,
        "repeat_penalty": 1.1,
        "client_kwargs": {
            "timeout": float(timeout)
        }
    }

    if json_mode:
        settings["format"] = "json"

    return ChatOllama(**settings)


llm = create_llm()


async def generate_response(
    role,
    prompt,
    max_tokens=256,
    json_mode=False,
    context_size=2048,
    timeout=240,
    detailed=False,
    compact_mode=False,
    task="general",
    profile="balanced",
    model=None,
    cacheable=False
):

    route = resolve_route(task, profile, model, role)
    provider, selected_model = route["provider"], route["model"]
    if provider != "ollama": cacheable = False
    start = time.perf_counter()

    print("\n[CINECREW] Agent started", flush=True)
    print(f"[MODEL] {provider}/{selected_model} task={task} profile={profile}", flush=True)
    print(f"[TOKEN LIMIT] {max_tokens}", flush=True)
    print(f"[CONTEXT SIZE] {context_size}", flush=True)
    print(f"[JSON MODE] {json_mode}", flush=True)
    print(f"[DETAILED MODE] {detailed}", flush=True)
    print(f"[COMPACT MODE] {compact_mode}", flush=True)

    instructions = """
You are part of CineCrew, an AI production studio
for independent filmmakers.

Follow these rules:
- Respect the filmmaker's story and budget.
- Use INR for all monetary amounts.
- Prioritise achievable filmmaking solutions.
- Avoid unnecessary introductions.
- Complete every sentence.
"""

    if detailed:

        instructions += """
- Provide detailed and complete creative content.
- Do not unnecessarily shorten scenes or dialogue.
- Maintain narrative and character consistency.
- Respect the requested screenplay and dialogue languages.
- Follow the requested structure precisely.
"""

    else:

        instructions += """
- Be practical, specific and concise.
"""

    if json_mode:

        instructions += """
- Return only valid JSON.
- Do not use Markdown or code fences.
- Follow the exact requested JSON structure.
- Include every required field.
- Complete the entire JSON object.
"""

        if not detailed:

            instructions += """
- Keep individual field values concise.
"""

    else:

        instructions += """
- Use clean formatting appropriate to the requested content.
"""

        if not detailed:

            instructions += """
- Keep your response under 130 words.
"""

    if compact_mode:

        instructions = """
You are CineCrew's professional screenwriter.

Follow the exact output format requested.
Respect the story, characters and languages.
Write meaningful, complete dramatic content.
Avoid repetition and unnecessary explanations.
Stay within the requested length.

MANDATORY:
- Include a non-empty continuity summary using S:
- Finish with END_SCENE.
- Never omit the completion marker.
- Return only the requested screenplay markup.
"""

    cache_key = response_cache.key(model=selected_model, role=role,
        instructions=instructions, prompt=prompt, max_tokens=max_tokens,
        json_mode=json_mode, context_size=context_size, task=task, profile=profile)
    active_llm = create_llm(
        max_tokens=max_tokens,
        json_mode=json_mode,
        context_size=context_size,
        timeout=timeout,
        model=selected_model
    ) if provider == "ollama" else None

    try:

        async with _generation_lock:
            if cacheable:
                cached = response_cache.get(cache_key)
                if cached is not None:
                    print("[AI CACHE] HIT", flush=True)
                    return cached
            inference_start = time.perf_counter()
            if provider != "ollama":
                try:
                    response = await cloud_response(provider, selected_model, f"{role}\n\n{instructions}", prompt, max_tokens, json_mode, timeout, task=task)
                except CloudUnavailable:
                    backup = route.get("fallback")
                    if not backup:
                        raise
                    provider, selected_model = backup["provider"], backup["model"]
                    print(f"[AI FALLBACK] {provider}/{selected_model}", flush=True)
                    if provider == "ollama":
                        response = await asyncio.wait_for(create_llm(max_tokens=max_tokens, json_mode=json_mode, context_size=context_size, timeout=timeout, model=selected_model).ainvoke([SystemMessage(content=f"{role}\n\n{instructions}"), HumanMessage(content=prompt)]), timeout=timeout)
                    else:
                        response = await cloud_response(provider, selected_model, f"{role}\n\n{instructions}", prompt, max_tokens, json_mode, timeout, task=task)
            else:
                response = await asyncio.wait_for(
                active_llm.ainvoke([
                    SystemMessage(
                        content=f"{role}\n\n{instructions}"
                    ),
                    HumanMessage(content=prompt)
                ]),
                timeout=timeout
            )

        elapsed = time.perf_counter() - start

        print(
            f"[CINECREW] Agent completed in {elapsed:.2f}s",
            flush=True
        )

        metadata = response.response_metadata or {}
        count = metadata.get("eval_count", 0) or 0
        duration = metadata.get("eval_duration", 0) or 0
        speed = count * 1e9 / duration if duration > 0 else 0
        print(f"[AI METRICS] inference={time.perf_counter()-inference_start:.2f}s "
              f"prompt_tokens={metadata.get('prompt_eval_count', 0)} "
              f"output_tokens={count} tokens_per_second={speed:.2f} "
              f"finish={metadata.get('done_reason', 'unknown')}", flush=True)

        record(model=f"{provider}/{selected_model}", task=task, profile=profile, seconds=round(time.perf_counter()-inference_start, 2), tokens=count, tokens_per_second=round(speed, 2), finish=metadata.get("done_reason", "unknown"))

        if response.response_metadata.get("done_reason") == "length":

            print(
                "[WARNING] Output reached token limit",
                flush=True
            )

            if json_mode or (detailed and not compact_mode):

                raise ValueError(
                    "AI generation reached the output token limit."
                )

        if not isinstance(response.content, str):

            raise ValueError(
                "Unexpected AI response format."
            )

        if not response.content.strip():

            raise ValueError(
                "AI returned an empty response."
            )

        if cacheable and metadata.get("done_reason") == "stop":
            valid = True
            if json_mode:
                try:
                    json.loads(response.content)
                except ValueError:
                    valid = False
            if compact_mode:
                valid = False  # scene validation happens downstream
            if valid:
                response_cache.put(cache_key, response.content)
                print("[AI CACHE] STORED", flush=True)

        return response.content

    except Exception as error:

        print(
            f"[AI ERROR] {error}",
            flush=True
        )

        raise