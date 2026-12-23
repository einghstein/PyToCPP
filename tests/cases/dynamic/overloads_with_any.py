"""Library functions whose result type depends on the argument, called with dynamic values."""
import itertools
import math
import statistics
from collections import Counter, deque
from datetime import date, datetime, timedelta
from fractions import Fraction


def total(xs):
    return sum(xs)


def average(xs):
    return sum(xs) / len(xs) if xs else None


def summary(xs, s):
    return sum(xs), len(xs), len(s & set(range(3))), max(xs), min(xs), abs(xs[0]), round(xs[1], 1)


def products(xs, ys):
    return math.prod(xs), math.sumprod(xs, ys), statistics.mean(xs), statistics.median(ys), math.fsum(xs)


def spread(xs):
    return statistics.variance(xs), statistics.quantiles(xs, n=4), list(itertools.accumulate(xs))


def shift(day, amount):
    return day - amount


def scale(a, b):
    return a * b, a / b, a // b


box = {
    "ints": [4, 1, 7],
    "floats": [1.5, 2.25, 0.5],
    "mixed": [1, 2.5, 3],
    "set": {1, 5},
    "week": timedelta(days=7),
    "hour": timedelta(hours=1),
    "day": date(2024, 3, 1),
    "other": date(2024, 2, 1),
    "stamp": datetime(2024, 3, 1, 12, 30),
    "half": Fraction(1, 2),
    "two": 2,
    "text": "banana",
    "bools": [True, False, True],
}
for name in ("ints", "floats", "mixed", "bools"):
    print(name, total(box[name]), average(box[name]))
print(sum(box["ints"], 10), sum(box["floats"], 1), sum(box["ints"], 0.5))
for name in ("ints", "floats", "mixed"):
    print(summary(box[name], box["set"]))
    print(products(box[name], box["ints"]))
    print(spread(box[name]))
print(shift(box["day"], box["week"]), shift(box["day"], box["other"]), shift(box["stamp"], box["hour"]))
print(date(2024, 3, 1) - box["week"], date(2024, 3, 1) - box["other"], timedelta(days=1) + box["day"])
print(scale(box["week"], box["two"]), timedelta(days=1) / box["hour"], timedelta(days=1) / box["two"])
print(scale(box["half"], box["two"]), scale(Fraction(3, 4), box["half"]), Fraction(1, 4) + box["floats"][0])
print(Counter(box["text"]).most_common(2), deque(box["ints"], maxlen=2), sorted(box["text"])[:3])
print(list(map(str, box["ints"])), dict(zip(box["text"], box["ints"])), list(enumerate(box["floats"])))
count = sum(1 for x in box["mixed"] if x > 1)
best = max(box["mixed"], key=lambda v: -v)
print(count + 1, best, pow(box["two"], 3), divmod(box["ints"][2], box["two"]))
