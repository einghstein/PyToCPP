# expect-error: attaching a function to class 'A' at run time is not supported
class A:
    pass


A.f = lambda self: 1
print(A().f())
