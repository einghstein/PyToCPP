"""Caves of Cobalt: a turn-based dungeon crawler for the terminal.

    dungeon.py                    play: type a command and press Enter
    dungeon.py --demo             watch the computer play
    dungeon.py --seed 7           always the same caves
    dungeon.py --demo --plain     print every frame below the last one, without colours

Find the Cobalt Orb on the lowest level.  Commands: w a s d (or 5d to walk five steps),
u 2 (use item 2), x 2 (drop it), > (take the stairs), . (wait), save, load, help, quit.
"""
import csv
import functools
import heapq
import json
import os
import random
import re
import sys
import time
from collections import Counter, deque
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path

WIDTH, HEIGHT = 60, 18
LAST_DEPTH = 5
SIGHT = 7
DIRECTIONS = {"w": (0, -1), "s": (0, 1), "a": (-1, 0), "d": (1, 0)}
COLOURS = {"red": 31, "green": 32, "yellow": 33, "blue": 34, "magenta": 35, "cyan": 36,
           "white": 37, "grey": 90}


class Tile(Enum):
    WALL = "#"
    FLOOR = "."
    DOOR = "+"
    WATER = "~"
    STAIRS = ">"

    @property
    def walkable(self):
        return self not in (Tile.WALL, Tile.WATER)

    @property
    def transparent(self):
        return self not in (Tile.WALL, Tile.DOOR)


@dataclass(frozen=True)
class Rect:
    x: int
    y: int
    w: int
    h: int

    @property
    def center(self):
        return self.x + self.w // 2, self.y + self.h // 2

    def touches(self, other):
        return (self.x <= other.x + other.w and other.x <= self.x + self.w
                and self.y <= other.y + other.h and other.y <= self.y + self.h)

    def cells(self):
        for y in range(self.y, self.y + self.h):
            for x in range(self.x, self.x + self.w):
                yield x, y


def distance(a, b):
    return max(abs(a[0] - b[0]), abs(a[1] - b[1]))


def line(start, end):
    """Bresenham: every cell between two points, both included."""
    x0, y0 = start
    x1, y1 = end
    dx, dy = abs(x1 - x0), -abs(y1 - y0)
    sx = 1 if x0 < x1 else -1
    sy = 1 if y0 < y1 else -1
    error = dx + dy
    while True:
        yield x0, y0
        if (x0, y0) == (x1, y1):
            return
        doubled = 2 * error
        if doubled >= dy:
            error += dy
            x0 += sx
        if doubled <= dx:
            error += dx
            y0 += sy


# ---- items --------------------------------------------------------------------
def action(verb):
    """Decorates Item.use: announces it and counts it."""
    def decorate(method):
        @functools.wraps(method)
        def wrapper(self, game):
            game.say(f"You {verb} the {self.name}.", "cyan")
            game.stats[verb] += 1
            return method(self, game)
        return wrapper
    return decorate


class Item:
    symbol, colour = "?", "white"

    def __init__(self, name):
        self.name = name

    def use(self, game):
        """Returns True when the item is used up."""
        raise NotImplementedError

    def to_dict(self):
        return {"type": type(self).__name__, "name": self.name}

    def __str__(self):
        return self.name


class Potion(Item):
    symbol, colour = "!", "red"

    def __init__(self, power=12):
        super().__init__(f"potion of healing ({power})")
        self.power = power

    @action("drink")
    def use(self, game):
        healed = game.player.heal(self.power)
        game.say(f"You feel better: +{healed} health." if healed else "Nothing happens.")
        return True

    def to_dict(self):
        return {**super().to_dict(), "power": self.power}


class Gear(Item):
    slot = "nothing"

    def __init__(self, name, bonus):
        super().__init__(f"{name} +{bonus}")
        self.base_name = name
        self.bonus = bonus

    @action("put on")
    def use(self, game):
        old = game.player.gear.get(self.slot)
        game.player.gear[self.slot] = self
        if old is not None:
            game.player.pack.append(old)
        return True

    def to_dict(self):
        return {"type": type(self).__name__, "name": self.base_name, "bonus": self.bonus}


class Weapon(Gear):
    symbol, colour, slot = "/", "cyan", "weapon"


class Armour(Gear):
    symbol, colour, slot = "[", "blue", "armour"


class FireScroll(Item):
    symbol, colour = "?", "yellow"

    def __init__(self, damage=9):
        super().__init__("scroll of fire")
        self.damage = damage

    @action("read")
    def use(self, game):
        targets = [m for m in game.level.monsters if m.pos in game.level.visible]
        if not targets:
            game.say("Flames lick the empty walls.", "yellow")
        for monster in sorted(targets, key=lambda m: distance(m.pos, game.player.pos))[:3]:
            game.damage(monster, self.damage, "The fire")
        return True


class TeleportScroll(Item):
    symbol, colour = "?", "magenta"

    def __init__(self):
        super().__init__("scroll of teleportation")

    @action("read")
    def use(self, game):
        game.player.pos = game.level.random_floor(game.rng)
        return True


class Gold(Item):
    symbol, colour = "$", "yellow"

    def __init__(self, amount):
        super().__init__(f"{amount} gold")
        self.amount = amount


class Orb(Item):
    symbol, colour = "*", "blue"

    def __init__(self):
        super().__init__("Cobalt Orb")


def item_from_dict(data):
    kind = data["type"]
    if kind == "Potion":
        return Potion(data["power"])
    if kind == "Weapon":
        return Weapon(data["name"], data["bonus"])
    if kind == "Armour":
        return Armour(data["name"], data["bonus"])
    makers = {"FireScroll": FireScroll, "TeleportScroll": TeleportScroll}
    return makers[kind]()


# ---- creatures ----------------------------------------------------------------
class Actor:
    symbol, colour = "@", "white"

    def __init__(self, name, pos, hp, attack, defence):
        self.name = name
        self.pos = pos
        self.hp = self.max_hp = hp
        self.attack = attack
        self.defence = defence

    @property
    def alive(self):
        return self.hp > 0

    def heal(self, amount):
        before = self.hp
        self.hp = min(self.max_hp, self.hp + amount)
        return self.hp - before

    def __repr__(self):
        return f"{type(self).__name__}({self.name!r}, {self.hp}/{self.max_hp}, at {self.pos})"


class Player(Actor):
    def __init__(self, pos):
        super().__init__("you", pos, 30, 5, 1)
        self.level = 1
        self.xp = 0
        self.gold = 0
        self.pack = []
        self.gear = {}

    @property
    def power(self):
        weapon = self.gear.get("weapon")
        return self.attack + (weapon.bonus if weapon else 0)

    @property
    def protection(self):
        armour = self.gear.get("armour")
        return self.defence + (armour.bonus if armour else 0)

    def gain(self, xp):
        """Returns the number of levels gained."""
        self.xp += xp
        gained = 0
        while self.xp >= self.level * 20:
            self.xp -= self.level * 20
            self.level += 1
            self.max_hp += 6
            self.hp = self.max_hp
            self.attack += 1
            self.defence += self.level % 2
            gained += 1
        return gained


class Monster(Actor):
    stats = ("monster", 1, 1, 0, 1)

    def __init__(self, pos, depth=1):
        name, hp, attack, defence, xp = self.stats
        super().__init__(name, pos, hp + depth * 2, attack + depth // 2, defence)
        self.xp = xp + depth
        self.awake = False

    def act(self, game):
        if not self.awake:
            if self.pos not in game.level.visible or game.rng.random() < 0.2:
                return
            self.awake = True
            game.say(f"The {self.name} notices you.", "grey")
        self.hunt(game)

    def hunt(self, game):
        if distance(self.pos, game.player.pos) <= 1:
            game.strike(self, game.player)
        else:
            self.step_towards(game, game.player.pos)

    def step_towards(self, game, goal):
        path = game.level.path(self.pos, goal)
        if len(path) > 1 and not game.occupied(path[0]):
            self.pos = path[0]


class Rat(Monster):
    symbol, colour = "r", "yellow"
    stats = ("rat", 3, 2, 0, 2)

    def hunt(self, game):
        if game.rng.random() < 0.3:
            options = [p for p in game.level.neighbours(self.pos) if not game.occupied(p)]
            if options:
                self.pos = game.rng.choice(options)
            return
        super().hunt(game)


class Goblin(Monster):
    symbol, colour = "g", "green"
    stats = ("goblin", 6, 3, 1, 5)


class Archer(Monster):
    symbol, colour = "a", "magenta"
    stats = ("archer", 5, 3, 0, 6)

    def hunt(self, game):
        away = distance(self.pos, game.player.pos)
        if 1 < away <= SIGHT and self.pos in game.level.visible:
            if game.rng.random() < 0.6:
                game.strike(self, game.player, "shoots")
            return
        super().hunt(game)


class Troll(Monster):
    symbol, colour = "T", "red"
    stats = ("troll", 16, 6, 2, 14)

    def hunt(self, game):
        if self.heal(1):
            game.stats["troll healing"] += 1
        if game.turn % 2 == 0:
            super().hunt(game)


class Ghost(Monster):
    symbol, colour = "G", "white"
    stats = ("ghost", 7, 4, 3, 10)

    def step_towards(self, game, goal):
        """Ghosts ignore walls."""
        dx = (goal[0] > self.pos[0]) - (goal[0] < self.pos[0])
        dy = (goal[1] > self.pos[1]) - (goal[1] < self.pos[1])
        target = self.pos[0] + dx, self.pos[1] + dy
        if not game.occupied(target):
            self.pos = target


SPAWNS = [(Rat, 1, 8), (Goblin, 1, 6), (Archer, 2, 4), (Ghost, 3, 3), (Troll, 3, 3)]


# ---- the map --------------------------------------------------------------------
class Level:
    def __init__(self, depth, rng):
        self.depth = depth
        self.grid = [[Tile.WALL] * WIDTH for _ in range(HEIGHT)]
        self.rooms = []
        self.monsters = []
        self.items = {}
        self.seen = set()
        self.visible = set()
        self.dig(rng)
        self.populate(rng)

    def __getitem__(self, pos):
        x, y = pos
        return self.grid[y][x]

    def __setitem__(self, pos, tile):
        x, y = pos
        self.grid[y][x] = tile

    def __contains__(self, pos):
        x, y = pos
        return 0 <= x < WIDTH and 0 <= y < HEIGHT

    def dig(self, rng):
        for _ in range(60):
            w, h = rng.randint(5, 12), rng.randint(3, 6)
            room = Rect(rng.randint(1, WIDTH - w - 2), rng.randint(1, HEIGHT - h - 2), w, h)
            if any(room.touches(other) for other in self.rooms):
                continue
            for cell in room.cells():
                self[cell] = Tile.FLOOR
            if self.rooms:
                self.corridor(self.rooms[-1].center, room.center, rng)
            self.rooms.append(room)
        for room in self.rooms[1:-1]:
            if room.w >= 7 and room.h >= 5 and rng.random() < 0.7:  # never blocks a doorway
                cx, cy = room.center
                for x, y in ((cx, cy), (cx + 1, cy), (cx - 1, cy), (cx, cy + 1)):
                    self[x, y] = Tile.WATER
        if self.depth < LAST_DEPTH:
            self[self.rooms[-1].center] = Tile.STAIRS
        self.add_doors(rng)

    def corridor(self, start, end, rng):
        (x0, y0), (x1, y1) = start, end
        corner = (x1, y0) if rng.random() < 0.5 else (x0, y1)
        for a, b in ((start, corner), (corner, end)):
            for cell in line(a, b):
                if self[cell] is Tile.WALL:
                    self[cell] = Tile.FLOOR

    def add_doors(self, rng):
        for room in self.rooms:
            for x in range(room.x, room.x + room.w):
                for y in (room.y - 1, room.y + room.h):
                    sides = self[x - 1, y], self[x + 1, y]
                    if self[x, y] is Tile.FLOOR and all(s is Tile.WALL for s in sides):
                        if rng.random() < 0.4:
                            self[x, y] = Tile.DOOR

    def populate(self, rng):
        kinds = [(cls, weight) for cls, depth, weight in SPAWNS if depth <= self.depth]
        classes = [cls for cls, _ in kinds]
        weights = [weight for _, weight in kinds]
        for room in self.rooms[1:]:
            for _ in range(rng.randint(0, 1 + self.depth // 2)):
                pos = self.free_cell(room, rng)
                if pos is not None:
                    maker = rng.choices(classes, weights)[0]
                    self.monsters.append(maker(pos, self.depth))
            if rng.random() < 0.75:
                pos = self.free_cell(room, rng)
                if pos is not None:
                    self.items[pos] = self.random_item(rng)
        if self.depth == LAST_DEPTH:
            self.items[self.rooms[-1].center] = Orb()

    def free_cell(self, room, rng):
        taken = {m.pos for m in self.monsters} | set(self.items)
        cells = [c for c in room.cells() if self[c] is Tile.FLOOR and c not in taken]
        return rng.choice(cells) if cells else None

    def random_item(self, rng):
        roll = rng.random()
        if roll < 0.40:
            return Potion(rng.randint(8, 14) + self.depth)
        if roll < 0.60:
            return Gold(rng.randint(5, 20) * self.depth)
        if roll < 0.70:
            return Weapon(rng.choice(["dagger", "sword", "axe"]), rng.randint(1, 1 + self.depth))
        if roll < 0.80:
            return Armour(rng.choice(["cap", "shield", "mail"]), rng.randint(1, 1 + self.depth // 2))
        return FireScroll(8 + self.depth) if roll < 0.93 else TeleportScroll()

    def random_floor(self, rng):
        while True:
            pos = rng.randrange(WIDTH), rng.randrange(HEIGHT)
            if self[pos] is Tile.FLOOR and all(m.pos != pos for m in self.monsters):
                return pos

    def neighbours(self, pos):
        x, y = pos
        for dx, dy in DIRECTIONS.values():
            cell = x + dx, y + dy
            if cell in self and self[cell].walkable:
                yield cell

    def path(self, start, goal):
        """A*: the cells after start, up to and including the goal."""
        frontier = [(0, 0, start)]
        came_from = {start: None}
        cost = {start: 0}
        ticket = 0
        while frontier:
            _, _, current = heapq.heappop(frontier)
            if current == goal:
                break
            for cell in self.neighbours(current):
                new_cost = cost[current] + (2 if self[cell] is Tile.DOOR else 1)
                if cell not in cost or new_cost < cost[cell]:
                    cost[cell] = new_cost
                    ticket += 1
                    guess = abs(cell[0] - goal[0]) + abs(cell[1] - goal[1])
                    heapq.heappush(frontier, (new_cost + guess, ticket, cell))
                    came_from[cell] = current
        if goal not in came_from:
            return []
        path = []
        step = goal
        while step != start:
            path.append(step)
            step = came_from[step]
        return path[::-1]

    def nearest(self, start, wanted):
        """Breadth-first search for the first cell that satisfies wanted()."""
        queue = deque([start])
        reached = {start}
        while queue:
            cell = queue.popleft()
            if cell != start and wanted(cell):
                return cell
            for other in self.neighbours(cell):
                if other not in reached:
                    reached.add(other)
                    queue.append(other)
        return None

    def look(self, origin):
        """Updates what is visible from origin."""
        self.visible = {origin}
        x, y = origin
        edge = [(x + i, y + j) for i in range(-SIGHT, SIGHT + 1) for j in range(-SIGHT, SIGHT + 1)
                if max(abs(i), abs(j)) == SIGHT]
        for target in edge:
            for cell in line(origin, target):
                if cell not in self or distance(origin, cell) > SIGHT:
                    break
                self.visible.add(cell)
                if cell != origin and not self[cell].transparent:
                    break
        self.seen |= self.visible


# ---- the game -------------------------------------------------------------------
class GameOver(Exception):
    def __init__(self, reason, won=False):
        super().__init__(reason)
        self.reason = reason
        self.won = won


def takes_turn(method):
    """A command that returns True lets the monsters move."""
    @functools.wraps(method)
    def wrapper(self, match):
        if method(self, match):
            self.end_turn()
            return True
        return False
    return wrapper


class Game:
    def __init__(self, seed):
        self.seed = seed
        self.rng = random.Random(seed)
        self.turn = 0
        self.stats = Counter()
        self.messages = deque(maxlen=5)
        self.player = Player((0, 0))
        self.level = None
        self.save_file = Path("dungeon_save.json")
        self.commands = [
            (re.compile(r"(\d*)([wasd])"), self.walk),
            (re.compile(r"(?:u|use)\s*(\d+)"), self.use_item),
            (re.compile(r"(?:x|drop)\s*(\d+)"), self.drop_item),
            (re.compile(r">|down"), self.descend),
            (re.compile(r"\.|wait"), self.wait),
            (re.compile(r"save"), self.save),
            (re.compile(r"load"), self.load),
            (re.compile(r"help|\?"), self.help),
            (re.compile(r"q|quit"), self.quit),
        ]
        self.enter(1)
        self.say("Welcome to the Caves of Cobalt. Type help for the commands.")

    def enter(self, depth):
        self.level = Level(depth, self.rng)
        self.player.pos = self.level.rooms[0].center
        self.level.look(self.player.pos)

    def say(self, text, colour="white"):
        self.messages.append((self.turn, text, colour))

    # -- rules --
    def occupied(self, pos):
        return pos == self.player.pos or self.monster_at(pos) is not None

    def monster_at(self, pos):
        return next((m for m in self.level.monsters if m.pos == pos), None)

    def strike(self, attacker, target, verb="hits"):
        power = attacker.power if isinstance(attacker, Player) else attacker.attack
        shield = target.protection if isinstance(target, Player) else target.defence
        roll = self.rng.randint(1, 20)
        if roll == 1:
            self.say(f"{attacker.name.capitalize()} missed.", "grey")
            return
        amount = max(1, power - shield + self.rng.randint(-1, 2))
        if roll == 20:
            amount *= 2
            self.stats["critical hits"] += 1
        if attacker is self.player:
            self.damage(target, amount, "You")
        else:
            self.say(f"The {attacker.name} {verb} you for {amount}.", "red")
            self.stats["damage taken"] += amount
            target.hp -= amount
            if not target.alive:
                raise GameOver(f"killed by a {attacker.name} on level {self.level.depth}")

    def damage(self, monster, amount, source):
        monster.hp -= amount
        monster.awake = True
        self.stats["damage dealt"] += amount
        if monster.alive:
            self.say(f"{source} hit the {monster.name} for {amount} ({monster.hp} left).")
            return
        self.say(f"{source} killed the {monster.name}!", "green")
        self.stats[f"killed {monster.name}"] += 1
        self.level.monsters.remove(monster)
        gained = self.player.gain(monster.xp)
        if gained:
            self.say(f"You are now level {self.player.level}!", "yellow")

    def pick_up(self):
        item = self.level.items.get(self.player.pos)
        if item is None:
            return
        if isinstance(item, Gold):
            self.player.gold += item.amount
            self.say(f"You find {item.amount} gold.", "yellow")
        elif isinstance(item, Orb):
            raise GameOver("found the Cobalt Orb", won=True)
        elif len(self.player.pack) >= 9:
            self.say("Your pack is full.", "red")
            return
        else:
            self.player.pack.append(item)
            self.say(f"You pick up a {item}.", "cyan")
        del self.level.items[self.player.pos]

    def end_turn(self):
        self.turn += 1
        self.level.look(self.player.pos)
        for monster in list(self.level.monsters):
            if monster.alive:
                monster.act(self)
        if self.turn % 12 == 0:
            self.player.heal(1)

    # -- commands --
    def execute(self, text):
        for pattern, command in self.commands:
            match = pattern.fullmatch(text.strip().lower())
            if match:
                return command(match)
        self.say(f"Unknown command: {text!r}", "red")
        return False

    def walk(self, match):
        steps = int(match.group(1) or 1)
        dx, dy = DIRECTIONS[match.group(2)]
        for number in range(min(steps, 50)):
            x, y = self.player.pos
            target = x + dx, y + dy
            monster = self.monster_at(target)
            if monster is not None:
                if number == 0:
                    self.strike(self.player, monster)
                    self.end_turn()
                return True
            if not self.level[target].walkable:
                if number == 0:
                    self.say("The way is blocked.", "grey")
                return number > 0
            self.player.pos = target
            self.stats["steps"] += 1
            self.pick_up()
            self.end_turn()
        return True

    def chosen(self, match):
        index = int(match.group(1)) - 1
        try:
            if index < 0:
                raise IndexError
            return self.player.pack[index]
        except IndexError:
            self.say(f"You have no item {index + 1}.", "red")
            return None

    @takes_turn
    def use_item(self, match):
        item = self.chosen(match)
        if item is None:
            return False
        if item.use(self):
            self.player.pack.remove(item)
        return True

    @takes_turn
    def drop_item(self, match):
        item = self.chosen(match)
        if item is None or self.player.pos in self.level.items:
            return False
        self.player.pack.remove(item)
        self.level.items[self.player.pos] = item
        self.say(f"You drop the {item}.")
        return True

    @takes_turn
    def wait(self, match):
        self.stats["waited"] += 1
        return True

    def descend(self, match):
        if self.level[self.player.pos] is not Tile.STAIRS:
            self.say("There are no stairs here.", "red")
            return False
        self.enter(self.level.depth + 1)
        self.say(f"You climb down to level {self.level.depth}.", "magenta")
        return True

    def help(self, match):
        self.say("w a s d move, 5d walks 5 steps, u 1 uses item 1, x 1 drops it,")
        self.say("> takes the stairs, . waits, save, load, quit")
        return False

    def quit(self, match):
        raise GameOver("gave up")

    # -- saving --
    def save(self, match):
        p = self.player
        state = {
            "seed": self.seed, "depth": self.level.depth, "turn": self.turn,
            "player": {"hp": p.hp, "max_hp": p.max_hp, "attack": p.attack, "defence": p.defence,
                       "level": p.level, "xp": p.xp, "gold": p.gold,
                       "pack": [i.to_dict() for i in p.pack],
                       "gear": {slot: i.to_dict() for slot, i in p.gear.items()}},
            "stats": dict(self.stats),
        }
        with open(self.save_file, "w") as f:
            json.dump(state, f, indent=2, sort_keys=True)
        self.say(f"Saved. Loading puts you at the start of level {self.level.depth}.", "green")
        return False

    def load(self, match):
        try:
            state = json.loads(self.save_file.read_text())
        except FileNotFoundError:
            self.say("There is no saved game.", "red")
            return False
        except json.JSONDecodeError as e:
            self.say(f"The saved game is damaged: {e.msg}", "red")
            return False
        self.seed = state["seed"]
        self.rng = random.Random(self.seed * 1000 + state["depth"])
        data = state["player"]
        p = self.player = Player((0, 0))
        for name in ("hp", "max_hp", "attack", "defence", "level", "xp", "gold"):
            setattr(p, name, data[name])
        p.pack = [item_from_dict(d) for d in data["pack"]]
        p.gear = {slot: item_from_dict(d) for slot, d in data["gear"].items()}
        self.turn = state["turn"]
        self.stats = Counter(state["stats"])
        self.enter(state["depth"])
        self.say("Game loaded.", "green")
        return False


# ---- drawing ----------------------------------------------------------------------
class Screen:
    def __init__(self, plain=False):
        self.plain = plain
        self.frames = 0

    def paint(self, text, colour, bold=False):
        if self.plain or not text.strip():
            return text
        return f"\x1b[{'1;' if bold else ''}{COLOURS[colour]}m{text}\x1b[0m"

    def cell(self, game, pos):
        level = game.level
        if pos == game.player.pos:
            return self.paint("@", "white", True)
        if pos in level.visible:
            monster = game.monster_at(pos)
            if monster:
                return self.paint(monster.symbol, monster.colour, bold=True)
            if pos in level.items:
                item = level.items[pos]
                return self.paint(item.symbol, item.colour, True)
            colour = {Tile.WATER: "blue", Tile.DOOR: "yellow", Tile.STAIRS: "green"}
            return self.paint(level[pos].value, colour.get(level[pos], "white"))
        return self.paint(level[pos].value, "grey") if pos in level.seen else " "

    def bar(self, value, most, width=16):
        full = round(width * max(value, 0) / most)
        colour = "green" if value * 2 > most else "yellow" if value * 4 > most else "red"
        return self.paint("=" * full, colour) + "-" * (width - full)

    def panel(self, game):
        p = game.player
        lines = [
            f"Level {game.level.depth}/{LAST_DEPTH}   turn {game.turn}",
            f"[{self.bar(p.hp, p.max_hp)}] {p.hp}/{p.max_hp}",
            f"attack {p.power}  defence {p.protection}",
            f"rank {p.level}  xp {p.xp}/{p.level * 20}  gold {p.gold}",
            "",
        ]
        lines += [f"{slot}: {item}" for slot, item in sorted(p.gear.items())]
        lines += [f"{i}. {item}" for i, item in enumerate(p.pack, 1)]
        return lines

    def draw(self, game):
        self.frames += 1
        side = self.panel(game)
        rows = []
        for y in range(HEIGHT):
            row = "".join(self.cell(game, (x, y)) for x in range(WIDTH))
            extra = side[y] if y < len(side) else ""
            rows.append(f"{row}  {extra}".rstrip())
        for turn, text, colour in game.messages:
            rows.append(self.paint(f"{turn:>4}: {text}", colour))
        rows += [""] * (HEIGHT + 5 - len(rows))
        if self.plain:
            print(f"--- frame {self.frames} ---")
            print("\n".join(rows))
        else:
            print("\x1b[H" + "\n".join(row + "\x1b[K" for row in rows), flush=True)


# ---- the computer player ------------------------------------------------------------
class Bot:
    def __init__(self, game):
        self.game = game

    def item_number(self, *kinds):
        for number, item in enumerate(self.game.player.pack, 1):
            if isinstance(item, kinds):
                return number
        return None

    def better_gear(self):
        gear = self.game.player.gear
        for number, item in enumerate(self.game.player.pack, 1):
            if isinstance(item, Gear):
                worn = gear.get(item.slot)
                if worn is None or worn.bonus < item.bonus:
                    return number
        return None

    def towards(self, goal):
        path = self.game.level.path(self.game.player.pos, goal)
        if not path:
            return "."
        x, y = self.game.player.pos
        step = path[0][0] - x, path[0][1] - y
        return next(key for key, move in DIRECTIONS.items() if move == step)

    def decide(self):
        game, player, level = self.game, self.game.player, self.game.level
        foes = [m for m in level.monsters if m.pos in level.visible]
        if player.hp < player.max_hp * 0.4:
            potion = self.item_number(Potion)
            if potion:
                return f"u {potion}"
            if foes and (scroll := self.item_number(TeleportScroll)):
                return f"use {scroll}"
        if len(foes) >= 2 and (scroll := self.item_number(FireScroll)):
            return f"u{scroll}"
        if (number := self.better_gear()) is not None:
            return f"u {number}"
        if foes:
            foe = min(foes, key=lambda m: (distance(m.pos, player.pos), m.hp))
            near = [p for p in level.neighbours(foe.pos)]
            return self.towards(foe.pos) if near else "."
        room_left = len(player.pack) < 9
        loot = [pos for pos, item in level.items.items()
                if pos in level.seen and (room_left or isinstance(item, (Gold, Orb)))]
        if loot:
            goal = min(loot, key=lambda pos: (distance(pos, player.pos), pos))
            if level.path(player.pos, goal):
                return self.towards(goal)
        if player.hp < player.max_hp * 0.6 and game.turn % 400 != 399:
            return "."
        unknown = level.nearest(player.pos, lambda c: any(
            n not in level.seen for n in ((c[0] + 1, c[1]), (c[0] - 1, c[1]), (c[0], c[1] + 1), (c[0], c[1] - 1))
            if n in level))
        if unknown:
            return self.towards(unknown)
        if level[player.pos] is Tile.STAIRS:
            return ">"
        stairs = level.nearest(player.pos, lambda c: level[c] is Tile.STAIRS)
        return self.towards(stairs) if stairs else "."


# ---- high scores ----------------------------------------------------------------------
@dataclass(order=True)
class Score:
    points: int
    name: str = field(compare=False)
    depth: int = field(compare=False)
    result: str = field(compare=False, default="")


class ScoreTable:
    FIELDS = ["points", "name", "depth", "result"]

    def __init__(self, path, size=5):
        self.path = Path(path)
        self.size = size
        self.scores = []
        if self.path.exists():
            with self.path.open(newline="") as f:
                for row in csv.DictReader(f):
                    self.scores.append(Score(int(row["points"]), row["name"], int(row["depth"]), row["result"]))

    def add(self, score):
        self.scores.append(score)
        self.scores = sorted(self.scores, reverse=True)[:self.size]
        with self.path.open("w", newline="") as f:
            writer = csv.DictWriter(f, self.FIELDS)
            writer.writeheader()
            for s in self.scores:
                writer.writerow({name: getattr(s, name) for name in self.FIELDS})
        return score in self.scores

    def show(self):
        print("Best runs:")
        for place, s in enumerate(self.scores, 1):
            print(f"{place:>2}. {s.points:>6}  {s.name:<8} level {s.depth}  {s.result}")


# ---- starting it -------------------------------------------------------------------------
@dataclass
class Options:
    seed: int = 0
    demo: bool = False
    plain: bool = False
    quiet: bool = False
    turns: int = 3000
    delay: float = 0.05
    scores: str = ""


def parse_options(arguments):
    options = Options(seed=random.randrange(1_000_000))
    words = iter(arguments)
    for word in words:
        name = word.lstrip("-").replace("-", "_")
        if name in ("demo", "plain", "quiet"):
            setattr(options, name, True)
        elif name in ("seed", "turns"):
            setattr(options, name, int(next(words)))
        elif name == "delay":
            options.delay = float(next(words))
        elif name == "scores":
            options.scores = next(words)
        elif name in ("h", "help"):
            print(__doc__.strip())
            sys.exit(0)
        else:
            sys.exit(f"unknown option: {word}")
    return options


def play(game, options):
    """Runs the game until it ends; returns the reason."""
    screen = Screen(options.plain)
    bot = Bot(game) if options.demo else None
    if not options.plain and not options.quiet:
        print("\x1b[2J", end="")
    try:
        while game.turn < options.turns:
            if not options.quiet:
                screen.draw(game)
            if bot:
                game.execute(bot.decide())
                if not options.plain and not options.quiet:
                    time.sleep(options.delay)
            else:
                game.execute(input("> "))
    except GameOver as over:
        if not options.quiet:
            screen.draw(game)
        return over
    except EOFError:
        return GameOver("walked away")
    return GameOver("ran out of time")


def main():
    options = parse_options(sys.argv[1:])
    game = Game(options.seed)
    end = play(game, options)
    player = game.player
    points = player.gold + game.level.depth * 50 + player.level * 25 + (1000 if end.won else 0)
    print()
    print("*** You win! ***" if end.won else "*** Game over ***", f"You {end.reason}." if end.won else end)
    print(f"seed {game.seed}, {game.turn} turns, {points} points")
    for name, count in sorted(game.stats.items(), key=lambda kv: (-kv[1], kv[0])):
        print(f"  {name:<16}{count:>6}")
    if options.scores:
        table = ScoreTable(options.scores)
        best = table.add(Score(points, "bot" if options.demo else os.environ.get("USER", "you")[:8],
                               game.level.depth, "won" if end.won else "lost"))
        table.show()
        print("A new entry in the table!" if best else "Not good enough for the table.")
    return 0 if end.won else 1


if __name__ == "__main__":
    sys.exit(main())
