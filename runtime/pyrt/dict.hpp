// py::Dict<K, V>: Python's dict, ordered by insertion.  Null is None.
//
//   d[k]            V&; KeyError when missing (a defaultdict inserts)
//   d.ref(k)        V& for `d[k] += v`: also a Counter inserts here
//   d.set(k, v)     `d[k] = v`          d.del_(k)    `del d[k]`
//
// Layout, as in CPython: a dense array of entries in insertion order plus an
// open-addressing table of positions in it.  Lookups accept any key type whose
// hash and == agree with K's.
//
// defaultdict, Counter and OrderedDict subclass DictObj<K, V> and override
// missing(), missing_ref() and new_empty(); their handles derive from Dict<K, V>.
#pragma once

#include <typeinfo>

#include "tuple.hpp"

namespace py {

// hash(x) for hash tables: never -1, which marks unused entries.
template <class T>
std::int64_t key_hash(const T& key) {
#ifndef PYRT_BIGINT
  if constexpr (std::same_as<T, Int>) {
    const std::int64_t v = key.to_i64();
    if (static_cast<std::uint64_t>(v) < kHashModulus) return v;
    return hash_int64(v);
  }
#endif
  const std::int64_t h = hash_raw(key);
  return h == -1 ? -2 : h;
}

template <class K, class V>
class DictObj : public Object {
 public:
  struct Entry {
    std::int64_t hash;  // kDead once deleted
    K key;
    V value;
    bool live() const noexcept { return hash != kDead; }
  };
  static constexpr std::int64_t kDead = -1;

  DictObj() = default;
  ~DictObj() override {
    destroy_entries();
    std::free(slots_);
    std::free(retired_);
  }

  // ---- Hooks for subclasses ----
  virtual V& missing(const K& key) { throw_key_error(Any(key)); }         // d[key]
  virtual V& missing_ref(const K& key) { return missing(key); }           // d[key] += ...
  virtual Ref<DictObj> new_empty() const { return Ref<DictObj>(new DictObj); }  // copy(), |

  // ---- The hash table ----
  std::size_t size() const noexcept { return used_; }
  // Entries [first, last) in order; skip those that are not live().
  Entry* entries() const noexcept { return entries_; }
  std::size_t first() const noexcept { return first_; }
  std::size_t last() const noexcept { return count_; }

  template <class Q>
  Entry* find(const Q& key) const {
    return find_hashed(key, key_hash(key));
  }
  template <class Q>
  Entry* find_hashed(const Q& key, std::int64_t h) const {
    while (slots_) {
      const Entry* const entries = entries_;
      const std::uint32_t tag = tag_of(h);
      auto perturb = static_cast<std::uint64_t>(h);
      std::size_t i = perturb & mask_;
      while (true) {
        const Slot s = slots_[i];
        if (s.entry == kEmpty) return nullptr;
        if (s.tag == tag && s.entry >= 0) {
          Entry& e = entries_[s.entry];
          if (e.hash == h) {
            const bool same = same_key(e.key, key);
            if constexpr (!kPlainKey) {
              if (entries_ != entries) [[unlikely]] break;  // __eq__ changed the dict: start over
            }
            if (same) return &e;
          }
        }
        perturb >>= 5;
        i = (i * 5 + perturb + 1) & mask_;
      }
    }
    return nullptr;
  }
  // Adds a key known to be absent.  With keep_old, references into the table
  // stay readable: `dd[a] + dd[b]` may insert twice in one expression.
  Entry& add_new(K key, V value, std::int64_t h, bool keep_old = false) {
    if (free_ == 0) [[unlikely]] grow(keep_old);
    std::size_t i = static_cast<std::uint64_t>(h) & mask_;
    auto perturb = static_cast<std::uint64_t>(h);
    while (slots_[i].entry >= 0) {
      perturb >>= 5;
      i = (i * 5 + perturb + 1) & mask_;
    }
    if (slots_[i].entry == kEmpty) --free_;
    if (count_ == room_) [[unlikely]] {  // popitem() leaves deleted slots behind
      grow(keep_old);
      return add_new(std::move(key), std::move(value), h);
    }
    slots_[i] = {tag_of(h), static_cast<std::int32_t>(count_)};
    Entry* e = new (static_cast<void*>(entries_ + count_)) Entry{h, std::move(key), std::move(value)};
    ++count_;
    ++used_;
    return *e;
  }
  void set(K key, V value) {
    const std::int64_t h = key_hash(key);
    if (Entry* e = find_hashed(key, h)) {
      std::swap(e->value, value);
    } else {
      add_new(std::move(key), std::move(value), h);
    }
  }
  // Unlinks an entry and returns its value.
  V take(Entry* e) {
    const auto position = static_cast<std::int32_t>(e - entries_);
    auto perturb = static_cast<std::uint64_t>(e->hash);
    std::size_t i = perturb & mask_;
    while (slots_[i].entry != position) {
      perturb >>= 5;
      i = (i * 5 + perturb + 1) & mask_;
    }
    slots_[i].entry = kDummy;
    e->hash = kDead;
    --used_;
    if (static_cast<std::size_t>(position) + 1 == count_) --count_;
    while (first_ < count_ && !entries_[first_].live()) ++first_;
    first_ = std::min(first_, count_);
    [[maybe_unused]] const K key = std::move(e->key);  // destroyed last: __del__ may use the dict
    V value = std::move(e->value);
    std::destroy_at(&e->key);
    std::destroy_at(&e->value);
    return value;
  }
  Entry* last_entry() const noexcept {
    for (std::size_t i = count_; i > first_; --i) {
      if (entries_[i - 1].live()) return &entries_[i - 1];
    }
    return nullptr;
  }
  void clear() {
    DictObj old;
    std::swap(slots_, old.slots_);
    std::swap(entries_, old.entries_);
    std::swap(retired_, old.retired_);
    std::swap(first_, old.first_);
    std::swap(count_, old.count_);
    std::swap(used_, old.used_);
    mask_ = room_ = free_ = 0;
  }
  void reserve(std::size_t n) {
    if (n > used_ + std::min(free_, room_ - count_)) rebuild(n, false);
  }
  template <class F>
  void each_entry(F&& f) const {
    for (std::size_t i = first_; i < count_; ++i) {
      if (entries_[i].live()) f(entries_[i]);
    }
  }

  // ---- Object ----
  Str py_type_name() override { return "dict"; }
  Str py_repr() override;
  bool py_bool() override { return used_ != 0; }
  Int py_len() override { return used_; }
  Int py_hash() override {
    const std::string name = this->py_type_name().to_std();
    throw_unhashable((name == "dict" || name == "Counter" ? name : "collections." + name).c_str());
  }
  bool py_eq(const Any& other) override;
  bool py_contains(const Any& item) override { return find(item) != nullptr; }
  Any py_getitem(const Any& key) override;
  void py_setitem(const Any& key, const Any& value) override;
  [[gnu::cold]] void py_delitem(const Any& key) override;
  Iter<Any> py_iter() override;
  [[gnu::cold]] Any py_call_method(std::string_view name, const Args& args) override;
  [[gnu::cold]] bool py_binop(BinOp op, const Any& other, bool reflected, Any& result) override;
  [[gnu::cold]] bool py_ibinop(BinOp op, const Any& other, Any& result) override;

 private:
  struct Slot {
    std::uint32_t tag;   // part of the hash: rejects most entries without reading them
    std::int32_t entry;  // position, kEmpty or kDummy
  };
  static constexpr std::int32_t kEmpty = -1, kDummy = -2;
  static constexpr bool kPlainKey = Number<K> || std::same_as<K, Str>;

  static std::uint32_t tag_of(std::int64_t h) noexcept {
    const auto u = static_cast<std::uint64_t>(h);
    return static_cast<std::uint32_t>(u ^ (u >> 32));
  }
  template <class Q>
  static bool same_key(const K& a, const Q& b) {
    if constexpr (std::same_as<K, Str> && std::same_as<Q, Str>) {
      return str_equal(a, b);
    } else {
      return item_eq(a, b);
    }
  }
  PYRT_COLD void grow(bool keep_old) { rebuild(used_ * 2, keep_old); }
  // A new table with room for n entries, without the deleted ones.
  void rebuild(std::size_t n, bool keep_old) {
    const std::size_t capacity = std::bit_ceil(std::max<std::size_t>(8, n + n / 2 + 1));
    const std::size_t room = capacity * 2 / 3;
    if (capacity > (std::size_t{1} << 31)) throw_error<MemoryError>("");
    void* block = std::malloc(capacity * sizeof(Slot) + room * sizeof(Entry));
    if (!block) throw_error<MemoryError>("");
    auto* slots = static_cast<Slot*>(block);
    auto* entries = reinterpret_cast<Entry*>(slots + capacity);
    std::memset(block, 0xFF, capacity * sizeof(Slot));  // all kEmpty
    std::size_t count = 0;
    for (std::size_t from = first_; from < count_; ++from) {
      if (!entries_[from].live()) continue;
      std::memcpy(static_cast<void*>(entries + count), static_cast<const void*>(entries_ + from), sizeof(Entry));
      const std::int64_t h = entries[count].hash;
      auto perturb = static_cast<std::uint64_t>(h);
      std::size_t i = perturb & (capacity - 1);
      while (slots[i].entry >= 0) {
        perturb >>= 5;
        i = (i * 5 + perturb + 1) & (capacity - 1);
      }
      slots[i] = {tag_of(h), static_cast<std::int32_t>(count)};
      ++count;
    }
    std::free(retired_);
    retired_ = nullptr;
    if (keep_old) {
      retired_ = slots_;  // its entries were moved bytewise: nothing to destroy
    } else {
      std::free(slots_);
    }
    slots_ = slots;
    entries_ = entries;
    mask_ = capacity - 1;
    first_ = 0;
    count_ = used_ = count;
    room_ = room;
    free_ = room - count;
  }
  void destroy_entries() {
    each_entry([](Entry& e) {
      std::destroy_at(&e.key);
      std::destroy_at(&e.value);
    });
  }

  static_assert(alignof(Entry) <= alignof(std::max_align_t));
  Slot* slots_ = nullptr;      // start of the allocation, null while empty
  Entry* entries_ = nullptr;   // behind the slots
  void* retired_ = nullptr;    // the previous allocation, see add_new
  std::size_t mask_ = 0;
  std::size_t first_ = 0;      // no live entry before this one
  std::size_t count_ = 0;      // entries in use, live or deleted
  std::size_t used_ = 0;       // live entries
  std::size_t room_ = 0;       // size of the entries array
  std::size_t free_ = 0;       // empty slots that may still be filled
};

// ---- Iteration -------------------------------------------------------------
struct KeyOf {
  template <class E>
  const auto& operator()(const E& e) const noexcept { return e.key; }
};
struct ValueOf {
  template <class E>
  auto& operator()(E& e) const noexcept { return e.value; }
};
struct ItemOf {
  template <class E>
  auto operator()(const E& e) const { return Tuple<decltype(e.key), decltype(e.value)>(e.key, e.value); }
};

template <class K, class V, class Part>
class DictIterator {
 public:
  using Obj = DictObj<K, V>;
  using value_type = std::remove_cvref_t<decltype(Part()(std::declval<typename Obj::Entry&>()))>;

  explicit DictIterator(Ref<Obj> d) : d_(std::move(d)), i_(d_.get()->first()), size_(d_.get()->size()), left_(size_) { skip_dead(); }
  decltype(auto) operator*() const { return Part()(d_.get()->entries()[i_]); }
  DictIterator& operator++() {
    if (d_.get()->size() != size_) [[unlikely]] throw_changed_size("dictionary changed size during iteration");
    ++i_;
    --left_;
    skip_dead();
    if (left_ == 0 && i_ < d_.get()->last()) [[unlikely]] throw_changed_size("dictionary keys changed during iteration");
    return *this;
  }
  friend bool operator!=(const DictIterator& it, IterEnd) noexcept { return it.i_ < it.d_.get()->last(); }

 private:
  void skip_dead() noexcept {
    const Obj& d = *d_.get();
    while (i_ < d.last() && !d.entries()[i_].live()) ++i_;
  }

  Ref<Obj> d_;
  std::size_t i_, size_, left_;
};

// reversed(d), reversed(d.items())...
template <class K, class V, class Part>
class DictReverse : public LazyView<DictReverse<K, V, Part>, typename DictIterator<K, V, Part>::value_type> {
 public:
  using T = typename DictIterator<K, V, Part>::value_type;
  explicit DictReverse(Ref<DictObj<K, V>> d) : d_(std::move(d)), i_(d_->last()), size_(d_->size()) {}
  bool step(T& out) {
    if (!d_.get()) return false;
    if (d_->size() != size_) throw_changed_size("dictionary changed size during iteration");
    while (i_ > d_->first()) {
      auto& e = d_->entries()[--i_];
      if (e.live()) {
        out = Part()(e);
        return true;
      }
    }
    d_ = {};
    return false;
  }

 private:
  Ref<DictObj<K, V>> d_;
  std::size_t i_, size_;
};

template <class K, class V> class DictKeys;
template <class K, class V> class DictValues;
template <class K, class V> class DictItems;

template <class X>
concept DictLike = requires { typename std::remove_cvref_t<X>::dict_type; };

// ---- The handle ------------------------------------------------------------
template <class K, class V>
class Dict {
 public:
  using value_type = K;
  using key_type = K;
  using mapped_type = V;
  using dict_type = Dict;
  using object_type = DictObj<K, V>;
  using Entry = typename object_type::Entry;
  using iterator = DictIterator<K, V, KeyOf>;
  static constexpr const char* py_name = "dict";

  Dict() noexcept = default;
  Dict(NoneType) noexcept {}
  explicit Dict(DictObj<K, V>* p) noexcept : p_(p) {}
  Dict(std::initializer_list<std::pair<K, V>> items) : p_(new DictObj<K, V>) {
    p_.get()->reserve(items.size());
    for (const auto& [k, v] : items) p_.get()->set(k, v);
  }
  template <class K2, class V2>
    requires(!std::same_as<Dict<K2, V2>, Dict>)
  Dict(Dict<K2, V2>&& other) : Dict(convert_fresh<Dict>(other)) {}

  static Dict make() { return Dict(new DictObj<K, V>); }
  template <class X>
  static Dict make(const X& source) {
    Dict d = make();
    d.update(source);
    return d;
  }
  template <class X>
  static Dict from(const X& source) {
    return make(source);
  }
  template <class X>
  static Dict fromkeys(const X& keys, const V& value = V()) {
    Dict d = make();
    auto source = cursor(keys);
    typename decltype(source)::value_type k{};
    while (source.step(k)) d.p_.get()->set(to_value<K>(std::move(k)), value);
    return d;
  }

  DictObj<K, V>* get() const noexcept { return p_.get(); }
  std::size_t size() const {
    if (!p_.get()) [[unlikely]] throw_none_len();
    return p_.get()->size();
  }
  iterator begin() const { return iterator(iterated()); }
  IterEnd end() const noexcept { return {}; }

  // ---- Items ----
  template <class Q>
  V& operator[](const Q& key) const {
    if (!p_.get()) [[unlikely]] throw_none_item("is not subscriptable");
    const value_t<Q>& k = as_key(key);
    if (Entry* e = p_.get()->find(k)) [[likely]] return e->value;
    return p_.get()->missing(to_value<K>(k));
  }
  template <class Q>
  V& ref(const Q& key) const {
    if (!p_.get()) [[unlikely]] throw_none_item("is not subscriptable");
    const value_t<Q>& k = as_key(key);
    if (Entry* e = p_.get()->find(k)) [[likely]] return e->value;
    return p_.get()->missing_ref(to_value<K>(k));
  }
  void set(K key, V value) const {
    if (!p_.get()) [[unlikely]] throw_none_item("does not support item assignment");
    p_.get()->set(std::move(key), std::move(value));
  }
  template <class Q>
  void del_(const Q& key) const {
    if (!p_.get()) [[unlikely]] throw_none_item("does not support item deletion");
    const value_t<Q>& k = as_key(key);
    Entry* e = p_.get()->find(k);
    if (!e) [[unlikely]] throw_key_error(Any(k));
    p_.get()->take(e);
  }
  template <class Q>
  bool contains(const Q& key) const {
    if (!p_.get()) [[unlikely]] throw_type_error("argument of type 'NoneType' is not iterable");
    return p_.get()->find(as_key(key)) != nullptr;
  }

  // ---- Methods ----
  template <class Q>
  optional_t<V> get(const Q& key) const {
    if (Entry* e = obj("get").find(as_key(key))) return to_value<optional_t<V>>(e->value);
    return None;
  }
  template <class Q, class D>
  join_t<V, D> get(const Q& key, D&& fallback) const {
    using R = join_t<V, D>;
    if (Entry* e = obj("get").find(as_key(key))) return to_value<R>(e->value);
    return to_value<R>(value_t<D>(std::forward<D>(fallback)));
  }
  template <class Q>
  V pop(const Q& key) const {
    const value_t<Q>& k = as_key(key);
    Entry* e = obj("pop").find(k);
    if (!e) [[unlikely]] throw_key_error(Any(k));
    return p_.get()->take(e);
  }
  template <class Q, class D>
  join_t<V, D> pop(const Q& key, D&& fallback) const {
    using R = join_t<V, D>;
    if (Entry* e = obj("pop").find(as_key(key))) return to_value<R>(p_.get()->take(e));
    return to_value<R>(value_t<D>(std::forward<D>(fallback)));
  }
  Tuple<K, V> popitem() const {
    Entry* e = obj("popitem").last_entry();
    if (!e) [[unlikely]] throw_key_error(Str("popitem(): dictionary is empty"));
    K key = e->key;
    V value = p_.get()->take(e);
    return Tuple<K, V>(std::move(key), std::move(value));
  }
  V setdefault(K key, V value = V()) const {
    DictObj<K, V>& d = obj("setdefault");
    const std::int64_t h = key_hash(key);
    if (Entry* e = d.find_hashed(key, h)) return e->value;
    return d.add_new(std::move(key), std::move(value), h, true).value;
  }
  void update() const { obj("update"); }
  template <class X>
  void update(const X& source) const {
    DictObj<K, V>& d = obj("update");
    if constexpr (std::same_as<X, Any>) {
      if (auto* other = dynamic_cast<DictObj<Any, Any>*>(source.object())) return merge(d, *other);
      if (auto* counts = dynamic_cast<DictObj<Any, Int>*>(source.object())) {  // a Counter
        return counts->each_entry([&](const auto& e) { d.set(to_value<K>(e.key), to_value<V>(Any(e.value))); });
      }
      if (source.object() && !source.object()->py_container().empty() && source.object()->py_container() != "list")
        return update(source.object()->py_contents());
      if (is_a(source, "Mapping")) {                                           // an object of the program
        auto keys = cursor(source);
        for (Any key; keys.step(key);) d.set(to_value<K>(Any(key)), to_value<V>(source.getitem(key)));
        return;
      }
      update_pairs(d, source);
    } else if constexpr (DictLike<X>) {
      if (!source.get()) throw_none_item("is not iterable");
      merge(d, *source.get());
    } else {
      update_pairs(d, source);
    }
  }
  // {**source}: unlike update(), this does not take pairs.
  void spread(const Any& source) const {
    if (!is_a(source, "Mapping"))
      throw_type_error("'" + type_name_std(source) + "' object is not a mapping");
    update(source);
  }
  DictKeys<K, V> keys() const { return DictKeys<K, V>(shared("keys")); }
  DictValues<K, V> values() const { return DictValues<K, V>(shared("values")); }
  DictItems<K, V> items() const { return DictItems<K, V>(shared("items")); }
  Dict copy() const {
    const DictObj<K, V>& d = obj("copy");
    Dict out(d.new_empty().get());
    out.p_.get()->reserve(d.size());
    merge(*out.p_.get(), d);
    return out;
  }
  void clear() const { obj("clear").clear(); }

  template <class K2, class V2>
  friend auto operator|(const Dict& a, const Dict<K2, V2>& b) {
    if (!a.get() || !b.get()) throw_type_error("unsupported operand type(s) for |: '" + type_name(a).to_std() + "' and '" + type_name(b).to_std() + "'");
    using R = Dict<join_t<K, K2>, join_t<V, V2>>;
    R out;
    if constexpr (std::same_as<R, Dict>) {
      out = a.copy();
    } else {
      out = R::make(a);
    }
    out.update(b);
    return out;
  }
  template <class X>
  Dict& operator|=(const X& source) {
    update(source);
    return *this;
  }

  Ref<DictObj<K, V>> iterated() const {
    if (!p_.get()) [[unlikely]] throw_none_item("is not iterable");
    return p_;
  }

 protected:
  DictObj<K, V>& obj(const char* method) const {
    if (!p_.get()) [[unlikely]] throw_none_attr(method);
    return *p_.get();
  }

 private:
  Dict shared(const char* method) const {
    obj(method);
    return *this;
  }
  // C++ literals become Int or Str; anything else is looked up as it is.
  template <class Q>
  static decltype(auto) as_key(const Q& key) {
    if constexpr (std::same_as<value_t<Q>, Q>) {
      return (key);
    } else {
      return value_t<Q>(key);
    }
  }
  template <class K2, class V2>
  static void merge(DictObj<K, V>& d, const DictObj<K2, V2>& other) {
    if (static_cast<const Object*>(&d) == &other) return;
    const std::size_t size = other.size();
    for (std::size_t i = other.first(); i < other.last(); ++i) {
      const auto& e = other.entries()[i];
      if (!e.live()) continue;
      K key = to_value<K>(e.key);
      V value = to_value<V>(e.value);
      if (auto* mine = d.find_hashed(key, e.hash)) {
        std::swap(mine->value, value);
      } else {
        d.add_new(std::move(key), std::move(value), e.hash);
      }
      if (other.size() != size) throw_changed_size("dict mutated during update");
    }
  }
  template <class X>
  static void update_pairs(DictObj<K, V>& d, const X& source) {
    auto items = cursor(source);
    using E = typename decltype(items)::value_type;
    E item{};
    for (std::int64_t n = 0; items.step(item); ++n) {
      if constexpr (requires { requires std::tuple_size<E>::value == 2; }) {
        d.set(to_value<K>(std::move(item.template at<0>())), to_value<V>(std::move(item.template at<1>())));
      } else if constexpr (Iterable<E>) {
        const auto pair = List<elem_t<E>>::make(item);
        if (pair.size() != 2) {
          throw_value_error("dictionary update sequence element #" + std::to_string(n) + " has length " +
                            std::to_string(pair.size()) + "; 2 is required");
        }
        d.set(to_value<K>(pair[0]), to_value<V>(pair[1]));
      } else {
        throw_type_error("cannot convert dictionary update sequence element #" + std::to_string(n) + " to a sequence");
      }
    }
  }

  Ref<DictObj<K, V>> p_;
};

// ---- Views -----------------------------------------------------------------
template <class K, class V, class Part>
class DictView {
 public:
  using py_value_tag = void;
  using iterator = DictIterator<K, V, Part>;
  using value_type = typename iterator::value_type;

  DictView() noexcept = default;
  explicit DictView(Dict<K, V> d) noexcept : dict(std::move(d)) {}
  iterator begin() const { return dict.get() ? iterator(dict.iterated()) : iterator(Dict<K, V>::make().iterated()); }
  IterEnd end() const noexcept { return {}; }
  std::size_t size() const { return dict.get() ? dict.size() : 0; }
  DictReverse<K, V, Part> reversed() const { return DictReverse<K, V, Part>(dict.iterated()); }

  Dict<K, V> dict;
};
template <class K, class V>
class DictKeys : public DictView<K, V, KeyOf> {
 public:
  using DictView<K, V, KeyOf>::DictView;
  static constexpr const char* py_name = "dict_keys";
  static constexpr bool is_set = true, is_keys = true;  // has & | - ^
  template <class U>
  bool contains(const U& key) const { return this->dict.contains(key); }
  template <class X>
  bool isdisjoint(const X& other) const;
};
template <class K, class V>
class DictValues : public DictView<K, V, ValueOf> {
 public:
  using DictView<K, V, ValueOf>::DictView;
  static constexpr const char* py_name = "dict_values";
  static constexpr bool is_set = false, is_keys = false;  // has & | - ^
  template <class U>
  bool contains(const U& value) const {
    for (auto it = this->begin(); it != IterEnd{}; ++it) {
      if (item_eq(*it, value)) return true;
    }
    return false;
  }
};
template <class K, class V>
class DictItems : public DictView<K, V, ItemOf> {
 public:
  using DictView<K, V, ItemOf>::DictView;
  static constexpr const char* py_name = "dict_items";
  static constexpr bool is_set = true, is_keys = false;  // has & | - ^
  template <class A, class B>
  bool contains(const Tuple<A, B>& item) const {
    const auto* e = this->dict.get()->find(item.template at<0>());
    return e && item_eq(e->value, item.template at<1>());
  }
  template <class U>
  bool contains(const U& item) const {
    if constexpr (std::same_as<U, Any>) {
      return item.template is<Tuple<Any, Any>>() && contains(cast<Tuple<Any, Any>>(item));
    } else {
      return false;
    }
  }
  template <class X>
  bool isdisjoint(const X& other) const;
};
template <class X>
concept IsDictView = requires(const X& x) { x.dict.get()->entries(); x.reversed(); };

// ---- Generic functions -----------------------------------------------------
template <class K, class V>
Int len(const Dict<K, V>& d) { return d.size(); }
template <class K, class V>
bool truthy(const Dict<K, V>& d) { return d.get() && d.get()->size() != 0; }
template <class K, class V, class Q>
bool contains(const Dict<K, V>& d, const Q& key) { return d.contains(key); }

template <class K, class V, class K2, class V2>
bool eq(const Dict<K, V>& a, const Dict<K2, V2>& b) {
  if (!a.get() || !b.get()) return !a.get() && !b.get();
  if (static_cast<const Object*>(a.get()) == b.get()) return true;
  if (a.get()->size() != b.get()->size()) return false;
  for (std::size_t i = a.get()->first(); i < a.get()->last(); ++i) {
    const auto& e = a.get()->entries()[i];
    if (!e.live()) continue;
    const auto* other = b.get()->find_hashed(e.key, e.hash);
    if (!other || !item_eq(e.value, other->value)) return false;
  }
  return true;
}
template <class K, class V>
void append_repr(std::string& out, const Dict<K, V>& d) {
  if (!d.get()) {
    out += "None";
    return;
  }
  const ReprGuard guard(d.get());
  if (guard.nested()) {
    out += "{...}";
    return;
  }
  out += '{';
  bool first = true;
  d.get()->each_entry([&](const auto& e) {
    if (!std::exchange(first, false)) out += ", ";
    append_repr(out, e.key);
    out += ": ";
    append_repr(out, e.value);
  });
  out += '}';
}

template <IsDictView X>
Int len(const X& view) { return view.size(); }
template <IsDictView X>
bool truthy(const X& view) { return view.size() != 0; }
template <IsDictView X>
constexpr bool is_none(const X&) { return false; }
template <IsDictView X>
Str type_name(const X&) { return X::py_name; }
template <IsDictView X, class T>
bool contains(const X& view, const T& item) { return view.contains(item); }
template <IsDictView X>
void append_repr(std::string& out, const X& view) {
  out += X::py_name;
  out += '(';
  append_repr(out, List<typename X::value_type>::make(view));
  out += ')';
}
template <IsDictView X>
Str repr(const X& view) {
  std::string out;
  append_repr(out, view);
  return out;
}
template <IsDictView X>
Str str(const X& view) { return repr(view); }
template <IsDictView X>
void append_str(std::string& out, const X& view) { append_repr(out, view); }

// A view inside an Any.
template <class View>
class DictViewObj final : public Object {
 public:
  explicit DictViewObj(View v) : view(std::move(v)) {}
  View view;

  Str py_type_name() override { return View::py_name; }
  Str py_repr() override { return repr(view); }
  bool py_bool() override { return view.size() != 0; }
  Int py_len() override { return view.size(); }
  bool py_eq(const Any& other) override;
  bool py_contains(const Any& item) override { return view.contains(item); }
  Iter<Any> py_iter() override { return Iter<Any>(view); }
  [[gnu::cold]] bool py_binop(BinOp op, const Any& other, bool reflected, Any& result) override;
};

// ---- Conversions -----------------------------------------------------------
template <class K, class V>
struct AnyTraits<Dict<K, V>> : ContainerTraits<Dict<K, V>, Dict<Any, Any>> {
  // A Counter is a dict as well, but one that holds ints: it cannot become a Dict<Any, Any>.
  static bool is(const Any& x) {
    return x.object() && (dynamic_cast<DictObj<K, V>*>(x.object()) || x.object()->py_is_dict() ||
                          (!x.object()->py_container().empty() && x.object()->py_container() != "list"));
  }
  static Any box(const Dict<K, V>& d) {
    // A defaultdict seen as a dict must keep its class: share it.
    if (d.get() && typeid(*d.get()) != typeid(DictObj<K, V>)) return Any(static_cast<Object*>(d.get()));
    return ContainerTraits<Dict<K, V>, Dict<Any, Any>>::box(d);
  }
};
template <class K, class V, class K2, class V2>
  requires(!std::same_as<Dict<K, V>, Dict<K2, V2>>)
struct CastTraits<Dict<K, V>, Dict<K2, V2>> {
  static Dict<K, V> cast(const Dict<K2, V2>& d) { return convert_fresh<Dict<K, V>>(d); }
};
template <class V>
  requires IsDictView<V>
struct AnyTraits<V> {
  static Any box(const V& view) { return Any(static_cast<Object*>(Ref<DictViewObj<V>>(new DictViewObj<V>(view)).get())); }
  static bool is(const Any& x) { return dynamic_cast<DictViewObj<V>*>(x.object()) != nullptr; }
  static V unbox(const Any& x) {
    auto* p = dynamic_cast<DictViewObj<V>*>(x.object());
    if (!p) throw_expected(V::py_name, x);
    return p->view;
  }
};

}  // namespace py
