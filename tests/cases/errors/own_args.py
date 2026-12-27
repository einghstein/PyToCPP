"""Exceptions that set self.args themselves, and args set from outside."""


class Missing(Exception):
    def __init__(self, section: str, line: int = 0) -> None:
        super().__init__(f"{section} is missing")
        self.args = (section, line)


class Short(ValueError):
    def __init__(self, what: str) -> None:
        ValueError.__init__(self, what)
        self.args = (what,)


try:
    raise Missing("intro", 3)
except Missing as e:
    print(e, repr(e), e.args, len(e.args))
    e.args = ("other",)
    print(e, e.args)
    e.args += (4, None)
    print(repr(e))
try:
    raise Short("x")
except ValueError as e:
    print(repr(e))
    e.args = ()
    print(repr(e), [str(e)])
error = KeyError("k")
error.args = (1, "two")
print(repr(error), error.args)
