"""getattr on modules, modules as values, builtins by name."""
import math, operator, random, string
def f(n): return getattr(math, n)
print(getattr(math, "sqrt")(16.0), f("pi"), f("hypot")(3, 4), hasattr(math, "nope"), hasattr(math, "sin"))
for name in ("floor", "ceil", "trunc"): print(name, getattr(math, name)(2.5))
ops = {"+": "add", "-": "sub", "*": "mul"}
print([getattr(operator, n)(6, 3) for n in ops.values()])
try: getattr(math, "zzz")
except AttributeError as e: print(e)
print(getattr(math, "zzz", None), getattr(string, "digits"))
while_names = input
print(getattr(math, "tau" if f("pi") > 3 else "e"))
