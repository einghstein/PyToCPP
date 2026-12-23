x = 10
print(x, type(x).__name__)
x = "ten"
print(x * 2, type(x).__name__)
x = [x] * 2
print(x, len(x))
x = None
print(x)
x = 2.5
print(x * 4)


def pick(flag):
    if flag > 0:
        return flag
    elif flag == 0:
        return "zero"


results = [pick(n) for n in [2, 0, -1]]
print(results)
for r in results:
    if isinstance(r, int):
        print(r + 1)
    elif r is not None:
        print(r.upper())
    else:
        print("nothing")
acc = 0
for item in [1, 2.5, True, 3]:
    acc += item
    print(acc, type(acc).__name__)
print(1 == 1.0, 1 == "1", [] == (), 0 == False, None == 0, 2 in {2.0}, {1: "a"}[True])
