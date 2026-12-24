class Shape:
    count = 0
    color = "red"
    sizes = [1, 2]
    scale = 1.5
    note = None

    @classmethod
    def create(cls):
        cls.count += 1
        return cls()

    def paint(self, c):
        self.color = c

    def bump(self):
        self.scale *= 2
        self.scale += 1

    def info(self):
        return f"{type(self).__name__} {self.color} {self.count} {self.sizes} {self.scale} {self.note}"


class Square(Shape):
    pass


class Circle(Shape):
    color = "blue"


class Ring(Circle):
    pass


a, b, c, d = Shape(), Square(), Circle(), Ring()
allofthem = [a, b, c, d]
def show(t):
    print("--", t)
    for x in allofthem:
        print("  ", x.info())
    print("  ", Shape.color, Square.color, Circle.color, Ring.color, Shape.scale, Ring.scale)
show("start")
Shape.color = "green"
show("Shape.color")
Square.color = "pink"
show("Square.color hides")
Shape.color = "black"
show("Shape.color again")
Circle.color = "white"
show("Circle.color")
Ring.color += "ish"
show("Ring.color +=")
d.paint("own")
a.color = "mine"
b.color += "!"
show("instances")
Shape.color = Circle.color = "end"
Square.color = "endsq"
show("after")
Shape.create(); Square.create(); Square.create(); Ring.create()
print(Shape.count, Square.count, Circle.count, Ring.count)
Shape.count = 100
print(Shape.count, Square.count, Circle.count, Ring.count)
a.bump(); d.bump(); Shape.scale = 7.0
show("scale")
Shape.sizes.append(3)
c.sizes = [9]
Shape.sizes = [0]
c.sizes.append(10)
b.sizes += [5]
Shape.sizes.append(77)
show("sizes")
Shape.note = "hello"
b.note = None
show("note")
for x in allofthem:
    x.color = x.color.upper()
show("upper")
