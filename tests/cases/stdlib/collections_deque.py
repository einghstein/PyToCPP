from collections import deque

d: deque[int] = deque([1, 2, 3])
d.append(4)
d.appendleft(0)
print(d, len(d), d[0], d[-1], d[2])
print(d.pop(), d.popleft(), d)
d.extend([7, 8])
d.extendleft([-1, -2])
print(d)
d.rotate(2)
print(d)
d.rotate(-3)
print(d, 7 in d, d.count(1), d.index(7))
window: deque[int] = deque(maxlen=3)
for i in range(7):
    window.append(i * i)
    print(list(window), sum(window))
d.reverse()
d.remove(7)
print(d, list(d)[:3], bool(deque()))


def bfs(start: int, goal: int) -> int:
    queue: deque[tuple[int, int]] = deque([(start, 0)])
    seen: set[int] = {start}
    while queue:
        value, dist = queue.popleft()
        if value == goal:
            return dist
        for nxt in (value + 1, value - 1, value * 2):
            if 0 <= nxt <= 2 * goal and nxt not in seen:
                seen.add(nxt)
                queue.append((nxt, dist + 1))
    return -1


print(bfs(2, 97), bfs(5, 5), bfs(1, 1024))
try:
    deque().popleft()
except IndexError as e:
    print("IndexError:", e)
