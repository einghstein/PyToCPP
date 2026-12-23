def lcs(a, b):
    n, m = len(a), len(b)
    dp = [[0] * (m + 1) for _ in range(n + 1)]
    for i in range(n - 1, -1, -1):
        for j in range(m - 1, -1, -1):
            if a[i] == b[j]:
                dp[i][j] = dp[i + 1][j + 1] + 1
            else:
                dp[i][j] = max(dp[i + 1][j], dp[i][j + 1])
    out = []
    i = j = 0
    while i < n and j < m:
        if a[i] == b[j]:
            out.append(a[i])
            i += 1
            j += 1
        elif dp[i + 1][j] >= dp[i][j + 1]:
            i += 1
        else:
            j += 1
    return "".join(out)


def edit_distance(a, b):
    row = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        diag, row[0] = row[0], i
        for j, cb in enumerate(b, 1):
            diag, row[j] = row[j], min(row[j] + 1, row[j - 1] + 1, diag + (ca != cb))
    return row[-1]


def longest_increasing(nums):
    best = [[x] for x in nums]
    for i in range(len(nums)):
        for j in range(i):
            if nums[j] < nums[i] and len(best[j]) + 1 > len(best[i]):
                best[i] = best[j] + [nums[i]]
    return max(best, key=len) if best else []


pairs = [("ABCBDAB", "BDCABA"), ("kitten", "sitting"), ("", "abc"),
         ("same", "same"), ("flaw", "lawn"), ("intention", "execution")]
for a, b in pairs:
    print(repr(a), repr(b), repr(lcs(a, b)), edit_distance(a, b))
print(longest_increasing([10, 9, 2, 5, 3, 7, 101, 18]))
print(longest_increasing([]), longest_increasing([5, 4, 3]))
