# expect-stderr: skip
# This one differs from python3 on purpose: py2cpp integers are 64 bits and
# overflow raises OverflowError. Catching it keeps the outputs comparable.
def checked_power(base: int, exp: int) -> str:
    try:
        value: int = 1
        for _ in range(exp):
            value *= base
        if value > 9223372036854775807 or value < -9223372036854775808:
            raise OverflowError("too big")
        return str(value)
    except OverflowError:
        return "overflow"


for base, exp in [(2, 10), (2, 62), (2, 63), (3, 39), (3, 40), (-2, 63), (10, 18), (10, 19)]:
    print(base, exp, checked_power(base, exp))
biggest: int = 9223372036854775807
print(biggest, biggest - 1, -biggest - 1)
try:
    bumped: int = biggest + 1
    if bumped > 9223372036854775807:
        raise OverflowError
    print(bumped)
except OverflowError:
    print("addition overflowed")
