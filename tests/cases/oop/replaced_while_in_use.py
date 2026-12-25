"""Parameters, loops and callbacks whose source is replaced while they are in use."""
from typing import Callable


class Box:
    def __init__(self) -> None:
        self.name = "first-name-that-is-long-enough-for-the-heap"
        self.items = ["a" * 30, "b" * 30, "c" * 30]
        self.boxes: list[Box] = []
        self.handler: Callable[[str], str] = self.plain
        self.handlers: list[Callable[[str], str]] = []
        self.any: object = None

    def plain(self, text: str) -> str:
        return text

    def rename(self, old: str) -> str:
        self.name = "second"
        self.items = []
        return old + "|" + self.name

    def clear(self, items: list[str], one: str) -> str:
        self.items = []
        items.append("d")
        return f"{items} {one} {self.items}"

    def loop(self) -> None:
        for i, item in enumerate(self.items):
            self.items = [str(i)]
            print(item, self.items)
        self.items = ["p" * 30, "q" * 30]
        for item in self.items:
            self.items.clear()
            print(item, self.items)

    def drop(self, owner: "Box") -> str:
        owner.boxes.clear()
        return self.name + self.items[0]

    def boxes_loop(self) -> None:
        self.boxes = [Box(), Box()]
        for box in self.boxes:
            print(box.drop(self), len(self.boxes))
        self.boxes = [Box(), Box()]
        print([b.drop(self) for b in self.boxes])

    def callbacks(self) -> None:
        words = ["w" * 30]

        def once(text: str) -> str:
            self.handler = self.plain
            self.handlers.clear()
            self.any = None
            return text + str(words) + str(len(words))

        self.handler = once
        print(self.handler("x"), self.handler("y"))
        self.handlers = [once]
        print(self.handlers[0]("z"), self.handlers)
        self.handlers = [once, once]
        for h in self.handlers:
            print(h("loop"))
        self.handler = lambda t, w=["v" * 30]: once(t) + str(w)
        print(self.handler("lam"))


class Dyn:
    def __init__(self, name):
        self.name = name * 20

    def go(self, owner):
        owner.any = None
        return self.name


box = Box()
print(box.rename(box.name))
box.items = ["e" * 30]
print(box.clear(box.items, box.items[0]))
box.items = ["f" * 30, "g" * 30]
box.loop()
box.boxes_loop()
box.callbacks()
box.any = Dyn("n")
print(box.any.go(box), box.any)
