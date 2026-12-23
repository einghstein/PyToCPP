from itertools import combinations, combinations_with_replacement, groupby, permutations, product

print(list(product("ab", [1, 2])))
print(len(list(product(range(3), repeat=3))), list(product([], [1])), list(product()))
print(list(permutations("abc", 2)))
print(list(permutations([1, 2, 3])))
print(list(combinations(range(5), 3)))
print(list(combinations_with_replacement("abc", 2)))
print(list(combinations("ab", 3)))

runs = [(key, len(list(group))) for key, group in groupby("aaabccddddaa")]
print(runs)
print("".join(f"{n}{k}" for k, n in runs))
words = ["apple", "avocado", "banana", "cherry", "citrus", "apricot"]
for letter, group in groupby(sorted(words), key=lambda w: w[0]):
    print(letter, list(group))
target = 10
nums = [2, 3, 5, 7, 8, 1]
hits = [c for r in range(1, len(nums) + 1) for c in combinations(nums, r) if sum(c) == target]
print(hits)
best = min(permutations([3, 1, 4, 2]), key=lambda p: sum(abs(a - b) for a, b in zip(p, p[1:])))
print(best)
