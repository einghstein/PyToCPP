prices: dict[str, int] = {"tea": 3, "coffee": 4}


def cost(order: list[str]) -> int:
    total = 0
    for item in order:
        total += prices[item]
        print(item, total)
    return total


print(cost(["tea", "coffee"]))
try:
    cost(["tea"])
finally:
    print("finally runs")
print(cost(["tea", "juice"]))
print("not reached")
