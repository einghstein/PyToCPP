def show(*args, **kwargs):
    print(len(args), args, kwargs)


show()
show(1, 2, 3)
show(a=1, b="x")
show(1, *[2, 3], z=0, **{"y": 9})


def total(*nums, start=0):
    for n in nums:
        start += n
    return start


print(total(), total(1, 2.5), total(*range(10), start=100))


def forward(func, *args, **kwargs):
    print("calling", func.__name__)
    return func(*args, **kwargs)


def area(w, h=1, unit="cm"):
    return f"{w * h}{unit}"


print(forward(area, 3))
print(forward(area, 3, 4, unit="m"))
print(forward(area, h=5, w=2))


def positional(a, b, /, c, *, d):
    return a, b, c, d


print(positional(1, 2, 3, d=4), positional(1, 2, c=3, d=4))


def options(**kw):
    kw.setdefault("mode", "fast")
    for key in sorted(kw):
        print(f"  {key}={kw[key]!r}")


options(z=1, name="n")
try:
    area()
except TypeError as e:
    print("TypeError raised")
