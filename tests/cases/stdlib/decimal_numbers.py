"""decimal: Decimal, contexts, signals, rounding and formatting."""
import decimal
import math
from decimal import (ROUND_05UP, ROUND_CEILING, ROUND_DOWN, ROUND_FLOOR, ROUND_HALF_DOWN, ROUND_HALF_EVEN, ROUND_HALF_UP, ROUND_UP,
                     Context, Decimal, DivisionByZero, Inexact, InvalidOperation, getcontext, localcontext, setcontext)
from fractions import Fraction
from typing import Any, Union

CENT = Decimal("0.01")


class Account:
    def __init__(self, name: str, balance: Decimal = Decimal("0.00")) -> None:
        self.name = name
        self.balance = balance

    def add(self, amount: Union[Decimal, int, str]) -> Decimal:
        self.balance += Decimal(amount)
        return self.balance

    def interest(self, percent: Decimal, years: int) -> Decimal:
        return (self.balance * (1 + percent / 100) ** years - self.balance).quantize(CENT, rounding=ROUND_HALF_UP)


# -- making them
print(Decimal("1.10"), repr(Decimal("-0")), Decimal(5), Decimal(0.1), Decimal((1, (3, 1, 4), -2)), Decimal(), Decimal(True))
print([Decimal(s) for s in (" 12.50 ", "1_000", "1e3", ".5", "5.", "1E-9", "0.000001", "0.0000001", "inf", "-Infinity", "nan", "sNaN7")])
print(Decimal("123456789012345678901234567890.123456789"), Decimal("1" * 40) * 3, Decimal.from_float(0.5))
for bad in ("", "x", "1..2", "1e", "--1"):
    try:
        print(Decimal(bad))
    except InvalidOperation as e:
        print(repr(bad), type(e).__name__, e, repr(e))

# -- arithmetic
a, b = Decimal("7.30"), Decimal("-2.5")
print(a + b, a - b, a * b, a / b, a // b, a % b, a ** 2, a ** -1, -a, +b, abs(b), divmod(a, 2))
print(a + 1, 1 + a, 10 - a, a * 3, 3 * a, 1 / a, a / 3, 100 // a, 100 % a, 2 ** Decimal("0.5"), Decimal(2) ** Decimal("0.5"))
print(Decimal("0.1") + Decimal("0.2") == Decimal("0.3"), 0.1 + 0.2 == 0.3, Decimal(1) / 3 * 3)
print(sum([Decimal("1.1")] * 3), sum((Decimal(n) for n in range(4)), Decimal("0.0")), max(a, b), min([a, b, Decimal(0)]))
total = Decimal(0)
for n in range(1, 40):
    total += Decimal(1) / n
    total *= Decimal("1.01")
    total -= n
print(total)
account = Account("Ann")
account.add("100.10")
account.add(5)
print(account.add(Decimal("0.90")), account.interest(Decimal("3.5"), 10), Account("Bob").balance)

# -- comparing, hashing, converting
print(a > b, a == Decimal("7.3"), a < 7, a >= 7.25, a == 7.3, Decimal("0.5") == 0.5, Decimal("0.5") == Fraction(1, 2), a != "7.30")
print(hash(Decimal("2.0")) == hash(2), hash(Decimal("0.5")) == hash(0.5), {Decimal("1.0"): "one"}[Decimal(1)], len({Decimal("1"), Decimal("1.00")}))
print(int(a), int(b), float(a), bool(Decimal("0.00")), round(a), round(Decimal("2.5")), round(a, 1), round(Decimal("1234.5"), -2))
print(math.floor(b), math.ceil(b), math.trunc(b), math.sqrt(Decimal(2)), str(a) + "!", sorted([a, b, Decimal(3)]))
print(a.as_tuple(), a.as_integer_ratio(), a.adjusted(), Decimal("1E+5").to_eng_string(), Decimal("12E+4").to_eng_string())
sign, digits, exponent = b.as_tuple()
print(sign, digits, exponent, b.as_tuple().exponent, Decimal(b.as_tuple()) == b)

# -- rounding
for mode in (ROUND_UP, ROUND_DOWN, ROUND_CEILING, ROUND_FLOOR, ROUND_HALF_UP, ROUND_HALF_DOWN, ROUND_HALF_EVEN, ROUND_05UP):
    print(f"{mode:16}", *(Decimal(s).quantize(Decimal("0.1"), rounding=mode) for s in ("1.25", "1.35", "-1.25", "1.01", "-1.99")),
          Decimal("-2.5").to_integral_value(mode))
print(Decimal("100").normalize(), Decimal("1.500").normalize(), Decimal("3.14159").quantize(CENT), Decimal(2).sqrt(), Decimal("6.25").sqrt())
print(Decimal(1).exp(), Decimal(10).ln(), Decimal(1000).log10(), Decimal(2).log10(), Decimal("1.5").fma(2, 3))

# -- contexts
with localcontext() as ctx:
    ctx.prec = 50
    print(Decimal(1) / 7, getcontext().prec)
    ctx.prec += 5
    ctx.rounding = ROUND_DOWN
    print(Decimal(2).sqrt(), ctx)
print(getcontext().prec, Decimal(1) / 7)
with localcontext(prec=4, rounding=ROUND_UP):
    print(Decimal(1) / 3, +Decimal("2.71828"), Decimal("2.71828"))
small = Context(prec=3, rounding=ROUND_FLOOR)
print(small.divide(1, 3), small.create_decimal("1.23456"), small.sqrt(2), small.power(2, 20), small.prec, small.rounding, small)
with localcontext() as ctx:
    ctx.traps[DivisionByZero] = False
    ctx.traps[Inexact] = True
    print(Decimal(1) / 0, ctx.flags[DivisionByZero], ctx.flags[Inexact])
    try:
        print(Decimal(1) / 3)
    except Inexact as e:
        print("inexact", e)
    ctx.clear_flags()
    print(ctx.flags[DivisionByZero])
try:
    getcontext().prec = 0
except ValueError as e:
    print(e)

# -- errors
for what, action in (("1/0", lambda: Decimal(1) / 0), ("0/0", lambda: Decimal(0) / Decimal(0)), ("sqrt", lambda: Decimal(-1).sqrt()),
                     ("quantize", lambda: Decimal("1e30").quantize(CENT)), ("overflow", lambda: Decimal(10) ** 1000000)):
    try:
        print(what, action())
    except ZeroDivisionError as e:
        print(what, "ZeroDivisionError", type(e).__name__, e)
    except ArithmeticError as e:
        print(what, type(e).__name__, e, isinstance(e, decimal.DecimalException))
nan = Decimal("nan")
print(nan == nan, nan.is_nan(), nan + 1, Decimal("inf") > 10 ** 9, Decimal("inf") - 1, max(Decimal(1), Decimal(2)), nan.max(3))
try:
    print(nan < 1)
except InvalidOperation as e:
    print("nan", e)
mixed: list[Any] = [Decimal("1.5"), 2, 0.5]
try:
    print(mixed[0] * mixed[1], mixed[0] > mixed[2], mixed[0].quantize(Decimal(1)), mixed[0] + mixed[2])
except TypeError as e:
    print(e)

# -- formatting
price = Decimal("-1234567.891")
print(f"{price:,.2f}|{price:.0f}|{price:e}|{price:.3E}|{price:+g}|{price:>20}|{price:<15,}|{price:020,.1f}|{price:.1%}|{price!r}")
print("%s %.2f %d" % (price, price, price), "{:.2f} {:>8}".format(Decimal("2.675"), Decimal("1.10")), format(Decimal("0.000"), "+.1f"))
print(f"{Decimal('Infinity'):>10} {Decimal('nan'):+} {Decimal('1E+3'):f} {Decimal('1E-8'):f} {Decimal('0.5'):.0f} {Decimal('1.5'):.0f}")
try:
    print(f"{price:d}")
except ValueError as e:
    print(e)


def pi() -> Decimal:
    """Many digits of pi, from the recipes of the documentation."""
    getcontext().prec += 2
    three = Decimal(3)
    last, t, s, n, na, d, da = Decimal(0), three, Decimal(3), 1, 0, 0, 24
    while s != last:
        last = s
        n, na = n + na, na + 8
        d, da = d + da, da + 32
        t = (t * n) / d
        s += t
    getcontext().prec -= 2
    return +s


setcontext(Context(prec=60))
print(pi())
