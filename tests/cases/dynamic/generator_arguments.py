def f(box):
    sep, xs, out = box["sep"], box["xs"], box["out"]
    print(sep.join(str(i) for i in xs), sep.join(map(str, xs)), sep.join(a + b for a, b in zip("ab", "cd")))
    out.extend(i * 2 for i in xs)
    out.extend(reversed(xs))
    out.extend(x for x in range(2))
    out += (c for c in "xy")
    print(out, sep.join(sorted("cab")), sep.join({"k": 1}.keys()))
    s = box["set"]
    s.update(i % 2 for i in xs)
    print(s, box["d"].get("zz", [1]), len(list(enumerate(xs))))
    keep = (i + 1 for i in xs)
    things = [keep, 3]
    print(sum(things[0]), things[1])

f({"sep": "-", "xs": [1, 2, 3], "out": [], "set": {5}, "d": {}, "n": 1})
