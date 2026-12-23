import sys

print("a", "b", "c", sep="")
print("a", "b", "c", sep=", ", end=".\n")
print()
print("no newline", end="")
print(" ... continued")
print(1, 2.5, None, True, "s", [1], (2,), {3}, {"k": "v"}, sep="|")
for i in range(5):
    print(i, end=" " if i < 4 else "\n")
print("to stdout", file=sys.stdout)
sys.stdout.write("written\n")
print(*[1, 2, 3])
print(*"abc", sep="-")
print("x\ny", "z", sep="\n")
print("tab", "sep", sep="\t", flush=True)
print([], (), {}, set(), "", sep=";")
print((1,), ((1, 2), 3), [[]], [()], [{}])
print("multi", "part", sep=" / ", end=" <end>\n")
args = ["x", "y"]
print("args:", *args, "done")
