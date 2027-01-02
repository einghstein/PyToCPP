// Any: boxing traits, operators and the dynamic protocol.
#pragma once

#include <cxxabi.h>
#include <typeinfo>

#include "exceptions_impl.hpp"
#include "type_attributes.hpp"

namespace py {

// ---- Boxing ------------------------------------------------------------------
#ifndef PYRT_BIGINT  // the unlimited versions are in bigint_impl.hpp
inline Any::Any(const Int& v) noexcept : tag_(Tag::Int) {
  u_.i = v.to_i64();
}
inline Int Any::as_int() const { return u_.i; }
#endif

namespace detail {
// "Dog" for a class known only to C++: user classes have no static name.
template <class T>
std::string cpp_class_name() {
  int status = 0;
  char* full = abi::__cxa_demangle(typeid(T).name(), nullptr, nullptr, &status);
  std::string name = status == 0 ? full : typeid(T).name();
  std::free(full);
  name = name.substr(0, name.find('<'));
  const std::size_t colon = name.rfind(':');
  return colon == std::string::npos ? name : name.substr(colon + 1);
}
template <class T>
std::string static_type_name() {
  if constexpr (requires { T::py_name; }) return T::py_name;
  else return cpp_class_name<T>();
}
template <class X>
X* object_cast(Object* o) noexcept {
  if constexpr (std::is_final_v<X>) return o && typeid(*o) == typeid(X) ? static_cast<X*>(o) : nullptr;
  else return dynamic_cast<X*>(o);
}
}  // namespace detail

// Handle classes.
template <class T>
struct AnyTraits {
  using X = std::remove_const_t<std::remove_pointer_t<decltype(std::declval<const T&>().get())>>;
  static Any box(const T& h) { return Any(static_cast<Object*>(h.get())); }
  static bool is(const Any& a) { return detail::object_cast<X>(a.object()) != nullptr; }
  static T unbox(const Any& a) {
    if (a.is_none()) return T();
    X* p = detail::object_cast<X>(a.object());
    if (!p) throw_expected(detail::static_type_name<T>(), a);
    if constexpr (std::constructible_from<T, X*>) return T(p);
    else return T(Ref<X>(p));
  }
};
template <class C>
struct AnyTraits<Ref<C>> {
  static Any box(const Ref<C>& r) { return Any(r); }
  static bool is(const Any& a) { return detail::object_cast<C>(a.object()) != nullptr; }
  static Ref<C> unbox(const Any& a) {
    if (a.is_none()) return {};
    C* p = detail::object_cast<C>(a.object());
    if (!p) throw_expected(detail::static_type_name<C>(), a);
    return Ref<C>(p);
  }
};
template <>
struct AnyTraits<Any> {
  static Any box(const Any& a) { return a; }
  static bool is(const Any&) { return true; }
  static Any unbox(const Any& a) { return a; }
};
template <>
struct AnyTraits<NoneType> {
  static Any box(NoneType) { return {}; }
  static bool is(const Any& a) { return a.is_none(); }
  static NoneType unbox(const Any& a) {
    if (!a.is_none()) throw_expected("None", a);
    return None;
  }
};
template <>
struct AnyTraits<bool> {
  static Any box(bool v) { return v; }
  static bool is(const Any& a) { return a.is_bool(); }
  static bool unbox(const Any& a) {
    if (!a.is_bool()) throw_expected("bool", a);
    return a.as_bool();
  }
};
template <>
struct AnyTraits<Int> {
  static Any box(const Int& v) { return v; }
  static bool is(const Any& a) { return a.is_int() || a.is_bool(); }
  static Int unbox(const Any& a) {
    if (!is(a)) throw_expected("int", a);
    return a.as_int();
  }
};
template <>
struct AnyTraits<double> {
  static Any box(double v) { return v; }
  static bool is(const Any& a) { return a.is_float(); }
  static double unbox(const Any& a) {  // an int is accepted where a float is needed
    if (a.is_float()) return a.as_float();
    if (!a.is_int() && !a.is_bool()) throw_expected("float", a);
    return to_double(a.as_int());
  }
};
template <>
struct AnyTraits<Str> {
  static Any box(const Str& s) { return s; }
  static bool is(const Any& a) { return a.is_str(); }
  static Str unbox(const Any& a) {
    if (a.is_none()) return {};
    if (!a.is_str()) throw_expected("str", a);
    return a.as_str();
  }
};

// ---- Names and errors ----------------------------------------------------------------
inline Str Object::py_error_name() { return py_type_name(); }
inline std::string type_name_std(const Any& x) {
  switch (x.tag()) {
    case Any::Tag::None: return "NoneType";
    case Any::Tag::Bool: return "bool";
    case Any::Tag::Int:
    case Any::Tag::BigInt: return "int";
    case Any::Tag::Float: return "float";
    case Any::Tag::Str: return "str";
    case Any::Tag::Object: break;
  }
  return x.object()->py_error_name().to_std();
}
inline Str type_name(const Any& x) { return x.object() ? x.object()->py_type_name() : Str(type_name_std(x)); }
[[noreturn]] PYRT_COLD inline void throw_expected(std::string_view expected, const Any& got) {
  throw_type_error("expected " + std::string(expected) + ", got " + type_name_std(got));
}
namespace detail {
[[noreturn]] PYRT_COLD inline void no_support(const Any& x, std::string_view what) {
  throw_type_error("'" + type_name_std(x) + "' object " + std::string(what));
}
}  // namespace detail

template <std::same_as<Any> A>
OptInt::OptInt(const A& v) {
  if (v.is_none()) return;
  set_ = true;
  if (v.is_int() || v.is_bool()) v_ = v.as_int();
  else if (Object* const object = v.object(); !object || !object->py_index(v_))
    throw_type_error("slice indices must be integers or None or have an __index__ method");
}
inline Int to_index(const Any& x) {
  if (x.is_int() || x.is_bool()) [[likely]] return x.as_int();
  Int index;
  if (Object* const object = x.object(); object && object->py_index(index)) return index;
  detail::no_support(x, "cannot be interpreted as an integer");
}

// ---- Operators -------------------------------------------------------------------------
inline const char* binop_symbol(BinOp op) {
  static constexpr const char* kSymbols[] = {"+", "-", "*", "/", "//", "%", "** or pow()", "@", "&", "|", "^", "<<", ">>"};
  return kSymbols[static_cast<int>(op)];
}

namespace detail {

inline std::string type_of(Object& o);  // "datetime.date", "Point"
inline std::string shown_type(const Any& v) { return v.object() ? type_of(*v.object()) : type_name_std(v); }

[[noreturn]] PYRT_COLD inline void unsupported(BinOp op, const Any& a, const Any& b, bool in_place) {
  const std::string x = shown_type(a), y = shown_type(b);
  const auto byte_string = [](const std::string& name) { return name == "bytes" || name == "bytearray"; };
  const auto sequence = [&](const Any& v, const std::string& name) {
    return v.is_str() || name == "list" || name == "tuple" || byte_string(name);
  };
  if (op == BinOp::Add && byte_string(x)) throw_type_error("can't concat " + y + " to " + x);
  if (op == BinOp::Add && sequence(a, x))
    throw_type_error("can only concatenate " + x + " (not \"" + y + "\") to " + x);
  if (op == BinOp::Mul && sequence(a, x)) throw_type_error("can't multiply sequence by non-int of type '" + y + "'");
  if (op == BinOp::Mul && sequence(b, y)) throw_type_error("can't multiply sequence by non-int of type '" + x + "'");
  std::string symbol = binop_symbol(op);
  if (in_place) symbol = op == BinOp::Pow ? "**=" : symbol + "=";
  throw_type_error("unsupported operand type(s) for " + symbol + ": '" + x + "' and '" + y + "'");
}

inline bool is_number(const Any& a) { return a.tag() >= Any::Tag::Bool && a.tag() <= Any::Tag::BigInt; }
inline bool is_integer(const Any& a) { return is_number(a) && !a.is_float(); }
inline double number_as_double(const Any& a) { return a.is_float() ? a.as_float() : to_double(a.as_int()); }

inline Any int_power(const Int& a, const Int& n) {
  if (n < 0) return float_pow(to_double(a), to_double(n));
  return ipow(a, n);
}

// Numbers of any kind; false when the operator does not apply to them.
inline bool number_binop(BinOp op, const Any& a, const Any& b, Any& r) {
  if (is_integer(a) && is_integer(b)) {
    const Int x = a.as_int(), y = b.as_int();
    const bool both_bool = a.is_bool() && b.is_bool();  // & | ^ keep bool
    switch (op) {
      case BinOp::Add: r = x + y; return true;
      case BinOp::Sub: r = x - y; return true;
      case BinOp::Mul: r = x * y; return true;
      case BinOp::TrueDiv: r = truediv(x, y); return true;
      case BinOp::FloorDiv: r = floordiv(x, y); return true;
      case BinOp::Mod: r = mod(x, y); return true;
      case BinOp::Pow: r = int_power(x, y); return true;
      case BinOp::MatMul: return false;
      case BinOp::And: r = both_bool ? Any(x != 0 && y != 0) : Any(x & y); return true;
      case BinOp::Or: r = both_bool ? Any(x != 0 || y != 0) : Any(x | y); return true;
      case BinOp::Xor: r = both_bool ? Any(x != y) : Any(x ^ y); return true;
      case BinOp::LShift: r = lshift(x, y); return true;
      case BinOp::RShift: r = rshift(x, y); return true;
    }
    return false;
  }
  const double x = number_as_double(a), y = number_as_double(b);
  switch (op) {
    case BinOp::Add: r = x + y; return true;
    case BinOp::Sub: r = x - y; return true;
    case BinOp::Mul: r = x * y; return true;
    case BinOp::TrueDiv: r = truediv(x, y); return true;
    case BinOp::FloorDiv: r = floordiv(x, y); return true;
    case BinOp::Mod: r = mod(x, y); return true;
    case BinOp::Pow: r = float_pow(x, y); return true;
    default: return false;
  }
}

inline Any binop_slow(BinOp op, const Any& a, const Any& b, bool in_place) {
  Any r;
  if (is_number(a) && is_number(b)) {
    if (number_binop(op, a, b, r)) return r;
    unsupported(op, a, b, in_place);
  }
  if (a.is_str()) {
    if (op == BinOp::Add && b.is_str()) return a.as_str() + b.as_str();
    if (op == BinOp::Mul && is_integer(b)) return a.as_str() * b.as_int();
    if (op == BinOp::Mod) return a.as_str() % b;
  } else if (b.is_str() && op == BinOp::Mul && is_integer(a)) {
    return b.as_str() * a.as_int();
  }
  if (Object* o = a.object(); o && o->py_binop(op, b, false, r)) return r;
  if (Object* o = b.object(); o && o->py_binop(op, a, true, r)) return r;
  const auto named_tuple = [](const Any& x) { return x.object() && x.object()->py_is_tuple(); };
  if ((op == BinOp::Add && (named_tuple(a) || named_tuple(b)) && a.is<VTuple<Any>>() && b.is<VTuple<Any>>()) ||
      (op == BinOp::Mul && ((named_tuple(a) && is_integer(b)) || (named_tuple(b) && is_integer(a))))) {
    const auto plain = [&](const Any& x) { return named_tuple(x) ? Any(tuple_items(x)) : x; };
    return binop_slow(op, plain(a), plain(b), in_place);
  }
  unsupported(op, a, b, in_place);
}

}  // namespace detail

[[noreturn]] PYRT_COLD inline void refuse(BinOp op, const Any& a, const Any& b, bool in_place) { detail::unsupported(op, a, b, in_place); }
PYRT_COLD inline Any binop_out_of_line(BinOp op, const Any& a, const Any& b) { return detail::binop_slow(op, a, b, false); }
inline Any binop(BinOp op, const Any& a, const Any& b) { return detail::binop_slow(op, a, b, false); }
inline void inplace_binop(BinOp op, Any& a, const Any& b) {
  if (Object* o = a.object()) {
    Any r;
    if (o->py_ibinop(op, b, r)) {
      a = std::move(r);
      return;
    }
  }
  if (op == BinOp::Add && a.is_str() && b.is_str()) {  // lets the string grow in place
    Str s = a.as_str();
    a = Any();
    s += b.as_str();
    a = s;
    return;
  }
  a = detail::binop_slow(op, a, b, true);
}
template <class T>
void inplace_object(BinOp op, T& a, const Any& b) {  // of a class whose operators change the object
  Any x(a);
  inplace_binop(op, x, b);
  a = cast<T>(x);
}
inline Any unary(UnaryOp op, const Any& a) {
  if (detail::is_integer(a)) {
    const Int x = a.as_int();
    switch (op) {
      case UnaryOp::Neg: return -x;
      case UnaryOp::Pos: return x;
      case UnaryOp::Invert: return ~x;
      case UnaryOp::Abs: return x < 0 ? -x : x;
    }
  }
  if (a.is_float() && op != UnaryOp::Invert) {
    const double x = a.as_float();
    return op == UnaryOp::Neg ? -x : op == UnaryOp::Pos ? x : std::fabs(x);
  }
  Any r;
  if (Object* o = a.object(); o && o->py_unary(op, r)) return r;
  static constexpr const char* kNames[] = {"unary -", "unary +", "unary ~", "abs()"};
  throw_type_error(std::string("bad operand type for ") + kNames[static_cast<int>(op)] + ": '" + (a.object() ? detail::type_of(*a.object()) : type_name_std(a)) + "'");
}

namespace detail {
// The common case of an int and a float together: both as doubles.
inline bool as_doubles(const Any& a, const Any& b, double& x, double& y) {
  const auto read = [](const Any& v, double& to) {
    if (v.tag() == Any::Tag::Float) return to = v.as_float(), true;
    return v.tag() == Any::Tag::Int && (to = static_cast<double>(v.raw_i64()), true);
  };
  return read(a, x) && read(b, y);
}
}  // namespace detail

#define PYRT_ANY_ARITH(op, name)                                                            \
  inline Any operator op(const Any& a, const Any& b) {                                      \
    if (a.tag_ == Any::Tag::Int && b.tag_ == Any::Tag::Int) return Int(a.u_.i) op Int(b.u_.i); \
    if (double x, y; detail::as_doubles(a, b, x, y)) return x op y;                         \
    return binop_out_of_line(BinOp::name, a, b);                                            \
  }                                                                                         \
  inline Any& Any::operator op##=(const Any & b) {                                          \
    if (tag_ == Tag::Int && b.tag_ == Tag::Int) return *this = Int(u_.i) op Int(b.u_.i);    \
    if (double x, y; detail::as_doubles(*this, b, x, y)) {                                  \
      tag_ = Tag::Float;                                                                    \
      u_.d = x op y;                                                                        \
      return *this;                                                                         \
    }                                                                                       \
    inplace_binop(BinOp::name, *this, b);                                                   \
    return *this;                                                                           \
  }
PYRT_ANY_ARITH(+, Add)
PYRT_ANY_ARITH(-, Sub)
PYRT_ANY_ARITH(*, Mul)
#undef PYRT_ANY_ARITH
#define PYRT_ANY_OP(op, name)                                                          \
  inline Any operator op(const Any& a, const Any& b) { return binop(BinOp::name, a, b); } \
  inline Any& Any::operator op##=(const Any & b) {                                     \
    inplace_binop(BinOp::name, *this, b);                                              \
    return *this;                                                                      \
  }
PYRT_ANY_OP(%, Mod)
PYRT_ANY_OP(&, And)
PYRT_ANY_OP(|, Or)
PYRT_ANY_OP(^, Xor)
#undef PYRT_ANY_OP
inline Any operator-(const Any& a) { return unary(UnaryOp::Neg, a); }
inline Any operator+(const Any& a) { return unary(UnaryOp::Pos, a); }
inline Any operator~(const Any& a) { return unary(UnaryOp::Invert, a); }

// ---- Comparison ----------------------------------------------------------------------------
namespace detail {

inline bool any_eq(const Any& a, const Any& b) {
  using Tag = Any::Tag;
  if (a.tag() == Tag::Int && b.tag() == Tag::Int) return a.raw_i64() == b.raw_i64();
  if (a.is_str() && b.is_str()) return str_equal(a.as_str(), b.as_str());
  if (is_number(a) && is_number(b)) {
    if (a.is_float()) return b.is_float() ? a.as_float() == b.as_float() : b.as_int() == a.as_float();
    return b.is_float() ? a.as_int() == b.as_float() : a.as_int() == b.as_int();
  }
  Object *x = a.object(), *y = b.object();
  if (x == y && x) return x->py_eq(b);
  if (x && x->py_eq(b)) return true;
  if (y && (!x || typeid(*x) != typeid(*y))) return y->py_eq(a);  // the reflected __eq__
  return a.is_none() && b.is_none();
}

enum class Order { Lt, Le, Gt, Ge };
template <class A, class B>
bool ordered(Order op, const A& a, const B& b) {
  switch (op) {
    case Order::Lt: return a < b;
    case Order::Le: return a <= b;
    case Order::Gt: return a > b;
    case Order::Ge: break;
  }
  return a >= b;
}
inline bool any_order(Order op, const Any& a, const Any& b) {
  if (is_number(a) && is_number(b)) {
    if (a.is_float()) return b.is_float() ? ordered(op, a.as_float(), b.as_float()) : ordered(op, a.as_float(), b.as_int());
    return b.is_float() ? ordered(op, a.as_int(), b.as_float()) : ordered(op, a.as_int(), b.as_int());
  }
  if (a.is_str() && b.is_str()) return ordered(op, str_compare(a.as_str(), b.as_str()), 0);
  const auto method = [op](Object* o, const Any& other, bool mirrored) {
    const Order m = !mirrored ? op : op == Order::Lt ? Order::Gt : op == Order::Le ? Order::Ge : op == Order::Gt ? Order::Lt : Order::Le;
    switch (m) {
      case Order::Lt: return o->py_lt(other);
      case Order::Le: return o->py_le(other);
      case Order::Gt: return o->py_gt(other);
      case Order::Ge: break;
    }
    return o->py_ge(other);
  };
  if (Object* o = a.object()) return method(o, b, false);
  static constexpr const char* kSymbols[] = {"<", "<=", ">", ">="};
  const std::string message = std::string("'") + kSymbols[static_cast<int>(op)] + "' not supported between instances of '" +
                              type_name_std(a) + "' and '" + type_name_std(b) + "'";
  if (Object* o = b.object()) {
    try {
      return method(o, a, true);
    } catch (const Raised& e) {  // say it in the order the program wrote it
      if (!e.is<TypeError>() || str(e.exc()->args[0]).view().find("not supported between") == std::string_view::npos) throw;
    }
  }
  throw_type_error(message);
}

}  // namespace detail

// ---- The dynamic protocol -------------------------------------------------------------------
template <class... A>
Any Any::call(A&&... args) const {
  return call_args(Args::of(std::forward<A>(args)...));
}
template <class... A>
Any Any::call_method(std::string_view name, A&&... args) const {
  return call_method_args(name, Args::of(std::forward<A>(args)...));
}
inline Any Any::call_args(const Args& args) const {
  if (Object* o = object()) {
    const Any alive(*this);                      // the call may replace the variable this is in
    return o->py_call(args);
  }
  detail::no_support(*this, "is not callable");
}

namespace detail {

inline Any number_method(const Any& x, std::string_view name, const Args& args) {
  const auto none = [&] { BoundArgs(name, args, {}, 0); };
  if (x.is_float()) {
    const double d = x.as_float();
    if (name == "is_integer") return none(), float_is_integer(d);
    if (name == "hex") return none(), float_hex(d);
    if (name == "conjugate") return none(), d;
    if (name == "as_integer_ratio") return none(), float_as_integer_ratio(d);
  } else {
    const Int v = x.as_int();
    if (name == "bit_length") return none(), int_bit_length(v);
    if (name == "bit_count") return none(), int_bit_count(v);
    if (name == "conjugate") return none(), v;
    if (name == "is_integer") return none(), true;
    if (name == "as_integer_ratio") return none(), int_as_integer_ratio(v);
    if (name == "to_bytes") {
      const BoundArgs a(name, args, {"length", "byteorder", "signed"}, 0);
      return int_to_bytes(v, a.has(0) ? to_index(a[0]) : Int(1), a.get<Str>(1, "big"), truthy(a[2]));
    }
  }
  throw_attribute_error(type_name_std(x), name);
}
inline bool among(std::string_view names, std::string_view name) {
  for (std::size_t at = names.find(name); at != names.npos; at = names.find(name, at + 1))
    if (at > 0 && names[at - 1] == ' ' && at + name.size() < names.size() && names[at + name.size()] == ' ') return true;
  return false;
}
inline const TypeAttributes* attributes_of(std::string_view type) {
  const auto found = std::ranges::lower_bound(kTypeAttributes, type, {}, &TypeAttributes::type);
  return found != std::end(kTypeAttributes) && found->type == type ? found : nullptr;
}
// Has a class of the runtime library this attribute?
inline bool type_has(std::string_view type, std::string_view name) {
  if (among(kObjectAttributes, name)) return true;
  const TypeAttributes* known = attributes_of(type);
  return known && (among(known->methods, name) || among(known->others, name));
}

// `s.upper` without a call, for a value in an Any.
class BoundMethod final : public FuncBase {
 public:
  BoundMethod(Any self, std::string_view name) : self_(std::move(self)), name_(name) { this->self = self_.object(); }
  std::string_view bound_name() const override { return name_; }
  Str py_type_name() override { return "builtin_function_or_method"; }
  Str py_repr() override { return "<built-in method " + name_ + " of " + type_name_std(self_) + " object>"; }
  Any py_call(const Args& args) override { return self_.call_method_args(name_, args); }
  Any py_getattr(std::string_view name) override { return name == "__name__" ? Any(name_) : FuncBase::py_getattr(name); }

 private:
  Any self_;
  std::string name_;
};
// x.name for a class of the runtime library, when py_getattr() of that class does not know the name.
[[gnu::cold]] inline Any type_attribute(const Any& x, std::string_view type, std::string_view name) {
  const TypeAttributes* known = attributes_of(type);
  if (known && among(known->methods, name)) return Any(new BoundMethod(x, name));
  if (type_has(type, name))
    throw_error<NotImplementedError>("reading '" + std::string(name) + "' of a '" + std::string(type) + "' object by name is not supported");
  throw_attribute_error(type_name_std(x), name);
}
[[noreturn, gnu::cold]] inline void no_method(std::string_view type, std::string_view name) {
  if (type_has(type, name))
    throw_error<NotImplementedError>("calling '" + std::string(name) + "' of a '" + std::string(type) + "' object by name is not supported");
  throw_attribute_error(type, name);
}

}  // namespace detail

inline Any Any::call_method_args(std::string_view name, const Args& args) const {
  if (Object* o = object()) {
    const Any alive(*this);
    return o->py_call_method(name, args);
  }
  if (is_str()) return as_str().call_method(name, args);
  if (is_none()) throw_attribute_error("NoneType", name);
  return detail::number_method(*this, name, args);
}
inline Any Any::getattr(std::string_view name) const {
  if (Object* o = object()) return o->py_getattr(name);
  if (!is_str() && !is_none()) {
    if (name == "real") return is_float() ? *this : Any(as_int());
    if (name == "imag") return is_float() ? Any(0.0) : Any(0);
    if (!is_float() && name == "numerator") return as_int();
    if (!is_float() && name == "denominator") return 1;
  }
  const std::string type = type_name_std(*this);
  return detail::type_attribute(*this, type, name);
}
inline bool Any::hasattr(std::string_view name) const {
  if (Object* o = object()) return o->py_hasattr(name);
  return detail::type_has(type_name_std(*this), name);
}
inline void Any::setattr(std::string_view name, const Any& value) const {
  if (Object* o = object()) return o->py_setattr(name, value);
  throw_attribute_error(type_name_std(*this), name);
}
inline Any Any::getitem(const Any& key) const {
  if (Object* o = object()) return o->py_getitem(key);
  if (!is_str()) detail::no_support(*this, "is not subscriptable");
  if (key.is_int() || key.is_bool()) return as_str()[key.as_int()];
  if (auto* s = detail::object_cast<Slice>(key.object())) return as_str().slice(s->start, s->stop, s->step);
  if (Int index; key.object() && key.object()->py_index(index)) return as_str()[index];
  throw_type_error("string indices must be integers, not '" + type_name_std(key) + "'");
}
inline void Any::setitem(const Any& key, const Any& value) const {
  if (Object* o = object()) return o->py_setitem(key, value);
  detail::no_support(*this, "does not support item assignment");
}
inline void Any::delitem(const Any& key) const {
  if (Object* o = object()) return o->py_delitem(key);
  detail::no_support(*this, "doesn't support item deletion");
}
inline Any Any::slice(const Any& start, const Any& stop, const Any& step) const {
  if (is_str()) return as_str().slice(start, stop, step);
  return getitem(make<Slice>(start, stop, step));
}
inline void Any::set_slice(const Any& start, const Any& stop, const Any& step, const Any& items) const {
  setitem(make<Slice>(start, stop, step), items);
}
inline void Any::del_slice(const Any& start, const Any& stop, const Any& step) const {
  delitem(make<Slice>(start, stop, step));
}
inline bool Any::contains(const Any& item) const {
  if (Object* o = object()) return o->py_contains(item);
  if (!is_str()) throw_type_error("argument of type '" + type_name_std(*this) + "' is not iterable");
  if (item.is_object())
    if (const Any plain = detail::enum_plain(item); plain.is_str()) return contains(plain);  // a StrEnum member
  if (!item.is_str()) throw_type_error("'in <string>' requires string as left operand, not " + type_name_std(item));
  return as_str().contains(item.as_str());
}
inline Any Any::enter() const {
  if (Object* o = object()) return o->py_enter();
  detail::no_support(*this, "does not support the context manager protocol");
}
inline bool Any::exit(const Any& type, const Any& value, const Any& tb) const {
  if (Object* o = object()) return o->py_exit(type, value, tb);
  detail::no_support(*this, "does not support the context manager protocol");
}

// ---- Arguments of dynamic calls ----------------------------------------------------------------
inline void BoundArgs::put(std::size_t i, const Any& value) {
  if (i < kFew) few_[i] = value, few_set_[i] = true;
  else many_[i - kFew] = {value, true};
}
inline BoundArgs::BoundArgs(std::string_view function, const Args& args, std::initializer_list<const char*> names,
                            std::size_t required) {
  if (names.size() > kFew) many_.resize(names.size() - kFew);
  const std::size_t given = args.pos.size() + args.kw.size();
  if (args.pos.size() > names.size() || given > names.size()) {
    if (names.size() == 0) throw_type_error(std::string(function) + "() takes no arguments (" + std::to_string(given) + " given)");
    throw_type_error(std::string(function) + "() takes at most " + std::to_string(names.size()) + " argument" +
                     (names.size() == 1 ? "" : "s") + " (" + std::to_string(given) + " given)");
  }
  for (std::size_t i = 0; i < args.pos.size(); ++i) {
    put(i, args.pos[i]);
  }
  for (const auto& [key, value] : args.kw) {
    std::size_t i = 0;
    while (i < names.size() && key.view() != names.begin()[i]) ++i;
    if (i == names.size()) throw_type_error(std::string(function) + "() got an unexpected keyword argument '" + key.to_std() + "'");
    if (has(i)) throw_type_error("argument for " + std::string(function) + "() given by name ('" + key.to_std() + "') and position (" + std::to_string(i + 1) + ")");
    put(i, value);
  }
  for (std::size_t i = 0; i < required; ++i)
    if (!has(i)) {
      if (names.size() == 1) throw_type_error(std::string(function) + "() takes exactly one argument (0 given)");
      throw_type_error(std::string(function) + " expected at least " + std::to_string(required) + " argument" + (required == 1 ? "" : "s") +
                       ", got " + std::to_string(args.pos.size()));
    }
}
template <class T>
T BoundArgs::get(std::size_t i) const {
  return cast<T>((*this)[i]);
}
template <class T>
T BoundArgs::get(std::size_t i, T fallback) const {
  return has(i) ? cast<T>((*this)[i]) : fallback;
}

// ---- slice(a, b, c) ---------------------------------------------------------------------------------
inline Str Slice::py_type_name() { return "slice"; }
inline Str Slice::py_repr() {
  std::string s = "slice(";
  append_repr(s, start);
  append_repr(s += ", ", stop);
  append_repr(s += ", ", step);
  return s += ")";
}
inline bool Slice::py_eq(const Any& other) {
  auto* s = dynamic_cast<Slice*>(other.object());
  return s && eq(start, s->start) && eq(stop, s->stop) && eq(step, s->step);
}
inline Any Slice::py_getattr(std::string_view name) {
  if (name == "start") return start;
  if (name == "stop") return stop;
  if (name == "step") return step;
  return Object::py_getattr(name);
}
inline SliceRange Slice::resolve(std::int64_t length) const { return resolve_slice(start, stop, step, length); }
inline Tuple<Int, Int, Int> Slice::indices(const Int& length) const {
  if (length < 0) throw_value_error("length should not be negative");
  const SliceRange r = resolve(length.to_i64());
  return Tuple<Int, Int, Int>(Int(r.start), Int(r.stop), Int(r.step));
}

// ---- str methods by name ------------------------------------------------------------------------------
inline Any Str::call_method(std::string_view name, const Args& args) const {
  const auto bind = [&](std::initializer_list<const char*> names, std::size_t required) {
    return BoundArgs(name, args, names, required);
  };
  const auto none = [&] { bind({}, 0); };
  using S = const Str;
  static constexpr std::pair<std::string_view, Str (Str::*)() const> kPlain[] = {
      {"upper", &S::upper}, {"lower", &S::lower}, {"title", &S::title}, {"capitalize", &S::capitalize},
      {"swapcase", &S::swapcase}, {"casefold", &S::casefold}};
  for (const auto& [n, f] : kPlain)
    if (n == name) return none(), (this->*f)();
  static constexpr std::pair<std::string_view, bool (Str::*)() const> kTests[] = {
      {"isdigit", &S::isdigit}, {"isalpha", &S::isalpha}, {"isalnum", &S::isalnum}, {"isspace", &S::isspace},
      {"isupper", &S::isupper}, {"islower", &S::islower}, {"istitle", &S::istitle}, {"isascii", &S::isascii},
      {"isdecimal", &S::isdecimal}, {"isnumeric", &S::isnumeric}, {"isidentifier", &S::isidentifier},
      {"isprintable", &S::isprintable}};
  for (const auto& [n, f] : kTests)
    if (n == name) return none(), (this->*f)();
  static constexpr std::pair<std::string_view, Str (Str::*)(const Str&) const> kStrips[] = {
      {"strip", &S::strip}, {"lstrip", &S::lstrip}, {"rstrip", &S::rstrip}};
  for (const auto& [n, f] : kStrips)
    if (n == name) return (this->*f)(bind({"chars"}, 0).get<Str>(0, None));
  static constexpr std::pair<std::string_view, Int (Str::*)(const Str&, const OptInt&, const OptInt&) const> kFinds[] = {
      {"find", &S::find}, {"rfind", &S::rfind}, {"index", &S::index}, {"rindex", &S::rindex}, {"count", &S::count}};
  for (const auto& [n, f] : kFinds)
    if (n == name) {
      const auto a = bind({"sub", "start", "end"}, 1);
      return (this->*f)(a.get<Str>(0), a[1], a[2]);
    }
  static constexpr std::pair<std::string_view, Str (Str::*)(const Int&, const Str&) const> kPads[] = {
      {"center", &S::center}, {"ljust", &S::ljust}, {"rjust", &S::rjust}};
  for (const auto& [n, f] : kPads)
    if (n == name) {
      const auto a = bind({"width", "fillchar"}, 1);
      return (this->*f)(to_index(a[0]), a.get<Str>(1, " "));
    }
  if (name == "split" || name == "rsplit") {
    const auto a = bind({"sep", "maxsplit"}, 0);
    const Str sep = a.get<Str>(0, None);
    const Int n = a.get<Int>(1, -1);
    return cast<List<Any>>(name == "split" ? split(sep, n) : rsplit(sep, n));
  }
  if (name == "join") return join(bind({"iterable"}, 1)[0]);
  if (name == "format") return format_args(args);
  if (name == "replace") {
    const auto a = bind({"old", "new", "count"}, 2);
    return replace(a.get<Str>(0), a.get<Str>(1), a.get<Int>(2, -1));
  }
  if (name == "startswith" || name == "endswith") {
    const auto a = bind({"prefix", "start", "end"}, 1);
    return name == "startswith" ? startswith(a[0], a[1], a[2]) : endswith(a[0], a[1], a[2]);
  }
  if (name == "splitlines") return cast<List<Any>>(splitlines(truthy(bind({"keepends"}, 0)[0])));
  if (name == "partition") return partition(bind({"sep"}, 1).get<Str>(0));
  if (name == "rpartition") return rpartition(bind({"sep"}, 1).get<Str>(0));
  if (name == "removeprefix") return removeprefix(bind({"prefix"}, 1).get<Str>(0));
  if (name == "removesuffix") return removesuffix(bind({"suffix"}, 1).get<Str>(0));
  if (name == "zfill") return zfill(to_index(bind({"width"}, 1)[0]));
  if (name == "expandtabs") return expandtabs(bind({"tabsize"}, 0).get<Int>(0, 8));
  if (name == "translate") return translate(bind({"table"}, 1)[0]);
  if (name == "encode") {
    const auto a = bind({"encoding", "errors"}, 0);
    return encode(a.get<Str>(0, "utf-8"), a.get<Str>(1, "strict"));
  }
  if (name == "__str__") return none(), *this;
  if (name == "__repr__") return none(), quoted();
  if (name == "__len__") return none(), Int(size());
  throw_attribute_error("str", name);
}

}  // namespace py
