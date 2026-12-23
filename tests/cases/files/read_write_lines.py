import os

path = f"/tmp/pytocpp_rw_{os.getpid()}.txt"

with open(path, "w", encoding="utf-8") as f:
    n = f.write("first line\n")
    f.write("second: žluťoučký kůň\n")
    f.writelines([f"row {i}\n" for i in range(3)])
    print("no newline at the end", 42, 2.5, sep=";", end="", file=f)
print(n, f.closed)

with open(path, encoding="utf-8") as f:
    print(repr(f.read()))

with open(path) as f:
    for number, line in enumerate(f, start=1):
        print(number, line.rstrip("\n"))

f = open(path)
print(repr(f.readline()), repr(f.read(9)), repr(f.readline()))
print(f.readlines())
print(repr(f.read()), repr(f.readline()), f.readlines())
f.seek(0)
print(next(f).strip(), f.mode, f.closed, f.readable(), f.writable())
f.close()

with open(path, "a") as out:
    out.write("\nappended")
print(open(path).read().splitlines()[-1], len(open(path).read()), os.path.getsize(path))

words = {}
with open(path) as f:
    for line in f:
        for word in line.split():
            words[word] = words.get(word, 0) + 1
print(sorted(words.items(), key=lambda kv: (-kv[1], kv[0]))[:4])

with open(path) as src, open(path + ".copy", "w") as dst:
    for line in src:
        if line.startswith("row"):
            dst.write(line.upper())
print(open(path + ".copy").read(), end="")
os.remove(path)
os.remove(path + ".copy")
print(os.path.exists(path))
