def collatz_length(n: int, cache: dict[int, int]) -> int:
    path: list[int] = []
    while n not in cache:
        path.append(n)
        n = n // 2 if n % 2 == 0 else 3 * n + 1
    length: int = cache[n]
    for value in reversed(path):
        length += 1
        cache[value] = length
    return length


def digits(n: int, base: int = 10) -> list[int]:
    if n == 0:
        return [0]
    out: list[int] = []
    while n:
        n, d = divmod(n, base)
        out.append(d)
    return out[::-1]


def is_palindrome(n: int) -> bool:
    text = str(n)
    return text == text[::-1]


memo: dict[int, int] = {1: 1}
best_n, best_len = 1, 1
for start in range(1, 30000):
    size = collatz_length(start, memo)
    if size > best_len:
        best_n, best_len = start, size
print(best_n, best_len, len(memo))
print(digits(255, 2), digits(255, 16), digits(0), digits(90210))
print([n for n in range(300, 500) if is_palindrome(n)])
largest: int = max(a * b for a in range(100, 200) for b in range(a, 200) if is_palindrome(a * b))
print(largest)
