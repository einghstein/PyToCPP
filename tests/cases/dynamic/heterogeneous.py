stream = [3, "apple", 4.5, None, [1, 2], {"k": 1}, "banana", -2, (5, 6), False]
buckets = {}
for item in stream:
    buckets.setdefault(type(item).__name__, []).append(item)
for name, members in buckets.items():
    print(name, members)


def weigh(item):
    if item is None:
        return 0
    if isinstance(item, bool):
        return 1
    if isinstance(item, (int, float)):
        return abs(item)
    if isinstance(item, (str, list, tuple, dict)):
        return len(item)
    return -1


print([weigh(i) for i in stream])
print(sorted(stream, key=weigh))
print(sum(weigh(i) for i in stream))
print([str(i) for i in stream if i])
