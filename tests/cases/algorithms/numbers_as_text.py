"""Numbers in f-strings, %, format() and round(): many values, precisions, widths and signs."""
import random
import zlib

random.seed(21)
values = [0.0, -0.0, 0.5, 1.5, 2.5, -2.5, 0.125, 0.375, 2.675, 1.005, 0.045, 1e-5, 4.9e-324, 1e-40, 999.995, 999999999.4999999, 999999999.5,
          999999999.9999999, 1e9, 1e9 + 0.5, 123456789.987654321, 1e15 + 0.3, 1e22, 1.7e308, float("inf"), float("-inf"), float("nan"), 0.05, 0.15, 0.25, 0.35]
for x in values:
    print([f"{x:.0f}", f"{x:.1f}", f"{x:.2f}", f"{x:.3f}", f"{x:.9f}", f"{x:.10f}"[:40], f"{-x:8.2f}|", f"{x:<9.1f}|", f"{x:^9.1f}|", f"{x:*^+11.2f}|", f"{x:é>12.1f}|",
           f"{x:08.2f}", f"{x:+.1f}", f"{x: .1f}", f"{x:,.2f}"[:30], f"{x:#.0f}"[:30], f"{x:z.1f}", f"{x:.1%}", f"{x:F}"[:30], "%.2f" % x, "%7.1f|" % x, "%-7.1f|" % x, "%+05.1f" % x])
    print([round(x, n) for n in range(0, 12)], [round(x, n) for n in (-1, -2, -9, 20)])
seen = 0
for _ in range(20000):
    x = random.choice((random.uniform(-10, 10), random.uniform(-1e9, 1e9), random.randrange(-4000, 4000) / 16, random.random() * 10 ** random.randrange(-12, 12), random.randrange(10 ** 6) / 1000))
    n = random.randrange(0, 11)
    seen = zlib.crc32(f"{x:.{n}f} {round(x, n)} {x:12.{n}f} {x:.{n}%} {round(x, 2)}".encode(), seen)
print(seen)
for i in (0, 7, -7, 1234567, -1234567, 10 ** 18, True):
    print([f"{i:05d}", f"{i:5}|", f"{i:<5}|", f"{i:^7}|", f"{i:+}", f"{i:,}", f"{i:_}", f"{i:x}", f"{i:#x}", f"{i:08b}", f"{i:é^6d}|", f"{i:.1f}", f"{i:010,}", "%05d" % i, "%-5d|" % i])


class Inner:
    def __format__(self, spec):
        return f"<{spec}:{3.14159:.2f}>"


print(f"{Inner():a}{Inner():b} {1.25:.1f}{Inner()}", f"{'x' * 5000}{1:3}"[-5:], f"{2.5:.1f}")
