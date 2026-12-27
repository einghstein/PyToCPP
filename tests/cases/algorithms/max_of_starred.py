"""max() and min() with starred arguments: a single one is something to go through."""
from typing import Iterator


def sizes(words: list[str]) -> Iterator[int]:
    for w in words:
        yield len(w)


words = ["pear", "fig", "banana"]
print(max(3, *sizes(words)), min(5, *(len(w) for w in words)), max(*sizes(words)), max(*words), min(*words, "zoo"))
print(max(*words, key=len), min("ab", *words, key=lambda w: (len(w), w)), max(1.5, *[1, 2]), max(*{4, 9}, *(7, 8)))
print([max(len(title), *(len(row[i]) for row in [("a", "bbbbb"), ("ccc", "d")])) for i, title in enumerate(["no", "yes"])])
for numbers in ([5], [], [2, 6]):
    try:
        print(max(*numbers), min(*numbers))
    except TypeError as e:
        print(e)
print(max(*["hello"]), min(*("hello",)))
try:
    print(max(9, *[]))
except TypeError as e:
    print(e)
