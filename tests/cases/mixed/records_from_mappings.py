from dataclasses import dataclass, field, asdict, astuple
@dataclass
class P:
    x: int
@dataclass
class B:
    ps: list
    m: dict
    s: str = "q"
    one: P = None
b = B([P(1), P(2)], {"a": P(3)}, one=P(4))
d = asdict(b)
d["ps"].append(5)
d["m"]["z"] = 1
print(d, b)
e = asdict(B([], {"k": [1, [2]]}))
e["m"]["k"][1].append(3)
print(e)
@dataclass
class Item:
    name: str
    price: float
    qty: int = 1
import json
d = json.loads('[{"name":"a","price":2.5,"qty":4}]')
print([Item(**x) for x in d])
def f(a, b=2, c=3): return a+b+c
for x in d:
    print(Item(**x))
print(f(**json.loads('{"a":1,"c":10}')))
