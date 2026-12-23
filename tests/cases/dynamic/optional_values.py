from typing import Optional, Union

Value = Union[int, str, None]


def normalize(v: Value) -> Value:
    if v is None:
        return None
    if isinstance(v, str):
        v = v.strip()
        if not v:
            return None
        if v.lstrip("-").isdigit():
            return int(v)
        return v.lower()
    return v


def total(values: list[Value]) -> tuple[int, list[str], int]:
    number = 0
    words: list[str] = []
    missing = 0
    for v in values:
        match normalize(v):
            case None:
                missing += 1
            case int(n):
                number += n
            case str(s):
                words.append(s)
    return number, words, missing


raw: list[Value] = [1, " 42 ", "-7", "", None, "Hello", 0, "  ", "3x"]
for r in raw:
    print(repr(r), repr(normalize(r)))
print(total(raw))


def lookup(key: str) -> Optional[Union[int, str]]:
    table: dict[str, Value] = {"a": 1, "b": "two", "c": None}
    return table.get(key)


for k in "abcd":
    got = lookup(k)
    print(k, got, got is None, type(got).__name__)
