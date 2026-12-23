import heapq
from collections import Counter


def build_codes(text):
    heap = [(count, i, ch) for i, (ch, count) in enumerate(sorted(Counter(text).items()))]
    heapq.heapify(heap)
    order = len(heap)
    while len(heap) > 1:
        c1, _, left = heapq.heappop(heap)
        c2, _, right = heapq.heappop(heap)
        heapq.heappush(heap, (c1 + c2, order, (left, right)))
        order += 1
    codes = {}

    def walk(node, prefix):
        if isinstance(node, str):
            codes[node] = prefix or "0"
        else:
            walk(node[0], prefix + "0")
            walk(node[1], prefix + "1")

    if heap:
        walk(heap[0][2], "")
    return codes


def decode(bits, codes):
    reverse = {v: k for k, v in codes.items()}
    out, current = [], ""
    for bit in bits:
        current += bit
        if current in reverse:
            out.append(reverse[current])
            current = ""
    return "".join(out)


for text in ["abracadabra", "this is an example of a huffman tree", "aaaa", "", "ab"]:
    codes = build_codes(text)
    bits = "".join(codes[ch] for ch in text)
    for ch in sorted(codes, key=lambda c: (len(codes[c]), c))[:6]:
        print(repr(ch), codes[ch])
    print(len(text) * 8, len(bits), decode(bits, codes) == text)
