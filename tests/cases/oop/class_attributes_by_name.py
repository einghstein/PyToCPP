class Node:
    kind = "node"
    size = 0
class Leaf(Node):
    kind = "leaf"
def rename(x, name, value):
    setattr(x, name, value)
def tag(things):
    for t in things:
        t.kind = t.kind + "*"
a, b = Node(), Leaf()
rename(a, "kind", "root")
print(a.kind, b.kind, Node.kind, Leaf.kind)
rename(b, "size", 3)
mixed = [a, b, 3]
for m in mixed:
    if isinstance(m, Node):
        m.kind += "!"
tag([a, b])
print(a.kind, b.kind, Node().kind, Leaf().kind, a.size, b.size)
Leaf.kind = "LEAF"
print(a.kind, b.kind, Node().kind, Leaf().kind)
print(getattr(b, "kind"), getattr(Leaf(), "kind"))
