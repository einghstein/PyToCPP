class Node:
    def __init__(self):
        self.children = {}
        self.word = False
        self.count = 0


class Trie:
    def __init__(self):
        self.root = Node()

    def insert(self, word):
        node = self.root
        for ch in word:
            if ch not in node.children:
                node.children[ch] = Node()
            node = node.children[ch]
            node.count += 1
        node.word = True

    def _find(self, prefix):
        node = self.root
        for ch in prefix:
            node = node.children.get(ch)
            if node is None:
                return None
        return node

    def contains(self, word):
        node = self._find(word)
        return node is not None and node.word

    def with_prefix(self, prefix):
        start = self._find(prefix)
        if start is None:
            return []
        out = []

        def walk(node, text):
            if node.word:
                out.append(text)
            for ch in sorted(node.children):
                walk(node.children[ch], text + ch)

        walk(start, prefix)
        return out


t = Trie()
words = "to tea ten inn in int tent a an ant anthem".split()
for w in words:
    t.insert(w)
for q in ["te", "in", "an", "x", "", "tea"]:
    print(repr(q), t.with_prefix(q))
for w in ["ten", "te", "anthem", "anthems", ""]:
    print(repr(w), t.contains(w))
for p in ["t", "a", "in"]:
    print(p, t._find(p).count)
