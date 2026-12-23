def make_words(count: int) -> list[str]:
    syllables = ["ka", "lo", "mi", "nu", "pe", "ra", "so", "ti", "vu", "ze", "ba", "do"]
    state = 12345
    words: list[str] = []
    for _ in range(count):
        state = (state * 1103515245 + 12345) % 2147483648
        r = state >> 8
        word = syllables[r % 12] + syllables[(r // 12) % 12]
        if r % 3 == 0:
            word += syllables[(r // 144) % 12]
        words.append(word)
    return words


def count_words(words: list[str]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for word in words:
        counts[word] = counts.get(word, 0) + 1
    return counts


words = make_words(800_000)
counts = count_words(words)
bigrams: dict[str, int] = {}
for a, b in zip(words, words[1:]):
    key = a + " " + b
    if key in bigrams:
        bigrams[key] += 1
    else:
        bigrams[key] = 1
print(len(words), len(counts), len(bigrams))
for word, n in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))[:10]:
    print(word, n)
for key, n in sorted(bigrams.items(), key=lambda kv: (-kv[1], kv[0]))[:5]:
    print(key, n)
