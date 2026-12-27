"""A list of tuples in which a later item needs statements of its own: the earlier ones are evaluated first."""
import os
from typing import Optional

log: list[str] = []


def name(text: str) -> str:
    log.append(text)
    return text.upper()


def number(text: str) -> Optional[int]:
    log.append("number " + text)
    return int(text) if text.isdigit() else None


def facts(given: str) -> list[tuple[str, str]]:
    found = [("one", name("a")), ("two", name("b")), ("number", str(number(given) or "?")), ("three", name("c"))]
    found.append(("four", name("d")))
    return found


print(facts("12"), facts("x"), facts("0"))
print(log)
table = {"x": ("p", name("q")), "y": (str(number("7") or "none"), name("r"))}
nested = [[name("s"), "t"], [name("u"), str(number("") or "-")]]
print(table, nested, log[-6:], bool(os.cpu_count() or "?"))
