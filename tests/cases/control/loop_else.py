def find_factor(n):
    for d in range(2, int(n ** 0.5) + 1):
        if n % d == 0:
            print(n, "divisible by", d)
            break
    else:
        print(n, "is prime")
        return True
    return False


print([n for n in range(2, 30) if find_factor(n)])

i = 0
while i < 3:
    print("while", i)
    i += 1
else:
    print("while finished normally")

while True:
    i += 1
    if i > 5:
        break
else:
    print("never printed")
print("i =", i)

for _ in []:
    print("no")
else:
    print("empty loop still runs else")

for x in range(5):
    pass
print("x after loop:", x)

for a in range(4):
    for b in range(4):
        if b == a:
            continue
        if b > 2:
            break
    else:
        print("inner completed for a =", a)
        continue
    print("inner broke for a =", a, "b =", b)
