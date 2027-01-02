// py::Any: a dynamically typed Python value in 16 bytes.
//
// None, bool, int and float are stored inline; everything else is a counted
// Object*.  Every operator behaves like CPython's, including error messages.
//
// How a type T gets in and out of an Any is described by AnyTraits<T>.  The
// primary template serves every handle class with
//     using object_type = X;   // derives from Object
//     X* get() const;          // null means None
//     explicit T(X*);          // shares ownership
//     static constexpr const char* py_name = "list";   // optional, for messages
// Value types and types converted element by element (Tuple, VTuple, FrozenSet,
// Iter, Range) specialise it.  A trait must compile for every T, because Func
// instantiates it for all its parameter types.
#pragma once

#include "str.hpp"

namespace py {

// Types that count as Python values: they convert to Any, and == < etc. work on
// them.  Handle classes defined in mod_*.hpp opt in with
//     using py_value_tag = void;
template <class T>
struct is_py_value : std::bool_constant<requires { typename T::py_value_tag; }> {};
template <> struct is_py_value<NoneType> : std::true_type {};
template <> struct is_py_value<Int> : std::true_type {};
template <> struct is_py_value<Str> : std::true_type {};
template <> struct is_py_value<Any> : std::true_type {};
template <> struct is_py_value<Range> : std::true_type {};
template <class T> struct is_py_value<Ref<T>> : std::true_type {};
template <class T> struct is_py_value<List<T>> : std::true_type {};
template <class T> struct is_py_value<Set<T>> : std::true_type {};
template <class T> struct is_py_value<FrozenSet<T>> : std::true_type {};
template <class K, class V> struct is_py_value<Dict<K, V>> : std::true_type {};
template <class T> struct is_py_value<VTuple<T>> : std::true_type {};
template <class... Ts> struct is_py_value<Tuple<Ts...>> : std::true_type {};
template <class T> struct is_py_value<Iter<T>> : std::true_type {};
template <class S> struct is_py_value<Func<S>> : std::true_type {};
template <class T>
concept PyValue = is_py_value<std::remove_cvref_t<T>>::value;

template <class T>
struct AnyTraits;

class Any {
 public:
  enum class Tag : std::uint8_t { None, Bool, Int, Float, BigInt, Str, Object };  // from BigInt on: counted

  Any() noexcept { u_.i = 0; }
  Any(NoneType) noexcept { u_.i = 0; }
  template <class T>
    requires std::is_arithmetic_v<T>
  Any(T v) : Any() {
    if constexpr (std::same_as<T, bool>) {
      tag_ = Tag::Bool;
      u_.i = v;
    } else if constexpr (std::floating_point<T>) {
      tag_ = Tag::Float;
      u_.d = static_cast<double>(v);
    } else {
      *this = Any(Int(v));
    }
  }
  Any(const Int& v) noexcept;
  Any(const Str& s) noexcept : Any(s.get(), Tag::Str) {}
  template <std::size_t N>
  Any(const char (&literal)[N]) : Any(Str(literal)) {}
  template <class P>
    requires std::same_as<P, const char*>
  Any(P c_string) : Any(Str(c_string)) {}
  Any(const std::string& s) : Any(Str(s)) {}
  Any(std::string_view s) : Any(Str(s)) {}
  template <class T>
  Any(const Ref<T>& r) noexcept : Any(static_cast<Object*>(r.get()), Tag::Object) {}
  explicit Any(Object* o) noexcept : Any(o, Tag::Object) {}  // not for StrObj
  template <PyValue T>
  Any(const T& v) : Any(AnyTraits<T>::box(v)) {}

  Any(const Any& o) noexcept : tag_(o.tag_), u_(o.u_) { if (tag_ >= Tag::BigInt) u_.o->py_incref(); }
  Any(Any&& o) noexcept : tag_(std::exchange(o.tag_, Tag::None)), u_(o.u_) {}
  Any& operator=(const Any& o) noexcept { return *this = Any(o); }
  Any& operator=(Any&& o) noexcept {
    std::swap(tag_, o.tag_);
    std::swap(u_, o.u_);
    return *this;
  }
  ~Any() { if (tag_ >= Tag::BigInt) u_.o->py_decref(); }

  // ---- Inspection (exact types, no conversion) ----
  Tag tag() const noexcept { return tag_; }
  bool is_none() const noexcept { return tag_ == Tag::None; }
  bool is_bool() const noexcept { return tag_ == Tag::Bool; }
  bool is_int() const noexcept { return tag_ == Tag::Int || tag_ == Tag::BigInt; }  // not bool
  bool is_float() const noexcept { return tag_ == Tag::Float; }
  bool is_str() const noexcept { return tag_ == Tag::Str; }
  bool is_object() const noexcept { return tag_ == Tag::Object; }
  bool as_bool() const noexcept { return u_.i != 0; }          // needs is_bool()
  double as_float() const noexcept { return u_.d; }            // needs is_float()
  std::int64_t raw_i64() const noexcept { return u_.i; }       // needs Tag::Int or Bool
  Int as_int() const;                                          // needs is_int() or is_bool()
  Str as_str() const noexcept { return Str(static_cast<StrObj*>(u_.o)); }  // needs is_str()
  Object* object() const noexcept { return tag_ == Tag::Object ? u_.o : nullptr; }
  // isinstance(x, T): bool counts as Int, as in Python.
  template <class T>
  bool is() const { return AnyTraits<T>::is(*this); }

  // ---- The dynamic protocol ----
  template <class... A>
  Any call(A&&... args) const;
  template <class... A>
  Any operator()(A&&... args) const { return call(std::forward<A>(args)...); }
  Any call_args(const Args& args) const;
  template <class... A>
  Any call_method(std::string_view name, A&&... args) const;
  Any call_method_args(std::string_view name, const Args& args) const;
  Any getattr(std::string_view name) const;
  void setattr(std::string_view name, const Any& value) const;
  bool hasattr(std::string_view name) const;
  Any getitem(const Any& key) const;
  Any operator[](const Any& key) const { return getitem(key); }
  void setitem(const Any& key, const Any& value) const;
  void delitem(const Any& key) const;
  Any slice(const Any& start, const Any& stop = None, const Any& step = None) const;
  void set_slice(const Any& start, const Any& stop, const Any& step, const Any& items) const;
  void del_slice(const Any& start, const Any& stop = None, const Any& step = None) const;
  bool contains(const Any& item) const;
  Any enter() const;                                        // __enter__
  bool exit(const Any& type, const Any& value, const Any& tb) const;  // __exit__

  // ---- Operators ----
  friend Any operator+(const Any& a, const Any& b);
  friend Any operator-(const Any& a, const Any& b);
  friend Any operator*(const Any& a, const Any& b);
  friend Any operator%(const Any& a, const Any& b);
  friend Any operator&(const Any& a, const Any& b);
  friend Any operator|(const Any& a, const Any& b);
  friend Any operator^(const Any& a, const Any& b);
  friend Any operator-(const Any& a);
  friend Any operator+(const Any& a);
  friend Any operator~(const Any& a);
  // In place: a list or set inside the Any is changed, other values replaced.
  Any& operator+=(const Any& b);
  Any& operator-=(const Any& b);
  Any& operator*=(const Any& b);
  Any& operator%=(const Any& b);
  Any& operator&=(const Any& b);
  Any& operator|=(const Any& b);
  Any& operator^=(const Any& b);

 private:
  Any(Object* o, Tag tag) noexcept : tag_(o ? tag : Tag::None) {
    u_.o = o;
    if (o) o->py_incref();
  }

  Tag tag_ = Tag::None;
  union {
    std::int64_t i;
    double d;
    Object* o;
  } u_;
};
static_assert(sizeof(Any) == 16);

// The arguments of a dynamic call.
struct Args {
  std::vector<Any> pos;
  std::vector<std::pair<Str, Any>> kw;

  template <class... A>
  static Args of(A&&... a) {
    Args args;
    args.pos.reserve(sizeof...(A));
    (args.pos.emplace_back(Any(std::forward<A>(a))), ...);
    return args;
  }
};

// Matches the arguments of a dynamic call to a runtime method against its
// parameter names; TypeError on a mismatch.
//     BoundArgs a("split", args, {"sep", "maxsplit"}, 0);
//     return s.split(a.get<Str>(0, None), a.get<Int>(1, -1));
class BoundArgs {
 public:
  BoundArgs(std::string_view function, const Args& args, std::initializer_list<const char*> names,
            std::size_t required);
  bool has(std::size_t i) const { return i < kFew ? few_set_[i] : many_[i - kFew].second; }
  const Any& operator[](std::size_t i) const { return i < kFew ? few_[i] : many_[i - kFew].first; }
  template <class T>
  T get(std::size_t i) const;
  template <class T>
  T get(std::size_t i, T fallback) const;

 private:
  void put(std::size_t i, const Any& value);
  static constexpr std::size_t kFew = 4;  // these need no memory of their own
  Any few_[kFew];
  bool few_set_[kFew] = {};
  std::vector<std::pair<Any, bool>> many_;  // the rest: value, was it given
};

// slice(a, b, c), also what x[a:b:c] passes to a user's __getitem__.
class Slice : public Object {
 public:
  explicit Slice(Any stop) : stop(std::move(stop)) {}
  Slice(Any start, Any stop, Any step = None)
      : start(std::move(start)), stop(std::move(stop)), step(std::move(step)) {}
  Str py_type_name() override;
  Str py_repr() override;
  bool py_eq(const Any& other) override;
  Any py_getattr(std::string_view name) override;
  SliceRange resolve(std::int64_t length) const;   // positions in a sequence
  Tuple<Int, Int, Int> indices(const Int& length) const;

  Any start, stop, step;
};

// Text of the object: 'int', 'NoneType', 'Dog'...
Str type_name(const Any& x);
std::string type_name_std(const Any& x);
[[noreturn]] void throw_expected(std::string_view expected, const Any& got);  // "expected int, got str"

Any binop(BinOp op, const Any& a, const Any& b);     // a OP b
[[noreturn]] void refuse(BinOp op, const Any& a, const Any& b, bool in_place = false);  // TypeError: neither can do it
void inplace_binop(BinOp op, Any& a, const Any& b);  // a OP= b
Any unary(UnaryOp op, const Any& a);
const char* binop_symbol(BinOp op);
Int to_index(const Any& x);  // an int where Python needs __index__

namespace detail {
inline Any enum_plain(const Any& x);  // enum.hpp: the value of an IntEnum or StrEnum member, else x
}

}  // namespace py
