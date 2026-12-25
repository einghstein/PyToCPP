def a(x=None):
    if x:
        for k, v in x.items():
            print(k, v)
    return 1


def b(x=None):
    if x is not None:
        return x.items()
    return 2


def c(x=None, y=None):
    if x and x.name:
        print(x.name)
    if not x:
        return 3
    return x.name


def d(x=None):
    return x.name if x else 4


def e(x=None):
    return x.items() if x is not None else 5


def f(x=None):
    while x:
        x = x.next
    return x and x.name


print(a(), b(), c(), d(), e(), f())
