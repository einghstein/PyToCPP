import operator


def power(a, b):
    return a ** b


OPS = {
    "+": operator.add,
    "-": lambda a, b: a - b,
    "*": operator.mul,
    "/": lambda a, b: a / b,
    "^": power,
    "%": operator.mod,
    "//": operator.floordiv,
}


def calc(a, op, b):
    fn = OPS.get(op)
    if fn is None:
        return f"unknown op {op}"
    try:
        return fn(a, b)
    except ZeroDivisionError:
        return "division by zero"


for op in ["+", "-", "*", "/", "^", "%", "//", "?"]:
    print(op, calc(17, op, 5), calc(-7, op, 2), calc(1, op, 0))

handlers = [str.upper, str.lower, str.swapcase, len, lambda s: s[::-1]]
for h in handlers:
    print(h("Hello World"))

state = {"n": 0}


def inc():
    state["n"] += 1


def double():
    state["n"] *= 2


program = [inc, inc, double, inc, double, double]
for step in program:
    step()
    print(step.__name__, state["n"])
