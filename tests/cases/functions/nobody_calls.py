"""Functions nobody calls keep the rest of the program typed, and those called in hidden ways still work."""


class Ball:
    count = 0

    def __init__(self, x, name):
        self.x = x
        self.name = name
        self.trail = [x]

    def move(self, dx):                 # nobody
        self.x += dx
        self.name = dx
        self.trail.append(dx)
        self.trail = [dx, dx]
        Ball.count = dx
        self.push(dx)

    def push(self, by):
        self.x += by
        return self.x

    def jump(self, by):                 # by name
        self.x += by

    def grow(self, by):                 # through a value
        self.x = by

    def swim(self, by):                 # through getattr
        self.x = by

    def fly(self, by=None):             # nobody
        self.x = by


class Heavy(Ball):
    def move(self, dx):                 # nobody
        super().move(dx * 2)
        self.x = helper(dx)

    @property
    def speed(self):
        return self.x

    @speed.setter
    def speed(self, v):                 # nobody
        self.x = v


def helper(v):                          # only from code that never runs
    global total
    total = v
    return v


def lonely(a, b):                       # nobody
    global total
    total += a
    ball.x = b
    ball.push(a)

    def inner(c):
        ball.x = c
    inner(a)
    return a.anything(b)


total = 1
ball = Ball(1.5, "ball")
print(ball.push(2), ball.x, ball.name, ball.trail, Ball.count, total)
mixed = [ball, 3, "text"]
for m in mixed:
    if hasattr(m, "jump"):
        m.jump(1)
        print(m.x)
actions = [ball.grow]
for a in actions:
    a(7)
print(ball.x)
getattr(ball, "swi" + "m")("deep")
print(ball.x)
heavy = Heavy(2, "h")
print(heavy.speed, heavy.x, heavy.push(3))
