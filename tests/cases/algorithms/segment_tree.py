class SegmentTree:
    def __init__(self, values: list[int]) -> None:
        self.n = len(values)
        self.total = [0] * (4 * self.n)
        self.lazy = [0] * (4 * self.n)
        self._build(1, 0, self.n - 1, values)

    def _build(self, node: int, lo: int, hi: int, values: list[int]) -> None:
        if lo == hi:
            self.total[node] = values[lo]
            return
        mid = (lo + hi) // 2
        self._build(2 * node, lo, mid, values)
        self._build(2 * node + 1, mid + 1, hi, values)
        self.total[node] = self.total[2 * node] + self.total[2 * node + 1]

    def _push(self, node: int, lo: int, hi: int) -> None:
        if self.lazy[node]:
            self.total[node] += self.lazy[node] * (hi - lo + 1)
            if lo != hi:
                self.lazy[2 * node] += self.lazy[node]
                self.lazy[2 * node + 1] += self.lazy[node]
            self.lazy[node] = 0

    def update(self, left: int, right: int, delta: int, node: int = 1, lo: int = 0, hi: int = -1) -> None:
        if hi < 0:
            hi = self.n - 1
        self._push(node, lo, hi)
        if right < lo or hi < left:
            return
        if left <= lo and hi <= right:
            self.lazy[node] += delta
            self._push(node, lo, hi)
            return
        mid = (lo + hi) // 2
        self.update(left, right, delta, 2 * node, lo, mid)
        self.update(left, right, delta, 2 * node + 1, mid + 1, hi)
        self.total[node] = self.total[2 * node] + self.total[2 * node + 1]

    def query(self, left: int, right: int, node: int = 1, lo: int = 0, hi: int = -1) -> int:
        if hi < 0:
            hi = self.n - 1
        if right < lo or hi < left:
            return 0
        self._push(node, lo, hi)
        if left <= lo and hi <= right:
            return self.total[node]
        mid = (lo + hi) // 2
        return (self.query(left, right, 2 * node, lo, mid)
                + self.query(left, right, 2 * node + 1, mid + 1, hi))


values: list[int] = [(i * 37 + 11) % 100 for i in range(50)]
tree = SegmentTree(values)
for step in range(12):
    a, b = (step * 7) % 50, (step * 13 + 5) % 50
    if a > b:
        a, b = b, a
    if step % 3 == 0:
        tree.update(a, b, step + 1)
        for i in range(a, b + 1):
            values[i] += step + 1
    got = tree.query(a, b)
    print(step, a, b, got, got == sum(values[a:b + 1]))
