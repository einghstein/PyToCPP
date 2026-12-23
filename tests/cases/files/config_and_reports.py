import json
import os
import sys
from dataclasses import dataclass


@dataclass
class Item:
    name: str
    price: float
    stock: int = 0


class Store:
    def __init__(self, path):
        self.path = path
        self.items = {}
        self.log = None

    def load(self):
        with open(self.path) as f:
            header = f.readline().strip().split(",")
            for row in f:
                record = dict(zip(header, row.strip().split(",")))
                self.items[record["name"]] = Item(record["name"], float(record["price"]), int(record["stock"]))
        return self

    def save(self):
        with open(self.path, "w") as f:
            print("name", "price", "stock", sep=",", file=f)
            for item in self.items.values():
                print(item.name, item.price, item.stock, sep=",", file=f)


base = f"/tmp/pytocpp_store_{os.getpid()}"
os.makedirs(base, exist_ok=True)
csv = os.path.join(base, "items.csv")
with open(csv, "w") as f:
    f.write("name,price,stock\nbolt,0.25,100\nnut,0.1,250\n")
store = Store(csv).load()
print(store.items)
store.items["gear"] = Item("gear", 12.5, 3)
store.items["bolt"].stock -= 40
store.save()
print(open(csv).read())

settings = {"name": "demo", "sizes": [1, 2.5, None], "nested": {"on": True, "text": "š"}}
config = os.path.join(base, "config.json")
with open(config, "w") as f:
    json.dump(settings, f, indent=2, sort_keys=True)
with open(config) as f:
    loaded = json.load(f)
print(loaded == settings, loaded["nested"]["text"], loaded["sizes"])
json.dump({"a": [1, 2]}, sys.stdout)
print()


def numbers(path):
    with open(path) as f:
        for line in f:
            yield int(line)


data = os.path.join(base, "n.txt")
with open(data, "w") as f:
    f.writelines(f"{i * i}\n" for i in range(1000))
print(sum(numbers(data)), max(numbers(data)), sorted(os.listdir(base)))

keep = open(os.path.join(base, "log.txt"), "w")
keep.write("never closed")
keep.flush()
print(open(keep.name).read())
handles = [keep, None]
for h in handles:
    if h is not None:
        h.close()
        print("closed", h.closed)
for name in os.listdir(base):
    os.remove(os.path.join(base, name))
os.rmdir(base)

for stream in (sys.stdout, sys.stdout):
    print("to a stream variable", 1, file=stream)
out = sys.stdout
print("again", "%d%%" % 5, len("%s-%s" % (1, "b")), file=out)
