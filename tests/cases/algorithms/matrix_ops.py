Matrix = list[list[float]]


def identity(n: int) -> Matrix:
    return [[1.0 if i == j else 0.0 for j in range(n)] for i in range(n)]


def multiply(a: Matrix, b: Matrix) -> Matrix:
    return [[sum(x * y for x, y in zip(row, col)) for col in zip(*b)] for row in a]


def transpose(a: Matrix) -> Matrix:
    return [list(col) for col in zip(*a)]


def determinant(a: Matrix) -> float:
    m = [row[:] for row in a]
    n, det = len(m), 1.0
    for c in range(n):
        pivot = max(range(c, n), key=lambda r: abs(m[r][c]))
        if abs(m[pivot][c]) < 1e-12:
            return 0.0
        if pivot != c:
            m[c], m[pivot] = m[pivot], m[c]
            det = -det
        det *= m[c][c]
        for r in range(c + 1, n):
            factor = m[r][c] / m[c][c]
            for k in range(c, n):
                m[r][k] -= factor * m[c][k]
    return det


def solve(a: Matrix, b: list[float]) -> list[float]:
    n = len(a)
    m = [row + [v] for row, v in zip(a, b)]
    for c in range(n):
        for r in range(n):
            if r != c:
                f = m[r][c] / m[c][c]
                m[r] = [x - f * y for x, y in zip(m[r], m[c])]
    return [m[i][n] / m[i][i] for i in range(n)]


a: Matrix = [[4.0, 1.0, 2.0], [1.0, 3.0, 0.0], [2.0, 0.0, 5.0]]
print(multiply(a, identity(3)) == a)
print(transpose([[1.0, 2.0, 3.0], [4.0, 5.0, 6.0]]))
sq = multiply(a, a)
for row in sq:
    print(row)
print(round(determinant(a), 9), determinant([[1.0, 2.0], [2.0, 4.0]]))
x = solve(a, [1.0, 2.0, 3.0])
print([round(v, 10) for v in x])
print([round(sum(c * v for c, v in zip(row, x)), 8) for row in a])
power = identity(2)
for i in range(30):
    power = multiply(power, [[1.0, 1.0], [1.0, 0.0]])
print(power)
