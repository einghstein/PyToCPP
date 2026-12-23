# expect-error: metaclass
class Meta(type):
    pass


class Thing(metaclass=Meta):
    pass


print(Thing())
