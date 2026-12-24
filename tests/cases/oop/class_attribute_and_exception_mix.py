class Cfg:
    level = 1
    def bump(self): self.level += 1
a, b = Cfg(), Cfg(); a.bump(); Cfg.level = 10; print(a.level, b.level, Cfg.level)
class NotFound(KeyError, AttributeError): pass
try: raise NotFound("x")
except AttributeError as e: print(repr(e), isinstance(e, KeyError))
class Tee:
    def __init__(self): self.t = []
    def write(self, s): self.t.append(s)
t = Tee(); print("a", 1, file=t); print(t.t)
