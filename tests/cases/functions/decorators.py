import functools


def shout(func):
    def wrapper(*args, **kwargs):
        return func(*args, **kwargs).upper() + "!"
    return wrapper


def logged(func):
    @functools.wraps(func)
    def wrapper(*args):
        print("->", func.__name__, args)
        result = func(*args)
        print("<-", func.__name__, result)
        return result
    return wrapper


def repeat(times=2, sep=" "):
    def decorate(func):
        def wrapper(*args):
            return sep.join(func(*args) for _ in range(times))
        return wrapper
    return decorate


registry = []


def register(func):
    registry.append(func)
    return func


@shout
def greet(name, greeting="hi"):
    return f"{greeting} {name}"


@logged
def add(a, b):
    return a + b


@repeat()
def knock():
    return "knock"


@repeat(times=3, sep=",")
@shout
def word(w):
    return w


@register
def one():
    return 1


@register
def two():
    return 2


print(greet("bob"), greet("al", greeting="yo"))
print(add(add(1, 2), 3), add.__name__)
print(knock())
print(word("go"))
print([f() for f in registry], [f.__name__ for f in registry])
