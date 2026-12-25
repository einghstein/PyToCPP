"""x.a += f(), x[i] += f(): what is read when."""


class Item:
    def __init__(self, value: int) -> None:
        self._value = value
        self.count = value
        self.words = ["w"]
        self.loose = 1.5

    @property
    def value(self) -> int:
        print("get", self._value)
        return self._value

    @value.setter
    def value(self, new: int) -> None:
        print("set", new)
        self._value = new


class Pair:
    def __init__(self) -> None:
        self.data = {"a": 1}

    def __getitem__(self, key: str) -> int:
        print("getitem", key)
        return self.data[key]

    def __setitem__(self, key: str, value: int) -> None:
        print("setitem", key, value)
        self.data[key] = value

    def __delitem__(self, key: str) -> None:
        print("delitem", key)
        del self.data[key]


class Owner:
    def __init__(self) -> None:
        self.item = Item(10)
        self.items = [1, 2, 3]
        self.table = {"x": 1, "y": 2}
        self.pair = Pair()
        self.names = ["n"]

    def renew(self, result: int) -> int:
        self.item = Item(100)
        self.items = [50, 60, 70]
        self.table = {"x": 500}
        self.pair = Pair()
        return result

    def key(self) -> str:
        self.renew(0)
        return "x"

    def bump(self) -> int:
        self.item._value += 7
        self.item.count += 7
        self.items[0] += 7
        self.table["x"] += 7
        self.pair.data["a"] += 7
        return 1000

    def show(self, *more: object) -> None:
        print(self.item._value, self.item.count, self.items, self.table, self.pair.data, *more)

    def run(self) -> None:
        self.item.value += self.bump()
        self.show()
        self.item.count += self.bump()
        self.show()
        self.items[0] += self.bump()
        self.show()
        self.table["x"] += self.bump()
        self.show()
        self.pair["a"] += self.bump()
        self.show()

        old = self.item
        old.count += self.renew(1)
        self.show(old.count)
        old = self.item
        self.item.count += self.renew(1)
        self.show(old.count)
        old = self.item
        self.item.value += self.renew(1)
        self.show(old._value)
        items = self.items
        self.items[self.renew(1)] += 5
        self.show(items)
        items = self.items
        self.items[2] += self.renew(5)
        self.show(items)
        items = self.items
        self.items[self.renew(2)] = 9
        self.show(items)
        items = self.items
        del self.items[self.renew(2)]
        self.show(items)
        items = self.items
        self.items[self.renew(1):] = [4]
        self.show(items)
        items = self.items
        print(self.items[self.renew(1):], items)
        table = self.table
        self.table[self.key()] = 77
        self.show(table)
        table = self.table
        self.table[self.key()] += 77
        self.show(table)
        table = self.table
        del self.table[self.key()]
        self.show(table)
        pair = self.pair
        pair.data["x"] = 5
        self.pair[self.key()] += 1
        self.show(pair.data)
        pair = self.pair
        self.pair[self.key()] = 3
        self.show(pair.data)
        pair = self.pair
        pair.data["x"] = 5
        del self.pair[self.key()]
        self.show(pair.data)
        words = self.item.words
        self.item.words += [str(self.renew(3))]
        print(words, self.item.words)
        loose = self.item
        self.item.loose += self.renew(3)
        print(loose.loose, self.item.loose)
        names = self.names
        self.names[self.renew(0)] += "m" + str(self.renew(4))
        print(names)


Owner().run()
