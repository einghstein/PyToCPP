"""Receivers and arguments that change what the receiver is read from."""


class Log:
    def __init__(self, name: str) -> None:
        self.name = name
        self.lines: list[str] = []

    def add(self, *parts: object) -> str:
        self.lines.append(" ".join(str(p) for p in parts))
        return f"{self.name}{len(self.lines)}"

    def two(self, a: str, b: str) -> str:
        return f"{self.name}({a}, {b})"


class Machine:
    def __init__(self) -> None:
        self.log = Log("one")
        self.items = [1, 2]
        self.table = {"a": 1}
        self.seen = {5}
        self.count = 0
        self.text = "abc"

    def step(self, what: str) -> str:
        self.count += 1
        return f"{what}{self.count}"

    def renew(self, value: int) -> int:
        self.log = Log(self.log.name + "'")
        self.items = [value]
        self.table = {}
        self.seen = set()
        self.text = "xyz"
        return value

    def maybe(self, value: int) -> "int | None":
        self.renew(value)
        return None

    def run(self) -> None:
        print(self.log.two(self.step("a"), self.step("b")))
        print(self.log.two(self.step("c") or "x", self.step("d") or "y"), self.count)
        print(self.log.two(str(self.renew(1)), self.step("e")), self.log.name)
        print(self.log.two(str(self.maybe(1) or 3), str(self.maybe(2) or 4)), self.log.name)
        old = self.items
        self.items.append(self.renew(7))
        print(old, self.items)
        old = self.items
        self.items.append(self.maybe(8) or 9)
        print(old, self.items)
        old = self.items
        self.items.insert(self.renew(0), self.count)
        print(old, self.items)
        self.table = keep = {"k": 1}
        self.table.update({"n": self.renew(3)})
        print(keep, self.table)
        self.table = keep = {"k": 1}
        self.table.setdefault("z", self.renew(4))
        print(keep, self.table)
        self.table = keep = {"k": 1}
        self.table["w"] = self.renew(5)
        print(keep, self.table)
        self.seen = both = {1}
        self.seen.add(self.renew(6))
        print(both, self.seen)
        print(self.text.replace("a", str(self.renew(2))), self.text)
        self.text = "a-b"
        print(self.text.split("-", self.renew(1)), self.text.count("x", self.renew(0)))
        self.items = [3, 4]
        print(self.items[self.renew(1)], self.items)
        self.items = [3, 4]
        print(self.items + [self.renew(1)], self.items)
        self.items = [3, 4]
        print(self.items == [self.renew(3)], (self.items, self.renew(9), self.items))


Machine().run()
