things = [1, "two", 3.5, None, True, [4, 5], (6,), {"seven": 7}]
print(things)
for t in things:
    print(type(t).__name__, repr(t), bool(t))
print(things.index("two"), things.count(1), things.count(True))
numbers = [t for t in things if isinstance(t, (int, float)) and not isinstance(t, bool)]
print(numbers, sum(numbers))
things[0] = "replaced"
things.insert(2, -1)
print(things.pop(), things.pop(0))
print(len(things), None in things, [4, 5] in things, 8 in things)
record = ["bob", 42, 1.75, ["x"]]
name, age, height, tags = record
print(f"{name} is {age}, {height}m {tags}")
print([str(x) for x in record])
print([1, 2.0, 3] == [1.0, 2, 3.0], [1, "1"])
try:
    sorted([1, "a"])
except TypeError as e:
    print("TypeError:", e)
