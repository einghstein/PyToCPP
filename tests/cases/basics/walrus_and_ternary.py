data = [3, 8, 1, 9, 4, 7]
if (n := len(data)) > 5:
    print(f"long list ({n} elements)")
print([y for x in data if (y := x * 2) > 8], y)
total = 0
print([total := total + x for x in data], total)

queue = [1, 2, 3, 0, 4]
while (item := queue.pop(0)) != 0:
    print("item", item)
print(queue)


def classify(n):
    return "negative" if n < 0 else "zero" if n == 0 else "small" if n < 10 else "large"


print([classify(v) for v in (-5, 0, 5, 50)])
grade = 85
letter = "A" if grade >= 90 else "B" if grade >= 80 else "C"
print(letter)
print((a := 5) + (b := a * 2), a, b)
best = max(data, key=lambda v: -v if v % 2 else v)
print(best)
any_big = any((found := x) > 7 for x in data)
print(any_big, found)
