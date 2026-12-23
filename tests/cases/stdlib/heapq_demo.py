import heapq

data: list[int] = [9, 4, 7, 1, -2, 6, 5, 4]
heap: list[int] = []
for x in data:
    heapq.heappush(heap, x)
    print(x, heap[0], heap)
print([heapq.heappop(heap) for _ in range(len(heap))])
h2: list[int] = data[:]
heapq.heapify(h2)
print(h2)
print(heapq.heappushpop(h2, 0), heapq.heappushpop(h2, 100), h2)
print(heapq.heapreplace(h2, 3), h2)
print(heapq.nsmallest(3, data), heapq.nlargest(3, data))
words: list[str] = ["fig", "banana", "kiwi", "apple"]
print(heapq.nsmallest(2, words, key=len), heapq.nlargest(2, words, key=len))
print(list(heapq.merge([1, 4, 9], [2, 3, 10], [0])))

tasks: list[tuple[int, int, str]] = []
for order, (prio, name) in enumerate([(3, "write"), (1, "wake"), (2, "eat"), (1, "coffee")]):
    heapq.heappush(tasks, (prio, order, name))
while tasks:
    prio, order, name = heapq.heappop(tasks)
    print(prio, order, name)
maxheap: list[int] = [-x for x in data]
heapq.heapify(maxheap)
print([-heapq.heappop(maxheap) for _ in range(3)])
try:
    heapq.heappop([])
except IndexError:
    print("empty heap")
