# expect-error: supported only where the dictionary is read at once
class A:
    def __init__(self): self.a = 1
    def d(self): return self.__dict__
print(A().d())
