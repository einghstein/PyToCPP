import collections
from collections import ChainMap, deque, UserDict, UserList
from typing import NotRequired, TypedDict
c = ChainMap({"a": 1}, {"a": 2, "b": 3}); print(c["a"], c["b"], sorted(c), len(c), "b" in c, c.get("z", 0)); d = c.new_child({"q": 9}); print(d["q"], d.maps, dict(d)); d["b"] = 8; print(c["b"], d["b"], d, d.parents == c)
try: c["zz"]
except KeyError as e: print("KeyError", e)
class Movie(TypedDict):
    name: str
    year: int
class Rated(Movie, total=False):
    stars: float
    note: NotRequired[str]
def best(ms: list[Rated]) -> Rated: return max(ms, key=lambda m: m.get("stars", 0))
ms: list[Rated] = [{"name": "A", "year": 1999, "stars": 4.5}, Rated(name="B", year=2001)]
print(best(ms), ms[1], ms[0]["year"] + 1, sorted(m["name"] for m in ms))
class Lower(UserDict):
    def __setitem__(self, k, v): super().__setitem__(k.lower(), v)
    def __getitem__(self, k): return super().__getitem__(k.lower())
l = Lower({"Ab": 1}, CD=2); l["EF"] = 3; print(l, l["ab"], len(l), list(l), l.get("zz", 7))
class Stack(UserList):
    def top(self): return self[-1]
s = Stack([1, 2]); s.append(5); print(s, s.top(), len(s), [x * 2 for x in s], s == [1, 2, 5], 2 in s)
print(deque([1]), collections.ChainMap({1: 2})[1])
