def is_even(n: int) -> bool:
    if n == 0:
        return True
    from odd import is_odd
    return is_odd(n - 1)


def describe(n: int) -> str:
    import odd
    return f"{n}: even={is_even(n)} odd={odd.is_odd(n)}"
