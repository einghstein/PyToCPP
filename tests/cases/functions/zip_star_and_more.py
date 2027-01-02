"""zip(first, *rest)"""
heads = ("name", "n")
rows = [["ada", "1"], ["bob", "22"]]
print([max(map(len, col)) for col in zip(heads, *rows)])
print(list(zip([1, 2, 3], *[[4, 5, 6], [7, 8]])))
print(list(zip([1, 2], *[])))
