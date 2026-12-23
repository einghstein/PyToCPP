def sieve(limit: int) -> int:
    flags: list[bool] = [True] * (limit + 1)
    flags[0] = flags[1] = False
    i = 2
    while i * i <= limit:
        if flags[i]:
            for j in range(i * i, limit + 1, i):
                flags[j] = False
        i += 1
    count = 0
    last = 0
    for n in range(limit + 1):
        if flags[n]:
            count += 1
            last = n
    print(limit, count, last)
    return count


total = 0
for limit in [1_000_000, 2_000_000, 4_000_000]:
    total += sieve(limit)
print(total)
