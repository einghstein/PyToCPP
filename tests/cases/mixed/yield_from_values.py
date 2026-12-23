def sub():
    yield 1
    return "end"
def num():
    yield "a"
    return 5
def top():
    r = yield from sub()
    yield r
    n = yield from num()
    yield n + 1
    yield from [7, 8]
    x = yield from "hi"
    print(x)
print(list(top()))
