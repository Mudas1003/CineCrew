from collections import deque
records = deque(maxlen=100)
def record(**data):
    records.append(data)
def snapshot():
    return list(reversed(records))
