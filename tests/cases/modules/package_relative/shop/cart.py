from . import catalog
from .catalog import Product


class Cart:
    def __init__(self) -> None:
        self.lines: dict[str, int] = {}

    def add(self, sku: str, qty: int = 1) -> Product:
        product = catalog.find(sku)
        self.lines[sku] = self.lines.get(sku, 0) + qty
        return product

    def total(self) -> int:
        return sum(catalog.find(s).cents * q for s, q in self.lines.items())
