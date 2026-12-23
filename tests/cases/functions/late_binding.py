funcs = []
for i in range(4):
    funcs.append(lambda: i)
print([f() for f in funcs])

bound = [lambda i=i: i * i for i in range(4)]
print([f() for f in bound], bound[2](7))

lazy = [lambda x: x * k for k in range(1, 4)]
print([f(10) for f in lazy])


def factory():
    value = "first"

    def read():
        return value

    before = read()
    value = "second"
    return before, read()


print(factory())

scale = 2


def apply(x):
    return x * scale


print(apply(5))
scale = 7
print(apply(5))


def counter():
    count = 0

    def tick():
        nonlocal count
        count += 1
        return count
    return tick


a, b = counter(), counter()
print(a(), a(), a(), b(), a())
