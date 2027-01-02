// Conversions between int, float and text, and the larger integer functions.
#pragma once

#include "exceptions_impl.hpp"

namespace py {

namespace detail {

__extension__ typedef unsigned __int128 u128;

// Shortest decimal digits that read back as d (finite, not zero), like
// Python's repr: d = 0.d1d2d3... * 10**point.
struct Decimal {
  char digits[24];
  int count = 0;
  int point = 0;
};
inline Decimal shortest_decimal(double d) {
  char buf[40];
  const auto end = std::to_chars(buf, buf + sizeof buf, std::fabs(d), std::chars_format::scientific).ptr;
  Decimal r;
  const char* p = buf;
  for (; p != end && *p != 'e'; ++p)
    if (*p != '.') r.digits[r.count++] = *p;
  ++p;  // 'e'
  if (*p == '+') ++p;
  std::from_chars(p, end, r.point);
  ++r.point;
  while (r.count > 1 && r.digits[r.count - 1] == '0') --r.count;
  return r;
}

inline void append_exponent(std::string& out, int e, char letter = 'e') {
  out += letter;
  out += e < 0 ? '-' : '+';
  const int a = std::abs(e);
  if (a < 10) out += '0';
  out += std::to_string(a);
}

inline bool is_ascii_space(char c) { return c == ' ' || (c >= '\t' && c <= '\r') || (c >= '\x1c' && c <= '\x1f'); }
inline std::string_view trim_ascii(std::string_view s) {
  while (!s.empty() && is_ascii_space(s.front())) s.remove_prefix(1);
  while (!s.empty() && is_ascii_space(s.back())) s.remove_suffix(1);
  return s;
}
inline int digit_value(char c) {
  if (c >= '0' && c <= '9') return c - '0';
  if (c >= 'a' && c <= 'z') return c - 'a' + 10;
  if (c >= 'A' && c <= 'Z') return c - 'A' + 10;
  return 99;
}

}  // namespace detail

inline std::string float_repr(double d) {
  if (std::isnan(d)) return "nan";
  if (std::isinf(d)) return d < 0 ? "-inf" : "inf";
  std::string out;
  if (std::signbit(d)) out += '-';
  if (d == 0) return out + "0.0";
  const auto n = detail::shortest_decimal(d);
  const std::string_view digits(n.digits, static_cast<std::size_t>(n.count));
  if (n.point > 16 || n.point <= -4) {
    out += digits[0];
    if (n.count > 1) (out += '.') += digits.substr(1);
    detail::append_exponent(out, n.point - 1);
  } else if (n.point <= 0) {
    out += "0.";
    out.append(static_cast<std::size_t>(-n.point), '0') += digits;
  } else if (n.count <= n.point) {
    out += digits;
    out.append(static_cast<std::size_t>(n.point - n.count), '0') += ".0";
  } else {
    const auto p = static_cast<std::size_t>(n.point);
    ((out += digits.substr(0, p)) += '.') += digits.substr(p);
  }
  return out;
}

inline double float_pow(double a, double b) {
  if (a == 0.0 && b < 0.0) throw_zero_division("0.0 cannot be raised to a negative power");
  if (a < 0.0 && std::isfinite(a) && std::isfinite(b) && b != std::floor(b))
    throw_value_error("negative number cannot be raised to a fractional power (complex numbers are not supported)");
  const double r = std::pow(a, b);
  if (std::isinf(r) && std::isfinite(a) && std::isfinite(b))
    throw_new<OverflowError>(34, "Numerical result out of range");
  return r;
}

// |d| * 10^n as a whole number: exact, and half to even, as Python and the C library round.
// False if it takes more than quick arithmetic.
inline bool scaled_exactly(double d, std::int64_t n, std::uint64_t& out) {
  static constexpr std::uint64_t kTens[] = {1, 10, 100, 1000, 10000, 100000, 1000000, 10000000, 100000000, 1000000000};
  d = std::fabs(d);
  if (n < 0 || n > 9 || !(d < 1e9)) return false;
  const auto bits = std::bit_cast<std::uint64_t>(d);
  const int exponent = static_cast<int>(bits >> 52);
  const int shift = 1075 - exponent;  // d = part / 2^shift; at least 23, for d < 1e9
  if (d == 0) return out = 0, true;
  if (shift > 120) return false;
  using Wide = unsigned __int128;
  const Wide part = Wide{(bits & ((std::uint64_t{1} << 52) - 1)) | std::uint64_t{1} << 52} * kTens[n];  // below 2^83
  const Wide rest = part & ((Wide{1} << shift) - 1), half = Wide{1} << (shift - 1);
  out = static_cast<std::uint64_t>(part >> shift);
  if (rest > half || (rest == half && (out & 1))) ++out;
  return true;
}
inline double round_float(double d, std::int64_t n) {
  if (std::uint64_t whole; scaled_exactly(d, n, whole) && whole <= std::uint64_t{1} << 53) {
    static constexpr double kTens[] = {1, 1e1, 1e2, 1e3, 1e4, 1e5, 1e6, 1e7, 1e8, 1e9};
    return std::copysign(static_cast<double>(whole) / kTens[n], d);  // both exact: the nearest double
  }
  if (!std::isfinite(d) || d == 0.0 || n > 323) return d;
  if (n < -308) return 0.0 * d;
  // printf rounds the exact binary value half to even, as CPython's dtoa does.
  char buf[700];
  if (n >= 0) {
    std::snprintf(buf, sizeof buf, "%.*f", static_cast<int>(n), d);
  } else {
    std::snprintf(buf, sizeof buf, "%.30e", d);
    const int precision = std::atoi(std::strchr(buf, 'e') + 1) + static_cast<int>(n);
    if (precision < -1) return std::copysign(0.0, d);
    if (precision == -1) {  // below one unit: 0 or 10**-n
      const double unit = std::pow(10.0, static_cast<double>(-n));
      return std::copysign(std::fabs(d) > unit / 2 ? unit : 0.0, d);
    }
    std::snprintf(buf, sizeof buf, "%.*e", precision, d);
  }
  const double r = std::strtod(buf, nullptr);
  if (std::isinf(r)) throw_overflow_error("rounded value too large to represent");
  return r;
}
inline Int round_float(double d) { return float_to_int(std::nearbyint(d)); }
inline Int float_floor(double d) { return float_to_int(std::floor(d)); }
inline Int float_ceil(double d) { return float_to_int(std::ceil(d)); }

inline double parse_float(std::string_view text) {
  const auto bad = [&]() { throw_value_error("could not convert string to float: " + Str(text).quoted().to_std()); };
  std::string_view s = detail::trim_ascii(text);
  bool negative = false;
  if (!s.empty() && (s[0] == '+' || s[0] == '-')) {
    negative = s[0] == '-';
    s.remove_prefix(1);
  }
  std::string clean;  // lower case, without the underscores between digits
  const auto digit = [&](std::size_t i) { return i < s.size() && s[i] >= '0' && s[i] <= '9'; };
  for (std::size_t i = 0; i < s.size(); ++i) {
    if (s[i] == '_') {
      if (i == 0 || !digit(i - 1) || !digit(i + 1)) bad();
      continue;
    }
    clean += s[i] >= 'A' && s[i] <= 'Z' ? static_cast<char>(s[i] + 32) : s[i];
  }
  double r = 0;
  if (clean == "inf" || clean == "infinity") {
    r = std::numeric_limits<double>::infinity();
  } else if (clean == "nan") {
    r = std::numeric_limits<double>::quiet_NaN();
  } else {
    if (clean.empty() || !(clean[0] == '.' || (clean[0] >= '0' && clean[0] <= '9'))) bad();
    const auto [end, error] = std::from_chars(clean.data(), clean.data() + clean.size(), r);
    if (end != clean.data() + clean.size() || error == std::errc::invalid_argument) bad();
    if (error == std::errc::result_out_of_range) r = std::strtod(clean.c_str(), nullptr);  // inf or 0
  }
  return negative ? -r : r;
}

namespace detail {
// The digits of an integer literal, checked and without sign, prefix and
// underscores.  Sets base when it was 0.  Empty if malformed.
inline std::string integer_digits(std::string_view s, std::int64_t& base, bool& negative) {
  s = trim_ascii(s);
  negative = !s.empty() && s[0] == '-';
  if (!s.empty() && (s[0] == '+' || s[0] == '-')) s.remove_prefix(1);
  bool prefixed = false;
  if (s.size() > 1 && s[0] == '0') {
    const char c = static_cast<char>(s[1] | 0x20);
    const std::int64_t b = c == 'x' ? 16 : c == 'o' ? 8 : c == 'b' ? 2 : 0;
    if (b && (base == 0 || base == b)) {
      base = b;
      s.remove_prefix(2);
      prefixed = true;
    }
  }
  const bool literal = base == 0;  // like source code: no leading zeros
  if (literal) base = 10;
  std::string digits;
  char previous = prefixed ? '0' : '_';
  for (const char c : s) {
    if (c == '_' ? previous == '_' : digit_value(c) >= base) return {};
    if (c != '_') digits += c;
    previous = c;
  }
  if (previous == '_') return {};
  if (literal && digits.size() > 1 && digits[0] == '0' && digits.find_first_not_of('0') != std::string::npos) return {};
  return digits;
}
Int int_from_digits(const std::string& digits, int base, bool negative);
}  // namespace detail

inline Int parse_int(std::string_view text, std::int64_t base) {
  if (base != 0 && (base < 2 || base > 36)) throw_value_error("int() base must be >= 2 and <= 36, or 0");
  bool negative = false;
  std::int64_t b = base;
  const std::string digits = detail::integer_digits(text, b, negative);
  if (digits.empty())
    throw_value_error("invalid literal for int() with base " + std::to_string(base) + ": " + Str(text).quoted().to_std());
  return detail::int_from_digits(digits, static_cast<int>(b), negative);
}
inline Int Int::parse(std::string_view decimal) { return parse_int(decimal, 0); }

inline Int round_int(const Int& v, const Int& ndigits) {
  if (ndigits >= 0 || v == 0) return v;
  if (ndigits < -20 && v.fits_i64()) return 0;
  if (-ndigits > bit_length(v)) return 0;  // 10**n > 2 * |v|
#ifndef PYRT_BIGINT
  if (ndigits < -18) {  // 10**19 does not fit; at -19 a large value rounds to it
    if (ndigits == -19 && (v > 5000000000000000000 || v < -5000000000000000000)) throw_int_overflow();
    return 0;
  }
#endif
  const Int unit = ipow(10, -ndigits);
  const Int rest = mod(v, unit);
  const Int down = v - rest;
  const Int twice = rest + rest;
  const bool up = twice > unit || (twice == unit && (floordiv(down, unit) & 1) != 0);
  return up ? down + unit : down;
}

#ifndef PYRT_BIGINT  // the unlimited versions are in bigint.hpp

inline Int float_to_int(double d) {
  if (!(d < 0x1p63 && d >= -0x1p63)) [[unlikely]] {
    if (std::isnan(d)) throw_value_error("cannot convert float NaN to integer");
    if (std::isinf(d)) throw_overflow_error("cannot convert float infinity to integer");
    throw_int_overflow();
  }
  return static_cast<std::int64_t>(d);
}
inline void append_int(std::string& out, const Int& v) {
  char buf[24];
  out.append(buf, std::to_chars(buf, buf + sizeof buf, v.to_i64()).ptr);
}
inline std::string int_to_base(const Int& v, int base, bool upper) {
  char buf[72];
  char* end = std::to_chars(buf, buf + sizeof buf, v.to_i64(), base).ptr;
  if (upper)
    for (char* p = buf; p != end; ++p)
      if (*p >= 'a') *p = static_cast<char>(*p - 32);
  return std::string(buf, end);
}
inline Int detail::int_from_digits(const std::string& digits, int base, bool negative) {
  std::int64_t v = 0;  // accumulated negatively: that range is larger by one
  for (const char c : digits)
    if (__builtin_mul_overflow(v, base, &v) || __builtin_sub_overflow(v, digit_value(c), &v)) throw_int_overflow();
  if (!negative && v == std::numeric_limits<std::int64_t>::min()) throw_int_overflow();
  return negative ? v : -v;
}
// a / b correctly rounded when the operands exceed 53 bits.
PYRT_COLD inline double truediv_wide(std::int64_t a, std::int64_t b) {
  const auto magnitude = [](std::int64_t v) { return v < 0 ? 0 - static_cast<std::uint64_t>(v) : static_cast<std::uint64_t>(v); };
  const std::uint64_t x = magnitude(a), y = magnitude(b);
  if (x == 0) return 0.0 * static_cast<double>(b);
  // A quotient of at least 55 bits, its last bit set if anything was cut off.
  const int shift = std::max(0, 55 + std::countl_zero(x) - std::countl_zero(y));
  const detail::u128 n = static_cast<detail::u128>(x) << shift;
  const detail::u128 q = n / y | (n % y != 0);
  const double r = std::ldexp(static_cast<double>(q), -shift);
  return (a < 0) != (b < 0) ? -r : r;
}
inline Int gcd(Int a, Int b) {
  const auto magnitude = [](std::int64_t v) { return v < 0 ? 0 - static_cast<std::uint64_t>(v) : static_cast<std::uint64_t>(v); };
  std::uint64_t x = magnitude(a.to_i64()), y = magnitude(b.to_i64());
  while (y != 0) x = std::exchange(y, x % y);
  return x;
}
inline Int isqrt(Int n) {
  const std::int64_t v = n.to_i64();
  if (v < 0) throw_value_error("isqrt() argument must be nonnegative");
  auto r = static_cast<std::uint64_t>(std::sqrt(static_cast<double>(v)));
  while (r * r > static_cast<std::uint64_t>(v)) --r;
  while ((r + 1) * (r + 1) <= static_cast<std::uint64_t>(v)) ++r;
  return r;
}
inline Int modpow(Int base, Int exponent, Int modulus) {
  const std::int64_t m = modulus.to_i64();
  if (m == 0) throw_value_error("pow() 3rd argument cannot be 0");
  const std::uint64_t um = m < 0 ? 0 - static_cast<std::uint64_t>(m) : static_cast<std::uint64_t>(m);
  if (um == 1) return 0;
  const auto reduce = [&](std::int64_t v) {
    const std::uint64_t r = (v < 0 ? 0 - static_cast<std::uint64_t>(v) : static_cast<std::uint64_t>(v)) % um;
    return v < 0 && r ? um - r : r;
  };
  std::uint64_t b = reduce(base.to_i64());
  std::int64_t e = exponent.to_i64();
  if (e < 0) {  // extended Euclid: b * inverse = 1 (mod m)
    __extension__ typedef __int128 i128;
    i128 r0 = um, r1 = b, t0 = 0, t1 = 1;
    while (r1 != 0) {
      const i128 q = r0 / r1;
      r0 = std::exchange(r1, r0 - q * r1);
      t0 = std::exchange(t1, t0 - q * t1);
    }
    if (r0 != 1) throw_value_error("base is not invertible for the given modulus");
    b = static_cast<std::uint64_t>(t0 < 0 ? t0 + um : t0);
    e = (-Int(e)).to_i64();
  }
  std::uint64_t r = 1;
  for (auto n = static_cast<std::uint64_t>(e); n; n >>= 1) {
    if (n & 1) r = static_cast<std::uint64_t>(static_cast<detail::u128>(r) * b % um);
    b = static_cast<std::uint64_t>(static_cast<detail::u128>(b) * b % um);
  }
  if (m < 0 && r != 0) return -Int(um - r);
  return r;
}

#endif

// ---- Methods of int and float ------------------------------------------------
inline Tuple<Int, Int> int_as_integer_ratio(const Int& x) { return Tuple<Int, Int>(x, Int(1)); }
inline Tuple<Int, Int> float_as_integer_ratio(double x) {
  if (std::isnan(x)) throw_value_error("cannot convert NaN to integer ratio");
  if (std::isinf(x)) throw_overflow_error("cannot convert Infinity to integer ratio");
  int e = 0;
  double m = std::frexp(x, &e);
  for (int i = 0; i < 300 && m != std::floor(m); ++i) {
    m *= 2;
    --e;
  }
  const Int n = float_to_int(m);
  return e > 0 ? Tuple<Int, Int>(lshift(n, Int(e)), Int(1)) : Tuple<Int, Int>(n, lshift(Int(1), Int(-e)));
}
inline Str float_hex(double x) {
  if (!std::isfinite(x)) return float_repr(x);
  if (x == 0) return std::signbit(x) ? "-0x0.0p+0" : "0x0.0p+0";
  int e = 0;
  double m = std::frexp(std::fabs(x), &e) * 2;
  --e;
  if (e < -1022) {  // subnormal: 0x0.xxxp-1022
    m = std::ldexp(m, e + 1022);
    e = -1022;
  }
  const auto fraction = static_cast<unsigned long long>((m - std::floor(m)) * 0x1p52);
  char buf[48];
  std::snprintf(buf, sizeof buf, "%s0x%d.%013llxp%+d", x < 0 ? "-" : "", static_cast<int>(m), fraction, e);
  return Str(buf);
}
inline double float_fromhex(const Str& s) {
  const std::string t(detail::trim_ascii(s.view()));
  const char* p = t.c_str();
  if (*p == '+' || *p == '-') ++p;
  std::string number(t.c_str(), p);
  if (*p != 'i' && *p != 'I' && *p != 'n' && *p != 'N' && !(p[0] == '0' && (p[1] | 0x20) == 'x')) number += "0x";
  number += p;
  char* end = nullptr;
  const double r = std::strtod(number.c_str(), &end);
  if (t.empty() || *end) throw_value_error("invalid hexadecimal floating-point string");
  return r;
}

}  // namespace py
