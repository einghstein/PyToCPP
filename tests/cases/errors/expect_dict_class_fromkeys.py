# expect-error: has no attribute 'fromkeys'
class D(dict):
    pass


print(D.fromkeys("ab", 0))
