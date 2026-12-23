# expect-error: only simple names can be assigned in a class body
class A:
    a, b = 1, 2
    a, b = b, a


print(A.a)
