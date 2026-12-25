// Python's builtin functions over iterables: enumerate zip map filter reversed
// sorted sum min max any all.
//
// The first five are lazy views.  They own (a handle to) what they iterate, are
// consumed by iterating, and convert to py::Iter<T>.
#pragma once

#include "func.hpp"
#include "set.hpp"

namespace py {

// ---- enumerate -------------------------------------------------------------
template <class C>
class Enumerate : public LazyView<Enumerate<C>, Tuple<Int, typename C::value_type>> {
 public:
  using T = typename C::value_type;
  Enumerate(C source, Int start) : source_(std::move(source)), next_(std::move(start)) {}
  bool step(Tuple<Int, T>& out) {
    if (!source_.step(out.template at<1>())) return false;
    out.template at<0>() = next_;
    next_ += 1;
    return true;
  }

 private:
  C source_;
  Int next_;
};
template <class X>
auto enumerate(X&& iterable, Int start = 0) {
  return Enumerate<cursor_t<X>>(cursor(std::forward<X>(iterable)), std::move(start));
}

// ---- zip -------------------------------------------------------------------
[[noreturn]] void throw_zip_strict(std::size_t argument, bool shorter);

template <class... Cs>
class Zip : public LazyView<Zip<Cs...>, Tuple<typename Cs::value_type...>> {
 public:
  using T = Tuple<typename Cs::value_type...>;
  explicit Zip(bool strict, Cs... sources) : sources_(std::move(sources)...), strict_(strict) {}
  bool step(T& out) {
    return [&]<std::size_t... I>(std::index_sequence<I...>) {
      std::size_t failed = 0;
      const bool all = ((failed = I, std::get<I>(sources_).step(out.template at<I>())) && ...);
      if (!all && strict_) [[unlikely]] check_strict<I...>(failed, out);
      return all && sizeof...(Cs) > 0;
    }(std::index_sequence_for<Cs...>());
  }

 private:
  template <std::size_t... I>
  void check_strict(std::size_t failed, T& out) {
    if (failed > 0) throw_zip_strict(failed, true);
    ((I > 0 && std::get<I>(sources_).step(out.template at<I>()) ? throw_zip_strict(I, false) : void()), ...);
  }
  std::tuple<Cs...> sources_;
  bool strict_;
};
// zip(a, b, ..., strict); strict is optional.
template <class... Xs>
auto zip(Xs&&... args) {
  constexpr std::size_t n = sizeof...(Xs);
  auto all = std::forward_as_tuple(std::forward<Xs>(args)...);
  constexpr bool has_strict = [] {
    if constexpr (n == 0) {
      return false;
    } else {
      return CBool<std::tuple_element_t<n - 1, std::tuple<Xs...>>>;
    }
  }();
  bool strict = false;
  if constexpr (has_strict) strict = std::get<n - 1>(all);
  return [&]<std::size_t... I>(std::index_sequence<I...>) {
    return Zip<cursor_t<std::tuple_element_t<I, std::tuple<Xs...>>>...>(
        strict, cursor(std::forward<std::tuple_element_t<I, std::tuple<Xs...>>>(std::get<I>(all)))...);
  }(std::make_index_sequence<n - has_strict>());
}

// zip(*rows)
template <class T>
class ZipStar : public LazyView<ZipStar<T>, VTuple<T>> {
 public:
  ZipStar(std::vector<Iter<T>> sources, bool strict) : sources_(std::move(sources)), strict_(strict) {}
  bool step(VTuple<T>& out) {
    if (sources_.empty()) return false;
    Buffer<T> items;
    items.reserve(sources_.size());
    for (std::size_t i = 0; i < sources_.size(); ++i) {
      T item{};
      if (!sources_[i].step(item)) {
        if (strict_) check_strict(i);
        return false;
      }
      items.push_back(std::move(item));
    }
    out = VTuple<T>::adopt(std::move(items));
    return true;
  }

 private:
  void check_strict(std::size_t failed) {
    if (failed > 0) throw_zip_strict(failed, true);
    T ignored{};
    for (std::size_t i = 1; i < sources_.size(); ++i) {
      if (sources_[i].step(ignored)) throw_zip_strict(i, false);
    }
  }
  std::vector<Iter<T>> sources_;
  bool strict_;
};
template <class X>
auto zip_star(const X& rows, bool strict = false) {
  using T = elem_t<elem_t<X>>;
  std::vector<Iter<T>> sources;
  auto items = cursor(rows);
  typename decltype(items)::value_type row{};
  while (items.step(row)) sources.push_back(iter(row));
  return ZipStar<T>(std::move(sources), strict);
}

// ---- map and filter --------------------------------------------------------
namespace detail {
template <class F, class... A>
auto call_for_value(F& f, A&&... args) {
  if constexpr (std::is_void_v<decltype(call_function(f, std::forward<A>(args)...))>) {
    call_function(f, std::forward<A>(args)...);
    return None;
  } else {
    return call_function(f, std::forward<A>(args)...);
  }
}
template <class F, class... A>
using result_t = value_t<decltype(call_for_value(std::declval<F&>(), std::declval<A>()...))>;
}  // namespace detail

template <class F, class... Cs>
class Map : public LazyView<Map<F, Cs...>, detail::result_t<F, typename Cs::value_type...>> {
 public:
  using T = detail::result_t<F, typename Cs::value_type...>;
  explicit Map(F f, Cs... sources) : function_(std::move(f)), sources_(std::move(sources)...) {}
  bool step(T& out) {
    return [&]<std::size_t... I>(std::index_sequence<I...>) {
      std::tuple<typename Cs::value_type...> args;
      if (!(std::get<I>(sources_).step(std::get<I>(args)) && ...)) return false;
      out = detail::call_for_value(function_, std::move(std::get<I>(args))...);
      return true;
    }(std::index_sequence_for<Cs...>());
  }

 private:
  F function_;
  std::tuple<Cs...> sources_;
};
template <class F, class... Xs>
auto map(F f, Xs&&... iterables) {
  return Map<F, cursor_t<Xs>...>(std::move(f), cursor(std::forward<Xs>(iterables))...);
}

template <class F, class C>
class Filter : public LazyView<Filter<F, C>, typename C::value_type> {
 public:
  using T = typename C::value_type;
  Filter(F f, C source) : function_(std::move(f)), source_(std::move(source)) {}
  bool step(T& out) {
    while (source_.step(out)) {
      if constexpr (std::same_as<F, NoneType>) {
        if (truthy(out)) return true;
      } else {
        if (is_no_function(function_) ? truthy(out) : truthy(call_function(function_, std::as_const(out)))) return true;
      }
    }
    return false;
  }

 private:
  F function_;
  C source_;
};
template <class F, class X>
auto filter(F f, X&& iterable) {
  return Filter<F, cursor_t<X>>(std::move(f), cursor(std::forward<X>(iterable)));
}

// ---- reversed --------------------------------------------------------------
class ReversedRange : public LazyView<ReversedRange, Int> {
 public:
  explicit ReversedRange(const Range& r) : range_(r.slice(None, None, -1)), it_(range_.begin()) {}
  Range::iterator begin() const { return it_; }
  bool step(Int& out) {
    if (!(it_ != IterEnd{})) return false;
    out = *it_;
    ++it_;
    return true;
  }

 private:
  Range range_;
  Range::iterator it_;
};
// Any sequence with len() and indexing.
template <class X>
class ReversedSequence : public LazyView<ReversedSequence<X>, value_t<decltype(index(std::declval<const X&>(), Int(0)))>> {
 public:
  using T = value_t<decltype(index(std::declval<const X&>(), Int(0)))>;
  explicit ReversedSequence(X x) : items_(std::move(x)), i_(len(items_)) {}
  bool step(T& out) {
    if (i_ <= Int(0)) return false;
    i_ -= 1;
    out = index(items_, i_);
    return true;
  }

 private:
  X items_;
  Int i_;
};
Iter<Any> reversed_any(const Any& x);

template <class X>
auto reversed(const X& x) {
  if constexpr (std::same_as<X, Any>) {
    return reversed_any(x);
  } else if constexpr (std::same_as<X, Range>) {
    return ReversedRange(x);
  } else if constexpr (DictLike<X>) {
    return x.keys().reversed();
  } else if constexpr (requires { x.reversed(); }) {
    return x.reversed();
  } else if constexpr (requires { x->__reversed__(); }) {
    return cursor(x->__reversed__());
  } else {
    return ReversedSequence<X>(x);
  }
}

// ---- sorted ----------------------------------------------------------------
template <class X, class F = NoneType>
auto sorted(const X& iterable, F key = {}, bool reverse = false) {
  auto out = List<elem_t<X>>::make(iterable);
  if (out.size() > 1) sort_buffer(out.get()->items, key, reverse);
  return out;
}

// ---- any, all --------------------------------------------------------------
template <class X>
bool any(X&& iterable) {
  auto items = cursor(std::forward<X>(iterable));
  typename decltype(items)::value_type item{};
  while (items.step(item)) {
    if (truthy(item)) return true;
  }
  return false;
}
template <class X>
bool all(X&& iterable) {
  auto items = cursor(std::forward<X>(iterable));
  typename decltype(items)::value_type item{};
  while (items.step(item)) {
    if (!truthy(item)) return false;
  }
  return true;
}

// ---- sum -------------------------------------------------------------------
// CPython's float summation (Neumaier's compensated algorithm).
class FloatSum {
 public:
  explicit FloatSum(double start) : sum_(start) {}
  void add(double x) noexcept {
    const double t = sum_ + x;
    correction_ += std::fabs(sum_) >= std::fabs(x) ? (sum_ - t) + x : (x - t) + sum_;
    sum_ = t;
  }
  void add_int(double x) noexcept { sum_ += x; }
  double result() const noexcept {
    return correction_ != 0.0 && std::isfinite(correction_) ? sum_ + correction_ : sum_;
  }

 private:
  double sum_, correction_ = 0.0;
};
[[noreturn]] void throw_sum_of_strings();
Any sum_any(const Iter<Any>& items, Any start);

// A cursor that may already have been advanced, as an iterator over Any.
template <class C>
Iter<Any> any_iter(C cursor) {
  if constexpr (std::same_as<C, Iter<Any>>) {
    return cursor;
  } else {
    return Iter<Any>(new CursorIter<Any, C>(std::move(cursor)));
  }
}

template <class X, class S = Int>
auto sum(X&& iterable, S start_value = S()) {
  using T = elem_t<X>;
  using Start = value_t<S>;
  const Start start = start_value;
  if constexpr (std::same_as<Start, Str>) throw_sum_of_strings();
  auto items = cursor(std::forward<X>(iterable));
  typename decltype(items)::value_type item{};
  if constexpr (IntLike<T> && IntLike<Start>) {
    Int total = start;
    while (items.step(item)) total += Int(item);
    return total;
  } else if constexpr (Number<T> && Number<Start>) {
    if constexpr (IntLike<Start>) {  // int + first float is a plain addition
      if (!items.step(item)) return to_double(Int(start));
      FloatSum total(to_double(Int(start)) + item);
      while (items.step(item)) total.add(item);
      return total.result();
    } else {
      FloatSum total(start);
      while (items.step(item)) {
        if constexpr (std::same_as<T, double>) {
          total.add(item);
        } else {
          total.add_int(to_double(Int(item)));
        }
      }
      return total.result();
    }
  } else if constexpr (std::same_as<T, Any> || std::same_as<Start, Any>) {
    return sum_any(any_iter(std::move(items)), Any(start));
  } else if constexpr (std::same_as<T, Start> && requires { start.concat_size(); }) {
    Start total = start.copy();  // lists: extend one copy
    while (items.step(item)) total.extend(item);
    return total;
  } else {
    using R = value_t<decltype(add(start, item))>;
    if constexpr (std::same_as<R, Start>) {
      R total = start;
      while (items.step(item)) total = add(total, item);
      return total;
    } else {
      return sum_any(any_iter(std::move(items)), Any(start));
    }
  }
}

// ---- min, max --------------------------------------------------------------
// min(iterable), min(iterable, key), min(iterable, key, default), min(a, b, c...)
// and min_key(a, b, key, c...); key may be None.
template <class K, class X>
concept KeyFor = std::same_as<K, NoneType> ||
                 (Iterable<X> && !std::same_as<K, Any> && std::invocable<K&, const elem_t<X>&>);

namespace detail {
struct Less {
  static constexpr const char* name = "min";
  template <class A, class B>
  static bool better(const A& a, const B& b) { return lt(a, b); }
};
struct Greater {
  static constexpr const char* name = "max";
  template <class A, class B>
  static bool better(const A& a, const B& b) { return gt(a, b); }
};
// Moves the best item into `best`; false when there is none.
template <class Order, class C, class F, class T>
bool select(C items, F& key, T& best) {
  if (!items.step(best)) return false;
  T item{};
  if constexpr (!std::same_as<F, NoneType>) {
    if (!is_no_function(key)) {
      auto best_key = call_for_value(key, std::as_const(best));
      while (items.step(item)) {
        auto item_key = call_for_value(key, std::as_const(item));
        if (Order::better(item_key, best_key)) {
          best = std::move(item);
          best_key = std::move(item_key);
        }
      }
      return true;
    }
  }
  while (items.step(item)) {
    if (Order::better(item, best)) best = std::move(item);
  }
  return true;
}
template <class Order, class X, class F>
auto select_or_raise(const X& iterable, F& key) {
  elem_t<X> best{};
  if (!select<Order>(cursor(iterable), key, best)) {
    throw_value_error(std::string(Order::name) + "() iterable argument is empty");
  }
  return best;
}
template <class Order, class X, class F, class D>
auto select_or_default(const X& iterable, F& key, const D& fallback) {
  using R = join_t<elem_t<X>, D>;
  elem_t<X> best{};
  if (select<Order>(cursor(iterable), key, best)) return to_value<R>(std::move(best));
  return to_value<R>(value_t<D>(fallback));
}
template <class R, class C>
struct Converting {  // the items of a cursor as values of type R
  using value_type = R;
  C items;
  bool step(R& out) {
    typename C::value_type item{};
    if (!items.step(item)) return false;
    out = to_value<R>(std::move(item));
    return true;
  }
};
// The result type is known: (1, 2) may have to become a tuple that can also be None.
template <class Order, class R, class X, class F, class D>
R select_or(const X& iterable, F& key, const D& fallback) {
  auto items = cursor(iterable);
  R best{};
  bool found;
  if constexpr (std::same_as<elem_t<X>, R>) {
    found = select<Order>(std::move(items), key, best);
  } else {
    found = select<Order>(Converting<R, decltype(items)>{std::move(items)}, key, best);
  }
  return found ? best : to_value<R>(value_t<D>(fallback));
}
template <class Order, class A>
A select_value(A a) {
  return a;
}
template <class Order, class A, class B, class... Rest>
auto select_value(const A& a, const B& b, const Rest&... rest) {
  using R = typename common_elem<value_t<A>, value_t<B>, value_t<Rest>...>::type;
  R best = to_value<R>(value_t<A>(a));
  const auto consider = [&](R x) {
    if (Order::better(x, best)) best = std::move(x);
  };
  consider(to_value<R>(value_t<B>(b)));
  (consider(to_value<R>(value_t<Rest>(rest))), ...);
  return best;
}
template <class Order, class A, class B, class F, class... Rest>
auto select_value_by(const A& a, const B& b, F& key, const Rest&... rest) {
  using R = typename common_elem<value_t<A>, value_t<B>, value_t<Rest>...>::type;
  return select_or_raise<Order>(List<R>{to_value<R>(value_t<A>(a)), to_value<R>(value_t<B>(b)), to_value<R>(value_t<Rest>(rest))...}, key);
}
}  // namespace detail

#define PYRT_MIN_MAX(name, Order)                                                              \
  template <class X>                                                                           \
  auto name(const X& iterable) {                                                               \
    NoneType no_key;                                                                           \
    return detail::select_or_raise<detail::Order>(iterable, no_key);                           \
  }                                                                                            \
  template <class X, class F>                                                                  \
    requires KeyFor<F, X>                                                                      \
  auto name(const X& iterable, F key) {                                                        \
    return detail::select_or_raise<detail::Order>(iterable, key);                              \
  }                                                                                            \
  template <class X, class F, class D>                                                         \
    requires KeyFor<F, X>                                                                      \
  auto name(const X& iterable, F key, const D& fallback) {                                     \
    return detail::select_or_default<detail::Order>(iterable, key, fallback);                  \
  }                                                                                            \
  template <class R, class X, class F, class D>                                                \
  R name##_or(const X& iterable, F key, const D& fallback) {                                   \
    return detail::select_or<detail::Order, R>(iterable, key, fallback);                       \
  }                                                                                            \
  template <class A, class B, class... Rest>                                                   \
    requires(!KeyFor<B, A>)                                                                    \
  auto name(const A& a, const B& b, const Rest&... rest) {                                     \
    return detail::select_value<detail::Order>(a, b, rest...);                                 \
  }                                                                                            \
  template <class A, class B, class F, class... Rest>                                          \
  auto name##_key(const A& a, const B& b, F key, const Rest&... rest) {                        \
    return detail::select_value_by<detail::Order>(a, b, key, rest...);                         \
  }                                                                                            \
  template <class X> /* name(*items) */                                                        \
  auto name##_star(const X& items) { return name(List<elem_t<X>>::make(items)); }              \
  template <class F, class X> /* name(*items, key=key) */                                      \
  auto name##_key_star(F key, const X& items) { return name(List<elem_t<X>>::make(items), key); }
PYRT_MIN_MAX(min, Less)
PYRT_MIN_MAX(max, Greater)
#undef PYRT_MIN_MAX

// ---- a, b = iterable ---------------------------------------------------------------------------
namespace detail {
[[noreturn]] PYRT_COLD inline void unpack_failed(std::size_t wanted, std::size_t got) {
  const std::string expected = "values to unpack (expected " + std::to_string(wanted);
  throw_value_error(got > wanted ? "too many " + expected + ")" : "not enough " + expected + ", got " + std::to_string(got) + ")");
}
[[noreturn]] PYRT_COLD inline void cannot_unpack(const Any& x) {
  throw_type_error("cannot unpack non-iterable " + type_name(x).to_std() + " object");
}
template <class T, std::size_t N, class Items>
auto first_items(const Items& items) {
  return [&]<std::size_t... I>(std::index_sequence<I...>) {
    return Tuple<std::remove_cvref_t<decltype((void(I), std::declval<T>()))>...>{T(items[I])...};
  }(std::make_index_sequence<N>());
}
template <class T, std::size_t N, class Items>
auto exactly(const Items& items) {
  if (items.size() != N) unpack_failed(N, items.size());
  return first_items<T, N>(items);
}
}  // namespace detail
template <std::size_t N, class X>
auto unpack(const X& iterable) {
  using T = std::remove_cvref_t<elem_t<const X>>;
  if constexpr (Nullable<X>)
    if (is_none(iterable)) detail::cannot_unpack(None);
  if constexpr (std::same_as<X, List<T>>) {
    return detail::exactly<T, N>(iterable.get()->items);
  } else if constexpr (std::same_as<X, VTuple<T>>) {
    return detail::exactly<T, N>(iterable.view());
  } else {
    if constexpr (std::same_as<X, Any>) {
      if (auto* tuple = detail::object_cast<VTupleObj<Any>>(iterable.object())) return detail::exactly<Any, N>(tuple->items);
      if (auto* list = detail::object_cast<ListObj<Any>>(iterable.object())) return detail::exactly<Any, N>(list->items);
      if (!iterable.is_object() && !iterable.is_str()) detail::cannot_unpack(iterable);
    }
    std::array<T, N> items{};
    std::size_t count = 0;
    for (auto&& item : iterable) {
      if (count == N) detail::unpack_failed(N, N + 1);
      items[count++] = item;
    }
    if (count < N) detail::unpack_failed(N, count);
    return detail::first_items<T, N>(items);
  }
}

}  // namespace py
