"""difflib."""
from __future__ import annotations

import difflib
from difflib import SequenceMatcher

s = SequenceMatcher(None, "private Thread currentThread;", "private volatile Thread currentThread;")
print(round(s.ratio(), 3), s.quick_ratio() >= s.ratio(), s.real_quick_ratio() >= s.ratio())
for block in s.get_matching_blocks():
    print(block, block.a, block.size)
for tag, i1, i2, j1, j2 in SequenceMatcher(None, "qabxcd", "abycdf").get_opcodes():
    print(f"{tag:7} a[{i1}:{i2}] --> b[{j1}:{j2}]")
print(SequenceMatcher(lambda c: c == " ", " abcd", "abcd abcd").find_longest_match())
print(SequenceMatcher(None, [1, 2, 3, 4], [2, 3, 5]).get_opcodes(), SequenceMatcher(a=(1, "x"), b=("x",)).ratio())
print(difflib.get_close_matches("appel", ["ape", "apple", "peach", "puppy"]))
print(difflib.get_close_matches("wheel", ["while", "whale", "heel", "other"], n=2, cutoff=0.5))
try:
    difflib.get_close_matches("a", ["b"], n=0)
except ValueError as e:
    print(e)

old = """1. Beautiful is better than ugly.
2. Explicit is better than implicit.
3. Simple is better than complex.
4. Complex is better than complicated.
""".splitlines(keepends=True)
new = """1. Beautiful is better than ugly.
3.   Simple is better than complex.
4. Complicated is better than complex.
5. Flat is better than nested.
""".splitlines(keepends=True)
print("".join(difflib.ndiff(old, new)), end="")
print("".join(difflib.unified_diff(old, new, "old.txt", "new.txt", "monday", n=1)), end="")
print("".join(difflib.context_diff(old, new, fromfile="old.txt", tofile="new.txt")), end="")
print("\n".join(difflib.unified_diff(["a", "b", "c"], ["a", "c", "d"], lineterm="")))
delta = list(difflib.Differ().compare(old, new))
print(list(difflib.restore(delta, 1)) == old, list(difflib.restore(delta, 2)) == new)
print(list(difflib.unified_diff(old, old)), len(list(difflib.unified_diff([str(i) for i in range(50)], [str(i) for i in range(0, 50, 7)]))))
junk = difflib.Differ(linejunk=difflib.IS_LINE_JUNK, charjunk=difflib.IS_CHARACTER_JUNK)
print(list(junk.compare(["a b\n", "#\n", "c\n"], ["a  b\n", "\n", "c\n"])))
