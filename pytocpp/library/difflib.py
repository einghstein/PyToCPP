"""difflib: what changed between two sequences.  Not here: HtmlDiff."""
from __future__ import annotations

from heapq import nlargest
from typing import Any, Callable, Iterator, NamedTuple, Optional


class Match(NamedTuple):
    a: int
    b: int
    size: int


def _ratio(matches: int, length: int) -> float:
    return 2.0 * matches / length if length else 1.0


class SequenceMatcher:
    """Finds the longest common block, then goes on to its left and to its right."""

    def __init__(self, isjunk: Any = None, a: Any = "", b: Any = "", autojunk: bool = True) -> None:
        self.isjunk = isjunk
        self.autojunk = autojunk
        self.a: Any = None
        self.b: Any = None
        self.bjunk: set[Any] = set()
        self.bpopular: set[Any] = set()
        self.b2j: dict[Any, list[int]] = {}
        self._items_a: list[Any] = []
        self._items_b: list[Any] = []
        self._codes_a: list[int] = []                         # a, as numbers of the items of b; -1: not in b
        self._places: list[list[int]] = []                    # where in b each number is
        self._junk_at: list[bool] = []
        self._numbers: dict[Any, int] = {}
        self._blocks: Optional[list[Match]] = None
        self._codes: Optional[list[tuple[str, int, int, int, int]]] = None
        self.set_seqs(a, b)

    def set_seqs(self, a: Any, b: Any) -> None:
        self.set_seq2(b)
        self.set_seq1(a)

    def set_seq1(self, a: Any) -> None:
        self.a = a
        self._items_a = list(a)
        self._codes_a = [self._numbers.get(item, -1) for item in self._items_a]
        self._blocks = None
        self._codes = None

    def set_seq2(self, b: Any) -> None:
        self.b = b
        self._items_b = list(b)
        self._blocks = None
        self._codes = None
        where: dict[Any, list[int]] = {}
        for i, item in enumerate(self._items_b):
            where.setdefault(item, []).append(i)
        self.bjunk = set()
        if self.isjunk is not None:
            for item in where:
                if self.isjunk(item):
                    self.bjunk.add(item)
        for item in self.bjunk:
            del where[item]
        self.bpopular = set()
        n = len(self._items_b)
        if self.autojunk and n >= 200:                        # an item that is everywhere says little
            for item, places in where.items():
                if len(places) > n // 100 + 1:
                    self.bpopular.add(item)
            for item in self.bpopular:
                del where[item]
        self.b2j = where
        self._numbers = {item: k for k, item in enumerate(where)}
        self._places = list(where.values())
        self._junk_at = [item in self.bjunk for item in self._items_b] if self.bjunk else [False] * n
        self._codes_a = [self._numbers.get(item, -1) for item in self._items_a]

    def find_longest_match(self, alo: int = 0, ahi: Optional[int] = None, blo: int = 0, bhi: Optional[int] = None) -> Match:
        a, b, junk = self._items_a, self._items_b, self._junk_at
        end_a = len(a) if ahi is None else ahi
        end_b = len(b) if bhi is None else bhi
        best_i, best_j, best = alo, blo, 0
        lengths: dict[int, int] = {}                          # j -> length of the match that ends at a[i], b[j]
        for i in range(alo, end_a):
            now: dict[int, int] = {}
            code = self._codes_a[i]
            if code >= 0:
                for j in self._places[code]:
                    if j < blo:
                        continue
                    if j >= end_b:
                        break
                    k = lengths.get(j - 1, 0) + 1
                    now[j] = k
                    if k > best:
                        best_i, best_j, best = i - k + 1, j - k + 1, k
            lengths = now
        # popular items on both ends, then junk
        for wanted in (False, True):
            while best_i > alo and best_j > blo and junk[best_j - 1] == wanted and a[best_i - 1] == b[best_j - 1]:
                best_i, best_j, best = best_i - 1, best_j - 1, best + 1
            while (best_i + best < end_a and best_j + best < end_b and junk[best_j + best] == wanted
                   and a[best_i + best] == b[best_j + best]):
                best += 1
        return Match(best_i, best_j, best)

    def get_matching_blocks(self) -> list[Match]:
        if self._blocks is not None:
            return self._blocks
        waiting = [(0, len(self._items_a), 0, len(self._items_b))]
        found: list[Match] = []
        while waiting:
            alo, ahi, blo, bhi = waiting.pop()
            m = self.find_longest_match(alo, ahi, blo, bhi)
            if m.size:
                found.append(m)
                if alo < m.a and blo < m.b:
                    waiting.append((alo, m.a, blo, m.b))
                if m.a + m.size < ahi and m.b + m.size < bhi:
                    waiting.append((m.a + m.size, ahi, m.b + m.size, bhi))
        found.sort()
        blocks: list[Match] = []
        i = j = size = 0
        for m in found:                                       # neighbours become one block
            if i + size == m.a and j + size == m.b:
                size += m.size
            else:
                if size:
                    blocks.append(Match(i, j, size))
                i, j, size = m.a, m.b, m.size
        if size:
            blocks.append(Match(i, j, size))
        blocks.append(Match(len(self._items_a), len(self._items_b), 0))
        self._blocks = blocks
        return blocks

    def get_opcodes(self) -> list[tuple[str, int, int, int, int]]:
        if self._codes is not None:
            return self._codes
        i = j = 0
        codes: list[tuple[str, int, int, int, int]] = []
        for m in self.get_matching_blocks():
            if i < m.a and j < m.b:
                codes.append(("replace", i, m.a, j, m.b))
            elif i < m.a:
                codes.append(("delete", i, m.a, j, m.b))
            elif j < m.b:
                codes.append(("insert", i, m.a, j, m.b))
            i, j = m.a + m.size, m.b + m.size
            if m.size:
                codes.append(("equal", m.a, i, m.b, j))
        self._codes = codes
        return codes

    def get_grouped_opcodes(self, n: int = 3) -> Iterator[list[tuple[str, int, int, int, int]]]:
        codes = list(self.get_opcodes()) or [("equal", 0, 1, 0, 1)]
        if codes[0][0] == "equal":
            tag, i1, i2, j1, j2 = codes[0]
            codes[0] = tag, max(i1, i2 - n), i2, max(j1, j2 - n), j2
        if codes[-1][0] == "equal":
            tag, i1, i2, j1, j2 = codes[-1]
            codes[-1] = tag, i1, min(i2, i1 + n), j1, min(j2, j1 + n)
        group: list[tuple[str, int, int, int, int]] = []
        for tag, i1, i2, j1, j2 in codes:
            if tag == "equal" and i2 - i1 > n + n:            # far enough apart: a new group
                group.append((tag, i1, min(i2, i1 + n), j1, min(j2, j1 + n)))
                yield group
                group = []
                i1, j1 = max(i1, i2 - n), max(j1, j2 - n)
            group.append((tag, i1, i2, j1, j2))
        if group and not (len(group) == 1 and group[0][0] == "equal"):
            yield group

    def ratio(self) -> float:
        return _ratio(sum(m.size for m in self.get_matching_blocks()), len(self._items_a) + len(self._items_b))

    def quick_ratio(self) -> float:
        """Not below ratio(): the order does not count."""
        left: dict[Any, int] = {}
        for item in self._items_b:
            left[item] = left.get(item, 0) + 1
        matches = 0
        for item in self._items_a:
            n = left.get(item, 0)
            if n > 0:
                matches += 1
            left[item] = n - 1
        return _ratio(matches, len(self._items_a) + len(self._items_b))

    def real_quick_ratio(self) -> float:
        """Not below ratio(): only the lengths count."""
        la, lb = len(self._items_a), len(self._items_b)
        return _ratio(min(la, lb), la + lb)


def get_close_matches(word: Any, possibilities: Any, n: int = 3, cutoff: float = 0.6) -> list[Any]:
    if n <= 0:
        raise ValueError(f"n must be > 0: {n!r}")
    if not 0.0 <= cutoff <= 1.0:
        raise ValueError(f"cutoff must be in [0.0, 1.0]: {cutoff!r}")
    s = SequenceMatcher()
    s.set_seq2(word)
    found: list[tuple[float, Any]] = []
    for x in possibilities:
        s.set_seq1(x)
        if s.real_quick_ratio() >= cutoff and s.quick_ratio() >= cutoff and s.ratio() >= cutoff:
            found.append((s.ratio(), x))
    return [x for _, x in nlargest(n, found)]


def IS_LINE_JUNK(line: str, pat: Any = None) -> bool:
    if pat is not None:
        return pat(line) is not None
    return line.strip() in ("", "#")


def IS_CHARACTER_JUNK(ch: str, ws: str = " \t") -> bool:
    return ch in ws


def _check(a: list[str], b: list[str], *names: Any) -> None:
    for lines in (a, b):
        for line in lines[:1]:
            if not isinstance(line, str):
                raise TypeError(f"lines to compare must be str, not {type(line).__name__} ({line!r})")
    for name in names:
        if not isinstance(name, str):
            raise TypeError(f"all arguments must be str, not: {name!r}")


def _unified_range(start: int, stop: int) -> str:
    length = stop - start
    if length == 1:
        return str(start + 1)
    return f"{start + 1 if length else start},{length}"


def _context_range(start: int, stop: int) -> str:
    length = stop - start
    first = start + 1 if length else start
    return f"{first},{first + length - 1}" if length > 1 else str(first)


def unified_diff(a: Any, b: Any, fromfile: str = "", tofile: str = "", fromfiledate: str = "",
                 tofiledate: str = "", n: int = 3, lineterm: str = "\n") -> Iterator[str]:
    old: list[str] = list(a)
    new: list[str] = list(b)
    _check(old, new, fromfile, tofile, fromfiledate, tofiledate, lineterm)
    started = False
    for group in SequenceMatcher(None, old, new).get_grouped_opcodes(n):
        if not started:
            started = True
            yield f"--- {fromfile}{chr(9) + fromfiledate if fromfiledate else ''}{lineterm}"
            yield f"+++ {tofile}{chr(9) + tofiledate if tofiledate else ''}{lineterm}"
        first, last = group[0], group[-1]
        yield f"@@ -{_unified_range(first[1], last[2])} +{_unified_range(first[3], last[4])} @@{lineterm}"
        for tag, i1, i2, j1, j2 in group:
            if tag == "equal":
                for line in old[i1:i2]:
                    yield " " + line
                continue
            if tag != "insert":
                for line in old[i1:i2]:
                    yield "-" + line
            if tag != "delete":
                for line in new[j1:j2]:
                    yield "+" + line


def context_diff(a: Any, b: Any, fromfile: str = "", tofile: str = "", fromfiledate: str = "",
                 tofiledate: str = "", n: int = 3, lineterm: str = "\n") -> Iterator[str]:
    old: list[str] = list(a)
    new: list[str] = list(b)
    _check(old, new, fromfile, tofile, fromfiledate, tofiledate, lineterm)
    started = False
    marks = {"insert": "+ ", "delete": "- ", "replace": "! ", "equal": "  "}
    for group in SequenceMatcher(None, old, new).get_grouped_opcodes(n):
        if not started:
            started = True
            yield f"*** {fromfile}{chr(9) + fromfiledate if fromfiledate else ''}{lineterm}"
            yield f"--- {tofile}{chr(9) + tofiledate if tofiledate else ''}{lineterm}"
        first, last = group[0], group[-1]
        yield "***************" + lineterm
        yield f"*** {_context_range(first[1], last[2])} ****{lineterm}"
        if any(g[0] in ("replace", "delete") for g in group):
            for tag, i1, i2, _, _ in group:
                if tag != "insert":
                    for line in old[i1:i2]:
                        yield marks[tag] + line
        yield f"--- {_context_range(first[3], last[4])} ----{lineterm}"
        if any(g[0] in ("replace", "insert") for g in group):
            for tag, _, _, j1, j2 in group:
                if tag != "delete":
                    for line in new[j1:j2]:
                        yield marks[tag] + line


def _spaced(text: str, marks: str) -> str:
    """The marks under a line, with its own tabs kept where nothing is marked."""
    return "".join(c if m == " " and c.isspace() else m for c, m in zip(text, marks)).rstrip()


class Differ:
    """Line by line, with "? " lines that point at changed characters."""

    def __init__(self, linejunk: Any = None, charjunk: Any = None) -> None:
        self.linejunk = linejunk
        self.charjunk = charjunk

    def compare(self, a: Any, b: Any) -> Iterator[str]:
        old: list[str] = list(a)
        new: list[str] = list(b)
        out: list[str] = []
        for tag, alo, ahi, blo, bhi in SequenceMatcher(self.linejunk, old, new).get_opcodes():
            if tag == "replace":
                self._replace(old, alo, ahi, new, blo, bhi, out)
            else:
                self._dump(tag, old[alo:ahi] if tag != "insert" else new[blo:bhi], out)
        yield from out

    def _dump(self, tag: str, lines: list[str], out: list[str]) -> None:
        mark = {"equal": "  ", "delete": "- ", "insert": "+ "}[tag]
        out.extend(mark + line for line in lines)

    def _plain(self, a: list[str], alo: int, ahi: int, b: list[str], blo: int, bhi: int, out: list[str]) -> None:
        if bhi - blo < ahi - alo:
            self._dump("insert", b[blo:bhi], out)
            self._dump("delete", a[alo:ahi], out)
        else:
            self._dump("delete", a[alo:ahi], out)
            self._dump("insert", b[blo:bhi], out)

    def _replace(self, a: list[str], alo: int, ahi: int, b: list[str], blo: int, bhi: int, out: list[str]) -> None:
        """The most similar pair of lines first, then what is above and below it."""
        if alo == ahi or blo == bhi:
            self._plain(a, alo, ahi, b, blo, bhi, out)
            return
        chars = SequenceMatcher(self.charjunk)
        best, best_i, best_j = 0.74, -1, -1
        same_i = same_j = -1
        for j in range(blo, bhi):
            chars.set_seq2(b[j])
            for i in range(alo, ahi):
                if a[i] == b[j]:
                    if same_i < 0:
                        same_i, same_j = i, j
                    continue
                chars.set_seq1(a[i])
                if chars.real_quick_ratio() > best and chars.quick_ratio() > best:
                    ratio = chars.ratio()
                    if ratio > best:
                        best, best_i, best_j = ratio, i, j
        if best < 0.75:                                       # nothing similar; junk lines may still be equal
            if same_i < 0:
                self._plain(a, alo, ahi, b, blo, bhi, out)
                return
            best_i, best_j = same_i, same_j
        self._replace(a, alo, best_i, b, blo, best_j, out)
        self._pair(a[best_i], b[best_j], chars, out)
        self._replace(a, best_i + 1, ahi, b, best_j + 1, bhi, out)

    def _pair(self, old: str, new: str, chars: SequenceMatcher, out: list[str]) -> None:
        if old == new:
            out.append("  " + old)
            return
        chars.set_seqs(old, new)
        under_old = under_new = ""
        for tag, i1, i2, j1, j2 in chars.get_opcodes():
            mark = "^" if tag == "replace" else " " if tag == "equal" else "-" if tag == "delete" else "+"
            under_old += mark * (i2 - i1)
            under_new += mark * (j2 - j1)
        for sign, line, marks in (("- ", old, _spaced(old, under_old)), ("+ ", new, _spaced(new, under_new))):
            out.append(sign + line)
            if marks:
                out.append(f"? {marks}\n")


def ndiff(a: Any, b: Any, linejunk: Any = None, charjunk: Any = IS_CHARACTER_JUNK) -> Iterator[str]:
    return Differ(linejunk, charjunk).compare(a, b)


def restore(delta: Any, which: Any) -> Iterator[str]:
    if which not in (1, 2):
        raise ValueError(f"unknown delta choice (must be 1 or 2): {which!r}")
    mark = "- " if which == 1 else "+ "
    for line in delta:
        if line[:2] in ("  ", mark):
            yield line[2:]
