// Tuples.
//
//   Tuple<A, B>   tuple[A, B]: a plain value, get<0>(t), auto [a, b] = t
//   VTuple<T>     tuple[T, ...]: a handle to an immutable array; null is None
//
// Inside an Any both are a VTuple<Any>.
#pragma once

#include "list.hpp"

namespace py {

namespace detail {
template <std::size_t I, class T>
struct TupleLeaf {
  T value{};
};
template <class Indices, class... Ts>
struct TupleStore;
template <std::size_t... I, class... Ts>
struct TupleStore<std::index_sequence<I...>, Ts...> : TupleLeaf<I, Ts>... {
  constexpr TupleStore() = default;
  template <class... Us>
  constexpr explicit TupleStore(std::in_place_t, Us&&... us) : TupleLeaf<I, Ts>{std::forward<Us>(us)}... {}
};
template <std::size_t I, class T>
constexpr T& leaf(TupleLeaf<I, T>& x) noexcept { return x.value; }
template <std::size_t I, class T>
constexpr const T& leaf(const TupleLeaf<I, T>& x) noexcept { return x.value; }

// The element type seen when iterating or indexing dynamically.
template <class... Ts>
struct common_elem {
  using type = Any;
};
template <class T>
struct common_elem<T> {
  using type = T;
};
template <class A, class B, class... Ts>
struct common_elem<A, B, Ts...> : common_elem<join_t<A, B>, Ts...> {};

// CPython's tuple hash (xxHash with 64-bit lanes).
class TupleHash {
 public:
  void add(std::int64_t lane) noexcept {
    acc_ += static_cast<std::uint64_t>(lane) * 14029467366897019727ULL;
    acc_ = std::rotl(acc_, 31) * 11400714785074694791ULL;
  }
  std::int64_t finish(std::size_t n) noexcept {
    acc_ += n ^ (kPrime5 ^ 3527539ULL);
    return acc_ == ~std::uint64_t{0} ? 1546275796 : static_cast<std::int64_t>(acc_);
  }

 private:
  static constexpr std::uint64_t kPrime5 = 2870177450012600261ULL;
  std::uint64_t acc_ = kPrime5;
};
}  // namespace detail

template <class... Ts>
class Tuple {
 public:
  static constexpr std::size_t N = sizeof...(Ts);
  using value_type = typename detail::common_elem<Ts...>::type;

  class iterator {
   public:
    using value_type = typename Tuple::value_type;
    explicit iterator(const Tuple& t) : items_(t.to_array()) {}
    const value_type& operator*() const noexcept { return items_[i_]; }
    iterator& operator++() noexcept {
      ++i_;
      return *this;
    }
    friend bool operator!=(const iterator& it, IterEnd) noexcept { return it.i_ < N; }

   private:
    std::array<value_type, N> items_;
    std::size_t i_ = 0;
  };

  constexpr Tuple() = default;
  template <class... Us>
    requires(sizeof...(Us) == N && N > 0 && (std::convertible_to<Us&&, Ts> && ...) &&
             !(N == 1 && (std::same_as<std::remove_cvref_t<Us>, Tuple> && ...)))
  constexpr Tuple(Us&&... us) : items_(std::in_place, static_cast<Ts>(std::forward<Us>(us))...) {}

  template <std::size_t I>
  constexpr auto& at() noexcept { return detail::leaf<I>(items_); }
  template <std::size_t I>
  constexpr const auto& at() const noexcept { return detail::leaf<I>(items_); }

  iterator begin() const { return iterator(*this); }
  IterEnd end() const noexcept { return {}; }
  static constexpr std::size_t size() noexcept { return N; }

  // t[i] with an index that is not a constant.
  value_type operator[](const Int& i) const {
    const std::int64_t k = wrap_index(index_i64(i), static_cast<std::int64_t>(N));
    if (k < 0) [[unlikely]] throw_index_error("tuple index out of range");
    return to_array()[static_cast<std::size_t>(k)];
  }
  VTuple<value_type> slice(const OptInt& a = None, const OptInt& b = None, const OptInt& c = None) const {
    return VTuple<value_type>::make(*this).slice(a, b, c);
  }
  template <class U>
  Int count(const U& value) const {
    std::int64_t n = 0;
    each([&](const auto& x) { n += item_eq(x, value); });
    return n;
  }
  template <class U>
  Int index(const U& value, const OptInt& start = None, const OptInt& stop = None) const {
    return VTuple<value_type>::make(*this).index(value, start, stop);
  }
  template <class U>
  bool contains(const U& value) const {
    return !all_items([&](const auto& x) { return !item_eq(x, value); });
  }

  // Calls f(item) in order; all_items stops at the first false.
  template <class F>
  void each(F&& f) const {
    [&]<std::size_t... I>(std::index_sequence<I...>) { (f(at<I>()), ...); }(std::index_sequence_for<Ts...>());
  }
  template <class F>
  bool all_items(F&& f) const {
    return [&]<std::size_t... I>(std::index_sequence<I...>) { return (f(at<I>()) && ...); }(std::index_sequence_for<Ts...>());
  }
  std::array<value_type, N> to_array() const {
    return [&]<std::size_t... I>(std::index_sequence<I...>) {
      return std::array<value_type, N>{to_value<value_type>(at<I>())...};
    }(std::index_sequence_for<Ts...>());
  }

  template <class... Us>
  friend Tuple<Ts..., Us...> operator+(const Tuple& a, const Tuple<Us...>& b) {
    return [&]<std::size_t... I, std::size_t... J>(std::index_sequence<I...>, std::index_sequence<J...>) {
      return Tuple<Ts..., Us...>(a.template at<I>()..., b.template at<J>()...);
    }(std::index_sequence_for<Ts...>(), std::index_sequence_for<Us...>());
  }
  friend VTuple<value_type> operator*(const Tuple& t, const Int& n) { return VTuple<value_type>::make(t) * n; }
  friend VTuple<value_type> operator*(const Int& n, const Tuple& t) { return VTuple<value_type>::make(t) * n; }

 private:
  [[no_unique_address]] detail::TupleStore<std::index_sequence_for<Ts...>, Ts...> items_;
};
template <class... Us>
Tuple(Us...) -> Tuple<value_t<Us>...>;

template <std::size_t I, class... Ts>
constexpr auto& get(Tuple<Ts...>& t) noexcept { return t.template at<I>(); }
template <std::size_t I, class... Ts>
constexpr const auto& get(const Tuple<Ts...>& t) noexcept { return t.template at<I>(); }
template <std::size_t I, class... Ts>
constexpr auto&& get(Tuple<Ts...>&& t) noexcept { return std::move(t.template at<I>()); }

}  // namespace py

template <class... Ts>
struct std::tuple_size<py::Tuple<Ts...>> : std::integral_constant<std::size_t, sizeof...(Ts)> {};
template <std::size_t I, class... Ts>
struct std::tuple_element<I, py::Tuple<Ts...>> : std::tuple_element<I, std::tuple<Ts...>> {};

namespace py {

// ---- VTuple ----------------------------------------------------------------
template <class T>
class VTupleObj final : public Object {
 public:
  Buffer<T> items;  // never changed once shared

  Str py_type_name() override { return "tuple"; }
  Str py_repr() override;
  bool py_bool() override { return !items.empty(); }
  Int py_len() override { return items.size(); }
  Int py_hash() override;
  bool py_eq(const Any& other) override;
  bool py_lt(const Any& other) override;
  bool py_le(const Any& other) override;
  bool py_gt(const Any& other) override;
  bool py_ge(const Any& other) override;
  bool py_contains(const Any& item) override;
  Any py_getitem(const Any& key) override;
  Iter<Any> py_iter() override;
  [[gnu::cold]] Any py_call_method(std::string_view name, const Args& args) override;
  [[gnu::cold]] bool py_binop(BinOp op, const Any& other, bool reflected, Any& result) override;
};

template <class T>
class VTuple {
 public:
  using value_type = T;
  using object_type = VTupleObj<T>;
  static constexpr const char* py_name = "tuple";

  class iterator {
   public:
    using value_type = T;
    explicit iterator(Ref<VTupleObj<T>> t) noexcept : t_(std::move(t)) {}
    const T& operator*() const noexcept { return t_.get()->items[i_]; }
    iterator& operator++() noexcept {
      ++i_;
      return *this;
    }
    friend bool operator!=(const iterator& it, IterEnd) noexcept { return it.i_ < it.t_.get()->items.size(); }

   private:
    Ref<VTupleObj<T>> t_;
    std::size_t i_ = 0;
  };

  VTuple() noexcept = default;
  VTuple(NoneType) noexcept {}
  explicit VTuple(VTupleObj<T>* p) noexcept : p_(p) {}
  VTuple(std::initializer_list<T> items) : p_(new VTupleObj<T>) {
    p_.get()->items.reserve(items.size());
    for (const T& x : items) p_.get()->items.push_back(x);
  }
  static VTuple make() { return VTuple(new VTupleObj<T>); }
  template <class X>
  static VTuple make(X&& iterable) {
    if constexpr (std::same_as<std::remove_cvref_t<X>, VTuple>) {
      return iterable;  // tuple(t) is t
    } else {
      return adopt(std::move(List<T>::make(std::forward<X>(iterable)).get()->items));
    }
  }
  template <class X>
  static VTuple from(X&& iterable) {
    return make(std::forward<X>(iterable));
  }
  static VTuple adopt(Buffer<T> items) {
    VTuple t = make();
    t.p_.get()->items = std::move(items);
    return t;
  }

  VTupleObj<T>* get() const noexcept { return p_.get(); }
  const Buffer<T>& items() const {
    if (!p_.get()) [[unlikely]] throw_none_item("is not iterable");
    return p_.get()->items;
  }
  std::size_t size() const {
    if (!p_.get()) [[unlikely]] throw_none_len();
    return p_.get()->items.size();
  }
  iterator begin() const {
    items();
    return iterator(p_);
  }
  IterEnd end() const noexcept { return {}; }

  const T& operator[](const Int& i) const {
    if (!p_.get()) [[unlikely]] throw_none_item("is not subscriptable");
    const Buffer<T>& xs = p_.get()->items;
    const std::int64_t k = wrap_index(index_i64(i), static_cast<std::int64_t>(xs.size()));
    if (k < 0) [[unlikely]] throw_index_error("tuple index out of range");
    return xs[static_cast<std::size_t>(k)];
  }
  VTuple slice(const OptInt& a = None, const OptInt& b = None, const OptInt& c = None) const {
    if (!p_.get()) [[unlikely]] throw_none_item("is not subscriptable");
    const Buffer<T>& xs = p_.get()->items;
    const SliceRange s = resolve_slice(a, b, c, static_cast<std::int64_t>(xs.size()));
    Buffer<T> out;
    out.reserve(static_cast<std::size_t>(s.count));
    for (std::int64_t i = s.start, n = s.count; n > 0; i += s.step, --n) out.push_back(xs[static_cast<std::size_t>(i)]);
    return adopt(std::move(out));
  }
  template <class U>
  Int count(const U& value) const {
    if (!p_.get()) [[unlikely]] throw_none_attr("count");
    std::int64_t n = 0;
    for (const T& x : p_.get()->items) n += item_eq(x, value);
    return n;
  }
  template <class U>
  Int index(const U& value, const OptInt& start = None, const OptInt& stop = None) const {
    if (!p_.get()) [[unlikely]] throw_none_attr("index");
    const Buffer<T>& xs = p_.get()->items;
    const auto [a, b] = index_bounds(start, stop, static_cast<std::int64_t>(xs.size()));
    for (std::int64_t i = a; i < b; ++i) {
      if (item_eq(xs[static_cast<std::size_t>(i)], value)) return i;
    }
    throw_value_error("tuple.index(x): x not in tuple");
  }
  template <class U>
  bool contains(const U& value) const {
    if (!p_.get()) [[unlikely]] throw_type_error("argument of type 'NoneType' is not iterable");
    for (const T& x : p_.get()->items) {
      if (item_eq(x, value)) return true;
    }
    return false;
  }

  template <class U>
  friend auto operator+(const VTuple& a, const VTuple<U>& b) {
    return VTuple<join_t<T, U>>::concat(a, b);
  }
  template <class... Us>
  friend auto operator+(const VTuple& a, const Tuple<Us...>& b) {
    return VTuple<join_t<T, typename Tuple<Us...>::value_type>>::concat(a, b);
  }
  template <class... Us>
  friend auto operator+(const Tuple<Us...>& a, const VTuple& b) {
    return VTuple<join_t<typename Tuple<Us...>::value_type, T>>::concat(a, b);
  }
  friend VTuple operator*(const VTuple& t, const Int& n) { return t.repeat(n); }
  friend VTuple operator*(const Int& n, const VTuple& t) { return t.repeat(n); }
  template <class A, class B>
  static VTuple concat(const A& a, const B& b) {
    List<T> out = List<T>::make(a);
    out.extend(b);
    return adopt(std::move(out.get()->items));
  }

 private:
  VTuple repeat(const Int& n) const {
    Buffer<T> out;
    const std::int64_t k = clamp_i64(n);
    if (k > 0) {
      for (const T& x : items()) out.push_back(x);
      out.append_repeated(0, out.size(), static_cast<std::size_t>(k - 1));
    }
    return adopt(std::move(out));
  }

  Ref<VTupleObj<T>> p_;
};

// ---- Generic functions -----------------------------------------------------
template <class... Ts>
constexpr bool is_none(const Tuple<Ts...>&) { return false; }
template <class... Ts>
bool truthy(const Tuple<Ts...>&) { return sizeof...(Ts) > 0; }
template <class... Ts>
Int len(const Tuple<Ts...>&) { return sizeof...(Ts); }
template <class... Ts>
Str type_name(const Tuple<Ts...>&) { return "tuple"; }
template <class T>
Int len(const VTuple<T>& t) { return t.size(); }
template <class T>
bool truthy(const VTuple<T>& t) { return t.get() && !t.get()->items.empty(); }
template <class U, class... Ts>
bool contains(const Tuple<Ts...>& t, const U& item) { return t.contains(item); }
template <class T, class U>
bool contains(const VTuple<T>& t, const U& item) { return t.contains(item); }

template <class... Ts>
std::int64_t hash_raw(const Tuple<Ts...>& t) {
  detail::TupleHash h;
  t.each([&](const auto& x) { h.add(hash_raw(x)); });
  return h.finish(sizeof...(Ts));
}
template <class T>
std::int64_t hash_raw(const VTuple<T>& t) {
  if (!t.get()) return hash_raw(None);
  detail::TupleHash h;
  for (const T& x : t.get()->items) h.add(hash_raw(x));
  return h.finish(t.get()->items.size());
}
template <class... Ts>
Int hash(const Tuple<Ts...>& t) { return hash_raw(t); }
template <class T>
Int hash(const VTuple<T>& t) { return hash_raw(t); }

template <class... Ts>
void append_repr(std::string& out, const Tuple<Ts...>& t) {
  out += '(';
  bool first = true;
  t.each([&](const auto& x) {
    if (!std::exchange(first, false)) out += ", ";
    append_repr(out, x);
  });
  out += sizeof...(Ts) == 1 ? ",)" : ")";
}
template <class T>
void append_repr(std::string& out, const VTuple<T>& t) {
  if (!t.get()) {
    out += "None";
    return;
  }
  const ReprGuard guard(t.get());
  if (guard.nested()) {
    out += "(...)";
    return;
  }
  out += '(';
  append_items(out, t.get()->items);
  out += t.get()->items.size() == 1 ? ",)" : ")";
}
template <class... Ts>
Str repr(const Tuple<Ts...>& t) {
  std::string out;
  append_repr(out, t);
  return out;
}
template <class... Ts>
Str str(const Tuple<Ts...>& t) { return repr(t); }
template <class... Ts>
void append_str(std::string& out, const Tuple<Ts...>& t) { append_repr(out, t); }

namespace detail {
// Compares item by item: `items` decides the first difference, `sizes` the rest.
template <std::size_t I, class A, class B, class Items, class Sizes>
bool compare_tuples(const A& a, const B& b, Items items, Sizes sizes) {
  if constexpr (I < A::N && I < B::N) {
    if (!item_eq(a.template at<I>(), b.template at<I>())) return items(a.template at<I>(), b.template at<I>());
    return compare_tuples<I + 1>(a, b, items, sizes);
  } else {
    return sizes(A::N, B::N);
  }
}
}  // namespace detail

template <class... As, class... Bs>
bool eq(const Tuple<As...>& a, const Tuple<Bs...>& b) {
  if constexpr (sizeof...(As) != sizeof...(Bs)) {
    return false;
  } else {
    return [&]<std::size_t... I>(std::index_sequence<I...>) {
      return (item_eq(a.template at<I>(), b.template at<I>()) && ...);
    }(std::index_sequence_for<As...>());
  }
}
template <class A, class B>
bool eq(const VTuple<A>& a, const VTuple<B>& b) {
  if (!a.get() || !b.get()) return !a.get() && !b.get();
  return static_cast<const Object*>(a.get()) == b.get() || equal_items(a.get()->items, b.get()->items);
}
template <class... As, class B>
bool eq(const Tuple<As...>& a, const VTuple<B>& b) {
  if (!b.get() || b.get()->items.size() != sizeof...(As)) return false;
  std::size_t i = 0;
  return a.all_items([&](const auto& x) { return item_eq(x, b.get()->items[i++]); });
}
template <class A, class... Bs>
bool eq(const VTuple<A>& a, const Tuple<Bs...>& b) { return eq(b, a); }
#define PYRT_TUPLE_ORDER(name, op)                                                                       \
  template <class... As, class... Bs>                                                                    \
  bool name(const Tuple<As...>& a, const Tuple<Bs...>& b) {                                              \
    return detail::compare_tuples<0>(                                                                    \
        a, b, [](const auto& x, const auto& y) { return name(x, y); },                                   \
        [](std::size_t x, std::size_t y) { return x op y; });                                            \
  }                                                                                                      \
  template <class A, class B>                                                                            \
  bool name(const VTuple<A>& a, const VTuple<B>& b) {                                                    \
    if (!a.get() || !b.get()) [[unlikely]] return name(Any(a), Any(b)); /* TypeError */                  \
    return compare_items(                                                                                \
        a.get()->items, b.get()->items, [](const auto& x, const auto& y) { return name(x, y); },         \
        [](std::size_t x, std::size_t y) { return x op y; });                                            \
  }                                                                                                      \
  template <class... As, class B>                                                                        \
  bool name(const Tuple<As...>& a, const VTuple<B>& b) {                                                 \
    return name(VTuple<typename Tuple<As...>::value_type>::make(a), b);                                  \
  }                                                                                                      \
  template <class A, class... Bs>                                                                        \
  bool name(const VTuple<A>& a, const Tuple<Bs...>& b) {                                                 \
    return name(a, VTuple<typename Tuple<Bs...>::value_type>::make(b));                                  \
  }
PYRT_TUPLE_ORDER(lt, <)
PYRT_TUPLE_ORDER(le, <=)
PYRT_TUPLE_ORDER(gt, >)
PYRT_TUPLE_ORDER(ge, >=)
#undef PYRT_TUPLE_ORDER

// ---- Conversions -----------------------------------------------------------
template <class T, class U>
  requires(!std::same_as<T, U>)
struct CastTraits<VTuple<T>, VTuple<U>> {
  static VTuple<T> cast(const VTuple<U>& t) { return t.get() ? VTuple<T>::make(t) : VTuple<T>(); }
};
template <class T, class... Us>
struct CastTraits<VTuple<T>, Tuple<Us...>> {
  static VTuple<T> cast(const Tuple<Us...>& t) {
    Buffer<T> out;
    out.reserve(sizeof...(Us));
    t.each([&](const auto& x) { out.push_back(to_value<T>(x)); });
    return VTuple<T>::adopt(std::move(out));
  }
};
template <class... Ts, class... Us>
  requires(sizeof...(Ts) == sizeof...(Us) && !std::same_as<Tuple<Ts...>, Tuple<Us...>>)
struct CastTraits<Tuple<Ts...>, Tuple<Us...>> {
  static Tuple<Ts...> cast(const Tuple<Us...>& t) {
    return [&]<std::size_t... I>(std::index_sequence<I...>) {
      return Tuple<Ts...>(to_value<Ts>(t.template at<I>())...);
    }(std::index_sequence_for<Ts...>());
  }
};
template <class... Ts, class U>
struct CastTraits<Tuple<Ts...>, VTuple<U>> {
  static Tuple<Ts...> cast(const VTuple<U>& t) {
    if (t.size() != sizeof...(Ts)) {
      throw_type_error("expected a tuple of " + std::to_string(sizeof...(Ts)) + " items, got " + std::to_string(t.size()));
    }
    return [&]<std::size_t... I>(std::index_sequence<I...>) {
      return Tuple<Ts...>(to_value<Ts>(t.get()->items[I])...);
    }(std::index_sequence_for<Ts...>());
  }
};

template <class T>
struct AnyTraits<VTuple<T>> {
  static Any box(const VTuple<T>& t) {
    if constexpr (std::same_as<T, Any>) {
      return Any(static_cast<Object*>(t.get()));
    } else {
      return Any(static_cast<Object*>(cast<VTuple<Any>>(t).get()));
    }
  }
  static bool is(const Any& x) { return dynamic_cast<VTupleObj<Any>*>(x.object()) != nullptr; }
  static VTuple<T> unbox(const Any& x) {
    if (x.is_none()) return VTuple<T>();
    auto* p = dynamic_cast<VTupleObj<Any>*>(x.object());
    if (!p) throw_expected("tuple", x);
    return cast<VTuple<T>>(VTuple<Any>(p));
  }
};
template <class... Ts>
struct AnyTraits<Tuple<Ts...>> {
  static Any box(const Tuple<Ts...>& t) { return Any(static_cast<Object*>(cast<VTuple<Any>>(t).get())); }
  static bool is(const Any& x) {
    auto* p = dynamic_cast<VTupleObj<Any>*>(x.object());
    return p && p->items.size() == sizeof...(Ts);
  }
  static Tuple<Ts...> unbox(const Any& x) {
    auto* p = dynamic_cast<VTupleObj<Any>*>(x.object());
    if (!p) throw_expected("tuple", x);
    return cast<Tuple<Ts...>>(VTuple<Any>(p));
  }
};

}  // namespace py
