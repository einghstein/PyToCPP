import heapq
from collections import deque
class Stop(BaseException): pass
class Fut:
    def __init__(self): self.res = None; self.done = False; self.cbs = []
    def __iter__(self):
        if not self.done:
            yield self
        return self.res
def sub(f):
    try:
        x = yield from f
        return x + 1
    except Stop as e:
        print("stopped", e)
        return -1
    finally:
        print("fin")
def plain(): return 5
def outer(f):
    a = yield from sub(f)
    if (yield from sub(f)) > 3: print("big")
    print("a", a)
    return [a, a]
class M:
    def __exit2__(self, k, v, t): print("exit", k is None, v, k); return k is not None
def guard(m, f):
    ok = True
    try:
        try:
            yield from f
            raise ValueError("x")
        except BaseException as e:
            ok = False
            if not m.__exit2__(type(e), e, None): raise
    finally:
        if ok: m.__exit2__(None, None, None)
f = Fut(); g = outer(f)
got = g.send(None); print(got is f)
f.done = True; f.res = 41
try: g.send(None)
except StopIteration as e: print(e.value)
g = outer(Fut()); next(g); 
try: g.throw(Stop("now"))
except StopIteration as e: print("end", e.value)
for x in guard(M(), f): pass
