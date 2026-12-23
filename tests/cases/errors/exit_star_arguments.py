"""`def __exit__(self, *exc)` and its relatives get all three arguments."""


class Star:
    def __init__(self, swallow: bool = False):
        self.swallow = swallow

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        print("star", len(exc), exc[0] is None, repr(exc[1]))
        return self.swallow


class Rest:
    def __enter__(self):
        return self

    def __exit__(self, kind, *rest):
        print("rest", kind is None, len(rest), rest[0])


class Unused:
    def __enter__(self) -> int:
        return 7

    def __exit__(self, *_: object) -> None:
        print("unused")


class Full:
    def __enter__(self):
        return self

    def __exit__(self, kind, value, tb, *more, note="n"):
        print("full", kind is None, value, len(more), note)
        return True


class Child(Star):
    def __exit__(self, *exc):
        print("child")
        return super().__exit__(*exc)


with Star():
    pass
with Star(True):
    raise ValueError("swallowed")
try:
    with Star() as s:
        raise KeyError("k")
except KeyError as e:
    print("caught", e, s.swallow)
with Rest(), Unused() as n:
    print(n)
with Full():
    raise RuntimeError("full")
with Child(True):
    raise ValueError("in child")
for manager in [Star(True), Rest(), Full(), Child()]:      # known at run time only
    try:
        with manager as m:
            if not isinstance(m, Child):
                raise OSError(type(m).__name__)
    except OSError as e:
        print("escaped", e)
Star().__exit__(None, None, None)
