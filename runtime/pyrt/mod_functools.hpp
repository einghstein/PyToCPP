// Python's functools.
//
// @cache and @lru_cache: codegen keeps one Memo per decorated function,
//
//     static py::functools::Memo<py::Int(py::Int)> fib_cache;        // @cache, @lru_cache(None)
//     static py::functools::Memo<py::Int(py::Int)> f_cache{128};     // @lru_cache, maxsize=128
//     py::Int fib(py::Int n) {
//       return fib_cache([&]() -> py::Int { ...the body... }, n);
//     }
//
//   fib.cache_info()  -> fib_cache.cache_info()    a Ref<CacheInfo>
//   fib.cache_clear() -> fib_cache.cache_clear()
//
// The arguments after the body form the key; they must be hashable.  A body
// returning void is allowed (the function then returns None).
#pragma once

#include "pyrt.hpp"

namespace py::functools {

// ---- cache -----------------------------------------------------------------
class CacheInfo final : public Object {
 public:
  CacheInfo(Int hits, Int misses, Any maxsize, Int currsize)
      : hits_(std::move(hits)), misses_(std::move(misses)), maxsize_(std::move(maxsize)), currsize_(std::move(currsize)) {}
  Int hits() const { return hits_; }
  Int misses() const { return misses_; }
  Any maxsize() const { return maxsize_; }
  Int currsize() const { return currsize_; }

  Str py_type_name() override { return "CacheInfo"; }
  Str py_repr() override {
    return "CacheInfo(hits=" + repr(hits_).to_std() + ", misses=" + repr(misses_).to_std() +
           ", maxsize=" + repr(maxsize_).to_std() + ", currsize=" + repr(currsize_).to_std() + ")";
  }
  // It is a named tuple.
  Any as_tuple() const { return Any(Tuple<Int, Int, Any, Int>(hits_, misses_, maxsize_, currsize_)); }
  Int py_len() override { return 4; }
  Any py_getitem(const Any& key) override { return as_tuple()[key]; }
  Iter<Any> py_iter() override { return iter(as_tuple()); }
  bool py_eq(const Any& other) override {
    if (auto* o = dynamic_cast<CacheInfo*>(other.object())) return eq(as_tuple(), o->as_tuple());
    return eq(as_tuple(), other);
  }
  Any py_getattr(std::string_view name) override {
    if (name == "hits") return hits_;
    if (name == "misses") return misses_;
    if (name == "maxsize") return maxsize_;
    if (name == "currsize") return currsize_;
    return Object::py_getattr(name);
  }

 private:
  Int hits_, misses_;
  Any maxsize_;
  Int currsize_;
};

template <class Sig>
class Memo;

template <class R, class... A>
class Memo<R(A...)> {
  // One argument is its own key, as in CPython for int and str.
  template <class... Ts>
  struct KeyType {
    using type = Tuple<Ts...>;
  };
  template <class T>
  struct KeyType<T> {
    using type = T;
  };
  using Key = typename KeyType<std::remove_cvref_t<A>...>::type;
  using Value = std::conditional_t<std::is_void_v<R>, NoneType, R>;

 public:
  Memo() = default;                                         // unlimited
  explicit Memo(const OptInt& maxsize) {
    if (!maxsize.is_none()) limit_ = static_cast<std::size_t>(std::max<std::int64_t>(clamp_i64(*maxsize), 0));
  }
  Memo(const Memo&) = delete;
  Memo& operator=(const Memo&) = delete;

  template <class F>
  R operator()(F&& body, const std::type_identity_t<A>&... args) {
    if (limit_ == 0) {
      ++misses_;
      return body();
    }
    Key key(args...);
    const std::int64_t h = key_hash(key);
    if (auto* e = results_.find_hashed(key, h)) {
      ++hits_;
      if (limit_ == kUnlimited) return give(e->value);
      // Entries are kept from the least to the most recently used.
      Value value = results_.take(e);
      return give(results_.add_new(std::move(key), std::move(value), h).value);
    }
    ++misses_;
    if constexpr (std::is_void_v<R>) {
      body();
      store(std::move(key), h, None);
    } else {
      Value value = body();
      store(std::move(key), h, value);
      return value;
    }
  }

  Ref<CacheInfo> cache_info() const {
    const Any maxsize = limit_ == kUnlimited ? Any() : Any(Int(limit_));
    return make<CacheInfo>(hits_, misses_, maxsize, Int(results_.size()));
  }
  void cache_clear() {
    results_.clear();
    hits_ = misses_ = 0;
  }

 private:
  static constexpr std::size_t kUnlimited = static_cast<std::size_t>(-1);

  static R give(const Value& value) {
    if constexpr (!std::is_void_v<R>) return value;
  }
  void store(Key key, std::int64_t h, Value value) {
    if (limit_ != kUnlimited) {
      if (results_.find_hashed(key, h)) return;  // the body called itself with the same arguments
      if (results_.size() >= limit_) results_.take(results_.entries() + results_.first());
      results_.add_new(std::move(key), std::move(value), h);
    } else if (auto* e = results_.find_hashed(key, h)) {
      e->value = std::move(value);
    } else {
      results_.add_new(std::move(key), std::move(value), h);
    }
  }

  DictObj<Key, Value> results_;
  std::size_t limit_ = kUnlimited;
  std::int64_t hits_ = 0, misses_ = 0;
};

// ---- reduce ----------------------------------------------------------------
namespace detail {
template <class R, class F, class C>
R fold(F& function, C& items, R total) {
  typename C::value_type item{};
  while (items.step(item)) total = to_value<R>(call_function(function, total, item));
  return total;
}
}  // namespace detail
template <class R, class F, class X>
R reduce(F function, X&& iterable) {
  auto items = cursor(std::forward<X>(iterable));
  typename decltype(items)::value_type first{};
  if (!items.step(first)) throw_type_error("reduce() of empty iterable with no initial value");
  return detail::fold<R>(function, items, to_value<R>(std::move(first)));
}
template <class R, class F, class X, class I>
R reduce(F function, X&& iterable, I&& initial) {
  auto items = cursor(std::forward<X>(iterable));
  return detail::fold<R>(function, items, to_value<R>(std::forward<I>(initial)));
}

// ---- partial ---------------------------------------------------------------
template <class F, class... Bound>
auto partial(F function, Bound... bound) {
  return [function = std::move(function), ... bound = value_t<Bound>(std::move(bound))]<class... Rest>(Rest&&... rest) mutable
           requires std::invocable<F&, const value_t<Bound>&..., Rest...>
  { return function(std::as_const(bound)..., std::forward<Rest>(rest)...); };
}

// functools.partial when only a dynamic call can bind the arguments.
class Partial final : public Object {
 public:
  Partial(Any function, Args bound) : function_(std::move(function)), bound_(std::move(bound)) {}
  Str py_type_name() override { return "partial"; }
  Str py_repr() override {
    std::string out = "functools.partial(" + repr(function_).to_std();
    for (const Any& x : bound_.pos) out += ", " + repr(x).to_std();
    for (const auto& [name, x] : bound_.kw) out += ", " + name.to_std() + "=" + repr(x).to_std();
    return out + ")";
  }
  Any py_call(const Args& args) override {
    Args all = bound_;
    all.pos.insert(all.pos.end(), args.pos.begin(), args.pos.end());
    for (const auto& [name, value] : args.kw) {
      const auto same = std::find_if(all.kw.begin(), all.kw.end(), [&](const auto& kw) { return eq(kw.first, name); });
      if (same != all.kw.end()) {
        same->second = value;
      } else {
        all.kw.emplace_back(name, value);
      }
    }
    return function_.call_args(all);
  }
  Any py_getattr(std::string_view name) override {
    if (name == "func") return function_;
    if (name == "args") return Any(VTuple<Any>::make(List<Any>::make(items())));
    if (name == "keywords") return Any(keywords());
    return Object::py_getattr(name);
  }

 private:
  List<Any> items() const {
    auto out = List<Any>::make();
    for (const Any& x : bound_.pos) out.append(x);
    return out;
  }
  Dict<Any, Any> keywords() const {
    auto out = Dict<Any, Any>::make();
    for (const auto& [name, value] : bound_.kw) out.set(Any(name), value);
    return out;
  }

  Any function_;
  Args bound_;
};
template <class X>
Any partial_any_star(const Any& function, const Dict<Str, Any>& keywords, const X& args) {
  if (!callable(function)) throw_type_error("the first argument must be callable");
  Args bound;
  for (const Any& x : List<Any>::make(args)) bound.pos.push_back(x);
  if (keywords.get()) keywords.get()->each_entry([&](const auto& e) { bound.kw.emplace_back(e.key, e.value); });
  return Any(make<Partial>(function, std::move(bound)));
}
template <class... A>
Any partial_any(const Any& function, const Dict<Str, Any>& keywords, const A&... args) {
  return partial_any_star(function, keywords, VTuple<Any>::make(Tuple<value_t<A>...>(args...)));
}

// ---- lru_cache(f), called while the program runs ----------------------------
class CachedCall final : public Object {
 public:
  CachedCall(Any function, const OptInt& maxsize, bool typed) : function_(std::move(function)), typed_(typed), memo_(maxsize) {}
  Str py_type_name() override { return "functools._lru_cache_wrapper"; }
  Any py_call(const Args& args) override {
    return memo_([&] { return function_.call_args(args); }, key(args));
  }
  Any py_getattr(std::string_view name) override {
    if (name == "__wrapped__") return function_;
    if (name == "__name__" || name == "__qualname__" || name == "__doc__") return function_.getattr(name);
    return Object::py_getattr(name);
  }
  Any py_call_method(std::string_view name, const Args& args) override {
    if (name == "cache_info") return BoundArgs(name, args, {}, 0), Any(memo_.cache_info());
    if (name == "cache_clear") return BoundArgs(name, args, {}, 0), memo_.cache_clear(), Any();
    return Object::py_call_method(name, args);
  }

 private:
  struct KeywordMark final : Object {
    Str py_type_name() override { return "object"; }
  };
  Any key(const Args& args) const {
    if (!typed_ && args.kw.empty() && args.pos.size() == 1 && (args.pos[0].is_int() || args.pos[0].is_str())) return args.pos[0];
    static const Any mark{make<KeywordMark>()};               // f(1, "a", 2) is not f(1, a=2)
    auto parts = List<Any>::make();
    for (const Any& x : args.pos) parts.append(x);
    if (!args.kw.empty()) parts.append(mark);
    for (const auto& [name, x] : args.kw) parts.append(Any(name)), parts.append(x);
    if (typed_) {
      for (const Any& x : args.pos) parts.append(Any(type_name(x)));
      for (const auto& [name, x] : args.kw) parts.append(Any(type_name(x)));
    }
    return Any(VTuple<Any>::make(parts));
  }

  Any function_;
  bool typed_;
  Memo<Any(Any)> memo_;
};
class CacheMaker final : public Object {  // lru_cache(maxsize=10), which then takes the function
 public:
  CacheMaker(const OptInt& maxsize, bool typed) : maxsize_(maxsize), typed_(typed) {}
  Str py_type_name() override { return "function"; }
  Any py_call(const Args& args) override {
    const BoundArgs a("decorating_function", args, {"user_function"}, 1);
    return Any(make<CachedCall>(a[0], maxsize_, typed_));
  }

 private:
  OptInt maxsize_;
  bool typed_;
};
inline Any lru_cache(const Any& maxsize = Int(128), const Any& typed = false) {
  if (callable(maxsize)) return Any(make<CachedCall>(maxsize, Int(128), bool_(typed)));
  if (!is_none(maxsize) && !maxsize.is_int() && !maxsize.is_bool())
    throw_type_error("Expected first argument to be an integer, a callable, or None");
  return Any(make<CacheMaker>(is_none(maxsize) ? OptInt() : OptInt(cast<Int>(maxsize)), bool_(typed)));
}
inline Any cache(const Any& function) {
  if (!callable(function)) throw_type_error("the first argument must be callable");
  return Any(make<CachedCall>(function, OptInt(), false));
}

// ---- cmp_to_key ------------------------------------------------------------
// A value ordered by an old-style comparison function.
template <class T>
struct CmpKey {
  using py_value_tag = void;
  T value{};
  Func<Int(T, T)> compare;  // only the sign counts
};
#define PYRT_CMP_KEY(name, op) \
  template <class T>           \
  bool name(const CmpKey<T>& a, const CmpKey<T>& b) { return a.compare(a.value, b.value) op Int(0); }
PYRT_CMP_KEY(eq, ==)
PYRT_CMP_KEY(ne, !=)
PYRT_CMP_KEY(lt, <)
PYRT_CMP_KEY(le, <=)
PYRT_CMP_KEY(gt, >)
PYRT_CMP_KEY(ge, >=)
#undef PYRT_CMP_KEY

template <class T, class F>
auto cmp_to_key(F function) {
  const Func<Int(T, T)> compare([function = std::move(function)](T a, T b) mutable -> Int {
    const auto sign = call_function(function, std::move(a), std::move(b));
    return lt(sign, Int(0)) ? -1 : gt(sign, Int(0)) ? 1 : 0;
  });
  return [compare](const T& value) { return CmpKey<T>{value, compare}; };
}

}  // namespace py::functools

namespace py {
template <class T>
struct AnyTraits<functools::CmpKey<T>> {
  static Any box(const functools::CmpKey<T>&) { throw_type_error("a cmp_to_key() key cannot be stored in a dynamic value"); }
  static bool is(const Any&) { return false; }
  static functools::CmpKey<T> unbox(const Any& x) { throw_expected("functools.KeyWrapper", x); }
};
}  // namespace py
