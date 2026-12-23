from typing import Protocol


class Speaker(Protocol):
    name: str

    def speak(self) -> str: ...


class Dog:
    def __init__(self, name: str) -> None:
        self.name = name

    def speak(self) -> str:
        return "Woof"


class Robot:
    def __init__(self, serial: int) -> None:
        self.name = f"R{serial}"
        self.charge = 100

    def speak(self) -> str:
        self.charge -= 30
        return "Beep" if self.charge > 0 else "..."


class Choir:
    def __init__(self, members: list[Speaker]) -> None:
        self.name = "choir"
        self.members = members

    def speak(self) -> str:
        return " ".join(m.speak() for m in self.members)


def announce(s: Speaker) -> None:
    print(f"{s.name} says {s.speak()}")


rex, r2 = Dog("Rex"), Robot(2)
choir = Choir([rex, r2])
everyone: list[Speaker] = [rex, r2, choir]
for round_no in range(3):
    print("round", round_no)
    for s in everyone:
        announce(s)
print(r2.charge)
