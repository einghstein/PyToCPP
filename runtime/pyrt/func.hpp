// Callable values: Func<R(A...)>, dynamic argument binding, recursive().
#pragma once

#include "ops.hpp"

namespace py {

// A class used as a value (`kinds = [Cat, Dog]`) is a function that makes instances.
// Its ClassTag, one per class, tells classes apart and recognises their instances.
struct ClassTag {
  bool (*is)(const Any& x);           // isinstance(x, C)
  bool (*exactly)(const Any& x);      // type(x) is C
  bool (*is_exception)();
  bool (*attribute)(std::string_view name, Any& value);   // C.name; false: there is none
};

// isinstance(x, int) and isinstance(x, str) where x may be a member of an IntEnum or StrEnum.
// Any::is<T>() leaves those out: it asks how the value is stored.
template <class T>
bool is_value(const Any& x);

// isinstance(x, classes), type(x) is c and `except classes`, for classes in variables.
bool is_instance(const Any& x, const Any& classes);
bool type_is(const Any& x, const Any& c);
bool catches(const Raised& error, const Any& classes);

// What a dynamic call needs to know about a function.  `params` are the names
// of all parameters except *args and **kwargs: first the positional ones, then
// `kwonly` keyword-only ones.  `defaults` belong to the last parameters; use
// FuncMeta::required() to fill a gap before a keyword-only default.  With
// varargs / kwargs the C++ callable takes a trailing VTuple<T> / Dict<Str, T>.
struct FuncMeta {
  const char* name = "<lambda>";      // __qualname__, used in messages
  std::vector<const char*> params{};
  std::vector<Any> defaults{};
  bool varargs = false;
  bool kwargs = false;
  int kwonly = 0;
  bool method = false;                // a bound method: messages count self
  const ClassTag* type = nullptr;     // for a class used as a value
  const char* module = "__main__";    // where that class is defined
  Any whole{};                        // the class with all its arguments, if this function takes fewer
  const void* same = nullptr;         // the function, if the callable only wraps it

  static Any required();
  static Any computed();  // a default that given() works out in the callable
};

// One address for each function of the runtime: `math.sin == math.sin`, wherever it is mentioned.
template <std::size_t N>
struct FunctionName {
  char text[N]{};
  consteval FunctionName(const char (&from)[N]) { std::copy_n(from, N, text); }
};
template <FunctionName Name>
inline char function_mark = 0;

class FuncBase : public Object {
 public:
  Str name() const;                   // __name__
  Str qualname() const;               // __qualname__
  Str py_type_name() override;
  const ClassTag* py_class() override;
  const void* py_identity() override;
  virtual std::string_view bound_name() const;  // of a method: "show"
  bool py_eq(const Any& other) override;
  Int py_hash() override;
  Str py_repr() override;
  Any py_getattr(std::string_view name) override;
  bool py_hasattr(std::string_view name) override;
  Any py_call_method(std::string_view name, const Args& args) override;

  std::shared_ptr<const FuncMeta> meta;   // null for plain C++ callables
  // Mentioning a function makes a new object every time.  All those of one function have the
  // same identity, and those of a method the same `self`: `x.m == x.m`, but not `x.m is x.m`.
  const void* identity = nullptr;
  const void* self = nullptr;
};

// Binds dynamic arguments to C++ parameters and calls f(a...).  Used by Func
// and by generated py_call / py_call_method overrides:
//     return py::call_bound<void(Int)>(meta, [&](Int n) { deposit(n); }, args);
template <class Sig, class F>
Any call_bound(const FuncMeta& meta, F&& f, const Args& args);
// A FuncMeta of constants, made at the first call.
#define PYRT_META(...) ([]() -> const py::FuncMeta& { static const py::FuncMeta meta __VA_ARGS__; return meta; }())
// The argument, or make_default() when it was left out: see FuncMeta::computed().
template <class T, class F>
T given(const Any& argument, F&& make_default);
inline bool left_out(const Any& argument) { return argument.object() && argument.object() == FuncMeta::computed().object(); }

template <class Sig>
class FuncObj;
template <class R, class... A>
class FuncObj<R(A...)> : public FuncBase {
 public:
  virtual R invoke(A... args) = 0;
  Any py_call(const Args& args) override;
};

template <class R, class... A>
class Func<R(A...)> {
 public:
  using object_type = FuncObj<R(A...)>;
  static constexpr const char* py_name = "function";

  Func() noexcept = default;
  Func(NoneType) noexcept {}
  explicit Func(object_type* p) noexcept : p_(p) {}
  // From any C++ callable whose result is, or can be cast to, R.
  template <class F>
    requires(!PyValue<F> && std::invocable<std::decay_t<F>&, A...>)
  Func(F&& f);

  R operator()(A... args) const {
    if (!p_) [[unlikely]] throw_type_error("'NoneType' object is not callable");
    const Ref<object_type> alive = p_;           // the function may replace the variable it is in
    return alive->invoke(std::forward<A>(args)...);
  }
  object_type* get() const noexcept { return p_.get(); }
  bool is_none() const noexcept { return !p_.get(); }
  Str name() const { return p_->name(); }
  Str qualname() const { return p_->qualname(); }

 private:
  Ref<object_type> p_;
};

template <class Sig, class F>
Func<Sig> func(F&& f, FuncMeta meta);
// The method `f(self, ...)` of an object as a value.
template <class Sig, class T, class F>
Func<Sig> bound(T self, F f, FuncMeta meta);

// A nested function that is mentioned several times: every value made from it is the same function.
template <class F>
class Identified {
 public:
  explicit Identified(F f);
  template <class... A>
    requires std::invocable<const F&, A...>
  decltype(auto) operator()(A&&... args) const { return f_(std::forward<A>(args)...); }
  const void* identity() const { return token_.get(); }

 private:
  F f_;
  Ref<Object> token_;
};
template <class F>
Identified<std::decay_t<F>> identified(F&& f) {
  return Identified<std::decay_t<F>>(std::forward<F>(f));
}

// A lambda that can call itself: recursive([&](auto& self, Int n) -> Int {...}).
template <class F>
class Recursive {
 public:
  explicit Recursive(F f) : f_(std::move(f)) {}
  template <class... A>
  decltype(auto) operator()(A&&... args) const { return f_(*this, std::forward<A>(args)...); }
  const void* identity() const requires requires(const F& f) { f.identity(); } { return f_.identity(); }

 private:
  F f_;
};
template <class F>
Recursive<std::decay_t<F>> recursive(F&& f) {
  return Recursive<std::decay_t<F>>(std::forward<F>(f));
}

}  // namespace py
