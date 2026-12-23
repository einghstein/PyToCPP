people: list[tuple[str, int, str]] = [
    ("Alice", 30, "NY"), ("bob", 25, "LA"), ("Carol", 30, "LA"),
    ("dave", 25, "NY"), ("Eve", 41, "SF"),
]
print(sorted(people))
print(sorted(people, key=lambda p: p[1]))
print(sorted(people, key=lambda p: p[1], reverse=True))
print(sorted(people, key=lambda p: (-p[1], p[0].lower())))
print(sorted(people, key=lambda p: p[0].lower()))
people.sort(key=lambda p: p[2])
print(people)
people.sort(key=lambda p: p[1])
print(people)


def last_digit(n: int) -> int:
    return n % 10


nums: list[int] = [31, 12, 41, 22, 11, 2, -3]
print(sorted(nums, key=last_digit))
print(sorted(nums, key=abs, reverse=True))
print(sorted("Banana"), sorted(["b", "B", "a", "A"], key=str.lower))
print(min(nums, key=last_digit), max(nums, key=last_digit))
print(list(reversed(sorted(nums))), nums)
nums.reverse()
print(nums, nums.index(41), nums.count(2))
