import bisect

scores = [33, 60, 70, 80, 90]
for s in [0, 33, 59, 60, 89, 90, 100]:
    print(s, "FEDCBA"[bisect.bisect(scores, s)], bisect.bisect_left(scores, s), bisect.bisect_right(scores, s))

data = []
for x in [5, 1, 4, 1, 5, 9, 2, 6]:
    bisect.insort(data, x)
    print(data)
print(bisect.bisect_left(data, 5), bisect.bisect_right(data, 5), bisect.bisect_left(data, 5, 2, 4))
bisect.insort_left(data, 4)
print(data)

intervals = [(1, 3), (5, 8), (10, 12)]
starts = [a for a, _ in intervals]
for p in [0, 1, 3, 4, 7, 12, 13]:
    i = bisect.bisect_right(starts, p) - 1
    print(p, i >= 0 and p <= intervals[i][1])
print(bisect.bisect_left(["apple", "kiwi", "pear"], "lime"))
people = [("a", 20), ("b", 30), ("c", 40)]
print(bisect.bisect_left(people, 30, key=lambda p: p[1]))
