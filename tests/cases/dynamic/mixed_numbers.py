"""Ints and floats in one variable: every operation and comparison, also with the largest numbers."""
values = [0, 1, -3, 7, 2 ** 53 + 1, -2 ** 62, True, 0.0, -0.0, 0.1, 2.5, -7.25, 1e300, float("inf"), float("nan"), 9007199254740993.0]


def attempt(f):
    try:
        return f()
    except (ZeroDivisionError, OverflowError, TypeError) as e:
        return type(e).__name__ + ": " + str(e)


for a in values:
    for b in values:
        big = type(a) is int and type(b) is int and max(abs(a), abs(b)) > 2 ** 40
        row = [a < b, a <= b, a > b, a >= b, a == b, a != b, attempt(lambda: a / b)]
        if not big:
            c = d = e = a
            c += b
            d -= b
            e *= b
            row += [a + b, a - b, a * b, c, d, e, attempt(lambda: a // b), attempt(lambda: a % b)]
        if abs(b) < 100 and (type(a) is float or abs(a) < 100) and (a >= 0 or b == int(b)):
            row.append(attempt(lambda: a ** b))
        print(repr(a), repr(b), row)
print([abs(v) for v in values], [abs(v - 3) for v in values], abs(values[5] + 1))
box = {"life": 3, "speed": 1.5, "long name of a key": 2, "ž": 1, "": 4}
for _ in range(3):
    box["life"] -= 1
    box["speed"] += box["life"]
    box["life"] *= 1.5
    box["long name of a key"] += 1
    box["ž"] += 0.5
    box[""] -= 1
print(box, {k: type(v).__name__ for k, v in box.items()})
text = "long name of a key"
text += "!"
print(text, "long name of a key", box["long name of a key"], "long name of a key" in box)
for bad in ("x", None, [1]):
    print(attempt(lambda: box["life"] + bad), attempt(lambda: box["life"] < bad), attempt(lambda: box["life"] / bad))
