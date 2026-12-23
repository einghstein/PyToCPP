# stdin: line \xc3\xa9\n12 34\nabc\x00def\nrest of\nthe input
"""sys.stdin.buffer and sys.stdout.buffer.  (After input(), CPython has taken more than one line from it.)"""
import sys

first = sys.stdin.buffer.readline()
print(first, first.decode().rstrip())
a, b = map(int, sys.stdin.buffer.readline().split())
print(a + b, sys.stdin.buffer.readline())
print(sys.stdin.buffer.read(4), sys.stdin.buffer.readline(2))
for line in sys.stdin.buffer:
    print(line)
print(sys.stdin.buffer.read(), sys.stdin.buffer.readline(), flush=True)
out = sys.stdout.buffer
out.write(b"\xe2\x82\xac\n")
out.writelines([b"a", bytearray(b"b\n")])
out.flush()
