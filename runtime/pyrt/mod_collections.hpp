// Python's collections: deque, defaultdict, Counter, OrderedDict.
//
//   Deque<T>            ring buffer; O(1) at both ends and for d[i]
//   DefaultDict<K, V>   make([] { return List<V>::make(); }, source)
//   Counter<T>          a Dict<T, Int> whose missing keys count as 0
//   OrderedDict<K, V>   a Dict with move_to_end() and popitem(last)
//
// The dict subclasses are DictObj<K, V> with other hooks, and their handles are
// Dict<K, V> handles: they can be passed wherever a dict is expected.
#pragma once

#include <functional>

#include "pyrt.hpp"

namespace py {

// ---- deque -----------------------------------------------------------------
template <class T>
class DequeObj final : public Object {
 public:
  static constexpr std::size_t kUnbounded = static_cast<std::size_t>(-1);

  explicit DequeObj(std::size_t max_size = kUnbounded) : max_size(max_size) {}
  ~DequeObj() override {
    destroy_items();
    std::free(static_cast<void*>(ring_));
  }

  std::size_t max_size;
  std::uint64_t changes = 0;  // what iterators compare to notice a mutation

  std::size_t size() const noexcept { return size_; }
  T& at(std::size_t i) const noexcept { return ring_[(head_ + i) & mask_]; }

  void push_back(T v) {
    if (max_size == 0) return;
    if (size_ == max_size) pop_front();
    if (size_ == capacity()) [[unlikely]] grow();
    new (slot(size_)) T(std::move(v));
    ++size_;
    ++changes;
  }
  void push_front(T v) {
    if (max_size == 0) return;
    if (size_ == max_size) pop_back();
    if (size_ == capacity()) [[unlikely]] grow();
    head_ = (head_ - 1) & mask_;
    new (slot(0)) T(std::move(v));
    ++size_;
    ++changes;
  }
  T pop_back() {
    T* p = &at(size_ - 1);
    T v = std::move(*p);
    std::destroy_at(p);
    --size_;
    ++changes;
    return v;
  }
  T pop_front() {
    T* p = &at(0);
    T v = std::move(*p);
    std::destroy_at(p);
    head_ = (head_ + 1) & mask_;
    --size_;
    ++changes;
    return v;
  }
  // Moves the last n items to the front.  Values are moved bytewise, as in Buffer.
  void rotate_right(std::size_t n) {
    for (; n > 0; --n) {
      const T* last = &at(size_ - 1);
      head_ = (head_ - 1) & mask_;
      if (slot(0) != last) std::memcpy(slot(0), static_cast<const void*>(last), sizeof(T));
    }
    ++changes;
  }
  void rotate_left(std::size_t n) {
    for (; n > 0; --n) {
      const T* first = &at(0);
      head_ = (head_ + 1) & mask_;
      if (slot(size_ - 1) != first) std::memcpy(slot(size_ - 1), static_cast<const void*>(first), sizeof(T));
    }
    ++changes;
  }
  void clear() {
    DequeObj old;
    std::swap(ring_, old.ring_);
    std::swap(mask_, old.mask_);
    std::swap(head_, old.head_);
    std::swap(size_, old.size_);
    ++changes;
  }

  Str py_type_name() override { return "deque"; }
  Str py_repr() override;
  bool py_bool() override { return size_ != 0; }
  Int py_len() override { return size_; }
  Int py_hash() override { throw_unhashable("collections.deque"); }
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
  Any py_getattr(std::string_view name) override;
  [[gnu::cold]] Any py_call_method(std::string_view name, const Args& args) override;
  [[gnu::cold]] bool py_binop(BinOp op, const Any& other, bool reflected, Any& result) override;
  [[gnu::cold]] bool py_ibinop(BinOp op, const Any& other, Any& result) override;

 private:
  std::size_t capacity() const noexcept { return ring_ ? mask_ + 1 : 0; }
  void* slot(std::size_t i) const noexcept { return static_cast<void*>(ring_ + ((head_ + i) & mask_)); }
  PYRT_COLD void grow() {
    const std::size_t wanted = std::max<std::size_t>(8, capacity() * 2);
    void* p = std::malloc(wanted * sizeof(T));
    if (!p) throw_error<MemoryError>("");
    if (size_ > 0) {
      const std::size_t first = std::min(size_, capacity() - head_);
      std::memcpy(p, static_cast<const void*>(ring_ + head_), first * sizeof(T));
      std::memcpy(static_cast<char*>(p) + first * sizeof(T), static_cast<const void*>(ring_), (size_ - first) * sizeof(T));
    }
    std::free(static_cast<void*>(ring_));
    ring_ = static_cast<T*>(p);
    mask_ = wanted - 1;
    head_ = 0;
  }
  void destroy_items() {
    for (std::size_t i = 0; i < size_; ++i) std::destroy_at(&at(i));
  }

  T* ring_ = nullptr;
  std::size_t mask_ = 0;  // capacity - 1, a power of two minus one
  std::size_t head_ = 0;
  std::size_t size_ = 0;
};

template <class T>
class DequeReverse : public LazyView<DequeReverse<T>, T> {
 public:
  explicit DequeReverse(Ref<DequeObj<T>> d) : d_(std::move(d)), left_(d_->size()), changes_(d_->changes) {}
  bool step(T& out) {
    if (d_->changes != changes_) throw_changed_size("deque mutated during iteration");
    if (left_ == 0) return false;
    out = d_->at(--left_);
    return true;
  }

 private:
  Ref<DequeObj<T>> d_;
  std::size_t left_;
  std::uint64_t changes_;
};

template <class T>
class Deque {
 public:
  using value_type = T;
  using object_type = DequeObj<T>;
  using py_value_tag = void;
  static constexpr const char* py_name = "deque";

  class iterator {
   public:
    using value_type = T;
    explicit iterator(Ref<DequeObj<T>> d) : d_(std::move(d)), changes_(d_.get()->changes) {}
    T& operator*() const noexcept { return d_.get()->at(i_); }
    iterator& operator++() noexcept {
      ++i_;
      return *this;
    }
    friend bool operator!=(const iterator& it, IterEnd) {
      if (it.d_.get()->changes != it.changes_) [[unlikely]] throw_changed_size("deque mutated during iteration");
      return it.i_ < it.d_.get()->size();
    }

   private:
    Ref<DequeObj<T>> d_;
    std::size_t i_ = 0;
    std::uint64_t changes_;
  };

  Deque() noexcept = default;
  Deque(NoneType) noexcept {}
  explicit Deque(DequeObj<T>* p) noexcept : p_(p) {}

  static Deque make() { return Deque(new DequeObj<T>); }
  template <class X>
  static Deque make(X&& iterable, const OptInt& maxlen = None) {
    Deque d(new DequeObj<T>(checked_maxlen(maxlen)));
    d.extend(std::forward<X>(iterable));
    return d;
  }
  template <class X>
  static Deque from(X&& iterable) {
    return make(std::forward<X>(iterable));
  }
  // The same deque with another element type, for boxing.
  template <class U>
  static Deque converted(const Deque<U>& other) {
    Deque d(new DequeObj<T>(other.get()->max_size));
    d.extend(other);
    return d;
  }

  DequeObj<T>* get() const noexcept { return p_.get(); }
  std::size_t size() const {
    if (!p_.get()) [[unlikely]] throw_none_len();
    return p_.get()->size();
  }
  iterator begin() const {
    if (!p_.get()) [[unlikely]] throw_none_item("is not iterable");
    return iterator(p_);
  }
  IterEnd end() const noexcept { return {}; }
  DequeReverse<T> reversed() const {
    begin();
    return DequeReverse<T>(p_);
  }

  T& operator[](const Int& i) const {
    if (!p_.get()) [[unlikely]] throw_none_item("is not subscriptable");
    return p_.get()->at(position(i));
  }
  void set(const Int& i, T v) const {
    if (!p_.get()) [[unlikely]] throw_none_item("does not support item assignment");
    p_.get()->at(position(i)) = std::move(v);
  }
  void del_(const Int& i) const {
    if (!p_.get()) [[unlikely]] throw_none_item("does not support item deletion");
    erase(position(i));
  }

  Any maxlen() const {
    const std::size_t n = obj("maxlen").max_size;
    return n == DequeObj<T>::kUnbounded ? Any() : Any(Int(n));
  }
  void append(T v) const { obj("append").push_back(std::move(v)); }
  void appendleft(T v) const { obj("appendleft").push_front(std::move(v)); }
  T pop() const {
    DequeObj<T>& d = obj("pop");
    if (d.size() == 0) [[unlikely]] throw_index_error("pop from an empty deque");
    return d.pop_back();
  }
  T popleft() const {
    DequeObj<T>& d = obj("popleft");
    if (d.size() == 0) [[unlikely]] throw_index_error("pop from an empty deque");
    return d.pop_front();
  }
  template <class X>
  void extend(X&& iterable) const {
    DequeObj<T>& d = obj("extend");
    each_new(iterable, [&](T v) { d.push_back(std::move(v)); });
  }
  template <class X>
  void extendleft(X&& iterable) const {
    DequeObj<T>& d = obj("extendleft");
    each_new(iterable, [&](T v) { d.push_front(std::move(v)); });
  }
  void insert(const Int& index, T v) const {
    DequeObj<T>& d = obj("insert");
    if (d.size() == d.max_size) throw_index_error("deque already at its maximum size");
    const auto n = static_cast<std::int64_t>(d.size());
    std::int64_t i = clamp_i64(index);
    if (i < 0) i = std::max<std::int64_t>(i + n, 0);
    const auto at = static_cast<std::size_t>(std::min(i, n));
    if (at < d.size() / 2) {
      d.rotate_left(at);
      d.push_front(std::move(v));
      d.rotate_right(at);
    } else {
      const std::size_t after = d.size() - at;
      d.rotate_right(after);
      d.push_back(std::move(v));
      d.rotate_left(after);
    }
  }
  template <class U>
  void remove(const U& value) const {
    const std::size_t i = find(obj("remove"), value, 0, size());
    if (i == size()) throw_not_found(value);
    erase(i);
  }
  template <class U>
  Int index(const U& value, const OptInt& start = None, const OptInt& stop = None) const {
    const auto [a, b] = index_bounds(start, stop, static_cast<std::int64_t>(obj("index").size()));
    const auto end = static_cast<std::size_t>(std::max(a, b));
    const std::size_t i = find(*p_.get(), value, static_cast<std::size_t>(a), end);
    if (i == end) throw_not_found(value);
    return i;
  }
  template <class U>
  Int count(const U& value) const {
    obj("count");
    std::int64_t n = 0;
    for (const T& x : *this) n += item_eq(x, value);
    return n;
  }
  template <class U>
  bool contains(const U& value) const {
    if (!p_.get()) [[unlikely]] throw_type_error("argument of type 'NoneType' is not iterable");
    return find(*p_.get(), value, 0, size()) < size();
  }
  void rotate(const Int& n = 1) const {
    DequeObj<T>& d = obj("rotate");
    if (d.size() < 2) return;
    const auto size = static_cast<std::int64_t>(d.size());
    const std::int64_t k = mod(n, Int(size)).to_i64();
    if (k <= size / 2) {
      d.rotate_right(static_cast<std::size_t>(k));
    } else {
      d.rotate_left(static_cast<std::size_t>(size - k));
    }
  }
  void reverse() const {
    DequeObj<T>& d = obj("reverse");
    for (std::size_t i = 0, j = d.size(); i + 1 < j; ++i) std::swap(d.at(i), d.at(--j));
  }
  void clear() const { obj("clear").clear(); }
  Deque copy() const {
    obj("copy");
    return converted(*this);
  }

  friend Deque operator+(const Deque& a, const Deque& b) {
    Deque out = a.copy();
    out.extend(b);
    return out;
  }
  friend Deque operator*(const Deque& a, const Int& n) {
    Deque out = a.copy();
    out *= n;
    return out;
  }
  friend Deque operator*(const Int& n, const Deque& a) { return a * n; }
  template <class X>
  Deque& operator+=(const X& iterable) {
    extend(iterable);
    return *this;
  }
  Deque& operator*=(const Int& n) {
    const Deque once = copy();
    if (n <= Int(0)) clear();
    for (Int i = 1; i < n; ++i) extend(once);
    return *this;
  }

 private:
  DequeObj<T>& obj(const char* method) const {
    if (!p_.get()) [[unlikely]] throw_none_attr(method);
    return *p_.get();
  }
  static std::size_t checked_maxlen(const OptInt& maxlen) {
    if (maxlen.is_none()) return DequeObj<T>::kUnbounded;
    if (*maxlen < Int(0)) throw_value_error("maxlen must be non-negative");
    return static_cast<std::size_t>(clamp_i64(*maxlen));
  }
  std::size_t position(const Int& i) const {
    const std::int64_t k = wrap_index(index_i64(i), static_cast<std::int64_t>(p_.get()->size()));
    if (k < 0) [[unlikely]] throw_index_error("deque index out of range");
    return static_cast<std::size_t>(k);
  }
  void erase(std::size_t i) const {
    DequeObj<T>& d = *p_.get();
    if (i < d.size() / 2) {
      d.rotate_left(i);
      d.pop_front();
      d.rotate_right(i);
    } else {
      const std::size_t after = d.size() - 1 - i;
      d.rotate_right(after);
      d.pop_back();
      d.rotate_left(after);
    }
  }
  // Feeds the items to `add`; extending a deque by itself uses its items before.
  template <class X, class F>
  void each_new(X&& iterable, F add) const {
    if constexpr (std::same_as<std::remove_cvref_t<X>, Deque>) {
      if (iterable.get() == p_.get()) {
        for (T& x : List<T>::make(iterable)) add(x);
        return;
      }
    }
    auto source = cursor(std::forward<X>(iterable));
    typename decltype(source)::value_type item{};
    while (source.step(item)) add(to_value<T>(std::move(item)));
  }
  template <class U>
  static std::size_t find(const DequeObj<T>& d, const U& value, std::size_t from, std::size_t to) {
    const std::uint64_t changes = d.changes;
    for (std::size_t i = from; i < to; ++i) {
      const bool same = item_eq(d.at(i), value);
      if (d.changes != changes) throw_changed_size("deque mutated during iteration");
      if (same) return i;
    }
    return to;
  }
  template <class U>
  [[noreturn]] static void throw_not_found(const U& value) {
    throw_value_error(repr(value).to_std() + " is not in deque");
  }

  Ref<DequeObj<T>> p_;
};

template <class T>
Int len(const Deque<T>& d) { return d.size(); }
template <class T>
bool truthy(const Deque<T>& d) { return d.get() && d.get()->size() != 0; }
template <class T, class U>
bool contains(const Deque<T>& d, const U& item) { return d.contains(item); }

template <class A, class B>
bool eq(const Deque<A>& a, const Deque<B>& b) {
  if (!a.get() || !b.get()) return !a.get() && !b.get();
  if (static_cast<const Object*>(a.get()) == b.get()) return true;
  if (a.size() != b.size()) return false;
  auto y = b.begin();
  for (const A& x : a) {
    if (!(y != IterEnd{}) || !item_eq(x, *y)) return false;
    ++y;
  }
  return true;
}
#define PYRT_DEQUE_ORDER(name)                                                                             \
  template <class A, class B>                                                                              \
  bool name(const Deque<A>& a, const Deque<B>& b) {                                                        \
    if (!a.get() || !b.get()) return name(Any(a), Any(b)); /* TypeError */                                 \
    const auto x = List<A>::make(a);                                                                       \
    const auto y = List<B>::make(b);                                                                       \
    return name(x, y);                                                                                     \
  }
PYRT_DEQUE_ORDER(lt)
PYRT_DEQUE_ORDER(le)
PYRT_DEQUE_ORDER(gt)
PYRT_DEQUE_ORDER(ge)
#undef PYRT_DEQUE_ORDER

template <class T>
struct AnyTraits<Deque<T>> : ContainerTraits<Deque<T>, Deque<Any>> {};
template <class T, class U>
  requires(!std::same_as<T, U>)
struct CastTraits<Deque<T>, Deque<U>> {
  static Deque<T> cast(const Deque<U>& d) { return convert_fresh<Deque<T>>(d); }
};

// ---- deque inside an Any ---------------------------------------------------
template <class T>
Str DequeObj<T>::py_repr() {
  const ReprGuard guard(this);
  if (guard.nested()) return "[...]";
  std::string out = "deque([";
  for (std::size_t i = 0; i < size_; ++i) {
    if (i) out += ", ";
    append_repr(out, at(i));
  }
  out += ']';
  if (max_size != kUnbounded) out += ", maxlen=" + std::to_string(max_size);
  return out + ')';
}
template <class T>
bool DequeObj<T>::py_eq(const Any& other) {
  if (auto* same = detail::object_cast<DequeObj<T>>(other.object())) return eq(Deque<T>(this), Deque<T>(same));
  if (auto* boxed = detail::object_cast<DequeObj<Any>>(other.object())) return eq(Deque<T>(this), Deque<Any>(boxed));
  return false;
}
#define PYRT_DEQUE_COMPARE(name)                                                                            \
  template <class T>                                                                                        \
  bool DequeObj<T>::py_##name(const Any& other) {                                                           \
    if (auto* d = detail::object_cast<DequeObj<T>>(other.object())) return name(Deque<T>(this), Deque<T>(d)); \
    return Object::py_##name(other);                                                                        \
  }
PYRT_DEQUE_COMPARE(lt)
PYRT_DEQUE_COMPARE(le)
PYRT_DEQUE_COMPARE(gt)
PYRT_DEQUE_COMPARE(ge)
#undef PYRT_DEQUE_COMPARE

namespace detail {
inline Int deque_index(const Any& key) {
  if (as_slice(key)) throw_type_error("sequence index must be integer, not 'slice'");
  return to_index(key);
}
}  // namespace detail

template <class T>
bool DequeObj<T>::py_contains(const Any& item) { return Deque<T>(this).contains(item); }
template <class T>
Any DequeObj<T>::py_getitem(const Any& key) { return Any(Deque<T>(this)[detail::deque_index(key)]); }
template <class T>
void DequeObj<T>::py_setitem(const Any& key, const Any& value) { Deque<T>(this).set(detail::deque_index(key), cast<T>(value)); }
template <class T>
void DequeObj<T>::py_delitem(const Any& key) { Deque<T>(this).del_(detail::deque_index(key)); }
template <class T>
Iter<Any> DequeObj<T>::py_iter() { return Iter<Any>(Deque<T>(this)); }
template <class T>
Any DequeObj<T>::py_getattr(std::string_view name) {
  if (name == "maxlen") return Deque<T>(this).maxlen();
  return Object::py_getattr(name);
}
template <class T>
Any DequeObj<T>::py_call_method(std::string_view name, const Args& args) {
  const Deque<T> self(this);
  const auto bind = [&](std::initializer_list<const char*> names, std::size_t required) {
    return BoundArgs(name, args, names, required);
  };
  if (name == "append") {
    self.append(bind({"item"}, 1).template get<T>(0));
  } else if (name == "appendleft") {
    self.appendleft(bind({"item"}, 1).template get<T>(0));
  } else if (name == "pop") {
    bind({}, 0);
    return Any(self.pop());
  } else if (name == "popleft") {
    bind({}, 0);
    return Any(self.popleft());
  } else if (name == "extend") {
    self.extend(bind({"iterable"}, 1)[0]);
  } else if (name == "extendleft") {
    self.extendleft(bind({"iterable"}, 1)[0]);
  } else if (name == "insert") {
    const BoundArgs a = bind({"index", "value"}, 2);
    self.insert(to_index(a[0]), a.template get<T>(1));
  } else if (name == "remove") {
    self.remove(bind({"value"}, 1)[0]);
  } else if (name == "index") {
    const BoundArgs a = bind({"value", "start", "stop"}, 1);
    return self.index(a[0], a[1], a[2]);
  } else if (name == "count") {
    return self.count(bind({"value"}, 1)[0]);
  } else if (name == "rotate") {
    const BoundArgs a = bind({"n"}, 0);
    self.rotate(a.has(0) ? to_index(a[0]) : Int(1));
  } else if (name == "reverse") {
    bind({}, 0);
    self.reverse();
  } else if (name == "clear") {
    bind({}, 0);
    self.clear();
  } else if (name == "copy") {
    bind({}, 0);
    return Any(self.copy());
  } else {
    return Object::py_call_method(name, args);
  }
  return None;
}
template <class T>
bool DequeObj<T>::py_binop(BinOp op, const Any& other, bool reflected, Any& result) {
  const Deque<T> self(this);
  if (op == BinOp::Mul && (other.is_int() || other.is_bool())) {
    result = self * other.as_int();
    return true;
  }
  if (op != BinOp::Add || reflected) return false;
  auto* o = detail::object_cast<DequeObj<T>>(other.object());
  if (!o) throw_type_error("can only concatenate deque (not \"" + type_name_std(other) + "\") to deque");
  result = self + Deque<T>(o);
  return true;
}
template <class T>
bool DequeObj<T>::py_ibinop(BinOp op, const Any& other, Any& result) {
  Deque<T> self(this);
  if (op == BinOp::Add) {
    self += other;
  } else if (op == BinOp::Mul && (other.is_int() || other.is_bool())) {
    self *= other.as_int();
  } else {
    return false;
  }
  result = Any(static_cast<Object*>(this));
  return true;
}

// ---- Shared by the dict subclasses -----------------------------------------
// C++ prefers the generic py:: templates over a conversion to Dict<K, V>, so
// the handles below need overloads of their own.
template <class X>
concept DictSubclass = DictLike<X> && !std::same_as<X, typename X::dict_type>;

template <DictSubclass X>
const typename X::dict_type& as_dict(const X& x) noexcept { return x; }
template <class K, class V>
const Dict<K, V>& as_dict(const Dict<K, V>& x) noexcept { return x; }

template <DictSubclass X>
Int len(const X& d) { return d.size(); }
template <DictSubclass X>
bool truthy(const X& d) { return truthy(as_dict(d)); }
template <DictSubclass X, class Q>
bool contains(const X& d, const Q& key) { return d.contains(key); }
template <DictLike A, DictLike B>
  requires(DictSubclass<A> || DictSubclass<B>)
bool eq(const A& a, const B& b) { return eq(as_dict(a), as_dict(b)); }

template <class To, class From>
  requires(DictSubclass<To> && DictSubclass<From> && !std::same_as<To, From> &&
           std::string_view(To::py_name) == std::string_view(From::py_name))
struct CastTraits<To, From> {
  static To cast(const From& d) { return convert_fresh<To>(d); }
};

namespace detail {

// The repr of a dict subclass: name(prefix{...}).
template <class K, class V>
std::string wrapped_repr(std::string_view open, DictObj<K, V>* d) {
  std::string out(open);
  append_repr(out, Dict<K, V>(d));
  out += ')';
  return out;
}
}  // namespace detail

// ---- defaultdict -----------------------------------------------------------
// The builtin class behind a default value: `int` for Int...
template <class V>
std::string factory_name() {
  std::string name;
  if constexpr (std::same_as<V, Int>) name = "int";
  else if constexpr (std::same_as<V, double>) name = "float";
  else if constexpr (std::same_as<V, bool>) name = "bool";
  else if constexpr (std::same_as<V, Str>) name = "str";
  else if constexpr (requires { V::py_name; }) name = V::py_name;
  else return "";
  if (name == "deque" || name == "defaultdict" || name == "OrderedDict" || name == "Counter") name = "collections." + name;
  return "<class '" + name + "'>";
}

// A builtin class used as a default_factory: Factory<List<Int>>{}() is [].  Other callables are
// lambdas, or a Func that knows its name.
template <class V>
struct Factory {
  V operator()() const {
    if constexpr (requires { V::make(); }) return V::make();
    else if constexpr (std::same_as<V, Str>) return Str("");
    else return V{};
  }
};

template <class F>
inline constexpr bool is_factory = false;
template <class V>
inline constexpr bool is_factory<Factory<V>> = true;
inline std::string lambda_repr(const void* place) {
  char text[64];
  std::snprintf(text, sizeof text, "<function <lambda> at 0x%012llx>", static_cast<unsigned long long>(reinterpret_cast<std::uintptr_t>(place)));
  return text;
}

// What d.default_factory gives.
class FactoryObj final : public Object {
 public:
  FactoryObj(std::function<Any()> make, std::string shown) : make_(std::move(make)), shown_(std::move(shown)) {}
  Str py_type_name() override { return shown_.starts_with("<class") ? "type" : "function"; }
  Str py_repr() override { return shown_; }
  Any py_call(const Args& args) override {
    BoundArgs("default_factory", args, {}, 0);
    return make_();
  }

 private:
  std::function<Any()> make_;
  std::string shown_;
};

template <class K, class V>
class DefaultDictObj final : public DictObj<K, V> {
 public:
  Func<V()> factory;         // null: behaves like a dict
  std::string factory_repr = "None";

  V& missing(const K& key) override {
    if (factory.is_none()) throw_key_error(Any(key));
    const std::size_t before = this->size();
    V value = factory();
    if (this->size() != before) {  // the factory used this dict
      if (auto* e = this->find(key)) {
        e->value = std::move(value);
        return e->value;
      }
    }
    return this->add_new(key, std::move(value), key_hash(key), true).value;
  }
  Ref<DictObj<K, V>> new_empty() const override {
    Ref<DefaultDictObj> d(new DefaultDictObj);
    d->factory = factory;
    d->factory_repr = factory_repr;
    return d;
  }
  Str py_type_name() override { return "defaultdict"; }
  Str py_repr() override { return detail::wrapped_repr("defaultdict(" + factory_repr + ", ", this); }
  Any py_getattr(std::string_view name) override {
    if (name == "default_factory") return factory_value();
    return DictObj<K, V>::py_getattr(name);
  }
  Any factory_value() const {
    if (factory.is_none()) return None;
    return Any(Ref<Object>(new FactoryObj([make_value = factory] { return Any(make_value()); }, factory_repr)));
  }
};

template <class K, class V>
class DefaultDict : public Dict<K, V> {
 public:
  using object_type = DefaultDictObj<K, V>;
  using py_value_tag = void;
  static constexpr const char* py_name = "defaultdict";

  DefaultDict() noexcept = default;
  DefaultDict(NoneType) noexcept {}
  explicit DefaultDict(object_type* p) noexcept : Dict<K, V>(p) {}

  static DefaultDict make() { return DefaultDict(new object_type); }
  Any default_factory() const { return this->get()->factory_value(); }
  template <class F>
  static DefaultDict make(F factory) {
    DefaultDict d = make();
    object_type& o = *d.get();
    if (is_no_function(factory)) return d;
    if constexpr (std::same_as<F, Any>) {
      o.factory_repr = repr(factory).to_std();
      o.factory = [factory] { return cast<V>(factory.call()); };
    } else if constexpr (!std::same_as<F, NoneType>) {
      if constexpr (Handle<F>) {
        o.factory_repr = repr(factory).to_std();
      } else {
        o.factory_repr = is_factory<F> ? factory_name<value_t<decltype(factory())>>() : lambda_repr(&o);
      }
      o.factory = [factory]() mutable { return to_value<V>(factory()); };
    }
    return d;
  }
  template <class F, class X>
  static DefaultDict make(F factory, const X& source) {
    DefaultDict d = make(std::move(factory));
    d.update(source);
    return d;
  }
  template <class K2, class V2>
  static DefaultDict converted(const DefaultDict<K2, V2>& other) {
    DefaultDict d = make();
    if (!other.get()->factory.is_none()) {
      d.get()->factory = [make_value = other.get()->factory] { return to_value<V>(make_value()); };
      d.get()->factory_repr = other.get()->factory_repr;
    }
    d.update(as_dict(other));
    return d;
  }

  object_type* get() const noexcept { return static_cast<object_type*>(Dict<K, V>::get()); }
  template <class... A>
    requires(sizeof...(A) > 0)
  auto get(A&&... args) const { return Dict<K, V>::get(std::forward<A>(args)...); }
  DefaultDict copy() const { return DefaultDict(static_cast<object_type*>(Dict<K, V>::copy().get())); }
};
template <class K, class V>
struct AnyTraits<DefaultDict<K, V>> : ContainerTraits<DefaultDict<K, V>, DefaultDict<Any, Any>> {
  static bool is(const Any& x) {
    return x.object() && (dynamic_cast<DefaultDictObj<K, V>*>(x.object()) || x.object()->py_container() == "defaultdict");
  }
};

// ---- Counter ---------------------------------------------------------------
template <class T> class Counter;

template <class T>
class CounterObj final : public DictObj<T, Int> {
 public:
  Int& missing(const T&) override {
    zero_ = 0;
    return zero_;
  }
  Int& missing_ref(const T& key) override { return this->add_new(key, 0, key_hash(key), true).value; }
  Ref<DictObj<T, Int>> new_empty() const override { return Ref<DictObj<T, Int>>(new CounterObj); }

  Str py_type_name() override { return "Counter"; }
  bool py_is_dict() override { return true; }
  Str py_repr() override;
  bool py_eq(const Any& other) override;
  [[gnu::cold]] void py_delitem(const Any& key) override;
  [[gnu::cold]] Any py_call_method(std::string_view name, const Args& args) override;
  [[gnu::cold]] bool py_binop(BinOp op, const Any& other, bool reflected, Any& result) override;
  [[gnu::cold]] bool py_ibinop(BinOp op, const Any& other, Any& result) override;
  bool py_unary(UnaryOp op, Any& result) override;

 private:
  Int zero_;  // what d[missing] refers to
};

template <class T>
class CounterElements : public LazyView<CounterElements<T>, T> {
 public:
  explicit CounterElements(const Dict<T, Int>& d) : items_(cursor(d.items())) {}
  bool step(T& out) {
    while (left_ <= Int(0)) {
      if (!items_.step(item_)) return false;
      left_ = item_.template at<1>();
    }
    left_ -= Int(1);
    out = item_.template at<0>();
    return true;
  }

 private:
  cursor_t<DictItems<T, Int>> items_;
  Tuple<T, Int> item_;
  Int left_ = 0;
};

template <class T>
class Counter : public Dict<T, Int> {
 public:
  using object_type = CounterObj<T>;
  using py_value_tag = void;
  static constexpr const char* py_name = "Counter";

  Counter() noexcept = default;
  Counter(NoneType) noexcept {}
  explicit Counter(object_type* p) noexcept : Dict<T, Int>(p) {}

  static Counter make() { return Counter(new object_type); }
  template <class X>
  static Counter make(const X& source) {
    Counter c = make();
    c.update(source);
    return c;
  }
  template <class U>
  static Counter converted(const Counter<U>& other) {
    return make(as_dict(other));
  }

  object_type* get() const noexcept { return static_cast<object_type*>(Dict<T, Int>::get()); }
  template <class... A>
    requires(sizeof...(A) > 0)
  auto get(A&&... args) const { return Dict<T, Int>::get(std::forward<A>(args)...); }

  void update() const {}
  template <class X>
  void update(const X& source) const { count_all(source, Int(1), "update"); }
  void subtract() const {}
  template <class X>
  void subtract(const X& source) const { count_all(source, Int(-1), "subtract"); }

  List<Tuple<T, Int>> most_common(const OptInt& n = None) const {
    this->obj("most_common");
    auto items = List<Tuple<T, Int>>::make(this->items());
    items.sort([](const Tuple<T, Int>& item) { return item.template at<1>(); }, true);
    if (n.is_none()) return items;
    return items.slice(0, *n < Int(0) ? Int(0) : *n);
  }
  CounterElements<T> elements() const { return CounterElements<T>(*this); }
  Int total() const {
    Int sum = 0;
    this->obj("total").each_entry([&](const auto& e) { sum += e.value; });
    return sum;
  }
  Counter copy() const { return make(as_dict(*this)); }
  // Unlike in a dict, deleting a missing key is not an error.
  template <class Q>
  void del_(const Q& key) const {
    if (this->contains(key)) Dict<T, Int>::del_(key);
  }

  // Multiset operations keep positive counts only.
  friend Counter operator+(const Counter& a, const Counter& b) {
    return combined(a, b, [](const Int& x, const Int& y) { return x + y; });
  }
  friend Counter operator-(const Counter& a, const Counter& b) {
    return combined(a, b, [](const Int& x, const Int& y) { return x - y; });
  }
  friend Counter operator|(const Counter& a, const Counter& b) {
    return combined(a, b, [](const Int& x, const Int& y) { return x < y ? y : x; });
  }
  friend Counter operator&(const Counter& a, const Counter& b) {
    return combined(a, b, [](const Int& x, const Int& y) { return x < y ? x : y; });
  }
  friend Counter operator+(const Counter& a) { return a + make(); }
  friend Counter operator-(const Counter& a) { return make() - a; }
  Counter& operator+=(const Counter& b) {
    each_of(b, [&](const T& key, const Int& n) { this->ref(key) += n; });
    return keep_positive();
  }
  Counter& operator-=(const Counter& b) {
    each_of(b, [&](const T& key, const Int& n) { this->ref(key) -= n; });
    return keep_positive();
  }
  Counter& operator|=(const Counter& b) {
    each_of(b, [&](const T& key, const Int& n) {
      if (n > (*this)[key]) this->set(key, n);
    });
    return keep_positive();
  }
  Counter& operator&=(const Counter& b) {
    each_of(*this, [&](const T& key, const Int& n) {
      const Int other = b[key];
      if (other < n) this->ref(key) = other;
    });
    return keep_positive();
  }

  // Does `test(count in a, count in b)` hold for every key of either?
  template <class F>
  static bool all_counts(const Counter& a, const Counter& b, F test) {
    bool result = true;
    a.obj("items").each_entry([&](const auto& e) { result = result && test(e.value, b[e.key]); });
    b.obj("items").each_entry([&](const auto& e) { result = result && test(a[e.key], e.value); });
    return result;
  }

 private:
  template <class F>
  static void each_of(const Counter& c, F f) {
    for (const auto& item : List<Tuple<T, Int>>::make(c.items())) f(item.template at<0>(), item.template at<1>());
  }
  template <class F>
  static Counter combined(const Counter& a, const Counter& b, F count) {
    Counter out = make();
    a.obj("items").each_entry([&](const auto& e) {
      const Int n = count(e.value, b[e.key]);
      if (n > Int(0)) out.set(e.key, n);
    });
    b.obj("items").each_entry([&](const auto& e) {
      if (a.contains(e.key)) return;
      const Int n = count(Int(0), e.value);
      if (n > Int(0)) out.set(e.key, n);
    });
    return out;
  }
  Counter& keep_positive() {
    each_of(*this, [&](const T& key, const Int& n) {
      if (n <= Int(0)) Dict<T, Int>::del_(key);
    });
    return *this;
  }
  template <class K2, class V2>
  void count_mapping(const DictObj<K2, V2>& source, const Int& sign) const {
    source.each_entry([&](const auto& e) { this->ref(to_value<T>(e.key)) += sign * to_value<Int>(e.value); });
  }
  template <class X>
  void count_all(const X& source, const Int& sign, const char* method) const {
    CounterObj<T>& d = static_cast<CounterObj<T>&>(this->obj(method));
    if constexpr (DictLike<X>) {
      if (source.get()) count_mapping(*source.get(), sign);
    } else {
      if constexpr (std::same_as<X, Any>) {
        if (source.is_none()) return;
        if (auto* m = dynamic_cast<DictObj<Any, Any>*>(source.object())) return count_mapping(*m, sign);
        if (auto* m = dynamic_cast<DictObj<Any, Int>*>(source.object())) return count_mapping(*m, sign);
      }
      auto items = cursor(source);
      typename decltype(items)::value_type item{};
      while (items.step(item)) {
        T key = to_value<T>(std::move(item));
        const std::int64_t h = key_hash(key);
        if (auto* e = d.find_hashed(key, h)) {
          e->value += sign;
        } else {
          d.add_new(std::move(key), sign, h);
        }
      }
    }
  }
};

template <class T>
bool eq(const Counter<T>& a, const Counter<T>& b) {
  if (!a.get() || !b.get()) return !a.get() && !b.get();
  return Counter<T>::all_counts(a, b, [](const Int& x, const Int& y) { return x == y; });
}
template <class T>
bool le(const Counter<T>& a, const Counter<T>& b) {
  return Counter<T>::all_counts(a, b, [](const Int& x, const Int& y) { return x <= y; });
}
template <class T>
bool lt(const Counter<T>& a, const Counter<T>& b) { return le(a, b) && !eq(a, b); }
template <class T>
bool ge(const Counter<T>& a, const Counter<T>& b) { return le(b, a); }
template <class T>
bool gt(const Counter<T>& a, const Counter<T>& b) { return lt(b, a); }

template <class T>
Counter<T> pos(const Counter<T>& c) { return +c; }
template <class T>
Counter<T> neg(const Counter<T>& c) { return -c; }

template <class T>
struct AnyTraits<Counter<T>> : ContainerTraits<Counter<T>, Counter<Any>> {};

template <class T>
Str CounterObj<T>::py_repr() {
  if (this->size() == 0) return "Counter()";
  const auto sorted = Dict<T, Int>::make(Counter<T>(this).most_common());
  return detail::wrapped_repr("Counter(", sorted.get());
}
template <class T>
bool CounterObj<T>::py_eq(const Any& other) {
  if (auto* o = detail::object_cast<CounterObj>(other.object())) return eq(Counter<T>(this), Counter<T>(o));
  if (auto* d = dynamic_cast<DictObj<Any, Any>*>(other.object())) return eq(Dict<T, Int>(this), Dict<Any, Any>(d));
  return DictObj<T, Int>::py_eq(other);
}
template <class T>
void CounterObj<T>::py_delitem(const Any& key) { Counter<T>(this).del_(key); }
template <class T>
Any CounterObj<T>::py_call_method(std::string_view name, const Args& args) {
  const Counter<T> self(this);
  const auto bind = [&](std::initializer_list<const char*> names, std::size_t required) {
    return BoundArgs(name, args, names, required);
  };
  if (name == "most_common") {
    return Any(self.most_common(bind({"n"}, 0)[0]));
  }
  if (name == "elements") {
    bind({}, 0);
    return Any(self.elements());
  }
  if (name == "total") {
    bind({}, 0);
    return Any(self.total());
  }
  if (name == "update" || name == "subtract") {
    const Int sign = name == "update" ? 1 : -1;
    if (!args.pos.empty()) sign > Int(0) ? self.update(args.pos[0]) : self.subtract(args.pos[0]);
    for (const auto& [key, n] : args.kw) self.ref(to_value<T>(Any(key))) += sign * cast<Int>(n);
    return None;
  }
  return DictObj<T, Int>::py_call_method(name, args);
}
template <class T>
bool CounterObj<T>::py_binop(BinOp op, const Any& other, bool reflected, Any& result) {
  auto* o = detail::object_cast<CounterObj>(other.object());
  if (!o || reflected) return false;
  const Counter<T> a(this), b(o);
  switch (op) {
    case BinOp::Add: result = a + b; return true;
    case BinOp::Sub: result = a - b; return true;
    case BinOp::And: result = a & b; return true;
    case BinOp::Or: result = a | b; return true;
    default: return false;
  }
}
template <class T>
bool CounterObj<T>::py_ibinop(BinOp op, const Any& other, Any& result) {
  auto* o = detail::object_cast<CounterObj>(other.object());
  if (!o) return false;
  Counter<T> a(this);
  const Counter<T> b(o);
  switch (op) {
    case BinOp::Add: a += b; break;
    case BinOp::Sub: a -= b; break;
    case BinOp::And: a &= b; break;
    case BinOp::Or: a |= b; break;
    default: return false;
  }
  result = Any(static_cast<Object*>(this));
  return true;
}

template <class T>
bool CounterObj<T>::py_unary(UnaryOp op, Any& result) {
  const Counter<T> c(this);
  if (op != UnaryOp::Pos && op != UnaryOp::Neg) return false;
  result = op == UnaryOp::Pos ? +c : -c;
  return true;
}

// ---- OrderedDict -----------------------------------------------------------
template <class K, class V>
class OrderedDictObj final : public DictObj<K, V> {
 public:
  Ref<DictObj<K, V>> new_empty() const override { return Ref<DictObj<K, V>>(new OrderedDictObj); }
  Str py_type_name() override { return "OrderedDict"; }
  Str py_repr() override {
    if (this->size() == 0) return "OrderedDict()";
    return detail::wrapped_repr("OrderedDict(", this);
  }
  bool py_eq(const Any& other) override;
  [[gnu::cold]] Any py_call_method(std::string_view name, const Args& args) override;
};

template <class K, class V>
class OrderedDict : public Dict<K, V> {
 public:
  using object_type = OrderedDictObj<K, V>;
  using py_value_tag = void;
  static constexpr const char* py_name = "OrderedDict";

  OrderedDict() noexcept = default;
  OrderedDict(NoneType) noexcept {}
  explicit OrderedDict(object_type* p) noexcept : Dict<K, V>(p) {}

  static OrderedDict make() { return OrderedDict(new object_type); }
  template <class X>
  static OrderedDict make(const X& source) {
    OrderedDict d = make();
    d.update(source);
    return d;
  }
  template <class K2, class V2>
  static OrderedDict converted(const OrderedDict<K2, V2>& other) {
    return make(as_dict(other));
  }

  object_type* get() const noexcept { return static_cast<object_type*>(Dict<K, V>::get()); }
  template <class... A>
    requires(sizeof...(A) > 0)
  auto get(A&&... args) const { return Dict<K, V>::get(std::forward<A>(args)...); }

  // O(1) to the end; to the front every entry is moved.
  template <class Q>
  void move_to_end(const Q& name, bool last = true) const {
    DictObj<K, V>& d = this->obj("move_to_end");
    const K key = to_value<K>(value_t<Q>(name));
    auto* e = d.find(key);
    if (!e) throw_key_error(Any(key));
    const std::int64_t h = e->hash;
    if (last) {
      K same_key = e->key;
      V value = d.take(e);
      d.add_new(std::move(same_key), std::move(value), h);
      return;
    }
    const auto items = List<Tuple<K, V>>::make(this->items());
    d.clear();
    d.set(key, V{});
    for (const auto& item : items) d.set(item.template at<0>(), item.template at<1>());
  }
  Tuple<K, V> popitem(bool last = true) const {
    DictObj<K, V>& d = this->obj("popitem");
    if (d.size() == 0) throw_key_error(Str("dictionary is empty"));
    auto* e = last ? d.last_entry() : d.entries() + d.first();
    K key = e->key;
    V value = d.take(e);
    return Tuple<K, V>(std::move(key), std::move(value));
  }
  OrderedDict copy() const { return make(as_dict(*this)); }
};

// Two OrderedDicts are equal only when their order is the same too.
template <class K, class V, class K2, class V2>
bool eq(const OrderedDict<K, V>& a, const OrderedDict<K2, V2>& b) {
  if (!eq(as_dict(a), as_dict(b))) return false;
  return !a.get() || eq(List<K>::make(a), List<K2>::make(b));
}
template <class K, class V>
struct AnyTraits<OrderedDict<K, V>> : ContainerTraits<OrderedDict<K, V>, OrderedDict<Any, Any>> {
  static bool is(const Any& x) {
    return x.object() && (dynamic_cast<OrderedDictObj<K, V>*>(x.object()) || x.object()->py_container() == "OrderedDict");
  }
};

template <class K, class V>
bool OrderedDictObj<K, V>::py_eq(const Any& other) {
  if (auto* o = detail::object_cast<OrderedDictObj>(other.object())) return eq(OrderedDict<K, V>(this), OrderedDict<K, V>(o));
  return DictObj<K, V>::py_eq(other);
}
template <class K, class V>
Any OrderedDictObj<K, V>::py_call_method(std::string_view name, const Args& args) {
  const OrderedDict<K, V> self(this);
  if (name == "move_to_end") {
    const BoundArgs a(name, args, {"key", "last"}, 1);
    self.move_to_end(a.template get<K>(0), !a.has(1) || truthy(a[1]));
    return None;
  }
  if (name == "popitem") {
    const BoundArgs a(name, args, {"last"}, 0);
    return Any(self.popitem(!a.has(0) || truthy(a[0])));
  }
  return DictObj<K, V>::py_call_method(name, args);
}

}  // namespace py
