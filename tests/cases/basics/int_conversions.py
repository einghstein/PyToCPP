print(int("42"), int("-17"), int("  8  "), int("1_000"), int("ff", 16), int("0xff", 16), int("101", 2), int("z", 36))
print(bin(10), hex(255), oct(8), bin(-5), hex(-255), bin(0))
print(0b1010, 0xFF, 0o17, 1_000_000)
print(abs(-5), abs(5), abs(-2.5), pow(2, 10), pow(3, 4, 5), pow(7, -1, 11))
print((255).bit_length(), (0).bit_length(), (-8).bit_length(), (7).bit_count())
for text in ["12", "abc", "", "1.5", "0x10", " 3 "]:
    try:
        print(int(text))
    except ValueError as e:
        print("error:", e)
for text in ["1.5", "x", "", "1e400"]:
    try:
        print(float(text))
    except ValueError as e:
        print("error:", e)
print(5 & 3, 5 | 3, 5 ^ 3, ~5, 1 << 10, 1024 >> 3, -1 >> 5, -5 & 0xFF)
print(str(123) + "4", str(-0), str(10 ** 15))
print(sum(int(d) for d in str(987654321)))
big = 2 ** 62
print(big, -big, big - 1 + big, -big - big)
print(9223372036854775807, -9223372036854775807 - 1)
print(1 if 5 > 3 else 0, int(5 > 3) + int(2 > 3))
print(int.from_bytes(b"\x01\x00", "big"), (1000).to_bytes(2, "big"))
