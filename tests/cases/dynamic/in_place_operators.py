class V:
    def __init__(self, x):
        self.x = x

    def __itruediv__(self, k):
        self.x = self.x / k
        return self

    def __ifloordiv__(self, k):
        self.x = self.x // k
        return self

    def __ipow__(self, k):
        self.x = self.x ** k
        return self

    def __ilshift__(self, k):
        self.x = ("shift", self.x, k)
        return self

    def __irshift__(self, k):
        self.x = ("right", self.x, k)
        return self

    def __imatmul__(self, k):
        self.x = ("mat", self.x, k)
        return self


class W:
    def __init__(self, x):
        self.x = x

    def __truediv__(self, k):
        return W(self.x / k)

    def __repr__(self):
        return f"W({self.x})"


def div(a, k):
    b = a
    a /= k
    return b is a, a


def floor(a, k):
    b = a
    a //= k
    return b is a, a


def power(a, k):
    b = a
    a **= k
    return b is a, a


def shifts(a, k):
    b = a
    a <<= k
    a >>= k
    return b is a, a


def mat(a, k):
    b = a
    a @= k
    return b is a


same, r = div(V(3), 2)
print(same, r.x)
print(div(W(3), 2), div(7, 2), div(7.5, 2.5))
same, r = floor(V(7), 2)
print(same, r.x, floor(9, 2), floor(9.5, 2)[1])
same, r = power(V(3), 2)
print(same, r.x, power(3, 4)[1], power(2.0, 3)[1])
same, r = shifts(V(3), 2)
print(same, r.x, shifts(5, 3)[1])
print(mat(V(3), 2))
things = [V(5), 8, 2.5]
keep = things[0]
for i in range(3):
    things[i] /= 2
print(things[1:], keep.x, keep is things[0])


class Box:
    def __init__(self, v):
        self.v = v


def halve(box):
    old = box.v
    box.v /= 2
    box.v //= 1
    return old is box.v


print(halve(Box(V(4))), halve(Box("a" and 7.0)))
for f, a, b in ((div, "a", 1), (floor, [1], 2), (power, "x", 2), (shifts, 1.5, 1), (mat, 3, 4), (div, 1, 0)):
    try:
        f(a, b)
    except (TypeError, ZeroDivisionError) as e:
        print(type(e).__name__, e)
