# expect-error: __init_subclass__ in a class whose parent also has one
class A:
    def __init_subclass__(cls):
        print("A", cls.__name__)


class B(A):
    def __init_subclass__(cls):
        super().__init_subclass__()
        print("B", cls.__name__)


class C(B):
    pass
