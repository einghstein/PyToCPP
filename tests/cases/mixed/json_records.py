import json, sys
from collections import Counter
from enum import Enum

class ValidationError(Exception):
    def __init__(self, field, msg="invalid"):
        self.field = field
        super().__init__(field, msg)

class Status(Enum):
    OPEN = "open"
    DONE = "done"
    def next(self):
        order = list(Status)
        return order[(order.index(self) + 1) % len(order)]

RAW = '''[{"id": 1, "who": "ann", "pts": 5, "status": "open", "tags": ["a","b"]},
 {"id": 2, "who": "bo", "pts": null, "status": "done", "tags": []},
 {"id": 3, "who": "ann", "pts": 8, "status": "done", "tags": ["a"], "extra": {"x": 1.5}},
 {"id": "4", "who": "cy", "pts": 2, "status": "lost"}]'''

rows = json.loads(RAW)
def validate(r):
    if not isinstance(r["id"], int): raise ValidationError("id")
    r["pts"] = r["pts"] or 0
    r["status"] = Status(r["status"])
    return r

good, bad = [], []
for r in rows:
    try: good.append(validate(r))
    except ValidationError as e: bad.append((e.field, e.args, str(e)))
    except ValueError as e: bad.append(str(e))
print(len(good), bad)
tot = Counter()
for r in good:
    tot[r["who"]] += r["pts"]
print(tot.most_common())
tags = Counter(t for r in good for t in r.get("tags", []))
print(tags, dict(tags))
print([r["status"].next().value for r in good])
print(sorted(good, key=lambda r: (r["status"].value, -r["pts"]))[0]["id"])
print(good[2].get("extra", {}).get("x"), "extra" in good[0], good[0].keys() == {"id","who","pts","status","tags"})
for r in good:
    r["status"] = r["status"].value
print(json.dumps(good, separators=(",", ":")))
print(json.dumps({"é": "ü", 1: (2,3), True: None}), json.dumps("é", ensure_ascii=False), json.dumps([], indent=2), json.dumps({}, indent=2))
try: json.loads("{bad")
except json.JSONDecodeError as e: print("bad json", type(e).__name__)
try: json.dumps({1,2})
except TypeError as e: print(e)
x = json.loads("12345678901234567"); print(x, type(x).__name__, x + 1)
y = json.loads("[1.0, 1e3, -0.5]"); print(y, sum(y))
print(f"{good[0]['who']!r} has {good[0]['pts']:>3} pts; {len(good[0]['tags'])=}")
