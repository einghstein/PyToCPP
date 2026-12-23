# Generators that are left early: with and without something to clean up.
log = []


class Noisy:
    def __init__(self, name):
        self.name = name

    def __enter__(self):
        log.append("enter " + self.name)
        return self

    def __exit__(self, kind, value, tb):
        log.append(f"exit {self.name} {kind.__name__ if kind else None}")


def plain(n):
    for i in range(n):
        yield i


def careful(n):
    yield -1
    try:
        for i in range(n):
            yield i
    finally:
        log.append("finally")


def catching():
    try:
        yield 1
        yield 2
    except GeneratorExit:
        log.append("caught")
        raise
    yield 3


def swallowing():
    try:
        yield 1
    except BaseException as e:
        log.append(type(e).__name__)
    yield 2


def managed():
    with Noisy("a"), Noisy("b"):
        yield "in"
    yield "out"


def outer(inner):
    log.append("start")
    yield from inner
    yield "after"


def guarded_outer(inner):
    try:
        yield from inner
    finally:
        log.append("outer done")


def nested(n):
    for x in plain(n):
        for y in managed():
            yield x, y


def in_handler():
    try:
        try:
            raise ValueError("x")
        except ValueError:
            yield "handler"
    finally:
        log.append("handler closed")


def loop_after_try():
    try:
        yield "first"
    finally:
        log.append("first done")
    while True:
        yield "free"


def first(gen):
    for x in gen:
        return x


def show(label, value):
    print(label, value, log)
    log.clear()


got = first(plain(5))
show("plain", got)
got = first(careful(3))
show("careful, before try", got)
for x in careful(3):
    if x == 1:
        break
show("careful, in try", x)
got = first(catching())
show("catching", got)
got = first(managed())
show("managed", got)
got = first(outer(plain(3)))
show("outer plain", got)
got = [x for x, _ in zip(outer(careful(3)), range(3))]
show("outer careful", got)
got = first(guarded_outer(plain(3)))
show("guarded outer", got)
got = [x for x, _ in zip(guarded_outer(careful(3)), range(2))]
show("guarded outer careful", got)
got = [x for x, _ in zip(nested(3), range(2))]
show("nested", got)
got = first(in_handler())
show("handler", got)
g = loop_after_try()
print(next(g), next(g), next(g))
g.close()
show("loop after try", next(g, "ended"))
g = plain(4)
next(g)
g.close()
g.close()
show("closed twice", list(g))
g = plain(4)
g.close()
show("never started", list(g))
g = swallowing()
next(g)
try:
    g.close()
except RuntimeError as e:
    show("ignored", e)
g = plain(9)
next(g)
try:
    g.throw(KeyError("k"))
except KeyError as e:
    show("throw", repr(e))
show("after throw", next(g, None))


def echo():
    got = None
    while got != "stop":
        got = yield got
    yield "last"


e = echo()
print(next(e), e.send("a"), e.send("b"), e.send("stop"))
e.close()
total = 0
for i in range(2000):
    for x in plain(10):
        if x > i % 7:
            break
        total += x
show("many", total)
