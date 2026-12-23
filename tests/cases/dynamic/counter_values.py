from collections import Counter


class Game:
    def __init__(self):
        self.stats = Counter()

    def restore(self, box):
        self.stats = Counter(box["stats"])


def bump(game, verb):
    game.stats[verb] += 1


g = Game()
box = [g, 1]
bump(box[0], "a")
bump(g, "b")
bump(g, "b")
for name, count in sorted(g.stats.items(), key=lambda kv: (-kv[1], kv[0])):
    print(f"{name:<4}{count:>3}")
g.restore({"stats": {"x": 2}, "n": 1})
print(g.stats.most_common(1), g.stats["x"] + 1)
amount = box[1]
g.stats["hits"] += amount
g.stats["x"] = amount + 4
for name, count in sorted(g.stats.items(), key=lambda kv: (-kv[1], kv[0])):
    print(name, count * 2)
rows = list(Counter("aab").items())
print(rows, dict(g.stats))
