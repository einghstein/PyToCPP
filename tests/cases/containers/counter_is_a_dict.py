import json
from collections import Counter, OrderedDict, defaultdict
xs = [Counter("ab"), defaultdict(list), OrderedDict(), {}, 5, "s"]
print([isinstance(x, dict) for x in xs])
print([isinstance(x, (dict, str)) for x in xs])
def size(x):
    if isinstance(x, dict): return sum(1 for k in x), sorted(x.items()), x.get("a"), len(x)
    return -1
print([size(x) for x in xs])
def bump(x):
    if isinstance(x, dict): x["n"] = 1; return x
print([bump(x) for x in xs])
def walk(x):
    if isinstance(x, dict): return {k: walk(v) for k, v in x.items()}
    if isinstance(x, list): return [walk(v) for v in x]
    return x
print(walk({"a": Counter("aab"), "b": [1, {"c": 2}]}), json.dumps({"a": Counter("aab")}))
def m(x):
    match x:
        case {"a": n}: return n
        case dict(): return "dict"
        case _: return "?"
print([m(x) for x in xs])
from dataclasses import asdict, dataclass
from typing import Any
@dataclass
class Box:
    what: Any
    more: Any = None
for x in xs: print(asdict(Box(x, [x])), json.dumps(Box(x).what, sort_keys=True))
other = {}; other.update(xs[0]); print(other, {**xs[0], "z": 0}, dict(xs[0]) == xs[0], xs[0] == {"a": 1, "b": 1, "n": 1}, sorted(xs[0] | {"q": 1}) if False else len(xs[0]))
kinds = {"int": int, "str": str, "list": list, "dict": dict, "set": set, "float": float, "bool": bool, "tuple": tuple}
print([k() for k in kinds.values()], [kinds[n]("12") for n in ("int", "str", "list", "set", "float", "bool", "tuple") if n != "set"])
def fresh(kind): return kind()
print(fresh(list), fresh(dict), fresh(int), [t.__name__ for t in kinds.values()])
try: kinds["int"]("1", 2, 3)
except TypeError as e: print("TypeError")
