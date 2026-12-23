import sys

class Node:
    __slots__ = ("key", "left", "right")
    def __init__(self, key):
        self.key = key
        self.left = None
        self.right = None

class Tree:
    def __init__(self, items=()):
        self.root = None
        self.n = 0
        for i in items:
            self.add(i)
    def add(self, key):
        self.n += 1
        if self.root is None:
            self.root = Node(key)
            return
        cur = self.root
        while True:
            side = "left" if key < cur.key else "right"
            nxt = getattr(cur, side)
            if nxt is None:
                setattr(cur, side, Node(key))
                return
            cur = nxt
    def __iter__(self):
        def walk(n):
            if n:
                yield from walk(n.left)
                yield n.key
                yield from walk(n.right)
        return walk(self.root)
    def height(self):
        def h(n):
            return 0 if n is None else 1 + max(h(n.left), h(n.right))
        return h(self.root)

class Err(Exception):
    def __init__(self, code, msg="bad"):
        super().__init__(f"{code}: {msg}")
        self.code = code

t = Tree([5, 2, 8, 1, 9, 3])
print(list(t), t.height(), t.n, 8 in t)
w = Tree(["pear", "apple", "fig"])
print(list(w))
def risky(n):
    try:
        if n == 0:
            raise Err(404, "missing")
        if n == 1:
            return [1, 2][n + 5]
        if n == 2:
            return {}["k"]
        return 10 // (n - 3)
    except (IndexError, KeyError) as e:
        return f"{type(e).__name__}: {e}"
    except ZeroDivisionError as e:
        raise RuntimeError("wrapped") from e
    finally:
        print("done", n)
for i in range(5):
    try:
        print(risky(i))
    except Err as e:
        print("Err", e, e.code, e.args)
    except RuntimeError as e:
        print(repr(e), repr(e.__cause__))
data = [[0] * 3] * 2
data[0][1] = 7
print(data, data[0] is data[1])
x = [3, 1, 2]
y = x
x += [0]
x.sort(reverse=True)
print(y, x[::-1], x[-2:], y is x, -7 // 2, -7 % 3, 7 / 2, 2 ** -1, 10 ** 3, 1e100, 1 / 3)
print("err", file=sys.stderr)
sys.exit(3)
