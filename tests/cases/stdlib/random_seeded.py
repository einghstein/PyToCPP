import random

random.seed(12345)
print([random.randint(1, 6) for _ in range(12)])
print(random.random(), random.random())
print(random.uniform(-5, 5))
print(random.randrange(100), random.randrange(10, 20, 3))
colors = ["red", "green", "blue", "yellow"]
print(random.choice(colors), random.choice("abcdef"))
deck = list(range(15))
random.shuffle(deck)
print(deck)
print(random.sample(range(100), 8))
print(random.sample(colors, 2))
print(random.choices(colors, k=5))
print(random.choices(colors, weights=[10, 1, 1, 0], k=6))
print(random.gauss(0, 1), random.getrandbits(32))

rng = random.Random(7)
other = random.Random(7)
print([rng.randint(0, 1000) for _ in range(5)])
print([other.randint(0, 1000) for _ in range(5)])
wins = 0
for _ in range(10000):
    x, y = rng.random(), rng.random()
    if x * x + y * y <= 1.0:
        wins += 1
print(wins, 4 * wins / 10000)
random.seed(12345)
print(random.randint(1, 6), random.randint(1, 6))
