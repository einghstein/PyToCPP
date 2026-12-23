// py::Int without a size limit (PYRT_BIGINT, `--bigint`).  Included by int.hpp.
//
// A value that fits int64 is stored inline (p_ == nullptr, value in v_);
// anything larger is a shared immutable magnitude (p_) with its sign in v_
// (+1 or -1).  Every result is normalised, so the form of a value is unique.
// Reference counts are not atomic (like the rest of the runtime).
#pragma once

#include <numeric>

namespace py {

class Int;

namespace detail {

__extension__ typedef unsigned __int128 big_u128;
using Limbs = std::vector<std::uint64_t>;  // little endian

struct BigMag {
  std::size_t refs;
  Limbs d;  // no leading zero limbs
};

struct BigAccess;

}  // namespace detail

class Int {
 public:
  constexpr Int() noexcept = default;
  template <std::integral T>
  constexpr Int(T v) : v_(static_cast<std::int64_t>(v)) {
    if constexpr (std::unsigned_integral<T> && sizeof(T) >= sizeof(std::int64_t)) {
      if (v > static_cast<T>(std::numeric_limits<std::int64_t>::max())) [[unlikely]] {
        v_ = 1;
        p_ = new detail::BigMag{1, detail::Limbs{static_cast<std::uint64_t>(v)}};
      }
    }
  }
  constexpr Int(const Int& o) noexcept : v_(o.v_), p_(o.p_) {
    if (p_) [[unlikely]] ++p_->refs;
  }
  constexpr Int(Int&& o) noexcept : v_(o.v_), p_(o.p_) {
    o.v_ = 0;
    o.p_ = nullptr;
  }
  constexpr Int& operator=(const Int& o) noexcept {
    if (o.p_) ++o.p_->refs;
    release();
    v_ = o.v_;
    p_ = o.p_;
    return *this;
  }
  constexpr Int& operator=(Int&& o) noexcept {
    std::swap(v_, o.v_);
    std::swap(p_, o.p_);
    return *this;
  }
  constexpr ~Int() { release(); }
  static Int parse(std::string_view decimal);  // for literals; ValueError if malformed

  std::int64_t to_i64() const {
    if (p_) [[unlikely]] throw_overflow_error("Python int too large to convert to C ssize_t");
    return v_;
  }
  bool fits_i64() const noexcept { return !p_; }
  explicit operator double() const;
  explicit operator bool() const noexcept { return p_ || v_ != 0; }

  friend Int operator+(const Int& a, const Int& b) {
    std::int64_t r = 0;
    if (!a.p_ && !b.p_ && !__builtin_add_overflow(a.v_, b.v_, &r)) [[likely]] return r;
    return add_big(a, b, false);
  }
  friend Int operator-(const Int& a, const Int& b) {
    std::int64_t r = 0;
    if (!a.p_ && !b.p_ && !__builtin_sub_overflow(a.v_, b.v_, &r)) [[likely]] return r;
    return add_big(a, b, true);
  }
  friend Int operator*(const Int& a, const Int& b) {
    std::int64_t r = 0;
    if (!a.p_ && !b.p_ && !__builtin_mul_overflow(a.v_, b.v_, &r)) [[likely]] return r;
    return mul_big(a, b);
  }
  friend Int operator-(const Int& a) { return Int(0) - a; }
  friend Int operator+(const Int& a) noexcept { return a; }
  friend Int operator~(const Int& a) {
    if (!a.p_) [[likely]] return ~a.v_;
    return -a - Int(1);
  }
  friend Int operator&(const Int& a, const Int& b) {
    if (!a.p_ && !b.p_) [[likely]] return a.v_ & b.v_;
    return bit_big(a, b, '&');
  }
  friend Int operator|(const Int& a, const Int& b) {
    if (!a.p_ && !b.p_) [[likely]] return a.v_ | b.v_;
    return bit_big(a, b, '|');
  }
  friend Int operator^(const Int& a, const Int& b) {
    if (!a.p_ && !b.p_) [[likely]] return a.v_ ^ b.v_;
    return bit_big(a, b, '^');
  }

  Int& operator+=(const Int& b) {
    std::int64_t r = 0;
    if (!p_ && !b.p_ && !__builtin_add_overflow(v_, b.v_, &r)) [[likely]] {
      v_ = r;
      return *this;
    }
    return *this = add_big(*this, b, false);
  }
  Int& operator-=(const Int& b) { return *this = *this - b; }
  Int& operator*=(const Int& b) { return *this = *this * b; }
  Int& operator&=(const Int& b) { return *this = *this & b; }
  Int& operator|=(const Int& b) { return *this = *this | b; }
  Int& operator^=(const Int& b) { return *this = *this ^ b; }
  Int& operator++() { return *this += Int(1); }
  Int& operator--() { return *this -= Int(1); }

  friend bool operator==(const Int& a, const Int& b) noexcept {
    if (!a.p_ && !b.p_) [[likely]] return a.v_ == b.v_;
    return compare_big(a, b) == 0;
  }
  friend bool operator!=(const Int& a, const Int& b) noexcept { return !(a == b); }
  friend bool operator<(const Int& a, const Int& b) noexcept {
    if (!a.p_ && !b.p_) [[likely]] return a.v_ < b.v_;
    return compare_big(a, b) < 0;
  }
  friend bool operator>(const Int& a, const Int& b) noexcept { return b < a; }
  friend bool operator<=(const Int& a, const Int& b) noexcept { return !(b < a); }
  friend bool operator>=(const Int& a, const Int& b) noexcept { return !(a < b); }

 private:
  friend struct detail::BigAccess;
  constexpr void release() noexcept {
    if (p_) [[unlikely]] drop(p_);
  }
  PYRT_COLD static void drop(detail::BigMag* p) noexcept {
    if (--p->refs == 0) delete p;
  }
  static Int add_big(const Int& a, const Int& b, bool subtract);
  static Int mul_big(const Int& a, const Int& b);
  static Int bit_big(const Int& a, const Int& b, char op);
  static int compare_big(const Int& a, const Int& b) noexcept;

  std::int64_t v_ = 0;
  detail::BigMag* p_ = nullptr;
};
static_assert(sizeof(Int) <= 16);

namespace detail {

inline std::uint64_t magnitude64(std::int64_t v) noexcept {
  return v < 0 ? 0 - static_cast<std::uint64_t>(v) : static_cast<std::uint64_t>(v);
}

// Sign and magnitude of an Int of either form, without allocating.
struct BigView {
  const std::uint64_t* d;
  std::size_t n;
  bool neg;
  std::uint64_t small;
  explicit BigView(const Int& x) noexcept;
  BigView(const BigView&) = delete;
  BigView& operator=(const BigView&) = delete;
  std::int64_t bits() const noexcept {
    return n ? static_cast<std::int64_t>(n) * 64 - std::countl_zero(d[n - 1]) : 0;
  }
};

struct BigAccess {
  static const BigMag* mag(const Int& x) noexcept { return x.p_; }
  static std::int64_t raw(const Int& x) noexcept { return x.v_; }
  // The normalised Int with this sign and magnitude.
  static Int make(Limbs&& d, bool neg) {
    while (!d.empty() && d.back() == 0) d.pop_back();
    if (d.empty()) return Int();
    if (d.size() == 1) {
      const std::uint64_t m = d[0];
      if (m < (std::uint64_t{1} << 63)) return neg ? -static_cast<std::int64_t>(m) : static_cast<std::int64_t>(m);
      if (neg && m == (std::uint64_t{1} << 63)) return std::numeric_limits<std::int64_t>::min();
    }
    Int r;
    r.p_ = new BigMag{1, std::move(d)};
    r.v_ = neg ? -1 : 1;
    return r;
  }
};

inline BigView::BigView(const Int& x) noexcept {
  const std::int64_t v = BigAccess::raw(x);
  if (const BigMag* p = BigAccess::mag(x)) {
    d = p->d.data();
    n = p->d.size();
    neg = v < 0;
    small = 0;
  } else {
    small = magnitude64(v);
    d = &small;
    n = small != 0;
    neg = v < 0;
  }
}

// ---- Magnitude arithmetic ---------------------------------------------------
inline int mag_compare(const std::uint64_t* a, std::size_t na, const std::uint64_t* b, std::size_t nb) noexcept {
  if (na != nb) return na < nb ? -1 : 1;
  while (na--)
    if (a[na] != b[na]) return a[na] < b[na] ? -1 : 1;
  return 0;
}
// r[0..] += a[0..na); the carry must not run past the end of r.
inline void mag_add_into(std::uint64_t* r, const std::uint64_t* a, std::size_t na) noexcept {
  std::uint64_t carry = 0;
  std::size_t i = 0;
  for (; i < na; ++i) {
    const big_u128 s = static_cast<big_u128>(r[i]) + a[i] + carry;
    r[i] = static_cast<std::uint64_t>(s);
    carry = static_cast<std::uint64_t>(s >> 64);
  }
  for (; carry; ++i) carry = ++r[i] == 0;
}
// r[0..] -= a[0..na); r must not be smaller than a.
inline void mag_sub_into(std::uint64_t* r, const std::uint64_t* a, std::size_t na) noexcept {
  std::uint64_t borrow = 0;
  std::size_t i = 0;
  for (; i < na; ++i) {
    const std::uint64_t x = r[i], y = a[i];
    r[i] = x - y - borrow;
    borrow = x < y || (x == y && borrow);
  }
  for (; borrow; ++i) borrow = r[i]-- == 0;
}
inline Limbs mag_add(const std::uint64_t* a, std::size_t na, const std::uint64_t* b, std::size_t nb) {
  if (na < nb) {
    std::swap(a, b);
    std::swap(na, nb);
  }
  Limbs r(na + 1);
  std::copy(a, a + na, r.begin());
  mag_add_into(r.data(), b, nb);
  return r;
}
inline void mag_trim(Limbs& a) noexcept {
  while (!a.empty() && a.back() == 0) a.pop_back();
}

inline constexpr std::size_t kKaratsuba = 40;  // limbs

// r += a * b, where r has na + nb limbs and is zero.
inline void mag_mul(const std::uint64_t* a, std::size_t na, const std::uint64_t* b, std::size_t nb, std::uint64_t* r) {
  if (na < nb) {
    std::swap(a, b);
    std::swap(na, nb);
  }
  if (nb < kKaratsuba) {
    for (std::size_t j = 0; j < nb; ++j) {
      std::uint64_t carry = 0;
      for (std::size_t i = 0; i < na; ++i) {
        const big_u128 t = static_cast<big_u128>(a[i]) * b[j] + r[i + j] + carry;
        r[i + j] = static_cast<std::uint64_t>(t);
        carry = static_cast<std::uint64_t>(t >> 64);
      }
      r[j + na] = carry;
    }
    return;
  }
  if (na >= 2 * nb) {  // unbalanced: in pieces of nb limbs
    for (std::size_t at = 0; at < na; at += nb) {
      const std::size_t len = std::min(nb, na - at);
      Limbs t(len + nb);
      mag_mul(a + at, len, b, nb, t.data());
      mag_trim(t);
      mag_add_into(r + at, t.data(), t.size());
    }
    return;
  }
  const std::size_t h = na / 2;  // < nb
  mag_mul(a, h, b, h, r);
  mag_mul(a + h, na - h, b + h, nb - h, r + 2 * h);
  const Limbs sa = mag_add(a, h, a + h, na - h), sb = mag_add(b, h, b + h, nb - h);
  Limbs mid(sa.size() + sb.size());
  mag_mul(sa.data(), sa.size(), sb.data(), sb.size(), mid.data());
  mag_sub_into(mid.data(), r, 2 * h);
  mag_sub_into(mid.data(), r + 2 * h, na + nb - 2 * h);
  mag_trim(mid);
  mag_add_into(r + h, mid.data(), mid.size());
}

// a << s as a magnitude.
inline Limbs mag_shl(const std::uint64_t* a, std::size_t n, std::size_t s) {
  if (!n) return {};
  const std::size_t words = s / 64;
  const unsigned bits = s % 64;
  Limbs r(n + words + 1);
  for (std::size_t i = 0; i < n; ++i) {
    r[i + words] |= a[i] << bits;
    if (bits) r[i + words + 1] = a[i] >> (64 - bits);
  }
  mag_trim(r);
  return r;
}
// a >> s; *lost is set if a one bit was shifted out.
inline Limbs mag_shr(const std::uint64_t* a, std::size_t n, std::size_t s, bool* lost = nullptr) {
  const std::size_t words = s / 64;
  const unsigned bits = s % 64;
  if (lost) {
    *lost = false;
    for (std::size_t i = 0; i < std::min(words, n); ++i) *lost |= a[i] != 0;
    if (words < n && bits) *lost |= (a[words] << (64 - bits)) != 0;
  }
  if (words >= n) return {};
  Limbs r(n - words);
  for (std::size_t i = words; i < n; ++i) {
    r[i - words] = a[i] >> bits;
    if (bits && i + 1 < n) r[i - words] |= a[i + 1] << (64 - bits);
  }
  mag_trim(r);
  return r;
}

// Truncating division, b != 0 (Knuth, volume 2, algorithm D).
inline void mag_divmod(const std::uint64_t* a, std::size_t na, const std::uint64_t* b, std::size_t nb, Limbs& q, Limbs& r) {
  if (mag_compare(a, na, b, nb) < 0) {
    q.clear();
    r.assign(a, a + na);
    return;
  }
  if (nb == 1) {
    q.assign(na, 0);
    std::uint64_t rem = 0;
    for (std::size_t i = na; i--;) {
      const big_u128 cur = static_cast<big_u128>(rem) << 64 | a[i];
      q[i] = static_cast<std::uint64_t>(cur / b[0]);
      rem = static_cast<std::uint64_t>(cur % b[0]);
    }
    mag_trim(q);
    r.assign(1, rem);
    mag_trim(r);
    return;
  }
  const auto s = static_cast<std::size_t>(std::countl_zero(b[nb - 1]));
  const Limbs v = mag_shl(b, nb, s);
  Limbs u = mag_shl(a, na, s);
  u.resize(na + 1);
  const std::uint64_t v1 = v[nb - 1], v2 = v[nb - 2];
  q.assign(na - nb + 1, 0);
  for (std::size_t j = na - nb + 1; j--;) {
    const big_u128 num = static_cast<big_u128>(u[j + nb]) << 64 | u[j + nb - 1];
    big_u128 qhat = u[j + nb] >= v1 ? ~std::uint64_t{0} : num / v1;
    big_u128 rhat = num - qhat * v1;
    while (!(rhat >> 64) && qhat * v2 > (rhat << 64 | u[j + nb - 2])) {
      --qhat;
      rhat += v1;
    }
    const auto digit = static_cast<std::uint64_t>(qhat);
    std::uint64_t carry = 0, borrow = 0;
    for (std::size_t i = 0; i < nb; ++i) {
      const big_u128 p = static_cast<big_u128>(digit) * v[i] + carry;
      carry = static_cast<std::uint64_t>(p >> 64);
      const std::uint64_t x = u[j + i], y = static_cast<std::uint64_t>(p);
      u[j + i] = x - y - borrow;
      borrow = x < y || (x == y && borrow);
    }
    const std::uint64_t top = u[j + nb];
    u[j + nb] = top - carry - borrow;
    q[j] = digit;
    if (top < carry || (top == carry && borrow)) {  // one too many: add back
      --q[j];
      std::uint64_t c = 0;
      for (std::size_t i = 0; i < nb; ++i) {
        const big_u128 t = static_cast<big_u128>(u[j + i]) + v[i] + c;
        u[j + i] = static_cast<std::uint64_t>(t);
        c = static_cast<std::uint64_t>(t >> 64);
      }
      u[j + nb] += c;
    }
  }
  mag_trim(q);
  r = mag_shr(u.data(), nb, s);
}

// Python's floor division and modulo for any non-zero divisor.
inline void big_floor_divmod(const Int& x, const Int& y, Int* quotient, Int* remainder) {
  const BigView a(x), b(y);
  Limbs q, r;
  mag_divmod(a.d, a.n, b.d, b.n, q, r);
  const bool negative = a.neg != b.neg;
  bool r_neg = a.neg;
  if (!r.empty() && negative) {
    q.push_back(0);
    const std::uint64_t one = 1;
    mag_add_into(q.data(), &one, 1);
    Limbs t(b.d, b.d + b.n);
    mag_sub_into(t.data(), r.data(), r.size());
    r = std::move(t);
    r_neg = b.neg;
  }
  if (quotient) *quotient = BigAccess::make(std::move(q), negative);
  if (remainder) *remainder = BigAccess::make(std::move(r), r_neg);
}

// The integer part of a finite double.
inline Int big_from_double(double d) {
  if (d < 0x1p63 && d >= -0x1p63) return static_cast<std::int64_t>(d);
  int e = 0;
  const double m = std::frexp(std::fabs(d), &e);
  const std::uint64_t mant = static_cast<std::uint64_t>(std::ldexp(m, 53));
  return BigAccess::make(mag_shl(&mant, 1, static_cast<std::size_t>(e - 53)), d < 0);
}

}  // namespace detail

// ---- Out of line parts of Int -------------------------------------------------
inline Int Int::add_big(const Int& x, const Int& y, bool subtract) {
  const detail::BigView a(x), b(y);
  const bool bneg = b.neg != subtract;
  if (a.neg == bneg) return detail::BigAccess::make(detail::mag_add(a.d, a.n, b.d, b.n), a.neg);
  const bool swap = detail::mag_compare(a.d, a.n, b.d, b.n) < 0;
  const detail::BigView &big = swap ? b : a, &little = swap ? a : b;
  detail::Limbs r(big.d, big.d + big.n);
  detail::mag_sub_into(r.data(), little.d, little.n);
  return detail::BigAccess::make(std::move(r), swap ? bneg : a.neg);
}
inline Int Int::mul_big(const Int& x, const Int& y) {
  const detail::BigView a(x), b(y);
  if (!a.n || !b.n) return 0;
  detail::Limbs r(a.n + b.n);
  detail::mag_mul(a.d, a.n, b.d, b.n, r.data());
  return detail::BigAccess::make(std::move(r), a.neg != b.neg);
}
// Infinite two's complement.
inline Int Int::bit_big(const Int& x, const Int& y, char op) {
  const detail::BigView a(x), b(y);
  const std::size_t n = std::max(a.n, b.n) + 1;
  const auto negate = [](detail::Limbs& v) {
    std::uint64_t carry = 1;
    for (auto& w : v) {
      w = ~w + carry;
      carry = carry && w == 0;
    }
  };
  const auto expand = [&](const detail::BigView& v) {
    detail::Limbs r(n);
    std::copy(v.d, v.d + v.n, r.begin());
    if (v.neg) negate(r);
    return r;
  };
  detail::Limbs r = expand(a);
  const detail::Limbs s = expand(b);
  for (std::size_t i = 0; i < n; ++i) r[i] = op == '&' ? r[i] & s[i] : op == '|' ? r[i] | s[i] : r[i] ^ s[i];
  const bool neg = r.back() >> 63;
  if (neg) negate(r);
  return detail::BigAccess::make(std::move(r), neg);
}
inline int Int::compare_big(const Int& x, const Int& y) noexcept {
  const detail::BigView a(x), b(y);
  if (a.neg != b.neg) return a.neg ? -1 : 1;
  const int c = detail::mag_compare(a.d, a.n, b.d, b.n);
  return a.neg ? -c : c;
}

// ---- Conversion to double, comparison, hash ------------------------------------
inline double to_double(const Int& x) {
  if (x.fits_i64()) [[likely]] return static_cast<double>(x.to_i64());
  const detail::BigView a(x);
  const std::int64_t bits = a.bits();
  double r = std::numeric_limits<double>::infinity();
  if (bits <= 1024) {
    // The top 64 bits, the lowest of them set if anything below is.
    bool lost = false;
    std::uint64_t top = a.d[0];
    if (bits > 64) top = detail::mag_shr(a.d, a.n, static_cast<std::size_t>(bits - 64), &lost)[0];
    r = std::ldexp(static_cast<double>(top | std::uint64_t{lost}), static_cast<int>(std::max<std::int64_t>(bits - 64, 0)));
  }
  if (std::isinf(r)) throw_overflow_error("int too large to convert to float");
  return a.neg ? -r : r;
}
inline Int::operator double() const { return to_double(*this); }

inline bool int_eq_double(const Int& i, double d) {
  if (i.fits_i64()) [[likely]] return i64_eq_double(i.to_i64(), d);
  return std::isfinite(d) && std::fabs(d) >= 0x1p63 && i == detail::big_from_double(d);
}
inline bool int_lt_double(const Int& i, double d) {
  if (i.fits_i64()) [[likely]] return i64_lt_double(i.to_i64(), d);
  if (std::isnan(d)) return false;
  if (std::isinf(d)) return d > 0;
  if (std::fabs(d) < 0x1p63) return i < Int(0);
  return i < detail::big_from_double(d);
}
inline bool double_lt_int(double d, const Int& i) {
  if (i.fits_i64()) [[likely]] return double_lt_i64(d, i.to_i64());
  return !std::isnan(d) && !int_lt_double(i, d) && !int_eq_double(i, d);
}
inline std::int64_t hash_i64(const Int& x) noexcept {
  const detail::BigMag* p = detail::BigAccess::mag(x);
  if (!p) [[likely]] return hash_int64(detail::BigAccess::raw(x));
  std::uint64_t h = 0;
  for (std::size_t i = p->d.size(); i--;)  // 2**64 = 8 (mod 2**61 - 1)
    h = static_cast<std::uint64_t>((static_cast<detail::big_u128>(h) * 8 + p->d[i]) % kHashModulus);
  const auto s = detail::BigAccess::raw(x) < 0 ? -static_cast<std::int64_t>(h) : static_cast<std::int64_t>(h);
  return s == -1 ? -2 : s;
}

// ---- Division ------------------------------------------------------------------
inline Int floordiv(const Int& x, const Int& y) {
  if (x.fits_i64() && y.fits_i64()) [[likely]] {
    const std::int64_t a = x.to_i64(), b = y.to_i64();
    if (static_cast<std::uint64_t>(b) + 1 <= 1) [[unlikely]] {  // b is 0 or -1
      if (b == 0) throw_zero_division("integer division or modulo by zero");
      return -x;
    }
    return a / b - ((a % b != 0) & ((a ^ b) < 0));
  }
  if (!y) throw_zero_division("integer division or modulo by zero");
  Int q;
  detail::big_floor_divmod(x, y, &q, nullptr);
  return q;
}
inline Int mod(const Int& x, const Int& y) {
  if (x.fits_i64() && y.fits_i64()) [[likely]] {
    const std::int64_t a = x.to_i64(), b = y.to_i64();
    if (static_cast<std::uint64_t>(b) + 1 <= 1) [[unlikely]] {
      if (b == 0) throw_zero_division("integer modulo by zero");
      return 0;
    }
    const std::int64_t r = a % b;
    return (r != 0 && (r ^ b) < 0) ? r + b : r;
  }
  if (!y) throw_zero_division("integer modulo by zero");
  Int r;
  detail::big_floor_divmod(x, y, nullptr, &r);
  return r;
}
inline std::pair<Int, Int> divmod_parts(const Int& a, const Int& b) {
  if (!b) [[unlikely]] throw_zero_division("integer division or modulo by zero");
  if (a.fits_i64() && b.fits_i64()) return {floordiv(a, b), mod(a, b)};
  std::pair<Int, Int> r;
  detail::big_floor_divmod(a, b, &r.first, &r.second);
  return r;
}

// a / b, correctly rounded (half to even, subnormals included).
inline double truediv(const Int& x, const Int& y) {
  if (!y) [[unlikely]] throw_zero_division("division by zero");
  constexpr std::int64_t kExact = std::int64_t{1} << 53;
  if (x.fits_i64() && y.fits_i64()) {
    const std::int64_t a = x.to_i64(), b = y.to_i64();
    if (a <= kExact && a >= -kExact && b <= kExact && b >= -kExact) [[likely]]
      return static_cast<double>(a) / static_cast<double>(b);
  }
  const detail::BigView a(x), b(y);
  const double sign = a.neg != b.neg ? -1.0 : 1.0;
  if (!a.n) return 0.0 * sign;
  const std::int64_t diff = a.bits() - b.bits();
  double r = std::numeric_limits<double>::infinity();
  if (diff < -1080) {
    r = 0.0;
  } else if (diff <= 1025) {
    // q = |a| * 2**shift / |b| with 55 or 56 bits, fewer for subnormal results.
    const std::int64_t shift = std::min<std::int64_t>(55 - diff, 1076);
    const detail::Limbs n = detail::mag_shl(a.d, a.n, static_cast<std::size_t>(std::max<std::int64_t>(shift, 0)));
    const detail::Limbs d = detail::mag_shl(b.d, b.n, static_cast<std::size_t>(std::max<std::int64_t>(-shift, 0)));
    detail::Limbs qv, rem;
    detail::mag_divmod(n.data(), n.size(), d.data(), d.size(), qv, rem);
    std::uint64_t q = qv.empty() ? 0 : qv[0];
    const std::int64_t extra = std::max<std::int64_t>(64 - std::countl_zero(q) - 53, shift - 1074);
    if (extra > 0) {
      const std::uint64_t half = std::uint64_t{1} << (extra - 1), low = q & (2 * half - 1);
      q >>= extra;
      if (low > half || (low == half && (!rem.empty() || (q & 1)))) ++q;
    }
    r = std::ldexp(static_cast<double>(q), static_cast<int>(std::max<std::int64_t>(extra, 0) - shift));
  }
  if (std::isinf(r)) throw_overflow_error("integer division result too large for a float");
  return r * sign;
}

// ---- Shifts and bits -------------------------------------------------------------
inline Int lshift(const Int& x, const Int& n) {
  if (n < Int(0)) [[unlikely]] throw_value_error("negative shift count");
  if (!x) return 0;
  if (x.fits_i64() && n.fits_i64() && n.to_i64() < 63) {
    const std::int64_t a = x.to_i64(), s = n.to_i64();
    const auto r = static_cast<std::int64_t>(static_cast<std::uint64_t>(a) << s);
    if ((r >> s) == a) return r;
  }
  if (!n.fits_i64() || n.to_i64() > (std::int64_t{1} << 36)) throw_overflow_error("too many digits in integer");
  const detail::BigView a(x);
  return detail::BigAccess::make(detail::mag_shl(a.d, a.n, static_cast<std::size_t>(n.to_i64())), a.neg);
}
inline Int rshift(const Int& x, const Int& n) {
  if (n < Int(0)) [[unlikely]] throw_value_error("negative shift count");
  if (x.fits_i64()) {
    const std::int64_t a = x.to_i64();
    return !n.fits_i64() || n.to_i64() >= 64 ? (a < 0 ? -1 : 0) : a >> n.to_i64();
  }
  const detail::BigView a(x);
  if (!n.fits_i64()) return a.neg ? -1 : 0;
  bool lost = false;
  detail::Limbs r = detail::mag_shr(a.d, a.n, static_cast<std::size_t>(n.to_i64()), &lost);
  if (a.neg && lost) {  // toward minus infinity
    r.push_back(0);
    const std::uint64_t one = 1;
    detail::mag_add_into(r.data(), &one, 1);
  }
  return detail::BigAccess::make(std::move(r), a.neg);
}
inline std::int64_t bit_length(const Int& x) noexcept { return detail::BigView(x).bits(); }
inline std::int64_t bit_count(const Int& x) noexcept {
  const detail::BigView a(x);
  std::int64_t count = 0;
  for (std::size_t i = 0; i < a.n; ++i) count += std::popcount(a.d[i]);
  return count;
}

// ---- Powers, roots, gcd ------------------------------------------------------------
// a ** n for n >= 0 (ValueError otherwise; `int ** negative` is a float in Python).
inline Int ipow(const Int& base, const Int& exponent) {
  if (exponent < Int(0)) [[unlikely]] throw_value_error("negative exponent in integer power");
  if (!exponent) return 1;
  if (base == Int(0) || base == Int(1)) return base;
  if (base == Int(-1)) return (exponent & Int(1)) ? Int(-1) : Int(1);
  if (!exponent.fits_i64() || exponent.to_i64() > (std::int64_t{1} << 36) / bit_length(base))
    throw_overflow_error("too many digits in integer");
  std::int64_t n = exponent.to_i64();
  Int result = 1, square = base;
  while (true) {
    if (n & 1) result *= square;
    if ((n >>= 1) == 0) return result;
    square *= square;
  }
}

inline Int modpow(const Int& base, const Int& exponent, const Int& modulus) {  // pow(a, n, m)
  if (!modulus) throw_value_error("pow() 3rd argument cannot be 0");
  const bool negative = modulus < Int(0);
  const Int m = negative ? -modulus : modulus;
  if (m == Int(1)) return 0;
  Int b = mod(base, m), e = exponent;
  if (e < Int(0)) {  // extended Euclid: b * inverse = 1 (mod m)
    Int r0 = m, r1 = b, t0 = 0, t1 = 1;
    while (r1) {
      auto [q, r] = divmod_parts(r0, r1);
      r0 = std::exchange(r1, std::move(r));
      t0 = std::exchange(t1, t0 - q * t1);
    }
    if (r0 != Int(1)) throw_value_error("base is not invertible for the given modulus");
    b = mod(t0, m);
    e = -e;
  }
  Int result = 1;
  const detail::BigView bits(e);
  if (m.fits_i64()) {
    const auto um = static_cast<std::uint64_t>(m.to_i64());
    std::uint64_t r = 1, s = static_cast<std::uint64_t>(b.to_i64());
    for (std::int64_t i = 0, n = bits.bits(); i < n; ++i) {
      if (bits.d[i / 64] >> (i % 64) & 1) r = static_cast<std::uint64_t>(static_cast<detail::big_u128>(r) * s % um);
      s = static_cast<std::uint64_t>(static_cast<detail::big_u128>(s) * s % um);
    }
    result = r;
  } else {
    for (std::int64_t i = bits.bits(); i--;) {
      result = mod(result * result, m);
      if (bits.d[i / 64] >> (i % 64) & 1) result = mod(result * b, m);
    }
  }
  if (negative && result) result -= m;
  return result;
}

inline Int isqrt(const Int& n) {  // math.isqrt; ValueError if negative
  if (n < Int(0)) throw_value_error("isqrt() argument must be nonnegative");
  if (n.fits_i64()) {
    const auto v = static_cast<std::uint64_t>(n.to_i64());
    auto r = static_cast<std::uint64_t>(std::sqrt(static_cast<double>(v)));
    while (r * r > v) --r;
    while ((r + 1) * (r + 1) <= v) ++r;
    return r;
  }
  // The root of the top half gives half the digits; Newton does the rest.
  const Int half = (bit_length(n) - 1) / 4;
  Int x = lshift(isqrt(rshift(n, half + half)) + Int(1), half);  // > sqrt(n)
  while (true) {
    Int y = rshift(x + floordiv(n, x), 1);
    if (y >= x) return x;
    x = std::move(y);
  }
}

inline Int gcd(const Int& x, const Int& y) {
  Int a = x < Int(0) ? -x : x, b = y < Int(0) ? -y : y;
  while (!a.fits_i64() || !b.fits_i64()) {
    if (!b) return a;
    Int r = mod(a, b);
    a = std::move(b);
    b = std::move(r);
  }
  return std::gcd(static_cast<std::uint64_t>(a.to_i64()), static_cast<std::uint64_t>(b.to_i64()));
}

}  // namespace py
