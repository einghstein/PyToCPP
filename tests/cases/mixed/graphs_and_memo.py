import heapq
from collections import defaultdict, deque

def shortest(graph, src):
    dist = {src: 0}
    prev = {}
    pq = [(0, src)]
    while pq:
        d, u = heapq.heappop(pq)
        if d > dist.get(u, float("inf")):
            continue
        for v, w in graph[u]:
            nd = d + w
            if nd < dist.get(v, float("inf")):
                dist[v] = nd
                prev[v] = u
                heapq.heappush(pq, (nd, v))
    return dist, prev

def path(prev, dst):
    out = [dst]
    while out[-1] in prev:
        out.append(prev[out[-1]])
    return out[::-1]

g = defaultdict(list)
for line in "a b 4,a c 1,c b 2,b d 5,c d 8,d e 3".split(","):
    u, v, w = line.split()
    g[u].append((v, int(w)))
    g[v].append((u, int(w)))
dist, prev = shortest(g, "a")
print(sorted(dist.items()), path(prev, "e"))

def bfs(grid):
    h, w = len(grid), len(grid[0])
    q = deque([(0, 0, 0)])
    seen = {(0, 0)}
    while q:
        r, c, d = q.popleft()
        if (r, c) == (h - 1, w - 1):
            return d
        for dr, dc in ((0, 1), (1, 0), (0, -1), (-1, 0)):
            nr, nc = r + dr, c + dc
            if 0 <= nr < h and 0 <= nc < w and grid[nr][nc] != "#" and (nr, nc) not in seen:
                seen.add((nr, nc))
                q.append((nr, nc, d + 1))
    return None

print(bfs(["..#.", ".#..", "....", "#.#."]), bfs([".#", "#."]))
memo = {}
def ways(n, coins):
    key = (n, tuple(coins))
    if n == 0:
        return 1
    if n < 0 or not coins:
        return 0
    if key not in memo:
        memo[key] = ways(n - coins[0], coins) + ways(n, coins[1:])
    return memo[key]
print(ways(100, [50, 25, 10, 5, 1]), len(memo))
print({k: v for k, v in sorted({w: len(w) for w in "the quick brown fox".split()}.items(), key=lambda kv: (-kv[1], kv[0]))})
