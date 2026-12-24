# Cooperative and copied exceptions, pickled through functions and containers.
import copy
class Tagged:
    tag = "t"
    def tagged(self): return f"[{self.tag}] {self}"
class Base(Exception):
    def __init__(self, msg, code=1):
        super().__init__(msg)
        self.code = code
class NotFound(Tagged, Base, LookupError):
    tag = "nf"
class Denied(Base, PermissionError, Tagged):
    def __init__(self, who):
        Base.__init__(self, f"denied {who}", 13)
        self.who = who
class Decode(Tagged, ValueError): pass
errors = []
for make in (lambda: NotFound("a", 4), lambda: Denied("bob"), lambda: Decode("x", "y"), lambda: NotFound("b")):
    try:
        raise make()
    except Base as e:
        errors.append(e)
        print("base", e, e.code, e.args)
    except ValueError as e:
        errors.append(e)
        print("value", e)
for e in errors:
    print(type(e).__name__, isinstance(e, Tagged), isinstance(e, LookupError), isinstance(e, OSError), isinstance(e, Base))
nf = NotFound("q", 8)
print(nf.tagged(), copy.copy(nf).code, copy.copy(nf).args, repr(nf))
def lookup(d, k):
    try:
        return d[k]
    except KeyError:
        raise NotFound(k) from None
try:
    lookup({}, "zz")
except LookupError as e:
    print("lookup", e, e.__cause__, e.__suppress_context__)
try:
    raise Denied("eve")
except OSError as e:
    print("os", e, e.errno)
