// Base object, reference handles and forward declarations.
//
// Conventions used by the whole runtime (docs/DESIGN.md section 3):
//  * Every heap value derives from py::Object and is intrusively counted.
//  * Handles (Ref<T>, Str, List<T>, Dict<K,V>, ...) are cheap to copy; a null
//    handle IS Python's None.
//  * Nothing here is atomic: threads run under a GIL (see threading).
#pragma once

#include <concepts>
#include <cstddef>
#include <cstdint>
#include <optional>
#include <string_view>
#include <type_traits>
#include <utility>
#include <vector>

namespace py {

struct NoneType {
  friend constexpr bool operator==(NoneType, NoneType) { return true; }
};
inline constexpr NoneType None{};

class Int;                                  // checked int64, or big integer
class Str;                                  // immutable unicode string handle
class Bytes;                                // bytes
class ByteArray;                            // bytearray
class Any;                                  // dynamically typed value
class Range;                                // range(...)
class CopyMemo;                             // copy.deepcopy, see mod_copy.hpp
template <class T> class Ref;
struct Args;                                // positional + keyword arguments, all Any
template <class T> class List;
template <class T> class Set;
template <class T> class FrozenSet;
template <class K, class V> class Dict;
template <class T> class VTuple;            // tuple[T, ...]
template <class... Ts> class Tuple;         // tuple[A, B, C]
template <class T> class Iter;              // iterator / generator (coroutine type)
template <class Sig> class Func;            // Func<R(A...)>

enum class BinOp { Add, Sub, Mul, TrueDiv, FloorDiv, Mod, Pow, MatMul, And, Or, Xor, LShift, RShift };
enum class UnaryOp { Neg, Pos, Invert, Abs };

struct ClassTag;  // func.hpp

class Object;
namespace detail {
inline bool weak_refs_exist = false;              // mod__weakref.hpp sets these
inline void (*object_dies)(Object*) = nullptr;
}  // namespace detail

class Object {
 public:
  Object() = default;
  Object(const Object&) = delete;
  Object& operator=(const Object&) = delete;
  virtual ~Object() = default;

  void py_incref() const noexcept { ++py_refs_; }
  void py_decref() const noexcept {
    if (--py_refs_ == 0) {
      if (detail::weak_refs_exist) [[unlikely]] detail::object_dies(const_cast<Object*>(this));
      delete this;
    }
  }
  std::int64_t py_refcount() const noexcept { return py_refs_; }

  // The dynamic protocol, used when a value sits inside py::Any or inside a
  // container.  Runtime classes and generated classes override what they
  // support; defaults behave like a plain Python object or raise TypeError /
  // AttributeError with CPython's wording.
  virtual Str py_type_name() = 0;                       // "list", "Dog"
  virtual Str py_error_name();                          // as messages say it: "numpy.float64"
  virtual Str py_type_qualname();                       // "Dog", "Kennel.Dog"
  virtual const ClassTag* py_class() { return nullptr; }  // the class, if this is a class used as a value
  virtual const void* py_identity() { return this; }      // what `is` and id() go by: not `this` for functions, classes and boxed iterators
  virtual std::string_view py_module() { return "__main__"; }  // type(x).__module__
  virtual Str py_repr();                                // <__main__.Dog object at 0x..>
  virtual Str py_str();                                 // py_repr()
  virtual Str py_format(const Str& spec);               // py_str() if spec is empty
  virtual bool py_bool();                               // true
  virtual Int py_len();
  virtual Int py_hash();                                // identity
  virtual bool py_eq(const Any& other);                 // identity
  virtual bool py_lt(const Any& other);
  virtual bool py_le(const Any& other);
  virtual bool py_gt(const Any& other);
  virtual bool py_ge(const Any& other);
  virtual bool py_contains(const Any& item);            // falls back to py_iter()
  virtual Any py_getitem(const Any& key);
  virtual void py_setitem(const Any& key, const Any& value);
  virtual void py_delitem(const Any& key);
  virtual Iter<Any> py_iter();
  virtual Any py_next();                                // raises StopIteration
  virtual Any py_call(const Args& args);
  virtual Any py_call_method(std::string_view name, const Args& args);
  virtual Any py_getattr(std::string_view name);
  virtual void py_setattr(std::string_view name, const Any& value);
  virtual bool py_hasattr(std::string_view name);
  // vars(x), one attribute at a time; false after the last one.
  virtual bool py_var(std::size_t index, Str& name, Any& value);
  // Returns false when the operation is not supported (Python's NotImplemented).
  // `reflected` means: other OP self.
  virtual bool py_binop(BinOp op, const Any& other, bool reflected, Any& result);
  virtual bool py_unary(UnaryOp op, Any& result);
  // divmod(self, other), or divmod(other, self): only numbers of the runtime.
  virtual bool py_divmod(const Any&, bool /*reflected*/, Any&) { return false; }
  virtual bool py_has_divmod() { return false; }        // it is one of those
  // In-place operators (__iadd__...).  False: use py_binop and rebind instead.
  virtual bool py_ibinop(BinOp op, const Any& other, Any& result);
  virtual Int py_int();                                 // int(x)
  virtual bool py_is_tuple() { return false; }          // a named tuple: isinstance(x, tuple)
  virtual bool py_is_array() { return false; }          // a list or tuple of the runtime itself
  virtual bool py_is_dict() { return false; }           // a Counter: isinstance(x, dict)
  // An object of a program class based on "list", "dict", "OrderedDict" or "defaultdict": which one, and its items.
  virtual std::string_view py_container() { return {}; }
  virtual Any py_contents();
  virtual bool py_plain_repr() { return false; }        // it is shown as the plain list or dict would be
  virtual bool py_is_a(std::string_view abc);           // isinstance(x, collections.abc.Mapping) and so on
  virtual bool py_index(Int&) { return false; }         // __index__(); false: it has none
  virtual bool py_bytes(Any&) { return false; }         // __bytes__(); false: it has none
  virtual double py_float();                            // float(x)
  virtual Any py_enter();                               // with x as y
  virtual bool py_exit(const Any& type, const Any& value, const Any& tb);
  // copy.copy(x) when memo is null, else copy.deepcopy(x); see mod_copy.hpp.
  virtual Ref<Object> py_copy(CopyMemo* memo);

 private:
  mutable std::int64_t py_refs_ = 0;
};

[[noreturn]] void throw_none_attribute();  // 'NoneType' object has no attribute ...

// Owning handle to a T (a user class or a plain runtime class).  T may be
// incomplete wherever only declarations are needed.
template <class T>
class Ref {
 public:
  using element_type = T;

  Ref() noexcept = default;
  Ref(NoneType) noexcept {}
  Ref(std::nullptr_t) noexcept {}
  explicit Ref(T* p) noexcept : p_(p) {
    if (p_) p_->py_incref();
  }
  Ref(const Ref& o) noexcept : p_(o.p_) {
    if (p_) p_->py_incref();
  }
  Ref(Ref&& o) noexcept : p_(std::exchange(o.p_, nullptr)) {}
  template <class U>
    requires(!std::same_as<U, T> && std::convertible_to<U*, T*>)
  Ref(const Ref<U>& o) noexcept : p_(o.get()) {
    if (p_) p_->py_incref();
  }
  Ref& operator=(Ref o) noexcept {
    std::swap(p_, o.p_);
    return *this;
  }
  ~Ref() {
    if (p_) p_->py_decref();
  }

  T* get() const noexcept { return p_; }
  T* operator->() const {
    if (!p_) [[unlikely]] throw_none_attribute();
    return p_;
  }
  T& operator*() const { return *operator->(); }
  explicit operator bool() const noexcept { return p_ != nullptr; }  // "is not None"

 private:
  T* p_ = nullptr;
};

// `self` used as a value inside a method: py::self(this).
template <class T>
Ref<T> self(T* p) {
  return Ref<T>(p);
}

// keep(x)->f(...): x may lose its last owner while f runs, or while the arguments
// are evaluated (`self.state.next(self)` stores another state); this owns it until then.
template <class T>
std::remove_cvref_t<T> keep(T&& x) {
  return std::forward<T>(x);
}

// make<Dog>(args...) allocates a Dog and runs __init__(args...) when it has one;
// otherwise the arguments go to the C++ constructor.
template <class T, class... A>
Ref<T> make(A&&... args) {
  // A class may give the same object again: ZoneInfo("UTC") is ZoneInfo("UTC").
  if constexpr (requires { T::py_make(std::forward<A>(args)...); }) return T::py_make(std::forward<A>(args)...);
  else if constexpr (requires(T& t) { t.__init__(std::forward<A>(args)...); }) {
    Ref<T> r(new T());
    // Exceptions remember all constructor arguments, whatever __init__ does.
    if constexpr (requires { r->py_new_args(args...); }) r->py_new_args(args...);
    r->__init__(std::forward<A>(args)...);
    if constexpr (requires { r->py_finished; }) r->py_finished = true;
    return r;
  } else {
    Ref<T> r(new T(std::forward<A>(args)...));
    if constexpr (requires { r->py_finished; }) r->py_finished = true;
    return r;
  }
}

// A variable shared between a function and closures that outlive it.
template <class T>
class Cell {
  struct Box {
    std::int64_t refs = 1;
    T value{};
  };

 public:
  Cell() : b_(new Box) {}
  Cell(T v) : b_(new Box{1, std::move(v)}) {}
  Cell(const Cell& o) noexcept : b_(o.b_) { ++b_->refs; }
  Cell& operator=(const Cell&) = delete;
  ~Cell() {
    if (--b_->refs == 0) delete b_;
  }
  T& operator*() const noexcept { return b_->value; }

 private:
  Box* b_;
};

// An attribute that shows another one until it is given a value of its own: an instance
// attribute hides the class attribute, and a subclass's attribute the one of its base class.
template <class T>
class Inherited {
 public:
  constexpr explicit Inherited(const T* from) : plain_(from) {}
  constexpr explicit Inherited(const Inherited* from) : inherited_(from) {}
  void follow(const T* from) { plain_ = from, inherited_ = nullptr; }
  void follow(const Inherited* from) { inherited_ = from; }

  const T& get() const {
    const Inherited* x = this;
    while (!x->own_ && x->inherited_) x = x->inherited_;
    return x->own_ ? *x->own_ : *x->plain_;
  }
  T& own() {  // a value to change in place
    if (!own_) own_.emplace(get());
    return *own_;
  }
  bool has_own() const { return own_.has_value(); }
  Inherited& operator=(T value) {
    own_ = std::move(value);
    return *this;
  }

 private:
  const T* plain_ = nullptr;
  const Inherited* inherited_ = nullptr;
  std::optional<T> own_;
};

}  // namespace py
