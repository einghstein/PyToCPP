// The unlimited versions of what int_impl.hpp defines for the checked Int:
// conversion from double and to and from text.
#pragma once

#include "int_impl.hpp"

#ifdef PYRT_BIGINT

namespace py {

inline Int float_to_int(double d) {
  if (!std::isfinite(d)) [[unlikely]] {
    if (std::isnan(d)) throw_value_error("cannot convert float NaN to integer");
    throw_overflow_error("cannot convert float infinity to integer");
  }
  return detail::big_from_double(d);
}

namespace detail {

// The largest power of base below 2**32 and its exponent.
inline std::pair<std::uint64_t, int> base_chunk(int base) {
  std::uint64_t chunk = static_cast<std::uint64_t>(base);
  int digits = 1;
  while (chunk * static_cast<std::uint64_t>(base) < (std::uint64_t{1} << 32)) {
    chunk *= static_cast<std::uint64_t>(base);
    ++digits;
  }
  return {chunk, digits};
}

// Divides the 32-bit digits in place; `divisor` is below 2**32.
template <class D>
std::uint32_t divide_halves(std::vector<std::uint32_t>& a, D divisor) {
  std::uint64_t rem = 0;
  for (std::size_t i = a.size(); i--;) {
    const std::uint64_t cur = rem << 32 | a[i];
    a[i] = static_cast<std::uint32_t>(cur / divisor);
    rem = cur % divisor;
  }
  while (!a.empty() && a.back() == 0) a.pop_back();
  return static_cast<std::uint32_t>(rem);
}

// The digits of a value beyond int64, most significant first, with its sign.
inline void append_big(std::string& out, const Int& v, int base, bool upper) {
  const BigView a(v);
  const char* alphabet = upper ? "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ" : "0123456789abcdefghijklmnopqrstuvwxyz";
  if (a.neg) out += '-';
  const std::size_t start = out.size();
  if (std::has_single_bit(static_cast<unsigned>(base))) {
    const int width = std::countr_zero(static_cast<unsigned>(base));
    for (std::int64_t at = (a.bits() + width - 1) / width; at--;) {
      const auto bit = static_cast<std::size_t>(at) * static_cast<std::size_t>(width);
      std::uint64_t digit = a.d[bit / 64] >> (bit % 64);
      if (bit % 64 + static_cast<std::size_t>(width) > 64 && bit / 64 + 1 < a.n) digit |= a.d[bit / 64 + 1] << (64 - bit % 64);
      out += alphabet[digit & static_cast<std::uint64_t>(base - 1)];
    }
    return;
  }
  std::vector<std::uint32_t> halves;
  halves.reserve(2 * a.n);
  for (std::size_t i = 0; i < a.n; ++i) {
    halves.push_back(static_cast<std::uint32_t>(a.d[i]));
    halves.push_back(static_cast<std::uint32_t>(a.d[i] >> 32));
  }
  while (!halves.empty() && halves.back() == 0) halves.pop_back();
  const auto [chunk, digits] = base_chunk(base);
  while (!halves.empty()) {
    // A constant divisor for decimal: no division instruction.
    std::uint32_t rem = base == 10 ? divide_halves(halves, std::integral_constant<std::uint64_t, 1000000000>{})
                                   : divide_halves(halves, chunk);
    for (int i = 0; i < digits && (rem || !halves.empty()); ++i) {
      out += alphabet[rem % static_cast<std::uint32_t>(base)];
      rem /= static_cast<std::uint32_t>(base);
    }
  }
  std::reverse(out.begin() + static_cast<std::ptrdiff_t>(start), out.end());
}

// digits: checked, without sign, prefix and underscores.
inline Int int_from_digits(const std::string& digits, int base, bool negative) {
  Limbs r;
  if (std::has_single_bit(static_cast<unsigned>(base))) {
    const auto width = static_cast<std::size_t>(std::countr_zero(static_cast<unsigned>(base)));
    r.assign(digits.size() * width / 64 + 1, 0);
    std::size_t bit = 0;
    for (std::size_t i = digits.size(); i--; bit += width) {
      const auto d = static_cast<std::uint64_t>(digit_value(digits[i]));
      r[bit / 64] |= d << (bit % 64);
      if (bit % 64 + width > 64) r[bit / 64 + 1] |= d >> (64 - bit % 64);
    }
  } else {
    const auto b = static_cast<std::uint64_t>(base);
    for (std::size_t i = 0; i < digits.size();) {
      std::uint64_t value = 0, scale = 1;
      for (; i < digits.size() && scale <= ~std::uint64_t{0} / b; ++i) {
        value = value * b + static_cast<std::uint64_t>(digit_value(digits[i]));
        scale *= b;
      }
      std::uint64_t carry = value;
      for (auto& limb : r) {
        const big_u128 t = static_cast<big_u128>(limb) * scale + carry;
        limb = static_cast<std::uint64_t>(t);
        carry = static_cast<std::uint64_t>(t >> 64);
      }
      if (carry) r.push_back(carry);
    }
  }
  return BigAccess::make(std::move(r), negative);
}

// What an Any holds (tag BigInt) for an int beyond int64.
class BigIntBox final : public Object {
 public:
  explicit BigIntBox(const Int& v) noexcept : value(v) {}
  Str py_type_name() override;
  const Int value;
};
inline Str BigIntBox::py_type_name() { return Str("int"); }

}  // namespace detail

inline Any::Any(const Int& v) noexcept : tag_(Tag::Int) {
  if (v.fits_i64()) [[likely]] {
    u_.i = v.to_i64();
  } else {
    tag_ = Tag::BigInt;
    u_.o = new detail::BigIntBox(v);
    u_.o->py_incref();
  }
}
inline Int Any::as_int() const {
  if (tag_ == Tag::BigInt) [[unlikely]] return static_cast<const detail::BigIntBox*>(u_.o)->value;
  return u_.i;
}

inline void append_int(std::string& out, const Int& v) {
  if (!v.fits_i64()) [[unlikely]] return detail::append_big(out, v, 10, false);
  char buf[24];
  out.append(buf, std::to_chars(buf, buf + sizeof buf, v.to_i64()).ptr);
}
inline std::string int_to_base(const Int& v, int base, bool upper) {
  std::string out;
  if (!v.fits_i64()) {
    detail::append_big(out, v, base, upper);
    return out;
  }
  char buf[72];
  char* end = std::to_chars(buf, buf + sizeof buf, v.to_i64(), base).ptr;
  if (upper)
    for (char* p = buf; p != end; ++p)
      if (*p >= 'a') *p = static_cast<char>(*p - 32);
  out.assign(buf, end);
  return out;
}

}  // namespace py

#endif
