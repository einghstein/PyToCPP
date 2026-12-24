def apply(xs, key=None, on_done=None):
    out = [key(x) if key is not None else x for x in xs]
    if on_done:
        on_done(out)
    return out
print(apply([1, 2]))
class Button:
    def __init__(self, label, command=None):
        self.label, self.command = label, command
        self.parent = None
    def click(self):
        if self.command:
            return self.command()
        return "no command"
    def root(self):
        node = self
        while node.parent is not None:
            node = node.parent
        return node.label
b = Button("ok"); print(b.click(), b.root())
def boom():
    f = None
    try: f(1)
    except TypeError as e: print(e)
    try: print(f.name)
    except AttributeError as e: print(e)
    try: f.run(2)
    except AttributeError as e: print(e)
    try: print(f + 1)
    except TypeError as e: print(e)
    try: print(f[0])
    except TypeError as e: print(e)
    try:
        for x in f: pass
    except TypeError as e: print(e)
    try: print(len(f))
    except TypeError as e: print(e)
boom()
