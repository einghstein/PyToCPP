# expect-error: supported only if __init__ sets every attribute
class P:
    def __init__(self, full):
        self.a = 1
        if full:
            self.b = 2

    def __getattr__(self, name):
        return "hook " + name


print(P(True).b, P(False).b)
