inventory = {}


def add(sku, name, qty, price, tags=()):
    if sku in inventory:
        inventory[sku]["qty"] += qty
    else:
        inventory[sku] = {"name": name, "qty": qty, "price": price, "tags": list(tags)}


def remove(sku, qty):
    item = inventory.get(sku)
    if not item:
        return f"unknown {sku}"
    if item["qty"] < qty:
        return f"short {qty - item['qty']}"
    item["qty"] -= qty
    if item["qty"] == 0:
        del inventory[sku]
        return "sold out"
    return "ok"


def value(tag=None):
    return sum(i["qty"] * i["price"] for i in inventory.values() if tag is None or tag in i["tags"])


add("A1", "apple", 100, 0.25, ["fruit", "fresh"])
add("B2", "bread", 20, 2.5, ["fresh"])
add("C3", "cola", 48, 1.1)
add("A1", "ignored", 50, 9.99)
add("D4", "dates", 5, 4.0, ("fruit",))
print(len(inventory), value(), value("fruit"), value("fresh"), value("none"))
for sku, qty in [("B2", 5), ("D4", 5), ("D4", 1), ("C3", 100), ("Z9", 1), ("A1", 149)]:
    print(sku, qty, remove(sku, qty))
print(f"{'sku':<4}|{'name':^8}|{'qty':>4}|{'price':>7}")
for sku, item in sorted(inventory.items(), key=lambda kv: kv[1]["name"]):
    print(f"{sku:<4}|{item['name']:^8}|{item['qty']:>4}|{item['price']:>7.2f}")
print(f"total value {value():.2f}")
low = [s for s, i in inventory.items() if i["qty"] < 20]
print("restock:", low)
print(inventory["C3"])
