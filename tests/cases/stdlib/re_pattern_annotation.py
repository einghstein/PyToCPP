"""re.Pattern[str] and re.Match[str] in annotations."""
import re
from typing import Optional

WORD: re.Pattern[str] = re.compile(r"[a-z]+")
RULES: list[tuple[str, re.Pattern[str]]] = [("word", WORD), ("number", re.compile(r"\d+"))]


def first(pattern: re.Pattern[str], text: str) -> Optional[re.Match[str]]:
    return pattern.search(text)


def kinds(text: str) -> dict[str, list[str]]:
    return {name: rule.findall(text) for name, rule in RULES}


found = first(WORD, "12 abc 34")
print(found.group() if found else None, first(WORD, "12"))
print(kinds("a 1 bc 22"))
