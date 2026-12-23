class Polynomial:
    def __init__(self, *coeffs):
        self.coeffs = list(coeffs)

    def __call__(self, x):
        result = 0
        for c in reversed(self.coeffs):
            result = result * x + c
        return result

    def __getitem__(self, i):
        if isinstance(i, slice):
            return Polynomial(*self.coeffs[i])
        return self.coeffs[i] if i < len(self.coeffs) else 0

    def __iter__(self):
        return iter(self.coeffs)

    def __setitem__(self, i, value):
        while len(self.coeffs) <= i:
            self.coeffs.append(0)
        self.coeffs[i] = value

    def __len__(self):
        return len(self.coeffs)

    def __str__(self):
        terms = [f"{c}x^{i}" for i, c in enumerate(self.coeffs) if c]
        return " + ".join(terms) or "0"


class Grid:
    def __init__(self, w, h):
        self.w = w
        self.cells = [0] * (w * h)

    def __getitem__(self, key):
        r, c = key
        return self.cells[r * self.w + c]

    def __setitem__(self, key, v):
        r, c = key
        self.cells[r * self.w + c] = v


p = Polynomial(1, 0, 2)
print(p, p(0), p(3), list(map(p, range(4))))
print(p[0], p[2], p[10], len(p))
p[4] = 5
print(p, p(2), len(p))
print(p[1:3], p[::2])
g = Grid(3, 3)
g[1, 2] = 7
g[0, 0] += 4
print(g[1, 2], g[0, 0], g.cells)
print([x for x in Polynomial(4, 5, 6)])
