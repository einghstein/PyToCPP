def double(x):
    return x * 2


def add(a, b):
    return a + b


def biggest(items):
    best = items[0]
    for item in items:
        if item > best:
            best = item
    return best


for value in [4, 2.5, "ab", [1, 2], (3,), True]:
    print(repr(value), "->", repr(double(value)))
print(add(1, 2), add(1.5, 2), add("a", "b"), add([1], [2]), add((1,), (2,)))
print(biggest([3, 9, 2]), biggest(["pear", "apple"]), biggest([1.5, 2, 0]), biggest("hello"))
print(biggest([[1, 2], [1, 3]]), biggest([(2, "a"), (2, "b")]))
for a, b in [(1, "1"), ([1], 2), (None, 1)]:
    try:
        add(a, b)
    except TypeError:
        print("cannot add", type(a).__name__, "and", type(b).__name__)
