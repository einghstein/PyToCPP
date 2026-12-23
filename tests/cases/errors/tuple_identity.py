# expect-error: .is. between tuples is not supported
a = (1, 2)
b = a
print(a is None)
print(a is b)
