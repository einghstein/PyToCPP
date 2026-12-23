# stdin: apple 3\nbanana 5\n\napple 2\ncherry x\nbanana 1\n
import sys

totals = {}
bad = []
for number, line in enumerate(sys.stdin, start=1):
    line = line.rstrip("\n")
    if not line:
        print("blank line", number)
        continue
    name, amount = line.split()
    try:
        totals[name] = totals.get(name, 0) + int(amount)
    except ValueError:
        bad.append((number, line))
for name in sorted(totals):
    print(f"{name:<8}{totals[name]:>4}")
print(bad)
