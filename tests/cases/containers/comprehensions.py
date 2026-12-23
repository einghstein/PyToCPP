squares = [x * x for x in range(10)]
print(squares)
print([x for x in squares if x % 2 == 0 if x > 0])
print(["even" if x % 2 == 0 else "odd" for x in range(5)])
print([(i, j) for i in range(4) for j in range(i)])
print([[j for j in range(i)] for i in range(4)])
print({w: len(w) for w in ["pear", "fig", "banana", "fig"]})
print(sorted({x % 4 for x in range(20)}))
print(sum(x for x in range(101)), max((len(w), w) for w in ["aa", "b", "cc"]))
x = 100
y = [x for x in range(3)]
print(x, y)
n = 4
print([[1 if i == j else 0 for j in range(n)] for i in range(n)])
pairs = [("a", 1), ("b", 2), ("a", 3)]
print({k: v for k, v in pairs})
print({v: k for k, v in pairs})
gen = (c.upper() for c in "hello")
print(next(gen), next(gen), list(gen), list(gen))
print(list(zip(range(5), "abc")), list(enumerate("xy", start=5)))
print(list(map(lambda a, b: a * b, [1, 2, 3], [4, 5, 6])))
print(list(filter(None, [0, 1, "", "a", None, [], [0]])))
