def items(n):
    return [n, n + 1] if n else None


def table(n):
    return {"k": n} if n else None


def kind(xs):
    match xs:
        case []:
            return "empty"
        case [a, b]:
            return f"two {a} {b}"
        case [first, *rest]:
            return f"{first} and {rest}"
        case _:
            return "other"


def look(d):
    match d:
        case {"k": 5}:
            return "five"
        case {"k": v}:
            return f"k={v}"
        case None:
            return "none"
    return "nothing"


def show(f):
    try:
        print(f())
    except TypeError as e:
        print("TypeError", e)


print(kind(items(1)), kind(items(0)), kind([]), kind([1, 2, 3]))
print(look(table(5)), look(table(4)), look(table(0)), look({"z": 1}))
none = items(0)
some = items(3)
for f in (lambda: list(none), lambda: tuple(none), lambda: set(none), lambda: some + none, lambda: none + some,
          lambda: sorted(none), lambda: none * 2, lambda: dict(table(0)), lambda: sum(none),
          lambda: list(zip(some, none)), lambda: list(table(0)), lambda: "".join(none and [] or ["x"])):
    show(f)
