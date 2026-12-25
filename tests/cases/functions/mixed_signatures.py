class A:
    def __init__(self, n: int = 1) -> None:
        self.n = n
class B:
    pass
for k in (A, B):
    print(k.__name__, type(k()).__name__, k is A, k is B)
def one(n=1): return n
def two(): return 2
for f in (one, two):
    print(f.__name__, f(), f is one)


def add(n, m=1):
    return n + m


def neg(n):
    return -n


steps = [neg]
steps.append(add)
steps.insert(0, neg)
print(steps.index(add), steps.count(neg), add in steps, one in steps, [s(5) for s in steps])
steps.remove(add)
print(len(steps), {add: "add", neg: "neg"}[steps[0]])


def star(*args, k=2, **more):
    return len(args) + k + len(more)


stars = [star, star]
print(stars[0] is star, stars[0] is stars[1], star in stars, stars.index(star), {star, star, stars[0]} == {star})
