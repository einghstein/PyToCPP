from typing import Any, Callable
say = print
say("a", 1, sep="-", end="!\n"); say()
class Log:
    def __init__(self, out: Callable[..., Any] = print): self.out = out
    def __call__(self, *a): self.out("[log]", *a)
Log()("x", 2); Log(lambda *a: print(len(a)))(1, 2)
d = {"p": print, "r": repr}; d["p"]("q", 3); list(map(print, [1, 2])); print(d["p"] is print)
def run(f, *a, **k): return f(*a, **k)
print(run(print, 1, 2, sep="+"), run(max, 3, 4))
