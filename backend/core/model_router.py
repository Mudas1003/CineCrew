import os, json, threading
from pathlib import Path
PROFILES = {"quick", "balanced", "professional"}
from core.database import DATA_DIR
PATH = DATA_DIR / "ai_settings.json"
MODELS = {"qwen2.5:1.5b", "qwen2.5:3b"}
PROVIDERS = {"ollama", "gemini", "groq", "openrouter"}
GROUPS = ("writing", "direction", "cinematography", "production", "other")
LOCK = threading.RLock()
def settings():
    result = {"default_model": os.getenv("CINECREW_MODEL", "qwen2.5:1.5b"), "creative_model": os.getenv("CINECREW_CREATIVE_MODEL", "qwen2.5:1.5b"), "routes": {}}
    model = os.getenv("CINECREW_GEMINI_MODEL")
    if model:
        result["routes"] = validate_routes({g: {"provider": "gemini", "model": model} for g in GROUPS})
    try:
        saved = json.loads(PATH.read_text(encoding="utf-8"))
        for k in ("default_model", "creative_model"):
            if saved.get(k) in MODELS: result[k] = saved[k]
        result["routes"] = validate_routes(saved.get("routes", {}))
    except (OSError, ValueError, AttributeError, TypeError): pass
    return result

def validate_routes(routes):
    if not isinstance(routes, dict): raise ValueError("Invalid routes")
    result = {}
    for group, route in routes.items():
        if group not in GROUPS or not isinstance(route, dict): raise ValueError("Invalid department")
        provider, model = route.get("provider"), route.get("model", "")
        if provider not in PROVIDERS or not isinstance(model, str) or not model.strip() or len(model)>200 or any(c.isspace() for c in model): raise ValueError("Invalid provider or model ID")
        result[group] = {"provider": provider, "model": model}
        fallback = route.get("fallback")
        if fallback is not None:
            if not isinstance(fallback, dict) or fallback.get("fallback") is not None:
                raise ValueError("Invalid fallback")
            backup = validate_routes({group: fallback})[group]
            if provider == "ollama" or backup == result[group]:
                raise ValueError("Fallback requires a cloud primary and a different backup")
            result[group]["fallback"] = backup
    return result

def save_settings(default_model, creative_model, routes=None):
    if default_model not in MODELS or creative_model not in MODELS: raise ValueError("Unsupported local model")
    with LOCK:
        data = dict(default_model=default_model, creative_model=creative_model, routes=validate_routes(routes if routes is not None else settings()["routes"]))
        PATH.parent.mkdir(parents=True, exist_ok=True)
        tmp = PATH.with_suffix(".tmp")
        tmp.write_text(json.dumps(data), encoding="utf-8")
        tmp.replace(PATH)
    return settings()

def group_for(task, role=""):
    t = task.lower()
    if t.startswith(("screenplay", "story_bible", "outline", "proofread")): return "writing"
    if t.startswith("director"): return "direction"
    if t.startswith(("shot", "technical_plan", "visual_plan", "equipment", "storyboard")): return "cinematography"
    if t.startswith("producer"): return "production"
    if t == "general" and role.strip().lower() in {"you are cinecrew's director of photography.\n\n    specialise in cinematic visuals using\n    affordable equipment and practical lighting.\n\n    prioritise existing equipment, rentals,\n    natural light and minimal setups.\n\n    never assume expensive equipment must be purchased.": 'cinematography', "you are cinecrew's independent film director.\n\n    specialise in visual storytelling,\n    natural performances and cinematic realism.\n\n    translate the screenplay into an achievable\n    creative vision without changing its characters\n    or central story.": 'direction', "you are cinecrew's executive producer.\n\n    specialise in independent indian filmmaking,\n    resource management and production feasibility.\n\n    evaluate the creative team's recommendations.\n\n    identify expensive or unrealistic requirements.\n    do not generate a new financial breakdown.": 'production', "you are cinecrew's lead screenwriter,\n    specialising in independent indian cinema.\n\n    create original, emotionally engaging stories.\n    respect the original concept.\n    prioritise limited locations, small casts\n    and achievable production requirements.": 'writing', "you are cinecrew's cinematography equipment\ncoordinator.\n\nprepare a consolidated equipment requirement\nlist for an independent film.\n\navoid unnecessary purchases and duplicate items.": 'cinematography', "you are cinecrew's professional cinematographer.\n\nrevise one individual shot according to the\nfilmmaker's creative feedback.\n\npreserve the approved screenplay, dialogue,\ncharacters and director's creative vision.": 'cinematography', "you are cinecrew's professional director\nof photography.\n\ncreate detailed, production-ready shot lists\nfor independent films.\n\nthink like a cinematographer working alongside\na professional film director.\n\npreserve the approved screenplay and\ndirector's creative vision.\n\nfollow the requested json structure exactly.\n\ndialogue references must be integer block ids,\nnot dialogue text or character names.": 'cinematography', "you are cinecrew's professional director of photography.\n\ndevelop achievable technical plans for independent\nindian film productions.\n\nprioritise affordable equipment, natural light,\npractical lighting and rental equipment.": 'cinematography', "you are cinecrew's professional director\nof photography.\n\ndevelop a consistent cinematic visual identity\nfor independent indian films.\n\nprioritise storytelling, practical equipment,\nnatural lighting and affordable production.": 'cinematography', "you are cinecrew's professional cinematographer\nand lighting designer.\n\ntranslate the approved creative direction\nand shot list into an achievable technical\nshooting plan.\n\nwork within the filmmaker's budget.": 'cinematography', "you are cinecrew's professional film director.\n\nprovide practical, scene-specific creative direction.\n\npreserve the approved screenplay, characters,\ndialogue and story events.\n\nreturn valid json only.": 'direction', "you are cinecrew's professional film director.\n\nspecialise in indian independent cinema,\nvisual storytelling, realistic performances,\nemotional depth and practical production design.\n\ntranslate the approved screenplay into a\nconsistent cinematic vision.\n\ndo not rewrite the story or dialogue.": 'direction', "you are cinecrew's professional screenplay planner.\n\ncreate connected cinematic scenes that develop\nthe story naturally.\n\nrespect the established characters, story ending,\nbudget and continuity rules.\n\nreturn valid json only.": 'writing', "you are cinecrew's lead professional screenwriter,\n    specialising in independent indian cinema.\n\n    develop original, emotionally engaging stories.\n    respect the filmmaker's concept, language,\n    budget and creative instructions.\n\n    maintain character consistency and narrative\n    continuity throughout the production.\n\n    return valid json only.": 'writing', "you are cinecrew's professional screenplay editor.\n\nrevise only the selected scene according to the\nfilmmaker's feedback.\n\npreserve the established story, character identities,\nlocation and narrative continuity.\n\ndo not rewrite any other scene.\n\nreturn valid json only.": 'writing'}: return {"you are cinecrew's director of photography.\n\n    specialise in cinematic visuals using\n    affordable equipment and practical lighting.\n\n    prioritise existing equipment, rentals,\n    natural light and minimal setups.\n\n    never assume expensive equipment must be purchased.": 'cinematography', "you are cinecrew's independent film director.\n\n    specialise in visual storytelling,\n    natural performances and cinematic realism.\n\n    translate the screenplay into an achievable\n    creative vision without changing its characters\n    or central story.": 'direction', "you are cinecrew's executive producer.\n\n    specialise in independent indian filmmaking,\n    resource management and production feasibility.\n\n    evaluate the creative team's recommendations.\n\n    identify expensive or unrealistic requirements.\n    do not generate a new financial breakdown.": 'production', "you are cinecrew's lead screenwriter,\n    specialising in independent indian cinema.\n\n    create original, emotionally engaging stories.\n    respect the original concept.\n    prioritise limited locations, small casts\n    and achievable production requirements.": 'writing', "you are cinecrew's cinematography equipment\ncoordinator.\n\nprepare a consolidated equipment requirement\nlist for an independent film.\n\navoid unnecessary purchases and duplicate items.": 'cinematography', "you are cinecrew's professional cinematographer.\n\nrevise one individual shot according to the\nfilmmaker's creative feedback.\n\npreserve the approved screenplay, dialogue,\ncharacters and director's creative vision.": 'cinematography', "you are cinecrew's professional director\nof photography.\n\ncreate detailed, production-ready shot lists\nfor independent films.\n\nthink like a cinematographer working alongside\na professional film director.\n\npreserve the approved screenplay and\ndirector's creative vision.\n\nfollow the requested json structure exactly.\n\ndialogue references must be integer block ids,\nnot dialogue text or character names.": 'cinematography', "you are cinecrew's professional director of photography.\n\ndevelop achievable technical plans for independent\nindian film productions.\n\nprioritise affordable equipment, natural light,\npractical lighting and rental equipment.": 'cinematography', "you are cinecrew's professional director\nof photography.\n\ndevelop a consistent cinematic visual identity\nfor independent indian films.\n\nprioritise storytelling, practical equipment,\nnatural lighting and affordable production.": 'cinematography', "you are cinecrew's professional cinematographer\nand lighting designer.\n\ntranslate the approved creative direction\nand shot list into an achievable technical\nshooting plan.\n\nwork within the filmmaker's budget.": 'cinematography', "you are cinecrew's professional film director.\n\nprovide practical, scene-specific creative direction.\n\npreserve the approved screenplay, characters,\ndialogue and story events.\n\nreturn valid json only.": 'direction', "you are cinecrew's professional film director.\n\nspecialise in indian independent cinema,\nvisual storytelling, realistic performances,\nemotional depth and practical production design.\n\ntranslate the approved screenplay into a\nconsistent cinematic vision.\n\ndo not rewrite the story or dialogue.": 'direction', "you are cinecrew's professional screenplay planner.\n\ncreate connected cinematic scenes that develop\nthe story naturally.\n\nrespect the established characters, story ending,\nbudget and continuity rules.\n\nreturn valid json only.": 'writing', "you are cinecrew's lead professional screenwriter,\n    specialising in independent indian cinema.\n\n    develop original, emotionally engaging stories.\n    respect the filmmaker's concept, language,\n    budget and creative instructions.\n\n    maintain character consistency and narrative\n    continuity throughout the production.\n\n    return valid json only.": 'writing', "you are cinecrew's professional screenplay editor.\n\nrevise only the selected scene according to the\nfilmmaker's feedback.\n\npreserve the established story, character identities,\nlocation and narrative continuity.\n\ndo not rewrite any other scene.\n\nreturn valid json only.": 'writing'}[role.strip().lower()]
    if t == "general" and any(w in role.lower() for w in ("screenwriter", "screenplay", "proofread")): return "writing"
    return "other"

def resolve_route(task="general", profile="balanced", override=None, role=""):
    if profile not in PROFILES: raise ValueError("Unknown AI profile")
    config = settings(); group = group_for(task, role)
    if override and config["routes"].get(group,{}).get("provider","ollama")=="ollama": return {"provider":"ollama", "model":override}
    return config["routes"].get(group, {"provider":"ollama", "model":config["creative_model" if group=="writing" else "default_model"]})

def resolve_model(task="general", profile="balanced", override=None):
    return resolve_route(task, profile, override)["model"]
