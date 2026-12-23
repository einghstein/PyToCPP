import heapq


def dijkstra(graph, start):
    dist = {start: 0}
    prev = {}
    heap = [(0, start)]
    while heap:
        d, node = heapq.heappop(heap)
        if d > dist.get(node, float("inf")):
            continue
        for nxt, w in graph.get(node, []):
            nd = d + w
            if nxt not in dist or nd < dist[nxt]:
                dist[nxt] = nd
                prev[nxt] = node
                heapq.heappush(heap, (nd, nxt))
    return dist, prev


def path(prev, node):
    out = [node]
    while node in prev:
        node = prev[node]
        out.append(node)
    return "->".join(reversed(out))


edges = [("a", "b", 7), ("a", "c", 9), ("a", "f", 14), ("b", "c", 10), ("b", "d", 15),
         ("c", "d", 11), ("c", "f", 2), ("d", "e", 6), ("f", "e", 9)]
graph = {}
for u, v, w in edges:
    graph.setdefault(u, []).append((v, w))
    graph.setdefault(v, []).append((u, w))
graph["z"] = []
dist, prev = dijkstra(graph, "a")
for node in sorted(graph):
    if node in dist:
        print(node, dist[node], path(prev, node))
    else:
        print(node, "unreachable")
print(dijkstra(graph, "z")[0])
