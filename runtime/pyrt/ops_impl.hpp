// Bodies of the generic operations.
#pragma once

#include "any_impl.hpp"

namespace py {

namespace detail {

template <class T>
concept AnyType = std::same_as<T, Any>;
template <class T>
concept NoneLike = std::same_as<T, NoneType>;

// The Python number behind a C++ one: Int or double.
template <class T>
auto num(const T& x) {
  if constexpr (std::floating_point<T>) return static_cast<double>(x);
  else return Int(x);
}
template <class T>
double num_double(const T& x) {
  if constexpr (std::floating_point<T>) return static_cast<double>(x);
  else return to_double(Int(x));
}
template <class T>
Any boxed(const T& x) { return Any(x); }

inline constexpr std::int64_t kHashNone = 4238894112;

inline std::int64_t hash_double(double v) {
  if (!std::isfinite(v)) return std::isinf(v) ? (v > 0 ? 314159 : -314159) : 0;
  int e = 0;
  double m = std::frexp(v, &e);
  const bool negative = m < 0;
  m = std::fabs(m);
  std::uint64_t x = 0;  // m * 2**e modulo 2**61 - 1, 28 bits at a time
  while (m != 0) {
    x = ((x << 28) & kHashModulus) | x >> 33;
    m *= 268435456.0;
    e -= 28;
    const auto y = static_cast<std::uint64_t>(m);
    m -= static_cast<double>(y);
    x += y;
    if (x >= kHashModulus) x -= kHashModulus;
  }
  e = e >= 0 ? e % 61 : 60 - (-1 - e) % 61;
  x = ((x << e) & kHashModulus) | x >> (61 - e);
  const auto r = negative ? -static_cast<std::int64_t>(x) : static_cast<std::int64_t>(x);
  return r == -1 ? -2 : r;
}
inline std::int64_t hash_str(const Str& s) {
  const StrObj* p = s.get();
  if (!p) return kHashNone;
  if (p->hash == 0) p->hash = hash_bytes(p->view());
  return p->hash;
}
inline std::int64_t hash_object(Object* o) {
  if (!o) return kHashNone;
  const Int h = o->py_hash();
  const std::int64_t v = h.fits_i64() ? h.to_i64() : hash_i64(h);
  return v == -1 ? -2 : v;
}
inline std::int64_t hash_any(const Any& x) {
  switch (x.tag()) {
    case Any::Tag::None: return kHashNone;
    case Any::Tag::Bool:
    case Any::Tag::Int:
    case Any::Tag::BigInt: return hash_i64(x.as_int());
    case Any::Tag::Float: return hash_double(x.as_float());
    case Any::Tag::Str: return hash_str(x.as_str());
    case Any::Tag::Object: break;
  }
  return hash_object(x.object());
}

inline void append_any(std::string& out, const Any& x, bool as_repr) {
  switch (x.tag()) {
    case Any::Tag::None: out += "None"; return;
    case Any::Tag::Bool: out += x.as_bool() ? "True" : "False"; return;
    case Any::Tag::Int:
    case Any::Tag::BigInt: append_int(out, x.as_int()); return;
    case Any::Tag::Float: out += float_repr(x.as_float()); return;
    case Any::Tag::Str: out += as_repr ? x.as_str().quoted().view() : x.as_str().view(); return;
    case Any::Tag::Object: break;
  }
  out += (as_repr ? x.object()->py_repr() : x.object()->py_str()).view();
}

// Two values that stand for the same class or function are one object in Python.
inline bool same_object(Object* a, Object* b) { return a == b || (a && b && a->py_identity() == b->py_identity()); }
template <class T> inline constexpr bool is_func = false;
template <class S> inline constexpr bool is_func<Func<S>> = true;
inline bool any_is(const Any& a, const Any& b) {
  if (a.is_float() && b.is_float()) return std::bit_cast<std::uint64_t>(a.as_float()) == std::bit_cast<std::uint64_t>(b.as_float());
  if (is_number(a) || is_number(b)) return a.tag() == b.tag() && a.as_int() == b.as_int();
  if (a.is_str() && b.is_str()) return a.as_str().get() == b.as_str().get();
  if (a.tag() != b.tag()) return false;
  if (same_object(a.object(), b.object())) return true;
  return a.is_object() && a.object()->py_type_name() == "type" && b.object()->py_type_name() == "type" && a.object()->py_eq(b);   // type(x) is int
}

}  // namespace detail

// ---- repr, str, truth, hash, len -------------------------------------------------------
template <class T>
void append_repr(std::string& out, const T& x) {
  if constexpr (std::same_as<T, bool>) out += x ? "True" : "False";
  else if constexpr (IntLike<T>) append_int(out, Int(x));
  else if constexpr (std::floating_point<T>) out += float_repr(static_cast<double>(x));
  else if constexpr (detail::NoneLike<T>) out += "None";
  else if constexpr (StrLike<T>) out += Str(x).quoted().view();
  else if constexpr (detail::AnyType<T>) detail::append_any(out, x, true);
  else out += repr(x).view();
}
template <class T>
void append_str(std::string& out, const T& x) {
  if constexpr (std::same_as<T, Str>) out += x.is_none() ? std::string_view("None") : x.view();
  else if constexpr (StrLike<T>) out += std::string_view(x);
  else if constexpr (detail::AnyType<T>) detail::append_any(out, x, false);
  else if constexpr (Handle<T>) out += str(x).view();
  else append_repr(out, x);
}
template <class T>
Str repr(const T& x) {
  if constexpr (Number<T> || detail::NoneLike<T> || detail::AnyType<T>) {
    std::string s;
    append_repr(s, x);
    return s;
  } else if constexpr (StrLike<T>) {
    return Str(x).quoted();
  } else if constexpr (Handle<T>) {
    return x.get() ? static_cast<Object*>(x.get())->py_repr() : Str("None");
  } else if constexpr (Nullable<T>) {
    std::string s;
    append_repr(s, x);
    return s;
  } else {
    return Any(x).object()->py_repr();
  }
}
template <class T>
Str str(const T& x) {
  if constexpr (std::same_as<T, Str>) return x.is_none() ? Str("None") : x;
  else if constexpr (StrLike<T>) return Str(x);
  else if constexpr (detail::AnyType<T>) {
    if (x.is_str()) return x.as_str();
    if (x.is_object()) return x.object()->py_str();
    return repr(x);
  } else if constexpr (Handle<T>) return x.get() ? static_cast<Object*>(x.get())->py_str() : Str("None");
  else return repr(x);
}
inline Str str() { return ""; }
template <class T>
Str ascii(const T& x) {
  const Str r = repr(x);
  if (r.isascii()) return r;
  return detail::map_chars(r.view(), [](std::string& out, char32_t c, const char*) {
    if (c < 0x80) return void(out += static_cast<char>(c));
    char buf[12];
    std::snprintf(buf, sizeof buf, c < 0x100 ? "\\x%02x" : c < 0x10000 ? "\\u%04x" : "\\U%08x", static_cast<unsigned>(c));
    out += buf;
  });
}

template <class T>
bool truthy(const T& x) {
  if constexpr (std::same_as<T, bool>) return x;
  else if constexpr (Number<T>) return x != 0;
  else if constexpr (detail::NoneLike<T>) return false;
  else if constexpr (std::same_as<T, Str>) return x.get() && x.get()->size != 0;
  else if constexpr (StrLike<T>) return !std::string_view(x).empty();
  else if constexpr (detail::AnyType<T>) {
    switch (x.tag()) {
      case Any::Tag::None: return false;
      case Any::Tag::Bool:
      case Any::Tag::Int: return x.raw_i64() != 0;
      case Any::Tag::BigInt: return true;
      case Any::Tag::Float: return x.as_float() != 0;
      case Any::Tag::Str: return x.as_str().get()->size != 0;
      case Any::Tag::Object: break;
    }
    return x.object()->py_bool();
  } else if constexpr (Handle<T>) return x.get() && static_cast<Object*>(x.get())->py_bool();
  else return x.size() != 0;
}

template <class T>
std::int64_t hash_raw(const T& x) {
  if constexpr (IntLike<T>) return hash_i64(Int(x));
  else if constexpr (std::floating_point<T>) return detail::hash_double(static_cast<double>(x));
  else if constexpr (detail::NoneLike<T>) return detail::kHashNone;
  else if constexpr (StrLike<T>) return detail::hash_str(Str(x));
  else if constexpr (detail::AnyType<T>) return detail::hash_any(x);
  else if constexpr (Handle<T>) return detail::hash_object(x.get());
  else return detail::hash_any(Any(x));
}
template <class T>
Int hash(const T& x) { return hash_raw(x); }

template <class T>
Int len(const T& x) {
  if constexpr (std::same_as<T, Str>) return x.size();
  else if constexpr (StrLike<T>) return utf8_length(x);
  else if constexpr (detail::AnyType<T>) {
    if (x.is_str()) return x.as_str().size();
    if (!x.is_object()) throw_type_error("object of type '" + type_name_std(x) + "' has no len()");
    return x.object()->py_len();
  } else if constexpr (Handle<T>) {
    if (!x.get()) throw_type_error("object of type 'NoneType' has no len()");
    return static_cast<Object*>(x.get())->py_len();
  } else if constexpr (requires { x.size(); }) return Int(x.size());
  else return len(Any(x));
}

template <class T>
Str type_name(const T& x) {
  if constexpr (Handle<T> && !std::same_as<T, Str>) return x.get() ? static_cast<Object*>(x.get())->py_type_name() : Str("NoneType");
  else return type_name(Any(x));
}
template <class T>
Str type_qualname(const T& x) {
  if constexpr (Handle<T> && !std::same_as<T, Str>) return x.get() ? static_cast<Object*>(x.get())->py_type_qualname() : Str("NoneType");
  else if constexpr (detail::AnyType<T>) return x.is_object() ? x.object()->py_type_qualname() : type_name(x);
  else return type_name(x);
}
template <std::size_t Least, std::size_t Most, class X>
auto star_args(const X& xs, std::string_view name) {
  auto items = List<elem_t<const X>>::make(xs);
  if (const std::size_t n = items.size(); n < Least || n > Most)
    throw_type_error(std::string(name) + (Least == Most ? "() takes exactly " : n < Least ? "() takes at least " : "() takes at most ") +
                     std::to_string(n < Least ? Least : Most) + ((n < Least ? Least : Most) == 1 ? " argument (" : " arguments (") + std::to_string(n) + " given)");
  return items;
}

// vars(x) in a `for` statement or comprehension: looks at the object again at every step, so
// it sees attributes that the loop changes.
class LiveVars {
 public:
  enum class Part { keys, values, items };
  template <Part P>
  struct View {
    Ref<Object> object;
    class iterator {
     public:
      using value_type = std::conditional_t<P == Part::items, Tuple<Str, Any>, std::conditional_t<P == Part::keys, Str, Any>>;
      using difference_type = std::ptrdiff_t;
      iterator() = default;
      explicit iterator(Object* o) : o_(o) { load(); }
      value_type operator*() const {
        if constexpr (P == Part::items) return {name_, value_};
        else if constexpr (P == Part::keys) return name_;
        else return value_;
      }
      iterator& operator++() {
        ++index_;
        load();
        return *this;
      }
      void operator++(int) { ++*this; }
      bool operator==(std::default_sentinel_t) const { return !more_; }

     private:
      void load() { more_ = o_->py_var(index_, name_, value_); }
      Object* o_ = nullptr;
      std::size_t index_ = 0;
      Str name_;
      Any value_;
      bool more_ = false;
    };
    iterator begin() const { return iterator(object.get()); }
    std::default_sentinel_t end() const { return {}; }
  };
  explicit LiveVars(const Any& x, bool attribute) : object_(x.object()) {
    if (object_.get()) return;
    if (attribute) throw_error<AttributeError>(("'" + type_name_std(x) + "' object has no attribute '__dict__'").c_str());
    throw_type_error("vars() argument must have __dict__ attribute");
  }
  View<Part::keys> keys() const { return {object_}; }
  View<Part::values> values() const { return {object_}; }
  View<Part::items> items() const { return {object_}; }
  auto begin() const { return keys().begin(); }
  auto end() const { return keys().end(); }

 private:
  Ref<Object> object_;
};
template <class T>
LiveVars live_vars(const T& x, bool attribute = false) { return LiveVars(Any(x), attribute); }
template <class T>
Dict<Str, Any> vars(const T& x, bool attribute) {
  auto out = Dict<Str, Any>::make();
  for (auto [name, value] : live_vars(x, attribute).items()) out.set(name, value);
  return out;
}

template <class A, class B>
bool same_type(const A& a, const B& b) {
  if (type_name(a) != type_name(b)) return false;
  const Any x(a), y(b);
  if (!x.is_object() || !y.is_object()) return true;
  return x.object()->py_type_qualname() == y.object()->py_type_qualname() && x.object()->py_module() == y.object()->py_module();
}
template <class T>
Int id(const T& x) {
  if constexpr (Handle<T>) return x.get() ? static_cast<std::int64_t>(reinterpret_cast<std::uintptr_t>(static_cast<Object*>(x.get())->py_identity())) : 0;
  else if constexpr (detail::AnyType<T>) return x.is_object() ? id(Ref<Object>(x.object())) : x.is_str() ? id(x.as_str()) : hash(x);
  else return hash(x);
}

// ---- Comparison ----------------------------------------------------------------------------
template <class A, class B>
bool eq(const A& a, const B& b) {
  if constexpr (Number<A> && Number<B>) return detail::num(a) == detail::num(b);
  else if constexpr (std::same_as<A, Str> && std::same_as<B, Str>) return str_equal(a, b);
  else if constexpr (std::same_as<A, Str> && StrLike<B>) return a.get() && a.get()->view() == std::string_view(b);
  else if constexpr (StrLike<A> && std::same_as<B, Str>) return eq(b, a);
  else if constexpr ((Number<A> && StrLike<B>) || (StrLike<A> && Number<B>)) return false;
  else return detail::any_eq(Any(a), Any(b));
}
template <class A, class B>
bool ne(const A& a, const B& b) { return !eq(a, b); }

#define PYRT_ORDER(name, op, order)                                                                  \
  template <class A, class B>                                                                        \
  bool name(const A& a, const B& b) {                                                                \
    if constexpr (Number<A> && Number<B>) return detail::num(a) op detail::num(b);                   \
    else if constexpr (std::same_as<A, Str> && std::same_as<B, Str>) {                               \
      if (a.get() && b.get()) [[likely]] return str_compare(a, b) op 0;                              \
      return detail::any_order(detail::Order::order, a, b);                                          \
    } else {                                                                                         \
      const Any p(a), q(b);                                                                          \
      if (p.tag() == Any::Tag::Int && q.tag() == Any::Tag::Int) return p.raw_i64() op q.raw_i64();   \
      if (p.is_float() && q.is_float()) return p.as_float() op q.as_float();                         \
      return detail::any_order(detail::Order::order, p, q);                                          \
    }                                                                                                \
  }
PYRT_ORDER(lt, <, Lt)
PYRT_ORDER(le, <=, Le)
PYRT_ORDER(gt, >, Gt)
PYRT_ORDER(ge, >=, Ge)
#undef PYRT_ORDER

template <class T>
bool is_none(const T& x) {
  if constexpr (detail::NoneLike<T>) return true;
  else if constexpr (detail::AnyType<T>) return x.is_none();
  else if constexpr (Handle<T>) return !x.get();
  else if constexpr (Nullable<T>) return x.null();
  else return false;
}
template <class A, class B>
bool is_(const A& a, const B& b) {
  if constexpr (detail::NoneLike<A>) return is_none(b);
  else if constexpr (detail::NoneLike<B>) return is_none(a);
  else if constexpr (Handle<A> && Handle<B> && !detail::is_func<A> && !detail::is_func<B>) return static_cast<const Object*>(a.get()) == static_cast<const Object*>(b.get());
  else if constexpr (std::same_as<A, B> && Nullable<A> && !Handle<A>) return a.same(b);
  else return detail::any_is(Any(a), Any(b));
}
template <class C, class T>
bool contains(const C& c, const T& item) {
  if constexpr (std::same_as<C, Str> && std::same_as<T, Str>) return c.contains(item);
  else if constexpr (StrLike<C>) return contains(Any(Str(c)), Any(item));
  else if constexpr (detail::AnyType<C>) return c.contains(Any(item));
  else if constexpr (requires { { c.contains(item) } -> std::convertible_to<bool>; }) return c.contains(item);
  else if constexpr (Handle<C>) {
    if (!c.get()) throw_type_error("argument of type 'NoneType' is not iterable");
    return static_cast<Object*>(c.get())->py_contains(Any(item));
  } else return contains(Any(c), Any(item));
}

// ---- Arithmetic ------------------------------------------------------------------------------
#define PYRT_BINARY(name, op, code)                                                \
  template <class A, class B>                                                      \
  auto name(const A& a, const B& b) {                                              \
    if constexpr (Number<A> && Number<B>) return detail::num(a) op detail::num(b); \
    else if constexpr (requires { a op b; }) return a op b;                        \
    else return binop(BinOp::code, Any(a), Any(b));                                \
  }
PYRT_BINARY(add, +, Add)
PYRT_BINARY(sub, -, Sub)
PYRT_BINARY(mul, *, Mul)
#undef PYRT_BINARY
#define PYRT_BITWISE(name, op, code)                                                \
  template <class A, class B>                                                       \
  auto name(const A& a, const B& b) {                                               \
    if constexpr (std::same_as<A, bool> && std::same_as<B, bool>) return static_cast<bool>(a op b); \
    else if constexpr (IntLike<A> && IntLike<B>) return Int(a) op Int(b);           \
    else if constexpr (!(Number<A> && Number<B>) && requires { a op b; }) return a op b; \
    else return binop(BinOp::code, Any(a), Any(b));                                 \
  }
PYRT_BITWISE(bit_and, &, And)
PYRT_BITWISE(bit_or, |, Or)
PYRT_BITWISE(bit_xor, ^, Xor)
#undef PYRT_BITWISE

template <class A, class B>
auto truediv(const A& a, const B& b) {
  if constexpr (IntLike<A> && IntLike<B>) return truediv(Int(a), Int(b));
  else if constexpr (Number<A> && Number<B>) return truediv(detail::num_double(a), detail::num_double(b));
  else {
    const Any p(a), q(b);
    if (double x, y; (p.is_float() || q.is_float()) && detail::as_doubles(p, q, x, y)) return Any(truediv(x, y));
    return binop(BinOp::TrueDiv, p, q);
  }
}
template <class A, class B>
auto floordiv(const A& a, const B& b) {
  if constexpr (IntLike<A> && IntLike<B>) return floordiv(Int(a), Int(b));
  else if constexpr (Number<A> && Number<B>) return floordiv(detail::num_double(a), detail::num_double(b));
  else {
    const Any p(a), q(b);
    if (p.tag() == Any::Tag::Int && q.tag() == Any::Tag::Int) return Any(floordiv(Int(p.raw_i64()), Int(q.raw_i64())));
    if (double x, y; detail::as_doubles(p, q, x, y)) return Any(floordiv(x, y));
    return binop(BinOp::FloorDiv, p, q);
  }
}
template <class A, class B>
auto mod(const A& a, const B& b) {
  if constexpr (std::is_array_v<A>) {  // "%d items" % n
    return mod(Str(a), b);
  } else if constexpr (IntLike<A> && IntLike<B>) return mod(Int(a), Int(b));
  else if constexpr (Number<A> && Number<B>) return mod(detail::num_double(a), detail::num_double(b));
  else if constexpr (std::same_as<A, Str> || ByteHandle<A>) return a % b;
  else {
    const Any p(a), q(b);
    if (p.tag() == Any::Tag::Int && q.tag() == Any::Tag::Int) return Any(mod(Int(p.raw_i64()), Int(q.raw_i64())));
    if (double x, y; detail::as_doubles(p, q, x, y)) return Any(mod(x, y));
    return binop(BinOp::Mod, p, q);
  }
}
template <class A, class B>
auto pow_(const A& a, const B& b) {
  if constexpr (IntLike<A> && IntLike<B>) return detail::int_power(Int(a), Int(b));
  else if constexpr (Number<A> && Number<B>) return float_pow(detail::num_double(a), detail::num_double(b));
  else {
    const Any p(a), q(b);
    if (p.tag() == Any::Tag::Int && q.tag() == Any::Tag::Int) return Any(detail::int_power(Int(p.raw_i64()), Int(q.raw_i64())));
    if (double x, y; detail::as_doubles(p, q, x, y)) return Any(float_pow(x, y));
    return binop(BinOp::Pow, p, q);
  }
}
template <class A, class B>
auto matmul(const A& a, const B& b) { return binop(BinOp::MatMul, Any(a), Any(b)); }
template <class A, class B>
auto divmod(const A& a, const B& b) {
  if constexpr (IntLike<A> && IntLike<B>) {
    const auto [q, r] = divmod_parts(Int(a), Int(b));
    return Tuple<Int, Int>(q, r);
  } else if constexpr (Number<A> && Number<B>) {
    const double x = detail::num_double(a), y = detail::num_double(b);
    if (y == 0) throw_zero_division("float divmod()");
    return Tuple<double, double>(floordiv(x, y), mod(x, y));
  } else if constexpr (requires { a->__divmod__(b); }) {
    return Any(a->__divmod__(b));
  } else if constexpr (requires { b->__rdivmod__(a); }) {
    return Any(b->__rdivmod__(a));
  } else {
    const Any x(a), y(b);
    if (detail::is_integer(x) && detail::is_integer(y)) return Any(divmod(x.as_int(), y.as_int()));
    if (detail::is_number(x) && detail::is_number(y)) return Any(divmod(detail::number_as_double(x), detail::number_as_double(y)));
    if (!x.is_object() && !y.is_object())
      throw_type_error("unsupported operand type(s) for divmod(): '" + type_name_std(x) + "' and '" + type_name_std(y) + "'");
    Object *const left = x.object(), *const right = y.object();
    Any result;
    if ((left && left->py_divmod(y, false, result)) || (right && right->py_divmod(x, true, result))) return result;
    if (left ? left->py_has_divmod() : right->py_has_divmod())
      throw_type_error("unsupported operand type(s) for divmod(): '" + detail::shown_type(x) + "' and '" + detail::shown_type(y) + "'");
    if (x.is_object() && x.hasattr("__divmod__")) return x.call_method("__divmod__", y);
    return Any(Tuple<Any, Any>(binop(BinOp::FloorDiv, x, y), binop(BinOp::Mod, x, y)));
  }
}
template <class A, class B>
auto lshift(const A& a, const B& b) {
  if constexpr (IntLike<A> && IntLike<B>) return lshift(Int(a), Int(b));
  else return binop(BinOp::LShift, Any(a), Any(b));
}
template <class A, class B>
auto rshift(const A& a, const B& b) {
  if constexpr (IntLike<A> && IntLike<B>) return rshift(Int(a), Int(b));
  else return binop(BinOp::RShift, Any(a), Any(b));
}
template <class A, class B, class C>
Int pow_mod(const A& a, const B& n, const C& m) {
  const auto integer = [&](const auto& x) {
    const Any v(x);
    if (!detail::is_integer(v)) throw_type_error("pow() 3rd argument not allowed unless all arguments are integers");
    return v.as_int();
  };
  return modpow(integer(a), integer(n), integer(m));
}
template <class T>
auto invert(const T& x) {
  if constexpr (IntLike<T>) return ~Int(x);
  else return unary(UnaryOp::Invert, Any(x));
}
template <class T>
auto neg(const T& x) {
  if constexpr (Number<T>) return -detail::num(x);
  else return unary(UnaryOp::Neg, Any(x));
}
template <class T>
auto pos(const T& x) {
  if constexpr (Number<T>) return detail::num(x);
  else return unary(UnaryOp::Pos, Any(x));
}
template <class T>
auto abs_(const T& x) {
  if constexpr (IntLike<T>) return Int(x) < 0 ? -Int(x) : Int(x);
  else if constexpr (std::floating_point<T>) return std::fabs(static_cast<double>(x));
  else if constexpr (requires { x->__abs__(); }) return x->__abs__();
  else {
    const Any v(x);
    if (v.is_float()) return Any(std::fabs(v.as_float()));
    if (v.tag() == Any::Tag::Int) return Any(abs_(Int(v.raw_i64())));
    return unary(UnaryOp::Abs, v);
  }
}

template <class X, class I>
decltype(auto) index(const X& x, const I& i) {
  if constexpr (detail::AnyType<X>) return x.getitem(Any(i));
  else if constexpr (StrLike<X> && IntLike<I>) return Str(x)[Int(i)];
  else if constexpr (StrLike<X>) return Any(Str(x)).getitem(Any(i));
  else if constexpr (requires { x[i]; }) return x[i];
  else if constexpr (detail::AnyType<I> && requires(const Int& n) { x[n]; }) return x[to_index(i)];
  else return Any(x).getitem(Any(i));
}

// ---- cast --------------------------------------------------------------------------------------
namespace detail {
template <class T>
inline constexpr bool is_ref = false;
template <class T>
inline constexpr bool is_ref<Ref<T>> = true;
template <class T>
inline constexpr bool always_false = false;
}  // namespace detail
template <class To, class From>
To cast(From&& x) {
  using F = std::remove_cvref_t<From>;
  if constexpr (std::same_as<To, F>) return std::forward<From>(x);
  else if constexpr (detail::AnyType<To>) return Any(std::forward<From>(x));
  else if constexpr (detail::AnyType<F>) return AnyTraits<To>::unbox(x);
  else if constexpr (requires { CastTraits<To, F>::cast(std::forward<From>(x)); }) return CastTraits<To, F>::cast(std::forward<From>(x));
  else if constexpr (std::same_as<To, Int> && IntLike<F>) return Int(x);
  else if constexpr (std::same_as<To, double> && Number<F>) return detail::num_double(x);
  else if constexpr (detail::is_ref<To> && detail::is_ref<F>) {
    if constexpr (std::convertible_to<F, To>) return To(x);
    else {  // down the class hierarchy, or across it
      if (!x) return To();
      auto* p = dynamic_cast<typename To::element_type*>(x.get());
      if (!p) throw_expected(detail::static_type_name<typename To::element_type>(), Any(x));
      return To(p);
    }
  } else if constexpr (std::convertible_to<From, To>) return std::forward<From>(x);
  else if constexpr (PyValue<F> && !std::same_as<To, bool>) return AnyTraits<To>::unbox(Any(x));  // raises unless it fits
  else static_assert(detail::always_false<To>, "py::cast: no conversion between these types");
}

// x.left after isinstance(x, (A, B)), where A and B each have such a field: either<A, B>(x, [](auto& it) -> auto& { return it.left; }).
template <class C, class... Rest, class X, class F>
auto& either(const X& x, const F& field) {
  if constexpr (sizeof...(Rest) == 0) return field(*cast<Ref<C>>(x).operator->());
  else {
    Object* object;
    if constexpr (detail::AnyType<X>) object = x.object();
    else object = x.get();
    if (C* found = detail::object_cast<C>(object)) return field(*found);
    return either<Rest...>(x, field);
  }
}

// ---- int(), float(), round(), bin() ----------------------------------------------------------------
template <class T>
Int int_(const T& x) {
  if constexpr (IntLike<T>) return Int(x);
  else if constexpr (std::floating_point<T>) return float_to_int(static_cast<double>(x));
  else if constexpr (std::same_as<T, Str>) return x.is_none() ? int_(Any()) : parse_int(x.view(), 10);
  else if constexpr (StrLike<T>) return parse_int(x, 10);
  else if constexpr (detail::AnyType<T>) {
    if (x.is_int() || x.is_bool()) return x.as_int();
    if (x.is_float()) return float_to_int(x.as_float());
    if (x.is_str()) return parse_int(x.as_str().view(), 10);
    if (x.is_object()) return x.object()->py_int();
    throw_type_error("int() argument must be a string, a bytes-like object or a real number, not 'NoneType'");
  } else return int_(Any(x));
}
inline Int int_(const Str& text, const Int& base) {
  if (text.is_none()) throw_type_error("int() can't convert non-string with explicit base");
  return parse_int(text.view(), clamp_i64(base));
}
template <class A>
  requires(!StrLike<A> && !Handle<A>)
Int int_(const A& x, const Any& base) {
  const Any text(x);
  if (text.template is<Bytes>()) return int_(cast<Bytes>(text), to_index(base));
  if (text.template is<ByteArray>()) return int_(cast<ByteArray>(text), to_index(base));
  if (!text.is_str()) throw_type_error("int() can't convert non-string with explicit base");
  return int_(text.as_str(), to_index(base));
}
template <class T>
double float_(const T& x) {
  if constexpr (Number<T>) return detail::num_double(x);
  else if constexpr (std::same_as<T, Str>) return x.is_none() ? float_(Any()) : parse_float(x.view());
  else if constexpr (StrLike<T>) return parse_float(x);
  else if constexpr (detail::AnyType<T>) {
    if (detail::is_number(x)) return detail::number_as_double(x);
    if (x.is_str()) return parse_float(x.as_str().view());
    if (x.is_object()) return x.object()->py_float();
    throw_type_error("float() argument must be a string or a real number, not 'NoneType'");
  } else return float_(Any(x));
}

namespace detail {
template <class... N>
Any round_object(const Any& x, const N&... n) {
  if (!x.is_object() || !x.hasattr("__round__")) throw_type_error("type " + type_name_std(x) + " doesn't define __round__ method");
  return x.call_method("__round__", n...);
}
inline Str with_base_prefix(const Int& v, int base, const char* prefix) {
  std::string s = int_to_base(v, base);
  s.insert(s[0] == '-' ? 1 : 0, prefix);
  return s;
}
template <class T>
Int index_of(const T& x) {
  if constexpr (IntLike<T>) return Int(x);
  else return to_index(Any(x));
}
}  // namespace detail
template <class T>
auto round(const T& x) {
  if constexpr (IntLike<T>) return Int(x);
  else if constexpr (std::floating_point<T>) return round_float(static_cast<double>(x));
  else if constexpr (requires { x->__round__(); }) return x->__round__();
  else {
    const Any v(x);
    if (detail::is_integer(v)) return Any(v.as_int());
    if (v.is_float()) return Any(round_float(v.as_float()));
    return detail::round_object(v);
  }
}
template <class T, class N>
auto round(const T& x, const N& n) {
  if constexpr (detail::NoneLike<N>) return round(x);
  else if constexpr (IntLike<T> && IntLike<N>) return round_int(Int(x), Int(n));
  else if constexpr (std::floating_point<T> && IntLike<N>) return round_float(static_cast<double>(x), clamp_i64(Int(n)));
  else if constexpr (requires { x->__round__(n); }) return x->__round__(n);
  else {
    const Any v(x), k(n);
    if (k.is_none()) return Any(round(v));
    if (detail::is_integer(v)) return Any(round_int(v.as_int(), to_index(k)));
    if (v.is_float()) return Any(round_float(v.as_float(), clamp_i64(to_index(k))));
    return detail::round_object(v, k);
  }
}
template <class T>
Str bin(const T& x) { return detail::with_base_prefix(detail::index_of(x), 2, "0b"); }
template <class T>
Str oct(const T& x) { return detail::with_base_prefix(detail::index_of(x), 8, "0o"); }
template <class T>
Str hex(const T& x) { return detail::with_base_prefix(detail::index_of(x), 16, "0x"); }

// pytocpp/abcs.py has the same table.
inline bool builtin_is_a(std::string_view type, std::string_view abc) {
  const auto among = [abc](std::initializer_list<std::string_view> names) { return std::ranges::find(names, abc) != names.end(); };
  const auto is = [type](std::initializer_list<std::string_view> names) { return std::ranges::find(names, type) != names.end(); };
  const bool mapping = is({"dict", "defaultdict", "OrderedDict", "Counter"}), changing = is({"list", "bytearray", "deque"});
  const bool sequence = changing || is({"str", "tuple", "range", "bytes"}), set = is({"set", "frozenset"});
  const bool view = is({"dict_keys", "dict_items", "dict_values"});
  if (abc == "Hashable") return !(mapping || changing || type == "ChainMap" || type == "set" || type == "dict_keys" ||
                                  type == "dict_items" || type == "SimpleNamespace" || type == "Namespace" || type == "slice");
  if (among({"Iterable", "Sized", "Container", "Collection"}))
    return mapping || sequence || set || view || type == "ChainMap" || type == "memoryview";
  if (abc == "Reversible") return mapping || sequence || view;
  if (abc == "Sequence") return sequence || type == "memoryview";
  if (abc == "MutableSequence") return changing;
  if (among({"Mapping", "MutableMapping"})) return mapping || type == "ChainMap";
  if (abc == "Set") return set || type == "dict_keys" || type == "dict_items";
  return abc == "MutableSet" && type == "set";
}
inline bool is_a(const Any& x, std::string_view abc) {
  if (x.is_str()) return builtin_is_a("str", abc);
  return x.object() ? x.object()->py_is_a(abc) : abc == "Hashable";
}
inline Any Object::py_contents() {
  throw_error<SystemError>("the items of a '" + py_type_name().to_std() + "' are needed as dynamic values here (please report it)");
}

inline bool Object::py_is_a(std::string_view abc) {
  const std::string type = py_type_name().to_std();
  return builtin_is_a(type, abc) || (abc == "Iterable" && py_hasattr("__iter__")) || (abc == "Iterator" && py_hasattr("__next__"));
}

template <class T>
bool callable(const T& x) {
  if constexpr (PyValue<T> || Number<T> || StrLike<T>) {
    const Any v(x);
    return dynamic_cast<FuncBase*>(v.object()) != nullptr || (v.is_object() && v.hasattr("__call__"));
  } else return true;  // a C++ lambda
}

}  // namespace py
