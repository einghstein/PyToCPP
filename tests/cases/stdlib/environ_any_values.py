"""Values of any type in os.environ, which only holds text."""
import os
from collections import OrderedDict
def pairs():
    d = OrderedDict([("PX_A", "1"), ("PX_B", None)])
    return d.items()
def fill(items, override):
    for k, v in items:
        if k in os.environ and not override:
            continue
        if v is not None:
            os.environ[k] = v
fill(pairs(), False)
fill([("PX_C", "x"), ("PX_A", "2")], False)
print(os.environ["PX_A"], os.environ.get("PX_B"), os.environ["PX_C"])
for bad in [("PX_D", 3), (4, "x")]:
    try:
        fill([bad], True)
    except TypeError as e:
        print("error", e)
