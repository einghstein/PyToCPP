import os
path = "pytocpp_z3.txt"
with open(path, "w") as f:
    f.write("one\n")
    try:
        f.read()
    except ValueError as e:
        print("value", type(e).__name__, e, isinstance(e, OSError))
with open(path) as f:
    try:
        f.write("x")
    except OSError as e:
        print("os", type(e).__name__, e, isinstance(e, ValueError))
f = open(path); f.close()
try:
    f.read()
except ValueError as e:
    print("closed", type(e).__name__, e)
os.remove(path)
