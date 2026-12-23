def average(values: list[int]) -> float:
    return sum(values) / len(values)


for group in [[1, 2, 3], [4], [5, 5]]:
    print(average(group))
print(7 // 2, -7 // 2, 7 % -2)
try:
    print(1 % 0)
except ZeroDivisionError:
    print("caught modulo")
try:
    print(1.5 / 0.0)
except ArithmeticError:
    print("caught float")
print(average([]))
