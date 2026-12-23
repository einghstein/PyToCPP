stock: dict[str, int] = {"apple": 3, "banana": 0}
keys = stock.keys()
values = stock.values()
items = stock.items()
stock["cherry"] = 5
print(list(keys), list(values), list(items), len(keys))
stock["apple"] = 10
print(list(stock))
del stock["apple"]
stock["apple"] = 1
print(stock)
print("apple" in keys, 5 in values, ("banana", 0) in items)
popped = stock.pop("banana")
print(popped, stock.pop("zzz", -1), stock)
print(stock.popitem(), stock)
stock.update({"date": 2, "cherry": 6})
stock.update(elder=4)
print(stock)
print(stock.get("date"), stock.get("nope"), stock.get("nope", 0), stock.setdefault("fig", 8))
merged = stock | {"date": 100, "grape": 1}
print(merged)
stock |= {"kiwi": 9}
print(stock, list(reversed(stock)))
print({"a": 1, "b": 2} == {"b": 2, "a": 1}, dict.fromkeys("abc", 0))
total: int = 0
for name, count in sorted(stock.items(), key=lambda kv: (kv[1], kv[0])):
    total += count
    print(name, count, total)
stock.clear()
print(stock, len(keys))
