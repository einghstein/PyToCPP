# flags: --bigint
"""decimal and uuid with integers of any size."""
import uuid
from decimal import ROUND_CEILING, Decimal, getcontext
from fractions import Fraction

big = 2**100 + 1
d = Decimal(big)
print(d, int(d) == big, d == big, d > 2**99, hash(d) == hash(big), d + 1, d * big)
print(int(Decimal("1E+40")), int(Decimal("-12345678901234567890123.9")), round(Decimal("99999999999999999999999.5")))
print(Decimal("1.5").as_integer_ratio(), Decimal("1E+25").as_integer_ratio(), Fraction(Decimal("0.1")) + Fraction(1, 3**50))
print(Decimal(10**30).to_integral_value(ROUND_CEILING), Decimal(7) ** 60, big // Decimal(3000), divmod(Decimal(big), 10**20))
getcontext().prec = 60
print(Decimal(big) / 7, Decimal(2) ** 190, Decimal(3**80).sqrt())
print(f"{Decimal(big):,}", f"{Decimal(big):.5e}", Decimal(0.1))
u = uuid.UUID("12345678-1234-5678-1234-567812345678")
print(u.int, uuid.UUID(int=u.int) == u, uuid.UUID(int=2**127 + 5), u.int >> 96, hex(u.int))
print(uuid.uuid5(uuid.NAMESPACE_DNS, "python.org").int, uuid.UUID(int=0).hex)
