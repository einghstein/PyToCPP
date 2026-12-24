from typing import NamedTuple, Any
class P(NamedTuple):
    x: int
    y: Any = None
def look(v):
    match v:
        case []: return "empty"
        case [a]: return f"one {a}"
        case [a, None]: return f"{a} and nothing"
        case (a, b): return f"two {a} {b}"
        case [a, *rest]: return f"{a} then {rest} {type(rest).__name__}"
        case tuple(t): return f"tuple {t}"
    return "none"
data: list[Any] = [P(1), P(1, 2), (3, 4), [5], [], (1, 2, 3), 7, P(P(1), P(2, 3))]
for d in data: print(look(d))
def flat(v):
    if isinstance(v, (list, tuple)):
        for i in v: yield from flat(i)
    else: yield v
print(list(flat(data)))
def copy(v):
    if isinstance(v, tuple): return tuple(copy(i) for i in v)
    if isinstance(v, list): return [copy(i) for i in v]
    return v
print(copy(data), type(copy(data[0])).__name__)
v = data[1]
a, b = v; print(a, b, *v, [*v, 9], (0, *v), list(zip(v, "ab")), dict([v]), tuple(v) == v, sorted([P(2, 1), (1, 5)]), max(v), v[::-1], len(v), {v, (1, 2)}, isinstance(v, list))
print("%s-%s" % v, "{0.x} {1}".format(v, v), f"{v}", str(v), v.x, getattr(v, "y"), v._asdict(), v._replace(x=5))
