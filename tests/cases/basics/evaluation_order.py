log = []


def f(name, value):
    log.append(name)
    return value


def flush(label):
    print(label, log)
    log.clear()


r = f("a", 1) + f("b", 2) * f("c", 3)
flush("arith")
print(max(f("x", 1), f("y", 5), f("z", 3)))
flush("args")
d = {f("k1", "p"): f("v1", 1), f("k2", "q"): f("v2", 2)}
flush("dict")
xs = [0, 0, 0]
xs[f("index", 1)] = f("rhs", 7)
flush("assign")
xs[f("i", 2)] += f("inc", 5)
flush("aug")
print(xs, d, r)
print(f("l", 0) or f("m", "") or f("n", "last"))
flush("or")
print(f("l", 1) and f("m", 0) and f("n", "never"))
flush("and")
print(f("lo", 1) < f("mid", 5) < f("hi", 3))
flush("chain")
print(f("lo", 9) < f("mid", 5) < f("hi", 3))
flush("chain short")
print(f("then", 1) if f("cond", True) else f("else", 2))
flush("ifexp")
t = (f("t1", 1), [f("t2", 2), f("t3", 3)], f("t4", 4))
flush("tuple")


class Counter:
    def __init__(self):
        self.n = 0

    def next(self):
        self.n += 1
        return self.n


c = Counter()
print(c.next() - c.next() * c.next())
print([c.next(), c.next(), c.next()], (c.next(), c.next()))
print(f"{c.next()} {c.next()} {c.next()}")
print(str(c.next()) + "-" + str(c.next()), c.next() < c.next())
stack = [1, 2, 3, 4]
print(stack.pop() - stack.pop(), stack.pop() * 10 + stack.pop())
