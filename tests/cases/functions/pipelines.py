def read_lines(text):
    for line in text.strip().splitlines():
        print("read:", line)
        yield line


def strip_comments(lines):
    for line in lines:
        line = line.split("#")[0].strip()
        if line:
            yield line


def parse(lines):
    for line in lines:
        name, _, amount = line.partition("=")
        yield name.strip(), int(amount)


def running_total(pairs):
    total = 0
    for name, amount in pairs:
        total += amount
        yield name, amount, total


def take(n, it):
    for i, x in enumerate(it):
        if i >= n:
            return
        yield x


DATA = """
rent = 900
# a comment
food = 300  # monthly

gas=50
fun = -20
misc = 5
"""

for row in take(3, running_total(parse(strip_comments(read_lines(DATA))))):
    print("row:", row)
print("---")
result = sorted(running_total(parse(strip_comments(read_lines(DATA)))), key=lambda r: r[1])
print(result)
evens = (x for x in range(20) if x % 2 == 0)
squared = (x * x for x in evens)
print(list(take(4, squared)), next(squared))
