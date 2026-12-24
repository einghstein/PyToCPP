"""Warehouse simulation: PEP 695 generics, event queue, state machine, JSON round trip, reports."""
import heapq, itertools, json, random, sys, textwrap
from collections import OrderedDict, Counter, defaultdict
from dataclasses import dataclass, field, asdict, replace
from enum import Enum, Flag, auto
from functools import partial, wraps, lru_cache
from operator import attrgetter, itemgetter
from typing import Callable, Iterable, Iterator, Self
type Handler = Callable[["Event"], None]
class Stack[T]:
    def __init__(self, *items: T) -> None: self._items: list[T] = [*items]
    def push(self, x: T) -> Self: self._items.append(x); return self
    def pop(self) -> T:
        if not self._items: raise IndexError("empty stack")
        return self._items.pop()
    def __len__(self) -> int: return len(self._items)
    def __iter__(self) -> Iterator[T]: return reversed(self._items)
def first[T](xs: Iterable[T], default: T | None = None) -> T | None:
    for x in xs: return x
    else: return default
class State(Enum):
    NEW = auto(); PICKED = auto(); SHIPPED = auto(); LOST = auto()
    def next(self) -> "State": return {State.NEW: State.PICKED, State.PICKED: State.SHIPPED}.get(self, self)
    @property
    def final(self) -> bool: return self in (State.SHIPPED, State.LOST)
class Care(Flag):
    NONE = 0; FRAGILE = auto(); COLD = auto(); HEAVY = auto(); ALL = FRAGILE | COLD | HEAVY
@dataclass(order=True)
class Event:
    at: float
    seq: int = field(default_factory=itertools.count().__next__)
    kind: str = field(compare=False, default="tick")
    data: dict = field(compare=False, default_factory=dict, repr=False)
@dataclass
class Order:
    id: int
    lines: dict[str, int]
    care: Care = Care.NONE
    state: State = State.NEW
    history: list[tuple[float, str]] = field(default_factory=list)
    _weight: float = field(default=0.0, init=False, repr=False)
    def __post_init__(self) -> None:
        if not self.lines: raise ValueError(f"order {self.id} has no lines")
        self._weight = sum(WEIGHTS[s] * n for s, n in self.lines.items())
        if self._weight > 20: self.care |= Care.HEAVY
    @property
    def weight(self) -> float: return self._weight
    @weight.setter
    def weight(self, w: float) -> None:
        if w < 0: raise ValueError("negative weight")
        self._weight = w
    def advance(self, now: float) -> bool:
        old, self.state = self.state, self.state.next()
        self.history.append((now, self.state.name.lower()))
        return old is not self.state
WEIGHTS = {"bolt": 0.1, "pipe": 4.5, "fan": 7.25}
def logged(prefix: str, /, *, limit: int = 3):
    def deco(fn):
        calls = 0
        @wraps(fn)
        def inner(*args, **kw):
            nonlocal calls
            calls += 1
            if calls <= limit: LOG.append(f"{prefix}{fn.__name__}#{calls}")
            return fn(*args, **kw)
        return inner
    return deco
LOG: list[str] = []
class Sim:
    def __init__(self, seed: int = 0, *, stock: dict[str, int] | None = None) -> None:
        self.rng = random.Random(seed); self.now = 0.0; self.queue: list[Event] = []; self.orders: OrderedDict[int, Order] = OrderedDict()
        self.stock = Counter(stock or {}); self.handlers: defaultdict[str, list[Handler]] = defaultdict(list); self.short: list[tuple[int, str]] = []
        for name in ("order", "work", "restock"): self.on(name, getattr(self, f"do_{name}"))
    def on(self, kind: str, fn: Handler) -> None: self.handlers[kind].append(fn)
    def emit(self, delay: float, kind: str, **data) -> None: heapq.heappush(self.queue, Event(round(self.now + delay, 3), kind=kind, data=data))
    @logged("sim.", limit=2)
    def do_order(self, ev: Event) -> None:
        o = Order(ev.data["id"], ev.data["lines"], care=Care.FRAGILE if "fan" in ev.data["lines"] else Care.NONE)
        self.orders[o.id] = o; self.emit(1.5, "work", id=o.id)
    def do_work(self, ev: Event) -> None:
        o = self.orders[ev.data["id"]]
        if o.state is State.NEW:
            need = {s: n - self.stock[s] for s, n in o.lines.items() if n > self.stock[s]}
            if need:
                self.short.append((o.id, ",".join(sorted(need)))); self.emit(2, "restock", items=need); self.emit(3, "work", id=o.id); return
            self.stock -= Counter(o.lines)
        if o.advance(self.now) and not o.state.final: self.emit(self.rng.uniform(1, 2), "work", id=o.id)
    def do_restock(self, ev: Event) -> None: self.stock.update(ev.data["items"])
    def run(self, until: float = float("inf")) -> int:
        n = 0
        while self.queue and self.queue[0].at <= until:
            ev = heapq.heappop(self.queue); self.now = ev.at; n += 1
            for h in self.handlers.get(ev.kind, ()): h(ev)
        else: self.now = min(until, self.now + 1)
        return n
sim = Sim(42, stock={"bolt": 50, "pipe": 3}); seen: list[str] = []
sim.on("order", lambda ev, out=seen: out.append(f"{ev.at:.1f}:{ev.data['id']}"))
for i, lines in enumerate([{"bolt": 10}, {"pipe": 2, "bolt": 5}, {"fan": 3}, {"pipe": 4}], start=100): sim.emit(i % 100 * 0.75, "order", id=i, lines=lines)
print(sim.run(3), sim.now, sim.run(), round(sim.now, 2), seen, LOG, sim.short, dict(sim.stock))
for o in sorted(sim.orders.values(), key=attrgetter("weight"), reverse=True): print(f"{o.id=} {o.weight:6.2f} {o.care!s:<24} {o.state.name:>8} {[h for _, h in o.history]}", o.state.final)
print(Care.FRAGILE | Care.COLD, Care.ALL & ~Care.COLD, bool(Care.NONE), Care.HEAVY in Care.ALL, [c.name for c in Care], repr(Care(3)))
s = Stack(1, 2).push(3); print(list(s), s.pop(), len(s), first(s), first([], "none"), first(x for x in "abc" if x > "a"))
try: Stack().pop()
except IndexError as e: print("IndexError:", e)
def encode(x):
    if isinstance(x, Enum): return f"{type(x).__name__}.{x.name}" if x.name else x.value
    raise TypeError(f"cannot encode {type(x).__name__}")
text = json.dumps([asdict(o) for o in itertools.islice(sim.orders.values(), 2)], default=encode, sort_keys=True); back = json.loads(text); print(text[:150], len(back), back[1]["lines"]["pipe"], back[0]["history"][0][1])
o = replace(sim.orders[100], id=7, lines={"pipe": 9}); print(o, o.weight, o.history is sim.orders[100].history)
for bad in (lambda: Order(1, {}), lambda: setattr(o, "weight", -1), lambda: Order(2, {"gum": 1})):
    try: bad()
    except (ValueError, KeyError) as e: print(type(e).__name__, e)
    else: print("no error")
@lru_cache(maxsize=None)
def ways(total: int, coins: tuple[int, ...]) -> int:
    if total == 0: return 1
    if total < 0 or not coins: return 0
    head, *tail = coins
    return ways(total - head, coins) + ways(total, tuple(tail))
print(ways(100, (50, 25, 10, 5, 1)), ways.cache_info().misses > 100, {**{"a": 1}, **{"b": 2}} | {"a": 3}, "{a}-{b:>3}".format_map({"a": 1, "b": 2}))
total, half = 0, partial(round, ndigits=1)
while total < 10:
    if (total := total + 3) == 9: continue
    if total > 100: break
else: print("done", total, half(2.25), half(2.35), round(2.5), round(-3.5), 7 // -2, 7 % -2, divmod(-7, 2), int("ff", 16), 0b101 ^ 3, ~5, 1 < 2 < 3 != 4)
print(textwrap.fill("the quick brown fox jumps over the lazy dog", 18, initial_indent="* ", subsequent_indent="  "), *zip("ab", [1, 2], strict=True), sorted([("b", 2), ("a", 2), ("c", 1)], key=itemgetter(1, 0)))
try: list(zip([1], [1, 2], strict=True))
except ValueError as e: print(e)
