# expect-error: replace\(\) cannot set 'total': it is declared with init=False
from dataclasses import dataclass, field, replace


@dataclass
class Bill:
    price: int
    total: int = field(init=False, default=0)


print(replace(Bill(1), total=5))
