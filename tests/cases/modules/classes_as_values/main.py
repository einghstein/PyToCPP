import functools
import shapes


class Animal:
    def __init__(self, name="x"):
        self.name = name


class Dog(Animal):
    pass


class Puppy(Dog):
    pass


class Cat(Animal):
    pass


class AppError(Exception):
    def __init__(self, code):
        super().__init__(f"code {code}")
        self.code = code


def pick(animals, *kinds):
    return [a.name for a in animals if isinstance(a, kinds)]


def first(items, kind):
    for item in items:
        if isinstance(item, kind):
            return item
    return None


def attempt(f, errors=(ValueError, KeyError)):
    try:
        return f()
    except errors as e:
        return f"caught {type(e).__name__}: {e}"


def retry(times, errors):
    def decorate(f):
        @functools.wraps(f)
        def wrapper(*args):
            for n in range(times):
                try:
                    return f(*args)
                except errors as e:
                    print("retry", n, e)
            return None
        return wrapper
    return decorate


@retry(3, (AppError, ZeroDivisionError))
def shaky(x):
    if x == 0:
        return 1 // x
    raise AppError(x)


@retry(2, IndexError)
def look(xs, i):
    return xs[i]


def boom(e):
    raise e


zoo = [Dog("rex"), Cat("tom"), Puppy("bit"), Animal("any")]
print(pick(zoo, Dog), pick(zoo, Cat, Puppy), pick(zoo), pick(zoo, Animal))
print(first([1, "a", 2.5, None, [3], True], str), first([1, 2.5], float), first(["a", True], int), first([1], list))
print(first([1, [2]], (list, str)), first([(1, 2), {3: 4}], dict))
for kind in (Animal, Dog, Puppy, Cat):
    print(kind, [type(a) is kind for a in zoo], [type(a) != kind for a in zoo][0], [a.__class__ == kind for a in zoo][1])
print([type(x) is int for x in (1, True, 1.0, "1")], [k for k in (int, str, bool) if type(True) is k])
print(attempt(lambda: int("x")), "|", attempt(lambda: {}["k"]), "|", attempt(lambda: 5))
try:
    attempt(lambda: [][1])
except IndexError as e:
    print("not caught inside:", e)
print(shaky(0), shaky(7), look([1, 2], 1), look([1, 2], 5))
bad = [3, "x"]
for spec in bad:
    try:
        print(isinstance(4, spec))
    except TypeError as e:
        print(e)
    try:
        attempt(lambda: boom(ValueError("v")), spec)
    except TypeError as e:
        print(e)
names = {Dog: "dog", Cat: "cat", int: "int"}
print(names[Dog], names.get(Puppy, "?"), int in names, sorted(names.values()), len({Dog, Cat, Dog}))
print(Dog, str, [ValueError, shapes.Round], shapes.Round is shapes.KINDS[0], shapes.KINDS)
print(repr(Cat) == "<class '__main__.Cat'>", Dog == Dog, Dog != Cat, (Dog, 1) == (Dog, 1), [Dog, Cat].index(Cat))
