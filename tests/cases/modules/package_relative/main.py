import shop
from shop import Cart, find
from shop.reports.receipt import receipt
from shop.reports import money

print(shop.__version__)
cart = Cart()
for sku, qty in [("T1", 2), ("M1", 1), ("T1", 1), ("C1", 3)]:
    print(cart.add(sku, qty).name, qty, money.dollars(cart.total()))
try:
    cart.add("Z9")
except KeyError as e:
    print("unknown sku", e)
print(receipt(cart))
print(find("C1"), shop.Product("X", "x", 1) == shop.Product("X", "x", 1))
