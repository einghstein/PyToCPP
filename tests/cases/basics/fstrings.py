import math

name = "Ada"
age = 36
height = 1.6789
print(f"{name} is {age} years old and {height:.2f} m tall")
print(f"{name!r} {name!s} {name:>10}|{name:<10}|{name:^10}|{name:*^9}")
print(f"{age:5d}|{age:<5d}|{age:^5d}|{age:05d}|{age:+d}|{age:x}|{age:#x}|{age:b}|{age:#010b}|{age:o}")
print(f"{1234567:,} {1234567.891:,.2f} {1234567:_} {0.256:.1%} {12345.678:e} {12345.678:.3g} {0.00001234:g}")
print(f"{height:8.3f}|{height:<8.3f}|{-height:08.3f}|{height:.0f}|{2.5:.0f}|{3.5:.0f}")
print(f"{{literal braces}} {{{age}}}")
print(f"{age + 4} {age * 2 = } {name.upper()} {'nested ' + name} {age > 30}")
width, precision = 12, 4
print(f"{math.pi:{width}.{precision}f}|{math.pi:<{width}.{precision}}|")
data = {"x": [1, 2, 3], "y": (4, 5)}
print(f"{data['x'][1]} {data['y']} {data} {len(data)}")
print(f"{None} {True} {[1, 'a', None]} {3.0} {1e20} {1e-7}")
print(f"{age=} {name=} {height=:.1f}")
print(f"{'yes' if age > 18 else 'no'} {max(1, 5)} {[i * i for i in range(4)]}")
print(f"{True:d} {True:5} {65:c} {'abc':.2} {'abc':>5.1}|")
print(f"a{1}b{2}c" + f"{3}" "d" f"{4}")
lines = [f"{i:>2} {i ** 2:>4} {i ** 3:>5}" for i in range(8, 12)]
print("\n".join(lines))
print(f"{float('inf')} {float('nan'):.2f} {-0.0:.1f} {1e300 * 10:.3e}")
print(f"{'multi':-<20}{'part':->20}")
