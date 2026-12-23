def average(values):
    assert len(values) > 0, "need at least one value"
    return sum(values) / len(values)


print(average([1, 2, 3, 4]))
try:
    average([])
except AssertionError as e:
    print("AssertionError:", e)
try:
    assert 1 == 2
except AssertionError as e:
    print("empty message:", repr(str(e)))

data = {"a": 1, "b": 2, "c": 3}
del data["b"]
print(data)
items = [5, 6, 7, 8]
del items[0], items[-1]
print(items)
try:
    del data["zzz"]
except KeyError as e:
    print("KeyError:", e)
try:
    del items[10]
except IndexError as e:
    print("IndexError:", e)
a = [1, 2]
b = a
del a
print(b)
pass
x = 3; y = 4; print(x + y)
if x: print("one line if")
