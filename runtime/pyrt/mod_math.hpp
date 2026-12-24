// Python's math module.
//
// Arguments may be int, float, bool, Any or an object with __float__; anything
// else raises CPython's TypeError.  Results that are infinite or NaN without
// such an argument raise ValueError or OverflowError, as in CPython.
#pragma once

#include <cfloat>
#include <numbers>

#include "pyrt.hpp"

namespace py::math {

inline constexpr double pi = std::numbers::pi;
inline constexpr double e = std::numbers::e;
inline constexpr double tau = 2 * std::numbers::pi;
inline constexpr double inf = std::numeric_limits<double>::infinity();
inline constexpr double nan = std::numeric_limits<double>::quiet_NaN();

namespace detail {

// ---- Arguments -------------------------------------------------------------
[[noreturn]] PYRT_COLD inline void domain_error() { throw_value_error("math domain error"); }
[[noreturn]] PYRT_COLD inline void range_error() { throw_error<OverflowError>("math range error"); }
[[noreturn]] PYRT_COLD inline void not_a_number(std::string_view type) {
  throw_type_error("must be real number, not " + std::string(type));
}

template <class T>
double real(const T& x) {
  if constexpr (std::floating_point<T>) {
    return static_cast<double>(x);
  } else if constexpr (IntLike<T>) {
    return to_double(Int(x));
  } else {
    const Any value(x);
    if (value.is_float()) return value.as_float();
    if (value.is_int() || value.is_bool()) return to_double(value.as_int());
    Object* const object = value.object();
    if (Int index; object && object->py_index(index)) return to_double(index);
    if (!object || !object->py_hasattr("__float__")) not_a_number(type_name_std(value));
    return object->py_float();
  }
}
// An argument of a libm function.  The barrier keeps the compiler from folding
// math.sin(1.0) itself: its result can differ from libm's in the last digit.
template <class T>
double libm(const T& x) {
  double value = real(x);
#if defined(__GNUC__)
  if (__builtin_constant_p(value)) __asm__("" : "+m"(value));
#endif
  return value;
}
template <class T>
Int integer(const T& x) {
  if constexpr (IntLike<T>) {
    return Int(x);
  } else {
    return to_index(Any(x));
  }
}

// ---- Results ---------------------------------------------------------------
enum class Infinite { Overflow, Domain };
inline double checked(double result, double x, Infinite meaning = Infinite::Domain) {
  if (std::isfinite(result)) [[likely]] return result;
  if (std::isnan(result)) {
    if (!std::isnan(x)) domain_error();
  } else if (std::isfinite(x)) {
    meaning == Infinite::Overflow ? range_error() : domain_error();
  }
  return result;
}

// ---- Sums of two doubles without rounding error ----------------------------
struct Double2 {
  double hi, lo;
};
inline Double2 fast_sum(double a, double b) {  // needs |a| >= |b|
  const double x = a + b;
  return {x, (a - x) + b};
}
inline Double2 exact_product(double a, double b) {
  const double z = a * b;
  return {z, std::fma(a, b, -z)};
}

// CPython's vector_norm: the length of a vector, almost always correctly rounded.
inline double vector_norm(std::vector<double>& v, double max, bool found_nan) {
  if (std::isinf(max)) return max;
  if (found_nan) return nan;
  if (max == 0.0 || v.size() <= 1) return max;
  int max_e = 0;
  std::frexp(max, &max_e);
  if (max_e < -1023) {  // subnormal: scale up first
    for (double& x : v) x /= DBL_MIN;
    return DBL_MIN * vector_norm(v, max / DBL_MIN, false);
  }
  const double scale = std::ldexp(1.0, -max_e);
  double sum = 1.0, frac1 = 0.0, frac2 = 0.0;
  const auto add = [&](Double2 product) {
    const Double2 s = fast_sum(sum, product.hi);
    sum = s.hi;
    frac1 += product.lo;
    frac2 += s.lo;
  };
  for (const double x : v) add(exact_product(x * scale, x * scale));
  double h = std::sqrt(sum - 1.0 + (frac1 + frac2));
  add(exact_product(-h, h));
  h += (sum - 1.0 + (frac1 + frac2)) / (2.0 * h);  // differential correction
  return h / scale;
}
inline double norm(std::vector<double> v) {
  double max = 0.0;
  bool found_nan = false;
  for (double& x : v) {
    x = std::fabs(x);
    found_nan |= std::isnan(x);
    if (x > max) max = x;
  }
  return vector_norm(v, max, found_nan);
}

// Shewchuk's exact summation, rounded once at the end.
class ExactSum {
 public:
  void add(double x) {
    const double original = x;
    std::size_t kept = 0;
    for (std::size_t j = 0; j < partials_.size(); ++j) {
      double y = partials_[j];
      if (std::fabs(x) < std::fabs(y)) std::swap(x, y);
      const Double2 s = fast_sum(x, y);
      if (s.lo != 0.0) partials_[kept++] = s.lo;
      x = s.hi;
    }
    partials_.resize(kept);
    if (x == 0.0) return;
    if (!std::isfinite(x)) {
      if (std::isfinite(original)) throw_error<OverflowError>("intermediate overflow in fsum");
      if (std::isinf(original)) infinities_ += original;
      special_ += original;
      partials_.clear();
    } else {
      partials_.push_back(x);
    }
  }
  const std::vector<double>& partials() const { return partials_; }  // their exact sum is the total
  double result() const {
    if (special_ != 0.0) {
      if (std::isnan(infinities_)) throw_value_error("-inf + inf in fsum");
      return special_;
    }
    std::size_t n = partials_.size();
    if (n == 0) return 0.0;
    double hi = partials_[--n], lo = 0.0;
    while (n > 0) {
      const Double2 s = fast_sum(hi, partials_[--n]);
      hi = s.hi;
      lo = s.lo;
      if (lo != 0.0) break;
    }
    // Round half to even when the rest decides a tie.
    if (n > 0 && ((lo < 0.0 && partials_[n - 1] < 0.0) || (lo > 0.0 && partials_[n - 1] > 0.0))) {
      const double y = lo * 2.0, x = hi + y;
      if (y == x - hi) hi = x;
    }
    return hi;
  }

 private:
  std::vector<double> partials_;
  double special_ = 0.0, infinities_ = 0.0;
};

// log() of an int that may be too large for a double.
template <class T, class F>
double log_of(const T& x, F log) {
  const auto of_int = [&](const Int& n) {
    if (n <= Int(0)) domain_error();
    const std::int64_t extra = bit_length(n) - 1000;
    if (extra <= 0) return log(libm(n));
    return log(to_double(rshift(n, Int(extra)))) + log(2.0) * static_cast<double>(extra);
  };
  if constexpr (IntLike<T>) {
    return of_int(Int(x));
  } else {
    if constexpr (std::same_as<T, Any>) {
      if (x.is_int()) return of_int(x.as_int());
    }
    const double value = libm(x);
    if (value <= 0.0) domain_error();
    return log(value);  // log(inf) is inf, log(nan) nan
  }
}

}  // namespace detail

// ---- Whole numbers ---------------------------------------------------------
#define PYRT_MATH_TO_INT(name, of_double, dunder)                                                    \
  template <class T>                                                                                 \
  Int name(const T& x) {                                                                             \
    if constexpr (IntLike<T>) {                                                                      \
      return Int(x);                                                                                 \
    } else if constexpr (std::floating_point<T>) {                                                   \
      return of_double(x);                                                                           \
    } else {                                                                                         \
      const Any value(x);                                                                            \
      if (value.is_int() || value.is_bool()) return value.as_int();                                  \
      Object* const object = value.object();                                                         \
      if (object && object->py_hasattr(dunder)) return cast<Int>(object->py_call_method(dunder, {})); \
      return of_double(detail::real(value));                                                         \
    }                                                                                                \
  }
PYRT_MATH_TO_INT(floor, float_floor, "__floor__")
PYRT_MATH_TO_INT(ceil, float_ceil, "__ceil__")
PYRT_MATH_TO_INT(trunc_number, float_to_int, "__trunc__")
#undef PYRT_MATH_TO_INT
template <class T>
Int trunc(const T& x) {
  if constexpr (!Number<T>) {
    const Any value(x);
    const bool number = value.is_float() || value.is_int() || value.is_bool();
    if (!number && !(value.object() && value.object()->py_hasattr("__trunc__")))
      throw_type_error("type " + type_name_std(value) + " doesn't define __trunc__ method");
  }
  return trunc_number(x);
}

template <class T>
Int isqrt(const T& n) { return py::isqrt(detail::integer(n)); }

template <class T>
Int factorial(const T& x) {
  const Int n = detail::integer(x);
  if (n < Int(0)) throw_value_error("factorial() not defined for negative values");
  Int result = 1;
  for (Int i = 2; i <= n; ++i) result *= i;
  return result;
}
template <class A, class B>
Int comb(const A& a, const B& b) {
  const Int n = detail::integer(a);
  Int k = detail::integer(b);
  if (n < Int(0)) throw_value_error("n must be a non-negative integer");
  if (k < Int(0)) throw_value_error("k must be a non-negative integer");
  if (k > n) return 0;
  if (n - k < k) k = n - k;
  Int result = 1;
  for (Int i = 1; i <= k; ++i) {
    const Int factor = n - k + i;  // result * factor / i, never larger than the result
    const Int common = py::gcd(result, i);
    result = floordiv(result, common) * floordiv(factor, floordiv(i, common));
  }
  return result;
}
template <class A, class B = NoneType>
Int perm(const A& a, const B& b = {}) {
  if (is_none(b)) return factorial(a);
  const Int n = detail::integer(a);
  Int k = 0;
  if constexpr (!std::same_as<B, NoneType>) k = detail::integer(b);
  if (n < Int(0)) throw_value_error("n must be a non-negative integer");
  if (k < Int(0)) throw_value_error("k must be a non-negative integer");
  if (k > n) return 0;
  Int result = 1;
  for (Int i = 0; i < k; ++i) result *= n - i;
  return result;
}

namespace detail {
inline Int absolute(const Int& x) { return x < Int(0) ? -x : x; }
inline Int lcm_of(const Int& a, const Int& b) {
  if (a == Int(0) || b == Int(0)) return 0;
  return absolute(floordiv(a, py::gcd(a, b)) * b);
}
}  // namespace detail
template <class... Ts>
Int gcd(const Ts&... xs) {
  Int result = 0;
  ((result = py::gcd(result, detail::integer(xs))), ...);
  return result;
}
template <class... Ts>
Int lcm(const Ts&... xs) {
  Int result = 1;
  ((result = detail::lcm_of(result, detail::integer(xs))), ...);
  return result;
}
template <class X>
Int gcd_star(const X& xs) {
  Int result = 0;
  for (const auto& x : List<elem_t<X>>::make(xs)) result = py::gcd(result, detail::integer(x));
  return result;
}
template <class X>
Int lcm_star(const X& xs) {
  Int result = 1;
  for (const auto& x : List<elem_t<X>>::make(xs)) result = detail::lcm_of(result, detail::integer(x));
  return result;
}

// ---- Functions of one float ------------------------------------------------
#define PYRT_MATH_FUNCTION(name, infinite)                             \
  template <class T>                                                   \
  double name(const T& arg) {                                          \
    const double x = detail::libm(arg);                                \
    return detail::checked(std::name(x), x, detail::Infinite::infinite); \
  }
PYRT_MATH_FUNCTION(sqrt, Domain)
PYRT_MATH_FUNCTION(cbrt, Domain)
PYRT_MATH_FUNCTION(exp, Overflow)
PYRT_MATH_FUNCTION(exp2, Overflow)
PYRT_MATH_FUNCTION(expm1, Overflow)
PYRT_MATH_FUNCTION(log1p, Domain)
PYRT_MATH_FUNCTION(sin, Domain)
PYRT_MATH_FUNCTION(cos, Domain)
PYRT_MATH_FUNCTION(tan, Domain)
PYRT_MATH_FUNCTION(asin, Domain)
PYRT_MATH_FUNCTION(acos, Domain)
PYRT_MATH_FUNCTION(atan, Domain)
PYRT_MATH_FUNCTION(sinh, Overflow)
PYRT_MATH_FUNCTION(cosh, Overflow)
PYRT_MATH_FUNCTION(tanh, Domain)
PYRT_MATH_FUNCTION(asinh, Domain)
PYRT_MATH_FUNCTION(acosh, Domain)
PYRT_MATH_FUNCTION(atanh, Domain)
PYRT_MATH_FUNCTION(erf, Domain)
PYRT_MATH_FUNCTION(erfc, Domain)
PYRT_MATH_FUNCTION(fabs, Domain)
#undef PYRT_MATH_FUNCTION

template <class T>
double log2(const T& x) { return detail::log_of(x, [](double v) { return std::log2(v); }); }
template <class T>
double log10(const T& x) { return detail::log_of(x, [](double v) { return std::log10(v); }); }
template <class T, class B = NoneType>
double log(const T& x, const B& base = {}) {
  const auto ln = [](double v) { return std::log(v); };
  const double result = detail::log_of(x, ln);
  if constexpr (std::same_as<B, NoneType>) {
    return result;
  } else {
    return truediv(result, detail::log_of(base, ln));
  }
}
template <class T>
double degrees(const T& x) { return detail::real(x) * (180.0 / pi); }
template <class T>
double radians(const T& x) { return detail::real(x) * (pi / 180.0); }

template <class T>
bool isnan(const T& x) { return std::isnan(detail::real(x)); }
template <class T>
bool isinf(const T& x) { return std::isinf(detail::real(x)); }
template <class T>
bool isfinite(const T& x) { return std::isfinite(detail::real(x)); }

// ---- Functions of two floats -----------------------------------------------
template <class A, class B>
double pow(const A& a, const B& b) {
  const double x = detail::libm(a), y = detail::libm(b);
  const double result = std::pow(x, y);
  if (std::isfinite(result) || !std::isfinite(x) || !std::isfinite(y)) return result;
  if (std::isnan(result) || x == 0.0) detail::domain_error();
  detail::range_error();
}
template <class A, class B>
double atan2(const A& y, const B& x) { return std::atan2(detail::libm(y), detail::libm(x)); }
template <class A, class B>
double copysign(const A& x, const B& y) { return std::copysign(detail::real(x), detail::real(y)); }
template <class A, class B>
double fmod(const A& a, const B& b) {
  const double x = detail::real(a), y = detail::real(b);
  if (std::isinf(y) && std::isfinite(x)) return x;
  const double result = std::fmod(x, y);
  if (std::isnan(result) && !std::isnan(x) && !std::isnan(y)) detail::domain_error();
  return result;
}
template <class A, class B>
double remainder(const A& a, const B& b) {
  const double x = detail::real(a), y = detail::real(b);
  const double result = std::remainder(x, y);
  if (std::isnan(result) && !std::isnan(x) && !std::isnan(y)) detail::domain_error();
  return result;
}
template <class A, class B, class C>
double fma(const A& a, const B& b, const C& c) {
  const double x = detail::real(a), y = detail::real(b), z = detail::real(c);
  const double result = std::fma(x, y, z);
  if (std::isfinite(result)) return result;
  if (std::isnan(result)) {
    if (!std::isnan(x) && !std::isnan(y) && !std::isnan(z)) throw_value_error("invalid operation in fma");
  } else if (std::isfinite(x) && std::isfinite(y) && std::isfinite(z)) {
    throw_error<OverflowError>("overflow in fma");
  }
  return result;
}
template <class A, class B>
double nextafter(const A& x, const B& y) { return std::nextafter(detail::real(x), detail::real(y)); }
template <class T>
double ulp(const T& arg) {
  const double x = std::fabs(detail::real(arg));
  if (!std::isfinite(x)) return x;
  const double above = std::nextafter(x, inf);
  return std::isinf(above) ? x - std::nextafter(x, -inf) : above - x;
}
template <class T>
Tuple<double, double> modf(const T& x) {
  double whole = 0.0;
  const double fraction = std::modf(detail::real(x), &whole);
  return {fraction, whole};
}
template <class T>
Tuple<double, Int> frexp(const T& arg) {
  const double x = detail::real(arg);
  int exponent = 0;
  const double mantissa = std::frexp(x, &exponent);
  return {mantissa, Int(std::isfinite(x) ? exponent : 0)};
}
template <class T>
double ldexp(const T& arg, const Int& i) {
  const double x = detail::real(arg);
  const auto exponent = static_cast<int>(std::clamp<std::int64_t>(clamp_i64(i), -100000, 100000));
  const double result = std::ldexp(x, exponent);
  if (std::isinf(result) && std::isfinite(x)) detail::range_error();
  return result;
}
template <class A, class B>
bool isclose(const A& x, const B& y, double rel_tol = 1e-09, double abs_tol = 0.0) {
  const double a = detail::real(x), b = detail::real(y);
  if (rel_tol < 0.0 || abs_tol < 0.0) throw_value_error("tolerances must be non-negative");
  if (a == b) return true;
  if (std::isinf(a) || std::isinf(b)) return false;
  const double diff = std::fabs(b - a);
  return diff <= std::fabs(rel_tol * b) || diff <= std::fabs(rel_tol * a) || diff <= abs_tol;
}

// ---- Vectors, sums and products --------------------------------------------
template <class... Ts>
double hypot(const Ts&... xs) { return detail::norm({detail::real(xs)...}); }
template <class X>
double hypot_star(const X& xs) {
  std::vector<double> v;
  for (const auto& x : List<elem_t<X>>::make(xs)) v.push_back(detail::real(x));
  return detail::norm(std::move(v));
}
template <class P, class Q>
double dist(const P& p, const Q& q) {
  const auto a = List<elem_t<P>>::make(p);
  const auto b = List<elem_t<Q>>::make(q);
  if (a.size() != b.size()) throw_value_error("both points must have the same number of dimensions");
  std::vector<double> v(a.size());
  for (std::size_t i = 0; i < v.size(); ++i) v[i] = detail::real(a.data()[i]) - detail::real(b.data()[i]);
  return detail::norm(std::move(v));
}
template <class X>
double fsum(X&& xs) {
  detail::ExactSum total;
  auto items = cursor(std::forward<X>(xs));
  typename decltype(items)::value_type x{};
  while (items.step(x)) total.add(detail::real(x));
  return total.result();
}

// The typed form: all ints, or floats with a float start.
template <class X, class S = Int>
auto prod(X&& xs, const S& start = S(1)) {
  using R = value_t<S>;
  R result = start;
  auto items = cursor(std::forward<X>(xs));
  typename decltype(items)::value_type x{};
  while (items.step(x)) {
    if constexpr (std::same_as<R, double>) {
      result *= detail::real(x);
    } else {
      result *= detail::integer(x);
    }
  }
  return result;
}
// The product of no floats is the int 1, so the type depends on the values.
template <class X>
Any prod_any(X&& xs, const Any& start = Int(1)) {
  Any result = start;
  auto items = cursor(std::forward<X>(xs));
  typename decltype(items)::value_type x{};
  while (items.step(x)) result = result * Any(x);
  return result;
}

namespace detail {
template <class P, class Q, class F>
void each_pair(const P& p, const Q& q, F f) {
  auto xs = cursor(p);
  auto ys = cursor(q);
  typename decltype(xs)::value_type x{};
  typename decltype(ys)::value_type y{};
  while (true) {
    const bool more_x = xs.step(x), more_y = ys.step(y);
    if (more_x != more_y) throw_value_error("Inputs are not the same length");
    if (!more_x) return;
    f(x, y);
  }
}
}  // namespace detail
template <class P, class Q>
Int sumprod(const P& p, const Q& q) {
  Int total = 0;
  detail::each_pair(p, q, [&](const auto& x, const auto& y) { total += detail::integer(x) * detail::integer(y); });
  return total;
}
// Exact for floats; the sum of no products is the int 0.
template <class P, class Q>
Any sumprod_any(const P& p, const Q& q) {
  Any total = Int(0);
  bool floats = false;
  std::vector<std::pair<Any, Any>> pairs;
  detail::each_pair(p, q, [&](const auto& x, const auto& y) {
    pairs.emplace_back(Any(x), Any(y));
    floats |= pairs.back().first.is_float() || pairs.back().second.is_float();
  });
  if (!floats) {
    for (const auto& [x, y] : pairs) total += x * y;
    return total;
  }
  detail::ExactSum sum;
  double plain = 0.0;
  for (const auto& [x, y] : pairs) {
    const detail::Double2 product = detail::exact_product(detail::real(x), detail::real(y));
    plain += product.hi;
    if (!std::isfinite(plain)) continue;
    sum.add(product.hi);
    sum.add(product.lo);
  }
  return std::isfinite(plain) ? sum.result() : plain;
}

}  // namespace py::math
