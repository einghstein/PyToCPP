# expect-error: subclassing .str. is not supported
class Text(str):
    known = {}

    def __new__(cls, text):
        if text not in cls.known:
            cls.known[text] = str.__new__(cls, text)
        return cls.known[text]


print(Text("a") is Text("a"))
