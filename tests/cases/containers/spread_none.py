"""{**x} with None and other things that are no mappings."""
from collections import Counter, OrderedDict, defaultdict
from typing import Any, Mapping, Optional


def merged(a: Mapping[str, Any], extra: Optional[Mapping[str, Any]] = None) -> dict[str, Any]:
    return {**a} if extra is None else {**a, **extra}


def forced(x):
    try:
        return {"z": 0, **x}
    except TypeError as e:
        return str(e)


print(merged({"a": 1}))
print(forced({"b": 2}), forced(None), forced([("a", 1)]), forced(5), forced("ab"))
print(forced(Counter("aab")), forced(defaultdict(int, {"q": 1})), forced(OrderedDict(a=1)))
nothing = None
try:
    print({**nothing})
except TypeError as e:
    print("TypeError:", e)
