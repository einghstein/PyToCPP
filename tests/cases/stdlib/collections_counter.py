from collections import Counter

text = "the quick brown fox jumps over the lazy dog the end"
words = Counter(text.split())
letters = Counter(ch for ch in text if ch != " ")
print(words)
print(words.most_common(3))
print(letters.most_common(5))
print(words["the"], words["cat"], "cat" in words, len(words))
print(sum(letters.values()), words.total())
a = Counter(a=3, b=1, c=0)
b = Counter({"a": 1, "b": 2, "d": 4})
print(a + b)
print(a - b)
print(a & b)
print(a | b)
a.update("abbz")
print(a)
a.subtract({"a": 10})
print(a, +a)
print(list(a.elements()))
del a["z"]
print(sorted(a.items()), a.most_common()[-2:])


def is_anagram(x, y):
    return Counter(x) == Counter(y)


print(is_anagram("listen", "silent"), is_anagram("aab", "abb"))
