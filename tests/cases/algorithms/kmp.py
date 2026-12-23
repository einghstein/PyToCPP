def failure_table(pattern: str) -> list[int]:
    table: list[int] = [0] * len(pattern)
    k: int = 0
    for i in range(1, len(pattern)):
        while k and pattern[i] != pattern[k]:
            k = table[k - 1]
        if pattern[i] == pattern[k]:
            k += 1
        table[i] = k
    return table


def search(text: str, pattern: str) -> list[int]:
    if not pattern:
        return list(range(len(text) + 1))
    table = failure_table(pattern)
    hits: list[int] = []
    k = 0
    for i, ch in enumerate(text):
        while k and ch != pattern[k]:
            k = table[k - 1]
        if ch == pattern[k]:
            k += 1
        if k == len(pattern):
            hits.append(i - k + 1)
            k = table[k - 1]
    return hits


def naive(text: str, pattern: str) -> list[int]:
    return [i for i in range(len(text) - len(pattern) + 1) if text.startswith(pattern, i)]


text: str = "abxabcabcabyabcabcaby" * 3
for pattern in ["abcaby", "abc", "ab", "a", "zzz", "abcabcab", "y", "aaaa"]:
    hits = search(text, pattern)
    print(pattern, failure_table(pattern), hits[:6], len(hits), hits == naive(text, pattern))
print(search("aaaaaa", "aa"), "aaaaaa".count("aa"), search("abc", ""))
print(search("héllo wörld héllo", "héllo"))
