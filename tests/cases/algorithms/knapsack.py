def knapsack(items: list[tuple[str, int, int]], capacity: int) -> tuple[int, list[str]]:
    n = len(items)
    table = [[0] * (capacity + 1) for _ in range(n + 1)]
    for i in range(1, n + 1):
        _, weight, value = items[i - 1]
        for c in range(capacity + 1):
            table[i][c] = table[i - 1][c]
            if weight <= c:
                table[i][c] = max(table[i][c], table[i - 1][c - weight] + value)
    chosen: list[str] = []
    c = capacity
    for i in range(n, 0, -1):
        if table[i][c] != table[i - 1][c]:
            name, weight, _ = items[i - 1]
            chosen.append(name)
            c -= weight
    return table[n][capacity], chosen[::-1]


def coin_change(coins: list[int], amount: int) -> int:
    best = [0] + [amount + 1] * amount
    for a in range(1, amount + 1):
        for coin in coins:
            if coin <= a:
                best[a] = min(best[a], best[a - coin] + 1)
    return best[amount] if best[amount] <= amount else -1


loot: list[tuple[str, int, int]] = [
    ("map", 9, 150), ("compass", 13, 35), ("water", 153, 200), ("sandwich", 50, 160),
    ("glucose", 15, 60), ("camera", 32, 30), ("shirt", 24, 15), ("boots", 43, 75),
]
for cap in [0, 10, 75, 150, 400]:
    value, names = knapsack(loot, cap)
    print(cap, value, names)
for amt in [0, 1, 11, 63, 3]:
    print(amt, coin_change([1, 5, 10, 25], amt), coin_change([7, 5], amt))
