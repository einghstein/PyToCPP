def clamp(value: int, low: int = 0, high: int = 10) -> int:
    return max(low, min(high, value))


def join(items: list[str]) -> str:
    return ", ".join(items)


DEFAULTS: dict[str, int] = {"low": 2, "high": 8}
