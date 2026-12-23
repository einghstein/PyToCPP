from functools import total_ordering


@total_ordering
class Version:
    def __init__(self, text: str) -> None:
        self.parts: tuple[int, ...] = tuple(int(p) for p in text.split("."))

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, Version):
            return NotImplemented
        return self.parts == other.parts

    def __lt__(self, other: "Version") -> bool:
        return self.parts < other.parts

    def __hash__(self) -> int:
        return hash(self.parts)

    def __str__(self) -> str:
        return "v" + ".".join(map(str, self.parts))


class Plain:
    def __init__(self, tag: int) -> None:
        self.tag = tag


versions: list[Version] = [Version(t) for t in ["1.10", "1.2", "1.2.1", "0.9", "1.2"]]
print(" ".join(str(v) for v in sorted(versions)))
print(max(versions), min(versions))
a, b = versions[1], versions[4]
print(a == b, a != b, a is b, a < b, a <= b, a > b, a >= b)
print(len(set(versions)), versions.count(a), versions.index(b), b in versions)
releases: dict[Version, str] = {v: "seen" for v in versions}
releases[Version("1.2")] = "updated"
print(len(releases), releases[a], Version("0.9") in releases, Version("2.0") in releases)
print(a == "1.2", a != "1.2")
p, q = Plain(1), Plain(1)
print(p == q, p == p, p != q, len({p, q, p}))
