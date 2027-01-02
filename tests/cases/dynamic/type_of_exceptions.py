class Oops(Exception): pass
class Worse(Oops):
    class Inner(ValueError): pass
for make in (Oops, Worse, Worse.Inner):
    try: raise make("m")
    except Exception as e: print(type(e), repr(e), type(e).__name__, type(e).__module__, type(e).__qualname__)
try: [][0]
except Exception as e: print(type(e), type(e).__module__)
print(Oops, type(Oops("x")) == Oops)
