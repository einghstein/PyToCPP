"""A call can give a global another class after isinstance() or `case` has tested it."""
import state


class A:
    name = "a"


class B:
    name = "b"


x = A()


def change():
    global x
    x = B() if isinstance(x, A) else A()


def with_match():
    match x:
        case A():
            change()
            print(x.name)


def with_isinstance():
    if isinstance(x, B):
        change()
        print(x.name)


def with_assert():
    assert isinstance(x, A)
    print(x.name)
    change()
    print(x.name)


def nested(v):
    def put():
        nonlocal v
        v = B()
    match v:
        case A():
            put()
            return v.name


def outside():
    global state
    if isinstance(state.current, state.Red):
        print(state.current.name, state.current.level)
        state.turn()
        print(state.current.name)


with_match()
with_isinstance()
with_assert()
print(nested(A()))
outside()
y = A()
if isinstance(y, A):
    change()
    print(y.name, x.name)
