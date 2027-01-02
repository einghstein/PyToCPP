"""Saving and loading with pickle."""
import io, os, pickle, tempfile
from dataclasses import dataclass, field
from enum import Enum, IntEnum
from typing import Any, NamedTuple, Optional
class Color(Enum):
    RED = 1
    BLUE = "b"
class Level(IntEnum):
    LOW = 1
    HIGH = 2
class Pos(NamedTuple):
    x: int
    y: float
@dataclass
class Item:
    name: str
    price: float = 1.5
    tags: list[str] = field(default_factory=list)
class Player:
    count = 0
    def __init__(self, name: str, pos: Pos) -> None:
        Player.count += 1
        self.name = name
        self.pos = pos
        self.items: dict[str, Item] = {}
        self.scores: list[int] = []
        self.friend: Optional["Player"] = None
        self.color = Color.RED
        self.__secret = 7
        self.grid = [[0, 1], [2, 3]]
    def secret(self) -> int: return self.__secret
    def add(self, item: Item) -> "Player":
        self.items[item.name] = item
        return self
class Boss(Player):
    def __init__(self, name: str) -> None:
        super().__init__(name, Pos(9, 9.5))
        self.level = Level.HIGH
        self.seen = {1, 2, 3}
class Cache:
    def __init__(self) -> None:
        self.data = {"a": 1}
        self.hits = 5
    def __getstate__(self) -> dict[str, Any]:
        return {"data": self.data}
    def __setstate__(self, state: dict[str, Any]) -> None:
        self.data = state["data"]
        self.hits = -1
plain = {"a": [1, 2.5, None, True, (1, "x"), {3}, b"q"], 2: "é" * 300, "big": list(range(300)), "neg": [-1, -300, 70000, 2**40, -2**62], (): (1, 2, 3, 4), "fs": frozenset([1]), "ba": bytearray(b"z")}
back = pickle.loads(pickle.dumps(plain)); print(back == plain, back["a"], back["neg"], len(back["big"]), back["fs"], back["ba"])
p = Player("ann", Pos(1, 2.5)); p.add(Item("sword", 9.0, ["sharp"])); p.scores += [3, 4]; b = Boss("bob"); p.friend = b; b.friend = p
n = Player.count
q = pickle.loads(pickle.dumps(p))
print(type(q).__name__, q.name, q.pos, q.pos.x, q.items, q.scores, q.color is Color.RED, q.secret(), q.grid, Player.count == n)
print(q is not p, q.friend.friend is q, type(q.friend) is Boss, q.friend.level, q.friend.seen, isinstance(q.friend, Player))
q.scores.append(5); q.add(Item("x")); q.grid[1].append(9); print(q.scores, p.scores, sorted(q.items), q.grid, p.grid)
c = pickle.loads(pickle.dumps(Cache())); print(c.data, c.hits)
shared = [1]; two = pickle.loads(pickle.dumps([shared, shared])); two[0].append(2); print(two)
loop: list[Any] = [1]; loop.append(loop); l2 = pickle.loads(pickle.dumps(loop)); print(l2[1] is l2, l2)
path = os.path.join(tempfile.mkdtemp(), "save.pkl")
with open(path, "wb") as f:
    pickle.dump([p, b], f); pickle.dump("second", f, protocol=pickle.HIGHEST_PROTOCOL)
with open(path, "rb") as f:
    team = pickle.load(f); print([t.name for t in team], team[0].friend is team[1], pickle.load(f))
    try: pickle.load(f)
    except EOFError as e: print("EOFError", e)
buf = io.BytesIO(); pickle.dump({"k": Color.BLUE}, buf); buf.seek(0); print(pickle.load(buf))
for proto in range(6): print(proto, pickle.loads(pickle.dumps([1, "a", (2, 3), {"k": 1.5}, None, True, b"x"], proto)), end=" ")
print()
for bad in (b"", b"garbage", b"\x80\x04]"):
    try: pickle.loads(bad)
    except Exception as e: print(type(e).__name__)
try: pickle.dumps(lambda: 1)
except Exception as e: print("cannot", type(e).__name__)
print(pickle.loads(b"\x80\x04\x95\x0f\x00\x00\x00\x00\x00\x00\x00}\x94(\x8c\x01aK\x01\x8c\x01b]\x94u."))
