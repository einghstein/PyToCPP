class Widget:
    def __init__(self, name, *, width=10, color="red", tags=()):
        self.name = name
        self.width = width
        self.color = color
        self.tags = list(tags)

    def show(self, prefix="", *more, sep=" "):
        return sep.join([prefix + self.name, str(self.width), self.color, *self.tags, *map(str, more)])


class Button(Widget):
    def __init__(self, name, on_click=None, **options):
        super().__init__(name, **options)
        self.on_click = on_click

    def show(self, *args, **kwargs):
        return "[" + super().show(*args, **kwargs) + "]"


class Fancy(Button):
    def __init__(self, *args, **kwargs):
        kwargs.setdefault("color", "gold")
        Button.__init__(self, *args, **kwargs)
        self.extra = len(args) + len(kwargs)

    def show(self, *args):
        return "~" + Widget.show(self, *args, sep="-") + "~"


class AppError(Exception):
    def __init__(self, message, *, path=None, line=None):
        super().__init__(message)
        self.path = path
        self.line = line


class NameMissing(AppError):
    def __init__(self, name, **where):
        super().__init__(f"{name!r} is missing", **where)
        self.name = name


w = Widget("w", width=3)
b = Button("b", print, width=4, tags=["x", "y"])
f = Fancy("f", width=5)
for item in (w, b, f):
    print(item.show(), item.show("> "), item.show("> ", 1, 2.5))
print(b.show(sep="/"), f.extra, f.color, f.on_click)
for bad in (lambda: Button("q", size=3), lambda: Fancy(), lambda: Fancy("a", None, name="b"), lambda: b.show(nothing=1)):
    try:
        bad()
    except TypeError as e:
        print("TypeError:", e)
for where in ({}, {"path": "a.txt"}, {"line": 3, "path": "b"}):
    try:
        raise NameMissing("x", **where)
    except AppError as e:
        print(e, e.path, e.line, type(e).__name__)
