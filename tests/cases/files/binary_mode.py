# expect-error: binary files are not supported
with open("x.bin", "rb") as f:
    print(f.read())
