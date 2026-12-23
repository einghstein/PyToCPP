from collections import deque


def topo_sort(deps):
    indegree = {node: 0 for node in deps}
    users = {node: [] for node in deps}
    for node, needs in deps.items():
        for need in needs:
            indegree.setdefault(need, 0)
            users.setdefault(need, []).append(node)
            indegree[node] += 1
    ready = deque(sorted(n for n, d in indegree.items() if d == 0))
    order = []
    while ready:
        node = ready.popleft()
        order.append(node)
        for user in sorted(users.get(node, [])):
            indegree[user] -= 1
            if indegree[user] == 0:
                ready.append(user)
    if len(order) != len(indegree):
        stuck = sorted(n for n, d in indegree.items() if d > 0)
        raise ValueError("cycle involving " + ", ".join(stuck))
    return order


def depth(deps, node, memo):
    if node not in memo:
        memo[node] = 1 + max((depth(deps, d, memo) for d in deps.get(node, [])), default=0)
    return memo[node]


build = {
    "app": ["lib", "ui"],
    "ui": ["lib", "assets"],
    "lib": ["core"],
    "core": [],
    "docs": ["app"],
    "assets": [],
    "tests": ["lib", "mock"],
}
order = topo_sort(build)
print(order)
memo = {}
for name in order:
    print(name, depth(build, name, memo))
build["core"] = ["docs"]
try:
    topo_sort(build)
except ValueError as e:
    print(e)
