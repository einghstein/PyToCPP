from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path, PosixPath, PurePath, PurePosixPath
from typing import Any


@dataclass(frozen=True)
class Asset:
    where: PurePosixPath

    @property
    def folder(self) -> PurePath:
        return self.where.parent

    def under(self, root: Path) -> Path:
        return root / self.where


def kind(p: Any) -> str:
    out = [n for n, c in (("path", Path), ("pure", PurePath), ("posix", PosixPath), ("pp", PurePosixPath)) if isinstance(p, c)]
    return " ".join(out) or "none"


def longest(paths: list[PurePath]) -> PurePath:
    return max(paths, key=lambda p: (len(p.parts), p))


a = Asset(PurePosixPath("img/a.png"))
print(a, a.folder, a.under(Path("out")), repr(a.under(Path("/x"))))
for p in (Path("a"), PurePath("a"), "a", None):
    print(kind(p))
mixed: list[PurePath] = [Path("a/b"), PurePath("a", "c", "d"), Path("z"), PurePosixPath("/")]
print(longest(mixed), sorted(mixed), [type(p).__name__ for p in mixed], [p / "x" for p in mixed])
print(PurePath("a") == Path("a"), len({PurePath("a"), Path("a")}), "r" / PurePath("s"), repr("r" / Path("s")))
print(repr(PurePath("q") / Path("w")), repr(Path("q") / PurePath("w")), [repr(p) for p in PurePath("a/b/c").parents][:2])
print([repr(p.with_suffix(".md")) for p in mixed[:3]], mixed[0].relative_to("a"), mixed[1].joinpath("k", "l").stem)
where = Path("t.txt") if len(mixed) > 9 else PurePath("t.txt")
print(where.name, isinstance(where, Path), hasattr(where, "exists"), os.fspath(where), PurePath(*["a", "b"]))
x: Any = PurePath("dyn/amic.tar.gz")
print(x.name, x.with_name("n"), x.parent, x / "more", x.suffixes, x.is_absolute(), x.as_posix(), str(x), x == Path(x))
try:
    x.exists()
except AttributeError as e:
    print(e)
for p in mixed:
    if isinstance(p, Path):
        print(p, p.exists())
print(PurePath("a/b") < Path("a/c"), min(mixed), PurePath("a.b/c.d").match("*.d"))
