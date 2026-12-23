school: dict[str, dict[str, list[int]]] = {}


def add(cls: str, student: str, score: int) -> None:
    school.setdefault(cls, {}).setdefault(student, []).append(score)


add("math", "ann", 90)
add("math", "bob", 72)
add("art", "ann", 85)
add("math", "ann", 77)
print(school)
for cls, students in school.items():
    for name, scores in students.items():
        print(f"{cls:5}|{name:>4}|{sum(scores) / len(scores):6.2f}|{max(scores)}")

matrix: list[list[list[int]]] = [[[i + j + k for k in range(2)] for j in range(2)] for i in range(3)]
print(matrix)
flat: list[int] = [x for plane in matrix for row in plane for x in row if x % 2]
print(flat)
matrix[1][0][1] = 99
print(matrix[1], matrix[-1][-1][-1])

records: list[tuple[str, list[str]]] = [("x", []), ("y", ["1"])]
records[0][1].append("z")
print(records)
inverted: dict[int, list[str]] = {}
for name, scores in school["math"].items():
    for s in scores:
        inverted.setdefault(s // 10 * 10, []).append(name)
print(sorted(inverted.items()))
