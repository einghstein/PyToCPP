# expect-error: decorator
class Wrapper:
    def __init__(self, cls):
        self.cls = cls


def wrap(cls):
    return Wrapper(cls)


@wrap
class Thing:
    pass


print(type(Thing).__name__)
