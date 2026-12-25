"""The cause of an exception that was never raised has no traceback."""
class Problem(Exception):
    pass


def f():
    raise Problem("top") from ValueError("never raised")


try:
    f()
except Problem as e:
    print(e, repr(e.__cause__))
    raise
