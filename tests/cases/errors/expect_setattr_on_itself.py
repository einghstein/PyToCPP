# expect-error: __setattr__ that stores attributes of the object itself
class P:
    def __init__(self):
        self.a = 1

    def __setattr__(self, name, value):
        super().__setattr__(name, value)


print(P().a)
