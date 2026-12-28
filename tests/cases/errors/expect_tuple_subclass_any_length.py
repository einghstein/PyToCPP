# expect-error: subclassing 'tuple' is not supported
class Items(tuple):
    def __new__(cls, xs):
        return tuple.__new__(cls, xs)


print(Items([1, 2]))
