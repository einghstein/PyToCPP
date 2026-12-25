# expect-error: not marked @runtime_checkable
from typing import Protocol


class Speaks(Protocol):
    def speak(self) -> str: ...


class Dog:
    def speak(self) -> str:
        return "woof"


print(isinstance(Dog(), Speaks))
