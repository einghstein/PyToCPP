// Python's decimal: Decimal numbers, contexts and signals.
//
// A number is coefficient * 10**exponent.  The coefficient is kept in limbs of nine decimal
// digits, so it can have any length, also without --bigint.  Every operation works on plain
// `Num` values with the `Rules` of a context and collects a `Status`; the context then keeps it
// in its flags and raises what it traps.  Results are the same as those of CPython's own C
// version, digit by digit: square roots, exp, ln and log10 are rounded correctly.
#pragma once

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <string>
#include <utility>
#include <vector>

#include "pyrt.hpp"

#ifndef PYRT_SHARED_BASES
#error "decimal needs PYRT_SHARED_BASES: DivisionByZero is a DecimalException and a ZeroDivisionError"
#endif

namespace py {
namespace decimal {

// ---- Coefficients: base 10^9, lowest limb first, no zeros on top; 0 is empty ---------------
using Coef = std::vector<std::uint32_t>;
inline constexpr std::uint32_t kBase = 1'000'000'000;
inline constexpr std::uint32_t kTen[] = {1, 10, 100, 1000, 10'000, 100'000, 1'000'000, 10'000'000, 100'000'000, 1'000'000'000};

inline void trim(Coef& c) {
  while (!c.empty() && c.back() == 0) c.pop_back();
}
// How many digits it has; 0 has one.
inline std::int64_t length(const Coef& c) {
  if (c.empty()) return 1;
  std::int64_t n = 1;
  while (n < 9 && c.back() >= kTen[n]) ++n;
  return static_cast<std::int64_t>(c.size() - 1) * 9 + n;
}
inline Coef from_u64(std::uint64_t x) {
  Coef c;
  for (; x; x /= kBase) c.push_back(static_cast<std::uint32_t>(x % kBase));
  return c;
}
inline Coef from_digits(std::string_view s) {
  Coef c;
  c.reserve(s.size() / 9 + 1);
  for (std::size_t end = s.size(); end > 0;) {
    const std::size_t first = end > 9 ? end - 9 : 0;
    std::uint32_t limb = 0;
    for (std::size_t i = first; i < end; ++i) limb = limb * 10 + static_cast<std::uint32_t>(s[i] - '0');
    c.push_back(limb);
    end = first;
  }
  trim(c);
  return c;
}
inline std::string to_digits(const Coef& c) {
  if (c.empty()) return "0";
  std::string s(c.size() * 9, '0');
  for (std::size_t i = 0; i < c.size(); ++i) {
    std::uint32_t limb = c[i];
    for (std::size_t k = 1; limb; ++k, limb /= 10) s[s.size() - i * 9 - k] = static_cast<char>('0' + limb % 10);
  }
  return s.substr(s.find_first_not_of('0'));
}
inline int compare(const Coef& a, const Coef& b) {
  if (a.size() != b.size()) return a.size() < b.size() ? -1 : 1;
  for (std::size_t i = a.size(); i-- > 0;)
    if (a[i] != b[i]) return a[i] < b[i] ? -1 : 1;
  return 0;
}
inline Coef add(const Coef& a, const Coef& b) {
  if (a.size() < b.size()) return add(b, a);
  Coef r(a.size() + 1);
  std::uint32_t carry = 0;
  for (std::size_t i = 0; i < a.size(); ++i) {
    std::uint32_t x = a[i] + (i < b.size() ? b[i] : 0) + carry;
    carry = x >= kBase;
    r[i] = carry ? x - kBase : x;
  }
  r[a.size()] = carry;
  trim(r);
  return r;
}
inline Coef subtract(const Coef& a, const Coef& b) {  // a >= b
  Coef r(a.size());
  std::uint32_t borrow = 0;
  for (std::size_t i = 0; i < a.size(); ++i) {
    const std::uint32_t y = (i < b.size() ? b[i] : 0) + borrow;
    borrow = a[i] < y;
    r[i] = borrow ? a[i] + kBase - y : a[i] - y;
  }
  trim(r);
  return r;
}
inline Coef multiply(const Coef& a, const Coef& b) {
  if (a.empty() || b.empty()) return {};
  Coef r(a.size() + b.size());
  for (std::size_t i = 0; i < a.size(); ++i) {
    std::uint64_t carry = 0;
    const std::uint64_t x = a[i];
    for (std::size_t j = 0; j < b.size(); ++j) {
      const std::uint64_t t = x * b[j] + r[i + j] + carry;
      carry = t / kBase;
      r[i + j] = static_cast<std::uint32_t>(t - carry * kBase);
    }
    r[i + b.size()] = static_cast<std::uint32_t>(carry);
  }
  trim(r);
  return r;
}
// c = c * by + plus
inline void multiply_small(Coef& c, std::uint32_t by, std::uint32_t plus = 0) {
  std::uint64_t carry = plus;
  for (std::uint32_t& limb : c) {
    const std::uint64_t t = static_cast<std::uint64_t>(limb) * by + carry;
    carry = t / kBase;
    limb = static_cast<std::uint32_t>(t - carry * kBase);
  }
  if (carry) c.push_back(static_cast<std::uint32_t>(carry));
}
// c = c / by; what is left over
inline std::uint32_t divide_small(Coef& c, std::uint32_t by) {
  std::uint64_t rest = 0;
  for (std::size_t i = c.size(); i-- > 0;) {
    const std::uint64_t t = rest * kBase + c[i];
    c[i] = static_cast<std::uint32_t>(t / by);
    rest = t % by;
  }
  trim(c);
  return static_cast<std::uint32_t>(rest);
}
// Quotient and remainder (Knuth's algorithm D); b is not 0.
inline std::pair<Coef, Coef> divide(const Coef& a, const Coef& b) {
  if (compare(a, b) < 0) return {Coef{}, a};
  if (b.size() == 1) {
    Coef q = a;
    const std::uint32_t r = divide_small(q, b[0]);
    return {std::move(q), r ? Coef{r} : Coef{}};
  }
  const std::uint32_t scale = kBase / (b.back() + 1);
  Coef u = a, v = b;
  if (scale > 1) multiply_small(u, scale), multiply_small(v, scale);
  if (u.size() == a.size()) u.push_back(0);
  const std::size_t n = v.size(), m = u.size() - n;
  Coef q(m);
  for (std::size_t j = m; j-- > 0;) {
    const std::uint64_t top = static_cast<std::uint64_t>(u[j + n]) * kBase + u[j + n - 1];
    std::uint64_t guess = top / v[n - 1], rest = top % v[n - 1];
    while (guess >= kBase || guess * v[n - 2] > rest * kBase + u[j + n - 2]) {
      --guess;
      rest += v[n - 1];
      if (rest >= kBase) break;
    }
    std::int64_t borrow = 0;
    std::uint64_t carry = 0;
    for (std::size_t i = 0; i < n; ++i) {
      const std::uint64_t p = guess * v[i] + carry;
      carry = p / kBase;
      std::int64_t t = static_cast<std::int64_t>(u[i + j]) - borrow - static_cast<std::int64_t>(p - carry * kBase);
      borrow = t < 0;
      u[i + j] = static_cast<std::uint32_t>(borrow ? t + kBase : t);
    }
    std::int64_t t = static_cast<std::int64_t>(u[j + n]) - borrow - static_cast<std::int64_t>(carry);
    if (t < 0) {  // the guess was one too large
      --guess;
      std::uint32_t over = 0;
      for (std::size_t i = 0; i < n; ++i) {
        const std::uint32_t s = u[i + j] + v[i] + over;
        over = s >= kBase;
        u[i + j] = over ? s - kBase : s;
      }
      t += over;
    }
    u[j + n] = static_cast<std::uint32_t>(t);
    q[j] = static_cast<std::uint32_t>(guess);
  }
  trim(q);
  trim(u);
  if (scale > 1) divide_small(u, scale);
  return {std::move(q), std::move(u)};
}
inline Coef shifted_up(const Coef& c, std::int64_t n) {  // c * 10^n
  if (c.empty() || n <= 0) return c;
  Coef r(static_cast<std::size_t>(n / 9), 0);
  r.reserve(r.size() + c.size() + 1);
  Coef high = c;
  if (n % 9) multiply_small(high, kTen[n % 9]);
  r.insert(r.end(), high.begin(), high.end());
  return r;
}
// What digits that are cut off amount to.
enum Rest : std::uint8_t { kNone = 0, kBelowHalf = 1, kHalf = 5, kAboveHalf = 9 };
inline Coef shifted_down(const Coef& c, std::int64_t n, Rest& rest) {  // c / 10^n
  rest = kNone;
  if (n <= 0 || c.empty()) return c;
  const auto at = static_cast<std::size_t>((n - 1) / 9);
  const std::uint32_t unit = kTen[(n - 1) % 9];
  if (at >= c.size()) {
    rest = kBelowHalf;
    return {};
  }
  const std::uint32_t digit = c[at] / unit % 10;
  bool below = c[at] % unit != 0;
  for (std::size_t i = 0; i < at && !below; ++i) below = c[i] != 0;
  rest = digit > 5 || (digit == 5 && below) ? kAboveHalf : digit == 5 ? kHalf : digit || below ? kBelowHalf : kNone;
  const auto limbs = static_cast<std::ptrdiff_t>(n / 9);
  if (limbs >= static_cast<std::ptrdiff_t>(c.size())) return {};
  Coef r(c.begin() + limbs, c.end());
  if (n % 9) divide_small(r, kTen[n % 9]);
  return r;
}
inline std::int64_t trailing_zeros(const Coef& c) {
  std::int64_t n = 0;
  if (c.empty()) return 0;
  std::size_t i = 0;
  for (; c[i] == 0; ++i) n += 9;
  for (std::uint32_t limb = c[i]; limb % 10 == 0; limb /= 10) ++n;
  return n;
}
inline Coef square_root(const Coef& c) {  // rounded down
  if (c.empty()) return {};
  Coef x = shifted_up(Coef{1}, (length(c) + 1) / 2);  // not below the root
  while (true) {
    Coef y = add(x, divide(c, x).first);
    divide_small(y, 2);
    if (compare(y, x) >= 0) return x;
    x = std::move(y);
  }
}

// ---- Numbers ---------------------------------------------------------------------------------
enum class Kind : std::uint8_t { Finite, Infinite, Quiet, Signaling };

struct Num {
  Coef c;  // the payload of a NaN
  std::int64_t e = 0;
  bool neg = false;
  Kind kind = Kind::Finite;

  bool finite() const { return kind == Kind::Finite; }
  bool infinite() const { return kind == Kind::Infinite; }
  bool nan() const { return kind >= Kind::Quiet; }
  bool zero() const { return finite() && c.empty(); }
  std::int64_t adjusted() const { return e + length(c) - 1; }
  bool integer() const { return finite() && (e >= 0 || c.empty() || trailing_zeros(c) >= -e); }
  bool odd() const {
    if (!integer() || e > 0 || c.empty()) return false;
    Rest rest;
    const Coef units = shifted_down(c, -e, rest);
    return !units.empty() && units[0] % 2 == 1;
  }
};
inline Num make_num(Coef c, std::int64_t e = 0, bool neg = false) { return {std::move(c), e, neg, Kind::Finite}; }
inline Num infinity(bool neg = false) { return {{}, 0, neg, Kind::Infinite}; }
inline Num quiet_nan() { return {{}, 0, false, Kind::Quiet}; }

enum class Rounding : std::uint8_t { Up, Down, Ceiling, Floor, HalfUp, HalfDown, HalfEven, ZeroFiveUp };

using Status = std::uint32_t;
enum : Status {
  kClamped = 0x1, kConversionSyntax = 0x2, kDivisionByZero = 0x4, kDivisionImpossible = 0x8, kDivisionUndefined = 0x10,
  kInexact = 0x40, kInvalidContext = 0x80, kInvalidOperation = 0x100, kFloatOperation = 0x400, kOverflow = 0x800,
  kRounded = 0x1000, kSubnormal = 0x2000, kUnderflow = 0x4000,
  kAnyInvalid = kConversionSyntax | kDivisionImpossible | kDivisionUndefined | kInvalidContext | kInvalidOperation,
};

inline constexpr std::int64_t kMaxExponent = 999'999'999'999'999'999;

struct Rules {
  std::int64_t prec = 28, emin = -999'999, emax = 999'999;
  Rounding round = Rounding::HalfEven;
  bool capitals = true, clamp = false;

  std::int64_t etiny() const { return emin - (prec - 1); }
  std::int64_t etop() const { return emax - (prec - 1); }
};

inline bool rounds_up(Rounding how, bool neg, const Coef& c, Rest rest) {
  const std::uint32_t last = c.empty() ? 0 : c[0] % 10;
  switch (how) {
    case Rounding::Up: return rest != kNone;
    case Rounding::Down: return false;
    case Rounding::Ceiling: return rest != kNone && !neg;
    case Rounding::Floor: return rest != kNone && neg;
    case Rounding::HalfUp: return rest >= kHalf;
    case Rounding::HalfDown: return rest > kHalf;
    case Rounding::HalfEven: return rest > kHalf || (rest == kHalf && last % 2 == 1);
    case Rounding::ZeroFiveUp: return rest != kNone && last % 5 == 0;
  }
  return false;
}
inline void increment(Coef& c) {
  for (std::uint32_t& limb : c) {
    if (++limb < kBase) return;
    limb = 0;
  }
  c.push_back(1);
}

// Exponents out of range: infinity, the largest number, subnormal numbers, zero.
inline void fix_exponent(Num& x, const Rules& r, Status& st);
inline void apply_rounding(Num& x, Rest rest, const Rules& r, Status& st) {
  if (!rounds_up(r.round, x.neg, x.c, rest)) return;
  increment(x.c);
  if (length(x.c) > r.prec) {  // 999 became 1000
    divide_small(x.c, 10);
    ++x.e;
    fix_exponent(x, r, st);
  }
}
inline void fix_exponent(Num& x, const Rules& r, Status& st) {
  const std::int64_t adjusted = x.adjusted();
  if (adjusted > r.emax) {
    if (x.c.empty()) {
      x.e = r.clamp ? r.etop() : r.emax;
      st |= kClamped;
      return;
    }
    const bool largest = r.round == Rounding::Down || r.round == Rounding::ZeroFiveUp ||
                         (r.round == Rounding::Ceiling && x.neg) || (r.round == Rounding::Floor && !x.neg);
    if (largest) {
      x.c = subtract(shifted_up(Coef{1}, r.prec), Coef{1});
      x.e = r.etop();
    } else {
      x = infinity(x.neg);
    }
    st |= kOverflow | kInexact | kRounded;
  } else if (r.clamp && x.e > r.etop()) {
    x.c = shifted_up(x.c, x.e - r.etop());
    x.e = r.etop();
    st |= kClamped;
    if (!x.c.empty() && adjusted < r.emin) st |= kSubnormal;
  } else if (adjusted < r.emin) {
    const std::int64_t etiny = r.etiny();
    if (x.c.empty()) {
      if (x.e < etiny) x.e = etiny, st |= kClamped;
      return;
    }
    st |= kSubnormal;
    if (x.e < etiny) {
      Rest rest;
      x.c = shifted_down(x.c, etiny - x.e, rest);
      x.e = etiny;
      apply_rounding(x, rest, r, st);
      st |= kRounded;
      if (rest != kNone) {
        st |= kInexact | kUnderflow;
        if (x.c.empty()) st |= kClamped;
      }
    }
  }
}
// Fits a result into the context.
inline Num fixed(Num x, const Rules& r, Status& st) {
  if (x.nan()) {
    const std::int64_t room = r.prec - (r.clamp ? 1 : 0);
    if (!x.c.empty() && length(x.c) > room) {  // a payload keeps its last digits
      const std::string digits = to_digits(x.c);
      x.c = from_digits(std::string_view(digits).substr(digits.size() - static_cast<std::size_t>(room)));
    }
    return x;
  }
  if (!x.finite()) return x;
  fix_exponent(x, r, st);
  if (x.finite() && length(x.c) > r.prec) {
    const std::int64_t shift = length(x.c) - r.prec;
    Rest rest;
    x.c = shifted_down(x.c, shift, rest);
    x.e += shift;
    apply_rounding(x, rest, r, st);
    st |= kRounded;
    if (rest != kNone) st |= kInexact;
  }
  return x;
}

inline Num invalid(Status& st, Status why = kInvalidOperation) {
  st |= why;
  return quiet_nan();
}
// Is one of them a NaN?  Then that is the result.
inline bool find_nan(const Num& a, const Num& b, const Rules& r, Status& st, Num& result) {
  if (!a.nan() && !b.nan()) return false;
  const Num& found = a.kind == Kind::Signaling ? a : b.kind == Kind::Signaling ? b : a.nan() ? a : b;
  if (found.kind == Kind::Signaling) st |= kInvalidOperation;
  result = found;
  result.kind = Kind::Quiet;
  result = fixed(std::move(result), r, st);
  return true;
}
inline bool find_nan(const Num& a, const Rules& r, Status& st, Num& result) { return find_nan(a, a, r, st, result); }

// ---- Arithmetic --------------------------------------------------------------------------------
inline Num plus(const Num& a, Num b, bool minus, const Rules& r, Status& st) {
  Num result;
  if (find_nan(a, b, r, st, result)) return result;
  if (minus) b.neg = !b.neg;
  if (a.infinite()) return b.infinite() && a.neg != b.neg ? invalid(st) : a;
  if (b.infinite()) return b;
  const Num *big = &a, *small = &b;  // the one with the larger exponent first
  if (big->e < small->e) std::swap(big, small);
  Num tiny;
  Coef aligned;
  const Coef* high = &big->c;
  if (big->e != small->e && !big->c.empty()) {
    const std::int64_t digits = length(big->c), least = big->e - 1 + (digits > r.prec ? 0 : digits - r.prec - 1);
    if (small->adjusted() < least) {  // so small that only its being there matters
      tiny = make_num(small->c.empty() ? Coef{} : Coef{1}, least, small->neg);
      small = &tiny;
    }
    aligned = shifted_up(big->c, big->e - small->e);
    high = &aligned;
  }
  result.e = small->e;
  if (big->neg == small->neg) {
    result.c = add(*high, small->c);
    result.neg = big->neg;
  } else {
    const int order = compare(*high, small->c);
    result.c = order >= 0 ? subtract(*high, small->c) : subtract(small->c, *high);
    result.neg = order == 0 ? r.round == Rounding::Floor : order > 0 ? big->neg : small->neg;
  }
  return fixed(std::move(result), r, st);
}
inline Num times(const Num& a, const Num& b, const Rules& r, Status& st) {
  Num result;
  if (find_nan(a, b, r, st, result)) return result;
  const bool neg = a.neg != b.neg;
  if (a.infinite() || b.infinite()) return a.zero() || b.zero() ? invalid(st) : infinity(neg);
  return fixed(make_num(multiply(a.c, b.c), a.e + b.e, neg), r, st);
}
inline Num divided(const Num& a, const Num& b, const Rules& r, Status& st) {
  Num result;
  if (find_nan(a, b, r, st, result)) return result;
  const bool neg = a.neg != b.neg;
  if (a.infinite()) return b.infinite() ? invalid(st) : infinity(neg);
  if (b.infinite()) {
    st |= kClamped;
    return make_num({}, r.etiny(), neg);
  }
  if (b.c.empty()) {
    if (a.c.empty()) return invalid(st, kDivisionUndefined);
    st |= kDivisionByZero;
    return infinity(neg);
  }
  const std::int64_t ideal = a.e - b.e;
  if (a.c.empty()) return fixed(make_num({}, ideal, neg), r, st);
  const std::int64_t shift = length(b.c) - length(a.c) + r.prec + 1;
  auto [q, rest] = shift >= 0 ? divide(shifted_up(a.c, shift), b.c) : divide(a.c, shifted_up(b.c, -shift));
  std::int64_t e = ideal - shift;
  if (!rest.empty()) {
    if (q[0] % 5 == 0) increment(q);  // so that rounding sees that there is more
  } else if (e < ideal) {
    const std::int64_t zeros = std::min(trailing_zeros(q), ideal - e);
    Rest none;
    q = shifted_down(q, zeros, none);
    e += zeros;
  }
  return fixed(make_num(std::move(q), e, neg), r, st);
}
// a // b and a % b, before they are fitted into the context
inline std::pair<Num, Num> whole_divided(const Num& a, const Num& b, const Rules& r, Status& st) {
  const std::int64_t ideal = std::min(a.e, b.e);
  const bool neg = a.neg != b.neg;
  if (a.c.empty()) return {make_num({}, 0, neg), make_num({}, ideal, a.neg)};
  const std::int64_t apart = a.adjusted() - b.adjusted();
  if (apart < 0) {
    Num rest = a;
    if (a.e > b.e) rest.c = shifted_up(a.c, a.e - b.e), rest.e = ideal;
    return {make_num({}, 0, neg), std::move(rest)};
  }
  if (apart > r.prec) {
    Num bad = invalid(st, kDivisionImpossible);
    return {bad, bad};
  }
  auto [q, rest] = divide(a.e > b.e ? shifted_up(a.c, a.e - b.e) : a.c, b.e > a.e ? shifted_up(b.c, b.e - a.e) : b.c);
  if (length(q) > r.prec) {
    Num bad = invalid(st, kDivisionImpossible);
    return {bad, bad};
  }
  return {make_num(std::move(q), 0, neg), make_num(std::move(rest), ideal, a.neg)};
}
inline Num whole_quotient(const Num& a, const Num& b, const Rules& r, Status& st) {
  Num result;
  if (find_nan(a, b, r, st, result)) return result;
  const bool neg = a.neg != b.neg;
  if (a.infinite()) return b.infinite() ? invalid(st) : infinity(neg);
  if (b.infinite()) return make_num({}, 0, neg);
  if (b.c.empty()) {
    if (a.c.empty()) return invalid(st, kDivisionUndefined);
    st |= kDivisionByZero;
    return infinity(neg);
  }
  return fixed(whole_divided(a, b, r, st).first, r, st);
}
inline Num remainder(const Num& a, const Num& b, const Rules& r, Status& st) {
  Num result;
  if (find_nan(a, b, r, st, result)) return result;
  if (a.infinite()) return invalid(st);
  if (b.infinite()) return fixed(a, r, st);
  if (b.c.empty()) return invalid(st, a.c.empty() ? kDivisionUndefined : kInvalidOperation);
  return fixed(whole_divided(a, b, r, st).second, r, st);
}
inline Num remainder_near(const Num& a, const Num& b, const Rules& r, Status& st) {
  Num result;
  if (find_nan(a, b, r, st, result)) return result;
  if (a.infinite()) return invalid(st);
  if (b.infinite()) return fixed(a, r, st);
  if (b.c.empty()) return invalid(st, a.c.empty() ? kDivisionUndefined : kInvalidOperation);
  auto [q, rest] = whole_divided(a, b, r, st);
  if (q.nan()) return q;
  const std::int64_t e = std::min(rest.e, b.e);
  const Coef whole = shifted_up(b.c, b.e - e), part = shifted_up(rest.c, rest.e - e);
  const int order = compare(add(part, part), whole);
  if (order > 0 || (order == 0 && !q.c.empty() && q.c[0] % 2 == 1)) {
    increment(q.c);
    if (length(q.c) > r.prec) return invalid(st, kDivisionImpossible);
    rest = make_num(subtract(whole, part), e, !a.neg);
  }
  return fixed(std::move(rest), r, st);
}
// -1, 0 or 1; neither is a NaN
inline int order(const Num& a, const Num& b) {
  const auto sign = [](const Num& x) { return x.zero() ? 0 : x.neg ? -1 : 1; };
  const int s = sign(a), t = sign(b);
  if (s != t) return s < t ? -1 : 1;
  if (s == 0) return 0;
  if (a.infinite() || b.infinite()) return a.infinite() == b.infinite() ? 0 : a.infinite() ? s : -s;
  const std::int64_t x = a.adjusted(), y = b.adjusted();
  if (x != y) return x < y ? -s : s;
  return s * (a.e == b.e ? compare(a.c, b.c)
              : a.e > b.e ? compare(shifted_up(a.c, a.e - b.e), b.c) : compare(a.c, shifted_up(b.c, b.e - a.e)));
}
// The order of all numbers that also tells 1.0 from 1.00 and has places for NaNs.
inline int total_order(const Num& a, const Num& b) {
  if (a.neg != b.neg) return a.neg ? -1 : 1;
  const int s = a.neg ? -1 : 1;
  if (a.nan() || b.nan()) {
    const auto place = [](const Num& x) { return x.kind == Kind::Quiet ? 2 : x.kind == Kind::Signaling ? 1 : 0; };
    if (place(a) != place(b)) return place(a) < place(b) ? -s : s;
    return s * compare(a.c, b.c);
  }
  const int known = order(a, b);
  return known || a.infinite() ? known : a.e == b.e ? 0 : a.e < b.e ? -s : s;
}

// x with the exponent e and nothing said about it
inline Num rescaled(const Num& x, std::int64_t e, Rounding how, Rest& rest) {
  rest = kNone;
  if (x.e >= e) return make_num(shifted_up(x.c, x.e - e), e, x.neg);
  Num result = make_num(shifted_down(x.c, e - x.e, rest), e, x.neg);
  if (rounds_up(how, x.neg, result.c, rest)) increment(result.c);
  return result;
}
inline Num quantized(const Num& a, const Num& b, const Rules& r, Status& st) {
  Num result;
  if (find_nan(a, b, r, st, result)) return result;
  if (a.infinite() || b.infinite()) return a.infinite() && b.infinite() ? a : invalid(st);
  if (b.e > r.emax || b.e < r.etiny()) return invalid(st);
  if (a.c.empty()) return fixed(make_num({}, b.e, a.neg), r, st);
  if (length(a.c) + a.e - b.e > r.prec) return invalid(st);
  Rest rest;
  result = rescaled(a, b.e, r.round, rest);
  if (length(result.c) > r.prec || result.adjusted() > r.emax) return invalid(st);
  if (a.e < b.e) st |= kRounded;
  if (rest != kNone) st |= kInexact;
  return fixed(std::move(result), r, st);
}
// Without zeros at the end
inline Num reduced(const Num& a, const Rules& r, Status& st) {
  Num x;
  if (find_nan(a, r, st, x)) return x;
  x = fixed(a, r, st);
  if (!x.finite()) return x;
  if (x.c.empty()) return make_num({}, 0, x.neg);
  const std::int64_t zeros = std::min(trailing_zeros(x.c), (r.clamp ? r.etop() : r.emax) - x.e);
  if (zeros > 0) {
    Rest none;
    x.c = shifted_down(x.c, zeros, none);
    x.e += zeros;
  }
  return x;
}
inline Num to_whole(const Num& a, const Rules& r, Rounding how, bool tell, Status& st) {
  Num x;
  if (find_nan(a, r, st, x)) return x;
  if (!a.finite() || a.e >= 0) return a;
  Rest rest;
  x = rescaled(a, 0, how, rest);
  if (tell) st |= a.c.empty() ? 0 : kRounded | (rest != kNone ? kInexact : 0);
  return x;
}
inline Num signed_copy(Num a, bool neg, const Rules& r, Status& st) {  // +a, -a and abs(a)
  Num x;
  if (find_nan(a, r, st, x)) return x;
  a.neg = a.zero() ? neg && r.round == Rounding::Floor : neg;
  return fixed(std::move(a), r, st);
}
inline Num root(const Num& a, const Rules& given, Status& st) {
  Num x;
  if (find_nan(a, given, st, x)) return x;
  const std::int64_t ideal = a.e >= 0 ? a.e / 2 : -((-a.e + 1) / 2);
  Rules r = given;
  r.round = Rounding::HalfEven;
  if (a.zero()) return fixed(make_num({}, ideal, a.neg), r, st);
  if (a.neg) return invalid(st);
  if (a.infinite()) return a;
  // sqrt(c * 10^e) with e even, c with enough digits for a root of prec + 1 digits
  const bool uneven = a.e - 2 * ideal != 0;
  Coef c = uneven ? shifted_up(a.c, 1) : a.c;
  const std::int64_t shift = r.prec + 1 - (length(c) + 1) / 2;
  Rest cut = kNone;
  c = shift >= 0 ? shifted_up(c, 2 * shift) : shifted_down(c, -2 * shift, cut);
  Coef n = square_root(c);
  std::int64_t e = ideal - shift;
  if (cut == kNone && compare(multiply(n, n), c) == 0) {
    Rest none;
    n = shift >= 0 ? shifted_down(n, shift, none) : shifted_up(n, -shift);
    e = ideal;
  } else if (n[0] % 5 == 0) {
    increment(n);
  }
  return fixed(make_num(std::move(n), e), r, st);
}

// ---- exp, ln, log10, power ---------------------------------------------------------------------
// The functions called *_near work with `digits` digits; the last one or two may be wrong.
struct Rough {
  Rules r;
  Status st = 0;
  explicit Rough(std::int64_t digits) {
    r.prec = digits;
    r.emax = kMaxExponent;
    r.emin = -kMaxExponent;
  }
  Num add(const Num& a, const Num& b) { return plus(a, b, false, r, st); }
  Num sub(const Num& a, const Num& b) { return plus(a, b, true, r, st); }
  Num mul(const Num& a, const Num& b) { return times(a, b, r, st); }
  Num div(const Num& a, const Num& b) { return divided(a, b, r, st); }
  Num small(std::uint64_t n) { return make_num(from_u64(n)); }
};

inline Num exp_near(const Num& x, std::int64_t digits) {
  const std::int64_t shift = std::max<std::int64_t>(x.adjusted() + 2, 0);  // e^x = (e^(x / 10^shift))^(10^shift)
  Rough w(digits + shift + 5);
  Num part = x;
  part.e -= shift;
  Num sum = w.small(1), term = sum;
  for (std::uint64_t n = 1; !term.c.empty() && term.adjusted() > -w.r.prec - 2; ++n) {
    term = w.mul(term, part);
    term = w.div(term, w.small(n));
    sum = w.add(sum, term);
  }
  for (std::int64_t i = 0; i < shift; ++i) {
    const Num square = w.mul(sum, sum), fourth = w.mul(square, square);
    sum = w.mul(w.mul(fourth, fourth), square);
  }
  return sum;
}
// 2 * atanh(z) for a small z
inline Num twice_atanh(const Num& z, Rough& w) {
  const Num square = w.mul(z, z);
  Num power = w.add(z, z), sum = power;
  for (std::uint64_t n = 3; !power.c.empty(); n += 2) {
    power = w.mul(power, square);
    const Num term = w.div(power, w.small(n));
    if (term.c.empty() || term.adjusted() < sum.adjusted() - w.r.prec - 2) break;
    sum = w.add(sum, term);
  }
  return sum;
}
inline Num ln10_near(std::int64_t digits) {
  thread_local Num known;
  thread_local std::int64_t known_digits = 0;
  if (known_digits < digits) {
    Rough w(digits + 5);
    const auto part = [&](std::uint64_t factor, std::uint64_t below) {
      return w.mul(w.small(factor), twice_atanh(w.div(w.small(1), w.small(below)), w));
    };
    known = w.add(w.add(part(23, 31), part(17, 49)), part(10, 161));
    known_digits = digits;
  }
  return known;
}
inline Num ln_near(const Num& x, std::int64_t digits) {  // x > 0
  Rough w(digits + 5);
  std::int64_t tens = x.adjusted();
  Num m = x;
  m.e -= tens;  // 1 <= m < 10
  if (order(m, make_num({316}, -2)) > 0) --m.e, ++tens;
  Num result;
  const Num off = plus(m, w.small(1), true, Rough(length(m.c) + 3).r, w.st);  // exactly m - 1
  if (off.c.empty()) {
    result = off;
  } else if (off.adjusted() < -1) {
    result = twice_atanh(w.div(off, w.add(m, w.small(1))), w);
  } else {
    const std::string text = to_digits(m.c);
    const std::string head = text.substr(0, 17);
    double guess = std::log(std::strtod((head + "e" + std::to_string(m.adjusted() - static_cast<std::int64_t>(head.size()) + 1)).c_str(), nullptr));
    char buffer[40];
    std::snprintf(buffer, sizeof buffer, "%.17f", std::fabs(guess));
    std::string figures(buffer);
    figures.erase(figures.find('.'), 1);
    result = make_num(from_digits(figures), -17, guess < 0);
    for (std::int64_t good = 14; good < digits + 4; good *= 3) {  // Halley: three times as many good digits
      const Num e = exp_near(result, std::min(good * 3, digits) + 6);
      const Num step = w.div(w.sub(m, e), w.add(m, e));
      result = w.add(result, w.add(step, step));
    }
  }
  if (tens) {
    const Num whole = w.mul(ln10_near(digits + 22), make_num(from_u64(static_cast<std::uint64_t>(tens < 0 ? -tens : tens)), 0, tens < 0));
    result = w.add(result, whole);
  }
  return result;
}
// Rounds what near(digits) gives, asking for more digits while it is not clear in which direction.
template <class F>
Num rounded_correctly(F near, const Rules& given, Status& st) {
  Rules r = given;
  r.round = Rounding::HalfEven;
  Num x;
  for (std::int64_t extra = 8; extra < 200; extra *= 2) {
    x = near(r.prec + extra);
    const std::string digits = to_digits(x.c);
    if (static_cast<std::int64_t>(digits.size()) <= r.prec + 5) continue;
    const std::string_view tail = std::string_view(digits).substr(static_cast<std::size_t>(r.prec), static_cast<std::size_t>(extra) - 3);
    const std::string_view rest = tail.substr(1);
    const bool unclear = (rest.find_first_not_of('0') == std::string_view::npos && (tail[0] == '0' || tail[0] == '5')) ||
                         (rest.find_first_not_of('9') == std::string_view::npos && (tail[0] == '9' || tail[0] == '4'));
    if (!unclear) break;
  }
  return fixed(std::move(x), r, st);
}
inline Num exponential(const Num& a, const Rules& given, Status& st) {
  Num x;
  if (find_nan(a, given, st, x)) return x;
  if (a.infinite()) return a.neg ? make_num({}) : a;
  if (a.c.empty()) return make_num({1});
  Rules r = given;
  r.round = Rounding::HalfEven;
  const auto width = [](std::int64_t n) { return length(from_u64(static_cast<std::uint64_t>(n))); };
  const std::int64_t adjusted = a.adjusted();
  if (!a.neg && adjusted > width(std::min(r.emax + 1, kMaxExponent) * 3)) return fixed(make_num({1}, r.emax + 1), r, st);
  if (a.neg && adjusted > width(std::min(1 - r.etiny(), kMaxExponent) * 3)) return fixed(make_num({1}, r.etiny() - 1), r, st);
  if (adjusted < -r.prec - 1) {
    st |= kInexact | kRounded;
    return make_num(shifted_up(Coef{1}, r.prec - 1), 1 - r.prec);
  }
  return rounded_correctly([&](std::int64_t digits) { return exp_near(a, digits); }, given, st);
}
inline Num logarithm(const Num& a, bool ten, const Rules& given, Status& st) {
  Num x;
  if (find_nan(a, given, st, x)) return x;
  if (a.zero()) return infinity(true);
  if (a.neg) return invalid(st);
  if (a.infinite()) return a;
  Rules r = given;
  r.round = Rounding::HalfEven;
  if (trailing_zeros(a.c) == length(a.c) - 1 && [&] { Rest none; return shifted_down(a.c, length(a.c) - 1, none) == Coef{1}; }()) {
    const std::int64_t tens = a.adjusted();
    if (tens == 0 && !ten) return make_num({});
    if (ten) return fixed(make_num(from_u64(static_cast<std::uint64_t>(tens < 0 ? -tens : tens)), 0, tens < 0), r, st);
  }
  return rounded_correctly([&](std::int64_t digits) {
    const Num natural = ln_near(a, digits + 2);
    if (!ten) return natural;
    Rough w(digits + 2);
    return w.div(natural, ln10_near(digits + 2));
  }, given, st);
}

inline Num power_of_int(const Num& base, const Num& exponent, bool neg, const Rules& given, Status& st) {
  Rules r = given;
  r.prec += length(exponent.c) + exponent.e + 2;
  r.round = Rounding::HalfEven;
  r.clamp = false;
  Num x = base;
  Status mine = 0;
  if (exponent.neg) {
    ++r.prec;
    x = divided(make_num({1}), base, r, mine);
    st |= mine;
    if (mine & (kAnyInvalid | kDivisionByZero)) return quiet_nan();
  }
  Rest none;
  Coef n = exponent.e >= 0 ? shifted_up(exponent.c, exponent.e) : shifted_down(exponent.c, -exponent.e, none);
  std::vector<bool> bits;
  while (!n.empty()) bits.push_back(divide_small(n, 2) == 1);
  Num result = x;
  mine = 0;
  for (std::size_t i = bits.size() - 1; i-- > 0;) {
    result = times(result, result, r, mine);
    if (bits[i]) result = times(result, x, r, mine);
    if (!result.finite() || (result.c.empty() && (mine & kClamped))) break;
  }
  st |= mine;
  result.neg = neg;
  if (result.infinite()) result = make_num({1}, kMaxExponent, neg);  // for the rounding modes that stop before it
  return fixed(std::move(result), given, st);
}
inline Num power(const Num& a, const Num& b, const Rules& r, Status& st) {
  Num x;
  if (find_nan(a, b, r, st, x)) return x;
  const bool whole = b.integer(), neg = a.neg && b.odd();
  if (a.zero()) return b.zero() ? invalid(st) : b.neg ? infinity(neg) : make_num({}, 0, neg);
  if (a.neg && (!whole || b.infinite())) return invalid(st);
  const Num one = make_num({1});
  Num size = a;
  size.neg = false;
  const auto padded_one = [&](std::int64_t zeros) { return make_num(shifted_up(Coef{1}, zeros), -zeros, neg); };
  if (b.infinite()) {
    const int c = order(size, one);
    if (c == 0) {
      st |= kInexact | kRounded;
      return padded_one(r.prec - 1);
    }
    return (c < 0) == b.neg ? infinity(neg) : make_num({}, 0, neg);
  }
  if (a.infinite()) return b.zero() ? one : b.neg ? make_num({}, 0, neg) : infinity(neg);
  if (b.zero()) return one;
  if (a.finite() && order(size, one) == 0) {
    if (!whole) {
      st |= kInexact | kRounded;
      return padded_one(r.prec - 1);
    }
    if (!b.neg && a.e < 0) {  // 1.00 ** 3 is 1.000000
      const Num places = times(make_num(from_u64(static_cast<std::uint64_t>(-a.e))), b, Rough(60).r, st);
      const bool fits = order(places, make_num(from_u64(static_cast<std::uint64_t>(r.prec - 1)))) <= 0;
      if (!fits) {
        st |= kRounded;
        return padded_one(r.prec - 1);
      }
      Rest none;
      const Coef n = places.e >= 0 ? shifted_up(places.c, places.e) : shifted_down(places.c, -places.e, none);
      return padded_one(static_cast<std::int64_t>(n.empty() ? 0 : n[0] + (n.size() > 1 ? static_cast<std::uint64_t>(n[1]) * kBase : 0)));
    }
    return make_num({1}, 0, neg);
  }
  // Far out of range?  (These bounds, and the digits below, are CPython's: the last digit depends on them.)
  const auto width = [](std::int64_t n) { return length(from_u64(static_cast<std::uint64_t>(n < 0 ? -n : n))); };
  const std::int64_t t = size.adjusted();
  std::int64_t zeta;
  if (t > 0) zeta = width(t) - 1;
  else if (t < -1) zeta = width(t + 1) - 1;
  else zeta = plus(size, one, true, Rough(length(size.c) + 3).r, st).adjusted() - (t == 0 ? 2 : 1);
  const bool shrinks = (t < 0) != b.neg;
  if (width(shrinks ? r.etiny() : r.emax) < zeta + b.adjusted()) {
    return fixed(make_num({1}, shrinks ? r.etiny() - 1 : kMaxExponent, neg), r, st);
  }
  if (whole) return power_of_int(a, b, neg, r, st);
  Rules wide = r;
  wide.prec = std::max(length(a.c), r.prec) + 23;
  wide.round = Rounding::HalfEven;
  wide.emax = kMaxExponent, wide.emin = -kMaxExponent, wide.clamp = false;
  Status unseen = 0;
  x = exponential(times(logarithm(a, false, wide, unseen), b, wide, unseen), wide, unseen);
  st |= kInexact | kRounded;
  if (x.finite() && order(x, one) == 0) return fixed(padded_one(r.prec - 1), r, st);
  if (x.infinite()) x = make_num({1}, kMaxExponent, neg);
  return fixed(std::move(x), r, st);
}

// ---- Text ----------------------------------------------------------------------------------------
inline std::string special_text(const Num& x) {
  if (x.infinite()) return "Infinity";
  return (x.kind == Kind::Signaling ? "sNaN" : "NaN") + (x.c.empty() ? std::string() : to_digits(x.c));
}
inline std::string text_of(const Num& x, bool capitals = true, bool engineering = false) {
  const std::string sign = x.neg ? "-" : "";
  if (!x.finite()) return sign + special_text(x);
  const std::string digits = to_digits(x.c);
  const auto count = static_cast<std::int64_t>(digits.size());
  const std::int64_t left = x.e + count;
  std::int64_t point;
  if (x.e <= 0 && left > -6) point = left;
  else if (!engineering) point = 1;
  else if (x.c.empty()) point = ((left + 1) % 3 + 3) % 3 - 1;
  else point = ((left - 1) % 3 + 3) % 3 + 1;
  std::string s = sign;
  if (point <= 0) s += "0." + std::string(static_cast<std::size_t>(-point), '0') + digits;
  else if (point >= count) s += digits + std::string(static_cast<std::size_t>(point - count), '0');
  else s += digits.substr(0, static_cast<std::size_t>(point)) + "." + digits.substr(static_cast<std::size_t>(point));
  if (left != point) {
    const std::int64_t e = left - point;
    s += (capitals ? "E" : "e") + std::string(e < 0 ? "-" : "+") + std::to_string(e < 0 ? -e : e);
  }
  return s;
}
// "-1_000.5", "1e-3", "inf", "nan12"; false if it is no number.
inline bool parse(std::string_view given, Num& x, bool& too_long) {
  std::string s;
  for (const char c : py::detail::trim_ascii(given))
    if (c != '_') s += c >= 'A' && c <= 'Z' ? static_cast<char>(c + 32) : c;
  std::size_t i = 0;
  x = Num{};
  too_long = false;
  if (i < s.size() && (s[i] == '+' || s[i] == '-')) x.neg = s[i++] == '-';
  const std::string_view rest = std::string_view(s).substr(i);
  const auto numeric = [](std::string_view t) { return std::all_of(t.begin(), t.end(), [](char c) { return c >= '0' && c <= '9'; }); };
  if (rest == "inf" || rest == "infinity") {
    x.kind = Kind::Infinite;
    return true;
  }
  const bool signaling = rest.starts_with("snan");
  if (signaling || rest.starts_with("nan")) {
    x.kind = signaling ? Kind::Signaling : Kind::Quiet;
    const std::string_view payload = rest.substr(signaling ? 4 : 3);
    if (numeric(payload)) x.c = from_digits(payload);
    return numeric(payload);
  }
  std::string digits;
  bool any = false;
  for (; i < s.size() && s[i] >= '0' && s[i] <= '9'; ++i, any = true) digits += s[i];
  if (i < s.size() && s[i] == '.') {
    for (++i; i < s.size() && s[i] >= '0' && s[i] <= '9'; ++i, any = true) digits += s[i], --x.e;
  }
  if (!any) return false;
  x.c = from_digits(digits);
  if (i < s.size() && s[i] == 'e') {
    ++i;
    bool minus = false;
    if (i < s.size() && (s[i] == '+' || s[i] == '-')) minus = s[i++] == '-';
    std::string_view figures = std::string_view(s).substr(i);
    if (figures.empty() || !numeric(figures)) return false;
    while (figures.size() > 1 && figures[0] == '0') figures.remove_prefix(1);
    std::int64_t e = 0;
    if (figures.size() > 18) too_long = true;
    else for (const char c : figures) e = e * 10 + (c - '0');
    x.e += minus ? -e : e;
    return true;
  }
  return i == s.size();
}

// ---- Signals: the exceptions of a context --------------------------------------------------------
class SignalList final : public Object {  // [<class 'decimal.Inexact'>]
 public:
  explicit SignalList(std::string text) : text_(std::move(text)) {}
  Str py_type_name() override { return "list"; }
  std::string_view py_module() override { return "builtins"; }
  Str py_repr() override { return text_; }

 private:
  std::string text_;
};
class DecimalException : public PYRT_BASE ArithmeticError {
 public:
  Str py_type_name() override { return "DecimalException"; }
  std::string_view py_module() override { return "decimal"; }
};
#define PYRT_SIGNAL(name, ...)                                     \
  class name : __VA_ARGS__ {                                       \
   public:                                                         \
    Str py_type_name() override { return #name; }                  \
    std::string_view py_module() override { return "decimal"; }    \
  };
PYRT_SIGNAL(Clamped, public PYRT_BASE DecimalException)
PYRT_SIGNAL(Rounded, public PYRT_BASE DecimalException)
PYRT_SIGNAL(Inexact, public PYRT_BASE DecimalException)
PYRT_SIGNAL(Subnormal, public PYRT_BASE DecimalException)
PYRT_SIGNAL(InvalidOperation, public PYRT_BASE DecimalException)
PYRT_SIGNAL(DivisionByZero, public PYRT_BASE DecimalException, public PYRT_BASE ZeroDivisionError)
PYRT_SIGNAL(FloatOperation, public PYRT_BASE DecimalException, public PYRT_BASE TypeError)
PYRT_SIGNAL(Overflow, public PYRT_BASE Inexact, public PYRT_BASE Rounded)
PYRT_SIGNAL(Underflow, public PYRT_BASE Inexact, public PYRT_BASE Rounded, public PYRT_BASE Subnormal)
#undef PYRT_SIGNAL

struct Signal {
  const char* name;
  Status bits;
};
inline constexpr Signal kConditions[] = {{"InvalidOperation", kInvalidOperation}, {"ConversionSyntax", kConversionSyntax},
                                         {"DivisionImpossible", kDivisionImpossible}, {"DivisionUndefined", kDivisionUndefined},
                                         {"InvalidContext", kInvalidContext}};
inline constexpr Signal kSignals[] = {{"InvalidOperation", kAnyInvalid}, {"FloatOperation", kFloatOperation},
                                      {"DivisionByZero", kDivisionByZero}, {"Overflow", kOverflow}, {"Underflow", kUnderflow},
                                      {"Subnormal", kSubnormal}, {"Inexact", kInexact}, {"Rounded", kRounded}, {"Clamped", kClamped}};
[[noreturn]] PYRT_COLD inline void raise_signal(Status st) {
  std::string text;
  const auto tell = [&](const char* name) { text += (text.empty() ? "<class 'decimal." : ", <class 'decimal.") + std::string(name) + "'>"; };
  for (const Signal& s : kConditions)
    if (st & s.bits) tell(s.name);
  for (const Signal& s : kSignals)
    if (s.bits != kAnyInvalid && (st & s.bits)) tell(s.name);
  const Any list(Ref<Object>(new SignalList("[" + text + "]")));
  if (st & kAnyInvalid) throw_new<InvalidOperation>(list);
  if (st & kFloatOperation) throw_new<FloatOperation>(list);
  if (st & kDivisionByZero) throw_new<DivisionByZero>(list);
  if (st & kOverflow) throw_new<Overflow>(list);
  if (st & kUnderflow) throw_new<Underflow>(list);
  if (st & kSubnormal) throw_new<Subnormal>(list);
  if (st & kInexact) throw_new<Inexact>(list);
  if (st & kRounded) throw_new<Rounded>(list);
  throw_new<Clamped>(list);
}
inline Status signal_bits(const Any& key) {
  const std::string name = repr(key).to_std();
  for (const Signal& s : kSignals)
    if (name == "<class 'decimal." + std::string(s.name) + "'>") return s.bits;
  throw_error<KeyError>("invalid error flag");
}

// ---- Rounding modes --------------------------------------------------------------------------------
#define PYRT_ROUNDINGS(X)                                                                                            \
  X(ROUND_UP, Up) X(ROUND_DOWN, Down) X(ROUND_CEILING, Ceiling) X(ROUND_FLOOR, Floor) X(ROUND_HALF_UP, HalfUp)       \
  X(ROUND_HALF_DOWN, HalfDown) X(ROUND_HALF_EVEN, HalfEven) X(ROUND_05UP, ZeroFiveUp)
#define X(name, value) inline const Str name = #name;
PYRT_ROUNDINGS(X)
#undef X
inline const char* rounding_name(Rounding how) {
  switch (how) {
#define X(name, value) \
  case Rounding::value: return #name;
    PYRT_ROUNDINGS(X)
#undef X
  }
  return "";
}
inline Rounding rounding_named(const Any& given) {
  if (given.is_str()) {
    const std::string_view name = given.as_str().view();
#define X(known, value) \
  if (name == #known) return Rounding::value;
    PYRT_ROUNDINGS(X)
#undef X
  }
  throw_type_error("valid values for rounding are:\n  [ROUND_CEILING, ROUND_FLOOR, ROUND_UP, ROUND_DOWN,\n"
                   "   ROUND_HALF_UP, ROUND_HALF_DOWN, ROUND_HALF_EVEN,\n   ROUND_05UP]");
}
#undef PYRT_ROUNDINGS

inline const Int MAX_PREC = kMaxExponent, MAX_EMAX = kMaxExponent, MIN_EMIN = -kMaxExponent, MIN_ETINY = -2 * kMaxExponent + 1;

class Decimal;
class Context;
using D = Ref<Decimal>;
using C = Ref<Context>;

inline Num num_of(const Int& n) {
#ifdef PYRT_BIGINT
  const std::string s = repr(n).to_std();
  return s[0] == '-' ? make_num(from_digits(std::string_view(s).substr(1)), 0, true) : make_num(from_digits(s));
#else
  const std::int64_t v = n.to_i64();
  return make_num(from_u64(v < 0 ? 0 - static_cast<std::uint64_t>(v) : static_cast<std::uint64_t>(v)), 0, v < 0);
#endif
}
// Every float is a decimal number, if you write out all digits.
inline Num num_of(double x) {
  if (std::isnan(x)) return {{}, 0, std::signbit(x), Kind::Quiet};
  if (std::isinf(x)) return infinity(x < 0);
  int e = 0;
  auto mantissa = static_cast<std::uint64_t>(std::ldexp(std::frexp(std::fabs(x), &e), 53));
  if (!mantissa) return make_num({}, 0, std::signbit(x));
  e -= 53;
  for (; mantissa % 2 == 0 && e < 0; mantissa /= 2) ++e;
  Num result = make_num(from_u64(mantissa), std::min(e, 0), std::signbit(x));
  for (int left = std::abs(e); left > 0;) {
    const int step = std::min(left, e > 0 ? 29 : 12);
    std::uint32_t by = 1;
    for (int i = 0; i < step; ++i) by *= e > 0 ? 2 : 5;
    multiply_small(result.c, by);
    left -= step;
  }
  return result;
}
inline Int int_of(const Num& x, Rounding how) {
  if (x.nan()) throw_value_error("cannot convert NaN to integer");
  if (x.infinite()) throw_error<OverflowError>("cannot convert Infinity to integer");
#ifndef PYRT_BIGINT
  if (!x.c.empty() && x.adjusted() > 20) return parse_int("99999999999999999999999", 10);  // raises OverflowError
#endif
  Rest rest;
  const Num whole = rescaled(x, 0, how, rest);
  return parse_int((whole.neg ? "-" : "") + to_digits(whole.c), 10);
}
inline std::int64_t to_small(const Any& n, const char* wrong, std::int64_t least, std::int64_t most) {
  if (!n.is_int() && !n.is_bool()) throw_type_error("an integer is required, got '" + type_name(n).to_std() + "'");
  const Int v = n.as_int();
  if (v < Int(least) || Int(most) < v) throw_value_error(wrong);
  return v.to_i64();
}

// ctx.flags and ctx.traps
class SignalDict final : public Object {
 public:
  explicit SignalDict(Status bits = 0) : bits(bits) {}
  Status bits;

  bool __getitem__(const Any& key) const { return bits & signal_bits(key); }
  void __setitem__(const Any& key, const Any& value) {
    const Status s = signal_bits(key);
    bits = truthy(value) ? bits | s : bits & ~s;
  }
  void set(const Any& key, const Any& value) { __setitem__(key, value); }
  Str py_type_name() override { return "SignalDict"; }
  std::string_view py_module() override { return "decimal"; }
  Str py_repr() override {
    std::string s;
    for (const Signal& signal : kSignals)
      s += (s.empty() ? "" : ", ") + std::string("<class 'decimal.") + signal.name + "'>:" + (bits & signal.bits ? "True" : "False");
    return "{" + s + "}";
  }
  Int py_len() override { return 9; }
  bool py_bool() override { return true; }
  bool py_eq(const Any& other) override {
    const auto* d = dynamic_cast<SignalDict*>(other.object());
    return d && d->bits == bits;
  }
  Any py_getitem(const Any& key) override { return __getitem__(key); }
  void py_setitem(const Any& key, const Any& value) override { __setitem__(key, value); }
};

class Context final : public Object {
 public:
  Rules rules;
  Ref<SignalDict> flags_ = make<SignalDict>(), traps_ = make<SignalDict>(kAnyInvalid | kDivisionByZero | kOverflow);

  explicit Context(const Any& prec = None, const Any& rounding = None, const Any& emin = None, const Any& emax = None,
                   const Any& capitals = None, const Any& clamp = None, const Any& flags = None, const Any& traps = None) {
    set("prec", prec), set("rounding", rounding), set("Emin", emin), set("Emax", emax), set("capitals", capitals), set("clamp", clamp);
    set("flags", flags), set("traps", traps);
  }
  // Changes one setting; None leaves it as it is.
  bool set(std::string_view name, const Any& value) {
    if (is_none(value)) return true;
    if (name == "prec") rules.prec = to_small(value, "valid range for prec is [1, MAX_PREC]", 1, kMaxExponent);
    else if (name == "Emin") rules.emin = to_small(value, "valid range for Emin is [MIN_EMIN, 0]", -kMaxExponent, 0);
    else if (name == "Emax") rules.emax = to_small(value, "valid range for Emax is [0, MAX_EMAX]", 0, kMaxExponent);
    else if (name == "capitals") rules.capitals = to_small(value, "valid values for capitals are 0 or 1", 0, 1) == 1;
    else if (name == "clamp") rules.clamp = to_small(value, "valid values for clamp are 0 or 1", 0, 1) == 1;
    else if (name == "rounding") rules.round = rounding_named(value);
    else if (name == "flags") flags_ = signals(value);
    else if (name == "traps") traps_ = signals(value);
    else return false;
    return true;
  }
  // Keeps what happened; raises it if the program wants that.
  void report(Status st) {
    if (!st) return;
    if (st & kAnyInvalid) flags_->bits |= kAnyInvalid;
    flags_->bits |= st;
    if (st & traps_->bits) raise_signal(st & traps_->bits);
  }

  Int prec() const { return rules.prec; }
  Int Emin() const { return rules.emin; }
  Int Emax() const { return rules.emax; }
  Int capitals() const { return rules.capitals ? 1 : 0; }
  Int clamp() const { return rules.clamp ? 1 : 0; }
  Str rounding() const { return rounding_name(rules.round); }
  Ref<SignalDict> flags() const { return flags_; }
  Ref<SignalDict> traps() const { return traps_; }
  void set_prec(const Any& v) { need("prec", v); }
  void set_Emin(const Any& v) { need("Emin", v); }
  void set_Emax(const Any& v) { need("Emax", v); }
  void set_capitals(const Any& v) { need("capitals", v); }
  void set_clamp(const Any& v) { need("clamp", v); }
  void set_rounding(const Any& v) { need("rounding", v); }
  void set_flags(const Any& v) { need("flags", v); }
  void set_traps(const Any& v) { need("traps", v); }

  Int Etiny() const { return rules.etiny(); }
  Int Etop() const { return rules.etop(); }
  void clear_flags() { flags_->bits = 0; }
  void clear_traps() { traps_->bits = 0; }
  C copy() const {
    C c = make<Context>();
    c->rules = rules;
    c->flags_->bits = flags_->bits;
    c->traps_->bits = traps_->bits;
    return c;
  }

  // The operations with the settings of this context
  template <class T = Int> D create_decimal(const T& value = 0);
  D create_decimal_from_float(double value);
#define X(name) template <class A> D name(const A& a);
#define Y(name) template <class A, class B> D name(const A& a, const B& b);
#define PYRT_CONTEXT_ONE(X) X(plus) X(minus) X(abs) X(sqrt) X(exp) X(ln) X(log10) X(normalize) X(to_integral_value) X(to_integral_exact) X(next_plus) X(next_minus)
#define PYRT_CONTEXT_TWO(Y) Y(add) Y(subtract) Y(multiply) Y(divide) Y(divide_int) Y(remainder) Y(remainder_near) Y(power) Y(compare) Y(max) Y(min) Y(quantize)
  PYRT_CONTEXT_ONE(X)
  PYRT_CONTEXT_TWO(Y)
#undef X
#undef Y
  template <class A, class B, class T> D fma(const A& a, const B& b, const T& c);
  template <class A> Str to_sci_string(const A& a);
  template <class A> Str to_eng_string(const A& a);

  Str py_type_name() override { return "Context"; }
  std::string_view py_module() override { return "decimal"; }
  Ref<Object> py_copy(CopyMemo*) override { return Ref<Object>(copy()); }
  Str py_repr() override {
    const auto list = [](Status bits) {  // in the order of the bits
      std::string s;
      const auto tell = [&](const char* name) { s += (s.empty() ? "" : ", ") + std::string(name); };
      if (bits & kClamped) tell("Clamped");
      if (bits & kAnyInvalid) tell("InvalidOperation");
      if (bits & kDivisionByZero) tell("DivisionByZero");
      if (bits & kInexact) tell("Inexact");
      if (bits & kFloatOperation) tell("FloatOperation");
      if (bits & kOverflow) tell("Overflow");
      if (bits & kRounded) tell("Rounded");
      if (bits & kSubnormal) tell("Subnormal");
      if (bits & kUnderflow) tell("Underflow");
      return "[" + s + "]";
    };
    return fmt("Context(prec={}, rounding={}, Emin={}, Emax={}, capitals={}, clamp={}, flags={}, traps={})", prec(), rounding(), Emin(),
               Emax(), capitals(), clamp(), Str(list(flags_->bits)), Str(list(traps_->bits)));
  }
  Any py_getattr(std::string_view name) override {
    if (name == "prec") return prec();
    if (name == "rounding") return rounding();
    if (name == "Emin") return Emin();
    if (name == "Emax") return Emax();
    if (name == "capitals") return capitals();
    if (name == "clamp") return clamp();
    if (name == "flags") return Any(flags_);
    if (name == "traps") return Any(traps_);
    return Object::py_getattr(name);
  }
  void py_setattr(std::string_view name, const Any& value) override {
    if (is_none(value) || !set(name, value)) Object::py_setattr(name, value);
  }

 private:
  void need(std::string_view name, const Any& value) {
    if (is_none(value)) throw_type_error("an integer is required");
    set(name, value);
  }
  static Ref<SignalDict> signals(const Any& given) {  // [Inexact, Overflow], or the flags of another context
    if (const auto* d = dynamic_cast<SignalDict*>(given.object())) return make<SignalDict>(d->bits);
    if (given.is_int()) throw_type_error("argument must be a signal dict");
    Status bits = 0;
    if (const Any dict = given; dict.object() && dict.object()->py_is_dict()) {
      for (const Any& key : iter_any(given))
        if (truthy(given.getitem(key))) bits |= signal_bits(key);
    } else {
      for (const Any& key : iter_any(given)) bits |= signal_bits(key);
    }
    return make<SignalDict>(bits);
  }
};

inline C new_context(std::int64_t prec, Rounding round, Status traps) {
  C c = make<Context>();
  c->rules.prec = prec;
  c->rules.round = round;
  c->traps_->bits = traps;
  return c;
}
inline const C DefaultContext = make<Context>();
inline const C BasicContext = new_context(9, Rounding::HalfUp, kAnyInvalid | kDivisionByZero | kOverflow | kUnderflow | kClamped);
inline const C ExtendedContext = new_context(9, Rounding::HalfEven, 0);

inline thread_local C current;
inline const C& getcontext() {
  if (is_none(current)) current = DefaultContext->copy(), current->clear_flags();
  return current;
}
inline void setcontext(const C& context) {
  if (is_none(context)) throw_type_error("optional argument must be a context");
  const bool shared = context.get() == DefaultContext.get() || context.get() == BasicContext.get() || context.get() == ExtendedContext.get();
  current = context;
  if (shared) current = context->copy(), current->clear_flags();
}
inline const C& chosen(const C& context) { return is_none(context) ? getcontext() : context; }

// with localcontext() as ctx: ctx.prec = 50
class LocalContext final : public Object {
 public:
  explicit LocalContext(C mine) : mine_(std::move(mine)) {}
  C __enter__() {
    before_ = getcontext();
    current = mine_;
    return mine_;
  }
  void __exit__(const Any& = None, const Any& = None, const Any& = None) { current = before_; }
  Str py_type_name() override { return "ContextManager"; }
  std::string_view py_module() override { return "decimal"; }
  Any py_enter() override { return Any(__enter__()); }
  bool py_exit(const Any&, const Any&, const Any&) override { return __exit__(), false; }

 private:
  C mine_, before_;
};
inline Ref<LocalContext> localcontext(const C& ctx = None, const Any& prec = None, const Any& rounding = None, const Any& Emin = None,
                                      const Any& Emax = None, const Any& capitals = None, const Any& clamp = None,
                                      const Any& flags = None, const Any& traps = None) {
  C c = chosen(ctx)->copy();
  c->set("prec", prec), c->set("rounding", rounding), c->set("Emin", Emin), c->set("Emax", Emax), c->set("capitals", capitals);
  c->set("clamp", clamp), c->set("flags", flags), c->set("traps", traps);
  return make<LocalContext>(c);
}

// d.as_tuple()
class DecimalTuple final : public Object {
 public:
  DecimalTuple(const Int& s, const Any& d, const Any& e) : sign_(s), digits_(None), exponent_(e) {
    std::vector<Int> all;
    for (const Any& x : iter_any(d)) all.push_back(to_index(x));
    digits_ = VTuple<Int>::from(std::move(all));
  }
  Int sign() const { return sign_; }
  VTuple<Int> digits() const { return digits_; }
  Any exponent() const { return exponent_; }
  VTuple<Any> fields() const { return VTuple<Any>{Any(sign_), Any(digits_), exponent_}; }
  Int __len__() const { return 3; }
  Any __getitem__(const Int& i) const { return Any(fields()).getitem(Any(i)); }
  Iter<Any> __iter__() const { return Iter<Any>(fields()); }
  Str py_type_name() override { return "DecimalTuple"; }
  std::string_view py_module() override { return "decimal"; }
  Str py_repr() override { return fmt("DecimalTuple(sign={}, digits={}, exponent={})", sign_, digits_, repr(exponent_)); }
  Int py_len() override { return 3; }
  bool py_is_tuple() override { return true; }
  Int py_hash() override { return hash(fields()); }
  bool py_eq(const Any& other) override {
    const auto* t = dynamic_cast<DecimalTuple*>(other.object());
    return eq(Any(fields()), t ? Any(t->fields()) : other);
  }
  Any py_getitem(const Any& key) override { return Any(fields()).getitem(key); }
  Iter<Any> py_iter() override { return Iter<Any>(fields()); }
  Any py_getattr(std::string_view name) override {
    if (name == "sign") return sign_;
    if (name == "digits") return Any(digits_);
    if (name == "exponent") return exponent_;
    return Object::py_getattr(name);
  }

 private:
  Int sign_;
  VTuple<Int> digits_;
  Any exponent_;
};

class Decimal final : public Object {
 public:
  const Num v;

  explicit Decimal(Num x) : v(std::move(x)) {}
  // Decimal(), Decimal("1.10"), Decimal(5), Decimal(0.1), Decimal((0, (1, 5), -1)): always exact
  template <class T = Int>
    requires(!std::same_as<T, Num>)
  explicit Decimal(const T& value = 0, const C& context = None) : v(exactly(Any(value), chosen(context))) {}

  static D of(Num x) { return D(new Decimal(std::move(x))); }
  static D from_float(double x) { return of(num_of(x)); }
  static D from_float(const Int& x) { return of(num_of(x)); }

  // A value for the constructor
  static Num exactly(const Any& x, const C& context) {
    if (const auto* d = dynamic_cast<Decimal*>(x.object())) return d->v;
    if (x.is_int() || x.is_bool()) return num_of(x.as_int());
    if (x.is_str()) {
      Num n;
      bool too_long;
      if (!parse(ascii_digits(x.as_str()), n, too_long)) {
        context->report(kConversionSyntax);
        return quiet_nan();
      }
      if (too_long || (n.finite() && !n.c.empty() && (n.adjusted() > kMaxExponent || n.e < -2 * kMaxExponent + 1))) {
        context->report(kInvalidOperation);
        return quiet_nan();
      }
      return n;
    }
    if (x.is_float()) {
      context->report(kFloatOperation);
      return num_of(x.as_float());
    }
    if (x.object() && (x.object()->py_is_tuple() || type_name(x).view() == "tuple" || type_name(x).view() == "list")) return from_tuple(x);
    throw_type_error("conversion from " + type_name(x).to_std() + " to Decimal is not supported");
  }
  // The other number of an operation: a Decimal or an int
  static bool operand(const Any& x, Num& n) {
    if (const auto* d = dynamic_cast<Decimal*>(x.object())) return n = d->v, true;
    if (x.is_int() || x.is_bool()) return n = num_of(x.as_int()), true;
    return false;
  }
  template <class T>
  static Num needed(const T& x) {
    if constexpr (std::same_as<T, D>) {
      if (x.get()) return x->v;
    }
    Num n;
    const Any value(x);
    if (!operand(value, n)) throw_type_error("conversion from " + type_name(value).to_std() + " to Decimal is not supported");
    return n;
  }
  // Runs an operation with the rules of a context.
  template <class F>
  static D run(const C& context, F operation) {
    const C& c = chosen(context);
    Status st = 0;
    Num x = operation(c->rules, st);
    if (st) c->report(st);
    return of(std::move(x));
  }

  // ---- methods
  template <class T>
  D quantize(const T& exp, const Str& rounding = None, const C& context = None) const {
    const Num e = needed(exp);
    return run(context, [&](Rules r, Status& st) {
      if (!is_none(rounding)) r.round = rounding_named(Any(rounding));
      return quantized(v, e, r, st);
    });
  }
  D normalize(const C& context = None) const { return run(context, [&](const Rules& r, Status& st) { return reduced(v, r, st); }); }
  D sqrt(const C& context = None) const { return run(context, [&](const Rules& r, Status& st) { return root(v, r, st); }); }
  D exp(const C& context = None) const { return run(context, [&](const Rules& r, Status& st) { return exponential(v, r, st); }); }
  D ln(const C& context = None) const { return run(context, [&](const Rules& r, Status& st) { return logarithm(v, false, r, st); }); }
  D log10(const C& context = None) const { return run(context, [&](const Rules& r, Status& st) { return logarithm(v, true, r, st); }); }
  D logb(const C& context = None) const {
    return run(context, [&](const Rules& r, Status& st) {
      Num x;
      if (find_nan(v, r, st, x)) return x;
      if (v.infinite()) return infinity();
      if (v.c.empty()) return st |= kDivisionByZero, infinity(true);
      const std::int64_t a = v.adjusted();
      return fixed(make_num(from_u64(static_cast<std::uint64_t>(a < 0 ? -a : a)), 0, a < 0), r, st);
    });
  }
  D to_integral_value(const Str& rounding = None, const C& context = None) const { return whole(rounding, context, false); }
  D to_integral(const Str& rounding = None, const C& context = None) const { return whole(rounding, context, false); }
  D to_integral_exact(const Str& rounding = None, const C& context = None) const { return whole(rounding, context, true); }
  template <class A, class B>
  D fma(const A& other, const B& third, const C& context = None) const {
    const Num b = needed(other), c = needed(third);
    return run(context, [&](const Rules& r, Status& st) {
      Num x;
      if (v.kind != Kind::Signaling && b.kind != Kind::Signaling && c.kind == Kind::Signaling && !v.nan() && !b.nan()) {
        return find_nan(c, r, st, x), x;
      }
      Rules wide = r;
      wide.prec = kMaxExponent, wide.emax = 2 * kMaxExponent, wide.emin = -2 * kMaxExponent;
      x = times(v, b, wide, st);
      if (st & kInvalidOperation) return x;
      return plus(x, c, false, r, st);
    });
  }
  template <class T>
  D compare(const T& other, const C& context = None) const {
    const Num b = needed(other);
    return run(context, [&](const Rules& r, Status& st) {
      Num x;
      if (find_nan(v, b, r, st, x)) return x;
      const int c = order(v, b);
      return make_num(c ? Coef{1} : Coef{}, 0, c < 0);
    });
  }
  template <class T>
  D compare_total(const T& other, const C& = None) const {
    const int c = total_order(v, needed(other));
    return of(make_num(c ? Coef{1} : Coef{}, 0, c < 0));
  }
  template <class T>
  D max(const T& other, const C& context = None) const { return extreme(needed(other), context, 1); }
  template <class T>
  D min(const T& other, const C& context = None) const { return extreme(needed(other), context, -1); }
  template <class T>
  D remainder_near(const T& other, const C& context = None) const {
    const Num b = needed(other);
    return run(context, [&](const Rules& r, Status& st) { return decimal::remainder_near(v, b, r, st); });
  }
  template <class T>
  D scaleb(const T& other, const C& context = None) const {
    const Num b = needed(other);
    return run(context, [&](const Rules& r, Status& st) {
      Num x;
      if (find_nan(v, b, r, st, x)) return x;
      const std::int64_t most = 2 * (r.emax + r.prec);
      if (!b.finite() || b.e != 0 || b.c.size() > 2) return invalid(st);
      std::int64_t n = 0;
      for (std::size_t i = b.c.size(); i-- > 0;) n = n * kBase + b.c[i];
      if (n > most) return invalid(st);
      if (v.infinite()) return v;
      x = v;
      x.e += b.neg ? -n : n;
      return fixed(std::move(x), r, st);
    });
  }
  template <class T>
  bool same_quantum(const T& other, const C& = None) const {
    const Num b = needed(other);
    if (!v.finite() || !b.finite()) return (v.infinite() && b.infinite()) || (v.nan() && b.nan());
    return v.e == b.e;
  }
  D next_plus(const C& context = None) const { return next(context, false); }
  D next_minus(const C& context = None) const { return next(context, true); }

  D copy_abs() const { return with_sign(false); }
  D copy_negate() const { return with_sign(!v.neg); }
  template <class T>
  D copy_sign(const T& other, const C& = None) const { return with_sign(needed(other).neg); }
  D canonical() const { return of(v); }
  D conjugate() const { return of(v); }
  bool is_finite() const { return v.finite(); }
  bool is_infinite() const { return v.infinite(); }
  bool is_nan() const { return v.nan(); }
  bool is_qnan() const { return v.kind == Kind::Quiet; }
  bool is_snan() const { return v.kind == Kind::Signaling; }
  bool is_signed() const { return v.neg; }
  bool is_zero() const { return v.zero(); }
  bool is_canonical() const { return true; }
  bool is_normal(const C& context = None) const { return v.finite() && !v.c.empty() && v.adjusted() >= chosen(context)->rules.emin; }
  bool is_subnormal(const C& context = None) const { return v.finite() && !v.c.empty() && v.adjusted() < chosen(context)->rules.emin; }
  Str number_class(const C& context = None) const {
    if (v.nan()) return is_snan() ? "sNaN" : "NaN";
    const std::string sign = v.neg ? "-" : "+";
    return sign + (v.infinite() ? "Infinity" : v.c.empty() ? "Zero" : is_subnormal(context) ? "Subnormal" : "Normal");
  }
  Int adjusted() const { return v.finite() ? v.adjusted() : 0; }
  D radix() const { return of(make_num({10})); }
  Tuple<Int, Int> as_integer_ratio() const {
    if (v.nan()) throw_value_error("cannot convert NaN to integer ratio");
    if (v.infinite()) throw_error<OverflowError>("cannot convert Infinity to integer ratio");
    if (v.c.empty()) return {0, 1};
    Num top = v;
    Coef below{1};
    if (top.e < 0) {  // take the twos and fives out of the power of ten
      std::int64_t twos = -top.e, fives = twos;
      while (twos > 0 && top.c[0] % 2 == 0) divide_small(top.c, 2), --twos;
      while (fives > 0 && top.c[0] % 5 == 0) divide_small(top.c, 5), --fives;
      for (; twos > 0; --twos) multiply_small(below, 2);
      for (; fives > 0; --fives) multiply_small(below, 5);
      top.e = 0;
    }
    return {int_of(top, Rounding::Down), int_of(make_num(below), Rounding::Down)};
  }
  Ref<DecimalTuple> as_tuple() const {
    std::vector<Any> digits;
    if (!v.nan() || !v.c.empty())
      for (const char c : to_digits(v.infinite() ? Coef{} : v.c)) digits.push_back(Int(c - '0'));
    const Any e = v.finite() ? Any(Int(v.e)) : Any(Str(v.infinite() ? "F" : is_snan() ? "N" : "n"));
    return make<DecimalTuple>(Int(v.neg ? 1 : 0), Any(VTuple<Any>::from(std::move(digits))), e);
  }
  Str to_eng_string(const C& context = None) const { return text_of(v, chosen(context)->rules.capitals, true); }

  D round_to(const Int& digits) const {
    return run(None, [&](const Rules& r, Status& st) { return quantized(v, make_num({1}, -digits.to_i64()), r, st); });
  }
  Int to_int(Rounding how) const { return int_of(v, how); }
  double to_float() const {
    if (is_snan()) throw_value_error("cannot convert signaling NaN to float");
    if (v.nan()) return v.neg ? -std::nan("") : std::nan("");
    return std::strtod(text_of(v).c_str(), nullptr);
  }

  // ---- what every object can do
  Str py_type_name() override { return "Decimal"; }
  std::string_view py_module() override { return "decimal"; }
  Ref<Object> py_copy(CopyMemo*) override { return Ref<Object>(this); }  // it cannot change
  Str py_str() override { return text_of(v, getcontext()->rules.capitals); }
  Str py_repr() override { return "Decimal('" + text_of(v, getcontext()->rules.capitals) + "')"; }
  Str py_format(const Str& spec) override;
  bool py_bool() override { return !v.zero(); }
  double py_float() override { return to_float(); }
  Int py_int() override { return to_int(Rounding::Down); }
  Int py_hash() override {
    if (is_snan()) throw_type_error("Cannot hash a signaling NaN value");
    if (v.nan()) return Object::py_hash();
    if (v.infinite()) return v.neg ? -314159 : 314159;
    __extension__ typedef unsigned __int128 u128;
    const auto times = [](std::uint64_t a, std::uint64_t b) { return static_cast<std::uint64_t>(static_cast<u128>(a) * b % kHashModulus); };
    std::uint64_t h = 0;
    for (std::size_t i = v.c.size(); i-- > 0;) h = (times(h, kBase) + v.c[i]) % kHashModulus;
    constexpr auto period = static_cast<std::int64_t>(kHashModulus - 1);  // 10**period is 1
    std::uint64_t base = 10;
    for (auto e = static_cast<std::uint64_t>((v.e % period + period) % period); e; e >>= 1, base = times(base, base))
      if (e & 1) h = times(h, base);
    const auto result = static_cast<std::int64_t>(h);
    return v.neg ? (result == 1 ? -2 : -result) : result;
  }
  bool py_eq(const Any& other) override {
    Num b;
    if (!comparable(other, b, true)) return false;
    if (v.nan() || b.nan()) {
      if (is_snan() || b.kind == Kind::Signaling) getcontext()->report(kInvalidOperation);
      return false;
    }
    return order(scaled(other), b) == 0;
  }
  bool py_lt(const Any& other) override { Num b; return comparable(other, b, false) ? less(other, b, [](int c) { return c < 0; }) : Object::py_lt(other); }
  bool py_le(const Any& other) override { Num b; return comparable(other, b, false) ? less(other, b, [](int c) { return c <= 0; }) : Object::py_le(other); }
  bool py_gt(const Any& other) override { Num b; return comparable(other, b, false) ? less(other, b, [](int c) { return c > 0; }) : Object::py_gt(other); }
  bool py_ge(const Any& other) override { Num b; return comparable(other, b, false) ? less(other, b, [](int c) { return c >= 0; }) : Object::py_ge(other); }
  [[gnu::cold]] bool py_binop(BinOp op, const Any& other, bool reflected, Any& result) override;
  [[gnu::cold]] bool py_divmod(const Any& other, bool reflected, Any& result) override;
  bool py_has_divmod() override { return true; }
  bool py_unary(UnaryOp op, Any& result) override;
  bool py_hasattr(std::string_view name) override {
    return name == "__float__" || name == "__int__" || name == "__floor__" || name == "__ceil__" || name == "__trunc__" || name == "__round__" ||
           name == "quantize" || name == "as_tuple" || name == "as_integer_ratio" || Object::py_hasattr(name);
  }
  [[gnu::cold]] Any py_call_method(std::string_view name, const Args& args) override;

 private:
  static Num from_tuple(const Any& given) {
    std::vector<Any> parts;
    for (const Any& x : iter_any(given)) parts.push_back(x);
    if (parts.size() != 3) throw_value_error("argument must be a sequence of length 3");
    if (!parts[0].is_int() || (parts[0].as_int() != Int(0) && parts[0].as_int() != Int(1))) throw_value_error("sign must be an integer with the value 0 or 1");
    Num n;
    n.neg = parts[0].as_int() == Int(1);
    if (parts[2].is_str()) {
      const std::string_view kind = parts[2].as_str().view();
      if (kind != "F" && kind != "n" && kind != "N") throw_value_error("string argument in the third position must be 'F', 'n' or 'N'");
      n.kind = kind == "F" ? Kind::Infinite : kind == "n" ? Kind::Quiet : Kind::Signaling;
    } else if (parts[2].is_int()) {
      n.e = parts[2].as_int().to_i64();
    } else {
      throw_value_error("exponent must be an integer");
    }
    std::string digits;
    for (const Any& d : iter_any(parts[1])) {
      if (!d.is_int() || d.as_int() < Int(0) || Int(9) < d.as_int()) throw_value_error("coefficient must be a tuple of digits");
      digits += static_cast<char>('0' + d.as_int().to_i64());
    }
    if (!n.infinite()) n.c = from_digits(digits);
    return n;
  }
  // The digits of other scripts are digits, too.
  static std::string ascii_digits(const Str& text) {
    const std::string_view s = text.view();
    if (std::all_of(s.begin(), s.end(), [](char c) { return static_cast<unsigned char>(c) < 0x80; })) return std::string(s);
    std::string out;
    for (const Str& c : text.strip()) out += c.view().size() > 1 && c.isdecimal() ? repr(parse_int(c.view(), 10)).to_std() : c.to_std();
    return out;
  }
  D whole(const Str& rounding, const C& context, bool tell) const {
    return run(context, [&](const Rules& r, Status& st) {
      return to_whole(v, r, is_none(rounding) ? r.round : rounding_named(Any(rounding)), tell, st);
    });
  }
  D with_sign(bool neg) const {
    Num x = v;
    x.neg = neg;
    return of(std::move(x));
  }
  D extreme(const Num& b, const C& context, int wanted) const {
    return run(context, [&](const Rules& r, Status& st) {
      Num x;
      if (v.nan() || b.nan()) {
        if (v.kind == Kind::Quiet && !b.nan()) return fixed(b, r, st);
        if (b.kind == Kind::Quiet && !v.nan()) return fixed(v, r, st);
        return find_nan(v, b, r, st, x), x;
      }
      int c = order(v, b);
      if (c == 0) c = total_order(v, b);
      return fixed(c * wanted >= 0 ? v : b, r, st);
    });
  }
  D next(const C& context, bool down) const {
    return run(context, [&](Rules r, Status& st) {
      Num x;
      if (find_nan(v, r, st, x)) return x;
      if (v.infinite() && v.neg == down) return v;
      if (v.infinite()) return make_num(subtract(shifted_up(Coef{1}, r.prec), Coef{1}), r.etop(), v.neg);
      r.round = down ? Rounding::Floor : Rounding::Ceiling;
      Status mine = 0;
      x = fixed(v, r, mine);
      if (mine & kInexact) return x;
      return plus(v, make_num({1}, r.etiny() - 1), down, r, mine);
    });
  }
  // Can it be compared?  A Fraction is compared as self * denominator with its numerator.
  bool comparable(const Any& other, Num& b, bool equality) const {
    if (operand(other, b)) return true;
    if (other.is_float()) {
      const C& c = getcontext();
      if (equality) c->flags_->bits |= kFloatOperation;
      else c->report(kFloatOperation);
      b = num_of(other.as_float());
      return true;
    }
    if (is_fraction(other)) return b = num_of(to_index(other.getattr("numerator"))), true;
    return false;
  }
  static bool is_fraction(const Any& x) { return x.object() && x.object()->py_module() == "fractions"; }
  Num scaled(const Any& other) const {
    if (!is_fraction(other)) return v;
    Num x = v;
    x.c = multiply(x.c, num_of(to_index(other.getattr("denominator"))).c);
    return x;
  }
  template <class F>
  bool less(const Any& other, const Num& b, F test) const {
    if (v.nan() || b.nan()) return getcontext()->report(kInvalidOperation), false;
    return test(order(scaled(other), b));
  }
};

// ---- Operators: a Decimal with a Decimal or an int -----------------------------------------------
template <class T>
concept WholeNumber = IntLike<T> || std::same_as<T, bool>;
inline const Num& value_of(const D& x) {
  if (!x.get()) throw_type_error("unsupported operand type(s): 'NoneType' and 'decimal.Decimal'");
  return x->v;
}
template <WholeNumber T>
Num value_of(const T& x) { return num_of(Int(x)); }

template <class A, class B>
concept Operands = (std::same_as<A, D> && (std::same_as<B, D> || WholeNumber<B>)) || (WholeNumber<A> && std::same_as<B, D>);
template <class A, class B, class F>
D operate(const A& a, const B& b, F operation) {
  return Decimal::run(None, [&](const Rules& r, Status& st) { return operation(value_of(a), value_of(b), r, st); });
}
}  // namespace decimal

#define PYRT_DECIMAL_OP(name, call)                                                                                              \
  template <class A, class B>                                                                                                    \
    requires decimal::Operands<A, B>                                                                                             \
  decimal::D name(const A& a, const B& b) {                                                                                      \
    using decimal::Num;                                                                                                          \
    return decimal::operate(a, b, [](const Num& x, const Num& y, const decimal::Rules& r, decimal::Status& st) { return call; }); \
  }
PYRT_DECIMAL_OP(add, decimal::plus(x, y, false, r, st))
PYRT_DECIMAL_OP(sub, decimal::plus(x, y, true, r, st))
PYRT_DECIMAL_OP(mul, decimal::times(x, y, r, st))
PYRT_DECIMAL_OP(truediv, decimal::divided(x, y, r, st))
PYRT_DECIMAL_OP(floordiv, decimal::whole_quotient(x, y, r, st))
PYRT_DECIMAL_OP(mod, decimal::remainder(x, y, r, st))
PYRT_DECIMAL_OP(pow_, decimal::power(x, y, r, st))
PYRT_DECIMAL_OP(operator+, decimal::plus(x, y, false, r, st))
PYRT_DECIMAL_OP(operator-, decimal::plus(x, y, true, r, st))
PYRT_DECIMAL_OP(operator*, decimal::times(x, y, r, st))
#undef PYRT_DECIMAL_OP
template <class T>
  requires decimal::Operands<decimal::D, T>
decimal::D& operator+=(decimal::D& a, const T& b) { return a = add(a, b); }
template <class T>
  requires decimal::Operands<decimal::D, T>
decimal::D& operator-=(decimal::D& a, const T& b) { return a = sub(a, b); }
template <class T>
  requires decimal::Operands<decimal::D, T>
decimal::D& operator*=(decimal::D& a, const T& b) { return a = mul(a, b); }

inline decimal::D neg(const decimal::D& a) {
  return decimal::Decimal::run(None, [&](const decimal::Rules& r, decimal::Status& st) { return decimal::signed_copy(value_of(a), !a->v.neg, r, st); });
}
inline decimal::D pos(const decimal::D& a) {
  return decimal::Decimal::run(None, [&](const decimal::Rules& r, decimal::Status& st) { return decimal::signed_copy(value_of(a), a->v.neg, r, st); });
}
inline decimal::D abs_(const decimal::D& a) {
  return decimal::Decimal::run(None, [&](const decimal::Rules& r, decimal::Status& st) { return decimal::signed_copy(value_of(a), false, r, st); });
}
inline decimal::D operator-(const decimal::D& a) { return neg(a); }
inline decimal::D operator+(const decimal::D& a) { return pos(a); }
inline Int round(const decimal::D& a) { return a->to_int(decimal::Rounding::HalfEven); }
template <IntLike N>
decimal::D round(const decimal::D& a, const N& digits) { return a->round_to(Int(digits)); }

namespace decimal {
#define PYRT_SAME(name, ...) \
  template <class A> D Context::name(const A& a) { const C me = self(this); const D x = Decimal::of(Decimal::needed(a)); return __VA_ARGS__; }
PYRT_SAME(sqrt, x->sqrt(me))
PYRT_SAME(exp, x->exp(me))
PYRT_SAME(ln, x->ln(me))
PYRT_SAME(log10, x->log10(me))
PYRT_SAME(normalize, x->normalize(me))
PYRT_SAME(to_integral_value, x->to_integral_value(None, me))
PYRT_SAME(to_integral_exact, x->to_integral_exact(None, me))
PYRT_SAME(next_plus, x->next_plus(me))
PYRT_SAME(next_minus, x->next_minus(me))
PYRT_SAME(plus, Decimal::run(me, [&](const Rules& r, Status& st) { return signed_copy(x->v, x->v.neg, r, st); }))
PYRT_SAME(minus, Decimal::run(me, [&](const Rules& r, Status& st) { return signed_copy(x->v, !x->v.neg, r, st); }))
PYRT_SAME(abs, Decimal::run(me, [&](const Rules& r, Status& st) { return signed_copy(x->v, false, r, st); }))
#undef PYRT_SAME
#define PYRT_SAME(name, call)                                                                     \
  template <class A, class B> D Context::name(const A& a, const B& b) {                           \
    const Num x = Decimal::needed(a), y = Decimal::needed(b);                                     \
    return Decimal::run(self(this), [&](const Rules& r, Status& st) { return call; });            \
  }
PYRT_SAME(add, decimal::plus(x, y, false, r, st))
PYRT_SAME(subtract, decimal::plus(x, y, true, r, st))
PYRT_SAME(multiply, times(x, y, r, st))
PYRT_SAME(divide, divided(x, y, r, st))
PYRT_SAME(divide_int, whole_quotient(x, y, r, st))
PYRT_SAME(remainder, decimal::remainder(x, y, r, st))
PYRT_SAME(remainder_near, decimal::remainder_near(x, y, r, st))
PYRT_SAME(power, decimal::power(x, y, r, st))
PYRT_SAME(quantize, quantized(x, y, r, st))
#undef PYRT_SAME
template <class A, class B> D Context::compare(const A& a, const B& b) { return Decimal::of(Decimal::needed(a))->compare(b, self(this)); }
template <class A, class B> D Context::max(const A& a, const B& b) { return Decimal::of(Decimal::needed(a))->max(b, self(this)); }
template <class A, class B> D Context::min(const A& a, const B& b) { return Decimal::of(Decimal::needed(a))->min(b, self(this)); }
template <class A, class B, class T> D Context::fma(const A& a, const B& b, const T& c) { return Decimal::of(Decimal::needed(a))->fma(b, c, self(this)); }
template <class A> Str Context::to_sci_string(const A& a) { return text_of(Decimal::needed(a), rules.capitals); }
template <class A> Str Context::to_eng_string(const A& a) { return text_of(Decimal::needed(a), rules.capitals, true); }
template <class T>
D Context::create_decimal(const T& value) {
  const Any given(value);
  if (given.is_str() && given.as_str().view().find_first_of("_ \t\n") != std::string_view::npos) {  // unlike Decimal(" 1_0 ")
    return Decimal::run(self(this), [](const Rules&, Status& st) { return invalid(st, kConversionSyntax); });
  }
  const Num x = Decimal::exactly(given, self(this));
  return Decimal::run(self(this), [&](const Rules& r, Status& st) {
    if (x.nan() && !x.c.empty() && length(x.c) > r.prec - (r.clamp ? 1 : 0)) return invalid(st, kConversionSyntax);
    return fixed(x, r, st);
  });
}
inline D Context::create_decimal_from_float(double value) {
  return Decimal::run(self(this), [&](const Rules& r, Status& st) { return fixed(num_of(value), r, st); });
}

inline bool Decimal::py_unary(UnaryOp op, Any& result) {
  const D me = self(this);
  switch (op) {
    case UnaryOp::Neg: result = Any(neg(me)); return true;
    case UnaryOp::Pos: result = Any(pos(me)); return true;
    case UnaryOp::Abs: result = Any(abs_(me)); return true;
    default: return false;
  }
}
// Both results with one report of the signals, as in Python: 1 divmod 0 is InvalidOperation and DivisionByZero.
inline bool Decimal::py_divmod(const Any& other, bool reflected, Any& result) {
  Num b, rest;
  if (!operand(other, b)) return false;
  const Num &x = reflected ? b : v, &y = reflected ? v : b;
  const D quotient = run(None, [&](const Rules& r, Status& st) {
    rest = decimal::remainder(x, y, r, st);
    return whole_quotient(x, y, r, st);
  });
  result = Tuple<Any, Any>(Any(quotient), Any(of(std::move(rest))));
  return true;
}
inline bool Decimal::py_binop(BinOp op, const Any& other, bool reflected, Any& result) {
  Num b;
  if (!operand(other, b)) return false;
  const Num &x = reflected ? b : v, &y = reflected ? v : b;
  const auto answer = [&](auto operation) {
    result = Any(run(None, [&](const Rules& r, Status& st) { return operation(r, st); }));
    return true;
  };
  switch (op) {
    case BinOp::Add: return answer([&](const Rules& r, Status& st) { return plus(x, y, false, r, st); });
    case BinOp::Sub: return answer([&](const Rules& r, Status& st) { return plus(x, y, true, r, st); });
    case BinOp::Mul: return answer([&](const Rules& r, Status& st) { return times(x, y, r, st); });
    case BinOp::TrueDiv: return answer([&](const Rules& r, Status& st) { return divided(x, y, r, st); });
    case BinOp::FloorDiv: return answer([&](const Rules& r, Status& st) { return whole_quotient(x, y, r, st); });
    case BinOp::Mod: return answer([&](const Rules& r, Status& st) { return decimal::remainder(x, y, r, st); });
    case BinOp::Pow: return answer([&](const Rules& r, Status& st) { return power(x, y, r, st); });
    default: return false;
  }
}
inline Any Decimal::py_call_method(std::string_view name, const Args& args) {
  const auto optional = [&](const BoundArgs& a, std::size_t i) { return a.has(i) ? a[i] : Any(None); };
  const auto context = [&](const BoundArgs& a, std::size_t i) { return cast<C>(optional(a, i)); };
  const auto rounding = [&](const BoundArgs& a, std::size_t i) { return cast<Str>(optional(a, i)); };
  if (name == "__floor__") return to_int(Rounding::Floor);
  if (name == "__ceil__") return to_int(Rounding::Ceiling);
  if (name == "__trunc__") return to_int(Rounding::Down);
  if (name == "__round__" && (args.pos.empty() || is_none(args.pos[0]))) return to_int(Rounding::HalfEven);
  if (name == "__round__") return Any(round_to(to_index(args.pos[0])));
  if (name == "quantize") {
    const BoundArgs a(name, args, {"exp", "rounding", "context"}, 1);
    return Any(quantize(a[0], rounding(a, 1), context(a, 2)));
  }
#define X(method) \
  if (name == #method) return Any(method());
  X(copy_abs) X(copy_negate) X(is_finite) X(is_infinite) X(is_nan) X(is_qnan) X(is_snan) X(is_signed) X(is_zero) X(adjusted)
  X(as_integer_ratio) X(as_tuple) X(conjugate)
#undef X
#define X(method)                                 \
  if (name == #method) {                          \
    const BoundArgs a(name, args, {"context"}, 0); \
    return Any(method(context(a, 0)));            \
  }
  X(normalize) X(sqrt) X(exp) X(ln) X(log10) X(logb) X(is_normal) X(is_subnormal) X(number_class) X(to_eng_string) X(next_plus) X(next_minus)
#undef X
#define X(method)                                            \
  if (name == #method) {                                     \
    const BoundArgs a(name, args, {"other", "context"}, 1);  \
    return Any(method(a[0], context(a, 1)));                 \
  }
  X(compare) X(compare_total) X(max) X(min) X(remainder_near) X(scaleb) X(same_quantum) X(copy_sign)
#undef X
#define X(method)                                               \
  if (name == #method) {                                        \
    const BoundArgs a(name, args, {"rounding", "context"}, 0);  \
    return Any(method(rounding(a, 0), context(a, 1)));          \
  }
  X(to_integral_value) X(to_integral) X(to_integral_exact)
#undef X
  if (name == "fma") {
    const BoundArgs a(name, args, {"other", "third", "context"}, 2);
    return Any(fma(a[0], a[1], context(a, 2)));
  }
  return Object::py_call_method(name, args);
}

// format(d, "+,.2f")
inline Str Decimal::py_format(const Str& given) {
  std::string_view s = given.view();
  if (s.empty()) return py_str();
  const auto wrong = [] { throw_value_error("invalid format string"); };
  const auto peek = [&](std::size_t i = 0) { return i < s.size() ? s[i] : '\0'; };
  const auto is_align = [](char c) { return c == '<' || c == '>' || c == '=' || c == '^'; };
  const auto accept = [&](char c) { return peek() == c && !s.empty() ? (s.remove_prefix(1), true) : false; };
  const auto digit = [&] { return peek() >= '0' && peek() <= '9'; };
  const auto number = [&] {
    std::int64_t n = 0;
    for (; digit(); s.remove_prefix(1))
      if ((n = n * 10 + (s[0] - '0')) > 1'000'000'000) wrong();
    return n;
  };
  py::detail::FormatSpec f;
  const std::size_t first = py::utf8_width(s[0]);
  if (is_align(peek(first))) {
    f.fill = s.substr(0, first);
    f.align = s[first];
    s.remove_prefix(first + 1);
  } else if (is_align(peek())) {
    f.align = s[0];
    s.remove_prefix(1);
  }
  if (peek() == '+' || peek() == '-' || peek() == ' ') f.sign = s[0], s.remove_prefix(1);
  f.no_negative_zero = accept('z');
  f.alternate = accept('#');
  if (peek() == '0') {
    if (f.align) wrong();
    s.remove_prefix(1);
    f.fill = "0";
    f.align = '=';
    f.zero = true;
  }
  if (digit()) f.width = number();
  if (accept(',')) f.grouping = ',';
  if (accept('.')) {
    if (!digit()) wrong();
    f.precision = static_cast<int>(number());
  }
  const Rules rules = getcontext()->rules;
  char type = s.empty() ? (rules.capitals ? 'G' : 'g') : s[0];
  if (s.size() > 1 || !std::strchr("eEfFgGn%", type)) wrong();
  if (type == 'n') {
    if (f.grouping) wrong();
    type = 'g';
  }
  std::string out;
  if (!v.finite()) {
    if (f.zero) f.fill = " ", f.align = '>';
    py::detail::append_padded(out, f, py::detail::sign_text(v.neg, f.sign), special_text(v) + (type == '%' ? "%" : ""), '>');
    return out;
  }
  Num x = v;
  if (type == '%') x.e += 2;
  const char kind = type == 'E' ? 'e' : type == 'G' ? 'g' : type == 'F' || type == '%' ? 'f' : type;
  const auto shorten = [&](std::int64_t digits) {
    const std::int64_t cut = length(x.c) - digits;
    if (cut <= 0) return;
    Rest rest;
    x = rescaled(x, x.e + cut, rules.round, rest);
    if (length(x.c) > digits) divide_small(x.c, 10), ++x.e;
  };
  if (f.precision >= 0) {
    Rest rest;
    if (kind == 'e') shorten(f.precision + 1);
    else if (kind == 'g') shorten(std::max(f.precision, 1));
    else x = rescaled(x, -f.precision, rules.round, rest);
  }
  if (x.c.empty() && x.e > 0 && kind == 'f') x.e = 0;
  if (x.c.empty() && f.no_negative_zero) x.neg = false;
  std::string digits = to_digits(x.c);
  if (kind == 'e' && f.precision >= 0 && !x.c.empty() && static_cast<int>(digits.size()) <= f.precision) {
    const std::size_t more = static_cast<std::size_t>(f.precision) + 1 - digits.size();
    digits += std::string(more, '0');
    x.e -= static_cast<std::int64_t>(more);
  }
  const auto count = static_cast<std::int64_t>(digits.size());
  const std::int64_t left = x.e + count;
  const std::int64_t point = kind == 'e' ? (x.c.empty() && f.precision >= 0 ? 1 - f.precision : 1)
                             : kind == 'f' || (x.e <= 0 && left > -6) ? left : 1;
  std::string whole, part;
  if (point < 0) whole = "0", part = std::string(static_cast<std::size_t>(-point), '0') + digits;
  else if (point > count) whole = digits + std::string(static_cast<std::size_t>(point - count), '0');
  else whole = digits.substr(0, static_cast<std::size_t>(point)), part = digits.substr(static_cast<std::size_t>(point));
  if (whole.empty()) whole = "0";
  std::string rest = !part.empty() || f.alternate ? "." + part : "";
  const std::int64_t e = left - point;
  if (e != 0 || kind == 'e') rest += (type == 'E' || type == 'G' ? "E" : "e") + std::string(e < 0 ? "-" : "+") + std::to_string(e < 0 ? -e : e);
  if (type == '%') rest += '%';
  f.type = 0;
  const std::string sign = py::detail::sign_text(x.neg, f.sign);
  if (f.zero || !f.grouping) {
    py::detail::append_number(out, f, sign, whole, rest);
  } else {  // "0=12," does not put commas between the zeros it pads with, "012," does
    py::detail::FormatSpec plain = f;
    plain.width = -1;
    std::string body;
    py::detail::append_number(body, plain, "", whole, rest);
    py::detail::append_padded(out, f, sign, body, '>');
  }
  return out;
}

}  // namespace decimal
}  // namespace py
