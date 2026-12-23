from ..cart import Cart
from ..catalog import find
from .money import dollars


def receipt(cart: Cart) -> str:
    rows = [f"{find(s).name:<8}x{q:<3}{dollars(find(s).cents * q):>8}" for s, q in cart.lines.items()]
    rows.append(f"{'total':<12}{dollars(cart.total()):>8}")
    return "\n".join(rows)
