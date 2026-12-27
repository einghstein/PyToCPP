// Python's fractions.Fraction: an immutable rational number, a Ref<Fraction>.
//
// numerator and denominator are py::Int, so in 64-bit mode a result that does
// not fit raises OverflowError.
#pragma once

#include "pyrt.hpp"

namespace py {
namespace fractions {

class Fraction final : public Object {
  struct Normalized {};

 public:
  // Fraction(), Fraction(3, 4), Fraction("0.75"), Fraction(0.75), Fraction(other)
  template <class A = Int, class B = NoneType>
  explicit Fraction(const A& numerator = A(), const B& denominator = B()) {
    const std::pair<Int, Int> n = ratio(numerator, false);
    if (is_none(denominator)) {
      set(n.first, n.second);
    } else {
      const std::pair<Int, Int> d = ratio(denominator, true);
      set(n.first * d.second, n.second * d.first);
    }
  }
  // n / d without common factors and with d > 0.
  static Ref<Fraction> normalized(Int n, Int d) { return Ref<Fraction>(new Fraction(Normalized{}, std::move(n), std::move(d))); }
  static Ref<Fraction> reduced(const Int& n, const Int& d) {
    Ref<Fraction> f = normalized(0, 1);
    f->set(n, d);
    return f;
  }

  const Int& numerator() const { return n_; }
  const Int& denominator() const { return d_; }
  Tuple<Int, Int> as_integer_ratio() const { return {n_, d_}; }
  bool is_integer() const { return d_ == Int(1); }
  // The closest fraction with a denominator of at most `limit`.
  Ref<Fraction> limit_denominator(const Int& limit = 1000000) const {
    if (limit < Int(1)) throw_value_error("max_denominator should be at least 1");
    if (d_ <= limit) return normalized(n_, d_);
    Int p0 = 0, q0 = 1, p1 = 1, q1 = 0, n = n_, d = d_;
    while (true) {
      const Int a = floordiv(n, d), q2 = q0 + a * q1;
      if (q2 > limit) break;
      const Int p2 = p0 + a * p1, rest = n - a * d;
      p0 = p1, q0 = q1, p1 = p2, q1 = q2, n = d, d = rest;
    }
    const Int k = floordiv(limit - q0, q1);
    if (Int(2) * d * (q0 + k * q1) <= d_) return normalized(p1, q1);
    return normalized(p0 + k * p1, q0 + k * q1);
  }

  double to_float() const { return truediv(n_, d_); }
  Int floor() const { return floordiv(n_, d_); }
  Int ceil() const { return -floordiv(-n_, d_); }
  Int trunc() const { return n_ < Int(0) ? ceil() : floor(); }
  Int round() const {  // half to even
    const auto [q, r] = divmod_parts(n_, d_);
    const Int twice = r * Int(2);
    if (twice == d_) return mod(q, Int(2)) == Int(0) ? q : q + Int(1);
    return twice < d_ ? q : q + Int(1);
  }

  Str py_type_name() override { return "Fraction"; }
  Ref<Object> py_copy(CopyMemo*) override { return Ref<Object>(this); }  // it cannot change
  std::string_view py_module() override { return "fractions"; }
  Str py_repr() override { return "Fraction(" + repr(n_).to_std() + ", " + repr(d_).to_std() + ")"; }
  Str py_str() override { return d_ == Int(1) ? repr(n_) : Str(repr(n_).to_std() + "/" + repr(d_).to_std()); }
  bool py_bool() override { return n_ != Int(0); }
  Int py_hash() override;
  double py_float() override { return to_float(); }
  Int py_int() override { return trunc(); }
  bool py_eq(const Any& other) override { return compare(other, false, [](const auto& a, const auto& b) { return a == b; }); }
  bool py_lt(const Any& other) override { return ordered(other, [](const auto& a, const auto& b) { return a < b; }) || (!comparable(other) && Object::py_lt(other)); }
  bool py_le(const Any& other) override { return ordered(other, [](const auto& a, const auto& b) { return a <= b; }) || (!comparable(other) && Object::py_le(other)); }
  bool py_gt(const Any& other) override { return ordered(other, [](const auto& a, const auto& b) { return a > b; }) || (!comparable(other) && Object::py_gt(other)); }
  bool py_ge(const Any& other) override { return ordered(other, [](const auto& a, const auto& b) { return a >= b; }) || (!comparable(other) && Object::py_ge(other)); }
  [[gnu::cold]] bool py_binop(BinOp op, const Any& other, bool reflected, Any& result) override;
  [[gnu::cold]] bool py_divmod(const Any& other, bool reflected, Any& result) override {
    Any quotient, rest;
    if (!py_binop(BinOp::FloorDiv, other, reflected, quotient) || !py_binop(BinOp::Mod, other, reflected, rest)) return false;
    result = Tuple<Any, Any>(quotient, rest);
    return true;
  }
  bool py_has_divmod() override { return true; }
  bool py_unary(UnaryOp op, Any& result) override {
    switch (op) {
      case UnaryOp::Neg: result = Any(normalized(-n_, d_)); return true;
      case UnaryOp::Pos: result = Any(self(this)); return true;
      case UnaryOp::Abs: result = Any(normalized(n_ < Int(0) ? -n_ : n_, d_)); return true;
      default: return false;
    }
  }
  bool py_hasattr(std::string_view name) override {
    return name == "__float__" || name == "__floor__" || name == "__ceil__" || name == "__trunc__" || name == "__round__" ||
           name == "numerator" || name == "denominator" || Object::py_hasattr(name);
  }
  Any py_getattr(std::string_view name) override {
    if (name == "numerator") return n_;
    if (name == "denominator") return d_;
    return Object::py_getattr(name);
  }
  [[gnu::cold]] Any py_call_method(std::string_view name, const Args& args) override {
    if (name == "__floor__") return floor();
    if (name == "__ceil__") return ceil();
    if (name == "__trunc__") return trunc();
    if (name == "__round__" && (args.pos.empty() || is_none(args.pos[0]))) return round();
    if (name == "__round__") return Any(round_to(to_index(args.pos[0])));
    if (name == "is_integer") return is_integer();
    if (name == "as_integer_ratio") return Any(as_integer_ratio());
    if (name == "limit_denominator") {
      const BoundArgs a(name, args, {"max_denominator"}, 0);
      return Any(limit_denominator(a.has(0) ? to_index(a[0]) : Int(1000000)));
    }
    return Object::py_call_method(name, args);
  }
  Ref<Fraction> round_to(const Int& digits) const {
    const Int shift = ipow(10, digits < Int(0) ? -digits : digits);
    if (digits > Int(0)) return reduced(reduced(n_ * shift, d_)->round(), shift);
    return normalized(reduced(n_, d_ * shift)->round() * shift, 1);
  }

 private:
  Fraction(Normalized, Int n, Int d) : n_(std::move(n)), d_(std::move(d)) {}
  void set(const Int& n, const Int& d) {
    if (d == Int(0)) throw_error<ZeroDivisionError>("Fraction(" + repr(n).to_std() + ", 0)");
    const Int common = d < Int(0) ? -gcd(n, d) : gcd(n, d);
    n_ = floordiv(n, common);
    d_ = floordiv(d, common);
  }

  static std::pair<Int, Int> parse(const Str& text);
  // A constructor argument as numerator and denominator.
  template <class T>
  static std::pair<Int, Int> ratio(const T& x, bool only_rational) {
    const Any value(x);
    if (value.is_int() || value.is_bool()) return {value.as_int(), Int(1)};
    if (auto* f = dynamic_cast<Fraction*>(value.object())) return {f->n_, f->d_};
    if (!only_rational && value.is_str()) return parse(value.as_str());
    if (!only_rational && value.is_float()) {
      const Tuple<Int, Int> r = float_as_integer_ratio(value.as_float());
      return {get<0>(r), get<1>(r)};
    }
    if (only_rational) throw_type_error("both arguments should be Rational instances");
    if (value.is_object() && value.hasattr("as_integer_ratio")) {   // a Decimal
      const auto r = cast<Tuple<Int, Int>>(value.call_method("as_integer_ratio"));
      return {get<0>(r), get<1>(r)};
    }
    throw_type_error("argument should be a string or a Rational instance");
  }

  static bool comparable(const Any& x) {
    return x.is_int() || x.is_bool() || x.is_float() || dynamic_cast<Fraction*>(x.object()) != nullptr;
  }
  template <class F>
  bool compare(const Any& other, bool otherwise, F test) const {
    if (other.is_float()) {
      const double y = other.as_float();
      if (!std::isfinite(y)) return test(0.0, y);
      const Tuple<Int, Int> r = float_as_integer_ratio(y);
      return test(n_ * get<1>(r), get<0>(r) * d_);
    }
    if (other.is_int() || other.is_bool()) return test(n_, other.as_int() * d_);
    if (auto* f = dynamic_cast<Fraction*>(other.object())) return d_ == f->d_ ? test(n_, f->n_) : test(n_ * f->d_, f->n_ * d_);
    return otherwise;
  }
  template <class F>
  bool ordered(const Any& other, F test) const { return compare(other, false, test); }

  Int n_ = 0, d_ = 1;
};

// "3/4", "-1.25", "1e-3", with spaces around it.
inline std::pair<Int, Int> Fraction::parse(const Str& text) {
  const std::string_view s = py::detail::trim_ascii(text.view());
  std::size_t i = 0;
  const auto fail = [&] { throw_value_error("Invalid literal for Fraction: " + repr(text).to_std()); };
  const auto digits = [&] {
    std::string out;
    for (; i < s.size() && (std::isdigit(static_cast<unsigned char>(s[i])) || (s[i] == '_' && !out.empty())); ++i) {
      if (s[i] != '_') out += s[i];
    }
    return out;
  };
  const auto take = [&](std::string_view any_of) {
    return i < s.size() && any_of.find(s[i]) != std::string_view::npos ? s[i++] : '\0';
  };
  const bool negative = take("+-") == '-';
  std::string whole = digits();
  Int n, d = 1;
  if (!whole.empty() && take("/")) {
    const std::string below = digits();
    if (below.empty()) fail();
    n = parse_int(whole, 10);
    d = parse_int(below, 10);
  } else {
    const std::string decimals = take(".") ? digits() : "";
    if (whole.empty() && decimals.empty()) fail();
    n = parse_int(whole + decimals, 10);
    Int exponent = -Int(decimals.size());
    if (take("eE")) {
      const bool minus = take("+-") == '-';
      const std::string e = digits();
      if (e.empty()) fail();
      exponent += minus ? -parse_int(e, 10) : parse_int(e, 10);
    }
    (exponent < Int(0) ? d : n) *= ipow(10, exponent < Int(0) ? -exponent : exponent);
  }
  if (i != s.size()) fail();
  return {negative ? -n : n, d};
}

// Equal numbers have equal hashes: n * d**-1 modulo the hash modulus.
inline Int Fraction::py_hash() {
  __extension__ typedef unsigned __int128 u128;
  const auto times = [](std::uint64_t a, std::uint64_t b) { return static_cast<std::uint64_t>(static_cast<u128>(a) * b % kHashModulus); };
  std::uint64_t inverse = 1, base = static_cast<std::uint64_t>(mod(d_, Int(kHashModulus)).to_i64());
  if (base == 0) return n_ < Int(0) ? -314159 : 314159;
  for (std::uint64_t e = kHashModulus - 2; e != 0; e >>= 1) {
    if (e & 1) inverse = times(inverse, base);
    base = times(base, base);
  }
  const Int magnitude = n_ < Int(0) ? -n_ : n_;
  const auto h = static_cast<std::int64_t>(times(static_cast<std::uint64_t>(mod(magnitude, Int(kHashModulus)).to_i64()), inverse));
  return n_ < Int(0) ? (h == 1 ? -2 : -h) : h;
}

// ---- Arithmetic of two fractions (Knuth: the smallest intermediate values) ---
using F = Ref<Fraction>;

inline F plus(const F& a, const Int& bn, const Int& bd) {
  const Int &an = a->numerator(), &ad = a->denominator();
  const Int g = gcd(ad, bd);
  const Int s = floordiv(ad, g);
  const Int t = an * floordiv(bd, g) + bn * s;
  const Int common = gcd(t, g);
  return Fraction::normalized(floordiv(t, common), s * floordiv(bd, common));
}
inline F times(const F& a, const Int& bn, const Int& bd) {
  const Int g1 = gcd(a->numerator(), bd), g2 = gcd(bn, a->denominator());
  return Fraction::normalized(floordiv(a->numerator(), g1) * floordiv(bn, g2), floordiv(a->denominator(), g2) * floordiv(bd, g1));
}
inline F divided(const F& a, const F& b) {
  const Int &bn = b->numerator(), &bd = b->denominator();
  if (bn == Int(0)) throw_error<ZeroDivisionError>("Fraction(" + repr(bd).to_std() + ", 0)");
  return bn < Int(0) ? times(a, -bd, -bn) : times(a, bd, bn);
}
inline Int floor_divided(const F& a, const F& b) {
  if (b->numerator() == Int(0)) throw_zero_division("integer division or modulo by zero");
  return divided(a, b)->floor();
}
inline F minus(const F& a, const F& b) { return plus(a, -b->numerator(), b->denominator()); }
inline F remainder(const F& a, const F& b) {
  if (b->numerator() == Int(0)) throw_zero_division("integer modulo by zero");
  return minus(a, times(b, floor_divided(a, b), 1));
}
inline F power(const F& a, const Int& n) {
  const Int k = n < Int(0) ? -n : n;
  const Int up = ipow(a->numerator(), k), down = ipow(a->denominator(), k);
  if (n >= Int(0)) return Fraction::normalized(up, down);
  if (up == Int(0)) throw_error<ZeroDivisionError>("Fraction(" + repr(down).to_std() + ", 0)");
  return up < Int(0) ? Fraction::normalized(-down, -up) : Fraction::normalized(down, up);
}
inline F from_int(const Int& n) { return Fraction::normalized(n, 1); }

}  // namespace fractions

// ---- Operators: Fraction with Fraction and int gives Fraction, with float float ---
#define PYRT_FRACTION_OP(name, exact)                                                                       \
  inline auto name(const fractions::F& a, const fractions::F& b) { return exact; }                          \
  template <Number T>                                                                                       \
  auto name(const fractions::F& a, const T& b) {                                                            \
    if constexpr (std::floating_point<T>) return name(a->to_float(), static_cast<double>(b));               \
    else return name(a, fractions::from_int(Int(b)));                                                       \
  }                                                                                                         \
  template <Number T>                                                                                       \
  auto name(const T& a, const fractions::F& b) {                                                            \
    if constexpr (std::floating_point<T>) return name(static_cast<double>(a), b->to_float());               \
    else return name(fractions::from_int(Int(a)), b);                                                       \
  }
PYRT_FRACTION_OP(add, fractions::plus(a, b->numerator(), b->denominator()))
PYRT_FRACTION_OP(sub, fractions::minus(a, b))
PYRT_FRACTION_OP(mul, fractions::times(a, b->numerator(), b->denominator()))
PYRT_FRACTION_OP(truediv, fractions::divided(a, b))
PYRT_FRACTION_OP(floordiv, fractions::floor_divided(a, b))
PYRT_FRACTION_OP(mod, fractions::remainder(a, b))
#undef PYRT_FRACTION_OP

template <class A, class B>
concept FractionPair = (std::same_as<A, fractions::F> && (std::same_as<B, fractions::F> || Number<B>)) ||
                       (Number<A> && std::same_as<B, fractions::F>);
template <class A, class B>
  requires FractionPair<A, B>
auto operator+(const A& a, const B& b) { return add(a, b); }
template <class A, class B>
  requires FractionPair<A, B>
auto operator-(const A& a, const B& b) { return sub(a, b); }
template <class A, class B>
  requires FractionPair<A, B>
auto operator*(const A& a, const B& b) { return mul(a, b); }
template <Number T>
fractions::F& operator+=(fractions::F& a, const T& b) { return a = a + b; }
inline fractions::F& operator+=(fractions::F& a, const fractions::F& b) { return a = a + b; }
inline fractions::F& operator-=(fractions::F& a, const fractions::F& b) { return a = a - b; }
inline fractions::F& operator*=(fractions::F& a, const fractions::F& b) { return a = a * b; }

template <Number T>
auto pow_(const fractions::F& a, const T& n) {
  if constexpr (std::floating_point<T>) return float_pow(a->to_float(), n);
  else return fractions::power(a, Int(n));
}
inline fractions::F operator-(const fractions::F& a) { return fractions::Fraction::normalized(-a->numerator(), a->denominator()); }
inline fractions::F operator+(const fractions::F& a) { return a; }
inline fractions::F neg(const fractions::F& a) { return -a; }
inline fractions::F pos(const fractions::F& a) { return a; }
inline fractions::F abs_(const fractions::F& a) { return a->numerator() < Int(0) ? -a : a; }
inline Int round(const fractions::F& a) { return a->round(); }
template <IntLike N>
fractions::F round(const fractions::F& a, const N& digits) { return a->round_to(Int(digits)); }

inline bool fractions::Fraction::py_binop(BinOp op, const Any& other, bool reflected, Any& result) {
  const F me = self(this);
  const auto apply = [&](const auto& a, const auto& b) {
    switch (op) {
      case BinOp::Add: result = Any(add(a, b)); return true;
      case BinOp::Sub: result = Any(sub(a, b)); return true;
      case BinOp::Mul: result = Any(mul(a, b)); return true;
      case BinOp::TrueDiv: result = Any(truediv(a, b)); return true;
      case BinOp::FloorDiv: result = Any(floordiv(a, b)); return true;
      case BinOp::Mod: result = Any(mod(a, b)); return true;
      default: return false;
    }
  };
  if (op == BinOp::Pow) {
    const auto* exponent = reflected ? this : dynamic_cast<Fraction*>(other.object());
    if (!reflected && (other.is_int() || other.is_bool())) {
      result = Any(power(me, other.as_int()));
    } else if (!reflected && exponent && exponent->is_integer()) {
      result = Any(power(me, exponent->n_));
    } else if (!reflected && (exponent || other.is_float())) {
      result = pow_(Any(to_float()), Any(exponent ? exponent->to_float() : other.as_float()));
    } else if (reflected && (other.is_int() || other.is_bool() || other.is_float())) {
      result = pow_(other, is_integer() ? Any(n_) : Any(to_float()));
      if (!is_integer()) result = pow_(Any(float_(other)), Any(to_float()));
    } else {
      return false;
    }
    return true;
  }
  if (other.is_int() || other.is_bool()) return reflected ? apply(other.as_int(), me) : apply(me, other.as_int());
  if (other.is_float()) return reflected ? apply(other.as_float(), me) : apply(me, other.as_float());
  if (auto* f = dynamic_cast<Fraction*>(other.object())) return reflected ? apply(self(f), me) : apply(me, self(f));
  return false;
}

}  // namespace py
