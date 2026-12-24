"""A tiny spreadsheet: cells, formulas, dependency order, cycles."""
import re
from collections import deque
from functools import cached_property
from typing import Callable, Iterable
CELL = re.compile(r"([A-Z]+)([1-9]\d*)")
class SheetError(Exception):
    code = "#ERR"
class CycleError(SheetError):
    code = "#CYCLE"
    def __init__(self, path: list[str]) -> None:
        super().__init__(" -> ".join(path)); self.path = path
class Formula:
    TOKEN = re.compile(r"\s*(?:(\d+\.?\d*)|([A-Z]+\d+(?::[A-Z]+\d+)?)|([A-Z]+)|(.))")
    FUNCS: dict[str, Callable[[list[float]], float]] = {"SUM": sum, "MAX": max, "MIN": min, "AVG": lambda v: sum(v) / len(v), "COUNT": lambda v: float(len(v))}
    def __init__(self, text: str) -> None:
        self.text = text
        self.toks = [m.groups() for m in self.TOKEN.finditer(text)]
        self.pos = 0
    @cached_property
    def refs(self) -> set[str]:
        out: set[str] = set()
        for _, ref, _, _ in self.toks:
            if ref: out |= set(expand(ref))
        return out
    def evaluate(self, get: Callable[[str], float]) -> float:
        self.pos = 0; self.get = get
        v = self.sum_()
        if self.pos != len(self.toks): raise SheetError(f"junk after {self.pos} tokens in {self.text!r}")
        return v
    def peek(self, i: int):
        return self.toks[self.pos][i] if self.pos < len(self.toks) else None
    def sum_(self) -> float:
        v = self.product()
        while (op := self.peek(3)) and op in "+-":
            self.pos += 1; r = self.product(); v = v + r if op == "+" else v - r
        return v
    def product(self) -> float:
        v = self.atom()
        while (op := self.peek(3)) and op in "*/":
            self.pos += 1; r = self.atom()
            try: v = v * r if op == "*" else v / r
            except ZeroDivisionError as e: raise SheetError("division by zero") from e
        return v
    def atom(self) -> float:
        if self.pos >= len(self.toks): raise SheetError("formula ends too early")
        num, ref, func, op = self.toks[self.pos]; self.pos += 1
        if num is not None: return float(num)
        if ref: return self.get(ref)
        if func:
            if func not in self.FUNCS: raise SheetError(f"no function {func}")
            self.expect("("); vals: list[float] = []
            while True:
                r = self.peek(1)
                if r and ":" in r: self.pos += 1; vals.extend(map(self.get, expand(r)))
                else: vals.append(self.sum_())
                if self.peek(3) != ",": break
                self.pos += 1
            self.expect(")"); return float(self.FUNCS[func](vals))
        if op == "(": v = self.sum_(); self.expect(")"); return v
        if op == "-": return -self.atom()
        raise SheetError(f"unexpected {op!r}")
    def expect(self, what: str) -> None:
        if self.peek(3) != what: raise SheetError(f"expected {what!r}")
        self.pos += 1
def col(name: str) -> int:
    n = 0
    for ch in name: n = n * 26 + ord(ch) - 64
    return n
def col_name(n: int) -> str:
    s = ""
    while n: n, r = divmod(n - 1, 26); s = chr(65 + r) + s
    return s
def expand(ref: str) -> Iterable[str]:
    a, _, b = ref.partition(":")
    if not b: return [a]
    (c1, r1), (c2, r2) = (CELL.fullmatch(x).groups() for x in (a, b))
    return [f"{col_name(c)}{r}" for r in range(int(r1), int(r2) + 1) for c in range(col(c1), col(c2) + 1)]
class Sheet:
    def __init__(self) -> None:
        self.raw: dict[str, str | Formula] = {}; self.values: dict[str, float | str] = {}; self.evals = 0
    def __setitem__(self, cell: str, text: str) -> None:
        if not CELL.fullmatch(cell): raise KeyError(cell)
        self.raw[cell] = Formula(text[1:]) if text.startswith("=") else text
        self.recalc(cell)
    def __getitem__(self, cell: str) -> float | str: return self.values.get(cell, 0.0)
    def __contains__(self, cell: object) -> bool: return cell in self.raw
    def users(self, cell: str) -> list[str]:
        return sorted(c for c, f in self.raw.items() if isinstance(f, Formula) and cell in f.refs)
    def order(self, start: str) -> list[str]:
        out: list[str] = []; state: dict[str, int] = {}; path: list[str] = []
        def visit(c: str) -> None:
            if state.get(c) == 2: return
            path.append(c)
            if state.get(c) == 1: raise CycleError(path[path.index(c):])
            state[c] = 1
            for u in self.users(c): visit(u)
            state[c] = 2; path.pop(); out.append(c)
        visit(start)
        return out[::-1]
    def number(self, cell: str) -> float:
        v = self.values.get(cell, 0.0)
        if isinstance(v, str):
            if v.startswith("#"): raise SheetError(f"{cell} has {v}")
            raise SheetError(f"{cell} is text")
        return v
    def recalc(self, cell: str) -> None:
        try: todo = self.order(cell)
        except CycleError as e:
            for c in set(e.path): self.values[c] = e.code
            print("cycle", e); return
        for c in todo:
            f = self.raw[c]; self.evals += 1
            if isinstance(f, Formula):
                try: self.values[c] = f.evaluate(self.number)
                except SheetError as e: self.values[c] = e.code; print(f"  {c}: {e}" + (f" (from {type(e.__cause__).__name__})" if e.__cause__ else ""))
            else:
                try: self.values[c] = float(f)
                except ValueError: self.values[c] = f
    def show(self, area: str) -> str:
        rows: dict[int, list[str]] = {}
        for c in expand(area):
            v = self[c]; rows.setdefault(int(CELL.fullmatch(c)[2]), []).append(f"{v:>8.2f}" if isinstance(v, float) else f"{v:>8}")
        return "\n".join(f"{r:>2} " + " ".join(cells) for r, cells in rows.items())
s = Sheet()
for cell, text in [("A1", "3"), ("A2", "4.5"), ("A3", "=A1+A2*2"), ("B1", "=SUM(A1:A3)"), ("B2", "=AVG(A1:A3, 10)/2"), ("B3", "=(B1-B2)*-2"), ("C1", "total"), ("C2", "=C1+1"), ("C3", "=A1/(A2-4.5)"), ("D1", "=COUNT(A1:C3)")]: s[cell] = text
print(s.show("A1:D3"), s.evals)
s["A1"] = "10"; print(s.show("A1:B3"), s.evals, sep="\n")
s["A1"] = "=B3+1"; print(s["A1"], s["B3"]); s["A1"] = "1"; print(s.show("A1:D3")); s["E9"] = "=FOO(1)"; s["E9"] = "=1 2"; s["E9"] = "=(1"; s["E9"] = "="
try: s["a1"] = "x"
except KeyError as e: print("bad cell", e, "a1" in s, "A1" in s)
print(col("AZ"), col_name(703), list(expand("Z1:AB2")), deque(expand("A1:C1"), 2))
