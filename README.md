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

Code whose types stay dynamic (`py::Any`) gains much less and can even be a little slower
than Python. Methods whose decorator takes `*args, **kwargs` also run at
about Python's speed; with written-out parameters they are as fast as other methods. `--types` shows where that happens; adding a type hint or not mixing ints and
floats in one variable often helps.

## What works

- **Language:** functions, closures, decorators (on functions and methods), generators, comprehensions, `match`,
  exceptions with `finally`, `with`, f-strings, slicing, unpacking, `*args`/`**kwargs`
- **Classes:** inheritance (also multiple), properties, operator overloading,
  dataclasses, enums, named tuples, abstract classes, iterators, context managers
- **Projects** of several modules and packages
- **Text files:** `open()` in every text mode, `with`, reading line by line, `seek`,
  `print(..., file=f)`, in UTF-8, ASCII or Latin-1
- **Library:** `bisect collections copy csv datetime enum fractions functools heapq
  itertools json math operator os pathlib queue random re statistics string sys threading
  time` and `concurrent.futures`, each with its commonly used functions. Seeded `random`
  gives the same numbers as Python.

## Limitations

**Rejected, with file and line number**

- `async`/`await`, `eval`, `exec`, metaclasses, changing classes at run time
- `bytes` and therefore binary files (`"rb"`, `read_bytes()`), complex numbers
- `__new__`, `__getattr__`, `__del__`, `__init_subclass__`, descriptors, deleting attributes,
  `vars()` and `__dict__`
- classes based on `list`, `dict` or another built-in type (exceptions are fine)
- your own decorators on methods in four cases: together with `@classmethod`; above `@property`
  or `@staticmethod` (below them they work); in a class that is inside a function or another
  class; and when the decorator is itself a class
- a class attribute that is both changed on the class later and set on instances
- an exception class with two exception parents; two unrelated parents that set the same field
- NumPy, pandas and other compiled libraries, and standard modules not listed above

**Behaves differently from Python**

- Threads take turns, as in standard Python. They make waiting faster, not calculations.
- Objects that refer to each other in a circle are never freed.
- Endless recursion ends the program with `RecursionError`; it cannot be caught.
- `sum()` of an empty list of floats is `0.0`, not `0`.
- Sorting a list that contains `NaN` can give a different order.
- Sets of strings may print in another order (Python's own order changes on every run).
- `IntFlag | int` gives a plain int.
- With `--bigint`, `range()` is still limited to 64 bits.
- `print(re.I)` shows the number `2`; other flags are plain numbers too.
- Calling a method on a variable that is unexpectedly `None` raises `AttributeError` as in
  Python, but the message does not always name the method.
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
