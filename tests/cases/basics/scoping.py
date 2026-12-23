counter = 0
limit = 10


def bump():
    global counter
    counter += 1
    return counter


def shadow():
    counter = 100
    counter += 1
    return counter


def reads_global():
    return limit * 2


print(bump(), bump(), shadow(), counter, reads_global())
limit = 7
print(reads_global())

for i in range(3):
    last = i * i
print(i, last)

i = "outer"
squares = [i * i for i in range(4)]
print(i, squares)

if counter > 1:
    created_in_if = "yes"
print(created_in_if)


def define_global():
    global brand_new
    brand_new = [1, 2]


define_global()
brand_new.append(3)
print(brand_new)


def unbound(flag):
    if flag:
        value = 1
    return value


print(unbound(True))
try:
    unbound(False)
except UnboundLocalError as e:
    print(type(e).__name__, e)

try:
    print(never_defined)
except NameError as e:
    print(type(e).__name__, e)


def outer():
    x = "enclosing"

    def inner():
        return x + "!"

    x = "changed"
    return inner()


print(outer())
list_of_len = [len(w) for w in ("a", "bb")]
max_value = max(list_of_len)
print(max_value)
x = 5
del x
try:
    x
except NameError as e:
    print(e)
