// Python's statistics for int and float data.
//
// CPython computes with exact fractions and rounds once.  Here int data uses Int
// and float data exact sums of doubles (math's ExactSum); the final division or
// square root is then corrected to the nearest double.
#pragma once

#include "mod_math.hpp"

namespace py::statistics {

class StatisticsError : public PYRT_BASE ValueError {
 public:
  Str py_type_name() override { return "StatisticsError"; }
  std::string_view py_module() override { return "statistics"; }
};

namespace detail {
using math::detail::exact_product;
using math::detail::ExactSum;

[[noreturn]] inline void fail(std::string_view message) { throw_error<StatisticsError>(message); }

// The data as ints, or as floats when there is a float among them.
struct Data {
  std::vector<Int> ints;
  std::vector<double> floats;
  bool is_float = false;
  std::size_t size() const { return is_float ? floats.size() : ints.size(); }
};
template <class X>
Data read(const X& source) {
  Data data;
  const auto add = [&](const Any& x) {
    if (!x.is_float() && !x.is_int() && !x.is_bool())
      throw_type_error("PyToCPP: statistics supports int and float data, not " + type_name_std(x));
    if (x.is_float() && !data.is_float) {
      data.is_float = true;
      for (const Int& n : data.ints) data.floats.push_back(to_double(n));
    }
    if (data.is_float) {
      data.floats.push_back(math::detail::real(x));
    } else {
      data.ints.push_back(x.as_int());
    }
  };
  data.is_float = std::same_as<elem_t<X>, double>;
  auto items = cursor(source);
  typename decltype(items)::value_type x{};
  while (items.step(x)) add(Any(x));
  return data;
}

inline void add_product(ExactSum& sum, double a, double b, double c) {
  const auto p = exact_product(a, b);
  for (const double part : {p.hi, p.lo}) {
    const auto q = exact_product(part, c);
    sum.add(q.hi);
    sum.add(q.lo);
  }
}
// The double nearest to the number r >= 0 whose guess is q.  above(lo, hi) tells
// whether r > lo + hi (1), r < lo + hi (-1) or r == lo + hi (0).
template <class F>
double nearest(double q, F above) {
  const auto even = [](double x) { return (std::bit_cast<std::uint64_t>(x) & 1) == 0; };
  for (int i = 0; i < 4 && std::isfinite(q); ++i) {
    const double up = std::nextafter(q, math::inf), down = std::nextafter(q, -math::inf);
    const int high = above(q, (up - q) / 2), low = above(q, (down - q) / 2);
    if (high > 0 || (high == 0 && !even(q))) q = up;
    else if (low < 0 || (low == 0 && !even(q))) q = down;
    else break;
  }
  return q;
}
inline int sign(double x) { return (x > 0) - (x < 0); }
inline double quotient(const ExactSum& n, double d) {
  return nearest(n.result() / d, [&](double hi, double lo) {
    ExactSum rest = n;
    add_product(rest, -hi, d, 1.0);
    add_product(rest, -lo, d, 1.0);
    return sign(rest.result());
  });
}
inline double root_of_quotient(const ExactSum& n, double d) {
  if (n.result() == 0.0) return 0.0;
  return nearest(std::sqrt(n.result() / d), [&](double hi, double lo) {
    ExactSum rest = n;
    add_product(rest, -hi, hi, d);
    add_product(rest, -2 * hi, lo, d);
    add_product(rest, -lo, lo, d);
    return sign(rest.result());
  });
}
inline ExactSum exact(const Int& n) {
  ExactSum sum;
  const Int high = lshift(rshift(n, 32), 32);
  sum.add(to_double(high));
  sum.add(to_double(n - high));
  return sum;
}
inline Any int_quotient(const Int& n, const Int& d) {
  return mod(n, d) == Int(0) ? Any(floordiv(n, d)) : Any(truediv(n, d));
}

// count * (sum of squared deviations): exact, as Int or as a sum of doubles.
struct Spread {
  explicit Spread(const Data& data) : count(static_cast<std::int64_t>(data.size())), is_float(data.is_float) {
    if (!is_float) {
      Int sum = 0, squares = 0;
      for (const Int& x : data.ints) {
        const Int d = x - data.ints[0];  // keeps the numbers small
        sum += d;
        squares += d * d;
      }
      ints = count * squares - sum * sum;
      return;
    }
    ExactSum sum;
    const double n = to_double(count);
    for (const double x : data.floats) {
      finite = finite && std::isfinite(x);
      if (!finite) return;
      sum.add(x);
      add_product(floats, x, x, n);
    }
    for (const double a : sum.partials()) {
      for (const double b : sum.partials()) add_product(floats, a, -b, 1.0);
    }
  }
  Any variance(const Int& d) const {
    if (!is_float) return int_quotient(ints, count * d);
    return finite ? quotient(floats, to_double(count * d)) : math::nan;
  }
  double deviation(const Int& d) const {
    if (!finite) return math::nan;
    return root_of_quotient(is_float ? floats : exact(ints), to_double(count * d));
  }

  Int count, ints = 0;
  ExactSum floats;
  bool is_float, finite = true;
};

// Any for int data, double when the elements are doubles.
template <class X>
using number_t = std::conditional_t<std::same_as<elem_t<X>, double>, double, Any>;

template <class T>
Any halfway(const T& a, const T& b) { return truediv(Any(a) + Any(b), Any(2)); }
template <class X>
auto sorted_data(const X& data, const char* message) {
  auto items = List<elem_t<X>>::make(data);
  if (items.size() == 0) fail(message);
  items.sort();
  return items;
}
}  // namespace detail

// ---- Averages --------------------------------------------------------------
template <class X>
detail::number_t<X> mean(const X& source) {
  using R = detail::number_t<X>;
  const detail::Data data = detail::read(source);
  if (data.size() == 0) detail::fail("mean requires at least one data point");
  const Int n = data.size();
  if (data.is_float) {
    detail::ExactSum sum;
    double plain = 0.0;
    for (const double x : data.floats) plain += x;
    if (!std::isfinite(plain)) return cast<R>(plain);
    for (const double x : data.floats) sum.add(x);
    return cast<R>(detail::quotient(sum, to_double(n)));
  }
  Int sum = 0;
  for (const Int& x : data.ints) sum += x;
  return cast<R>(detail::int_quotient(sum, n));
}
template <class X>
double fmean(const X& source) {
  const auto items = List<elem_t<X>>::make(source);
  if (items.size() == 0) detail::fail("fmean requires at least one data point");
  return math::fsum(items) / to_double(Int(items.size()));
}
template <class X>
double geometric_mean(const X& source) {
  detail::ExactSum logs;
  bool found_zero = false;
  std::int64_t n = 0;
  for (const auto& item : List<elem_t<X>>::make(source)) {
    const double x = math::detail::real(item);
    ++n;
    if (x > 0.0 || std::isnan(x)) logs.add(std::log(x));
    else if (x == 0.0) found_zero = true;
    else detail::fail("No negative inputs allowed");
  }
  if (n == 0) detail::fail("Must have a non-empty dataset");
  const double total = logs.result();
  if (std::isnan(total)) return math::nan;
  if (found_zero) return total == math::inf ? math::nan : 0.0;
  return math::exp(total / to_double(Int(n)));
}

// Any: a single value is returned as it is, and data with a zero gives the int 0.
template <class X>
Any harmonic_mean(const X& source) {
  constexpr const char* negative = "harmonic mean does not support negative values";
  const auto items = List<Any>::make(source);
  if (items.size() == 0) detail::fail("harmonic_mean requires at least one data point");
  if (items.size() == 1) {
    if (math::detail::real(items[0]) < 0.0) detail::fail(negative);
    return items[0];
  }
  detail::ExactSum sum;  // of the reciprocals, which CPython rounds too
  bool found_zero = false;
  for (const Any& item : items) {
    const double x = math::detail::real(item);
    if (x < 0.0) detail::fail(negative);
    if (x == 0.0) found_zero = true;
    if (!found_zero) sum.add(1.0 / x);
  }
  if (found_zero) return Int(0);
  const double n = to_double(Int(items.size()));
  return detail::nearest(n / sum.result(), [&](double hi, double lo) {
    detail::ExactSum rest;
    rest.add(n);
    for (const double part : sum.partials()) {
      detail::add_product(rest, -hi, part, 1.0);
      detail::add_product(rest, -lo, part, 1.0);
    }
    return detail::sign(rest.result());
  });
}

template <class X>
detail::number_t<X> median(const X& data) {
  using R = detail::number_t<X>;
  const auto items = detail::sorted_data(data, "no median for empty data");
  const std::size_t n = items.size();
  if (n % 2 == 1) return cast<R>(items.data()[n / 2]);
  return cast<R>(detail::halfway(items.data()[n / 2 - 1], items.data()[n / 2]));
}
template <class X>
auto median_low(const X& data) {
  const auto items = detail::sorted_data(data, "no median for empty data");
  return elem_t<X>(items.data()[(items.size() - 1) / 2]);
}
template <class X>
auto median_high(const X& data) {
  const auto items = detail::sorted_data(data, "no median for empty data");
  return elem_t<X>(items.data()[items.size() / 2]);
}

namespace detail {
// The elements in order of first appearance with their counts.
template <class X>
auto counts(const X& data) {
  auto out = Dict<elem_t<X>, Int>::make();
  for (const auto& x : List<elem_t<X>>::make(data)) out.set(x, out.get(x, Int(0)) + Int(1));
  return out;
}
}  // namespace detail
template <class X>
auto multimode(const X& data) {
  const auto counts = detail::counts(data);
  Int most = 0;
  for (const Int& n : counts.values()) most = std::max(most, n);
  auto out = List<elem_t<X>>::make();
  for (const auto& [x, n] : counts.items()) {
    if (n == most) out.append(x);
  }
  return out;
}
template <class X>
auto mode(const X& data) {
  const auto modes = multimode(data);
  if (modes.size() == 0) detail::fail("no mode for empty data");
  return elem_t<X>(modes.data()[0]);
}

// ---- Spread ----------------------------------------------------------------
template <class X>
detail::number_t<X> variance(const X& source) {
  const detail::Data data = detail::read(source);
  if (data.size() < 2) detail::fail("variance requires at least two data points");
  return cast<detail::number_t<X>>(detail::Spread(data).variance(Int(data.size() - 1)));
}
template <class X>
detail::number_t<X> pvariance(const X& source) {
  const detail::Data data = detail::read(source);
  if (data.size() < 1) detail::fail("pvariance requires at least one data point");
  return cast<detail::number_t<X>>(detail::Spread(data).variance(Int(data.size())));
}
template <class X>
double stdev(const X& source) {
  const detail::Data data = detail::read(source);
  if (data.size() < 2) detail::fail("stdev requires at least two data points");
  return detail::Spread(data).deviation(Int(data.size() - 1));
}
template <class X>
double pstdev(const X& source) {
  const detail::Data data = detail::read(source);
  if (data.size() < 1) detail::fail("pstdev requires at least one data point");
  return detail::Spread(data).deviation(Int(data.size()));
}

template <class X>
List<detail::number_t<X>> quantiles(const X& data, const Int& n = 4, const Str& method = "exclusive") {
  using R = detail::number_t<X>;
  if (n < Int(1)) detail::fail("n must be at least 1");
  const auto items = detail::sorted_data(data, "must have at least one data point");
  const Int size = items.size();
  auto out = List<R>::make();
  const auto between = [&](const Int& j, const Int& delta) {
    const Any low(items[j]), high(items[j + Int(1)]);
    out.append(cast<R>(truediv(low * Any(n - delta) + high * Any(delta), Any(n))));
  };
  if (size == Int(1)) {
    for (Int i = 1; i < n; ++i) out.append(cast<R>(items[0]));
  } else if (eq(method, "inclusive")) {
    for (Int i = 1; i < n; ++i) between(floordiv(i * (size - Int(1)), n), mod(i * (size - Int(1)), n));
  } else if (eq(method, "exclusive")) {
    for (Int i = 1; i < n; ++i) {
      const Int m = size + Int(1);
      const Int j = std::clamp(floordiv(i * m, n), Int(1), size - Int(1));
      between(j - Int(1), i * m - j * n);
    }
  } else {
    throw_value_error("Unknown method: " + repr(method).to_std());
  }
  return out;
}

}  // namespace py::statistics
