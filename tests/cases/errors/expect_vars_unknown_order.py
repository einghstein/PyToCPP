# expect-error: attribute .count. of class .A. is not set by a statement of __init__\(\) that always runs
class A:
    count = 0
    def __init__(self): self.b = 2
    def inc(self): self.count += 1
a = A(); a.inc(); print(vars(a))
