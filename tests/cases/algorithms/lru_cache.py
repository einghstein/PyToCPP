class Node:
    def __init__(self, key, value):
        self.key, self.value = key, value
        self.prev = self.next = None


class LRUCache:
    def __init__(self, capacity):
        self.capacity = capacity
        self.table = {}
        self.head = Node(None, None)
        self.tail = Node(None, None)
        self.head.next, self.tail.prev = self.tail, self.head
        self.hits = self.misses = 0

    def _unlink(self, node):
        node.prev.next, node.next.prev = node.next, node.prev

    def _push_front(self, node):
        node.prev, node.next = self.head, self.head.next
        self.head.next.prev = node
        self.head.next = node

    def get(self, key):
        node = self.table.get(key)
        if node is None:
            self.misses += 1
            return -1
        self.hits += 1
        self._unlink(node)
        self._push_front(node)
        return node.value

    def put(self, key, value):
        if key in self.table:
            self._unlink(self.table[key])
        self.table[key] = node = Node(key, value)
        self._push_front(node)
        if len(self.table) > self.capacity:
            victim = self.tail.prev
            self._unlink(victim)
            del self.table[victim.key]
            print("  evict", victim.key)

    def keys(self):
        node = self.head.next
        while node is not self.tail:
            yield node.key
            node = node.next


cache = LRUCache(3)
for op, *args in [("put", 1, 10), ("put", 2, 20), ("put", 3, 30), ("get", 1), ("put", 4, 40),
                  ("get", 2), ("put", 3, 33), ("put", 5, 50), ("get", 1), ("get", 3), ("get", 4)]:
    if op == "put":
        cache.put(*args)
        print("put", args, list(cache.keys()))
    else:
        print("get", args[0], cache.get(args[0]), list(cache.keys()))
print(cache.hits, cache.misses)
