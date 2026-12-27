"""divmod() of fractions, decimals, time spans and objects with __divmod__, typed and as values of any type."""
import decimal
from datetime import timedelta
from decimal import Decimal
from fractions import Fraction
from typing import Any


class Length:
    def __init__(self, inches: int) -> None:
        self.inches = inches

    def __divmod__(self, other: "Length") -> tuple[int, "Length"]:
        return self.inches // other.inches, Length(self.inches % other.inches)

    def __repr__(self) -> str:
        return f"{self.inches} in"


class Clock:
    def __rdivmod__(self, minutes: int) -> tuple[int, int]:
        return minutes // 60, minutes % 60


def show(a: Any, b: Any) -> None:
    for name, f in (("divmod", lambda: divmod(a, b)), ("//", lambda: a // b), ("%", lambda: a % b)):
        try:
            print(name, a, b, f())
        except (ArithmeticError, TypeError) as e:
            print(name, a, b, type(e).__name__, e)


for a, b in ((Decimal(1), 0), (Decimal("7.5"), 2), (-7, Decimal("2.5")), (Decimal(0), Decimal(0)), (Fraction(7, 2), 0), (Fraction(7, 2), Fraction(2, 3)),
             (Fraction(7, 2), Decimal(1)), (5, Fraction(3, 2)), (Fraction(5, 2), 1.5), (timedelta(5), timedelta(2)), (timedelta(1), 2),
             (timedelta(1), timedelta(0)), (3, timedelta(1)), (7, 2), (7.5, 2)):
    show(a, b)
for x, y in [("1", "0"), ("Infinity", "2"), ("2", "Infinity"), ("-1", "0"), ("NaN", "0"), ("Infinity", "Infinity"), ("1E+40", "1"), ("0", "0")]:
    with decimal.localcontext() as c:
        c.clear_flags()
        for signal in (decimal.InvalidOperation, decimal.DivisionByZero):
            c.traps[signal] = False
        print(x, y, divmod(Decimal(x), Decimal(y)), c.flags[decimal.InvalidOperation], c.flags[decimal.DivisionByZero])
feet, rest = divmod(Length(77), Length(12))
print(feet, rest, divmod(Length(30), Length(7)), divmod(135, Clock()))
hours, left = divmod(timedelta(hours=7, minutes=20), timedelta(hours=1))
print(hours, left, divmod(Fraction(9, 4), Fraction(1, 2)), divmod(Decimal(17), Decimal(5)))
print(Fraction(Decimal("0.1")), Fraction(Decimal(-3)), Fraction(Decimal("2.50")) * 2)
for wrong in (Decimal("NaN"), Decimal("Infinity"), None):
    try:
        print(Fraction(wrong))
    except (ValueError, OverflowError, TypeError) as e:
        print(type(e).__name__, e)
