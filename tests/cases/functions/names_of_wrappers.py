import functools
def log(f):
    @functools.wraps(f)
    def w(*a, **k): print("call", f.__name__, w.__name__, w.__qualname__); return f(*a, **k)
    return w
class A:
    @log
    def __go(self): return "private A"
    @log
    def go(self): return "public " + self.__go()
class B(A):
    @log
    def __go(self): return "private B"
    def both(self): return self.go(), self.__go()
print(B().both(), A().go())
def deco(f):
    @functools.wraps(f)
    def inner(x):
        n = inner.__name__
        return f"{n}({x})"
    print(inner.__name__, inner.__qualname__)
    return inner
@deco
def target(x): return x
print(target(3), target.__name__)
def outer(f):
    @functools.wraps(f)
    def a(): return f()
    @functools.wraps(a)
    def b(): return a.__name__, b.__name__, a()
    return b
@outer
def zed(): return "z"
print(zed(), zed.__name__)
