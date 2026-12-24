"""Puzzles: sudoku, knight's tour, word ladder, n-queens, LCS, dijkstra, union-find, trie, big numbers in strings."""
import heapq, math, string, sys
from collections import deque, defaultdict
from itertools import combinations, permutations, product, chain
from bisect import insort
GRID = """53..7.... 6..195... .98....6. 8...6...3 4..8.3..1 7...2...6 .6....28. ...419..5 ....8..79""".split()
def solve(grid):
    cells = {(r, c): grid[r][c] for r in range(9) for c in range(9)}
    units = [[(r, c) for c in range(9)] for r in range(9)] + [[(r, c) for r in range(9)] for c in range(9)] + [[(r + i, c + j) for i in range(3) for j in range(3)] for r in (0, 3, 6) for c in (0, 3, 6)]
    peers = {s: set(chain.from_iterable(u for u in units if s in u)) - {s} for s in cells}
    poss = {s: set(string.digits[1:]) for s in cells}
    def assign(poss, s, d): return all(eliminate(poss, s, x) for x in poss[s] - {d})
    def eliminate(poss, s, d):
        if d not in poss[s]: return True
        poss[s] = poss[s] - {d}
        if not poss[s]: return False
        if len(poss[s]) == 1:
            (only,) = poss[s]
            if not all(eliminate(poss, p, only) for p in peers[s]): return False
        for u in (u for u in units if s in u):
            places = [p for p in u if d in poss[p]]
            if not places or len(places) == 1 and not assign(poss, places[0], d): return False
        return True
    for s, d in cells.items():
        if d != "." and not assign(poss, s, d): return None
    def search(poss):
        if all(len(v) == 1 for v in poss.values()): return poss
        _, s = min((len(v), s) for s, v in poss.items() if len(v) > 1)
        for d in sorted(poss[s]):
            trial = dict(poss)
            if assign(trial, s, d) and (found := search(trial)): return found
        return None
    done = search(poss)
    return done and ["".join(*done[r, c]) for r in range(9) for c in range(9)]
sol = solve(GRID); print("\n".join("".join(sol[i:i + 9]) for i in range(0, 81, 9)))
class Trie:
    def __init__(self): self.kids, self.end = {}, False
    def add(self, w):
        node = self
        for ch in w: node = node.kids.setdefault(ch, Trie())
        node.end = True
    def words(self, prefix=""):
        if self.end: yield prefix
        for ch in sorted(self.kids): yield from self.kids[ch].words(prefix + ch)
    def find(self, prefix):
        node = self
        for ch in prefix:
            if (node := node.kids.get(ch)) is None: return []
        return [*node.words(prefix)]
t = Trie(); [t.add(w) for w in "car card care cat dog do".split()]; print(t.find("car"), t.find("x"), [*t.words()])
def ladder(a, b, words):
    words, q, prev = set(words) | {b}, deque([a]), {a: None}
    while q:
        w = q.popleft()
        if w == b:
            path = []
            while w: path.append(w); w = prev[w]
            return path[::-1]
        for i, c in product(range(len(w)), string.ascii_lowercase):
            n = w[:i] + c + w[i + 1:]
            if n in words and n not in prev: prev[n] = w; q.append(n)
print(ladder("cold", "warm", "cord card ward warm word worm".split()), ladder("aa", "zz", []))
def queens(n, row=0, cols=frozenset(), d1=frozenset(), d2=frozenset()):
    if row == n: return 1
    return sum(queens(n, row + 1, cols | {c}, d1 | {row + c}, d2 | {row - c}) for c in range(n) if c not in cols and row + c not in d1 and row - c not in d2)
print([queens(n) for n in range(1, 8)])
def lcs(a, b):
    m = [[""] * (len(b) + 1) for _ in range(len(a) + 1)]
    for i, x in enumerate(a):
        for j, y in enumerate(b): m[i + 1][j + 1] = m[i][j] + x if x == y else max(m[i][j + 1], m[i + 1][j], key=len)
    return m[-1][-1]
print(lcs("AGGTABQWERTY", "GXTXAYBWRT"))
def dijkstra(edges, src):
    g = defaultdict(dict)
    for a, b, w in edges: g[a][b] = g[b][a] = w
    dist, heap, via = {src: 0}, [(0, src)], {}
    while heap:
        d, u = heapq.heappop(heap)
        if d > dist.get(u, math.inf): continue
        for v, w in g[u].items():
            if d + w < dist.get(v, math.inf): dist[v] = d + w; via[v] = u; heapq.heappush(heap, (d + w, v))
    return dist, via
dist, via = dijkstra([("a", "b", 7), ("a", "c", 9), ("a", "f", 14), ("b", "c", 10), ("b", "d", 15), ("c", "d", 11), ("c", "f", 2), ("d", "e", 6), ("e", "f", 9.5)], "a"); print(dist, sorted(via.items()))
class DSU:
    def __init__(self, n): self.p = list(range(n)); self.n = n
    def find(self, x):
        while self.p[x] != x: self.p[x] = x = self.p[self.p[x]]
        return x
    def join(self, a, b):
        a, b = self.find(a), self.find(b)
        if a == b: return False
        self.p[max(a, b)] = min(a, b); self.n -= 1; return True
d = DSU(6); print([d.join(*e) for e in ((0, 1), (2, 3), (1, 0), (3, 1))], d.n, [d.find(i) for i in range(6)])
def add(a, b):
    out, carry = [], 0
    for x, y in zip(a.zfill(len(b))[::-1], b.zfill(len(a))[::-1]): carry, r = divmod(int(x) + int(y) + carry, 10); out.append(str(r))
    return (str(carry) * bool(carry) + "".join(out[::-1])).lstrip("0") or "0"
def mul(a, b):
    r = "0"
    for i, ch in enumerate(reversed(b)):
        for _ in range(int(ch)): r = add(r, a + "0" * i)
    return r
f = "1"
for i in range(2, 31): f = mul(f, str(i))
print(f, len(f), sum(map(int, f)), add("999", "1"), mul("12", "12"))
print(next((a, b, c) for a, b, c in ((a, b, c) for a in range(1, 50) for b in range(a, 50) for c in range(b, 50)) if a * a + b * b == c * c and a + b + c == 60), sum(1 for p in permutations(range(5)) if all(p[i] != i for i in range(5))), max(combinations([3, 1, 4, 1, 5], 2), key=sum), math.comb(10, 3), math.gcd(84, 36), math.lcm(4, 6))
rows: list[int] = []; [insort(rows, x * 37 % 11) for x in range(8)]; print(rows, f"{math.pi:.5f} {1e10:g} {12345.678:,.1f} {0.1 + 0.2} {5:03d} {'x':*^5} {255:#x} {-7:+} {0.25:.0%}")
