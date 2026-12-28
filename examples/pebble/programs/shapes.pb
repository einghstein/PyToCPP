# Records with methods.
record Point(x = 0, y = 0) {
    fn plus(other) => Point(self.x + other.x, self.y + other.y)
    fn length() => sqrt(self.x ** 2 + self.y ** 2)
}

record Circle(center, radius) {
    fn area() => 3.141592653589793 * self.radius ** 2
    fn name() => "circle"
}

record Box(corner, width, height) {
    fn area() => self.width * self.height
    fn name() => self.width == self.height ? "square" : "box"
}

let shapes = [Circle(Point(1, 2), 1.5), Box(Point(), 3, 4), Box(Point(1), 2, 2)]
print(Point(3, 4).length(), Point(1, 2).plus(Point(5)), shapes[1])  # prints: 5.0 Point(x: 6, y: 2) Box(corner: Point(x: 0, y: 0), width: 3, height: 4)
for shape in shapes.sorted(fn(s) => s.area()) {
    print("{shape.name().pad(8)}{shape.area().fixed(2).pad(-8)}")
}
# prints: square      4.00
# prints: circle      7.07
# prints: box        12.00

let start = Point(1, 1)
let move = start.plus
start.x = 10
start.y += 5
print(move(Point(1, 1)), start == Point(10, 6), Point() == Point(0, 0))  # prints: Point(x: 11, y: 7) true true
try {
    start.z = 1
} catch problem {
    print(problem.kind, "-", problem.message)  # prints: name - Point has no field 'z'
}
