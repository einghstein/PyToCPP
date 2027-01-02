// range(...), and the index arithmetic shared by every sequence.
#pragma once

#include "iter.hpp"

namespace py {

// ---- Indices ---------------------------------------------------------------
// The position of xs[i] in a sequence of n items, or -1 when out of range.
PYRT_INLINE std::int64_t wrap_index(std::int64_t i, std::int64_t n) noexcept {
  if (i < 0) i += n;
  return static_cast<std::uint64_t>(i) < static_cast<std::uint64_t>(n) ? i : -1;
}
PYRT_INLINE std::int64_t index_i64(const Int& i) noexcept {
#ifdef PYRT_BIGINT
  return clamp_i64(i);
#else
  return i.to_i64();
#endif
}
// list.index(x, start, stop) and friends clamp their bounds like this.
inline std::pair<std::int64_t, std::int64_t> index_bounds(const OptInt& start, const OptInt& stop, std::int64_t n) {
  const auto clip = [&](const Int& bound) {
    const std::int64_t v = index_i64(bound);
    return v < 0 ? std::max<std::int64_t>(v + n, 0) : std::min(v, n);
  };
  return {start.is_none() ? 0 : clip(*start), stop.is_none() ? n : clip(*stop)};
}

// ---- Plain ints ------------------------------------------------------------
// A variable whose values are all known to be small is an `int`.  This check never fails:
// it is there in case the translator is wrong, for C++ would go on with a wrong number.
inline int as_int(const Int& v) {
  if (v < Int(-2147483647) || v > Int(2147483647)) [[unlikely]] throw_overflow_error("PyToCPP: this variable should be a py::Int");
  return static_cast<int>(index_i64(v));
}

// ---- range -----------------------------------------------------------------
class Range {
 public:
  using value_type = Int;

  // Counts down the remaining items, so no comparison depends on the step.
  class iterator {
   public:
    using value_type = Int;
    iterator(std::int64_t value, std::int64_t step, std::uint64_t left) noexcept
        : value_(static_cast<std::uint64_t>(value)), step_(static_cast<std::uint64_t>(step)), left_(left) {}
    Int operator*() const noexcept { return Int(static_cast<std::int64_t>(value_)); }
    iterator& operator++() noexcept {
      value_ += step_;
      --left_;
      return *this;
    }
    friend bool operator!=(const iterator& it, IterEnd) noexcept { return it.left_ != 0; }

   private:
    std::uint64_t value_, step_, left_;
  };

  Range() noexcept = default;
  Range(Int start, Int stop, Int step) : start_(std::move(start)), stop_(std::move(stop)), step_(std::move(step)) {
    if (step_ == Int(0)) [[unlikely]] throw_value_error("range() arg 3 must not be zero");
  }

  const Int& start() const noexcept { return start_; }
  const Int& stop() const noexcept { return stop_; }
  const Int& step() const noexcept { return step_; }

  iterator begin() const { return iterator(to_position(start_), to_position(step_), count()); }
  IterEnd end() const noexcept { return {}; }

  // Bounds beyond 64 bits (only with --bigint) raise OverflowError.
  std::uint64_t count() const {
    const std::int64_t a = to_position(start_), b = to_position(stop_), s = to_position(step_);
    const auto ua = static_cast<std::uint64_t>(a), ub = static_cast<std::uint64_t>(b);
    if (s > 0) return a < b ? (ub - ua - 1) / static_cast<std::uint64_t>(s) + 1 : 0;
    return b < a ? (ua - ub - 1) / (0 - static_cast<std::uint64_t>(s)) + 1 : 0;
  }
  std::int64_t size() const {
    const std::uint64_t n = count();
    if (n > static_cast<std::uint64_t>(std::numeric_limits<std::int64_t>::max())) [[unlikely]]
      throw_overflow_error("Python int too large to convert to C ssize_t");
    return static_cast<std::int64_t>(n);
  }
  bool empty() const { return count() == 0; }

  Int operator[](const Int& i) const {
    const std::int64_t k = wrap_index(index_i64(i), size());
    if (k < 0) [[unlikely]] throw_index_error("range object index out of range");
    return start_ + step_ * Int(k);
  }
  Range slice(const OptInt& a = {}, const OptInt& b = {}, const OptInt& c = {}) const {
    const SliceRange s = resolve_slice(a, b, c, size());
    return Range(start_ + step_ * Int(s.start), start_ + step_ * Int(s.stop), step_ * Int(s.step));
  }
  bool contains(const Int& v) const {
    if (step_ > Int(0) ? (v < start_ || v >= stop_) : (v > start_ || v <= stop_)) return false;
    return mod(v - start_, step_) == Int(0);
  }
  template <class T>
  Int count(const T& v) const {
    return contains_item(v) ? 1 : 0;
  }
  template <class T>
  Int index(const T& v) const {
    if constexpr (std::convertible_to<T, Int>) {
      if (contains(v)) return floordiv(Int(v) - start_, step_);
      throw_value_error(std::string(repr(Int(v)).view()) + " is not in range");
    } else {
      std::int64_t i = 0;
      for (Int x : *this) {
        if (eq(x, v)) return i;
        ++i;
      }
      throw_value_error("sequence.index(x): x not in sequence");
    }
  }
  template <class T>
  bool contains_item(const T& v) const {
    if constexpr (std::convertible_to<T, Int>) {
      return contains(v);
    } else {
      for (Int x : *this) {
        if (eq(x, v)) return true;
      }
      return false;
    }
  }

  friend bool operator==(const Range& a, const Range& b) {
    const std::uint64_t n = a.count();
    if (n != b.count()) return false;
    if (n == 0) return true;
    return a.start_ == b.start_ && (n == 1 || a.step_ == b.step_);
  }

 private:
  static std::int64_t to_position(const Int& v) {
    if (!v.fits_i64()) [[unlikely]] throw_overflow_error("range() bounds beyond 64 bits are not supported");
    return v.to_i64();
  }

  Int start_ = 0, stop_ = 0, step_ = 1;
};

inline Range range(Int stop) { return Range(0, std::move(stop), 1); }
inline Range range() { throw_type_error("range expected at least 1 argument, got 0"); }
template <class... More>
Range range(const Int&, const Int&, const Int&, const Int&, const More&...) {
  throw_type_error("range expected at most 3 arguments, got " + std::to_string(4 + sizeof...(More)));
}
inline Range range(Int start, Int stop, Int step = 1) {
  return Range(std::move(start), std::move(stop), std::move(step));
}

inline bool eq(const Range& a, const Range& b) { return a == b; }
inline Int len(const Range& r) { return r.size(); }
inline bool truthy(const Range& r) { return !r.empty(); }
template <class X>
Range range_star(const X& xs) {     // range(*xs)
  std::vector<Int> items;
  for (const auto& x : xs) items.push_back(to_index(x));
  if (items.empty()) return range();
  if (items.size() > 3) throw_type_error("range expected at most 3 arguments, got " + std::to_string(items.size()));
  return items.size() == 1 ? range(items[0]) : range(items[0], items[1], items.size() == 3 ? items[2] : Int(1));
}
inline Str type_name(const Range&) { return Str("range"); }
Str repr(const Range& r);
Int hash(const Range& r);
template <class T>
bool contains(const Range& r, const T& item) {
  return r.contains_item(item);
}
inline Int index(const Range& r, const Int& i) { return r[i]; }

// What `for i in range(a, b, step)` goes over when i is an int.
class Ints {
 public:
  using value_type = int;
  explicit Ints(Range r) : range_(std::move(r)) {}
  class iterator {
   public:
    using value_type = int;
    explicit iterator(Range::iterator it) noexcept : it_(it) {}
    int operator*() const { return as_int(*it_); }
    iterator& operator++() noexcept { return ++it_, *this; }
    friend bool operator!=(const iterator& it, IterEnd end) noexcept { return it.it_ != end; }

   private:
    Range::iterator it_;
  };
  iterator begin() const { return iterator(range_.begin()); }
  IterEnd end() const noexcept { return {}; }

 private:
  Range range_;
};
inline Ints ints(Range r) { return Ints(std::move(r)); }
inline Ints ints(Int stop) { return Ints(Range(Int(0), std::move(stop), Int(1))); }
inline Ints ints(Int start, Int stop, Int step = Int(1)) {
  return Ints(Range(std::move(start), std::move(stop), std::move(step)));
}

// A range inside py::Any.
class RangeObj final : public Object {
 public:
  explicit RangeObj(Range r) : value(std::move(r)) {}
  const Range value;

  Str py_type_name() override;
  Ref<Object> py_copy(CopyMemo*) override { return Ref<Object>(this); }  // it cannot change
  Str py_repr() override;
  bool py_bool() override;
  Int py_len() override;
  Int py_hash() override;
  bool py_eq(const Any& other) override;
  bool py_contains(const Any& item) override;
  Any py_getitem(const Any& key) override;
  Iter<Any> py_iter() override;
  Any py_call_method(std::string_view name, const Args& args) override;
  Any py_getattr(std::string_view name) override;
};

template <>
struct AnyTraits<Range> {
  static Any box(const Range& r) { return Any(static_cast<Object*>(Ref<RangeObj>(new RangeObj(r)).get())); }
  static bool is(const Any& x) { return dynamic_cast<RangeObj*>(x.object()) != nullptr; }
  static Range unbox(const Any& x) {
    auto* p = dynamic_cast<RangeObj*>(x.object());
    if (!p) throw_expected("range", x);
    return p->value;
  }
};

}  // namespace py
