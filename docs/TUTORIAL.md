# Tutorial: your first translated program

This takes about five minutes. You need Python 3.13 and g++ 14 (or clang++ 19).
Run the commands from the PyToCPP folder.

## 1. Write a Python program

Save this as `scores.py`:

```python
import sys


class Player:
    def __init__(self, name):
        self.name = name
        self.points = []

    def add(self, points):
        self.points.append(points)

    def average(self):
        return sum(self.points) / len(self.points)


rounds = int(sys.argv[1]) if len(sys.argv) > 1 else 3
players = [Player("Ann"), Player("Bob")]
for n in range(1, rounds + 1):
    players[0].add(n * 10)
    players[1].add(n * n)

for p in sorted(players, key=lambda p: p.average(), reverse=True):
    print(f"{p.name:<5}{p.average():>8.2f}")
```

## 2. Run it as C++

```bash
./py2cpp scores.py --run
```

```
Ann     20.00
Bob      4.67
```

The first run takes several seconds because it compiles. After that it starts at once,
until you change the program. Arguments for your program go after `--`:

```bash
./py2cpp scores.py --run -- 5
```

## 3. Get the C++ code and a program file

```bash
./py2cpp scores.py --build
```

This writes the C++ code to `scores_cpp/scores.cpp` and the finished program to
`scores_cpp/scores`, which runs without Python: `./scores_cpp/scores 5`.
Change the Python file, not the C++ one: the C++ is written again every time.

## 4. See which types were found

```bash
./py2cpp scores.py --types
```

The output includes `points: list[int]`, although the program has no type hints. If you see
`Any`, that value has several types; it still works, but runs more slowly.

## 5. When something goes wrong

**The translator refuses the program.** It shows the place; rewrite that line:

```
bad.py:1:8: error: bytes constants are not supported
    data = b"abc"
           ^
```

**`OverflowError: integer result too large for 64 bits`.** Add `--bigint`, for example
for a program that prints `2 ** 100`.

Next: [the full documentation](GUIDE.md).
