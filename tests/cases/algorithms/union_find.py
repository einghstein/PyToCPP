class UnionFind:
    def __init__(self, n: int) -> None:
        self.parent: list[int] = list(range(n))
        self.size: list[int] = [1] * n
        self.components: int = n

    def find(self, x: int) -> int:
        while self.parent[x] != x:
            self.parent[x] = self.parent[self.parent[x]]
            x = self.parent[x]
        return x

    def union(self, a: int, b: int) -> bool:
        ra, rb = self.find(a), self.find(b)
        if ra == rb:
            return False
        if self.size[ra] < self.size[rb]:
            ra, rb = rb, ra
        self.parent[rb] = ra
        self.size[ra] += self.size[rb]
        self.components -= 1
        return True


edges: list[tuple[int, int, int]] = []
n: int = 12
for i in range(n):
    for j in range(i + 1, n):
        if (i * 7 + j * 13) % 5 == 0:
            edges.append(((i * j + 3) % 17, i, j))
edges.sort()
print(len(edges), edges[:5])
uf = UnionFind(n)
total: int = 0
for w, a, b in edges:
    if uf.union(a, b):
        total += w
        print("take", a, b, w, "components", uf.components)
print("mst weight", total)
groups: dict[int, list[int]] = {}
for v in range(n):
    groups.setdefault(uf.find(v), []).append(v)
print(sorted(groups.values()))
