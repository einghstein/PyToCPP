import copy
from dataclasses import dataclass, field


@dataclass
class Node:
    name: str
    children: list["Node"] = field(default_factory=list)


original: list[list[int]] = [[1, 2], [3, 4]]
shallow = copy.copy(original)
deep = copy.deepcopy(original)
original[0].append(99)
original.append([5])
print(original, shallow, deep)
print(shallow[0] is original[0], deep[0] is original[0], shallow is original)

tree = Node("root", [Node("a"), Node("b", [Node("c")])])
s = copy.copy(tree)
d = copy.deepcopy(tree)
tree.children[1].children[0].name = "changed"
tree.children.append(Node("z"))
tree.name = "new root"
print(tree)
print(s)
print(d)

table: dict[str, list[int]] = {"k": [1]}
t2 = copy.deepcopy(table)
table["k"].append(2)
print(table, t2)

shared: list[int] = [7]
pair = [shared, shared]
dup = copy.deepcopy(pair)
dup[0].append(8)
print(dup, dup[0] is dup[1], pair)
