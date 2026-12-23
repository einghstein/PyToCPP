def next_chunk(data: list[int], pos: int, size: int) -> list[int]:
    return data[pos:pos + size]


data: list[int] = list(range(1, 24))
pos: int = 0
while chunk := next_chunk(data, pos, 5):
    print(pos, chunk, sum(chunk))
    pos += len(chunk)

n: int = 1000
halvings: int = 0
while (n := n // 2) > 0:
    halvings += 1
    print("n", n)
print(halvings, n)

words: list[str] = "alpha beta gamma delta epsilon".split()
long_words = [(w, size) for w in words if (size := len(w)) > 4]
print(long_words, size)

if (total := sum(data)) > 100:
    print("total is large:", total)

stack: list[int] = [5, 1, 4]
while stack and (top := stack.pop()) != 1:
    print("popped", top)
print("stopped at", top, stack)

values = [3, 9, 27]
print(any((hit := v) > 5 for v in values), hit)
print(all((bad := v) < 5 for v in values), bad)
