# PyToCPP design contract

Python 3.13 source -> readable C++20 (`g++ 14`, `clang 19`) that includes a shared
header-only runtime (`runtime/pyrt/`). The translator is pure Python, standard
library only.

**Prime rule: never silently wrong.** Output must behave as CPython does, raise
the matching exception at runtime, or be rejected by a `TranslateError` that
names file and line. An unsupported thing is an error, never a guess.

    source files -> loader (ast) -> infer (types on nodes) -> codegen -> .cpp + pyrt

User decisions: hybrid typing (static where inferable, `py::Any` otherwise);
checked 64-bit ints, `--bigint` for unlimited; priorities are algorithm code
(math, collections, heapq, itertools, functools, bisect, random), multi-module OOP
(inheritance, dataclasses, enums, properties, operator overloading) and basic
threading; output is `.cpp` files plus the runtime header.

## 1. File ownership

| Area | Files |
|---|---|
| contract | `docs/DESIGN.md`, `pytocpp/{types,model,errors,names}.py`, `runtime/pyrt/object.hpp` |
| runtime core | `runtime/pyrt/{pyrt,config,int,bigint,str,any,exceptions,format,ops,func,io,main}*.hpp` |
| runtime containers | `runtime/pyrt/{iter,range,list,tuple,dict,set,builtins}*.hpp`, `pytocpp/stubs/builtins.pyi` |
| stdlib algorithms | `runtime/pyrt/mod_{math,cmath,random,itertools,functools,heapq,bisect,collections,statistics,fractions}.hpp` + stubs |
| stdlib system | `runtime/pyrt/{gil,enum}.hpp`, `mod_{threading,queue,concurrent_futures,time,sys,copy,operator,string,os,datetime,json}.hpp` + stubs |
| inference | `pytocpp/{loader,stubs}.py`, `pytocpp/infer/*.py` |
| modules written in Python | `pytocpp/library/*.py` |
| codegen | `pytocpp/codegen/*.py` |
| driver and tests | `pytocpp/{__init__,__main__,cli,build}.py`, `tests/**`, `pyproject.toml` |

Edit only your own files. If a contract file must change, make the smallest
compatible change and say so in your report.

## 2. Types

| Python (inferred) | C++ | None? |
|---|---|---|
| `int` | `py::Int` (class; overflow raises `OverflowError`; big when `PYRT_BIGINT`) | -> Any |
| `float` | `double` | -> Any |
| `bool` | `bool` | -> Any |
| `str` | `py::Str` | null handle |
| `bytes` `bytearray` | `py::Bytes` `py::ByteArray` | null handle |
| `None` only | `py::NoneType` / `py::None`; a *slot* that is only ever None is `py::Any` | |
| `list[T]` `set[T]` `frozenset[T]` `dict[K,V]` | `py::List<T>` `py::Set<T>` `py::FrozenSet<T>` `py::Dict<K,V>` | null handle |
| `tuple[A, B]` | `py::Tuple<A, B>` (value type) | -> Any |
| `tuple[T, ...]` | `py::VTuple<T>` | null handle |
| iterator, generator | `py::Iter<T>` | null handle |
| `range` | `py::Range` (value type) | -> Any |
| callable `(A, B) -> R` | `py::Func<R(A, B)>`; a function returning only None has `R = void` | null handle |
| user class `C` | `py::Ref<ns::C>` | null handle |
| runtime class (`is_ref` stub) | `py::Ref<py::ValueError>` | null handle |
| runtime class (handle stub) | its `cpp` name, e.g. `py::Deque<T>` | null handle |
| anything mixed or unknown | `py::Any` | holds None |

* **A default-constructed / null handle is `None`.** An empty list is
  `py::List<T>::make()`. Any use of a null handle raises the TypeError or
  AttributeError Python raises for None; `repr`, `==`, `hash`, truthiness and
  boxing into Any treat it as None.
* `int` joined with `float` is `Any`, because `0` and `0.0` print differently
  (`--fast-float` makes it `float`). `bool` joined with `int` is `Any`.
* A function parameter has one type for the whole program: the join over all call
  sites plus its annotation. Annotations are *seeds*, not promises: if the program
  passes something else the slot widens. `Any`, `object`, TypeVars and Protocols
  add no seed.
* **Boxing invariant.** Mutable containers inside a `py::Any` are always the
  `<Any>` instantiation (`List<Any>`, `Dict<Any,Any>`, `Set<Any>`, `Deque<Any>`).
  Inference guarantees it (`Solver.widen`), so boxing shares the object, never
  copies. Immutable or lazy ones (Tuple, VTuple, FrozenSet, Iter) convert element
  by element; a boxed Tuple is a `VTuple<Any>`.

## 3. Runtime API (namespace `py`, include `pyrt/pyrt.hpp`)

Header rules: header-only, everything `inline` or template. Declare in `X.hpp`;
put bodies that need later types in `X_impl.hpp`, which `pyrt.hpp` includes after
all containers. `mod_*.hpp` headers are included by generated code on demand, one
per imported stdlib module. Must compile clean under `-Wall -Wextra` in both
integer modes and with and without `PYRT_THREADS`, on g++ and clang++.
Macros set by generated code before the include: `PYRT_BIGINT`, `PYRT_THREADS`.

**Handles own.** Iterators and lazy views (`enumerate`, `zip`, `d.items()`,
`map`...) hold owning handles or values, never references to temporaries, so
`for (auto x : f().items())` is safe. List iteration is index-based like
CPython: appending during a loop is well defined. Mutating a dict or set size while
iterating raises `RuntimeError` with CPython's text.

**Free functions, templates over every type** (including Any, handles, tuples):

    Str  repr(x)  str(x)      bool truthy(x)     Int hash(x)     Int len(x)
    bool eq(a,b) ne lt le gt ge                  // mixed types allowed; TypeError for bad <
    bool is_none(x)   bool is_(a,b)   bool contains(container, item)
    Str  type_name(x)                            // type(x).__name__
    auto truediv(a,b) floordiv mod pow_ matmul divmod   // Python semantics, ZeroDivisionError
    auto bit_and(a,b) bit_or bit_xor lshift rshift invert neg pos abs_
    T    cast<T>(x)                              // checked conversion, below
    auto iter(x)      auto next(it)   next(it, default)
    get<I>(tuple)
    decltype(auto) index(x, i)                   // x[i] for any x, also Any

* `+ - *` and unary `-` are C++ operators on `Int`, `double`, `Str`, `List`,
  `VTuple`, `Any`, mixing with C++ integer and floating literals without ambiguity
  (`x + 1` with `Int x` must pick Int, never double). `Int * Str` etc. work.
  `== != < <= > >=` also exist as operators wherever `eq`/`lt` work.
* `Int`: implicit from C++ integers, `.to_i64()`, `explicit operator double`,
  `explicit operator bool`, `Int::parse("...")` for big literals. An overflow
  raises `OverflowError("integer result too large for 64 bits (translate with --bigint)")`.
  `**` with a negative exponent gives float in Python: static inference types
  `int ** <non-negative literal>` as int and any other `int ** int` as Any, so
  `pow_(Int, Int)` returns `Any` and `ipow(Int, Int)` returns `Int`.
* `cast<T>(x)`: identity; X -> Any; Any -> X (TypeError "expected int, got str");
  Any None -> null handle; Derived <-> Base Ref (checked down);
  Tuple -> Tuple / VTuple elementwise; Int/bool -> double; any iterable view -> `Iter<T>`;
  C++ callable -> `Func<Sig>`; `Func<S1>` -> `Func<S2>` by wrapping.

**Containers.** Methods have Python's names (`xs.append(v)`, `s.split(",")`,
`d.setdefault(k, v)`), with a trailing `_` when the name is a C++ keyword
(`union_`). Handles are used with `.`; `Ref<T>` with `->`.

    List<T>{a, b}   List<T>::make()   List<T>::from(iterable)   (same for Set, VTuple...)
    Dict<K,V>{{k, v}, ...}
    xs[i]           T& for List (negative index, IndexError), Str for Str
    d[k]            V& ; KeyError when missing; defaultdict inserts
    d.set(k, v)     what `d[k] = v` becomes      xs.del(i) -> xs.del_(i), d.del_(k)
    xs.slice(a, b, c)         arguments are Int or py::None, trailing ones optional
    xs.set_slice(a, b, c, iterable)   xs.del_slice(a, b, c)
    Tuple<Ts...>(a, b)        py::get<0>(t); structured bindings work: auto [a, b] = t;

  Element types can be `bool`; `List<bool>` must still give a real `bool&`.
  Dicts keep insertion order. `Set` copies CPython's table algorithm (probing,
  resize policy) and `hash` copies CPython for int, float, bool, None and tuples,
  so set iteration order matches for those.

**Strings** are code-point indexed like Python: UTF-8 storage, O(1) indexing for
ASCII, cached index otherwise. Single ASCII characters are not reallocated.

**Bytes** (`bytes.hpp`, `bytes_impl.hpp`). `Bytes` and `ByteArray` are handles to a `ByteStore`
(a `std::string`) and get their methods from the CRTP base `ByteHandleBase`. A literal is
`py::b<"...">()`, stored once. Bytes-like arguments are type variables in the stubs: they are passed
unconverted, and `detail::ByteView` checks them at run time. An item assignment is `ba.set(i, v)`,
because `ba[i]` is an `Int`, not a reference. Codecs are the enum `Codec`; `encode_text` and
`decode_bytes` hold every codec and error handler, and text files use the same ones.

**Files** (`file.hpp`). `open()` has three variants. Inference picks `open` (`TextFile`) or
`open_binary` (`BinaryFile`) by a constant mode. For other modes it picks `open_any`, which gives an
`Any`, but only if the program contains a string like `"rb"`; otherwise the file is text.

**Any**: 16 bytes, inline None/bool/Int/double, otherwise an `Object*`. Implicit
from everything (C++ ints, `const char*`, handles). All operators work and fail
with CPython's messages. Members: `.call(args...)`, `.call_args(Args)`,
`.call_method("name", args...)`, `.call_method_args("name", Args)`,
`.getattr("x")`, `.setattr("x", v)`, `.hasattr("x")`, `.getitem(k)`,
`.setitem(k, v)`, `.delitem(k)`, `.slice(a, b, c)`, `.is<T>()`.
Method calls on builtin values inside Any (`x.append(1)`, `s.upper()`) work through
`Object::py_call_method`.

**Args**: `struct Args { std::vector<Any> pos; std::vector<std::pair<Str, Any>> kw; }`.

**Func**: `Func<R(A...)>` from any callable. For functions that may be called
dynamically (keywords, defaults, `*args`) codegen builds
`py::func<R(A...)>(callable, py::FuncMeta{"name", {"a", "b"}, {default_b}})`; defaults
align to the last parameters, `FuncMeta` also has `bool varargs, kwargs; int kwonly;`
(the C++ callable then takes a trailing `VTuple<T>` and/or `Dict<Str, T>`), and
`py_call` binds arguments with CPython's TypeErrors
(`f() missing 1 required positional argument: 'b'`).
`.name()` gives `__name__`. `py::recursive([&](auto& self, Int n) -> R {...})` is a
zero-overhead self-recursive lambda: inside, `self(n - 1)`.

**Exceptions.** Classes `py::BaseException : Object`, `py::Exception`,
`py::ValueError`... mirror CPython's hierarchy; constructor args go to `args`
(`VTuple<Any>`), `py_str()` follows CPython (KeyError uses repr). They have
`__init__(...)` accepting anything, so `super().__init__(msg)` works from user classes.
C++ only ever throws one type:

    [[noreturn]] void raise(Ref<E> e);   raise(e, cause)
    struct Raised { template<E> bool is() const;  template<E> Ref<E> as() const;
                    Ref<BaseException> exc() const; };
    [[noreturn]] void throw_error<py::ValueError>("message")   // runtime's own errors

  `py::Finally f([&]{...}); f.run();` runs its body at most once, and only when
  `run()` is called. Uncaught exceptions print `Traceback (most recent call last):`
  and `ValueError: msg` to stderr and exit 1; `sys.exit` works. `SystemExit` too.

**Output.** `py::print(a, b)`, `py::print_to({.sep = ",", .end = "", .err = true, .flush = false}, a, b)`.
stdout is buffered and flushed at exit, before stderr writes, and before `input()`.
`py::fmt("x = {} {:>8.2f} {!r}", a, b, c)` implements f-strings using
Python's format mini-language; `py::format(x, spec)` for dynamic specs.
Floats print exactly like Python's `repr`.

**Main.** `int main(int argc, char** argv) { return py::run_main(argc, argv, ns::py_init); }`
runs on a large stack (1 GiB reserved), reports uncaught exceptions, reports stack
overflow as `RecursionError`, flushes, and skips static destructors.

**Generators.** `py::Iter<T>` is a C++20 coroutine return type: `co_yield v;`.
Coroutine parameters are taken by value. `it.send(v)`: `Any sent = co_yield v;`.
Runtime loops must use `for (T x : iterable)`, which works on every iterable,
user classes included (`__iter__` / `__next__`, `StopIteration`, or `__getitem__`).

**User classes** interoperate through the `Object` virtuals, which codegen overrides.
`eq/hash/lt/repr/str/len/contains/iter/truthy` on `Ref<T>` call them.

## 4. Inference output

`infer_program(path, options) -> Program` (exported from `pytocpp.infer`). See
`model.py`. After inference no Var is BOTTOM and no type is cyclic. Annotations on AST
nodes (plain attributes):

| Node | Attribute |
|---|---|
| every `ast.expr` | `.ty`: `Type` (final; `BOTTOM` replaced by ANY) of the expression *before* conversion to its destination |
| `Name` | `.sym`: `VarInfo`, `FuncInfo`, `ClassInfo`, `ModuleInfo`, `StubModule`, `StubClass`, `list[StubFunc]`, or `None` for `self`/`cls` (`.is_self = True`) |
| `Attribute` | `.access`: `'field' 'classattr' 'property' 'method' 'module' 'stubattr' 'stubmethod' 'enum_member' 'super' 'dynamic' 'special'`; `.sym`: the VarInfo / PropertyInfo / FuncInfo / module member |
| `Call` | `.call`: `CallInfo` |
| `BinOp`, `AugAssign`, `Compare` (list, one per operator), `UnaryOp`, `Subscript` | `.op`: `None` for runtime operators, or `OpCall(func: FuncInfo, reflected: bool)` for user dunder methods (add the dataclass to `infer/__init__.py` or `model.py`) |
| `For`, `comprehension` | `.elem_ty`: `Var` of the loop element |
| `Lambda`, `FunctionDef` | `.func`: `FuncInfo` |
| `ClassDef` | `.cls`: `ClassInfo` |
| comprehensions | `.scope`: `dict[str, VarInfo]` of its loop variables |
| `With` items | `.enter_ty`, `.managers`: how enter/exit are called |
| `ExceptHandler` | `.exc_classes`: list of ClassInfo/StubClass/`DYNAMIC_CLASS`; `.info`: VarInfo of the name |
| `If`, `IfExp`, `While` | `.const`: `True`/`False` when statically decided (`__name__ == "__main__"`, `TYPE_CHECKING`), else `None` |

A slot's C++ type comes from its Var; an expression's from `.ty`. **Codegen compares
the two and emits `py::cast<Slot>(expr)` whenever they differ** and no implicit
conversion documented above applies.

Algorithm: repeated passes over the whole program with `Solver`; Vars created for a
node are memoised per node; stop when `solver.changed` stays False. Then set
leftover BOTTOM slots to ANY, break cycles, and iterate again until stable.
Dynamic access on Any by name: arguments flow into every user method of that name (as
ANY), and that method's result / that field flows to ANY, so its containers widen.
Classmethods using `cls` that are called through a subclass are cloned into it.
Attributes missing on a base class but present in subclasses are accessed dynamically.

A class held in a variable (`kinds = [Cat, Dog]`) is a `py::Func` that makes instances. Its
`FuncMeta::type` points to the one `py::class_tag<T>` of that class, which decides `is`, `==`,
hashing, `isinstance(x, kinds)` (`py::is_instance`), `type(x) is c` (`py::type_is`) and
`except errors` (`py::catches`). Inside a `py::Any` such a function takes all constructor
arguments with their defaults (`Ex.boxed`, `FuncT.rest`); as a typed `py::Func` it takes a fixed
number. `getattr`/`setattr` with a variable name open only the attributes of classes the object
can belong to (`Program.open_attrs`), and only the listed names when the variable comes from a
loop over string constants (`EngineBase.constant_loops`) or was tested with
`if name in ("x", "y")` (`one_of`). `setattr` lets the type of its value flow into those fields.
For any other name, `FormatMixin.shapes` works out how it starts and ends (`f"visit_{kind}"`), and
only the attributes that fit are opened.
Classes with optional arguments join with shorter signatures (`FuncT.least`); a call with more
arguments than the joined signature goes through `FuncMeta::whole`, the full constructor.
`x.items()` on an Any registers `items` in `Program.dynamic_methods` only, so fields of that
name stay typed unless they can be called; `py_call_method` then raises Python's TypeError.
A tuple that can also be None is a `py::VTuple<T>` if all its items have one type, else an Any.
Up to three numbers are stored inside the `VTuple` (`VTupleData`), without the heap; such a type
is `Nullable` but no `Handle`. Tuples have no identity, so `is` between two of them is refused.

Closing a generator destroys its frame. Only a `yield` inside `try` or `with` (emitted as
`co_yield py::in_try(x)`) gets GeneratorExit thrown into it, because C++ exceptions are slow.
Functions never called keep annotation seeds, everything else ANY.

`CallInfo.kind == 'special'` names: `print isinstance issubclass type super hasattr getattr
setattr callable id zip map filter min max sum dict` and others that stubs
cannot express. Prefer stubs with overloads wherever possible.

### Rewriting before inference

`infer_program` changes the syntax trees before names are declared, in this order:

| Pass | What it does |
|---|---|
| `private_names.py` | `self.__x` in class `A` becomes `_A__x`, as in CPython; messages keep the written name (`shown_name`, `class_name`) |
| `decorators.py` | your own decorators on methods, see section 6 |
| `dispatch.py` | `functools.singledispatch` becomes one function with an `isinstance` chain, most special class first |
| `instance_dict.py` | `x.__dict__` becomes `vars(x)`; refused unless the dictionary is read and forgotten at once |
| `rewrite_statements` | `object.__setattr__(self, "x", v)` is an assignment; `return x if ok else NotImplemented` is an `if` |

### Classes: the harder parts

* A class attribute that objects can also set themselves is a class attribute `x_default` plus a
  field `x`. If the class attribute can change while the object exists (`VarInfo.inherits`), the
  field is a `py::Inherited<T>`, which shows the class attribute until it is assigned itself.
  A subclass that gives a class attribute a new value hides the one of its parent the same way.
* `type(x).name` where `x` may belong to a subclass is read through the object
  (`Attribute.of_class`).
* A class with an exception or `Thread` parent and another parent defines `PYRT_SHARED_BASES`:
  every runtime class then inherits virtually (`PYRT_BASE`), so there is one `Object` in it.
* `ClassInfo.constructor()` is the `__init__` that making an object calls. A dataclass's generated
  one is a `FuncInfo` with `generated = True`, so `super().__init__(...)` reaches it like any other.
  `dataclass_fields` has the order of its parameters, `stored_fields` that of the class body.
* Members of `IntEnum`, `StrEnum`, `(int, Enum)` and `(str, Enum)` are ints or strs as well
  (`ClassInfo.value_kind`). `Any::is<Int>()` asks how a value is stored and says no to them;
  `isinstance` uses `py::is_value<Int>(x)`. In programs with such a str enum,
  `isinstance(x, str)` does not turn `x` into a `py::Str`, which would lose the member.
  Methods of str called on a member go to its `value`.
* A named tuple is a user class. `py_is_tuple()` makes it a tuple for `isinstance`, json and `%`.
  `py_is_dict()` does the same for a `Counter` in an Any, which cannot be cast to `Dict<Any, Any>`
  because its values are ints.
* A class method that uses `cls` is copied into every subclass, so `cls` is one known class in
  each copy, also as a value (`registry[name] = cls`).
* An abstract class used as a value is a function that raises Python's TypeError.
* `vars(x)` calls the generated `py_var(i, name, value)` for i = 0, 1, ... The order comes from
  `codegen/attribute_order.py`, which refuses a class where it is not certain. `py_finished` is
  set after `__init__`, because before that some attributes do not exist in Python.
* An object with `__index__` (and an `IntEnum` member) is accepted where a number is needed
  through the virtual `py_index`.

## 5. Generated code

Single-module program: `out/<name>.cpp`. Several modules: `out/<module>.hpp/.cpp`
each (dots -> underscores) plus `out/<main>_fwd.hpp` with every class's forward
declaration. A module is a namespace; its top-level code is `void py_init()`, run once
where Python would import it. Module variables are namespace variables.

    // Generated by PyToCPP from bank.py
    #include "pyrt/pyrt.hpp"
    #include "pyrt/mod_math.hpp"
    namespace bank {
    class Account : public py::Object {
     public:
      py::Str owner;
      py::Int balance;
      Account();
      void __init__(py::Str owner, py::Int balance);
      virtual void deposit(py::Int amount);
      py::Str py_type_name() override;
      ...
    };
    py::Int total(py::List<py::Ref<Account>> accounts);
    ...
    }

* **Readable**: 4-space indent, Python names kept, Python comments carried over when on
  their own line or trailing a statement (use `tokenize`), docstrings as comments,
  declarations at first assignment when that dominates all uses, no needless
  casts, temporaries or parentheses.
* Parameters by value. `self.x` -> `x` when unambiguous, else `this->x`;
  `self` as a value -> `py::self(this)`.
* C++ does not order function arguments or operands. When two or more operands
  could observe each other (`FuncInfo.pure`, stub `pure`), evaluate into temporaries first,
  left to right. `a and b`, `a or b` return operands: use `&&`/`||` only in boolean context.
* Chained comparisons evaluate the middle once. Statement and assignment order is Python's:
  right side first, then targets left to right. `a, b = b, a` swaps correctly.
* A user function whose name also exists in `py::` is called qualified, to avoid ADL.
  `gen.runtime_names`, read from the headers in use, says which names those are.
* Functions that do not escape are `auto f = [&](...)` (`py::recursive` when
  self-recursive; mutually recursive ones are `py::Func` declared first). Escaping closures
  capture by value; rebound captured variables live in `py::Cell<T>`.
  Coroutine lambdas receive captures as parameters.
* `try/finally` and `with`: `py::Finally` run on normal exit, before `return`/`break`/
  `continue`, and in `catch (...) { fin.run(); throw; }`.
* `except` -> `catch (py::Raised& e1) { if (auto e = e1.as<py::ValueError>()) {...} else throw; }`.
* When `uses_threads`, `#define PYRT_THREADS` and `py::gil_check();` first in loop bodies.
* Multiple inheritance: classes with `virtual_bases` inherit `public virtual`; `super()` follows
  each instance's real MRO through generated virtual forwarding methods.

## 6. Stub files (`pytocpp/stubs/<module>.pyi`)

Python syntax, parsed with `ast`; the only description of the runtime inference and codegen use.

    from _pytocpp import cpp, pure, covariant, not_nullable, subclassable, ref, prop

    pi: float                                     # py::math::pi
    @pure
    def gcd(*integers: int) -> int: ...           # py::math::gcd(a, b, ...)
    def heappush(heap: list[T], item: T) -> None: ...
    @overload
    def sorted(iterable: Iterable[T], *, key: Callable[[T], K] = None, reverse: bool = False) -> list[T]: ...
    class deque(Generic[T]):                      # py::collections::deque, or @cpp("py::Deque")
        def __init__(self, iterable: Iterable[T] = (), maxlen: int | None = None) -> None: ...
        @prop
        def maxlen(self) -> int | None: ...       # d.maxlen()

* Default C++ name: `py::<module>::<name>`; for builtins `py::<name>`; keywords get `_`.
  `@cpp("...")` overrides. Constructor of a handle class: `Cls<T>::make(args...)`; of a `@ref` class:
  `py::make<Cls>(args...)`.
* Any single uppercase-initial name that is not a class (`T K V R U A B S`) is a type variable.
  In `list[T]` it is the *same* slot as the argument's elements; as plain `T` a value
  flows into it. `Iterable[T]` matches anything iterable and only reads. `Callable[[T], R]`: the
  argument is called with T and its result flows into R; codegen passes the bare lambda.
  `T | None` joins None into the result.
* Calls are positional in C++, in stub order (keyword-only after positional). Everything up to
  the last argument given is emitted, gaps filled from the stub's default expression; trailing
  omitted ones rely on C++ default arguments. `*args` items are appended last, after
  any keyword-only arguments, unless there are none.
* Overloads are tried in order by argument count, keywords and types. An Any argument
  only matches a parameter annotated `Any`, a type variable, or `Iterable[Any]`; put an `Any` overload last.
* `@pure`: no side effects and does not depend on mutable state beyond its arguments.

### Decorated methods

`infer/decorators.py` rewrites your own decorators on methods before names are declared: the
method becomes `m_undecorated`, a module variable `Class_m` holds the decorated function and a
new `m` forwards to it. The forwarding method keeps written-out parameters only when the
decorator cannot notice the difference; otherwise it takes `*args, **kwargs`, so that a
decorator that prints its arguments prints what Python prints.

### Stub extensions (agreed after the first drafts; the comments at the top of each .pyi are authoritative)

* A method or `__init__` whose `@cpp` name contains `::` is a free function: `x.is_integer()` ->
  `py::float_is_integer(x)`, `int(s, 16)` -> `py::int_(s, 16)`. For `__init__` it returns the value.
* `{T}` inside `@cpp("py::itertools::chain<{T}>")` is the C++ type of that type variable
  (`CallInfo.type_args["T"]`), used where C++ cannot deduce it.
* Starred calls of vararg runtime functions: `f(*xs, key=k)` -> `f_star(k, xs)`, one iterable holding
  every item. The suffix goes before `<`: `chain_star<T>(xs)`. `zip(*rows)` -> `py::zip_star(rows)`.
* `itertools.chain.from_iterable(x)` is the stub function `chain_from_iterable`.
* A type variable used only once in a signature means "any type, passed unconverted"; `Any` means
  boxed. A `@pure` function over a type variable is pure unless that argument is a user class
  instance or Any.
* `Mapping[K, V]` matches dict and its subclasses. `Self` is the receiver's class.
* `@spreads("target", "args")` (Thread, Timer, submit): elements of a tuple display flow into the
  parameters of the callable; codegen passes a `py::Func` and a `py::Tuple`. Otherwise dynamic.
* `@expands("lambda a, b: a + b")` (operator): the function means exactly that Python lambda and is
  replaced by it before inference. `@expands_items("lambda x: x[$]")`: likewise for calls with
  constant arguments, `$` being each argument.
* `@cache`: `py::functools::Memo<R(A...)>`, documented at the top of `mod_functools.hpp`.
* `@shown("name")`: what `__name__` of the function gives when it differs from the stub's name.
  `@staticmethod` with `@prop` is a constant of the class, such as `date.max`. `{R}` in `@cpp` is the
  type of the result.
* `f(*xs)` for a function with a fixed number of parameters: the items become `StarItem` nodes,
  filled from one `py::star_args<Least, Most>(xs, "f")`, which checks how many there are.
* `partial(int, base=2)`, for a function of the library, is replaced by `lambda x: int(x, base=2)`
  while names are resolved, if the given values cannot change later.
* The result type of `struct.unpack` is read off the format (`infer/formats.py`).
* A file in `pytocpp/library/` is a standard module in plain Python. `loader.py` loads it like a
  module of the program, so it needs no header or stub.
* `py::shutdown_threads()` (gil.hpp) is called by `run_main` before the final flush and exit.

## 7. Tests

`tests/cases/<group>/*.py` (a directory containing `main.py` is a multi-module case). Each runs
under CPython and as compiled C++; stdout, exit code, and the last stderr line must match.
Header comments: `# flags: --bigint`, `# stdin: text\n`, `# expect-error: regex` (translation must
fail with it), `# expect-stderr: skip`. Run: `python3 tests/run.py [filter] [-j N]`.
