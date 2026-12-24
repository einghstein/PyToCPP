from dataclasses import dataclass, field
class Root:
    def __init__(self): self.r = "root"; print("root init")
@dataclass
class A(Root):
    x: int = 1
    y: int = 2
class B(A):
    def __init__(self, z):
        super().__init__(z, y=9)
        self.z = z
b = B(5); print(b.x, b.y, b.z, b)
import itertools
ids = itertools.count(1)
@dataclass
class T:
    name: str
    tags: list[str] = field(default_factory=list)
    kind: str = "t"
    size: int = field(default=3, kw_only=True)
    def __post_init__(self): self.id = next(ids); print("post", self.name)
class U(T):
    def __init__(self, name, extra, **kw):
        super().__init__(name, size=len(name))
        self.extra = extra
class V(U):
    def __init__(self): super().__init__("v", "e"); T.__init__(self, "again", ["t"], kind="k")
@dataclass
class W(T):
    w: int = 0
    def __post_init__(self): super().__post_init__(); self.w += 1
class X(W):
    def __init__(self): super().__init__("x", w=5)
u, v, x = U("abc", 1), V(), X()
print(u, u.extra, v, v.id, x, x.id, u.tags is not v.tags, [(a.id, b.id) for a, b in [(T("p"), T("q"))]])
@dataclass
class G(U):
    g: int = 1
print(G("g", g=4), G("h"))
from dataclasses import asdict, astuple
@dataclass(order=True)
class KW:
    a: int = field(default=1, kw_only=True)
    b: str = "b"
    c: float = field(default=2.5, kw_only=True)
k = KW("q", c=0.5)
print(k, asdict(k), astuple(k), KW("a", a=2) > KW("z", a=1), vars(k), k == KW("q", a=1, c=.5))
match k:
    case KW(z): print(z)
