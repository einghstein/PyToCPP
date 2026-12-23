// Python's bisect: binary search in sorted sequences.
#pragma once

#include "pyrt.hpp"

namespace py::bisect {

namespace detail {
// First position in a[lo:hi] where before(item) is false.
template <class A, class F, class Before>
Int search(const A& a, const Int& lo, const OptInt& hi, F& key, Before before) {
  if (lo < Int(0)) throw_value_error("lo must be non-negative");
  std::int64_t low = clamp_i64(lo);
  std::int64_t high = hi.is_none() ? clamp_i64(len(a)) : clamp_i64(*hi);
  while (low < high) {
    const std::int64_t middle = low + (high - low) / 2;
    bool goes_right = false;
    if constexpr (std::same_as<F, NoneType>) {
      goes_right = before(index(a, Int(middle)));
    } else {
      goes_right = before(call_function(key, index(a, Int(middle))));
    }
    if (goes_right) {
      low = middle + 1;
    } else {
      high = middle;
    }
  }
  return low;
}
}  // namespace detail

template <class A, class X, class F = NoneType>
Int bisect_left(const A& a, const X& x, const Int& lo = 0, const OptInt& hi = None, F key = {}) {
  return detail::search(a, lo, hi, key, [&](const auto& item) { return lt(item, x); });
}
template <class A, class X, class F = NoneType>
Int bisect_right(const A& a, const X& x, const Int& lo = 0, const OptInt& hi = None, F key = {}) {
  return detail::search(a, lo, hi, key, [&](const auto& item) { return !lt(x, item); });
}
template <class A, class X, class F = NoneType>
Int bisect(const A& a, const X& x, const Int& lo = 0, const OptInt& hi = None, F key = {}) {
  return bisect_right(a, x, lo, hi, std::move(key));
}

template <class T, class F = NoneType>
void insort_left(const List<T>& a, std::type_identity_t<T> x, const Int& lo = 0, const OptInt& hi = None, F key = {}) {
  if constexpr (std::same_as<F, NoneType>) {
    const Int i = bisect_left(a, x, lo, hi);
    a.insert(i, std::move(x));
  } else {
    const auto x_key = call_function(key, std::as_const(x));
    a.insert(bisect_left(a, x_key, lo, hi, std::move(key)), std::move(x));
  }
}
template <class T, class F = NoneType>
void insort_right(const List<T>& a, std::type_identity_t<T> x, const Int& lo = 0, const OptInt& hi = None, F key = {}) {
  if constexpr (std::same_as<F, NoneType>) {
    const Int i = bisect_right(a, x, lo, hi);
    a.insert(i, std::move(x));
  } else {
    const auto x_key = call_function(key, std::as_const(x));
    a.insert(bisect_right(a, x_key, lo, hi, std::move(key)), std::move(x));
  }
}
template <class T, class F = NoneType>
void insort(const List<T>& a, std::type_identity_t<T> x, const Int& lo = 0, const OptInt& hi = None, F key = {}) {
  insort_right(a, std::move(x), lo, hi, std::move(key));
}

}  // namespace py::bisect
