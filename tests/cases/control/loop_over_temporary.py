"""Loops over a part of an object that nothing else holds."""


class Loop:
    def __init__(self, start):
        self.start = start
        self.exits = [start + 1, start + 2, start + 3]
        self.names = {"a": start, "b": -start}

    @property
    def inner(self):
        return Loop(self.start * 10)

    def grid(self):
        return [[self.start, 1, 2], [3, 4, 5]]


loops = [Loop(1), Loop(100), Loop(2000)]


def total():
    out = []
    for leave in loops.pop().exits:
        fresh = [leave] * 3                # takes the memory of what is gone
        out.append(sum(fresh))
    return out


print(total(), len(loops))
one = Loop(7)
for x in one.inner.exits:
    other = Loop(x)
    print(x, other.exits)
for x in one.grid()[1]:
    print(x, [x] * 3)
for x in one.grid()[1:][0]:
    print(x, [x, x])
for x in (Loop(5).exits if loops else one.exits):
    print(x, [x] * 3)
for k in Loop(8).names:
    print(k, {k: 1})
for k, v in Loop(9).names.items():
    print(k, v, {k: v})
print([x + len([x] * 3) for x in Loop(20).inner.exits], {x: [x] for x in one.inner.grid()[0]})
print(sum(x for x in Loop(30).exits), [y for x in loops for y in x.inner.exits])
