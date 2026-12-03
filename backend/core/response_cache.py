"""Bounded, process-local, opt-in response cache."""
import hashlib
import json
from collections import OrderedDict
from time import monotonic

class ResponseCache:
    def __init__(self, limit=64, ttl=1800):
        self.limit, self.ttl = limit, ttl
        self.entries = OrderedDict()

    def key(self, **settings):
        return hashlib.sha256(json.dumps(settings, sort_keys=True, ensure_ascii=False).encode()).hexdigest()

    def get(self, key):
        entry = self.entries.get(key)
        if entry is None:
            return None
        timestamp, value = entry
        if monotonic() - timestamp >= self.ttl:
            self.entries.pop(key, None)
            return None
        self.entries.move_to_end(key)
        return value

    def put(self, key, value):
        self.entries[key] = (monotonic(), value)
        self.entries.move_to_end(key)
        while len(self.entries) > self.limit:
            self.entries.popitem(last=False)

response_cache = ResponseCache()
