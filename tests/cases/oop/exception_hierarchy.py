class ShopError(Exception):
    pass


class OutOfStock(ShopError):
    def __init__(self, item: str, wanted: int, have: int) -> None:
        super().__init__(f"{item}: wanted {wanted}, have {have}")
        self.item = item
        self.missing = wanted - have


class UnknownItem(ShopError, KeyError):
    pass


class PaymentError(ShopError):
    code: int = 402

    def __str__(self) -> str:
        return f"payment failed [{self.code}]"


stock: dict[str, int] = {"apple": 5, "pear": 0}


def buy(item: str, qty: int, cash: int) -> int:
    if item not in stock:
        raise UnknownItem(item)
    if stock[item] < qty:
        raise OutOfStock(item, qty, stock[item])
    if cash < qty * 3:
        raise PaymentError()
    stock[item] -= qty
    return cash - qty * 3


for order in [("apple", 2, 10), ("pear", 1, 10), ("kiwi", 1, 10), ("apple", 3, 1), ("apple", 3, 9)]:
    try:
        print("change", buy(*order))
    except OutOfStock as e:
        print("out:", e, e.item, e.missing)
    except KeyError as e:
        print("unknown:", e, isinstance(e, ShopError))
    except ShopError as e:
        print(type(e).__name__, e)
print(stock)
try:
    try:
        buy("pear", 2, 0)
    except ShopError as e:
        raise RuntimeError("order aborted") from e
except RuntimeError as e:
    print(e, "|", e.__cause__)
