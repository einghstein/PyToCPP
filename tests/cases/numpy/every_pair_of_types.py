"""Every pair of types with every operator."""
import numpy as np
# every pair of types with every operator
rs = np.random.RandomState(2)
types = [np.bool_, np.int8, np.int16, np.int32, np.int64, np.uint8, np.uint16, np.uint32, np.uint64, np.float32, np.float64]
def make(t, n):
    v = rs.randint(-4, 9, n)
    if t in (np.float32, np.float64):
        return (v / 2 * rs.choice([1, 1, 3.3])).astype(t)
    if t in (np.uint8, np.uint16, np.uint32, np.uint64):
        return np.abs(v * int(rs.choice([1, 1, 31]))).astype(t)
    return (v * int(rs.choice([1, 1, 15]))).astype(t)
ops = {
    "+": lambda a, b: a + b, "-": lambda a, b: a - b, "*": lambda a, b: a * b, "/": lambda a, b: a / b, "//": lambda a, b: a // b,
    "%": lambda a, b: a % b, "**": lambda a, b: a ** b, "&": lambda a, b: a & b, "|": lambda a, b: a | b, "^": lambda a, b: a ^ b,
    "<<": lambda a, b: a << b, ">>": lambda a, b: a >> b, "==": lambda a, b: a == b, "!=": lambda a, b: a != b, "<": lambda a, b: a < b,
    "<=": lambda a, b: a <= b, ">": lambda a, b: a > b, ">=": lambda a, b: a >= b, "max": lambda a, b: np.maximum(a, b),
    "min": lambda a, b: np.minimum(a, b), "fmod": lambda a, b: np.fmod(a, b), "and": lambda a, b: np.logical_and(a, b), "where": lambda a, b: np.where(a, a, b),
    "divmod": lambda a, b: divmod(a, b)[1], "cat": lambda a, b: np.concatenate([a, b]), "dot": lambda a, b: a @ b,
}
def show(name, t, u, f, a, b):
    try:
        r = f(a, b)
        print(name, t.__name__, u.__name__, repr(r))
    except (TypeError, ValueError, OverflowError) as e:
        text = str(e)
        print(name, t.__name__, u.__name__, "float16" if "float16" in text else type(e).__name__.replace("UFuncTypeError", "TypeError").replace("_UFuncNoLoopError", "TypeError").replace("_UFuncBinaryResolutionError", "TypeError").replace("UFuncNoLoopError", "TypeError"))
for t in types:
    for u in types:
        a, b = make(t, 4), make(u, 4)
        for name, f in ops.items():
            small = t in (np.bool_, np.int8, np.uint8) and u in (np.bool_, np.int8, np.uint8)
            show(name, t, u, f, a, b)
            if name in ("+", "*", "//", "<"):
                show(name + " scalar", t, u, f, a, b[0])
                show(name + " scalars", t, u, f, a[1], b[1])
    a = make(t, 4)
    for c in (2, -3, 300, 0.5, True):
        for name in ("+", "*", "-", "//", "%", "/", "<", "==", "**", "&", "max"):
            show(f"{name} {c}", t, t, lambda x, y: ops[name](x, c), a, a)
            show(f"{c} {name}", t, t, lambda x, y: ops[name](c, x), a, a)
