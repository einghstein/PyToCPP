from collections import OrderedDict

od = OrderedDict()
for key in ["b", "a", "c", "d"]:
    od[key] = ord(key)
print(list(od.items()))
od.move_to_end("b")
print(list(od))
od.move_to_end("d", last=False)
print(list(od))
print(od.popitem(), list(od))
print(od.popitem(last=False), list(od))
od["a"] = 1
print(list(od.keys()), list(od.values()))


class LRU:
    def __init__(self, size):
        self.size = size
        self.data = OrderedDict()

    def get(self, key):
        if key not in self.data:
            return None
        self.data.move_to_end(key)
        return self.data[key]

    def put(self, key, value):
        self.data[key] = value
        self.data.move_to_end(key)
        if len(self.data) > self.size:
            old, _ = self.data.popitem(last=False)
            print("evicted", old)


c = LRU(2)
c.put(1, "one")
c.put(2, "two")
print(c.get(1))
c.put(3, "three")
print(c.get(2), c.get(3), list(c.data))
x = OrderedDict([("p", 1), ("q", 2)])
y = OrderedDict([("q", 2), ("p", 1)])
print(x == y, x == dict(y), "p" in x)
