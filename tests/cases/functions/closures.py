def make_adder(n):
    def add(x):
        return x + n
    return add


add2, add10 = make_adder(2), make_adder(10)
print(add2(1), add10(1), add2(add10(0)))


def make_account(balance):
    def deposit(amount):
        nonlocal balance
        balance += amount
        return balance

    def peek():
        return balance

    return deposit, peek


dep, peek = make_account(100)
dep(50)
dep(-30)
print(peek())
dep2, peek2 = make_account(0)
dep2(1)
print(peek(), peek2())


def outer():
    log = []
    level = 0

    def middle():
        nonlocal level
        level += 1

        def inner():
            nonlocal level
            level += 10
            log.append(level)
        inner()
        log.append(level)

    middle()
    middle()
    return level, log


print(outer())
