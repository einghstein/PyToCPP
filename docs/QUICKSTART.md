# PyToCPP in one page

## What it does

PyToCPP translates a Python 3.13 program, including the modules of your own that it
imports, into readable C++20 and can compile and run the result.

- **Types are worked out for you.** Type hints are optional. A value that really has several
  types becomes a dynamic `py::Any`, which behaves like a Python object but is slower.
- **It should behave like Python.** Output, exceptions and exit codes are meant to match.
  Code it knows it cannot translate is refused, with the file and line number.
- **It is usually faster.** Measured speedups range from 2.6x (strings and dicts) to 41x
  (float maths). Code that stays dynamic gains little or nothing.

## What you need

Linux, Python 3.13, and g++ 14 or clang++ 19. There is nothing to install, except SDL2 for games
that use `pygame` (see [Games](../README.md#games)).

## How to run it

From the project folder, translate, compile and run a program in one step:

```bash
./py2cpp game.py --run
```

Arguments for your program go after `--`:

```bash
./py2cpp game.py --run -- 10 fast
```

Try the included dungeon game, played by the computer:

```bash
./py2cpp examples/dungeon.py --run -- --demo
```

The first run is slow because the C++ has to compile: about 6 seconds for a tiny program,
one to two minutes for the 1,000-line game. Running an unchanged program again starts at once.

| Command or option | Effect |
|---|---|
| `./py2cpp game.py` | only writes the C++, to `game_cpp/game.cpp` |
| `--build` | also compiles it, to `game_cpp/game` |
| `--types` | shows the type found for every variable; look for `Any` if a program is slow |
| `-o DIR` | chooses the output folder |
| `--bigint` | integers of unlimited size; without it, results over 64 bits raise `OverflowError` |
| `--copy-runtime` | copies the runtime in, so the output folder compiles elsewhere |
| `--debug` | compiles with memory checks instead of optimisation |

## What it supports

- **Language:** functions, closures, decorators, generators, comprehensions, `match`,
  exceptions, `with`, f-strings
- **Classes:** inheritance, properties, operators, dataclasses, enums, abstract classes
- **Library:** the common parts of `re`, `json`, `csv`, `math`, `random`, `datetime`,
  `collections`, `itertools`, `pathlib`, `struct`, `hashlib`, `threading` and others
- **Files:** text and binary files in every mode, with `bytes` and `bytearray`
- **Games:** the parts of `pygame` that simple 2D games use
- **NumPy:** arrays, most common functions, linear algebra and random numbers
- **Charts:** the usual charts of `matplotlib.pyplot`

## What it does not

- `async`, `eval`, `exec`, metaclasses and complex numbers
- pandas, SciPy and other compiled libraries (except `pygame`, NumPy and `matplotlib`)
- `re` on bytes, and less common modules such as `decimal`, `array` and `wave`

Threads take turns, as in standard Python, so they do not speed up calculations.

## Read more

[README](../README.md) has the full lists of features and limitations, [TUTORIAL](TUTORIAL.md)
and [GUIDE](GUIDE.md) go through its use, and [DESIGN](DESIGN.md) explains how it works inside.
