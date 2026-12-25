# expect-error: cast
"""memoryview.cast() is refused."""
view = memoryview(bytearray(8))
print(view.cast("I")[0])
