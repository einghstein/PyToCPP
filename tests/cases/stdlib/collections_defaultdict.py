from collections import defaultdict

by_length: defaultdict[int, list[str]] = defaultdict(list)
for word in "a bb cc ddd e fff gggg".split():
    by_length[len(word)].append(word)
print(dict(by_length))
print(by_length.get(9), 9 in by_length, by_length[9], 9 in by_length)

counts: defaultdict[str, int] = defaultdict(int)
for ch in "mississippi":
    counts[ch] += 1
print(sorted(counts.items(), key=lambda kv: (-kv[1], kv[0])))

graph: defaultdict[int, set[int]] = defaultdict(set)
for a, b in [(1, 2), (2, 3), (3, 1), (4, 5), (1, 2)]:
    graph[a].add(b)
    graph[b].add(a)
for node in sorted(graph):
    print(node, sorted(graph[node]))

nested: defaultdict[str, defaultdict[str, int]] = defaultdict(lambda: defaultdict(int))
for user, action in [("u1", "in"), ("u2", "in"), ("u1", "out"), ("u1", "in")]:
    nested[user][action] += 1
for user, actions in nested.items():
    print(user, dict(actions))
print(len(nested), list(nested["nobody"].items()), len(nested))
