"""The receiver of a call is evaluated before the arguments, whatever those do."""


class Node:
    def __init__(self, name: str, version: object = None) -> None:
        self.name = name
        self.version = version
        self.next: "Node | None" = None

    def show(self, text: object, more: str = "") -> str:
        return f"{self.name}:{text}{more}"

    def __getitem__(self, key: object) -> str:
        return f"{self.name}[{key}]"

    def __contains__(self, key: object) -> bool:
        return key == self.name


class Holder:
    def __init__(self) -> None:
        self.node = Node("first")

    def swap(self) -> object:
        self.node = Node("second", 2)
        return None

    def test(self, action) -> list[object]:
        out: list[object] = []
        out.append(self.node.show(self.swap() or "x"))
        self.node = Node("first")
        out.append(self.node.show(action.version or "", str(self.swap() or action.name)))
        self.node = Node("first")
        out.append(self.node[self.swap() or 1])
        return out


class Fake:
    version = "fv"
    name = "fake"


current = Node("a")


def change() -> object:
    global current
    current = Node("b")
    return ""


def show_all(node: Node, action) -> None:
    print(node.show(node.show(action.version or "") + node.show(action.version or "none")), current.show(change() or "arg"), current.name)


print(Holder().test(Node("n", 5)))
print(Holder().test(Fake()))
show_all(Node("p"), Fake())
current = Node("a")
show_all(Node("q"), Node("r"))
