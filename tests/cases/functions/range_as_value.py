"""range under another name, in a call, and passed to a function."""
each = range


def items(make, n):
    return list(make(n))


print([list(each(n)) for n in (0, 3)], sum(each(1, 5)), list(each(9, 0, -4)))
print(list(map(range, [1, 2])), items(range, 4), items(each, 2), items(list, "ab"))
for bad in ["x", 1.5]:
    try:
        items(range, bad)
    except TypeError as e:
        print("error", e)
