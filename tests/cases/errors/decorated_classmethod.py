# expect-error: user decorators on class methods are not supported
def log(f):
    def w(*a, **k):
        return f(*a, **k)
    return w
class A:
    @classmethod
    @log
    def m(cls):
        return 1
print(A.m())
