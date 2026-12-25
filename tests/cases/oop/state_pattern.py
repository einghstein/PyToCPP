"""An object that loses its last owner while one of its methods runs."""


class State:
    def __init__(self, name: str) -> None:
        self.name = name
        self.notes = [name * 3]

    def handle(self, machine: "Machine") -> str:
        machine.state = State(self.name + "+")
        self.notes.append("x" * 40)
        return self.name + str(self.notes)

    def forget(self, owner: "Machine", key: str) -> int:
        del owner.table[key]
        owner.row.clear()
        self.notes += ["gone"]
        return len(self.notes)

    def each(self, owner: "Machine"):
        owner.state = State("z")
        for note in self.notes:
            yield note + self.name

    @property
    def last(self) -> str:
        return self.notes[-1]

    def __call__(self, owner: "Machine") -> str:
        owner.state = State("called")
        return self.name * 5

    def __eq__(self, other: object) -> bool:
        machine.state = State("compared")
        return isinstance(other, State) and self.name * 9 == other.name * 9


class Machine:
    def __init__(self) -> None:
        self.state = State("s")
        self.table: dict[str, State] = {}
        self.row: list[State] = []

    def run(self) -> None:
        for _ in range(3):
            print(self.state.handle(self))
        self.table["k"] = State("t")
        self.row.append(self.table["k"])
        print(self.table["k"].forget(self, "k"), self.table, self.row)
        self.table["k"] = State("u")
        self.row.append(self.table["k"])
        print(self.row[0].forget(self, "k"), self.table, self.row)
        print(list(self.state.each(self)), self.state.last)
        print(self.state(self), self.state.name)
        print(self.state == State("called"), self.state.name)


machine = Machine()
machine.run()
