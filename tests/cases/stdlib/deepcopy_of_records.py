import copy, re
from collections import Counter, OrderedDict, defaultdict, deque
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, time
from fractions import Fraction
from pathlib import Path
from typing import Any, NamedTuple, Optional
class P(NamedTuple):
    x: int
    tags: list[str]
@dataclass
class Rec:
    when: date
    at: Optional[datetime] = None
    took: timedelta = timedelta(1)
    clock: time = time(1, 2)
    where: Path = Path("a/b")
    part: Fraction = Fraction(1, 2)
    span: range = range(3)
    word: re.Pattern = re.compile("a+")
    counts: Counter = field(default_factory=Counter)
    point: Optional[P] = None
    extra: Any = None
r = Rec(date(2024, 1, 2), counts=Counter("aab"), point=P(1, ["t"]), extra=[P(2, ["u"]), Counter("zz"), date(2025, 1, 1), range(2), defaultdict(list, k=[1]), OrderedDict(b=[2]), deque([[1]]), {"p": P(3, [])}, (1, [2])])
d = copy.deepcopy(r); s = copy.copy(r)
print(d == r, d is r, s == r, d)
d.counts["a"] += 5; d.point.tags.append("new"); d.extra[0].tags.append("v"); d.extra[1]["z"] = 0; d.extra[4]["k"].append(2); d.extra[5]["b"].append(3); d.extra[6][0].append(9); d.extra[7]["p"].tags.append("w"); d.extra[8][1].append(4)
print(r); print(d); s.extra.append(1); print(len(r.extra), len(d.extra), d.extra[4]["new"], type(d.extra[4]).__name__)
q = copy.copy(r.extra[0]); q.tags.append("shared"); print(r.extra[0], q == r.extra[0], copy.copy(r.extra[1]), copy.deepcopy(r.point) == r.point, copy.copy(r.when) == r.when, r.word.pattern)
