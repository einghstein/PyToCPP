import sys
class Upper:
    def __init__(self, inner): self.inner, self.calls = inner, []
    def write(self, text):
        self.calls.append(text)
        self.inner.write(text.upper())
    def flush(self): self.calls.append("<flush>")
u = Upper(sys.stdout)
print("hello", 1, None, file=u)
print("a", "b", sep="", end="", file=u, flush=True)
print(file=u)
print("x", sep="-", file=u); print("x", "y", "z", sep="-", end="!\n", file=u)
print(u.calls)
class Log:
    def __init__(self): self.text = ""
    def write(self, s: str) -> int:
        self.text += s
        return len(s)
def report(n, out=None):
    for i in range(n): print("line", i, file=out)
log = Log(); report(2, log); report(1); print(repr(log.text))
class NoWrite: pass
try: print("x", file=NoWrite())
except AttributeError as e: print("AttributeError", e)
class Base:
    def write(self, s): self.put(s.strip())
    def put(self, s): raise NotImplementedError
class Collect(Base):
    def __init__(self): self.items = []
    def put(self, s):
        if s: self.items.append(s)
c = Collect(); print("p", "q", file=c); print(c.items)
