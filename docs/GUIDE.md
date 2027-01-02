# PyToCPP documentation

PyToCPP translates a Python 3.13 program, with the modules it imports, into C++20.
New here? Start with the [tutorial](TUTORIAL.md). How the translator works inside is
described in [DESIGN.md](DESIGN.md).

- [Requirements](#requirements)
- [Command line](#command-line)
- [The generated code](#the-generated-code)
- [Types](#types)
- [Numbers](#numbers)
- [Making programs faster](#making-programs-faster)
- [Supported modules](#supported-modules)
- [Limitations](#limitations)
- [Errors and what to do](#errors-and-what-to-do)
- [Files, settings and exit codes](#files-settings-and-exit-codes)

## Requirements

- Python 3.13, to run the translator
- g++ 14 or clang++ 19, to compile the result

There is nothing to install, except SDL2 for programs that use [pygame](../README.md#games). The finished
program does not need Python.

## Command line

```
./py2cpp SCRIPT [options]
```

`SCRIPT` is the main `.py` file, or a folder that contains `__main__.py` or `main.py`.
Your own imported modules are found and translated automatically.

**What to do** (without any of these, the C++ code is written and the compile command printed)

| Option | Effect |
|---|---|
| `--build` | also compile, into the output folder |
| `--run` | translate, compile and run. Arguments for the program go after `--`. Writes no output folder |
| `--types` | print the type of every variable and function, then stop |

**Translation**

| Option | Effect |
|---|---|
| `--bigint` | integers of unlimited size; slower |
| `--fast-float` | a variable that holds both ints and floats becomes a float; faster, but `1` may print as `1.0` |
| `--trust-annotations` | `x: Frame` stays a `Frame` in C++ also when values of unknown type are stored in it; a value of another type raises `TypeError` where Python would go on. For your classes, lists, dicts and sets, not for numbers and texts |

**Output and compiling**

| Option | Effect |
|---|---|
| `-o DIR` | output folder (default: `<name>_cpp`) |
| `--force` | write into that folder even if it holds other files or edited code |
| `--copy-runtime` | copy the runtime headers too, so the folder can be compiled on another computer |
| `--cxx COMPILER` | `g++`, `clang++` or a path |
| `--debug` | compile with memory checks instead of optimisation |
| `--traceback` | show details of an internal error |
| `--version` | print the version |

## The generated code

Classes stay classes and methods stay methods, with the same names. For example:

```python
def add(self, points):
    self.points.append(points)
```

```cpp
void Player::add(py::Int points) {
    this->points.append(points);
}
```

| Python | C++ |
|---|---|
| `int`, `float`, `bool`, `str` | `py::Int`, or `int` where it is safe, `double`, `bool`, `py::Str` |
| `list[int]`, `dict[str, int]` | `py::List<py::Int>`, `py::Dict<py::Str, py::Int>` |
| an object of your class `Player` | `py::Ref<Player>`, freed automatically |
| a value of several types | `py::Any` |

Python's ints never overflow and C++'s do, so a plain C++ `int` is used only when PyToCPP can prove that all
values fit in 32 bits: `x = 10`, the `i` of `for i in range(1000)`, a counter in such a loop. Parameters and
results of functions are `int` when that holds for every call in the program; methods, and functions that are
used as values (`map(f, xs)`), keep `py::Int`. So do attributes, the items of lists, and `total += n` when `n`
can be anything.

Keep working in the Python file. PyToCPP replaces its own earlier output, but refuses to
overwrite a C++ file you edited unless you pass `--force`.

## Types

You do not have to write type hints. Types are worked out from the whole program: how
functions are called, and what is stored in lists and attributes. Look at the result with
`--types`.

When a value really has several types, it becomes `Any`:

```python
def label(value):
    return f"<{value}>"


print(label(3), label("three"))
```

`--types` shows `def label(value: Any) -> str`. An `Any` behaves like a normal Python object,
including the errors it raises, but is slower than a fixed type.

A type hint is a hint, as in Python: if the program passes something else, the variable
becomes dynamic. Values are not converted.

## Numbers

Integers have 64 bits. A result that does not fit raises `OverflowError`; it is never
silently wrong. With `--bigint` integers grow without limit, except in `range()`.

## Making programs faster

Loops over numbers and work with many objects gain most: about 20 to 40 times in the
project's benchmarks. Text and dictionaries gain less, about 2.5 times. Dynamic code gains
little and can be slightly slower than Python.

1. Run `--types` and look for `Any` in the busy parts.
2. Do not mix types in one variable or list. Start a sum of floats with `0.0`, not `0`.
3. In decorators, write out the parameters: `def wrapper(self, x)` is much faster than
   `def wrapper(*args, **kwargs)`.
4. Use `--bigint` only when you need it.

## Supported modules

Each module offers its commonly used functions, not everything in it.

| Area | Modules |
|---|---|
| Data | `collections` `weakref` `copy` `pickle` `dataclasses` `enum` `heapq` `bisect` `queue` `graphlib` `pprint` |
| Functions | `functools` `itertools` `operator` `contextlib` |
| Maths | `math` `random` `statistics` `fractions` `decimal` `colorsys` |
| Text | `re` `unicodedata` `codecs` `string` `textwrap` `difflib` `json` `csv` `tomllib` `configparser` `html` `html.entities` `html.parser` `xml.etree.ElementTree` `xml.sax.saxutils` (`escape`, `unescape`, `quoteattr`) |
| Programs | `unittest` `atexit` `argparse` `getopt` `logging` `warnings` `traceback` `subprocess` `shlex` `keyword` |
| Binary data | `struct` `array` `io` `base64` `binascii` `hashlib` `hmac` `zlib` `gzip` |
| Files and system | `os` `os.path` `pathlib` `shutil` `tempfile` `glob` `fnmatch` `stat` `errno` `sys` `platform` |
| Time | `time` `datetime` `zoneinfo` `calendar` `sched` `timeit` |
| Unique values | `uuid` `secrets` |
| Network | `socket` (not `ssl`, `select`, `http` or `socketserver`) `urllib.parse` (not `urllib.request`) `ipaddress` (IPv4) |
| Async | `asyncio` (tasks, timeouts, locks, queues; nothing that waits for sockets, processes or threads) |
| Threads | `threading` `concurrent.futures` (`ThreadPoolExecutor`) |
| Charts | `matplotlib.pyplot` (the parts listed in the [README](../README.md#charts)) |
| Games | `pygame` (the parts listed in the [README](../README.md#games)) |
| Arrays | `numpy` (the parts listed in the [README](../README.md#numpy)) |
| Hints and classes | `typing` `abc` `collections.abc` `types` (only `SimpleNamespace`) |

The exact list of functions is in `pytocpp/stubs/<module>.pyi`. Many modules, such as `argparse`, `logging`,
`configparser` and `subprocess`, are Python files in `pytocpp/library/` instead. They are
translated with your program, so they make compiling slower. Using something that is
missing gives an error with the line number. A seeded `random` gives the same numbers as
Python. `datetime` knows `timezone` and UTC offsets, `zoneinfo` and `fold`, but not `time` objects
with a time zone. `re` has no `\N{...}`; `csv` has no dialects, `escapechar` or `strict`.

`argparse` prints the same help and errors as Python 3.13. Not there: `Action` classes of
your own. `logging` has loggers, handlers, filters and formatters, also your own; not there:
`logging.config`, `logging.handlers` and `stack_info`. `tempfile` has no `mkstemp` and no
`SpooledTemporaryFile`.

Missing in the other modules:

| Module | Not there |
|---|---|
| `calendar` | `HTMLCalendar`, the `Locale...` classes |
| `codecs` | stream readers and writers, `register()`, encodings that `str.encode` does not have here either (your own can be built with `CodecInfo`) |
| `configparser` | `converters`, `dict_type`, sections without a name, `optionxform()` in a subclass |
| `asyncio` | streams, subprocesses, `to_thread()`, `run_in_executor()`, `Barrier`, debug mode, the message about an exception nobody asked for |
| `contextlib` | `ContextDecorator`, `ExitStack`, `AsyncExitStack`, `chdir()` |
| `decimal` | `logical_...()`, `rotate()`, `shift()`, `next_toward()`, `compare_signal()`, `max_mag()`, `min_mag()`, `pow()` with three numbers |
| `difflib` | `HtmlDiff` |
| `fnmatch`, `glob` | `translate()`, patterns in bytes |
| `zoneinfo` | `dst()`, `from_file()`, the `tzdata` package: the zones are those of the computer |
| `zlib` | `zdict=`, `copy()`; compressing opens the `zlib` of the computer (`libz.so.1`) when it is first used |
| `gzip` | `seek()` while writing, `newline="\r\n"`; a fault in a file shows at the first `read()` |
| `ipaddress` | IPv6 (an address does not fit in 64 bits), an address as a number in a format, comparing interfaces with plain addresses |
| `pickle` | `__reduce__()`, functions and classes as values, objects of library classes (dates, `Decimal`, built-in exceptions...), `Pickler` and `Unpickler`, integers of more than 64 bits. It writes protocol 4, whatever you ask for, and reads all of them: files go both ways between Python and the C++ program |
| `secrets` | `SystemRandom` |
| `shlex` | in the class `shlex()`: `source` and `punctuation_chars` |
| `subprocess` | `preexec_fn`, `pass_fds`, sessions, users and groups; text is always UTF-8 |
| `timeit` | code in strings: pass a function |
| `traceback` | lines of the program, everything about stacks |
| `unittest` | everything but `TestCase`, its decorators and `unittest.main()`: suites, loaders, runners, `mock`, asynchronous tests, test classes from other files. A failure shows the message, not the line |
| `uuid` | `UUID.int` needs `--bigint` |
| `weakref` | `proxy()`, `WeakMethod`, references to functions and classes. An object dies with its last reference: cycles without a weak link stay |
| `xml.etree.ElementTree` | `iterparse()`, your own parsers, `canonicalize()`, the tag of a comment, slices of an element: write `list(e)[1:]` |

`socket` has TCP, UDP and Unix sockets, timeouts, `makefile()`, `create_connection` and
`create_server`. Its constants are plain numbers: `sock.family == socket.AF_INET` works,
`sock.family.name` does not. It is written for Linux.

Files can be text or binary. Text files are in UTF-8, ASCII, Latin-1 or Windows-1252. To take binary data
apart, use `struct`, slices or `int.from_bytes`.

## Limitations

The main ones are below; the [README](../README.md#limitations) has the complete list,
including small differences in behaviour.

**Refused, with file and line number**

- `eval`, `exec`, metaclasses
- complex numbers, `memoryview.cast()`, and `re` on bytes
- `__new__`, `__del__`, `__setattr__` that stores in the object itself, descriptors, and most uses of `__dict__`
- classes based on `set`, `int` or another built-in type (fine are `list`, `dict`, exceptions, `str`
  if `__new__` only builds one new object, a `tuple` whose length `__new__` fixes, and `io.BytesIO`)
- pandas, SciPy and other packages written in C, except pygame, NumPy and matplotlib. Installed packages in plain Python
  can work, see the [README](../README.md#installed-packages)

**Works differently**

- Threads take turns, as in standard Python: they shorten waiting, not calculations.
- Objects that refer to each other in a circle are never freed.
- Endless recursion ends the program; `RecursionError` cannot be caught.
- Uncaught exceptions print the final error line, without the list of calls.

## Errors and what to do

| Message | Meaning | What to do |
|---|---|---|
| `file.py:12:5: error: …` | this line uses something unsupported | rewrite the line |
| `OverflowError: integer result too large for 64 bits` | a number outgrew 64 bits | add `--bigint` |
| `… was edited after it was generated` | you changed the C++ file | use `-o` for another folder, or `--force` |
| `… is not empty and was not created by PyToCPP` | the output folder holds other files | use `-o` for another folder |
| `the C++ compiler rejected the generated code` | a bug in PyToCPP | keep the log named in the message; try rewriting the line it points to |
| `internal error` | a bug in PyToCPP | run again with `--traceback` |

Compiling takes about 6 seconds for a tiny program and 30 for 100 lines that use many
modules. `--run` compiles again only after a change.

## Files, settings and exit codes

`--run` keeps compiled programs in `~/.cache/pytocpp`. You can delete that folder; the next
run is then slower.

| Environment variable | Effect |
|---|---|
| `PYTOCPP_CACHE` | another folder for the cache |
| `PYTOCPP_RUNTIME` | another folder for the runtime headers |

| Exit code of `py2cpp` | Meaning |
|---|---|
| 0 | success |
| 1 | wrong file name, protected output folder or no compiler |
| 2 | the program cannot be translated |
| 3 | internal error |
| 4 | the generated C++ did not compile |

With `--run`, a program that starts returns its own exit code instead.
