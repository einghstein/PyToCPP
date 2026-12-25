"""types.SimpleNamespace."""
import copy
from types import SimpleNamespace
import types

p = SimpleNamespace(x=1, y=2.5, name="a'b")
print(p, p.x + 1, p.y * 2, p.name.upper())
p.x += 5
p.tags = ["a", "b"]
p.tags.append("c")
print(p, len(p.tags))
print(p == SimpleNamespace(x=6, y=2.5, name="a'b", tags=["a", "b", "c"]), p != types.SimpleNamespace())
for name in ("x", "z"):
    print(name, hasattr(p, name), getattr(p, name, "none"))
setattr(p, "z", None)
print(vars(p), p.__dict__["z"])
for key, value in vars(p).items():
    print(key, "->", value)
try:
    print(p.missing)
except AttributeError as e:
    print("AttributeError:", e)
try:
    {p: 1}
except TypeError as e:
    print("TypeError:", e)
q = copy.copy(p)
r = copy.deepcopy(p)
p.tags.append("d")
p.x = 0
print(q, r)
p.me = p
print(p)
p.act = lambda n: n * 2
print(p.act(21), type(p).__name__, isinstance(p, SimpleNamespace))

def area(shape: SimpleNamespace) -> float:
    return shape.w * shape.h

print(area(SimpleNamespace(w=2, h=3.5)))
config = SimpleNamespace(**{"debug": True, "level": 3})
if config.debug and config.level > 2:
    print("deep", config)
points = [SimpleNamespace(x=i, y=i * i) for i in range(4)]
print(sum(q.y for q in points), max(points, key=lambda q: q.y), sorted(points, key=lambda q: -q.x)[0].x)
nested = SimpleNamespace(inner=SimpleNamespace(value=[1, 2]))
nested.inner.value[0] = 9
nested.inner.other = nested.inner.value[0] + 1
print(nested, bool(SimpleNamespace()))
