# expect-error: f\(\) got an unexpected keyword argument .x.
from functools import singledispatch

@singledispatch
def f(x): return 1
@f.register
def _(x: int): return 2
print(f(x=3))
