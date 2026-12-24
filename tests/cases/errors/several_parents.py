class AppError(Exception):
    pass
class Missing(AppError, KeyError):
    pass
class Bad(ValueError, KeyError):
    pass
class Slow(AppError, TimeoutError):
    code = 7
class Both(ValueError, OSError):
    pass
class Sys(AppError, LookupError):
    def __init__(self, name, n):
        super().__init__(f"{name}:{n}")
        self.name = name
        self.n = n
    def __str__(self):
        return "Sys<" + super().__str__() + ">"
class Info:
    level = 3
    def describe(self):
        return f"{type(self).__name__} level {self.level}"
class Mixed(Info, RuntimeError):
    level = 5
class Mixed2(ArithmeticError, Info):
    def __repr__(self):
        return "Mixed2!"
def kinds(e):
    return [k.__name__ for k in (AppError, KeyError, LookupError, ValueError, OSError, TimeoutError, RuntimeError, ArithmeticError, Exception, Info)
            if isinstance(e, k)]
def attempt(k):
    if k == 0: raise Missing("key")
    if k == 1: raise Bad("bad", 1)
    if k == 2: raise Slow(2, "slow", "file.txt")
    if k == 3: raise Slow("only text")
    if k == 4: raise Both(5, "five")
    if k == 5: raise Sys("disk", 9)
    if k == 6: raise Mixed("mixed")
    if k == 7: raise Mixed2()
    if k == 8: {}["x"]
for k in range(9):
    try:
        attempt(k)
    except KeyError as e:
        print("KeyError", e, repr(e), e.args, kinds(e))
    except LookupError as e:
        print("LookupError", e, repr(e), e.args, kinds(e))
        if isinstance(e, Sys): print(e.name, e.n)
    except TimeoutError as e:
        print("Timeout", e, repr(e), e.errno, e.filename, kinds(e))
    except OSError as e:
        print("OS", e, repr(e), e.errno, kinds(e))
    except Exception as e:
        print("Info", repr(e), kinds(e), isinstance(e, Mixed) and e.describe(), isinstance(e, Info) and e.level)
for err in (Missing, Bad):
    try:
        try:
            raise err("inner")
        except AppError as e:
            print("app")
            raise RuntimeError("outer") from e
        except ValueError:
            print("value")
            raise
    except Exception as e:
        print(type(e).__name__, e, "|", e.__cause__)
raise Missing("final")
