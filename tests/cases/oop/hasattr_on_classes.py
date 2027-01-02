"""hasattr() and getattr() on a class."""
class A:
    size = 3

    def run(self):
        return 1

    @classmethod
    def check(cls):
        return hasattr(cls, "kind"), hasattr(cls, "size"), getattr(cls, "kind", "none"), getattr(cls, "size")


class B(A):
    kind = "x"


class C(A):
    pass


print(A.check(), B.check(), C.check(), hasattr(B, "kind"), hasattr(C, "kind"))
print(hasattr(B, "run"), hasattr(B, "walk"), getattr(B, "kind"))
