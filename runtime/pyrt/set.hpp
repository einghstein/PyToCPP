// py::Set<T> and py::FrozenSet<T>.  A null handle is None.
//
// SetTable is a transcription of CPython 3.13's Objects/setobject.c: the same
// probing, growth and merging, hence the same iteration and pop() order for
// every element type whose hash equals CPython's (int, float, bool, None and
// tuples of them; CPython randomises str).
#pragma once

#include "dict.hpp"

namespace py {

template <class T>
class SetTable {
 public:
  struct Entry {
    std::int64_t hash;  // or kUnused / kDummy, and then no key
    T key;
    bool live() const noexcept { return hash != kUnused && hash != kDummy; }
  };
  static constexpr std::int64_t kUnused = std::numeric_limits<std::int64_t>::min(), kDummy = -1;

  SetTable() noexcept = default;
  SetTable(SetTable&& o) noexcept { swap_body(o); }
  SetTable& operator=(SetTable&& o) noexcept {
    swap_body(o);
    return *this;
  }
  ~SetTable() { release(table_, mask_); }

  template <class Q>
  static std::int64_t hash_of(const Q& key) {
    const std::int64_t h = key_hash(key);
    return h == kUnused ? kUnused + 1 : h;
  }

  std::size_t size() const noexcept { return used_; }
  std::size_t capacity() const noexcept { return table_ ? mask_ + 1 : 0; }
  const Entry& operator[](std::size_t i) const noexcept { return table_[i]; }
  template <class F>
  void each(F&& f) const {
    for (std::size_t i = 0; i < capacity(); ++i) {
      if (table_[i].live()) f(table_[i].key, table_[i].hash);
    }
  }

  template <class Q>
  Entry* find(const Q& key, std::int64_t h) const {
    if (used_ == 0) return nullptr;
    Entry* e = probe(key, h);
    return e && e->live() ? e : nullptr;
  }
  template <class Q>
  bool contains(const Q& key) const {
    return find(key, hash_of(key)) != nullptr;
  }

  void add(T key, std::int64_t h) {  // set_add_entry
    if (!table_) allocate(kMinSize);
    Entry* dummy = nullptr;
    Entry* e = probe(key, h, &dummy);
    if (e->hash != kUnused) return;
    if (dummy) e = dummy;
    e->hash = h;
    new (static_cast<void*>(&e->key)) T(std::move(key));
    ++used_;
    if (dummy) return;
    ++fill_;
    if (fill_ * 5 >= mask_ * 3) resize(used_ > 50000 ? used_ * 2 : used_ * 4);
  }
  void add(T key) {
    const std::int64_t h = hash_of(key);
    add(std::move(key), h);
  }
  template <class Q>
  bool discard(const Q& key, std::int64_t h) {
    Entry* e = find(key, h);
    if (!e) return false;
    remove(e);
    return true;
  }
  T pop_any() {  // set_pop; the caller has checked that the set is not empty
    std::size_t i = finger_ & mask_;
    while (!table_[i].live()) i = i < mask_ ? i + 1 : 0;
    finger_ = i + 1;
    return remove(&table_[i]);
  }
  void clear() {
    SetTable old;
    swap_body(old);
  }

  template <class U>
  void merge(const SetTable<U>& other) {  // set_merge
    if (static_cast<const void*>(this) == &other || other.size() == 0) return;
    presize(other.size());
    if (!table_) allocate(kMinSize);
    if (fill_ == 0 && mask_ == other.mask() && other.fill() == other.size()) {
      copy_layout(other);
      return;
    }
    if (fill_ == 0) {
      fill_ = used_ = other.size();
      other.each([&](const U& key, std::int64_t h) { insert_clean(table_, mask_, to_value<T>(key), h); });
      return;
    }
    other.each([&](const U& key, std::int64_t h) { add(to_value<T>(key), h); });
  }
  // The big resize CPython does before adding n keys from a set or dict.
  void presize(std::size_t n) {
    if ((fill_ + n) * 5 >= mask_ * 3) resize((used_ + n) * 2);
  }
  void shrink_dummies() {  // the end of set_difference_update_internal
    if (fill_ - used_ > mask_ / 4) resize(used_ > 50000 ? used_ * 2 : used_ * 4);
  }
  // The same table, entry by entry, with another key type.
  template <class U>
  void clone(const SetTable<U>& other) {
    clear();
    if (other.capacity() == 0) return;
    allocate(other.capacity());
    copy_layout(other);
    finger_ = other.finger();
  }
  void swap_body(SetTable& o) noexcept {  // set_swap_bodies: not the finger
    std::swap(table_, o.table_);
    std::swap(mask_, o.mask_);
    std::swap(fill_, o.fill_);
    std::swap(used_, o.used_);
  }

  std::size_t mask() const noexcept { return mask_; }
  std::size_t fill() const noexcept { return fill_; }
  std::size_t finger() const noexcept { return finger_; }

 private:
  static constexpr std::size_t kMinSize = 8, kLinearProbes = 9;
  static constexpr bool kPlainKey = Number<T> || std::same_as<T, Str>;

  // The entry holding `key`, or the unused one that ends its probe sequence.
  // `dummy` receives the last deleted entry passed on the way.
  template <class Q>
  Entry* probe(const Q& key, std::int64_t h, Entry** dummy = nullptr) const {
    while (true) {
      Entry* const table = table_;
      auto perturb = static_cast<std::uint64_t>(h);
      std::size_t i = perturb & mask_;
      bool changed = false;
      if (dummy) *dummy = nullptr;
      while (!changed) {
        Entry* e = &table[i];
        std::size_t probes = i + kLinearProbes <= mask_ ? kLinearProbes : 0;
        while (true) {
          if (e->hash == kUnused) return e;
          if (e->hash == h) {
            const bool same = same_key(e->key, key);
            if constexpr (!kPlainKey) {
              if (table_ != table) [[unlikely]] {  // __eq__ changed the set
                changed = true;
                break;
              }
            }
            if (same) return e;
          } else if (dummy && e->hash == kDummy) {
            *dummy = e;
          }
          if (probes-- == 0) break;
          ++e;
        }
        perturb >>= 5;
        i = (i * 5 + 1 + perturb) & mask_;
      }
    }
  }
  template <class Q>
  static bool same_key(const T& a, const Q& b) {
    if constexpr (std::same_as<T, Str> && std::same_as<Q, Str>) {
      return str_equal(a, b);
    } else {
      return item_eq(a, b);
    }
  }
  static Entry* insert_clean(Entry* table, std::size_t mask, T key, std::int64_t h) {  // set_insert_clean
    auto perturb = static_cast<std::uint64_t>(h);
    std::size_t i = perturb & mask;
    while (true) {
      const std::size_t last = i + kLinearProbes <= mask ? i + kLinearProbes : i;
      for (std::size_t j = i; j <= last; ++j) {
        if (table[j].hash != kUnused) continue;
        table[j].hash = h;
        return new (static_cast<void*>(&table[j])) Entry{h, std::move(key)};
      }
      perturb >>= 5;
      i = (i * 5 + 1 + perturb) & mask;
    }
  }
  static Entry* new_table(std::size_t size) {
    auto* table = static_cast<Entry*>(std::malloc(size * sizeof(Entry)));
    if (!table) throw_error<MemoryError>("");
    for (std::size_t i = 0; i < size; ++i) table[i].hash = kUnused;
    return table;
  }
  void allocate(std::size_t size) {
    table_ = new_table(size);
    mask_ = size - 1;
  }
  static void release(Entry* table, std::size_t mask) {
    if (!table) return;
    for (std::size_t i = 0; i <= mask; ++i) {
      if (table[i].live()) std::destroy_at(&table[i].key);
    }
    std::free(static_cast<void*>(table));
  }
  void resize(std::size_t min_used) {  // set_table_resize
    std::size_t size = kMinSize;
    while (size <= min_used) size <<= 1;
    if (size == kMinSize && mask_ == kMinSize - 1 && fill_ == used_) return;
    Entry* table = new_table(size);
    for (std::size_t i = 0; i < capacity(); ++i) {
      Entry& e = table_[i];
      if (!e.live()) continue;
      insert_clean(table, size - 1, std::move(e.key), e.hash);
      std::destroy_at(&e.key);
    }
    std::free(static_cast<void*>(table_));
    table_ = table;
    mask_ = size - 1;
    fill_ = used_;
  }
  template <class U>
  void copy_layout(const SetTable<U>& other) {
    for (std::size_t i = 0; i < other.capacity(); ++i) {
      if (other[i].live()) new (static_cast<void*>(&table_[i].key)) T(to_value<T>(other[i].key));
      table_[i].hash = other[i].hash;
    }
    fill_ = other.fill();
    used_ = other.size();
  }
  T remove(Entry* e) {
    e->hash = kDummy;
    --used_;
    T key = std::move(e->key);
    std::destroy_at(&e->key);
    return key;
  }

  Entry* table_ = nullptr;  // allocated by the first insertion
  std::size_t mask_ = kMinSize - 1;
  std::size_t fill_ = 0;    // live and dummy entries
  std::size_t used_ = 0;    // live entries
  std::size_t finger_ = 0;  // where pop() goes on
};

// ---- Objects ---------------------------------------------------------------
template <class T, bool Frozen>
class SetObjBase final : public Object {
 public:
  SetTable<T> table;
  std::int64_t cached_hash = -1;  // frozenset only

  Str py_type_name() override { return Frozen ? "frozenset" : "set"; }
  Str py_repr() override;
  bool py_bool() override { return table.size() != 0; }
  Int py_len() override { return table.size(); }
  Int py_hash() override;
  bool py_eq(const Any& other) override;
  bool py_lt(const Any& other) override;
  bool py_le(const Any& other) override;
  bool py_gt(const Any& other) override;
  bool py_ge(const Any& other) override;
  bool py_contains(const Any& item) override { return table.contains(item); }
  Iter<Any> py_iter() override;
  [[gnu::cold]] Any py_call_method(std::string_view name, const Args& args) override;
  [[gnu::cold]] bool py_binop(BinOp op, const Any& other, bool reflected, Any& result) override;
  [[gnu::cold]] bool py_ibinop(BinOp op, const Any& other, Any& result) override;
};
template <class T>
using SetObj = SetObjBase<T, false>;
template <class T>
using FrozenSetObj = SetObjBase<T, true>;

template <class T, bool Frozen>
class SetIterator {
 public:
  using value_type = T;
  using Obj = SetObjBase<T, Frozen>;
  explicit SetIterator(Ref<Obj> set) : set_(std::move(set)), size_(table().size()) { skip(); }
  const T& operator*() const noexcept { return table()[i_].key; }
  SetIterator& operator++() {
    if (table().size() != size_) [[unlikely]] throw_changed_size("Set changed size during iteration");
    ++i_;
    skip();
    return *this;
  }
  friend bool operator!=(const SetIterator& it, IterEnd) noexcept { return it.i_ < it.table().capacity(); }

 private:
  const SetTable<T>& table() const noexcept { return set_.get()->table; }
  void skip() noexcept {
    const SetTable<T>& t = table();
    while (i_ < t.capacity() && !t[i_].live()) ++i_;
  }

  Ref<Obj> set_;
  std::size_t i_ = 0, size_;
};

// Set or FrozenSet, of any element type.
template <class X>
concept SetLike = requires(const X& x) { x.table().fill(); };

// ---- Algorithms, named as in setobject.c -----------------------------------
// `other` is any iterable; an Any holding a set takes the paths for sets.
namespace detail {
template <class F>
bool with_set(const Any& other, F&& f);  // calls f(set) when other holds one
}
template <class T, class X>
void set_update(SetTable<T>& so, const X& other) {
  if constexpr (std::same_as<X, Any>) {
    if (detail::with_set(other, [&](const auto& o) { set_update(so, o); })) return;
  }
  if constexpr (SetLike<X>) {
    so.merge(other.table());
  } else {
    if constexpr (DictLike<X>) so.presize(other.size());
    auto items = cursor(other);
    typename decltype(items)::value_type item{};
    while (items.step(item)) so.add(to_value<T>(std::move(item)));
  }
}
template <class T, class X>
SetTable<T> set_intersection(const SetTable<T>& so, const X& other) {
  SetTable<T> result;
  if constexpr (std::same_as<X, Any>) {
    if (detail::with_set(other, [&](const auto& o) { result = set_intersection(so, o); })) return result;
  }
  if constexpr (SetLike<X>) {
    const auto& theirs = other.table();
    if (static_cast<const void*>(&theirs) == &so) {
      result.merge(so);
    } else if (theirs.size() > so.size()) {
      so.each([&](const T& key, std::int64_t h) {
        if (theirs.find(key, h)) result.add(key, h);
      });
    } else {
      theirs.each([&](const auto& key, std::int64_t h) {
        if (so.find(key, h)) result.add(to_value<T>(key), h);
      });
    }
  } else {
    auto items = cursor(other);
    typename decltype(items)::value_type item{};
    while (items.step(item)) {
      const std::int64_t h = SetTable<T>::hash_of(item);
      if (so.find(item, h)) result.add(to_value<T>(item), h);
    }
  }
  return result;
}
template <class T, class X>
void set_difference_update(SetTable<T>& so, const X& other) {
  if constexpr (std::same_as<X, Any>) {
    if (detail::with_set(other, [&](const auto& o) { set_difference_update(so, o); })) return;
  }
  if constexpr (SetLike<X>) {
    const auto& theirs = other.table();
    if (static_cast<const void*>(&theirs) == &so) return so.clear();
    const auto drop = [&](const auto& key, std::int64_t h) { so.discard(key, h); };
    if (theirs.size() / 8 > so.size()) {
      set_intersection(so, other).each(drop);
    } else {
      theirs.each(drop);
    }
  } else {
    auto items = cursor(other);
    typename decltype(items)::value_type item{};
    while (items.step(item)) so.discard(item, SetTable<T>::hash_of(item));
  }
  so.shrink_dummies();
}
template <class T, class X>
SetTable<T> set_difference(const SetTable<T>& so, const X& other) {
  SetTable<T> result;
  if constexpr (std::same_as<X, Any>) {
    if (detail::with_set(other, [&](const auto& o) { result = set_difference(so, o); })) return result;
  }
  if constexpr (SetLike<X> || DictLike<X>) {
    if (so.size() / 4 <= other.size()) {
      so.each([&](const T& key, std::int64_t h) {
        bool found = false;
        if constexpr (SetLike<X>) {
          found = other.table().find(key, h);
        } else {
          found = other.contains(key);
        }
        if (!found) result.add(key, h);
      });
      return result;
    }
  }
  result.merge(so);
  set_difference_update(result, other);
  return result;
}
template <class T, class X>
void set_symmetric_difference_update(SetTable<T>& so, const X& other) {
  if constexpr (std::same_as<X, Any>) {
    if (detail::with_set(other, [&](const auto& o) { set_symmetric_difference_update(so, o); })) return;
  }
  if constexpr (SetLike<X>) {
    if (static_cast<const void*>(&other.table()) == &so) return so.clear();
    other.table().each([&](const auto& key, std::int64_t h) {
      if (!so.discard(key, h)) so.add(to_value<T>(key), h);
    });
  } else if constexpr (DictLike<X>) {
    for (const auto& key : other) {
      const std::int64_t h = SetTable<T>::hash_of(key);
      if (!so.discard(key, h)) so.add(to_value<T>(key), h);
    }
  } else {
    SetTable<elem_t<X>> theirs;
    set_update(theirs, other);
    theirs.each([&](const auto& key, std::int64_t h) {
      if (!so.discard(key, h)) so.add(to_value<T>(key), h);
    });
  }
}
template <class A, class B>
bool set_issubset(const SetTable<A>& a, const SetTable<B>& b) {
  if (a.size() > b.size()) return false;
  for (std::size_t i = 0; i < a.capacity(); ++i) {
    if (a[i].live() && !b.find(a[i].key, a[i].hash)) return false;
  }
  return true;
}

// ---- Handles ---------------------------------------------------------------
// What Set<T> and FrozenSet<T> (= Self) have in common.
template <class Self, class T, bool Frozen>
class SetHandle {
 public:
  using value_type = T;
  using object_type = SetObjBase<T, Frozen>;
  using iterator = SetIterator<T, Frozen>;

  SetHandle() noexcept = default;
  explicit SetHandle(object_type* p) noexcept : p_(p) {}

  static Self make() { return Self(new object_type); }
  template <class X>
  static Self make(const X& iterable) {
    if constexpr (Frozen && std::same_as<X, Self>) {
      return iterable;  // frozenset(f) is f
    } else {
      Self s = make();
      set_update(s.p_.get()->table, iterable);
      return s;
    }
  }
  template <class X>
  static Self from(const X& iterable) {
    return make(iterable);
  }
  static Self adopt(SetTable<T> table) {
    Self s = make();
    s.p_.get()->table = std::move(table);
    return s;
  }
  // The same set with another element type, in the same order.
  template <SetLike X>
  static Self converted(const X& other) {
    Self s = make();
    s.p_.get()->table.clone(other.table());
    return s;
  }

  object_type* get() const noexcept { return p_.get(); }
  const SetTable<T>& table() const {
    if (!p_.get()) [[unlikely]] throw_none_item("is not iterable");
    return p_.get()->table;
  }
  std::size_t size() const {
    if (!p_.get()) [[unlikely]] throw_none_len();
    return p_.get()->table.size();
  }
  iterator begin() const {
    table();
    return iterator(p_);
  }
  IterEnd end() const noexcept { return {}; }
  template <class U>
  bool contains(const U& item) const {
    if (!p_.get()) [[unlikely]] throw_type_error("argument of type 'NoneType' is not iterable");
    const value_t<U>& key = item;
    return p_.get()->table.contains(key);
  }

  Self copy() const {
    const SetTable<T>& mine = table("copy");
    if constexpr (Frozen) {
      return Self(p_.get());
    } else {
      return copy_of(mine);
    }
  }
  template <class... Xs>
  Self union_(const Xs&... others) const {
    Self out = copy_of(table("union"));
    (out.merge_other(*this, others), ...);
    return out;
  }
  template <class... Xs>
  Self intersection(const Xs&... others) const {
    if constexpr (sizeof...(Xs) == 0) {
      return copy_of(table("intersection"));
    } else {
      return adopt(intersect_all(table("intersection"), others...));
    }
  }
  template <class... Xs>
  Self difference(const Xs&... others) const {
    return adopt(subtract_all(table("difference"), others...));
  }
  template <class X>
  Self symmetric_difference(const X& other) const {
    table("symmetric_difference");
    Self out = make();
    set_update(out.p_.get()->table, other);
    set_symmetric_difference_update(out.p_.get()->table, *static_cast<const Self*>(this));
    return out;
  }
  // The same with one iterable of others: s.union(*others).
  template <class X>
  Self union_star(const X& others) const {
    Self out = copy_of(table("union"));
    for (auto items = cursor(others); auto x = next_item(items);) out.merge_other(*this, *x);
    return out;
  }
  template <class X>
  Self intersection_star(const X& others) const {
    const SetTable<T>* mine = &table("intersection");
    SetTable<T> result;
    bool any = false;
    for (auto items = cursor(others); auto x = next_item(items); any = true) {
      result = set_intersection(any ? result : *mine, *x);
    }
    return any ? adopt(std::move(result)) : copy_of(*mine);
  }
  template <class X>
  Self difference_star(const X& others) const {
    const SetTable<T>* mine = &table("difference");
    SetTable<T> result;
    bool any = false;
    for (auto items = cursor(others); auto x = next_item(items); any = true) {
      if (any) {
        set_difference_update(result, *x);
      } else {
        result = set_difference(*mine, *x);
      }
    }
    return any ? adopt(std::move(result)) : copy_of(*mine);
  }

  template <class X>
  bool issubset(const X& other) const {
    const SetTable<T>& mine = table("issubset");
    if constexpr (SetLike<X>) {
      return set_issubset(mine, other.table());
    } else {
      return set_intersection(mine, other).size() == mine.size();
    }
  }
  template <class X>
  bool issuperset(const X& other) const {
    const SetTable<T>& mine = table("issuperset");
    if constexpr (SetLike<X>) {
      return set_issubset(other.table(), mine);
    } else {
      auto items = cursor(other);
      typename decltype(items)::value_type item{};
      while (items.step(item)) {
        if (!mine.contains(item)) return false;
      }
      return true;
    }
  }
  template <class X>
  bool isdisjoint(const X& other) const {
    const SetTable<T>& mine = table("isdisjoint");
    auto items = cursor(other);
    typename decltype(items)::value_type item{};
    while (items.step(item)) {
      if (mine.contains(item)) return false;
    }
    return true;
  }

 protected:
  SetTable<T>& table(const char* method) const {
    if (!p_.get()) [[unlikely]] throw_none_attr(method);
    return p_.get()->table;
  }
  static Self copy_of(const SetTable<T>& mine) {
    Self s = make();
    s.p_.get()->table.merge(mine);
    return s;
  }
  template <class X>
  static const void* other_table(const X& x) {
    if constexpr (SetLike<X>) {
      return &x.table();
    } else {
      return nullptr;
    }
  }
  template <class X>
  void merge_other(const SetHandle& original, const X& other) const {
    if (other_table(other) != &original.table()) set_update(p_.get()->table, other);
  }
  template <class X, class... Xs>
  static SetTable<T> intersect_all(const SetTable<T>& mine, const X& other, const Xs&... others) {
    SetTable<T> result = set_intersection(mine, other);
    if constexpr (sizeof...(Xs) == 0) {
      return result;
    } else {
      return intersect_all(result, others...);
    }
  }
  static SetTable<T> subtract_all(const SetTable<T>& mine) {
    SetTable<T> result;
    result.merge(mine);
    return result;
  }
  template <class X, class... Xs>
  static SetTable<T> subtract_all(const SetTable<T>& mine, const X& other, const Xs&... others) {
    SetTable<T> result = set_difference(mine, other);
    (set_difference_update(result, others), ...);
    return result;
  }
  template <class C>
  static std::optional<typename C::value_type> next_item(C& items) {
    typename C::value_type x{};
    if (!items.step(x)) return std::nullopt;
    return x;
  }

  Ref<object_type> p_;
};

template <class T>
class Set : public SetHandle<Set<T>, T, false> {
  using Base = SetHandle<Set<T>, T, false>;

 public:
  static constexpr const char* py_name = "set";

  Set() noexcept = default;
  Set(NoneType) noexcept {}
  explicit Set(SetObj<T>* p) noexcept : Base(p) {}
  Set(std::initializer_list<T> items) : Base(new SetObj<T>) {
    for (const T& x : items) this->p_.get()->table.add(x);
  }
  template <class U>
    requires(!std::same_as<U, T>)
  Set(Set<U>&& other) : Set(convert_fresh<Set>(other)) {}

  // A display of three or more constants, `{1, 2, 3}`: CPython compiles it to a
  // frozenset merged into a new set, which can order differently from adding.
  static Set constants(std::initializer_list<T> items) {
    Set all(items);
    return Base::copy_of(all.table());
  }

  void add(T item) const { this->table("add").add(std::move(item)); }
  template <class U>
  void discard(const U& item) const {
    const value_t<U>& key = item;
    SetTable<T>& t = this->table("discard");
    t.discard(key, t.hash_of(key));
  }
  template <class U>
  void remove(const U& item) const {
    const value_t<U>& key = item;
    SetTable<T>& t = this->table("remove");
    if (!t.discard(key, t.hash_of(key))) throw_key_error(Any(key));
  }
  T pop() const {
    SetTable<T>& t = this->table("pop");
    if (t.size() == 0) [[unlikely]] throw_key_error(Str("pop from an empty set"));
    return t.pop_any();
  }
  void clear() const { this->table("clear").clear(); }
  template <class... Xs>
  void update(const Xs&... others) const {
    SetTable<T>& t = this->table("update");
    (set_update(t, others), ...);
  }
  template <class... Xs>
  void intersection_update(const Xs&... others) const {
    SetTable<T> result = std::move(this->intersection(others...).get()->table);
    this->table("intersection_update").swap_body(result);
  }
  template <class... Xs>
  void difference_update(const Xs&... others) const {
    SetTable<T>& t = this->table("difference_update");
    (set_difference_update(t, others), ...);
  }
  template <class X>
  void symmetric_difference_update(const X& other) const {
    set_symmetric_difference_update(this->table("symmetric_difference_update"), other);
  }
  template <class X>
  void update_star(const X& others) const {
    for (auto items = cursor(others); auto x = Base::next_item(items);) update(*x);
  }
  template <class X>
  void intersection_update_star(const X& others) const {
    SetTable<T> result = std::move(this->intersection_star(others).get()->table);
    this->table("intersection_update").swap_body(result);
  }
  template <class X>
  void difference_update_star(const X& others) const {
    for (auto items = cursor(others); auto x = Base::next_item(items);) difference_update(*x);
  }

  template <class X>
  Set& operator|=(const X& other) {
    update(other);
    return *this;
  }
  template <class X>
  Set& operator&=(const X& other) {
    intersection_update(other);
    return *this;
  }
  template <class X>
  Set& operator-=(const X& other) {
    difference_update(other);
    return *this;
  }
  template <class X>
  Set& operator^=(const X& other) {
    symmetric_difference_update(other);
    return *this;
  }
};

template <class T>
class FrozenSet : public SetHandle<FrozenSet<T>, T, true> {
  using Base = SetHandle<FrozenSet<T>, T, true>;

 public:
  static constexpr const char* py_name = "frozenset";
  FrozenSet() noexcept = default;
  FrozenSet(NoneType) noexcept {}
  explicit FrozenSet(FrozenSetObj<T>* p) noexcept : Base(p) {}
  FrozenSet(std::initializer_list<T> items) : Base(new FrozenSetObj<T>) {
    for (const T& x : items) this->p_.get()->table.add(x);
  }
};

// ---- Operators -------------------------------------------------------------
// Between sets; the left operand decides the class of the result.  `|` and `^`
// of different element types give their join.
template <class X, class E>
struct set_rebind;
template <class T, class E>
struct set_rebind<Set<T>, E> {
  using type = Set<E>;
};
template <class T, class E>
struct set_rebind<FrozenSet<T>, E> {
  using type = FrozenSet<E>;
};
template <class A, class B>
using set_union_t = typename set_rebind<A, join_t<typename A::value_type, typename B::value_type>>::type;

template <SetLike A, SetLike B>
auto operator|(const A& a, const B& b) {
  using R = set_union_t<A, B>;
  if constexpr (std::same_as<R, A>) {
    return a.union_(b);
  } else {
    return R::converted(a).union_(b);
  }
}
template <SetLike A, SetLike B>
auto operator^(const A& a, const B& b) {
  using R = set_union_t<A, B>;
  if constexpr (std::same_as<R, A>) {
    return a.symmetric_difference(b);
  } else {
    return R::converted(a).symmetric_difference(b);
  }
}
template <SetLike A, SetLike B>
A operator&(const A& a, const B& b) { return a.intersection(b); }
template <SetLike A, SetLike B>
A operator-(const A& a, const B& b) { return a.difference(b); }

// ---- Generic functions -----------------------------------------------------
template <SetLike X>
Int len(const X& s) { return s.size(); }
template <SetLike X>
bool truthy(const X& s) { return s.get() && s.get()->table.size() != 0; }
template <SetLike X, class U>
bool contains(const X& s, const U& item) { return s.contains(item); }

template <SetLike A, SetLike B>
bool eq(const A& a, const B& b) {
  if (!a.get() || !b.get()) return !a.get() && !b.get();
  return a.size() == b.size() && set_issubset(a.table(), b.table());
}
template <SetLike A, SetLike B>
bool le(const A& a, const B& b) { return set_issubset(a.table(), b.table()); }
template <SetLike A, SetLike B>
bool lt(const A& a, const B& b) { return a.size() < b.size() && le(a, b); }
template <SetLike A, SetLike B>
bool ge(const A& a, const B& b) { return le(b, a); }
template <SetLike A, SetLike B>
bool gt(const A& a, const B& b) { return lt(b, a); }

template <SetLike X>
std::int64_t hash_raw(const X& s) {
  if (!s.get()) return hash_raw(None);
  if constexpr (std::same_as<X, Set<typename X::value_type>>) {
    throw_unhashable("set");
  } else {
    std::int64_t& cached = s.get()->cached_hash;
    if (cached != -1) return cached;
    std::uint64_t h = 0;
    s.table().each([&](const auto&, std::int64_t key_hash) {
      const auto k = static_cast<std::uint64_t>(key_hash);
      h ^= ((k ^ 89869747ULL) ^ (k << 16)) * 3644798167ULL;
    });
    h ^= (s.size() + 1) * 1927868237ULL;
    h ^= (h >> 11) ^ (h >> 25);
    h = h * 69069U + 907133923ULL;
    if (h == ~std::uint64_t{0}) h = 590923713ULL;
    return cached = static_cast<std::int64_t>(h);
  }
}
template <SetLike X>
Int hash(const X& s) { return hash_raw(s); }

template <SetLike X>
void append_repr(std::string& out, const X& s) {
  constexpr bool frozen = std::same_as<X, FrozenSet<typename X::value_type>>;
  if (!s.get()) {
    out += "None";
    return;
  }
  const ReprGuard guard(s.get());
  if (guard.nested() || s.size() == 0) {
    out += X::py_name;
    out += guard.nested() ? "(...)" : "()";
    return;
  }
  out += frozen ? "frozenset({" : "{";
  bool first = true;
  s.table().each([&](const auto& key, std::int64_t) {
    if (!std::exchange(first, false)) out += ", ";
    append_repr(out, key);
  });
  out += frozen ? "})" : "}";
}

// ---- Set operations of dict views ------------------------------------------
template <class X>
concept SetView = IsDictView<X> && X::is_set;

template <SetView X>
Set<typename X::value_type> view_to_set(const X& view) {
  using S = Set<typename X::value_type>;
  if constexpr (X::is_keys) {
    return S::make(view.dict);  // CPython builds it from the dict itself
  } else {
    return S::make(view);
  }
}
template <SetView X, class Y>
  requires(SetLike<Y> || IsDictView<Y> || Iterable<Y>)
auto operator|(const X& view, const Y& other) {
  using R = Set<join_t<typename X::value_type, elem_t<Y>>>;
  R out = R(view_to_set(view));
  out.update(other);
  return out;
}
template <SetView X, class Y>
  requires(SetLike<Y> || IsDictView<Y> || Iterable<Y>)
auto operator^(const X& view, const Y& other) {
  using R = Set<join_t<typename X::value_type, elem_t<Y>>>;
  if constexpr (IsDictView<Y>) {
    if constexpr (!X::is_keys && Y::is_set && !Y::is_keys) {  // CPython starts with the other's pairs
      R out = R::make();
      const auto missing = [&](const auto& source, const auto& in) {
        auto items = cursor(source);
        typename decltype(items)::value_type item{};
        while (items.step(item)) {
          if (!in.contains(item)) out.add(to_value<typename R::value_type>(item));
        }
      };
      missing(other, view);
      missing(view, other);
      return out;
    }
  }
  R out = R(view_to_set(view));
  out.symmetric_difference_update(other);
  return out;
}
template <SetView X, class Y>
  requires(SetLike<Y> || IsDictView<Y> || Iterable<Y>)
auto operator-(const X& view, const Y& other) {
  auto out = view_to_set(view);
  out.difference_update(other);
  return out;
}
template <SetView X, class Y>
  requires(SetLike<Y> || IsDictView<Y> || Iterable<Y>)
auto operator&(const X& view, const Y& other) {
  using R = Set<typename X::value_type>;
  R out = R::make();
  const auto pick = [&](const auto& items, const auto& in) {
    auto source = cursor(items);
    typename decltype(source)::value_type item{};
    while (source.step(item)) {
      if (in.contains(item)) out.add(to_value<typename X::value_type>(item));
    }
  };
  if constexpr (SetLike<Y>) {
    if (view.size() <= other.size()) {
      pick(view, other);
      return out;
    }
  } else if constexpr (IsDictView<Y>) {
    if (other.size() > view.size()) {
      pick(view, other);
      return out;
    }
  }
  pick(other, view);
  return out;
}
template <SetLike Y, SetView X>
auto operator|(const Y& a, const X& view) {
  auto out = Set<join_t<typename Y::value_type, typename X::value_type>>::make(a);
  out.update(view);
  return out;
}
template <SetLike Y, SetView X>
auto operator^(const Y& a, const X& view) {
  auto out = Set<join_t<typename Y::value_type, typename X::value_type>>::make(a);
  out.symmetric_difference_update(view);
  return out;
}
template <SetLike Y, SetView X>
auto operator-(const Y& a, const X& view) {
  auto out = Set<typename Y::value_type>::make(a);
  out.difference_update(view);
  return out;
}
template <SetLike Y, SetView X>
auto operator&(const Y& a, const X& view) { return view & a; }

template <class K, class V>
template <class X>
bool DictKeys<K, V>::isdisjoint(const X& other) const {
  return view_to_set(*this).isdisjoint(other);
}
template <class K, class V>
template <class X>
bool DictItems<K, V>::isdisjoint(const X& other) const {
  return view_to_set(*this).isdisjoint(other);
}

// `d.keys() == {...}`, `a.keys() <= b.keys()`
template <class A, class B>
concept ViewPair = (SetView<A> && (SetView<B> || SetLike<B>)) || (SetLike<A> && SetView<B>);
template <class A, class B>
  requires ViewPair<A, B>
bool le(const A& a, const B& b) {
  if (a.size() > b.size()) return false;
  for (auto it = a.begin(); it != IterEnd{}; ++it) {
    if (!b.contains(*it)) return false;
  }
  return true;
}
template <class A, class B>
  requires ViewPair<A, B>
bool eq(const A& a, const B& b) { return a.size() == b.size() && le(a, b); }
template <class A, class B>
  requires ViewPair<A, B>
bool lt(const A& a, const B& b) { return a.size() < b.size() && le(a, b); }
template <class A, class B>
  requires ViewPair<A, B>
bool ge(const A& a, const B& b) { return le(b, a); }
template <class A, class B>
  requires ViewPair<A, B>
bool gt(const A& a, const B& b) { return lt(b, a); }

// ---- Conversions -----------------------------------------------------------
template <class T>
struct AnyTraits<Set<T>> : ContainerTraits<Set<T>, Set<Any>> {};
template <class T, class U>
  requires(!std::same_as<T, U>)
struct CastTraits<Set<T>, Set<U>> {
  static Set<T> cast(const Set<U>& x) { return convert_fresh<Set<T>>(x); }
};
template <class T, class U>
  requires(!std::same_as<T, U>)
struct CastTraits<FrozenSet<T>, FrozenSet<U>> {
  static FrozenSet<T> cast(const FrozenSet<U>& x) { return x.get() ? FrozenSet<T>::converted(x) : FrozenSet<T>(); }
};
template <class T>
struct AnyTraits<FrozenSet<T>> {
  static Any box(const FrozenSet<T>& s) {
    if constexpr (std::same_as<T, Any>) {
      return Any(static_cast<Object*>(s.get()));
    } else {
      return Any(static_cast<Object*>(cast<FrozenSet<Any>>(s).get()));
    }
  }
  static bool is(const Any& x) { return dynamic_cast<FrozenSetObj<Any>*>(x.object()) != nullptr; }
  static FrozenSet<T> unbox(const Any& x) {
    if (x.is_none()) return FrozenSet<T>();
    auto* p = dynamic_cast<FrozenSetObj<Any>*>(x.object());
    if (!p) throw_expected("frozenset", x);
    return cast<FrozenSet<T>>(FrozenSet<Any>(p));
  }
};

}  // namespace py
