// py::Int as a checked 64-bit integer (the default).  Included by int.hpp.
#pragma once

namespace py {

class Int {
 public:
  constexpr Int() noexcept = default;
  template <std::integral T>
  constexpr Int(T v) : v_(static_cast<std::int64_t>(v)) {
    if constexpr (std::unsigned_integral<T> && sizeof(T) >= sizeof(std::int64_t)) {
      if (v > static_cast<T>(std::numeric_limits<std::int64_t>::max())) [[unlikely]] throw_int_overflow();
    }
  }
  static Int parse(std::string_view decimal);  // for literals; ValueError if malformed

  constexpr std::int64_t to_i64() const noexcept { return v_; }
  constexpr bool fits_i64() const noexcept { return true; }
  constexpr explicit operator double() const noexcept { return static_cast<double>(v_); }
  constexpr explicit operator bool() const noexcept { return v_ != 0; }

  friend constexpr Int operator+(Int a, Int b) {
    std::int64_t r = 0;
    if (__builtin_add_overflow(a.v_, b.v_, &r)) [[unlikely]] throw_int_overflow();
    return r;
  }
  friend constexpr Int operator-(Int a, Int b) {
    std::int64_t r = 0;
    if (__builtin_sub_overflow(a.v_, b.v_, &r)) [[unlikely]] throw_int_overflow();
    return r;
  }
  friend constexpr Int operator*(Int a, Int b) {
    std::int64_t r = 0;
    if (__builtin_mul_overflow(a.v_, b.v_, &r)) [[unlikely]] throw_int_overflow();
    return r;
  }
  friend constexpr Int operator-(Int a) { return Int(0) - a; }
  friend constexpr Int operator+(Int a) noexcept { return a; }
  friend constexpr Int operator~(Int a) noexcept { return ~a.v_; }
  friend constexpr Int operator&(Int a, Int b) noexcept { return a.v_ & b.v_; }
  friend constexpr Int operator|(Int a, Int b) noexcept { return a.v_ | b.v_; }
  friend constexpr Int operator^(Int a, Int b) noexcept { return a.v_ ^ b.v_; }

  constexpr Int& operator+=(Int b) { return *this = *this + b; }
  constexpr Int& operator-=(Int b) { return *this = *this - b; }
  constexpr Int& operator*=(Int b) { return *this = *this * b; }
  constexpr Int& operator&=(Int b) noexcept { return *this = *this & b; }
  constexpr Int& operator|=(Int b) noexcept { return *this = *this | b; }
  constexpr Int& operator^=(Int b) noexcept { return *this = *this ^ b; }
  constexpr Int& operator++() { return *this += Int(1); }
  constexpr Int& operator--() { return *this -= Int(1); }

  friend constexpr bool operator==(Int a, Int b) noexcept { return a.v_ == b.v_; }
  friend constexpr bool operator!=(Int a, Int b) noexcept { return a.v_ != b.v_; }
  friend constexpr bool operator<(Int a, Int b) noexcept { return a.v_ < b.v_; }
  friend constexpr bool operator<=(Int a, Int b) noexcept { return a.v_ <= b.v_; }
  friend constexpr bool operator>(Int a, Int b) noexcept { return a.v_ > b.v_; }
  friend constexpr bool operator>=(Int a, Int b) noexcept { return a.v_ >= b.v_; }

 private:
  std::int64_t v_ = 0;
};

constexpr double to_double(Int a) noexcept { return static_cast<double>(a.to_i64()); }
constexpr bool int_eq_double(Int i, double d) noexcept { return i64_eq_double(i.to_i64(), d); }
constexpr bool int_lt_double(Int i, double d) noexcept { return i64_lt_double(i.to_i64(), d); }
constexpr bool double_lt_int(double d, Int i) noexcept { return double_lt_i64(d, i.to_i64()); }
constexpr std::int64_t hash_i64(Int a) noexcept { return hash_int64(a.to_i64()); }

// Quotient rounded toward minus infinity, remainder with the divisor's sign.
constexpr Int floordiv(Int x, Int y) {
  const std::int64_t a = x.to_i64(), b = y.to_i64();
  if (static_cast<std::uint64_t>(b) + 1 <= 1) [[unlikely]] {  // b is 0 or -1
    if (b == 0) throw_zero_division("integer division or modulo by zero");
    return -x;  // checked: -2**63 // -1 overflows
  }
  const std::int64_t q = a / b;
  return q - ((a % b != 0) & ((a ^ b) < 0));
}
constexpr Int mod(Int x, Int y) {
  const std::int64_t a = x.to_i64(), b = y.to_i64();
  if (static_cast<std::uint64_t>(b) + 1 <= 1) [[unlikely]] {
    if (b == 0) throw_zero_division("integer modulo by zero");
    return 0;
  }
  const std::int64_t r = a % b;
  return (r != 0 && (r ^ b) < 0) ? r + b : r;
}
constexpr std::pair<Int, Int> divmod_parts(Int a, Int b) {
  if (b == Int(0)) [[unlikely]] throw_zero_division("integer division or modulo by zero");
  return {floordiv(a, b), mod(a, b)};
}
constexpr double truediv(Int x, Int y) {
  const std::int64_t a = x.to_i64(), b = y.to_i64();
  if (b == 0) [[unlikely]] throw_zero_division("division by zero");
  constexpr std::int64_t kExact = std::int64_t{1} << 53;
  if (a <= kExact && a >= -kExact && b <= kExact && b >= -kExact) [[likely]]
    return static_cast<double>(a) / static_cast<double>(b);
  // One correctly rounded division: 64-bit long double holds both exactly, and
  // rounding its quotient to double again could err only on a tie, which
  // truediv_wide resolves.
  double truediv_wide(std::int64_t, std::int64_t);
  return truediv_wide(a, b);
}
constexpr Int lshift(Int x, Int n) {
  const std::int64_t a = x.to_i64(), s = n.to_i64();
  if (s < 0) [[unlikely]] throw_value_error("negative shift count");
  if (a == 0) return 0;
  if (s >= 64) [[unlikely]] throw_int_overflow();
  const auto r = static_cast<std::int64_t>(static_cast<std::uint64_t>(a) << s);
  if ((r >> s) != a) [[unlikely]] throw_int_overflow();
  return r;
}
constexpr Int rshift(Int x, Int n) {
  const std::int64_t a = x.to_i64(), s = n.to_i64();
  if (s < 0) [[unlikely]] throw_value_error("negative shift count");
  return s >= 64 ? (a < 0 ? -1 : 0) : a >> s;
}
constexpr std::int64_t bit_length(Int x) noexcept {
  const std::int64_t a = x.to_i64();
  return 64 - std::countl_zero(a < 0 ? 0 - static_cast<std::uint64_t>(a) : static_cast<std::uint64_t>(a));
}
constexpr std::int64_t bit_count(Int x) noexcept {
  const std::int64_t a = x.to_i64();
  return std::popcount(a < 0 ? 0 - static_cast<std::uint64_t>(a) : static_cast<std::uint64_t>(a));
}

// a ** n for n >= 0 (ValueError otherwise; `int ** negative` is a float in Python).
constexpr Int ipow(Int base, Int exponent) {
  std::int64_t n = exponent.to_i64();
  if (n < 0) [[unlikely]] throw_value_error("negative exponent in integer power");
  Int result = 1;
  while (true) {
    if (n & 1) result *= base;
    if ((n >>= 1) == 0) return result;
    base *= base;
  }
}
Int modpow(Int base, Int exponent, Int modulus);  // pow(a, n, m)
Int isqrt(Int n);                                 // math.isqrt; ValueError if negative
Int gcd(Int a, Int b);

}  // namespace py
