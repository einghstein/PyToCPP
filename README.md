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

To call it as `pytocpp` from any folder, make a link to it once, from the folder of this README
(`~/.local/bin` must be on your `PATH`, as it is on most systems):

```bash
ln -s "$PWD/py2cpp" ~/.local/bin/pytocpp
```

| Command | What it does |
|---|---|
| `./py2cpp game.py` | only translates: writes `game_cpp/game.cpp`, compiles nothing and prints how you can |
| `./py2cpp game.py --build` | also compiles it to `game_cpp/game` |
| `./py2cpp game.py --run` | translates, compiles and runs (put program arguments after `--`) |
| `./py2cpp game.py --types` | shows the type found for every variable |
| `./py2cpp game.py --copy-runtime` | makes the output folder self-contained |

| Option | Effect |
|---|---|
| `--bigint` | integers of unlimited size. Without it they are 64-bit, and a result that is too large raises `OverflowError` |
| `--fast-float` | a variable that holds both ints and floats becomes a float: faster, but `1` may print as `1.0` |
| `--trust-annotations` | annotations that name your classes, lists, dicts and sets are promises: somewhat faster where such values come out of mixed containers (Pebble: 10 to 40 %). A value of another type raises `TypeError` where Python would go on |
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

`examples/minidb/` is a project of 15 files (2,500 lines): a small SQL database with a
B+ tree, transactions and a file format of its own. Try
`./py2cpp examples/minidb/main.py --run -- -f examples/minidb/demo.sql`.

`examples/quill/` is a site generator (24 files, 3,500 lines): it turns Markdown files into web
pages, with its own template language, TOML reader, plugins and a cache. Its templates look up
attributes by name, so most of it stays dynamic. Try
`./py2cpp examples/quill/main.py --run -- build examples/quill/site -o /tmp/quill-site`.

`examples/harbor/` simulates a container port (16 files, 2,000 lines): ships, cranes and trucks are
generators that wait for events, and it compares planning rules on several threads. Try
`./py2cpp examples/harbor/main.py --run -- run examples/harbor/scenarios/small.toml`.

`examples/forge/` is a small build tool (14 files, 1,200 lines): it reads tasks from an INI file, finds out
which of them are out of date, runs their commands on several threads and writes reports. Try
`./py2cpp examples/forge/main.py --run -- -C examples/forge/demo run all`.

`examples/pebble/` is a small programming language (17 files, 3,400 lines): lexer, parser, a compiler to
bytecode, a virtual machine, a formatter, a profiler and a prompt, with nine programs written in it. Try
`./py2cpp examples/pebble/main.py --run -- run examples/pebble/programs/life.pb`.

## What works

- **Language:** functions, closures, decorators (on functions, methods and classes), generators, comprehensions, `match`,
  exceptions with `finally`, `with`, f-strings, slicing, unpacking, `*args`/`**kwargs`
- **Classes:** inheritance (also multiple), properties, operator overloading,
  dataclasses, enums (also `class Kind(str, Enum)`), named tuples, abstract classes,
  iterators, context managers, private `__names`, `functools.singledispatch` (also for methods), base classes from
  `collections.abc` (`class Env(Mapping[str, int])` gets `get`, `items`, `in` and so on),
  `isinstance` with those and with your own `@runtime_checkable` protocols, classes held in
  variables (`registry[name] = cls`, then `cls.title`, `cls.create()` or `cls(x)`)
- **Projects** of several modules and packages
- **Installed packages** written in Python, found automatically; see [Installed packages](#installed-packages)
- **Bytes:** `bytes` and `bytearray` with all their methods, `encode` and `decode`,
  `int.from_bytes` and `to_bytes`, `b"%d"` formatting, `__bytes__` in your own classes,
  `memoryview` (without `cast()`)
- **Files:** `open()` in every text and binary mode, `with`, reading line by line, `seek`,
  `print(..., file=f)` (`f` can be an object of your own with a `write` method),
  `read_bytes()`, `sys.stdin.buffer` and `sys.stdout.buffer`, `io.StringIO` and `io.BytesIO`.
  Text files are in UTF-8 (with or without a byte order mark), ASCII, Latin-1 or Windows-1252
- **Async:** `async def`, `await`, `async for`, `async with`, async generators and `except*`, with `asyncio`:
  tasks, `gather`, `TaskGroup`, timeouts, locks and queues, in the same order as Python
- **Library:** `argparse array asyncio atexit base64 binascii bisect calendar codecs collections colorsys configparser
  contextlib copy copyreg csv datetime decimal difflib enum errno fnmatch fractions functools getopt glob
  graphlib hashlib heapq hmac html io itertools json keyword logging math operator os pathlib
  pickle platform pprint queue random re sched secrets shlex shutil socket stat statistics string struct
  subprocess sys tempfile textwrap threading time timeit tomllib traceback unittest uuid weakref`,
  `concurrent.futures`, `urllib.parse` and `xml.etree.ElementTree`, each with its commonly used
  functions, and `types.SimpleNamespace`, `xml.sax.saxutils.escape`, `zlib.crc32` and
  `zlib.adler32`. Seeded `random` gives the same numbers as Python, and `decimal` the same digits.
  The [guide](docs/GUIDE.md#supported-modules) says what is missing in each
- `unicodedata`, `warnings` (messages without file and line) and the `punycode` encoding
- **pygame:** what simple 2D games use, nearly always with the same pixels as pygame; see [Games](#games)
- **NumPy:** arrays, about 330 functions, linear algebra and random numbers; see [NumPy](#numpy)
- **matplotlib:** the usual charts of `matplotlib.pyplot`, drawn without Python or matplotlib; see [Charts](#charts)

## Installed packages

`import` also finds packages that are installed for `python3`, or in the active virtual environment
(`VIRTUAL_ENV`). They are translated together with the program, so it needs no Python to run. Only
the parts the program can reach are translated: an unsupported function that nobody calls does no
harm. Anything unsupported in the parts that are needed gives an error with file and line.

Small programs that use these packages (as installed by Debian 13) print the same as in Python:
`packaging`, `idna`, `platformdirs`, `cycler`, `dateutil.easter`, `fontTools.misc` (rounding, boxes,
transforms), `pygments.util`, `webencodings`, `distro`, `cssselect`, `dotenv` and `olefile` (reading).
That covers the functions those programs call, not whole packages.

- Packages with parts in C (pandas, SciPy, lxml) are refused, except [pygame](#games), [NumPy](#numpy) and [matplotlib](#charts). If a package brings a slower version
  in Python for computers without its C part, that version is used.
- Larger packages often need something that is missing here. BeautifulSoup, and `soupsieve` with it,
  uses more of Python than is supported; others import `inspect`, `importlib` or `ast`.
- `dotenv` looks for `.env` from the folder of the file that calls it. That folder is fixed when
  translating, so all files that import `dotenv` must be in one folder.
- An optional package that is not installed raises `ModuleNotFoundError` when its import runs.
- `sys.path` holds only the folder of the translated program.
- Big packages make compiling slower: `idna` with its tables takes about a minute.

## Games

`pygame` programs become C++ programs that use SDL2 directly, without Python or pygame:

```bash
./py2cpp examples/starfall/main.py --run
```

`examples/starfall/` is a small space shooter in 6 files, with sprites, masks, rotated pictures and
sounds made by the program itself. With `-- --demo 2400` it plays by itself, without a window.
That demo takes about 1.8 s of processor time as C++ and 3.9 s in Python. Games gain less than other
programs, because most of the work is drawing, and pygame does that in C already.

Compiling pygame programs needs the SDL2 packages. On Debian and Ubuntu:

```bash
sudo apt install libsdl2-dev libsdl2-image-dev libsdl2-ttf-dev libsdl2-mixer-dev pkg-config
```

| Part | What is there |
|---|---|
| Window and time | `display`, `time` (`Clock`, `wait`, `set_timer`) |
| Input | `event`, `key`, `mouse` |
| Pictures | `Surface` with every blend mode, `draw`, `image` (PNG, JPEG, BMP, TGA and others), `transform`, `mask` |
| Text and sound | `font` (`Font`, `SysFont`), `mixer` (`Sound`, `Channel`), `mixer.music` |
| Helpers | `Rect`, `Color`, `Vector2`, `Vector3`, `sprite`, `locals` |

Not there: `joystick`, `surfarray`, `sndarray`, `gfxdraw`, `freetype`, `FRect`, `camera`, `midi`, OpenGL,
`sprite.LayeredDirty` and cursors made from pictures. Differences:

- The program does not print pygame's greeting.
- `image.tobytes(s, "RGBA")` of a picture without transparency always has alpha 255; some versions of pygame
  put other numbers there.
- `image.frombuffer` takes only `bytes`, and `Sound(array=...)` is not supported.
- `Font(None, size)` uses pygame's own font, `freesansbold.ttf`. If pygame is not installed on the
  computer where the game runs, put that file next to the program.
- Pictures and sounds are not built into the program: ship the files with it.

## NumPy

`import numpy as np` works without NumPy: the arrays are written in C++ as part of the runtime.
They follow NumPy 2, so results, types, printed text and error messages are the same, with the
exceptions below.

| Part | What is there |
|---|---|
| Types | `bool`, `int8` to `int64`, `uint8` to `uint64`, `float32`, `float64` |
| Arrays | up to 8 axes, views, slices, masks, lists of positions, `...`, `np.newaxis`, broadcasting |
| Functions | maths, sums and statistics, sorting, joining and splitting, sets, `where`, `einsum`, `vectorize`, `polyfit`, `np.mgrid`, `np.r_` and more |
| Pictures, signals | `pad` in most modes, `sliding_window_view`, `gradient`, `block`, `correlate`, windows such as `hanning`, `unwrap`, `histogram2d`, `take_along_axis`, `tensordot` |
| Forms of functions | `out=` and `.at`, `.outer`, `.reduce`, `.accumulate` of the common ones, such as `np.add.at`; `where=` of `add`, `divide`, `log`, `sqrt` and the like, together with `out=` |
| Files | `save`, `load`, `savez`, `savez_compressed` (`.npy`, `.npz`), `savetxt`, `loadtxt` |
| `np.linalg` | `solve`, `inv`, `det`, `norm`, `eigh`, `svd`, `qr`, `lstsq`, `pinv`, `cholesky`, `matrix_rank` and more, for single matrices |
| `np.random` | `default_rng` and the older `np.random.seed`, `rand`, `randint`, `normal`, `choice`, `shuffle`, and `exponential`, `poisson`, `binomial`, `gamma`, `beta` and about 15 more distributions: the same numbers for the same seed |

The exact list is in `pytocpp/stubs/numpy.pyi`, `numpy.linalg.pyi` and `numpy.random.pyi`. Something
that is not there gives an error with the line number.

Work on whole arrays gains nothing, because NumPy does it in C already: most functions take one to two times
as long here. Loops over single elements (`a[i, j] = a[i - 1, j] * 0.5`) are about
4 times faster than in Python. Use a plain `list[float]` where a loop needs only single numbers: that is faster still.

The first NumPy program takes longer to compile, because NumPy's part is compiled once and
kept. If you compile the generated C++ yourself instead of with `--build`, it is compiled every time.

Not there: complex numbers, texts, dates and objects in arrays, `float16`, named fields, `np.fft`, `np.ma`,
`np.polynomial`, `np.testing`, `np.linalg.eig`, `where=` in sums, and the distributions `multivariate_normal`,
`hypergeometric`, `vonmises`, `wald`, `zipf` and `logseries`. Differences:

- The last digit can differ in matrix products, `np.linalg`, and `exp`, `sin` and the like of `float32`. It also
  differs between two computers with NumPy.
- `eigh`, `svd` and functions built on them may give a vector with the opposite sign, which is equally right.
- Warnings such as `RuntimeWarning: divide by zero` are not printed.
- `argsort` always keeps equal elements in order, as `kind="stable"` does.
- A seed must be a whole number, or for `default_rng` also a list of them.
- `np.gradient` of an array with several axes gives several arrays: unpack them at once
  (`gy, gx = np.gradient(a)`) or name one with `axis=`. `g = np.gradient(a)` raises `ValueError` when it runs.
- `partition` and `argpartition` sort completely, so the elements beside the chosen one can be in another order.
- `savez_compressed` writes the same file as `savez`, not compressed. Both kinds can be read.

## Charts

Programs that use `matplotlib.pyplot` draw their charts themselves; neither Python nor matplotlib is needed to
run them. The charts look like matplotlib's, but the pixels are not the same.

- **Charts:** `plot`, `scatter`, `bar`, `barh`, `hist`, `pie`, `boxplot`, `errorbar`, `fill_between`, `fill`, `stackplot`, `step`,
  `stem`, `imshow`, `pcolormesh`, `semilogx`, `semilogy`, `loglog`, `axhline`, `axvline`, `axhspan`, `axvspan`, `hlines`, `vlines`
- **Text and axes:** titles, labels, `legend`, `grid`, `text`, `annotate`, `bar_label`, limits, ticks, log scales, `twinx`, `colorbar`,
  spines, and simple formulas such as `$x^2$`
- **Layout:** `figure`, `subplots`, `subplot`, `subplot2grid`, `tight_layout`, `subplots_adjust`, `suptitle`
- **Output:** `savefig` to PNG and SVG, and `show()` in a window (needs SDL2 when the program runs; close it with q)

What is different:

- Anything else, such as 3D, polar and contour plots, animations and other styles, is refused with a message, either when
  translating or, for unknown arguments, as an exception when the program runs.
- `hist()`, `get_xlim()` and the like give plain lists and floats, not NumPy's, so printing them looks different.
- The rows and columns of `subplots()` must be written as numbers, or use `squeeze=False`. Use `axes[r, c]`, `axes[r][c]`
  or `axes.flat`; slices such as `axes[:, 0]` are refused.
- The only font is DejaVu Sans, matplotlib's default.

## Limitations

**Rejected, with file and line number**

- `eval`, `exec`, metaclasses, changing classes at run time
- async generator expressions (use a list `[... async for ...]`), and the parts of `asyncio` that wait for
  files, sockets, processes or threads
- a module kept in a variable or list; `getattr(math, name)` works for names written as strings in the same file
- complex numbers, `memoryview.cast()`, and `re` on bytes (decode them to a string first)
- `__new__`, `__del__`, class keyword arguments without `__init_subclass__`, descriptors, deleting attributes
- `vars(x)` and `x.__dict__` where the dictionary is kept or changed instead of read at once, or
  where the order of the attributes is not certain, for example because `__init__` sets one
  of them only in some cases
- classes based on `set`, `int`, `Counter` or another built-in type. Fine are `list`, `dict`, `OrderedDict`,
  `defaultdict`, `str`, exceptions, `io.BytesIO`, and a `tuple` whose length `__new__` fixes. Copying an object with
  `copy` raises `NotImplementedError` if its class changes how items are stored or read, and `fromkeys` is missing
- `__getattr__` in a class where `__init__` sets an attribute only in some cases; `__setattr__` and
  `__delattr__` that store in the object itself (`super().__setattr__`), instead of in a dictionary of yours;
  `__getattribute__`. Copying an object that has both `__getattr__` and fields raises `NotImplementedError`
- your own decorators on methods in four cases: together with `@classmethod`; above `@property`
  or `@staticmethod` (below them they work); in a class that is inside a function or another
  class; and when the decorator is itself a class
- class decorators that return something other than the class they were given
- `Set`, `Generator` and the views of `collections.abc` as base classes
- two unrelated parents that set the same field
- enums with several bases, except `(str, Enum)` and `(int, Enum)`; `auto()` in `(str, Enum)`;
  `__eq__` of your own in an `IntEnum`, `StrEnum` or another enum of numbers or strings
- `__init_subclass__` in two classes of one family, or together with a class decorator of your own
- `id()` of a function or class; attributes of your own on a function (`f.calls = 0`), except on a function of the
  module without decorators, set by a statement of the module itself
- in `argparse`, `Action` classes of your own; in `logging`, `logging.config` and
  `logging.handlers`. In a class derived from one of these modules, overriding a method that
  the C++ version does not have
- pandas, SciPy and other compiled libraries (except [pygame](#games), [NumPy](#numpy) and [matplotlib](#charts)), and
  standard modules not listed above

**Behaves differently from Python**

- `type(x)` kept in a variable can be printed, compared, used as a key and asked for its name. Calling it works
  for `int`, `float`, `bool` and `str`; for other classes it raises `NotImplementedError`
- a `TypedDict` is an ordinary `dict`, as in Python, and `P.__annotations__` is not there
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
- Encodings other than UTF-8, UTF-16, UTF-32, ASCII, Latin-1 and Windows-1252 raise `LookupError`, and so does
  a text file in UTF-16 or UTF-32.
- Bytes written to `sys.stdout.buffer` always appear in the order of the program. Python can show
  them before earlier `print` output that was not flushed.
- `print(re.I)` shows the number `2`; other flags are plain numbers too.
- Calling a method on a variable that is unexpectedly `None` raises `AttributeError` as in
  Python, but the message does not always name the method.
- `f(*x)` and `[*x]` with something that cannot be looped over raise `TypeError` as in
  Python, but the message is the shorter `'NoneType' object is not iterable`.
- `logging` shows an exception without the lines of the program that led to it.
- Uncaught exceptions print the final error line, without the list of calls. The text from
  `traceback` has no lines of the program either.
- `max(*x)` and `min(*x)` stop with `NotImplementedError` if `x` holds a single list or other collection.

**Missing parts:** `re` has no `\N{...}`; `csv` has no dialects, `escapechar`
or `strict`. For the other modules see the [guide](docs/GUIDE.md#supported-modules).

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
and as C++ and compares output and exit code. The pygame and matplotlib programs run without a window. Programs are skipped
where pygame, SDL2, matplotlib or NumPy 2 is missing. `python3 tests/pictures.py` compares the charts with matplotlib's. `python3 tests/bench.py` measures speed, and
`python3 tests/same_twice.py [filter] [-j N]` checks that translating a program again gives the same C++.
