class Widget:
    count = 0
    registry = []
    prefix = "W"

    def __init__(self, label):
        Widget.count += 1
        self.id = Widget.count
        self.label = label
        self.registry.append(label)

    @classmethod
    def from_csv(cls, text):
        return [cls(part.strip()) for part in text.split(",")]

    @classmethod
    def tag(cls):
        return cls.prefix + str(cls.count)

    @staticmethod
    def valid(label):
        return label.isalnum()

    def code(self):
        return f"{self.prefix}-{self.id:03d}"


class Button(Widget):
    prefix = "B"


ws = Widget.from_csv("alpha, beta")
bs = Button.from_csv("ok,cancel")
print([w.code() for w in ws + bs])
print(Widget.count, Button.count, len(Widget.registry), Button.registry)
print(Widget.tag(), Button.tag(), ws[0].tag())
print(Widget.valid("abc"), Widget.valid("a b"), bs[0].valid(""))
print(type(bs[0]).__name__, type(ws[0]).__name__)
ws[0].prefix = "X"
print(ws[0].code(), ws[1].code(), Widget.prefix)
Widget.prefix = "Z"
print(ws[0].code(), ws[1].code(), bs[1].code())
