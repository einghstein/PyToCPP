# PyToCPP

Translates Python 3.13 programs into readable C++20.

```python
class Dog:
    def __init__(self, name):
        self.name = name

    def speak(self):
        return f"{self.name} says woof"
```

becomes

```cpp
void Dog::__init__(py::Str name) {
    this->name = name;
}

py::Str Dog::speak() {
    return py::fmt("{} says woof", name);
}
```

Type hints are optional: types are worked out from the whole program. Where a value
really has several types, it becomes a dynamic `py::Any`, which behaves like a
Python object.

## Use

New here? [docs/QUICKSTART.md](docs/QUICKSTART.md) is the one-page version.

You need Python 3.13 and g++ 14 or clang++ 19. There is nothing to install.

| Command | What it does |
|---|---|
| `./py2cpp game.py` | writes `game_cpp/game.cpp` and prints how to compile it |
| `./py2cpp game.py --build` | also compiles it to `game_cpp/game` |
| `./py2cpp game.py --run` | translates, compiles and runs (put program arguments after `--`) |
| `./py2cpp game.py --types` | shows the type found for every variable |
| `./py2cpp game.py --copy-runtime` | makes the output folder self-contained |

| Option | Effect |
|---|---|
| `--bigint` | integers of unlimited size. Without it they are 64-bit, and a result that is too large raises `OverflowError` |
| `--fast-float` | a variable that holds both ints and floats becomes a float: faster, but `1` may print as `1.0` |
| `--cxx clang++` | choose the compiler |
| `--debug` | compile with checks for memory errors instead of optimisation |

Compiling takes a while because the runtime is large: about 6 seconds for a tiny program,
12 with regular expressions, and 30 for 100 lines that mix dataclasses, regex, JSON, CSV
and threads. Running an unchanged program again with `--run` starts at once.

## Speed

`python3 tests/bench.py` on the development machine:

| Program | Python | C++ | Speedup |
|---|---|---|---|
| nbody (float maths) | 0.94 s | 0.023 s | 41x |
| spectral_norm (float maths, lists) | 0.72 s | 0.026 s | 28x |
| sieve (integers, lists) | 0.54 s | 0.026 s | 21x |
| particles (many objects) | 1.65 s | 0.087 s | 19x |
| word_count (strings, dicts) | 0.76 s | 0.295 s | 2.6x |
| `examples/dungeon.py --demo --quiet --seed 8` (a whole game) | 0.67 s | 0.10 s | 6.6x |
| the same game with `--plain` instead of `--quiet` (draws every frame) | 1.12 s | 0.23 s | 4.8x |

The last two rows are processor time and not part of `bench.py`.

Code whose types stay dynamic (`py::Any`) gains much less and can even be a little slower
than Python. `--types` shows where that happens. Common causes:

- **Values from `json.loads`** are dynamic, and so is every variable or field they are stored
  in. Convert them on the way in: `self.turn = int(state["turn"])`. A type hint alone does
  not help here.
- **`setattr` with a variable name** and a dynamic value makes the fields it can reach
  dynamic. With a value of a known type it costs nothing. A fixed list of names, as in
  `for name in ("hp", "xp")`, limits it to those fields.
- **`getattr` with a variable name** makes every attribute it can reach dynamic. A name with a
  fixed start or end, as in `getattr(self, f"visit_{kind}")`, reaches only those that fit.
- **Ints and floats** mixed in one variable.
- **Exceptions** cost about 4 times as much as in Python (1.7 against 0.4 microseconds each),
  so avoid them in inner loops. Leaving a generator early while it is inside `try` or `with`
  counts as one.
- **Methods whose decorator takes `*args, **kwargs`** run at about Python's speed; with
  written-out parameters they are as fast as other methods.

## Example

`examples/dungeon.py` is a 1,000-line dungeon game for the terminal. Play it with
`./py2cpp examples/dungeon.py --run`, or let the computer play with
`./py2cpp examples/dungeon.py --run -- --demo`. Compiling it takes one to two minutes; after that `--run` starts at once.

## What works

- **Language:** functions, closures, decorators (on functions and methods), generators, comprehensions, `match`,
  exceptions with `finally`, `with`, f-strings, slicing, unpacking, `*args`/`**kwargs`
- **Classes:** inheritance (also multiple), properties, operator overloading,
  dataclasses, enums (also `class Kind(str, Enum)`), named tuples, abstract classes,
  iterators, context managers, private `__names`, `functools.singledispatch`
- **Projects** of several modules and packages
- **Bytes:** `bytes` and `bytearray` with all their methods, `encode` and `decode`,
  `int.from_bytes` and `to_bytes`, `b"%d"` formatting, `__bytes__` in your own classes
- **Files:** `open()` in every text and binary mode, `with`, reading line by line, `seek`,
  `print(..., file=f)` (`f` can be an object of your own with a `write` method),
  `read_bytes()`, `sys.stdin.buffer` and `sys.stdout.buffer`, `io.StringIO` and `io.BytesIO`.
  Text files are in UTF-8 (with or without a byte order mark), ASCII or Latin-1
- **Library:** `base64 binascii bisect collections copy csv datetime enum fractions functools
  hashlib heapq hmac io itertools json math operator os pathlib queue random re statistics
  string struct sys textwrap threading time` and `concurrent.futures`, each with its commonly
  used functions, and `html.escape`, `zlib.crc32` and `zlib.adler32`. Seeded `random` gives
  the same numbers as Python.

## Limitations

**Rejected, with file and line number**

- `async`/`await`, `eval`, `exec`, metaclasses, changing classes at run time
- complex numbers, `memoryview`, and `re` on bytes (decode them to a string first)
- `__new__`, `__getattr__`, `__del__`, `__init_subclass__`, descriptors, deleting attributes
- `vars(x)` and `x.__dict__` where the dictionary is kept or changed instead of read at once, or
  where the order of the attributes is not certain, for example because `__init__` sets one
  of them only in some cases
- classes based on `list`, `dict`, `bytes` or another built-in type (exceptions are fine)
- your own decorators on methods in four cases: together with `@classmethod`; above `@property`
  or `@staticmethod` (below them they work); in a class that is inside a function or another
  class; and when the decorator is itself a class
- two unrelated parents that set the same field
- enums with several bases, except `(str, Enum)` and `(int, Enum)`; `auto()` in `(str, Enum)`
- `id()` of a function or class; attributes of your own on a function (`f.calls = 0`)
- NumPy, pandas and other compiled libraries, and standard modules not listed above

**Behaves differently from Python**

- Threads take turns, as in standard Python. They make waiting faster, not calculations.
- Objects that refer to each other in a circle are never freed.
- When a generator is left early, its `finally` and `with` clean-up can run a little later
  (at the end of the statement), and nested generators can clean up in another order.
- `is` between two tuples is refused; `is None` works.
- Endless recursion ends the program with `RecursionError`; it cannot be caught.
- There are no traceback objects: the third argument of `__exit__` is always `None`.
- `sum()` of an empty list of floats is `0.0`, not `0`.
- Sorting a list that contains `NaN` can give a different order.
- Sets of strings may print in another order (Python's own order changes on every run).
- `IntFlag | int` gives a plain int.
- With `--bigint`, `range()` is still limited to 64 bits.
- Encodings other than UTF-8, UTF-16, UTF-32, ASCII and Latin-1 raise `LookupError`, and so does
  a text file in UTF-16 or UTF-32.
- Bytes written to `sys.stdout.buffer` always appear in the order of the program. Python can show
  them before earlier `print` output that was not flushed.
- `print(re.I)` shows the number `2`; other flags are plain numbers too.
- Calling a method on a variable that is unexpectedly `None` raises `AttributeError` as in
  Python, but the message does not always name the method.
- `f(*x)` and `[*x]` with something that cannot be looped over raise `TypeError` as in
  Python, but the message is the shorter `'NoneType' object is not iterable`.
- An error from `os.rename` or `Path.rename` names only the first of the two files.
- Uncaught exceptions print the final error line, without the list of calls.

**Missing parts:** `re` has no `\N{...}`; `csv` has no dialects, `escapechar`
or `strict`.

A type hint is a hint: if the program passes something else, the variable becomes
dynamic instead of being converted.

## Development

| Path | Contents |
|---|---|
| `pytocpp/loader.py`, `pytocpp/infer/` | reading the program and working out types |
| `pytocpp/codegen/` | writing C++ |
| `pytocpp/stubs/` | what the runtime offers, in `.pyi` form |
| `runtime/pyrt/` | the C++ runtime (headers only) |
| `docs/DESIGN.md` | how the parts fit together |

`python3 tests/run.py [filter] [-j N]` runs the programs in `tests/cases` with Python
and as C++ and compares output and exit code. `python3 tests/bench.py` measures speed.
