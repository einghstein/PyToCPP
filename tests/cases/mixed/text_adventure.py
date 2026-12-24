"""Text adventure: parser with match statements, world model, save games as JSON."""
import json
import random
import sys
from typing import NamedTuple

class Pos(NamedTuple):
    x: int
    y: int
    def step(self, d):
        dx, dy = DIRS[d]
        return self._replace(x=self.x + dx, y=self.y + dy)

DIRS = {"north": (0, -1), "south": (0, 1), "east": (1, 0), "west": (-1, 0)}
SHORT = {d[0]: d for d in DIRS}
MAP = """\
#######
#..k#.#
#.#.D.#
#.#.#g#
#s..#.#
#######""".splitlines()

class Item:
    def __init__(self, name, weight=1, **props):
        self.name, self.weight, self.props = name, weight, props
    def __repr__(self): return f"<{self.name}>"
    def use(self, game): return f"Nothing happens with the {self.name}."

class Key(Item):
    def use(self, game):
        for d in DIRS:
            p = game.pos.step(d)
            if game.tile(p) == "D":
                game.opened.add(p)
                return f"The door to the {d} is open."
        return "There is no door here."

class Sword(Item):
    def use(self, game):
        near = [m for m in game.monsters if abs(m["x"] - game.pos.x) + abs(m["y"] - game.pos.y) <= 1]
        if not near: return "You swing at the air."
        m = min(near, key=lambda m: m["hp"])
        dmg = game.rng.randint(*self.props.get("damage", (1, 3)))
        m["hp"] -= dmg
        if m["hp"] <= 0:
            game.monsters.remove(m)
            game.score += 10
            return f"You hit for {dmg}. The {m['name']} dies!"
        return f"You hit the {m['name']} for {dmg} ({m['hp']} left)."

class GameOver(Exception): pass

class Game:
    LIMIT = 5
    def __init__(self, rows=MAP, seed=1):
        self.rows, self.rng = rows, random.Random(seed)
        self.items, self.monsters, self.bag = {}, [], []
        self.opened, self.seen = set(), set()
        self.score = self.turn = 0
        for y, row in enumerate(rows):
            for x, c in enumerate(row):
                match c:
                    case "s": self.pos = Pos(x, y)
                    case "k": self.items[Pos(x, y)] = Key("key")
                    case "g": self.monsters.append({"name": "goblin", "x": x, "y": y, "hp": 4})
        self.items[Pos(5, 1)] = Item("crown", 3, value=50)
        self.items[Pos(1, 1)] = Sword("sword", 2, damage=(2, 3))
    def tile(self, p):
        c = self.rows[p.y][p.x]
        return "." if p in self.opened or c in "ksg" else c
    def look(self):
        exits = [d for d in DIRS if self.tile(self.pos.step(d)) == "."]
        text = f"You are at {tuple(self.pos)}. Exits: {', '.join(exits) or 'none'}."
        if item := self.items.get(self.pos): text += f" You see a {item.name}."
        for m in self.monsters:
            if abs(m["x"] - self.pos.x) + abs(m["y"] - self.pos.y) == 1: text += f" A {m['name']} snarls!"
        return text
    def do(self, line):
        self.turn += 1
        match line.lower().split():
            case []: return "Say something."
            case ["go", d] | [d] if d in DIRS or d in SHORT:
                d = SHORT.get(d, d)
                p = self.pos.step(d)
                match self.tile(p):
                    case "#": return "A wall."
                    case "D": return "The door is locked."
                if any((m["x"], m["y"]) == p for m in self.monsters): return "Something blocks the way."
                self.pos = p; self.seen.add(p)
                return self.look()
            case ["go", *rest]: return f"Go where? Not {' '.join(rest) or 'nowhere'}."
            case ["take" | "get"]:
                if self.pos not in self.items: return "Nothing to take."
                if sum(i.weight for i in self.bag) + self.items[self.pos].weight > self.LIMIT: return "Too heavy."
                item = self.items.pop(self.pos); self.bag.append(item)
                self.score += item.props.get("value", 1)
                return f"Taken: {item!r}"
            case ["use", name]:
                found = next((i for i in self.bag if i.name == name), None)
                return found.use(self) if found else f"You have no {name}."
            case ["drop", name] if any(i.name == name for i in self.bag):
                i = next(k for k, it in enumerate(self.bag) if it.name == name)
                self.items[self.pos] = self.bag.pop(i)
                return "Dropped."
            case ["i" | "inventory"]: return f"{self.bag} ({sum(i.weight for i in self.bag)}/{self.LIMIT})"
            case ["save"]: return self.save()
            case ["quit", code]: raise GameOver(int(code))
            case ["quit"]: raise GameOver
            case [verb, *args]: return f"I don't know how to {verb}{' ' + repr(args) if args else ''}."
    def save(self):
        return json.dumps({"pos": self.pos, "bag": [i.name for i in self.bag], "opened": sorted(self.opened),
                           "monsters": self.monsters, "score": self.score, "seen": len(self.seen)}, sort_keys=True)

SCRIPT = """look around

n
n
n
get
i
go east
e
take
s
e
use key
e
use sword
s
use sword
use sword
n
n
get
drop sword
take
inventory
save
go up north
drop hat
quit x
quit 3"""

def main():
    g = Game()
    print(g.look())
    for line in SCRIPT.split("\n"):
        try: print(f"> {line}\n{g.do(line)}")
        except GameOver as e:
            print("Bye!", e.args, g.score, g.turn); break
        except ValueError as e: print("What?", e)
    state = json.loads(g.save())
    print(type(state["pos"]).__name__, state["pos"], state["bag"], Pos(*state["pos"]) == g.pos, len(state))
    return 0
if __name__ == "__main__": sys.exit(main())
