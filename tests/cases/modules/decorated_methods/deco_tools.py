import functools

calls = []


def record(f):
    @functools.wraps(f)
    def wrapper(*args, **kwargs):
        calls.append((f.__qualname__, len(args), sorted(kwargs)))
        return f(*args, **kwargs)
    return wrapper


def clamp(low, high):
    def decorate(f):
        def inner(obj, value):
            return max(low, min(high, f(obj, value)))
        return inner
    return decorate


class Base:
    @record
    def run(self, x, y=1):
        return x + y

    @record
    def stop(self):
        return "stopped"


percent = clamp(0, 100)
