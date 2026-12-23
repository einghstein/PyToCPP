def factorial(n: int) -> int:
    return 1 if n <= 1 else n * factorial(n - 1)


def hanoi(n: int, src: str, dst: str, via: str, moves: list[str]) -> None:
    if n == 0:
        return
    hanoi(n - 1, src, via, dst, moves)
    moves.append(src + dst)
    hanoi(n - 1, via, dst, src, moves)


def permutations(s: str) -> list[str]:
    if len(s) <= 1:
        return [s]
    out: list[str] = []
    for i, ch in enumerate(s):
        for rest in permutations(s[:i] + s[i + 1:]):
            out.append(ch + rest)
    return out


def is_even(n: int) -> bool:
    return True if n == 0 else is_odd(n - 1)


def is_odd(n: int) -> bool:
    return False if n == 0 else is_even(n - 1)


def depth(n: int) -> int:
    return 0 if n == 0 else 1 + depth(n - 1)


def flatten(x) -> list:
    if not isinstance(x, list):
        return [x]
    return [y for item in x for y in flatten(item)]


print([factorial(i) for i in range(12)], factorial(20))
moves: list[str] = []
hanoi(4, "A", "C", "B", moves)
print(len(moves), moves)
print(permutations("abc"), len(permutations("abcde")))
print(is_even(10), is_odd(7), is_even(7))
print(depth(900))
print(flatten([1, [2, [3, [4]], 5], []]))
