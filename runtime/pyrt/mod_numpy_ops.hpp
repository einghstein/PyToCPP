// numpy, part 2: elementwise operations with numpy 2's rules for types, and reductions.
#pragma once

#include "mod_numpy_core.hpp"

namespace py::numpy {

enum class Op : std::uint8_t {
  Add, Sub, Mul, Div, FloorDiv, Mod, Pow, Max, Min, FMax, FMin, Atan2, Hypot, CopySign, FMod,
  And, Or, Xor, LShift, RShift, LogicalAnd, LogicalOr, LogicalXor, Eq, Ne, Lt, Le, Gt, Ge
};
inline constexpr const char* kOpNames[] = {
    "add", "subtract", "multiply", "divide", "floor_divide", "remainder", "power", "maximum", "minimum", "fmax", "fmin", "arctan2",
    "hypot", "copysign", "fmod", "bitwise_and", "bitwise_or", "bitwise_xor", "left_shift", "right_shift", "logical_and",
    "logical_or", "logical_xor", "equal", "not_equal", "less", "less_equal", "greater", "greater_equal"};

// One side of an operation.  A Python int or float is weak: it takes the type of the array.
struct Operand {
  enum Weak { Strong, WeakInt, WeakFloat } weak = Strong;
  Array a;
  std::int64_t i = 0;
  double d = 0;

  Operand(const Array& a) : a(a) {}
  Operand(bool v) : a(ndarray::number(v)) {}
  Operand(double v) : weak(WeakFloat), d(v) {}
  Operand(const Int& v) : weak(WeakInt), i(v.to_i64()), d(static_cast<double>(i)) {}
  template <std::integral T>
    requires(!std::same_as<T, bool>)
  Operand(T v) : weak(WeakInt), i(v), d(static_cast<double>(v)) {}
  Operand(const Any& x) {
    if (x.is_bool()) a = ndarray::number(x.as_bool());
    else if (x.is_int()) *this = Operand(x.as_int());
    else if (x.is_float()) *this = Operand(x.as_float());
    else if (auto* o = detail::object_cast<ndarray>(x.object())) a = Array(o);
    else a = array_of(x);
  }
  template <class X>
    requires(!Number<X>)
  Operand(const X& x) : a(array_of(x)) {}

  Kind kind() const { return weak == WeakInt ? Kind::I64 : weak == WeakFloat ? Kind::F64 : a->kind; }
  Array as(Kind k) const {
    if (weak == WeakInt)
      return visit(k, [&](auto t) { return ndarray::number(core::checked<decltype(t)>(i)); });
    if (weak == WeakFloat) return ndarray::number(k, d);
    return a->kind == k ? a : a->astype(k);
  }
  int ndim() const { return weak ? 0 : a->shape_.n; }
};

namespace core {
PYRT_NP Kind common_kind(const Operand& x, const Operand& y);
[[noreturn, gnu::cold]] inline void no_loop(const char* name) {
  fail<TypeError>(std::string("ufunc '") + name + "' not supported for the input types, and the inputs could not be safely coerced to any "
                  "supported types according to the casting rule ''safe''");
}
[[noreturn, gnu::cold]] inline void no_float16(const char* name) {
  fail<TypeError>(std::string("PyToCPP: '") + name + "' of this type gives float16 in numpy, which is not supported: convert with astype(float) first");
}

template <class T>
T floor_divide(T a, T b) {
  if constexpr (std::is_integral_v<T>) {
    if (b == 0) return 0;
    if constexpr (std::is_signed_v<T>) {
      if (b == T(-1)) return static_cast<T>(0 - static_cast<std::make_unsigned_t<T>>(a));
      const T q = a / b;
      return (a % b != 0 && (a < 0) != (b < 0)) ? q - 1 : q;
    } else return a / b;
  } else {
    if (b == 0) return a / b;
    T mod = std::fmod(a, b), div = (a - mod) / b;
    if (mod != 0 && (b < 0) != (mod < 0)) div -= T(1);
    if (div == 0) return std::copysign(T(0), a / b);
    T whole = std::floor(div);
    if (div - whole > T(0.5)) whole += T(1);
    return whole;
  }
}
template <class T>
T modulo(T a, T b) {
  if constexpr (std::is_integral_v<T>) {
    if (b == 0) return 0;
    if constexpr (std::is_signed_v<T>) {
      if (b == T(-1)) return 0;
      const T m = a % b;
      return m != 0 && (m < 0) != (b < 0) ? m + b : m;
    } else return a % b;
  } else {
    const T mod = std::fmod(a, b);
    if (b == 0) return mod;
    if (mod == 0) return std::copysign(T(0), b);
    return (b < 0) != (mod < 0) ? mod + b : mod;
  }
}
// a // d for one d > 1 and many a: a product with m = 2^(63 + bits) / d, rounded up, takes a fifth of the time of a
// division.  It is exact because -1 - a is not negative where a is, and has at most 63 bits.
struct Divider {
  std::uint64_t m;
  int bits;                                                 // 2^(bits - 1) < d <= 2^bits
  explicit Divider(std::int64_t d) : bits(std::bit_width(static_cast<std::uint64_t>(d - 1))) {
    m = static_cast<std::uint64_t>(((static_cast<unsigned __int128>(1) << (63 + bits)) + static_cast<std::uint64_t>(d - 1)) / static_cast<std::uint64_t>(d));
  }
  std::int64_t operator()(std::int64_t a) const {
    const std::int64_t sign = a >> 63;
    const auto high = static_cast<std::uint64_t>((static_cast<unsigned __int128>(static_cast<std::uint64_t>(a ^ sign)) * m) >> 64);
    return static_cast<std::int64_t>(high >> (bits - 1)) ^ sign;
  }
};
// The functions of // and %; `many` is for an array and one number, and false if that has no quicker way.
template <class T, bool Rest>
struct Division {
  T operator()(T a, T b) const {
    if constexpr (Rest) return modulo(a, b);
    else return floor_divide(a, b);
  }
  static bool many(T* o, const T* a, T b, std::int64_t n) {
    if constexpr (std::is_integral_v<T> && !std::same_as<T, std::uint64_t>) {
      if (b <= T(1) || n < 8) return false;
      const std::int64_t d = b;
      const Divider by(d);
      for (std::int64_t i = 0; i < n; ++i) {
        const std::int64_t v = a[i];
        if constexpr (Rest) o[i] = static_cast<T>(v - by(v) * d);
        else o[i] = static_cast<T>(by(v));
      }
      return true;
    }
    return false;
  }
};
template <class T>
T power(T a, T b) {
  if constexpr (std::is_integral_v<T>) {
    if constexpr (std::is_signed_v<T>)
      if (b < 0) fail("Integers to negative integer powers are not allowed.");
    std::uint64_t r = 1, x = static_cast<std::uint64_t>(a);
    for (std::uint64_t e = static_cast<std::uint64_t>(b); e; e >>= 1, x *= x)
      if (e & 1) r *= x;
    return static_cast<T>(r);
  } else return std::pow(a, b);
}
// The result of integer arithmetic wraps around, as in numpy.
template <class T, class F>
T wrapping(T a, T b, F f) {
  if constexpr (std::is_integral_v<T>) {
    using U = std::conditional_t<sizeof(T) <= 4, std::uint32_t, std::uint64_t>;
    return static_cast<T>(f(static_cast<U>(a), static_cast<U>(b)));
  } else return f(a, b);
}

template <class T, class R, class F>
void apply2(const Dims& shape, const ndarray& x, const ndarray& y, const ndarray& out, F f) {
  const Dims sx = steps_in(x, shape), sy = steps_in(y, shape);
  loop<3>(shape, {&out.strides, &sx, &sy}, {out.p, x.p, y.p}, [f](std::array<char*, 3> at, std::array<std::int64_t, 3> by, std::int64_t n) {
    constexpr std::int64_t t = sizeof(T), r = sizeof(R);
    if (by[0] == r && by[1] == t && by[2] == t) {
      R* o = reinterpret_cast<R*>(at[0]);
      const T *a = reinterpret_cast<const T*>(at[1]), *b = reinterpret_cast<const T*>(at[2]);
      for (std::int64_t i = 0; i < n; ++i) o[i] = f(a[i], b[i]);
    } else if (by[0] == r && by[1] == t && by[2] == 0) {
      R* o = reinterpret_cast<R*>(at[0]);
      const T* a = reinterpret_cast<const T*>(at[1]);
      const T b = *reinterpret_cast<const T*>(at[2]);
      if constexpr (requires { F::many(o, a, b, n); })
        if (F::many(o, a, b, n)) return;
      for (std::int64_t i = 0; i < n; ++i) o[i] = f(a[i], b);
    } else {
      for (std::int64_t i = 0; i < n; ++i)
        *reinterpret_cast<R*>(at[0] + i * by[0]) =
            f(*reinterpret_cast<const T*>(at[1] + i * by[1]), *reinterpret_cast<const T*>(at[2] + i * by[2]));
    }
  });
}
// Calls g(f) with the function of the operation; false if T has none.
template <class T, class G>
bool with_function(Op op, G&& g) {
  constexpr bool whole = std::is_integral_v<T>, flag = std::same_as<T, bool>;
  switch (op) {
    case Op::Add:
      if constexpr (flag) return g([](T a, T b) { return a || b; }), true;
      else return g([](T a, T b) { return wrapping(a, b, [](auto x, auto y) { return x + y; }); }), true;
    case Op::Sub:
      if constexpr (flag)
        fail<TypeError>("numpy boolean subtract, the `-` operator, is not supported, use the bitwise_xor, the `^` operator, or the logical_xor function instead.");
      else return g([](T a, T b) { return wrapping(a, b, [](auto x, auto y) { return x - y; }); }), true;
    case Op::Mul:
      if constexpr (flag) return g([](T a, T b) { return a && b; }), true;
      else return g([](T a, T b) { return wrapping(a, b, [](auto x, auto y) { return x * y; }); }), true;
    case Op::Div:
      if constexpr (!whole) return g([](T a, T b) { return a / b; }), true;
      break;
    case Op::FloorDiv:
      if constexpr (!flag) return g(Division<T, false>{}), true;
      break;
    case Op::Mod:
      if constexpr (!flag) return g(Division<T, true>{}), true;
      break;
    case Op::Pow:
      if constexpr (!flag) return g([](T a, T b) { return power(a, b); }), true;
      break;
    case Op::Max:
      return g([](T a, T b) { if constexpr (whole) return a > b ? a : b; else return a >= b || std::isnan(a) ? a : b; }), true;
    case Op::Min:
      return g([](T a, T b) { if constexpr (whole) return a < b ? a : b; else return a <= b || std::isnan(a) ? a : b; }), true;
    case Op::FMax:
      return g([](T a, T b) { if constexpr (whole) return a > b ? a : b; else return a >= b || std::isnan(b) ? a : b; }), true;
    case Op::FMin:
      return g([](T a, T b) { if constexpr (whole) return a < b ? a : b; else return a <= b || std::isnan(b) ? a : b; }), true;
    case Op::Atan2:
      if constexpr (!whole) return g([](T a, T b) { return std::atan2(a, b); }), true;
      break;
    case Op::Hypot:
      if constexpr (!whole) return g([](T a, T b) { return std::hypot(a, b); }), true;
      break;
    case Op::CopySign:
      if constexpr (!whole) return g([](T a, T b) { return std::copysign(a, b); }), true;
      break;
    case Op::FMod:
      if constexpr (!whole) return g([](T a, T b) { return std::fmod(a, b); }), true;
      else if constexpr (!flag) return g([](T a, T b) { return b == T(0) || b == static_cast<T>(-1) ? T(0) : static_cast<T>(a % b); }), true;
      break;
    case Op::And:
      if constexpr (whole) return g([](T a, T b) { return static_cast<T>(a & b); }), true;
      break;
    case Op::Or:
      if constexpr (whole) return g([](T a, T b) { return static_cast<T>(a | b); }), true;
      break;
    case Op::Xor:
      if constexpr (whole) return g([](T a, T b) { return static_cast<T>(a ^ b); }), true;
      break;
    case Op::LShift:
      if constexpr (whole && !flag)
        return g([](T a, T b) {
          return static_cast<std::uint64_t>(b) < sizeof(T) * 8 ? static_cast<T>(static_cast<std::uint64_t>(a) << b) : T(0);
        }), true;
      break;
    case Op::RShift:
      if constexpr (whole && !flag)
        return g([](T a, T b) { return static_cast<std::uint64_t>(b) < sizeof(T) * 8 ? static_cast<T>(a >> b) : a < T(0) ? T(-1) : T(0); }), true;
      break;
    case Op::LogicalAnd: return g([](T a, T b) { return a != T(0) && b != T(0); }), true;
    case Op::LogicalOr: return g([](T a, T b) { return a != T(0) || b != T(0); }), true;
    case Op::LogicalXor: return g([](T a, T b) { return (a != T(0)) != (b != T(0)); }), true;
    case Op::Eq: return g([](T a, T b) { return a == b; }), true;
    case Op::Ne: return g([](T a, T b) { return a != b; }), true;
    case Op::Lt: return g([](T a, T b) { return a < b; }), true;
    case Op::Le: return g([](T a, T b) { return a <= b; }), true;
    case Op::Gt: return g([](T a, T b) { return a > b; }), true;
    case Op::Ge: return g([](T a, T b) { return a >= b; }), true;
  }
  return false;
}
inline bool gives_bool(Op op) { return op >= Op::LogicalAnd; }
inline bool needs_float(Op op) { return op == Op::Div || op == Op::Atan2 || op == Op::Hypot || op == Op::CopySign; }

// The type in which `op` is calculated.
PYRT_NP Kind kind_for(Op op, const Operand& x, const Operand& y);
}  // namespace core

// x op y; into `out` if given.
PYRT_NP Array binary(Op op, const Operand& x, const Operand& y, ndarray* out = nullptr);

// ---- Shorter ways to the same result --------------------------------------------------------------------
namespace core {
template <class T, class X>
bool read_number(const X& x, T& v) {                        // is x one number of type T, or a Python number that becomes one?
  if constexpr (std::same_as<X, Array>) {
    if (x->shape_.n || x->kind != kind_of<T>) return false;
    return v = x->template at<T>(), true;
  } else if constexpr (std::same_as<X, double>) {
    if constexpr (std::same_as<T, double>) v = x;
    return std::same_as<T, double>;
  } else if constexpr (std::integral<X> && !std::same_as<X, bool>) return v = static_cast<T>(x), true;
  else if constexpr (std::same_as<X, Int>) return v = static_cast<T>(x.to_i64()), true;
  else return false;
}
template <Op op, class T>
auto calculated(T a, T b) {
  using U = std::conditional_t<std::same_as<T, double>, double, std::uint64_t>;
  if constexpr (op == Op::Add) return static_cast<T>(static_cast<U>(a) + static_cast<U>(b));
  else if constexpr (op == Op::Sub) return static_cast<T>(static_cast<U>(a) - static_cast<U>(b));
  else if constexpr (op == Op::Mul) return static_cast<T>(static_cast<U>(a) * static_cast<U>(b));
  else if constexpr (op == Op::Div) return a / b;
  else if constexpr (op == Op::Eq) return a == b;
  else if constexpr (op == Op::Ne) return a != b;
  else if constexpr (op == Op::Lt) return a < b;
  else if constexpr (op == Op::Le) return a <= b;
  else if constexpr (op == Op::Gt) return a > b;
  else return a >= b;
}
constexpr bool simple(Op op) { return op <= Op::Div || op >= Op::Eq; }
}  // namespace core
// a op b, quick for two numbers such as a[i] and 0.5.
template <Op op, class A, class B>
Array apply(const A& a, const B& b) {
  if constexpr (core::simple(op)) {
    if (double x, y; core::read_number(a, x) && core::read_number(b, y)) return ndarray::number(core::calculated<op>(x, y));
    if constexpr (op != Op::Div)
      if (std::int64_t x, y; core::read_number(a, x) && core::read_number(b, y)) return ndarray::number(core::calculated<op>(x, y));
  }
  return binary(op, Operand(a), Operand(b));
}
namespace core {
// Can the result take the memory of `a`, a value that nobody else will see again?
inline bool spare(const Array& a) {
  return a->py_refcount() == 1 && a->memory && !a->base.get() && a->writeable && is_float(a->kind) && a->memory.get() == a->p && a->count() >= 4096;
}
template <class B>
bool goes_into(const Array& a, const B& b) {
  if constexpr (std::same_as<B, Array>) return b->kind == a->kind && (b->shape_ == a->shape_ || b->shape_.n == 0);
  else return Number<B> && !std::same_as<B, bool>;
}
}  // namespace core
template <Op op, class A, class B>
Array apply_spare(const A& a, const B& b, bool spare_a, bool spare_b) {
  if constexpr (std::same_as<A, Array>)
    if (spare_a && a->shape_.n && core::spare(a) && core::goes_into(a, b)) return binary(op, Operand(a), Operand(b), a.get());
  if constexpr (std::same_as<B, Array>)
    if (spare_b && b->shape_.n && core::spare(b) && core::goes_into(b, a)) return binary(op, Operand(a), Operand(b), b.get());
  return apply<op>(a, b);
}

// a op= b: changes an array, and makes a new scalar.
PYRT_NP Array in_place(Op op, const Array& a, const Operand& b);

// ---- Functions of one array ----------------------------------------------------------------------
namespace core {
template <class T, class R, class F>
Array map(const ndarray& a, F f) {
  Array out = ndarray::make(kind_of<R>, a.shape_);
  loop<2>(a.shape_, {&out->strides, &a.strides}, {out->p, a.p}, [f](std::array<char*, 2> at, std::array<std::int64_t, 2> by, std::int64_t n) {
    if (by[0] == sizeof(R) && by[1] == sizeof(T)) {
      R* o = reinterpret_cast<R*>(at[0]);
      const T* x = reinterpret_cast<const T*>(at[1]);
      for (std::int64_t i = 0; i < n; ++i) o[i] = f(x[i]);
    } else
      for (std::int64_t i = 0; i < n; ++i) *reinterpret_cast<R*>(at[0] + i * by[0]) = f(*reinterpret_cast<const T*>(at[1] + i * by[1]));
  });
  return out->scalar_if_0d();
}
// sqrt, sin...: of float32 or float64; ints become float64.
template <class F>
Array map_float(const Array& a, const char* name, F f) {
  if (!is_float(a->kind) && size_of(a->kind) == 1) no_float16(name);
  if (a->kind == Kind::F32 || (!is_float(a->kind) && size_of(a->kind) == 2)) return map<float, float>(*a->astype(Kind::F32), f);
  return map<double, double>(a->kind == Kind::F64 ? *a : *a->astype(Kind::F64), f);
}
}  // namespace core

#define PYRT_NP_FLOAT(name, expression)                                                         \
  template <class X>                                                                            \
  Array name(const X& x) {                                                                      \
    return core::map_float(Operand(x).as(Operand(x).kind()), #name, [](auto v) -> decltype(v) { return expression; }); \
  }
PYRT_NP_FLOAT(sqrt, std::sqrt(v))
PYRT_NP_FLOAT(cbrt, std::cbrt(v))
PYRT_NP_FLOAT(exp, std::exp(v))
PYRT_NP_FLOAT(exp2, std::exp2(v))
PYRT_NP_FLOAT(expm1, std::expm1(v))
PYRT_NP_FLOAT(log, std::log(v))
PYRT_NP_FLOAT(log2, std::log2(v))
PYRT_NP_FLOAT(log10, std::log10(v))
PYRT_NP_FLOAT(log1p, std::log1p(v))
PYRT_NP_FLOAT(sin, std::sin(v))
PYRT_NP_FLOAT(cos, std::cos(v))
PYRT_NP_FLOAT(tan, std::tan(v))
PYRT_NP_FLOAT(arcsin, std::asin(v))
PYRT_NP_FLOAT(arccos, std::acos(v))
PYRT_NP_FLOAT(arctan, std::atan(v))
PYRT_NP_FLOAT(sinh, std::sinh(v))
PYRT_NP_FLOAT(cosh, std::cosh(v))
PYRT_NP_FLOAT(tanh, std::tanh(v))
PYRT_NP_FLOAT(arcsinh, std::asinh(v))
PYRT_NP_FLOAT(arccosh, std::acosh(v))
PYRT_NP_FLOAT(arctanh, std::atanh(v))
PYRT_NP_FLOAT(deg2rad, v * static_cast<decltype(v)>(M_PI / 180.0))
PYRT_NP_FLOAT(rad2deg, v * static_cast<decltype(v)>(180.0 / M_PI))
PYRT_NP_FLOAT(rint, std::nearbyint(v))
PYRT_NP_FLOAT(fabs, std::fabs(v))
#undef PYRT_NP_FLOAT

PYRT_NP Array negative(const Array& a);
PYRT_NP Array absolute(const Array& a);
PYRT_NP Array invert(const Array& a);
inline Array square(const Array& a) {
  if (a->kind == Kind::Bool) return a->astype(Kind::I8);
  return binary(Op::Mul, a, a);
}
inline Array reciprocal(const Array& a) {
  if (is_float(a->kind)) return binary(Op::Div, 1.0, a);
  const Array out = a->kind == Kind::Bool ? a->astype(Kind::I8) : a->copy();  // whole numbers: only 1 and -1 leave something
  visit(out->kind, [&](auto t) {
    using T = decltype(t);
    if constexpr (std::is_integral_v<T> && !std::is_same_v<T, bool>) {
      T* p = reinterpret_cast<T*>(out->p);
      for (std::int64_t i = 0, n = out->count(); i < n; ++i)
        if (p[i] == 0)
          p[i] = std::is_signed_v<T> && sizeof(T) >= 4 ? std::numeric_limits<T>::min() : T(0);
        else if (p[i] != 1 && !(std::is_signed_v<T> && p[i] == static_cast<T>(-1)))
          p[i] = 0;
    }
  });
  return out->scalar_if_0d();
}
PYRT_NP Array sign(const Array& a);
template <class F>
Array whole_part(const Array& a, F f) {                     // floor, ceil, trunc: ints stay as they are
  if (!is_float(a->kind)) return a->copy()->scalar_if_0d();
  return a->kind == Kind::F32 ? core::map<float, float>(*a, f) : core::map<double, double>(*a, f);
}
PYRT_NP Array floor(const Array& a);
PYRT_NP Array ceil(const Array& a);
PYRT_NP Array trunc(const Array& a);
template <class F>
Array test_float(const Array& a, bool otherwise, F f) {
  return visit(a->kind, [&](auto t) -> Array {
    using T = decltype(t);
    if constexpr (std::is_floating_point_v<T>) return core::map<T, bool>(*a, f);
    else return core::map<T, bool>(*a, [otherwise](T) { return otherwise; });
  });
}
PYRT_NP Array isnan(const Array& a);
PYRT_NP Array isinf(const Array& a);
PYRT_NP Array isfinite(const Array& a);
PYRT_NP Array signbit(const Array& a);
PYRT_NP Array logical_not(const Array& a);

inline Array ndarray::absolute_() const { return absolute(Array(const_cast<ndarray*>(this))); }
inline Int ndarray::round_() const { return int_(round_(0)->item_at(p)); }
template <class X>
Tuple<Array, Array> ndarray::divmod_(const X& other) const {
  const Array a(const_cast<ndarray*>(this));
  return {binary(Op::FloorDiv, a, other), binary(Op::Mod, a, other)};
}

// ---- Reductions --------------------------------------------------------------------------------------
#ifdef PYRT_SHARED_BASES
class AxisError : public virtual ValueError, public virtual IndexError {
#else  // the generated code does not catch it as an IndexError
class AxisError : public PYRT_BASE ValueError {
#endif
 public:
  Str py_type_name() override { return "AxisError"; }
  std::string_view py_module() override { return "numpy.exceptions"; }
};
class UFuncTypeError : public PYRT_BASE TypeError {
 public:
  Str py_type_name() override { return "UFuncTypeError"; }
  std::string_view py_module() override { return "numpy._core._exceptions"; }
};
namespace core {
PYRT_NP int axis_in(std::int64_t axis, int ndim);
// Which axes `axis` means: None is all of them.
PYRT_NP unsigned axes_of(const Any& axis, int ndim);
struct Reduced {                                            // the result, and its steps as seen along the input
  Array out;
  Dims steps;
  std::int64_t each = 1;                                    // how many elements go into one result
};
PYRT_NP Reduced reduced(const ndarray& a, unsigned axes, Kind k);
PYRT_NP Array finished(const Reduced& r, const ndarray& a, unsigned axes, bool keepdims);
// numpy's order of adding: blocks of 128 with eight sums side by side, halves above that.
template <class T>
T pairwise(const char* p, std::int64_t n, std::int64_t step) {
  const auto at = [&](std::int64_t i) { return *reinterpret_cast<const T*>(p + i * step); };
  if (n < 8) {
    T sum = T(-0.0);
    for (std::int64_t i = 0; i < n; ++i) sum += at(i);
    return sum;
  }
  if (n <= 128) {
    T r[8];
    for (int k = 0; k < 8; ++k) r[k] = at(k);
    std::int64_t i = 8;
    for (; i < n - n % 8; i += 8)
      for (int k = 0; k < 8; ++k) r[k] += at(i + k);
    T sum = ((r[0] + r[1]) + (r[2] + r[3])) + ((r[4] + r[5]) + (r[6] + r[7]));
    for (; i < n; ++i) sum += at(i);
    return sum;
  }
  std::int64_t half = n / 2;
  half -= half % 8;
  return pairwise<T>(p, half, step) + pairwise<T>(p + half * step, n - half, step);
}
// o[i] = f(o[i], p[i]), eight at a time so that the compiler can use wide registers.
template <class T, class F>
void onto(T* o, const T* p, std::int64_t n, F f) {
  std::int64_t i = 0;
  for (; i + 8 <= n; i += 8) {
    T r[8];
    for (int k = 0; k < 8; ++k) r[k] = f(o[i + k], p[i + k]);
    for (int k = 0; k < 8; ++k) o[i + k] = r[k];
  }
  for (; i < n; ++i) o[i] = f(o[i], p[i]);
}
template <class T, class F>
void fold(const ndarray& a, Reduced& r, T start, F f) {
  T* o = reinterpret_cast<T*>(r.out->p);
  std::fill(o, o + r.out->count(), start);
  loop<2>(a.shape_, {&r.steps, &a.strides}, {r.out->p, a.p}, [f](std::array<char*, 2> at, std::array<std::int64_t, 2> by, std::int64_t n) {
    if (by[0] == 0) {
      T sum = *reinterpret_cast<T*>(at[0]);
      for (std::int64_t i = 0; i < n; ++i) sum = f(sum, *reinterpret_cast<const T*>(at[1] + i * by[1]));
      *reinterpret_cast<T*>(at[0]) = sum;
    } else if (by[0] == sizeof(T) && by[1] == sizeof(T)) onto(reinterpret_cast<T*>(at[0]), reinterpret_cast<const T*>(at[1]), n, f);
    else
      for (std::int64_t i = 0; i < n; ++i) {
        T& to = *reinterpret_cast<T*>(at[0] + i * by[0]);
        to = f(to, *reinterpret_cast<const T*>(at[1] + i * by[1]));
      }
  }, true);
}
PYRT_NP Kind sum_kind(Kind k, const Any& type);
PYRT_NP Array add_up(const ndarray& input, unsigned axes, Kind k, bool keepdims);
PYRT_NP Array extreme(const ndarray& a, const Any& axis, bool keepdims, bool largest);
// f(line, step, n, output) for every line along one axis.
template <class F>
void lines(const ndarray& a, int axis, const ndarray& out, int out_axis_step, F f) {
  Dims shape = a.shape_, from = a.strides, to = out.strides;
  const std::int64_t n = shape[axis], step = from[axis];
  shape.erase(axis), from.erase(axis);
  if (out_axis_step) to.erase(axis);
  std::int64_t index[kMaxDims] = {};
  const char* p = a.p;
  char* q = out.p;
  for (std::int64_t k = 0, all = shape.product(); k < all; ++k) {
    f(p, step, n, q);
    for (int d = shape.n - 1; d >= 0; --d) {
      p += from[d], q += to[d];
      if (++index[d] < shape[d]) break;
      p -= from[d] * shape[d], q -= to[d] * shape[d], index[d] = 0;
    }
  }
}
PYRT_NP Array arg_extreme(const ndarray& input, const Any& axis, bool keepdims, bool largest);
template <class F>
Array running(const ndarray& input, const Any& axis, Kind k, F f) {
  Array a = input.astype(k);
  if (axis.is_none()) a = a->reshaped({-1});
  if (a->shape_.n == 0) return a->reshaped({1});
  const int along = axis.is_none() ? 0 : axis_in(axis.as_int().to_i64(), std::max(a->shape_.n, 1));
  Array out = ndarray::make(k, a->shape_);
  visit(k, [&](auto t) {
    using T = decltype(t);
    const std::int64_t by = out->strides[along];
    lines(*a, along, *out, 1, [&](const char* p, std::int64_t step, std::int64_t n, char* q) {
      T sum{};
      for (std::int64_t i = 0; i < n; ++i) {
        const T v = *reinterpret_cast<const T*>(p + i * step);
        *reinterpret_cast<T*>(q + i * by) = sum = i ? static_cast<T>(f(sum, v)) : v;
      }
    });
  });
  return out;
}
}  // namespace core

inline Array ndarray::sum(const Any& axis, const Any& type, bool keepdims) const {
  return core::add_up(*this, core::axes_of(axis, shape_.n), core::sum_kind(kind, type), keepdims);
}
inline Array ndarray::max(const Any& axis, bool keepdims) const { return core::extreme(*this, axis, keepdims, true); }
inline Array ndarray::min(const Any& axis, bool keepdims) const { return core::extreme(*this, axis, keepdims, false); }
inline Array ndarray::ptp(const Any& axis, bool keepdims) const { return binary(Op::Sub, max(axis, keepdims), min(axis, keepdims)); }
inline Array ndarray::argmax(const Any& axis, bool keepdims) const { return core::arg_extreme(*this, axis, keepdims, true); }
inline Array ndarray::argmin(const Any& axis, bool keepdims) const { return core::arg_extreme(*this, axis, keepdims, false); }
inline Array ndarray::std(const Any& axis, const Any& type, double ddof, bool keepdims) const { return sqrt(var(axis, type, ddof, keepdims)); }
inline Array ndarray::cumsum(const Any& axis, const Any& type) const {
  return core::running(*this, axis, core::sum_kind(kind, type), [](auto x, auto y) { return core::wrapping(x, y, [](auto p, auto q) { return p + q; }); });
}
inline Array ndarray::cumprod(const Any& axis, const Any& type) const {
  return core::running(*this, axis, core::sum_kind(kind, type), [](auto x, auto y) { return core::wrapping(x, y, [](auto p, auto q) { return p * q; }); });
}

// ---- Matrix product ------------------------------------------------------------------------------------
namespace core {
// The last digit may differ from numpy's: there it depends on the BLAS and the processor.
template <class T>
void multiply(const ndarray& a, const ndarray& b, char* out, std::int64_t rows, std::int64_t inner, std::int64_t columns, const char* pa, const char* pb,
              std::int64_t ar, std::int64_t ac, std::int64_t br, std::int64_t bc) {
  (void)a, (void)b;
  T* o = reinterpret_cast<T*>(out);
  std::fill(o, o + rows * columns, T(0));
  std::vector<T> line(static_cast<std::size_t>(columns));
  for (std::int64_t k = 0; k < inner; ++k) {
    for (std::int64_t j = 0; j < columns; ++j) line[j] = *reinterpret_cast<const T*>(pb + k * br + j * bc);
    for (std::int64_t i = 0; i < rows; ++i) {
      const T x = *reinterpret_cast<const T*>(pa + i * ar + k * ac);
      T* row = o + i * columns;
      if constexpr (std::same_as<T, bool>) {
        for (std::int64_t j = 0; j < columns; ++j) row[j] = row[j] || (x && line[j]);
      } else
        for (std::int64_t j = 0; j < columns; ++j) row[j] = static_cast<T>(row[j] + x * line[j]);
    }
  }
}
}  // namespace core
PYRT_NP Array matmul(const Operand& x, const Operand& y);
PYRT_NP Array dot(const Operand& x, const Operand& y);

// ---- Operators in C++ and in py::Any ---------------------------------------------------------------------
namespace core {
PYRT_NP Op op_of(BinOp op);
PYRT_NP bool can_join(const Any& x);
PYRT_NP bool compared(const ndarray& a, Op op, const Any& other);
// Without a common type numpy would give an array of False: only for values, never for shapes.
}  // namespace core
inline bool ndarray::py_eq(const Any& other) { return core::compared(*this, Op::Eq, other); }
inline bool ndarray::py_lt(const Any& other) { return core::compared(*this, Op::Lt, other); }
inline bool ndarray::py_le(const Any& other) { return core::compared(*this, Op::Le, other); }
inline bool ndarray::py_gt(const Any& other) { return core::compared(*this, Op::Gt, other); }
inline bool ndarray::py_ge(const Any& other) { return core::compared(*this, Op::Ge, other); }
inline bool ndarray::py_contains(const Any& item) {
  return binary(Op::Eq, Array(this), Operand(item))->any()->at<bool>();
}
inline bool ndarray::py_ibinop(BinOp op, const Any& other, Any& result) {
  if (scalar || op == BinOp::MatMul || !core::can_join(other)) return false;
  return result = Any(in_place(core::op_of(op), Array(this), Operand(other))), true;
}
// A comparison of values whose types are only known here: an array gives an array.
PYRT_NP Any compare(Op op, const Any& a, const Any& b);
}  // namespace py::numpy

namespace py {
namespace numpy {
template <class T>
concept Beside = !std::same_as<T, Array>;
template <class T>
concept BesideNumbers = Beside<T> && !StrLike<T>;           // "%d" % a is text
}
#define PYRT_NP_OPERATOR(sign, op)                                                                                                     \
  inline numpy::Array operator sign(const numpy::Array& a, const numpy::Array& b) { return numpy::apply<numpy::Op::op>(a, b); }        \
  template <numpy::Beside T> numpy::Array operator sign(const numpy::Array& a, const T& b) { return numpy::apply<numpy::Op::op>(a, b); } \
  template <numpy::Beside T> numpy::Array operator sign(const T& a, const numpy::Array& b) { return numpy::apply<numpy::Op::op>(a, b); } \
  template <class T> numpy::Array& operator sign##=(numpy::Array& a, const T& b) {                                                     \
    return a = a->scalar ? numpy::apply<numpy::Op::op>(a, b) : numpy::in_place(numpy::Op::op, a, b);                                   \
  }
// (a + b) * c: the product can take the memory of the sum.
#define PYRT_NP_SPARE(name, op)                                                                                                        \
  inline numpy::Array name(numpy::Array&& a, const numpy::Array& b) { return numpy::apply_spare<numpy::Op::op>(a, b, true, false); }   \
  inline numpy::Array name(const numpy::Array& a, numpy::Array&& b) { return numpy::apply_spare<numpy::Op::op>(a, b, false, true); }   \
  inline numpy::Array name(numpy::Array&& a, numpy::Array&& b) { return numpy::apply_spare<numpy::Op::op>(a, b, true, true); }         \
  template <numpy::Beside T> numpy::Array name(numpy::Array&& a, const T& b) { return numpy::apply_spare<numpy::Op::op>(a, b, true, false); } \
  template <numpy::BesideNumbers T> numpy::Array name(const T& a, numpy::Array&& b) { return numpy::apply_spare<numpy::Op::op>(a, b, false, true); }
#define PYRT_NP_CHANGE(sign, op) \
  template <class T> numpy::Array& operator sign(numpy::Array& a, const T& b) { return a = numpy::in_place(numpy::Op::op, a, b); }
inline Str operator*(const Str& s, const numpy::Array& n) { return s * numpy::index_of(n); }
inline Str operator*(const numpy::Array& n, const Str& s) { return s * numpy::index_of(n); }
PYRT_NP_CHANGE(/=, Div)
PYRT_NP_CHANGE(%=, Mod)
PYRT_NP_CHANGE(<<=, LShift)
PYRT_NP_CHANGE(>>=, RShift)
#undef PYRT_NP_CHANGE
template <class T> void ifloordiv(numpy::Array& a, const T& b) { a = numpy::in_place(numpy::Op::FloorDiv, a, b); }
PYRT_NP_OPERATOR(+, Add)
PYRT_NP_OPERATOR(-, Sub)
PYRT_NP_OPERATOR(*, Mul)
PYRT_NP_OPERATOR(&, And)
PYRT_NP_OPERATOR(|, Or)
PYRT_NP_OPERATOR(^, Xor)
#undef PYRT_NP_OPERATOR
PYRT_NP_SPARE(operator+, Add)
PYRT_NP_SPARE(operator-, Sub)
PYRT_NP_SPARE(operator*, Mul)
PYRT_NP_SPARE(truediv, Div)
#undef PYRT_NP_SPARE
#define PYRT_NP_FUNCTION(name, op)                                                                                             \
  inline numpy::Array name(const numpy::Array& a, const numpy::Array& b) { return numpy::apply<numpy::Op::op>(a, b); }         \
  template <numpy::Beside T> numpy::Array name(const numpy::Array& a, const T& b) { return numpy::apply<numpy::Op::op>(a, b); } \
  template <numpy::BesideNumbers T> numpy::Array name(const T& a, const numpy::Array& b) { return numpy::apply<numpy::Op::op>(a, b); }
PYRT_NP_FUNCTION(truediv, Div)
PYRT_NP_FUNCTION(floordiv, FloorDiv)
PYRT_NP_FUNCTION(mod, Mod)
PYRT_NP_FUNCTION(pow_, Pow)
PYRT_NP_FUNCTION(bit_and, And)
PYRT_NP_FUNCTION(bit_or, Or)
PYRT_NP_FUNCTION(bit_xor, Xor)
PYRT_NP_FUNCTION(lshift, LShift)
PYRT_NP_FUNCTION(rshift, RShift)
#undef PYRT_NP_FUNCTION
inline numpy::Array matmul(const numpy::Array& a, const numpy::Array& b) { return numpy::matmul(a, b); }
template <numpy::Beside T> numpy::Array matmul(const numpy::Array& a, const T& b) { return numpy::matmul(a, b); }
template <numpy::Beside T> numpy::Array matmul(const T& a, const numpy::Array& b) { return numpy::matmul(a, b); }
inline numpy::Array operator-(const numpy::Array& a) { return numpy::negative(a); }
inline numpy::Array operator+(const numpy::Array& a) { return a->copy(); }
inline numpy::Array operator~(const numpy::Array& a) { return numpy::invert(a); }
inline numpy::Array neg(const numpy::Array& a) { return numpy::negative(a); }
inline numpy::Array invert(const numpy::Array& a) { return numpy::invert(a); }
inline numpy::Array abs_(const numpy::Array& a) { return numpy::absolute(a); }
inline numpy::Array round(const numpy::Array& a, const Int& digits) { return a->round(digits); }
}  // namespace py
