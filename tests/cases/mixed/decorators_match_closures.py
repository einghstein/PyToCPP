import functools

def trace(prefix):
    def deco(fn):
        @functools.wraps(fn)
        def inner(*args, **kwargs):
            r = fn(*args, **kwargs)
            print(prefix, fn.__name__, args, kwargs, "->", r)
            return r
        return inner
    return deco

@trace(">>")
def power(base, exp=2):
    return base ** exp

power(3)
power(2, exp=5)
power(2.5, 2)

def fib():
    a, b = 0, 1
    while True:
        yield a
        a, b = b, a + b

def take(n, it):
    for i, x in enumerate(it):
        if i >= n:
            return
        yield x

print(list(take(10, fib())), sum(x for x in take(20, fib()) if x % 2 == 0))
acts = [lambda x, k=k: x * k for k in range(4)]
print([f(10) for f in acts], [f(1) for f in [lambda: 0, lambda: 1][:0]] or "none")

def counter():
    n = 0
    def bump(by=1):
        nonlocal n
        n += by
        return n
    return bump, lambda: n
bump, get = counter()
bump(); bump(5)
print(get())

def parse(tok):
    try:
        return int(tok)
    except ValueError:
        try:
            return float(tok)
        except ValueError:
            return None if tok == "nil" else tok
    finally:
        print("p", tok, end=";")
vals = [parse(t) for t in "1 2.5 nil abc -7".split()]
print()
for v in vals:
    match v:
        case int() if v < 0: print("neg", v)
        case int(): print("int", v + 1)
        case float(): print("float", v * 2)
        case None: print("none")
        case str() as s: print("str", s.upper())
first, *mid, last = vals
print(first, mid, last, len(vals), vals)
total = 0
for v in vals:
    if isinstance(v, (int, float)):
        total += v
print(total, f"{total:+08.3f}", f"{total!r:>8}")
class Stack:
    def __init__(self): self.items = []
    def push(self, x): self.items.append(x); return self
    def __len__(self): return len(self.items)
    def __iter__(self): return iter(reversed(self.items))
    def __bool__(self): return True
s = Stack().push(1).push("two").push(3.0)
print(len(s), list(s), bool(Stack()))
print("%s has %d items (%.1f%%)" % ("s", len(s), 99.55), "a,b,,c".split(","), "x".join("abc"))
