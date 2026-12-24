class Counter:
    total = 0
    limit = 3
    names = []
    unit = "u"
    def __init__(self):
        type(self).total += 1
        self.__class__.limit += 1
        self.id = self.total
        type(self).names = type(self).names + [self.id]
    def set_unit(self, u):
        self.unit = u
    def class_unit(self):
        return type(self).unit + "/" + self.unit
    def label(self):
        return type(self).describe(self.id) + type(self).__name__
    @staticmethod
    def describe(n):
        return f"#{n} "
    def fresh(self):
        type(self).made = self.id
        return type(self).made
class Sub(Counter):
    @staticmethod
    def describe(n):
        return f"sub{n} "
class Deep(Sub):
    limit = 100
    unit = "deep"
Counter(); Sub(); x = Sub(); d = Deep()
print(Counter.total, Sub.total, x.id, Counter.limit, Sub.limit, Deep.total, Deep.limit)
print(Counter.names, Sub.names, Deep.names)
d.set_unit("mine")
print(d.class_unit(), x.class_unit(), d.label(), x.label())
print(d.fresh(), x.fresh(), Deep.made, Sub.made)
things = [Counter(), x, d]
for t in things:
    type(t).total *= 10
    print(t.total, type(t).total, Counter.total, Sub.total, Deep.total)
