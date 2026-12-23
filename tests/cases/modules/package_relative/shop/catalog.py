from dataclasses import dataclass


@dataclass
class Product:
    sku: str
    name: str
    cents: int


PRODUCTS: list[Product] = [
    Product("T1", "tea", 350),
    Product("C1", "coffee", 725),
    Product("M1", "mug", 1200),
]


def find(sku: str) -> Product:
    for product in PRODUCTS:
        if product.sku == sku:
            return product
    raise KeyError(sku)
