# expect-error: id\(\) of a function or class is not supported
def f(): pass
print(id(f) == id(f))
