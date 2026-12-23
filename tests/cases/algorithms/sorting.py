def bubble(a: list[int]) -> int:
    swaps = 0
    for end in range(len(a) - 1, 0, -1):
        moved = False
        for i in range(end):
            if a[i] > a[i + 1]:
                a[i], a[i + 1] = a[i + 1], a[i]
                swaps += 1
                moved = True
        if not moved:
            break
    return swaps


def insertion(a: list[int]) -> None:
    for i in range(1, len(a)):
        key, j = a[i], i - 1
        while j >= 0 and a[j] > key:
            a[j + 1] = a[j]
            j -= 1
        a[j + 1] = key


def merge_sort(a: list[int]) -> list[int]:
    if len(a) <= 1:
        return a[:]
    mid = len(a) // 2
    left, right = merge_sort(a[:mid]), merge_sort(a[mid:])
    out: list[int] = []
    i = j = 0
    while i < len(left) and j < len(right):
        if right[j] < left[i]:
            out.append(right[j])
            j += 1
        else:
            out.append(left[i])
            i += 1
    return out + left[i:] + right[j:]


def quicksort(a: list[int], lo: int, hi: int) -> None:
    while lo < hi:
        pivot, store = a[hi], lo
        for i in range(lo, hi):
            if a[i] < pivot:
                a[store], a[i] = a[i], a[store]
                store += 1
        a[store], a[hi] = a[hi], a[store]
        quicksort(a, lo, store - 1)
        lo = store + 1


def counting(a: list[int]) -> list[int]:
    if not a:
        return []
    low = min(a)
    counts = [0] * (max(a) - low + 1)
    for x in a:
        counts[x - low] += 1
    return [i + low for i, c in enumerate(counts) for _ in range(c)]


samples: list[list[int]] = [[], [1], [2, 1], [5, -3, 5, 0, 9, -3, 1], list(range(20, 0, -1)),
                            [(i * 7919) % 101 for i in range(40)]]
for data in samples:
    b, ins, q = data[:], data[:], data[:]
    swaps = bubble(b)
    insertion(ins)
    quicksort(q, 0, len(q) - 1)
    print(b)
    print(swaps, ins == merge_sort(data) == q == counting(data) == sorted(data))
