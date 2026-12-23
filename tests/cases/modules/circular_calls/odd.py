import even

calls: list[int] = []


def is_odd(n: int) -> bool:
    calls.append(n)
    if n == 0:
        return False
    return even.is_even(n - 1)
