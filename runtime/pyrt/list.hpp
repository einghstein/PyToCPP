// py::List<T>: Python's list.  A handle; a null one is None.
//
//   List<Int>{1, 2}   List<Int>::make()   List<Int>::make(iterable)
//   xs[i]             T& (negative indices, IndexError)
//   xs.set(i, v)      `xs[i] = v` with CPython's message for that case
//   xs.data() / xs.size()   raw access for runtime code
#pragma once

#include <algorithm>
#include <initializer_list>
#include <new>

#include "range.hpp"

namespace py {

// A growable array.  Unlike std::vector it stores real bools, and it relocates
// elements with realloc: every Python value type here is a number, a handle or
// a struct of those, which may be moved bytewise.
template <class T>
class Buffer {
 public:
  Buffer() noexcept = default;
  Buffer(Buffer&& o) noexcept
      : data_(std::exchange(o.data_, nullptr)), size_(std::exchange(o.size_, 0)), capacity_(std::exchange(o.capacity_, 0)) {}
  Buffer& operator=(Buffer&& o) noexcept {
    std::swap(data_, o.data_);
    std::swap(size_, o.size_);
    std::swap(capacity_, o.capacity_);
    return *this;
  }
  ~Buffer() {
    std::destroy_n(data_, size_);
    std::free(static_cast<void*>(data_));
  }

  T* data() const noexcept { return data_; }
  T* begin() const noexcept { return data_; }
  T* end() const noexcept { return data_ + size_; }
  std::size_t size() const noexcept { return size_; }
  bool empty() const noexcept { return size_ == 0; }
  T& operator[](std::size_t i) const noexcept { return data_[i]; }

  std::size_t capacity_hint() const noexcept { return capacity_; }
  void reserve(std::size_t n) {
    // Exact at first, geometric later: `xs += [x]` in a loop stays linear.
    if (n > capacity_) reallocate(std::max(n, capacity_ + capacity_ / 2));
  }
  void push_back(T v) {
    if (size_ == capacity_) [[unlikely]] reallocate(std::max<std::size_t>(4, capacity_ * 2));
    new (static_cast<void*>(data_ + size_)) T(std::move(v));
    ++size_;
  }
  T take(std::size_t i) {  // removes and returns element i
    T v = std::move(data_[i]);
    std::destroy_at(data_ + i);
    shift(i + 1, i);
    return v;
  }
  void insert(std::size_t i, T v) {
    if (size_ == capacity_) reallocate(std::max<std::size_t>(4, capacity_ * 2));
    shift(i, i + 1);
    new (static_cast<void*>(data_ + i)) T(std::move(v));
  }
  // Appends n copies of `count` elements at `from` (which may be our own).
  void append_repeated(std::size_t from, std::size_t count, std::size_t n) {
    reserve(size_ + count * n);
    for (; n > 0; --n) {
      std::uninitialized_copy_n(data_ + from, count, data_ + size_);
      size_ += count;
    }
  }
  // Replaces [i, i + removed) by the elements of `items`; returns the old ones.
  Buffer splice(std::size_t i, std::size_t removed, Buffer items) {
    Buffer old;
    old.reserve(removed);
    relocate(old.data_, data_ + i, removed);
    old.size_ = removed;
    const std::size_t added = items.size_, tail = size_ - i - removed;
    size_ = i;  // stays valid if reallocate throws
    if (i + added + tail > capacity_) {
      size_ = i + removed + tail;
      reallocate(std::max(i + added + tail, capacity_ * 2));
    }
    relocate(data_ + i + added, data_ + i + removed, tail);
    relocate(data_ + i, items.data_, added);
    items.size_ = 0;
    size_ = i + added + tail;
    return old;
  }

 private:
  static void relocate(T* to, const T* from, std::size_t n) noexcept {
    if (n > 0) std::memmove(static_cast<void*>(to), static_cast<const void*>(from), n * sizeof(T));
  }
  void shift(std::size_t from, std::size_t to) noexcept {
    relocate(data_ + to, data_ + from, (size_ - from));
    size_ += to - from;
  }
  PYRT_COLD void reallocate(std::size_t n) {
    void* p = n > PTRDIFF_MAX / sizeof(T) ? nullptr : std::realloc(static_cast<void*>(data_), n * sizeof(T));
    if (!p) throw_error<MemoryError>("");
    data_ = static_cast<T*>(p);
    capacity_ = n;
  }

  T* data_ = nullptr;
  std::size_t size_ = 0;
  std::size_t capacity_ = 0;
};

// ---- Sorting ---------------------------------------------------------------
// Can comparing this key neither raise nor run user code?
template <class T>
bool plain_key(const T& x) {
  if constexpr (Number<T>) {
    return true;
  } else if constexpr (std::same_as<T, Str>) {
    return x.get() != nullptr;
  } else if constexpr (requires { x.all_items([](const auto&) { return true; }); }) {
    return x.all_items([](const auto& e) { return plain_key(e); });  // Tuple
  } else {
    return false;
  }
}
// The stable order of `keys` as positions.  Items stay untouched, so nothing is
// lost when a comparison raises.
template <class K>
std::vector<std::uint32_t> sorted_order(const Buffer<K>& keys, bool reverse) {
  std::vector<std::uint32_t> order(keys.size());
  for (std::size_t i = 0; i < order.size(); ++i) order[i] = static_cast<std::uint32_t>(i);
  if (reverse) {
    std::stable_sort(order.begin(), order.end(), [&](auto a, auto b) { return lt(keys[b], keys[a]); });
  } else {
    std::stable_sort(order.begin(), order.end(), [&](auto a, auto b) { return lt(keys[a], keys[b]); });
  }
  return order;
}
template <class T>
Buffer<T> permuted(Buffer<T>& items, const std::vector<std::uint32_t>& order) {
  Buffer<T> out;
  out.reserve(items.size());
  for (const std::uint32_t i : order) out.push_back(std::move(items[i]));
  return out;
}
template <class T, class F>
void sort_buffer(Buffer<T>& items, F& key, bool reverse) {
  if constexpr (!std::same_as<F, NoneType>) {
    if (!is_no_function(key)) {
      using K = value_t<decltype(call_function(key, std::as_const(items[0])))>;
      Buffer<K> keys;
      keys.reserve(items.size());
      for (std::size_t i = 0; i < items.size(); ++i) keys.push_back(call_function(key, std::as_const(items[i])));
      items = permuted(items, sorted_order(keys, reverse));
      return;
    }
  }
  if constexpr (std::same_as<T, Int> || std::same_as<T, bool>) {  // equal ones are identical
    if (reverse) {
      std::sort(items.begin(), items.end(), [](const T& a, const T& b) { return b < a; });
    } else {
      std::sort(items.begin(), items.end());
    }
  } else if (std::all_of(items.begin(), items.end(), [](const T& x) { return plain_key(x); })) {
    if (reverse) {
      std::stable_sort(items.begin(), items.end(), [](const T& a, const T& b) { return lt(b, a); });
    } else {
      std::stable_sort(items.begin(), items.end(), [](const T& a, const T& b) { return lt(a, b); });
    }
  } else {
    items = permuted(items, sorted_order(items, reverse));
  }
}

// ---- The object ------------------------------------------------------------
template <class T>
class ListObj final : public Object {
 public:
  Buffer<T> items;

  Str py_type_name() override { return "list"; }
  bool py_is_array() override { return true; }
  Str py_repr() override;
  bool py_bool() override { return !items.empty(); }
  Int py_len() override { return items.size(); }
  Int py_hash() override { throw_unhashable("list"); }
  bool py_eq(const Any& other) override;
  bool py_lt(const Any& other) override;
  bool py_le(const Any& other) override;
  bool py_gt(const Any& other) override;
  bool py_ge(const Any& other) override;
  bool py_contains(const Any& item) override;
  Any py_getitem(const Any& key) override;
  void py_setitem(const Any& key, const Any& value) override;
  [[gnu::cold]] void py_delitem(const Any& key) override;
  Iter<Any> py_iter() override;
  [[gnu::cold]] Any py_call_method(std::string_view name, const Args& args) override;
  [[gnu::cold]] bool py_binop(BinOp op, const Any& other, bool reflected, Any& result) override;
  [[gnu::cold]] bool py_ibinop(BinOp op, const Any& other, Any& result) override;
};

// Pull iterators, also for reversed(xs).
template <class T, bool Reverse>
class ListCursor : public LazyView<ListCursor<T, Reverse>, T> {
 public:
  explicit ListCursor(Ref<ListObj<T>> list) : list_(std::move(list)), i_(Reverse ? list_.get()->items.size() : 0) {}
  bool step(T& out) {
    if (!list_.get()) return false;
    const Buffer<T>& xs = list_.get()->items;
    if constexpr (Reverse) {
      if (i_ > 0 && i_ <= xs.size()) {
        out = xs[--i_];
        return true;
      }
    } else if (i_ < xs.size()) [[likely]] {
      out = xs[i_++];
      return true;
    }
    list_ = {};  // stays exhausted
    return false;
  }

 private:
  Ref<ListObj<T>> list_;
  std::size_t i_;
};

template <class T>
class List {
 public:
  using value_type = T;
  using object_type = ListObj<T>;
  static constexpr const char* py_name = "list";

  class iterator {  // by position, so the list may change during the loop
   public:
    using value_type = T;
    explicit iterator(Ref<ListObj<T>> list) noexcept : list_(std::move(list)) {}
    T& operator*() const noexcept { return list_.get()->items[i_]; }
    iterator& operator++() noexcept {
      ++i_;
      return *this;
    }
    friend bool operator!=(const iterator& it, IterEnd) noexcept { return it.i_ < it.list_.get()->items.size(); }

   private:
    Ref<ListObj<T>> list_;
    std::size_t i_ = 0;
  };

  List() noexcept = default;
  List(NoneType) noexcept {}
  explicit List(ListObj<T>* p) noexcept : p_(p) {}
  List(std::initializer_list<T> items) : p_(new ListObj<T>) {
    p_.get()->items.reserve(items.size());
    for (const T& x : items) p_.get()->items.push_back(x);
  }
  // A fresh List<Str> may become a List<Any> (see convert_fresh).
  template <class U>
    requires(!std::same_as<U, T>)
  List(List<U>&& other) : List(convert_fresh<List>(other)) {}

  static List make() { return List(new ListObj<T>); }
  template <class X>
  static List make(X&& iterable) {
    List out = make();
    out.extend(std::forward<X>(iterable));
    return out;
  }
  template <class X>
  static List from(X&& iterable) {
    return make(std::forward<X>(iterable));
  }
  static List adopt(Buffer<T> items) {
    List out = make();
    out.p_.get()->items = std::move(items);
    return out;
  }

  ListObj<T>* get() const noexcept { return p_.get(); }
  std::size_t size() const { return sized().size(); }
  T* data() const { return sized().data(); }
  iterator begin() const {
    if (!p_.get()) [[unlikely]] throw_none_item("is not iterable");
    return iterator(p_);
  }
  IterEnd end() const noexcept { return {}; }
  ListCursor<T, false> py_cursor() const {
    begin();
    return ListCursor<T, false>(p_);
  }
  ListCursor<T, true> reversed() const {
    begin();
    return ListCursor<T, true>(p_);
  }

  // ---- Items and slices ----
  T& operator[](const Int& i) const {
    Buffer<T>& xs = subscripted("is not subscriptable");
    const std::int64_t k = wrap_index(index_i64(i), static_cast<std::int64_t>(xs.size()));
    if (k < 0) [[unlikely]] throw_index_error("list index out of range");
    return xs[static_cast<std::size_t>(k)];
  }
  void set(const Int& i, T v) const {
    Buffer<T>& xs = subscripted("does not support item assignment");
    const std::int64_t k = wrap_index(index_i64(i), static_cast<std::int64_t>(xs.size()));
    if (k < 0) [[unlikely]] throw_index_error("list assignment index out of range");
    xs[static_cast<std::size_t>(k)] = std::move(v);
  }
  void del_(const Int& i) const {
    Buffer<T>& xs = subscripted("does not support item deletion");
    const std::int64_t k = wrap_index(index_i64(i), static_cast<std::int64_t>(xs.size()));
    if (k < 0) [[unlikely]] throw_index_error("list assignment index out of range");
    xs.take(static_cast<std::size_t>(k));
  }
  List slice(const OptInt& a = None, const OptInt& b = None, const OptInt& c = None) const {
    Buffer<T>& xs = subscripted("is not subscriptable");
    const SliceRange s = resolve_slice(a, b, c, static_cast<std::int64_t>(xs.size()));
    List out = make();
    Buffer<T>& ys = out.p_.get()->items;
    ys.reserve(static_cast<std::size_t>(s.count));
    for (std::int64_t i = s.start, n = s.count; n > 0; i += s.step, --n) ys.push_back(xs[static_cast<std::size_t>(i)]);
    return out;
  }
  template <class X>
  void set_slice(const OptInt& a, const OptInt& b, const OptInt& c, const X& iterable) const {
    Buffer<T>& xs = subscripted("does not support item assignment");
    List values = make(iterable);  // first: it may be this list, or change it
    Buffer<T>& ys = values.p_.get()->items;
    const SliceRange s = resolve_slice(a, b, c, static_cast<std::int64_t>(xs.size()));
    if (s.step == 1) {
      const Buffer<T> old = xs.splice(static_cast<std::size_t>(s.start), static_cast<std::size_t>(s.count), std::move(ys));
      return;
    }
    if (ys.size() != static_cast<std::size_t>(s.count)) {
      throw_value_error("attempt to assign sequence of size " + std::to_string(ys.size()) +
                        " to extended slice of size " + std::to_string(s.count));
    }
    for (std::int64_t i = s.start, k = 0; k < s.count; i += s.step, ++k) {
      xs[static_cast<std::size_t>(i)] = std::move(ys[static_cast<std::size_t>(k)]);
    }
  }
  void del_slice(const OptInt& a, const OptInt& b = None, const OptInt& c = None) const {
    Buffer<T>& xs = subscripted("does not support item deletion");
    const SliceRange s = resolve_slice(a, b, c, static_cast<std::int64_t>(xs.size()));
    if (s.count == 0) return;
    if (s.step == 1) {
      const Buffer<T> old = xs.splice(static_cast<std::size_t>(s.start), static_cast<std::size_t>(s.count), {});
      return;
    }
    Buffer<T> kept;
    kept.reserve(xs.size());
    const std::int64_t first = s.step > 0 ? s.start : s.start + s.step * (s.count - 1);
    const std::int64_t step = std::abs(s.step), last = first + step * (s.count - 1);
    for (std::int64_t i = 0; i < static_cast<std::int64_t>(xs.size()); ++i) {
      if (i < first || i > last || (i - first) % step != 0) kept.push_back(std::move(xs[static_cast<std::size_t>(i)]));
    }
    xs = std::move(kept);
  }

  // ---- Methods ----
  void append(T v) const { obj("append").items.push_back(std::move(v)); }
  template <class X>
  void extend(X&& iterable) const {
    Buffer<T>& xs = obj("extend").items;
    if constexpr (requires { iterable.iterated().capacity_hint(); }) {  // a List
      const auto& ys = iterable.iterated();
      const std::size_t n = ys.size();
      xs.reserve(xs.size() + n);  // ys may be xs: index afresh below
      for (std::size_t i = 0; i < n; ++i) xs.push_back(to_value<T>(ys[i]));
    } else {
      if constexpr (Nullable<std::remove_cvref_t<X>>)
        if (is_none(iterable)) throw_none_item("is not iterable");
      if constexpr (requires { iterable.size(); }) xs.reserve(xs.size() + static_cast<std::size_t>(iterable.size()));
      auto source = cursor(std::forward<X>(iterable));
      typename decltype(source)::value_type item{};
      while (source.step(item)) xs.push_back(to_value<T>(std::move(item)));
    }
  }
  void insert(const Int& index, T v) const {
    Buffer<T>& xs = obj("insert").items;
    const auto n = static_cast<std::int64_t>(xs.size());
    std::int64_t i = index_i64(index);
    if (i < 0) i = std::max<std::int64_t>(i + n, 0);
    xs.insert(static_cast<std::size_t>(std::min(i, n)), std::move(v));
  }
  T pop() const {
    Buffer<T>& xs = obj("pop").items;
    if (xs.empty()) [[unlikely]] throw_index_error("pop from empty list");
    return xs.take(xs.size() - 1);
  }
  T pop(const Int& i) const {
    Buffer<T>& xs = obj("pop").items;
    if (xs.empty()) [[unlikely]] throw_index_error("pop from empty list");
    const std::int64_t k = wrap_index(index_i64(i), static_cast<std::int64_t>(xs.size()));
    if (k < 0) [[unlikely]] throw_index_error("pop index out of range");
    return xs.take(static_cast<std::size_t>(k));
  }
  template <class U>
  void remove(const U& value) const {
    Buffer<T>& xs = obj("remove").items;
    const std::int64_t i = find(xs, value, 0, static_cast<std::int64_t>(xs.size()));
    if (i < 0) throw_value_error("list.remove(x): x not in list");
    xs.take(static_cast<std::size_t>(i));
  }
  template <class U>
  Int index(const U& value, const OptInt& start = None, const OptInt& stop = None) const {
    Buffer<T>& xs = obj("index").items;
    const auto [a, b] = index_bounds(start, stop, static_cast<std::int64_t>(xs.size()));
    const std::int64_t i = find(xs, value, a, b);
    if (i < 0) throw_value_error(to_std_repr(value) + " is not in list");
    return i;
  }
  template <class U>
  Int count(const U& value) const {
    Buffer<T>& xs = obj("count").items;
    std::int64_t n = 0;
    for (std::size_t i = 0; i < xs.size(); ++i) n += item_eq(xs[i], value);
    return n;
  }
  template <class U>
  bool contains(const U& value) const {
    if (!p_.get()) [[unlikely]] throw_type_error("argument of type 'NoneType' is not iterable");
    Buffer<T>& xs = p_.get()->items;
    return find(xs, value, 0, static_cast<std::int64_t>(xs.size())) >= 0;
  }
  void reverse() const {
    Buffer<T>& xs = obj("reverse").items;
    std::reverse(xs.begin(), xs.end());
  }
  void clear() const { const Buffer<T> old = std::move(obj("clear").items); }
  List copy() const {
    obj("copy");
    return slice();
  }
  template <class F = NoneType>
  void sort(F key = {}, bool reverse = false) const {
    Buffer<T>& xs = obj("sort").items;
    if (xs.size() < 2) return;
    // The list is empty while its items are sorted, as in CPython.
    struct Restore {
      Buffer<T>& home;
      Buffer<T> items;
      ~Restore() { home = std::move(items); }
    };
    bool modified = false;
    {
      Restore r{xs, std::move(xs)};
      sort_buffer(r.items, key, reverse);
      modified = !xs.empty();
    }
    if (modified) throw_value_error("list modified during sort");
  }

  // ---- Operators ----
  template <class U>
  friend auto operator+(const List& a, const List<U>& b) {
    if constexpr (std::same_as<T, U>) {
      List out = a.concat_start(b.concat_size());
      out.extend(b);
      return out;
    } else {
      using R = List<join_t<T, U>>;
      R out = R::from(a);
      out.extend(b);
      return out;
    }
  }
  friend List operator*(const List& a, const Int& n) { return a.repeat(n); }
  friend List operator*(const Int& n, const List& a) { return a.repeat(n); }
  template <class X>
  List& operator+=(const X& iterable) {
    if (!p_.get()) throw_type_error("unsupported operand type(s) for +=: 'NoneType' and '" + type_name(iterable).to_std() + "'");
    extend(iterable);
    return *this;
  }
  List& operator*=(const Int& n) {
    Buffer<T>& xs = obj("__imul__").items;
    if (n <= Int(0)) {
      clear();
    } else {
      xs.append_repeated(0, xs.size(), static_cast<std::size_t>(checked_repeat(n) - 1));
    }
    return *this;
  }

  // For other List instantiations.
  const Buffer<T>& iterated() const {
    if (!p_.get()) [[unlikely]] throw_none_item("is not iterable");
    return p_.get()->items;
  }
  std::size_t concat_size() const {
    if (!p_.get()) throw_type_error("can only concatenate list (not \"NoneType\") to list");
    return p_.get()->items.size();
  }

 private:
  ListObj<T>& obj(const char* method) const {
    if (!p_.get()) [[unlikely]] throw_none_attr(method);
    return *p_.get();
  }
  Buffer<T>& subscripted(const char* problem) const {
    if (!p_.get()) [[unlikely]] throw_none_item(problem);
    return p_.get()->items;
  }
  Buffer<T>& sized() const {
    if (!p_.get()) [[unlikely]] throw_none_len();
    return p_.get()->items;
  }
  template <class U>
  static std::int64_t find(const Buffer<T>& xs, const U& value, std::int64_t from, std::int64_t to) {
    // Re-reads the size: a user's __eq__ may change the list.
    for (std::int64_t i = from; i < to && i < static_cast<std::int64_t>(xs.size()); ++i) {
      if (item_eq(xs[static_cast<std::size_t>(i)], value)) return i;
    }
    return -1;
  }
  List concat_start(std::size_t extra) const {
    if (!p_.get()) throw_type_error("unsupported operand type(s) for +: 'NoneType' and 'list'");
    List out = make();
    out.p_.get()->items.reserve(p_.get()->items.size() + extra);
    out.extend(*this);
    return out;
  }
  std::int64_t checked_repeat(const Int& n) const {
    const std::int64_t k = std::max<std::int64_t>(clamp_i64(n), 0);
    const auto size = static_cast<std::int64_t>(p_.get()->items.size());
    if (size > 0 && k > PTRDIFF_MAX / static_cast<std::int64_t>(sizeof(T)) / size) throw_error<MemoryError>("");
    return k;
  }
  List repeat(const Int& n) const {
    if (!p_.get()) throw_type_error("unsupported operand type(s) for *: 'NoneType' and 'int'");
    const auto k = static_cast<std::size_t>(checked_repeat(n));
    List out = make();
    const Buffer<T>& xs = p_.get()->items;
    Buffer<T>& ys = out.p_.get()->items;
    ys.reserve(xs.size() * k);
    if (xs.size() == 1) {
      for (std::size_t i = 0; i < k; ++i) ys.push_back(xs[0]);
    } else if (k > 0) {
      for (std::size_t i = 0; i < xs.size(); ++i) ys.push_back(xs[i]);
      ys.append_repeated(0, xs.size(), k - 1);
    }
    return out;
  }
  template <class U>
  static std::string to_std_repr(const U& x) {
    return repr(x).to_std();
  }

  Ref<ListObj<T>> p_;
};

// ---- Generic functions -----------------------------------------------------
template <class T>
Int len(const List<T>& xs) {
  return xs.size();
}
template <class T>
bool truthy(const List<T>& xs) {
  return xs.get() && !xs.get()->items.empty();
}
template <class T, class U>
bool contains(const List<T>& xs, const U& item) {
  return xs.contains(item);
}

// Elementwise comparison of two arrays, for list (Buffer) and VTuple (std::span).
template <class A, class B>
bool equal_items(const A& a, const B& b) {
  if (a.size() != b.size()) return false;
  for (std::size_t i = 0; i < a.size() && i < b.size(); ++i) {
    if (!item_eq(a[i], b[i])) return false;
  }
  return true;
}
// Applies `less` to the first differing pair, or `sizes` to the lengths.
template <class A, class B, class Items, class Sizes>
bool compare_items(const A& a, const B& b, Items items, Sizes sizes) {
  for (std::size_t i = 0; i < a.size() && i < b.size(); ++i) {
    if (!item_eq(a[i], b[i])) return items(a[i], b[i]);
  }
  return sizes(a.size(), b.size());
}
template <class Items>
void append_items(std::string& out, const Items& items) {
  for (std::size_t i = 0; i < items.size(); ++i) {
    if (i) out += ", ";
    append_repr(out, items[i]);
  }
}

template <class A, class B>
bool eq(const List<A>& a, const List<B>& b) {
  if (!a.get() || !b.get()) return !a.get() && !b.get();
  return static_cast<const Object*>(a.get()) == b.get() || equal_items(a.get()->items, b.get()->items);
}
#define PYRT_LIST_ORDER(name, op)                                                                          \
  template <class A, class B>                                                                              \
  bool name(const List<A>& a, const List<B>& b) {                                                          \
    if (!a.get() || !b.get()) [[unlikely]] return name(Any(a), Any(b)); /* TypeError */                    \
    return compare_items(                                                                                  \
        a.get()->items, b.get()->items, [](const auto& x, const auto& y) { return name(x, y); },           \
        [](std::size_t x, std::size_t y) { return x op y; });                                              \
  }
PYRT_LIST_ORDER(lt, <)
PYRT_LIST_ORDER(le, <=)
PYRT_LIST_ORDER(gt, >)
PYRT_LIST_ORDER(ge, >=)
#undef PYRT_LIST_ORDER

template <class T>
void append_repr(std::string& out, const List<T>& xs) {
  if (!xs.get()) {
    out += "None";
    return;
  }
  const ReprGuard guard(xs.get());
  if (guard.nested()) {
    out += "[...]";
    return;
  }
  out += '[';
  append_items(out, xs.get()->items);
  out += ']';
}

template <class T>
struct AnyTraits<List<T>> : ContainerTraits<List<T>, List<Any>> {
  static bool is(const Any& x) {
    return x.object() && (dynamic_cast<ListObj<T>*>(x.object()) || x.object()->py_container() == "list");
  }
};
template <class T, class U>
  requires(!std::same_as<T, U>)
struct CastTraits<List<T>, List<U>> {
  static List<T> cast(const List<U>& x) { return convert_fresh<List<T>>(x); }
};

}  // namespace py
