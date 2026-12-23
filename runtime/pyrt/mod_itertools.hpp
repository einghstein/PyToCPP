// Python's itertools.  Every function returns a lazy view (LazyView in
// iter.hpp) that owns its sources and converts to py::Iter<T>.
//
// Functions whose element type is a join of several arguments take it as a
// template argument: chain<T>(a, b).  `f_star(...)` is `f(*items)`.
#pragma once

#include <memory>
#include <numeric>

#include "pyrt.hpp"

namespace py::itertools {

namespace detail {
// One step of a cursor whose elements may need a conversion to T.
template <class T, class C>
bool step_as(C& source, T& out) {
  using E = typename C::value_type;
  if constexpr (std::same_as<E, T>) {
    return source.step(out);
  } else {
    E item{};
    if (!source.step(item)) return false;
    out = to_value<T>(std::move(item));
    return true;
  }
}
inline std::size_t checked_size(const Int& n, const char* message) {
  if (n < Int(0)) throw_value_error(message);
  return static_cast<std::size_t>(clamp_i64(n));
}
template <class T, class Pick>
VTuple<T> tuple_of(std::size_t n, Pick pick) {
  Buffer<T> items;
  items.reserve(n);
  for (std::size_t i = 0; i < n; ++i) items.push_back(pick(i));
  return VTuple<T>::adopt(std::move(items));
}
}  // namespace detail

// ---- Endless iterators -----------------------------------------------------
template <class T, class S>
class Count : public LazyView<Count<T, S>, T> {
 public:
  Count(T start, S step) : value_(std::move(start)), step_(std::move(step)) {}
  bool step(T& out) {
    if (std::exchange(started_, true)) value_ = value_ + step_;
    out = value_;
    return true;
  }

 private:
  T value_;
  S step_;
  bool started_ = false;
};
template <class A = Int, class B = Int>
auto count(const A& start = A(0), const B& step = B(1)) {
  using S = value_t<A>;
  using D = value_t<B>;
  if constexpr (std::same_as<S, D>) {
    return Count<S, D>(start, step);
  } else if constexpr (std::same_as<S, double> && IntLike<D>) {
    return Count<double, double>(start, to_double(Int(step)));
  } else {
    return Count<Any, Any>(Any(start), Any(step));  // count(1, 0.5): 1, 1.5, ...
  }
}

template <class C>
class Cycle : public LazyView<Cycle<C>, typename C::value_type> {
 public:
  using T = typename C::value_type;
  explicit Cycle(C source) : source_(std::move(source)) {}
  Cycle(const Cycle& o) : source_(o.source_), i_(o.i_) {
    for (const T& x : o.saved_) saved_.push_back(x);
  }
  Cycle(Cycle&&) = default;
  bool step(T& out) {
    if (source_) {
      if (source_->step(out)) {
        saved_.push_back(out);
        return true;
      }
      source_.reset();
    }
    if (saved_.empty()) return false;
    out = saved_[i_];
    i_ = i_ + 1 == saved_.size() ? 0 : i_ + 1;
    return true;
  }

 private:
  std::optional<C> source_;
  Buffer<T> saved_;
  std::size_t i_ = 0;
};
template <class X>
auto cycle(X&& iterable) {
  return Cycle<cursor_t<X>>(cursor(std::forward<X>(iterable)));
}

template <class T>
class Repeat : public LazyView<Repeat<T>, T> {
 public:
  Repeat(T value, std::int64_t left) : value_(std::move(value)), left_(left) {}
  bool step(T& out) {
    if (left_ == 0) return false;
    if (left_ > 0) --left_;
    out = value_;
    return true;
  }

 private:
  T value_;
  std::int64_t left_;  // negative: endless
};
template <class V>
auto repeat(V&& value) {
  return Repeat<value_t<V>>(std::forward<V>(value), -1);
}
template <class V, class N>
auto repeat(V&& value, const N& times) {
  const Int n = [&] {
    if constexpr (std::same_as<N, Any>) return to_index(times);
    else return Int(times);
  }();
  return Repeat<value_t<V>>(std::forward<V>(value), std::max<std::int64_t>(clamp_i64(n), 0));
}

// ---- chain -----------------------------------------------------------------
template <class T, class... Cs>
class Chain : public LazyView<Chain<T, Cs...>, T> {
 public:
  explicit Chain(Cs... sources) : sources_(std::move(sources)...) {}
  bool step(T& out) { return step_from<0>(out); }

 private:
  template <std::size_t I>
  bool step_from(T& out) {
    if constexpr (I == sizeof...(Cs)) {
      return false;
    } else {
      if (current_ == I) {
        if (detail::step_as<T>(std::get<I>(sources_), out)) return true;
        ++current_;
      }
      return step_from<I + 1>(out);
    }
  }
  std::tuple<Cs...> sources_;
  std::size_t current_ = 0;
};
template <class T, class... Xs>
auto chain(Xs&&... iterables) {
  return Chain<T, cursor_t<Xs>...>(cursor(std::forward<Xs>(iterables))...);
}

template <class T, class C>
class ChainAll : public LazyView<ChainAll<T, C>, T> {
  using Inner = decltype(cursor(std::declval<const typename C::value_type&>()));

 public:
  explicit ChainAll(C sources) : sources_(std::move(sources)) {}
  bool step(T& out) {
    while (true) {
      if (current_) {
        if (detail::step_as<T>(*current_, out)) return true;
        current_.reset();
      }
      typename C::value_type next{};
      if (!sources_.step(next)) return false;
      current_.emplace(cursor(std::as_const(next)));
    }
  }

 private:
  C sources_;
  std::optional<Inner> current_;
};
template <class T, class X>
auto chain_star(X&& iterables) {
  return ChainAll<T, cursor_t<X>>(cursor(std::forward<X>(iterables)));
}
template <class X>
auto chain_from_iterable(X&& iterables) {
  return chain_star<elem_t<elem_t<X>>>(std::forward<X>(iterables));
}

// ---- accumulate ------------------------------------------------------------
template <class R, class C, class F>
class Accumulate : public LazyView<Accumulate<R, C, F>, R> {
 public:
  Accumulate(C source, F function, std::optional<R> initial)
      : source_(std::move(source)), function_(std::move(function)), initial_(std::move(initial)) {}
  bool step(R& out) {
    if (!total_) {
      if (initial_) {
        total_ = std::exchange(initial_, std::nullopt);
      } else {
        R first{};
        if (!detail::step_as<R>(source_, first)) return false;
        total_ = std::move(first);
      }
    } else {
      typename C::value_type item{};
      if (!source_.step(item)) return false;
      if constexpr (std::same_as<F, NoneType>) {
        total_ = to_value<R>(add(*total_, item));
      } else {
        total_ = to_value<R>(call_function(function_, *total_, item));
      }
    }
    out = *total_;
    return true;
  }

 private:
  C source_;
  F function_;
  std::optional<R> initial_, total_;
};
template <class R, class X, class F = NoneType, class I = NoneType>
auto accumulate(X&& iterable, F function = {}, I&& initial = {}) {
  std::optional<R> start;
  if constexpr (!std::same_as<std::remove_cvref_t<I>, NoneType>) start = to_value<R>(std::forward<I>(initial));
  return Accumulate<R, cursor_t<X>, F>(cursor(std::forward<X>(iterable)), std::move(function), std::move(start));
}

// ---- Selecting items -------------------------------------------------------
template <class C>
class Islice : public LazyView<Islice<C>, typename C::value_type> {
 public:
  using T = typename C::value_type;
  Islice(C source, std::int64_t start, std::int64_t stop, std::int64_t step)
      : source_(std::move(source)), next_(start), stop_(stop), step_(step) {}
  bool step(T& out) {
    if (!source_) return false;
    for (; taken_ < next_; ++taken_) {
      if (!source_->step(out)) return finish();
    }
    if (stop_ >= 0 && taken_ >= stop_) return finish();
    if (!source_->step(out)) return finish();
    ++taken_;
    if (__builtin_add_overflow(next_, step_, &next_) || (stop_ >= 0 && next_ > stop_)) next_ = stop_;
    return true;
  }

 private:
  bool finish() {
    source_.reset();
    return false;
  }
  std::optional<C> source_;
  std::int64_t taken_ = 0, next_, stop_, step_;  // stop_ < 0: none
};
namespace detail {
inline std::int64_t slice_bound(const OptInt& v, std::int64_t missing, const char* message) {
  if (v.is_none()) return missing;
  if (*v < Int(0)) throw_value_error(message);
  return clamp_i64(*v);
}
}  // namespace detail
template <class X>
auto islice(X&& iterable, const OptInt& start, const OptInt& stop, const OptInt& step = None) {
  const std::int64_t end = detail::slice_bound(
      stop, -1, "Stop argument for islice() must be None or an integer: 0 <= x <= sys.maxsize.");
  const std::int64_t begin = detail::slice_bound(
      start, 0, "Indices for islice() must be None or an integer: 0 <= x <= sys.maxsize.");
  if (!step.is_none() && *step < Int(1)) throw_value_error("Step for islice() must be a positive integer or None.");
  const std::int64_t by = step.is_none() ? 1 : clamp_i64(*step);
  return Islice<cursor_t<X>>(cursor(std::forward<X>(iterable)), begin, end, by);
}
template <class X>
auto islice(X&& iterable, const OptInt& stop) {
  return islice(std::forward<X>(iterable), None, stop);
}

template <class F, class C>
class TakeWhile : public LazyView<TakeWhile<F, C>, typename C::value_type> {
 public:
  using T = typename C::value_type;
  TakeWhile(F f, C source) : predicate_(std::move(f)), source_(std::move(source)) {}
  bool step(T& out) {
    if (done_ || !source_.step(out)) return false;
    done_ = !truthy(call_function(predicate_, std::as_const(out)));
    return !done_;
  }

 private:
  F predicate_;
  C source_;
  bool done_ = false;
};
template <class F, class X>
auto takewhile(F predicate, X&& iterable) {
  return TakeWhile<F, cursor_t<X>>(std::move(predicate), cursor(std::forward<X>(iterable)));
}

template <class F, class C>
class DropWhile : public LazyView<DropWhile<F, C>, typename C::value_type> {
 public:
  using T = typename C::value_type;
  DropWhile(F f, C source) : predicate_(std::move(f)), source_(std::move(source)) {}
  bool step(T& out) {
    while (source_.step(out)) {
      if (started_ || !truthy(call_function(predicate_, std::as_const(out)))) {
        started_ = true;
        return true;
      }
    }
    return false;
  }

 private:
  F predicate_;
  C source_;
  bool started_ = false;
};
template <class F, class X>
auto dropwhile(F predicate, X&& iterable) {
  return DropWhile<F, cursor_t<X>>(std::move(predicate), cursor(std::forward<X>(iterable)));
}

template <class F, class C>
class FilterFalse : public LazyView<FilterFalse<F, C>, typename C::value_type> {
 public:
  using T = typename C::value_type;
  FilterFalse(F f, C source) : predicate_(std::move(f)), source_(std::move(source)) {}
  bool step(T& out) {
    while (source_.step(out)) {
      if constexpr (std::same_as<F, NoneType>) {
        if (!truthy(out)) return true;
      } else {
        if (!truthy(call_function(predicate_, std::as_const(out)))) return true;
      }
    }
    return false;
  }

 private:
  F predicate_;
  C source_;
};
template <class F, class X>
auto filterfalse(F predicate, X&& iterable) {
  return FilterFalse<F, cursor_t<X>>(std::move(predicate), cursor(std::forward<X>(iterable)));
}

template <class C, class S>
class Compress : public LazyView<Compress<C, S>, typename C::value_type> {
 public:
  using T = typename C::value_type;
  Compress(C data, S selectors) : data_(std::move(data)), selectors_(std::move(selectors)) {}
  bool step(T& out) {
    typename S::value_type selected{};
    while (data_.step(out) && selectors_.step(selected)) {
      if (truthy(selected)) return true;
    }
    return false;
  }

 private:
  C data_;
  S selectors_;
};
template <class X, class S>
auto compress(X&& data, S&& selectors) {
  return Compress<cursor_t<X>, cursor_t<S>>(cursor(std::forward<X>(data)), cursor(std::forward<S>(selectors)));
}

// ---- Grouping --------------------------------------------------------------
template <class C>
class Pairwise : public LazyView<Pairwise<C>, Tuple<typename C::value_type, typename C::value_type>> {
 public:
  using T = typename C::value_type;
  explicit Pairwise(C source) : source_(std::move(source)) {}
  bool step(Tuple<T, T>& out) {
    if (!started_) {
      started_ = true;
      if (!source_.step(previous_)) return false;
    }
    T item{};
    if (!source_.step(item)) return false;
    out = Tuple<T, T>(std::exchange(previous_, item), item);
    return true;
  }

 private:
  C source_;
  T previous_{};
  bool started_ = false;
};
template <class X>
auto pairwise(X&& iterable) {
  return Pairwise<cursor_t<X>>(cursor(std::forward<X>(iterable)));
}

template <class C>
class Batched : public LazyView<Batched<C>, VTuple<typename C::value_type>> {
 public:
  using T = typename C::value_type;
  Batched(C source, std::size_t n, bool strict) : source_(std::move(source)), n_(n), strict_(strict) {}
  bool step(VTuple<T>& out) {
    Buffer<T> batch;
    T item{};
    while (batch.size() < n_ && source_.step(item)) batch.push_back(std::move(item));
    if (batch.empty()) return false;
    if (strict_ && batch.size() < n_) throw_value_error("batched(): incomplete batch");
    out = VTuple<T>::adopt(std::move(batch));
    return true;
  }

 private:
  C source_;
  std::size_t n_;
  bool strict_;
};
template <class X>
auto batched(X&& iterable, const Int& n, bool strict = false) {
  if (n < Int(1)) throw_value_error("n must be at least one");
  return Batched<cursor_t<X>>(cursor(std::forward<X>(iterable)), static_cast<std::size_t>(clamp_i64(n)), strict);
}

// The iterators of one tee() walk a shared linked list of items.
template <class C>
class Tee : public LazyView<Tee<C>, typename C::value_type> {
 public:
  using T = typename C::value_type;
  struct Node {
    T item{};
    std::shared_ptr<Node> next;
    ~Node() {  // a long rest is freed in a loop, not by recursion
      std::shared_ptr<Node> rest = std::move(next);
      while (rest && rest.use_count() == 1) rest = std::exchange(rest->next, nullptr);
    }
  };
  Tee(std::shared_ptr<C> source, std::shared_ptr<Node> last) : source_(std::move(source)), last_(std::move(last)) {}
  bool step(T& out) {
    if (!last_->next) {
      auto node = std::make_shared<Node>();
      if (!source_->step(node->item)) return false;
      last_->next = std::move(node);
    }
    last_ = std::shared_ptr<Node>(last_->next);
    out = last_->item;
    return true;
  }

 private:
  std::shared_ptr<C> source_;
  std::shared_ptr<Node> last_;  // the item given out last
};
template <class X>
auto tee(X&& iterable, const Int& n = 2) {
  using C = cursor_t<X>;
  using T = typename C::value_type;
  const std::size_t count = detail::checked_size(n, "n must be >= 0");
  const auto source = std::make_shared<C>(cursor(std::forward<X>(iterable)));
  const auto start = std::make_shared<typename Tee<C>::Node>();
  return detail::tuple_of<Iter<T>>(count, [&](std::size_t) { return Iter<T>(Tee<C>(source, start)); });
}

// As in CPython the groups share the source with groupby itself: a group ends
// when groupby is advanced.
template <class C, class F>
struct GroupState {
  using T = typename C::value_type;
  static auto key_of(F& key, const T& item) {
    if constexpr (std::same_as<F, NoneType>) {
      return item;
    } else {
      return call_function(key, item);
    }
  }
  using K = value_t<decltype(key_of(std::declval<F&>(), std::declval<const T&>()))>;

  C source;
  F key;
  T item{};
  K item_key{};
  bool has_item = false;     // `item` has not been given out
  bool started = false;
  std::uint64_t group = 0;   // number of the current group

  bool advance() {
    if (!source.step(item)) return false;
    item_key = key_of(key, item);
    return has_item = started = true;
  }
};
template <class C, class F>
class Group : public LazyView<Group<C, F>, typename C::value_type> {
  using State = GroupState<C, F>;

 public:
  Group(std::shared_ptr<State> state, typename State::K key) : state_(std::move(state)), key_(std::move(key)), group_(state_->group) {}
  bool step(typename C::value_type& out) {
    State& s = *state_;
    if (s.group != group_) return false;
    if (!s.has_item && !s.advance()) return false;
    if (!item_eq(key_, s.item_key)) return false;
    out = s.item;
    s.has_item = false;
    return true;
  }

 private:
  std::shared_ptr<State> state_;
  typename State::K key_;
  std::uint64_t group_;
};
template <class C, class F>
class GroupBy : public LazyView<GroupBy<C, F>, Tuple<typename GroupState<C, F>::K, Iter<typename C::value_type>>> {
  using State = GroupState<C, F>;
  using T = typename C::value_type;
  using K = typename State::K;

 public:
  GroupBy(C source, F key) : state_(new State{std::move(source), std::move(key)}) {}
  bool step(Tuple<K, Iter<T>>& out) {
    State& s = *state_;
    ++s.group;
    if (!s.started) {
      if (!s.advance()) return false;
    } else {
      while (item_eq(last_key_, s.item_key)) {  // skip the rest of the last group
        if (!s.advance()) return false;
      }
    }
    last_key_ = s.item_key;
    out = Tuple<K, Iter<T>>(last_key_, Iter<T>(Group<C, F>(state_, last_key_)));
    return true;
  }

 private:
  std::shared_ptr<State> state_;
  K last_key_{};
};
template <class X, class F = NoneType>
auto groupby(X&& iterable, F key = {}) {
  return GroupBy<cursor_t<X>, F>(cursor(std::forward<X>(iterable)), std::move(key));
}

// ---- starmap ---------------------------------------------------------------
namespace detail {
template <class F, class T, std::size_t... I>
constexpr bool takes(std::index_sequence<I...>) {
  return std::invocable<F&, std::enable_if_t<(I + 1 > 0), T>...>;
}
template <class F, class T, std::size_t N = 0>
constexpr std::size_t arity() {
  if constexpr (takes<F, T>(std::make_index_sequence<N>())) return N;
  else if constexpr (N < 8) return arity<F, T, N + 1>();
  else return static_cast<std::size_t>(-1);
}
template <class F, class E>
auto call_unpacked(F& function, const E& args) {
  if constexpr (std::same_as<F, Any>) {
    Args all;
    for (const Any& x : List<Any>::make(args)) all.pos.push_back(x);
    return function.call_args(all);
  } else if constexpr (requires { std::tuple_size<E>::value; }) {
    return [&]<std::size_t... I>(std::index_sequence<I...>) {
      return function(args.template at<I>()...);
    }(std::make_index_sequence<std::tuple_size<E>::value>());
  } else {
    using T = elem_t<E>;
    constexpr std::size_t n = arity<F, T>();
    static_assert(n <= 8, "starmap: the function does not accept these arguments");
    const auto items = List<T>::make(args);
    if (items.size() != n)
      throw_type_error("function takes " + std::to_string(n) + " positional arguments but " + std::to_string(items.size()) + " were given");
    return [&]<std::size_t... I>(std::index_sequence<I...>) {
      return function(items.data()[I]...);
    }(std::make_index_sequence<n>());
  }
}
template <class F, class E>
auto unpacked_value(F& function, const E& args) {
  if constexpr (std::is_void_v<decltype(call_unpacked(function, args))>) {
    call_unpacked(function, args);
    return Any();
  } else {
    return call_unpacked(function, args);
  }
}
}  // namespace detail
template <class F, class C>
class StarMap : public LazyView<StarMap<F, C>, value_t<decltype(detail::unpacked_value(std::declval<F&>(), std::declval<const typename C::value_type&>()))>> {
 public:
  using R = value_t<decltype(detail::unpacked_value(std::declval<F&>(), std::declval<const typename C::value_type&>()))>;
  StarMap(F f, C source) : function_(std::move(f)), source_(std::move(source)) {}
  bool step(R& out) {
    typename C::value_type args{};
    if (!source_.step(args)) return false;
    out = detail::unpacked_value(function_, std::as_const(args));
    return true;
  }

 private:
  F function_;
  C source_;
};
template <class F, class X>
auto starmap(F function, X&& iterable) {
  return StarMap<F, cursor_t<X>>(std::move(function), cursor(std::forward<X>(iterable)));
}

// ---- zip_longest -----------------------------------------------------------
template <class... Cs>
class ZipLongest : public LazyView<ZipLongest<Cs...>, Tuple<optional_t<typename Cs::value_type>...>> {
 public:
  using Row = Tuple<optional_t<typename Cs::value_type>...>;
  explicit ZipLongest(Cs... sources) : sources_(std::move(sources)...) {}
  bool step(Row& out) {
    return [&]<std::size_t... I>(std::index_sequence<I...>) {
      Row row;
      (pull<I>(row), ...);
      out = std::move(row);
      return (std::get<I>(sources_).has_value() || ...);
    }(std::index_sequence_for<Cs...>());
  }

 private:
  template <std::size_t I>
  void pull(Row& row) {
    auto& source = std::get<I>(sources_);
    if (source && !detail::step_as(*source, row.template at<I>())) source.reset();
  }
  std::tuple<std::optional<Cs>...> sources_;
};
template <class... Xs>
auto zip_longest(Xs&&... iterables) {
  return ZipLongest<cursor_t<Xs>...>(cursor(std::forward<Xs>(iterables))...);
}

template <class T>
class ZipLongestFill : public LazyView<ZipLongestFill<T>, VTuple<T>> {
 public:
  ZipLongestFill(T fill, std::vector<Iter<T>> sources) : fill_(std::move(fill)), sources_(std::move(sources)), left_(sources_.size()) {}
  bool step(VTuple<T>& out) {
    if (left_ == 0) return false;
    auto row = detail::tuple_of<T>(sources_.size(), [&](std::size_t i) {
      T item{};
      if (sources_[i].get()) {
        if (sources_[i].step(item)) return item;
        sources_[i] = {};
        --left_;
      }
      return fill_;
    });
    if (left_ == 0) return false;
    out = std::move(row);
    return true;
  }

 private:
  T fill_;
  std::vector<Iter<T>> sources_;  // null once exhausted
  std::size_t left_;
};
template <class T, class V, class... Xs>
auto zip_longest_fill(V&& fill, Xs&&... iterables) {
  return ZipLongestFill<T>(to_value<T>(std::forward<V>(fill)), {Iter<T>(std::forward<Xs>(iterables))...});
}
template <class T, class V, class X>
auto zip_longest_fill_star(V&& fill, const X& iterables) {
  std::vector<Iter<T>> sources;
  for (const auto& source : List<elem_t<X>>::make(iterables)) sources.emplace_back(source);
  return ZipLongestFill<T>(to_value<T>(std::forward<V>(fill)), std::move(sources));
}

// ---- Combinatorics ---------------------------------------------------------
// The sources are read at once, as in CPython.
template <class... Ts>
class Product : public LazyView<Product<Ts...>, Tuple<Ts...>> {
 public:
  explicit Product(List<Ts>... pools) : pools_(std::move(pools)...) {}
  bool step(Tuple<Ts...>& out) {
    return [&]<std::size_t... I>(std::index_sequence<I...>) {
      if (done_) return false;
      if (started_) {
        done_ = !advance<sizeof...(Ts)>();
      } else {
        started_ = true;
        done_ = ((std::get<I>(pools_).size() == 0) || ...);
      }
      if (done_) return false;
      out = Tuple<Ts...>(std::get<I>(pools_).data()[at_[I]]...);
      return true;
    }(std::index_sequence_for<Ts...>());
  }

 private:
  template <std::size_t N>  // counts up like an odometer, the last digit first
  bool advance() {
    if constexpr (N == 0) {
      return false;
    } else {
      if (++at_[N - 1] < std::get<N - 1>(pools_).size()) return true;
      at_[N - 1] = 0;
      return advance<N - 1>();
    }
  }
  std::tuple<List<Ts>...> pools_;
  std::array<std::size_t, sizeof...(Ts)> at_{};
  bool started_ = false, done_ = false;
};
template <class... Xs>
auto product(Xs&&... iterables) {
  return Product<elem_t<Xs>...>(List<elem_t<Xs>>::make(std::forward<Xs>(iterables))...);
}

template <class T>
class ProductN : public LazyView<ProductN<T>, VTuple<T>> {
 public:
  ProductN(std::vector<List<T>> pools, std::size_t repeat) {
    pools_.reserve(pools.size() * repeat);
    for (; repeat > 0; --repeat) pools_.insert(pools_.end(), pools.begin(), pools.end());
    at_.resize(pools_.size());
    done_ = std::any_of(pools_.begin(), pools_.end(), [](const List<T>& p) { return p.size() == 0; });
  }
  bool step(VTuple<T>& out) {
    if (done_) return false;
    out = detail::tuple_of<T>(pools_.size(), [&](std::size_t i) { return pools_[i].data()[at_[i]]; });
    std::size_t i = pools_.size();
    while (i > 0 && ++at_[i - 1] == pools_[i - 1].size()) at_[--i] = 0;
    done_ = i == 0;
    return true;
  }

 private:
  std::vector<List<T>> pools_;
  std::vector<std::size_t> at_;
  bool done_ = false;
};
template <class T, class... Xs>
auto product_repeat(const Int& repeat = 1, Xs&&... iterables) {
  const std::size_t n = detail::checked_size(repeat, "repeat argument cannot be negative");
  return ProductN<T>({List<T>::make(std::forward<Xs>(iterables))...}, n);
}
template <class T, class X>
auto product_repeat_star(const Int& repeat, const X& iterables) {
  const std::size_t n = detail::checked_size(repeat, "repeat argument cannot be negative");
  std::vector<List<T>> pools;
  for (const auto& source : List<elem_t<X>>::make(iterables)) pools.push_back(List<T>::make(source));
  return ProductN<T>(std::move(pools), n);
}

// Common part of the three below: positions in a pool that `Next` advances.
template <class Self, class T>
class Selection : public LazyView<Self, VTuple<T>> {
 public:
  Selection(List<T> pool, std::size_t r) : pool_(std::move(pool)), at_(r) {}
  bool step(VTuple<T>& out) {
    if (done_) return false;
    if (started_ && !static_cast<Self*>(this)->advance()) {
      done_ = true;
      return false;
    }
    started_ = true;
    out = detail::tuple_of<T>(at_.size(), [&](std::size_t i) { return pool_.data()[at_[i]]; });
    return true;
  }

 protected:
  List<T> pool_;
  std::vector<std::size_t> at_;
  bool started_ = false, done_ = false;
};

template <class T>
class Permutations : public Selection<Permutations<T>, T> {
  friend class Selection<Permutations<T>, T>;

 public:
  Permutations(List<T> pool, std::size_t r) : Selection<Permutations<T>, T>(std::move(pool), 0) {
    const std::size_t n = this->pool_.size();
    if ((this->done_ = r > n)) return;
    for (std::size_t i = 0; i < n; ++i) order_.push_back(i);
    for (std::size_t i = 0; i < r; ++i) cycles_.push_back(n - i);
    this->at_.assign(order_.begin(), order_.begin() + static_cast<std::ptrdiff_t>(r));
  }

 private:
  bool advance() {
    const auto place = [&](std::size_t i) { return order_.begin() + static_cast<std::ptrdiff_t>(i); };
    for (std::size_t i = cycles_.size(); i-- > 0;) {
      if (--cycles_[i] == 0) {
        std::rotate(place(i), place(i + 1), order_.end());
        cycles_[i] = order_.size() - i;
      } else {
        std::swap(order_[i], order_[order_.size() - cycles_[i]]);
        this->at_.assign(order_.begin(), place(cycles_.size()));
        return true;
      }
    }
    return false;
  }
  std::vector<std::size_t> order_, cycles_;
};
template <class X>
auto permutations(X&& iterable, const OptInt& r = None) {
  using T = elem_t<X>;
  auto pool = List<T>::make(std::forward<X>(iterable));
  const std::size_t n = r.is_none() ? pool.size() : detail::checked_size(*r, "r must be non-negative");
  return Permutations<T>(std::move(pool), n);
}

template <class T, bool Repeats>
class Combinations : public Selection<Combinations<T, Repeats>, T> {
  friend class Selection<Combinations<T, Repeats>, T>;

 public:
  Combinations(List<T> pool, std::size_t r) : Selection<Combinations<T, Repeats>, T>(std::move(pool), 0) {
    const std::size_t n = this->pool_.size();
    if ((this->done_ = Repeats ? r > 0 && n == 0 : r > n)) return;
    this->at_.resize(r);
    if (!Repeats) std::iota(this->at_.begin(), this->at_.end(), std::size_t{0});
  }

 private:
  bool advance() {
    const std::size_t n = this->pool_.size(), r = this->at_.size();
    std::size_t i = r;
    while (i > 0 && this->at_[i - 1] == (Repeats ? n - 1 : n - r + i - 1)) --i;
    if (i == 0) return false;
    std::size_t value = this->at_[i - 1] + 1;
    for (--i; i < r; ++i) {
      this->at_[i] = value;
      if (!Repeats) ++value;
    }
    return true;
  }
};
template <class X>
auto combinations(X&& iterable, const Int& r) {
  using T = elem_t<X>;
  const std::size_t n = detail::checked_size(r, "r must be non-negative");
  return Combinations<T, false>(List<T>::make(std::forward<X>(iterable)), n);
}
template <class X>
auto combinations_with_replacement(X&& iterable, const Int& r) {
  using T = elem_t<X>;
  const std::size_t n = detail::checked_size(r, "r must be non-negative");
  return Combinations<T, true>(List<T>::make(std::forward<X>(iterable)), n);
}

}  // namespace py::itertools
