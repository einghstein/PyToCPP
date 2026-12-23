// py::Int: Python's int.
//
// Two implementations with one interface.  By default Int is a 64-bit integer
// whose operations raise OverflowError instead of wrapping; with PYRT_BIGINT
// it is unlimited (bigint.hpp).  Both:
//   * convert implicitly from C++ integers, never implicitly to or from double;
//   * overload operators so that `x + 1` is Int and `x * 2.0` is double.
//
// Integer functions with Python semantics (both modes):
//   floordiv mod divmod_parts ipow modpow lshift rshift isqrt gcd
//   to_double cmp_double hash_i64 int_digits bit_length bit_count
#pragma once

#include "config.hpp"
#include "object.hpp"

namespace py {

// Exact comparison of a 64-bit integer with a double: Python never rounds the
// integer.  NaN compares unequal and unordered.
constexpr bool i64_eq_double(std::int64_t i, double d) noexcept {
  return static_cast<double>(i) == d && d < 0x1p63 && static_cast<std::int64_t>(d) == i;
}
constexpr bool i64_lt_double(std::int64_t i, double d) noexcept {
  if (!(d > -0x1p63)) return false;  // also NaN; no int64 is below -2**63
  if (d >= 0x1p63) return true;
  const auto t = static_cast<std::int64_t>(d);  // truncates toward zero
  return i != t ? i < t : static_cast<double>(t) < d;
}
constexpr bool double_lt_i64(double d, std::int64_t i) noexcept {
  if (!(d < 0x1p63)) return false;
  if (d < -0x1p63) return true;
  const auto t = static_cast<std::int64_t>(d);
  return i != t ? t < i : d < static_cast<double>(t);
}

// CPython's numeric hash: the value modulo the Mersenne prime 2**61 - 1.
inline constexpr std::uint64_t kHashModulus = (std::uint64_t{1} << 61) - 1;
constexpr std::int64_t hash_int64(std::int64_t v) noexcept {
  const std::uint64_t mag = v < 0 ? 0 - static_cast<std::uint64_t>(v) : static_cast<std::uint64_t>(v);
  const auto h = static_cast<std::int64_t>(mag % kHashModulus);
  const std::int64_t s = v < 0 ? -h : h;
  return s == -1 ? -2 : s;
}

}  // namespace py

#ifdef PYRT_BIGINT
#include "bigint.hpp"
#else
#include "int_checked.hpp"
#endif

namespace py {

// ---- Operators mixing Int with C++ numbers ---------------------------------
// Templates, so that they are exact matches and never compete with each other.

#define PYRT_INT_ARITH(op)                                                       \
  template <CInt T>                                                              \
  constexpr Int operator op(const Int& a, T b) { return a op Int(b); }           \
  template <CInt T>                                                              \
  constexpr Int operator op(T a, const Int& b) { return Int(a) op b; }           \
  template <CFloat T>                                                            \
  constexpr double operator op(const Int& a, T b) { return to_double(a) op static_cast<double>(b); } \
  template <CFloat T>                                                            \
  constexpr double operator op(T a, const Int& b) { return static_cast<double>(a) op to_double(b); }
PYRT_INT_ARITH(+)
PYRT_INT_ARITH(-)
PYRT_INT_ARITH(*)
#undef PYRT_INT_ARITH

#define PYRT_INT_BITOP(op)                                             \
  template <CInt T>                                                    \
  constexpr Int operator op(const Int& a, T b) { return a op Int(b); } \
  template <CInt T>                                                    \
  constexpr Int operator op(T a, const Int& b) { return Int(a) op b; }
PYRT_INT_BITOP(&)
PYRT_INT_BITOP(|)
PYRT_INT_BITOP(^)
#undef PYRT_INT_BITOP

#define PYRT_INT_COMPARE(op, with_double, double_with)                               \
  template <CInt T>                                                                  \
  constexpr bool operator op(const Int& a, T b) { return a op Int(b); }              \
  template <CInt T>                                                                  \
  constexpr bool operator op(T a, const Int& b) { return Int(a) op b; }              \
  template <CFloat T>                                                                \
  constexpr bool operator op(const Int& a, T b) { return with_double; }              \
  template <CFloat T>                                                                \
  constexpr bool operator op(T a, const Int& b) { return double_with; }
PYRT_INT_COMPARE(==, int_eq_double(a, b), int_eq_double(b, a))
PYRT_INT_COMPARE(!=, !int_eq_double(a, b), !int_eq_double(b, a))
PYRT_INT_COMPARE(<, int_lt_double(a, b), double_lt_int(a, b))
PYRT_INT_COMPARE(>, double_lt_int(b, a), int_lt_double(b, a))
PYRT_INT_COMPARE(<=, int_lt_double(a, b) || int_eq_double(a, b), double_lt_int(a, b) || int_eq_double(b, a))
PYRT_INT_COMPARE(>=, double_lt_int(b, a) || int_eq_double(a, b), int_lt_double(b, a) || int_eq_double(b, a))
#undef PYRT_INT_COMPARE

// ---- double with Python's semantics ----------------------------------------
// (ZeroDivisionError texts differ between the operators, as in CPython.)
inline double float_mod_raw(double a, double b) {
  double r = std::fmod(a, b);
  if (r != 0.0) {
    if ((b < 0) != (r < 0)) r += b;
  } else {
    r = std::copysign(0.0, b);  // the result has the sign of the divisor
  }
  return r;
}
inline double floordiv(double a, double b) {
  if (b == 0.0) [[unlikely]] throw_zero_division("float floor division by zero");
  const double m = std::fmod(a, b);
  double div = (a - m) / b;
  if (m != 0.0 && (b < 0) != (m < 0)) div -= 1.0;
  if (div == 0.0) return std::copysign(0.0, a / b);
  const double f = std::floor(div);
  return div - f > 0.5 ? f + 1.0 : f;
}
inline double mod(double a, double b) {
  if (b == 0.0) [[unlikely]] throw_zero_division("float modulo by zero");
  return float_mod_raw(a, b);
}
inline double truediv(double a, double b) {
  if (b == 0.0) [[unlikely]] throw_zero_division("float division by zero");
  return a / b;
}
double float_pow(double a, double b);        // ** ; raises like CPython

// ---- Conversions between int, float and text (int_impl.hpp) ----------------
Int float_to_int(double d);                  // int(d): truncates; ValueError/OverflowError
Int float_floor(double d);                   // math.floor
Int float_ceil(double d);                    // math.ceil
std::string float_repr(double d);            // identical to Python's repr
std::string int_to_base(const Int& v, int base, bool upper = false);  // no prefix
void append_int(std::string& out, const Int& v);
double round_float(double d, std::int64_t ndigits);   // round(d, n)
Int round_float(double d);                   // round(d), half to even
Int round_int(const Int& v, const Int& ndigits);      // round(1234, -2)

}  // namespace py
