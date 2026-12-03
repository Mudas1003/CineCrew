import json

def compact_json(value, **kwargs):
    """Serialize without presentation whitespace; preserve every value."""
    kwargs.pop("indent", None)
    kwargs.setdefault("ensure_ascii", False)
    kwargs.setdefault("separators", (",", ":"))
    return json.dumps(value, **kwargs)
