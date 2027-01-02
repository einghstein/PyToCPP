# expect-error: cannot tell that 'B' has a parent with __init_subclass__
class A:
    def __init_subclass__(cls):
        print("A", cls.__name__)


Base = A


class B(Base):
    pass
