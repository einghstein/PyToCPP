"""`return x` of a generator inside `except`, also with `finally` and loops around it."""
def a(xs):
    for x in xs:
        try:
            yield 10 // x
        except ZeroDivisionError:
            return "zero"
        except TypeError:
            return
    return "all"


def b(xs):
    got = yield from a(xs)
    print("got", got)
    try:
        yield 1
        raise KeyError("x")
    except KeyError as e:
        if xs:
            for _ in range(3):
                return f"key {e}"
    finally:
        print("finally")


def c():
    try:
        try:
            yield 1
            raise ValueError("v")
        except ValueError:
            return 5
        finally:
            print("inner")
    finally:
        print("outer")


def run(g):
    out = []
    while True:
        try:
            out.append(next(g))
        except StopIteration as stop:
            return out, stop.value


print(run(a([1, 2, 0, 3])), run(a([1, "a"])), run(a([5])))
print(run(b([1, 0])), run(b([])), run(c()))
