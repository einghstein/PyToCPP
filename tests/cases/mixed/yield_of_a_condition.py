"""A generator evaluates only the chosen side of `x if c else y`, `and` and `or` around `yield`."""
from __future__ import annotations

from typing import Any, Iterator


def say(word: str) -> str:
    print("  say", word)
    return word


def pick(items: list, i: int) -> Any:
    return items[i]


class Stack:
    def __init__(self, items: list[str]) -> None:
        self.items = items

    def top(self) -> str:
        print("  top of", self.items)
        return self.items[-1]


def chosen(c: bool) -> Iterator[str]:
    yield say("a") if c else "none"
    yield "none" if c else say("b") + say("c")
    yield (say("d") if c else say("e")) if not c else say("f")


def shortcut(c: bool, items: list):
    yield c and pick(items, 5)
    yield c or pick(items, 0)
    yield items and c and pick(items, 7) or "last"
    yield 1 < len(items) < 2 and pick(items, 3)
    yield f"{pick(items, 9) if c else 'no'}!"
    yield [pick(items, 1) if not c else pick(items, 8), len(items)]


def guarded(c: bool, items: list[int]):
    try:
        yield items[10] if c else items[0]
        yield {"k": items[11] if c else -1}
    finally:
        print("  finally")
    return items[12] if c else say("returned")


def nested(c: bool, stack: Stack):
    got = yield stack.top() if c else (yield "inner")
    print("  got", got)
    got = say("left") if c else (yield "right")
    print("  got", got)
    got = c and say("x") or (yield "or")
    print("  got", got)
    print("  two", say("y") if c else "-", (yield "arg"), stack.top() if c else "+")
    both = [say("z") if c else 0, (yield "list"), c and stack.top()]
    print("  both", both)
    if (c and stack.top()) or (yield "if"):
        print("  yes")
    while (yield "while") and not (c and stack.top()):
        print("  again")
        break
    d = {"a": say("v") if c else None, "b": (yield "dict")}
    print("  dict", d)


def passed_on(c: bool, items: list[int]):
    yield from (items[20:21] or [items[21]]) if c else items
    x = yield from guarded(c, items)
    yield x


def drive(gen, answers: list) -> None:
    value = next(gen)
    for answer in answers:
        print(" ", repr(value), "<-", answer)
        try:
            value = gen.send(answer)
        except StopIteration as stop:
            print("  stop", stop.value)
            return
    print("  open", value)


print(list(chosen(False)))
print(list(chosen(True)))
print(list(shortcut(False, [4, 5])))
print(list(shortcut(True, list(range(20)))))
print(list(passed_on(False, [1, 2])))
drive(nested(False, Stack([])), [1, 2, 3, 4, 5, 6, 0, 8, 9])
drive(nested(False, Stack([])), [1, 2, 3, 4, 5, 0, 7, 8, 9])
drive(nested(True, Stack(["s"])), [1, 2, 3, 4, 5, 6, 7])

stacks = [["a"], [], ["b", "c"]]
for tier in range(2, -1, -1):
    print("".join(s[tier] if tier < len(s) else "." for s in stacks), end=" ")
print(list(s and s[0] for s in stacks), list(s[1] if len(s) > 1 else say("short") for s in stacks if s or not say("empty")))
print(sum(len(s[1]) if s[1:] else 0 for s in stacks), any(s[1:] and s[1] == "c" for s in stacks))


def tested(items: list[int]):
    got = say("p") if (yield "test") else say("q")
    print("  got", got)
    print("  order", say("one"), say("two") if (yield 1) else (yield 2), say("three"))
    print("  chain", 1 < (yield "low") < (yield "high") < len(items))
    print("  three", (yield "a") and (yield "b") and say("c") or (yield "d"))
    if items and (yield "x"):
        print("  first")
    elif say("elif") and (yield "y") or not items:
        print("  second")
    else:
        print("  third")
    assert (yield "ok") or items[0] == 1, say("why")
    items[0 if (yield "at") else 1] += 5
    print("  items", items, getattr(items, "nope", (yield "attr")), getattr(items, "missing", say("default")))
    return items[0] if len(items) > 1 and items[1] > 1 else (yield "end")


drive(tested([1, 2, 3]), [1, 0, 7, 2, 2, 1, 1, 1, 1, 1, 1, 1, 1])
drive(tested([1, 0]), [0, 1, 1, 0, 0, 5, 0, 0, 1, 1, 9, 9, 9, 9])
drive(tested([]), [0, 1, -1, 0, 0, 0])


class Loud:
    def __init__(self, value: bool) -> None:
        self.value = value

    def __bool__(self) -> bool:
        print("  bool?", self.value)
        return self.value


def once(a: Loud, b: Loud, c: Loud):
    yield "start"
    x = a and b and (yield 1)
    y = a or (yield 2) or c
    print(" ", x is a, x is b, y is a, y is c)


for flags in ((False, True, True), (True, False, False), (True, True, True)):
    drive(once(*map(Loud, flags)), [0, 0, 0])


class Named:
    size = 3


def in_order(n: int, table: dict[str, int]):
    print("  list", [say("a"), n + 1, len(say("b")), (yield 1), say("c"), (yield 2), n])
    print("  tuple", (len(say("a")), (yield 3), say("b")))
    print("  dict", {say("k"): (yield 4), "l": len(say("m")), say("n"): (yield 5)})
    print(f"  text {say('a')} {len(say('b'))} {(yield 6)} {say('c')}")
    print("  sum", len(say("abc")) + (yield 7) * len(say("de")), n - (yield 8), len(say("f")) < (yield 9))
    table[say("key")] = yield 10
    table["other"] = len(say("four")) + (yield 11)
    print("  table", table, table.get(say("none"), (yield 12)), say("-").join([say("x"), str((yield 13))]))
    n += yield 14
    a, b = len(say("p")), (yield 15)
    print("  names", n, a, b, say("zz").replace((yield 16), say("y")), Loud((yield 17)).value)


drive(in_order(4, {}), list(range(1, 16)) + ["z", 18, 19])


def described(named: Any):
    print(getattr(named, "size", say("unused")), getattr(named, "colour", say("used")))
    yield getattr(named, "size", 1) if named else getattr(named, "colour")


print(list(described(Named())))
