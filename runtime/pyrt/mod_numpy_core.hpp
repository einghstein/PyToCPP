// numpy, part 1: element types, arrays and views, broadcasting, indexing and printing.
//
// `ndarray` is also what numpy calls a scalar (np.float64(1.5), a[0], a.sum()): an array without
// dimensions whose flag `scalar` is set.  So one C++ type covers every result, and what differs
// (repr, hash, float(x), isinstance) looks at the flag.
#pragma once

#include <array>
#include <charconv>
#include <cmath>
#include <cstring>
#include <limits>
#include <memory>

// numpy's larger functions are compiled once and kept (pytocpp/build.py): a program is then compiled
// with PYRT_NUMPY_OBJECT=0 and only sees their declarations, and 1 to 4 are the parts of that object.
// Without the macro everything is in the headers, as in the rest of the runtime.
#ifdef PYRT_NUMPY_OBJECT
#define PYRT_NP
#else
#define PYRT_NP inline
#endif

namespace py::numpy {

enum class Kind : std::uint8_t { Bool, I8, I16, I32, I64, U8, U16, U32, U64, F32, F64 };
inline constexpr int kKinds = 11;
inline constexpr int kMaxDims = 8;

// f(T()) with the C++ type of the kind.
template <class F>
decltype(auto) visit(Kind k, F&& f) {
  switch (k) {
    case Kind::Bool: return f(bool());
    case Kind::I8: return f(std::int8_t());
    case Kind::I16: return f(std::int16_t());
    case Kind::I32: return f(std::int32_t());
    case Kind::I64: return f(std::int64_t());
    case Kind::U8: return f(std::uint8_t());
    case Kind::U16: return f(std::uint16_t());
    case Kind::U32: return f(std::uint32_t());
    case Kind::U64: return f(std::uint64_t());
    case Kind::F32: return f(float());
    case Kind::F64: break;
  }
  return f(double());
}
template <class T>
inline constexpr Kind kind_of = std::same_as<T, bool> ? Kind::Bool : std::same_as<T, float> ? Kind::F32
    : std::same_as<T, double> ? Kind::F64
    : static_cast<Kind>((std::is_signed_v<T> ? 1 : 5) + (sizeof(T) == 1 ? 0 : sizeof(T) == 2 ? 1 : sizeof(T) == 4 ? 2 : 3));

inline bool is_float(Kind k) { return k >= Kind::F32; }
inline bool is_unsigned(Kind k) { return k >= Kind::U8 && k <= Kind::U64; }
inline bool is_signed(Kind k) { return k >= Kind::I8 && k <= Kind::I64; }
inline bool is_integer(Kind k) { return k >= Kind::I8 && k <= Kind::U64; }
inline std::int64_t size_of(Kind k) {
  static constexpr std::int64_t kSizes[] = {1, 1, 2, 4, 8, 1, 2, 4, 8, 4, 8};
  return kSizes[static_cast<int>(k)];
}
PYRT_NP const char* name_of(Kind k);

template <class E = ValueError>
[[noreturn, gnu::cold]] void fail(const std::string& message) { throw_error<E>(message); }
// A list of any element type: a list[int] that is used elsewhere too stays one when it becomes an Any.
inline bool is_plain_list(const Any& x) { return x.object() && (x.object()->py_type_name() == "list" || x.object()->py_container() == "list"); }

// A shape or the strides (in bytes) of an array.
struct Dims {
  int n = 0;
  std::int64_t v[kMaxDims];

  Dims() = default;
  Dims(std::initializer_list<std::int64_t> values) {
    for (std::int64_t x : values) push(x);
  }
  void push(std::int64_t x) {
    if (n == kMaxDims) fail("PyToCPP: arrays with more than 8 dimensions are not supported");
    v[n++] = x;
  }
  void insert(int at, std::int64_t x) {
    push(0);
    for (int i = n - 1; i > at; --i) v[i] = v[i - 1];
    v[at] = x;
  }
  void erase(int at) {
    for (int i = at; i + 1 < n; ++i) v[i] = v[i + 1];
    --n;
  }
  std::int64_t& operator[](int i) { return v[i]; }
  std::int64_t operator[](int i) const { return v[i]; }
  std::int64_t product() const {
    std::int64_t p = 1;
    for (int i = 0; i < n; ++i) p *= v[i];
    return p;
  }
  bool operator==(const Dims& o) const { return n == o.n && std::equal(v, v + n, o.v); }
  std::string text() const {                                // (2, 3)
    std::string s = "(";
    for (int i = 0; i < n; ++i) s += (i ? ", " : "") + std::to_string(v[i]);
    return s + (n == 1 ? ",)" : ")");
  }
  std::string joined() const {                              // (2,3), as in messages about broadcasting
    std::string s = "(";
    for (int i = 0; i < n; ++i) s += (i ? "," : "") + std::to_string(v[i]);
    return s + (n == 1 ? ",)" : ")");
  }
};

// The number `v` as a T, as numpy's casts give it on x86-64.
template <class T, class S>
T cast_number(S v) {
  if constexpr (std::same_as<T, bool>) return v != S(0);
  else if constexpr (std::is_floating_point_v<S> && std::is_integral_v<T>) {
    constexpr double kTop = 9223372036854775808.0;
    if constexpr (std::same_as<T, std::uint64_t>)
      if (v >= kTop) return v < 2 * kTop ? static_cast<T>(v) : T(0);
    if constexpr (sizeof(T) <= 4 && !std::same_as<T, std::uint32_t>) {
      if (!(v > -2147483649.0 && v < 2147483648.0)) return static_cast<T>(std::numeric_limits<std::int32_t>::min());
      return static_cast<T>(static_cast<std::int32_t>(v));
    }
    if (!(v >= -kTop && v < kTop)) return static_cast<T>(std::numeric_limits<std::int64_t>::min());
    return static_cast<T>(static_cast<std::int64_t>(v));
  } else return static_cast<T>(v);
}

// The classes have a namespace of their own, so that a plain `max(a, b)` or `add(a, b)` of the
// runtime does not find numpy's function of that name because `a` is an array.
namespace types {
class dtype;
class ScalarType;
class ndarray;
}  // namespace types
using types::dtype, types::ScalarType, types::ndarray;
using Array = Ref<ndarray>;

namespace types {
class dtype final : public Object {
 public:
  Kind kind;
  explicit dtype(Kind k) : kind(k) {}
  static Ref<dtype> of(Kind k) {
    static thread_local Ref<dtype> all[kKinds];
    Ref<dtype>& d = all[static_cast<int>(k)];
    if (!d.get()) d = Ref<dtype>(new dtype(k));
    return d;
  }
  Str name() const { return name_of(kind); }
  Int itemsize() const { return size_of(kind); }
  Str kind_letter() const { return kind == Kind::Bool ? "b" : is_float(kind) ? "f" : is_unsigned(kind) ? "u" : "i"; }
  Str char_() const { return std::string(1, "?bhilBHILfd"[static_cast<int>(kind)]); }
  Str str_() const {
    return std::string(size_of(kind) == 1 ? "|" : "<") + kind_letter().to_std() + std::to_string(size_of(kind));
  }
  Ref<ScalarType> type() const;
  Str py_type_name() override { return "dtype"; }
  std::string_view py_module() override { return "numpy"; }
  Str py_str() override { return name(); }
  Str py_repr() override { return std::string("dtype('") + name_of(kind) + "')"; }
  Int py_hash() override { return static_cast<int>(kind) + 1000003; }
  bool py_eq(const Any& other) override;
  Any py_getattr(std::string_view attribute) override {
    if (attribute == "name") return name();
    if (attribute == "itemsize") return itemsize();
    if (attribute == "kind") return kind_letter();
    if (attribute == "char") return char_();
    return Object::py_getattr(attribute);
  }
};

// np.float64, np.int32 and the abstract np.floating, np.integer...: `mask` has a bit for each kind in it.
class ScalarType final : public Object {
 public:
  const char* name;
  unsigned mask;
  const ClassTag* tag;
  ScalarType(const char* name, unsigned mask, const ClassTag* tag) : name(name), mask(mask), tag(tag) {}
  template <unsigned Mask>
  static const ClassTag* tag_of();                          // for isinstance(x, np.integer)
  const ClassTag* py_class() override { return tag; }
  static Ref<ScalarType> of(Kind k) {
    static thread_local Ref<ScalarType> all[kKinds];
    Ref<ScalarType>& t = all[static_cast<int>(k)];
    if (!t.get()) t = visit(k, [&](auto v) { return Ref<ScalarType>(new ScalarType(name_of(k), 1u << static_cast<int>(k), tag_of<1u << static_cast<int>(kind_of<decltype(v)>)>())); });
    return t;
  }
  bool concrete() const { return std::has_single_bit(mask); }
  Kind kind() const {
    if (!concrete()) fail<TypeError>(std::string("Converting 'np.") + name + "' to a dtype is not allowed");
    return static_cast<Kind>(std::countr_zero(mask));
  }
  template <class X>
  Array __call__(const X& x) const;
  Array __call__() const;
  Any py_call(const Args& args) override;
  Str __name__() const { return name; }
  Str py_type_name() override { return "type"; }
  Str py_repr() override { return std::string("<class 'numpy.") + name + "'>"; }
  Int py_hash() override { return mask; }
  bool py_eq(const Any& other) override {
    auto* t = detail::object_cast<ScalarType>(other.object());
    return t && t->mask == mask;
  }
  Any py_getattr(std::string_view attribute) override {
    return attribute == "__name__" ? Any(__name__()) : Object::py_getattr(attribute);
  }
};
}  // namespace types

class Rest final : public Object {                          // `...` in an index
 public:
  Str py_type_name() override { return "ellipsis"; }
  Str py_repr() override { return "Ellipsis"; }
};
inline Any rest() { return Any(Ref<Rest>(new Rest)); }
inline constexpr NoneType newaxis{};
inline Ref<ScalarType> dtype::type() const { return ScalarType::of(kind); }

namespace core {
// The kind that a dtype argument stands for: np.int32, "float32", float, a.dtype...
PYRT_NP bool read_kind(const Any& x, Kind& k);
PYRT_NP Kind to_kind(const Any& x);
}  // namespace core

namespace types {
class ndarray final : public Object {
 public:
  Kind kind = Kind::F64;
  bool scalar = false;
  bool writeable = true;
  char* p = nullptr;                                        // the first element
  Dims shape_, strides;
  Array base;                                               // whose memory a view shows
  std::unique_ptr<char[]> memory;
  alignas(8) char own[8];                                   // the element of a scalar

  ndarray() = default;

  // New memory in C order, not filled.
  static Array make(Kind kind, const Dims& shape) {
    Array out(new ndarray);
    ndarray& a = *out;
    a.kind = kind;
    a.shape_ = shape;
    std::int64_t step = size_of(kind);
    a.strides.n = shape.n;
    std::int64_t count = 1;
    for (int i = shape.n - 1; i >= 0; --i) {
      a.strides[i] = step;
      if (shape[i] < 0) fail("negative dimensions are not allowed");
      if (__builtin_mul_overflow(count, shape[i], &count) || __builtin_mul_overflow(step, std::max<std::int64_t>(shape[i], 1), &step))
        fail("array is too big; `arr.size * arr.dtype.itemsize` is larger than the maximum possible size.");
    }
    if (shape.n == 0) a.p = a.own;
    else {
      a.memory = std::make_unique_for_overwrite<char[]>(static_cast<std::size_t>(std::max<std::int64_t>(count, 1) * size_of(kind)));
      a.p = a.memory.get();
    }
    return out;
  }
  static Array zeros(Kind kind, const Dims& shape) {
    Array out = make(kind, shape);
    if (std::int64_t n = shape.product()) std::memset(out->p, 0, static_cast<std::size_t>(n * size_of(kind)));
    return out;
  }
  template <class T>
  static Array number(T v, bool scalar = true) {
    Array out(new ndarray);
    out->kind = kind_of<T>;
    out->scalar = scalar;
    out->p = out->own;
    std::memcpy(out->own, &v, sizeof v);
    return out;
  }
  static Array number(Kind k, double v) {
    return visit(k, [&](auto t) { return number(cast_number<decltype(t)>(v)); });
  }
  // The same elements in another shape or order; `at` is where the first one is.
  Array view(char* at, const Dims& shape, const Dims& steps) {
    Array out(new ndarray);
    out->kind = kind;
    out->writeable = writeable;
    out->base = base.get() ? base : Array(this);
    out->shape_ = shape;
    out->strides = steps;
    out->p = at;
    return out;
  }

  int ndim() const { return shape_.n; }
  std::int64_t count() const { return shape_.product(); }
  template <class T>
  T& at() const { return *reinterpret_cast<T*>(p); }
  bool contiguous() const {
    std::int64_t step = size_of(kind);
    for (int i = shape_.n - 1; i >= 0; --i) {
      if (shape_[i] == 0) return true;
      if (shape_[i] != 1 && strides[i] != step) return false;
      step *= shape_[i];
    }
    return true;
  }
  // The only element, as a Python number.
  Any item_at(const char* q) const {
    return visit(kind, [&](auto t) -> Any {
      using T = decltype(t);
      T v;
      std::memcpy(&v, q, sizeof v);
      if constexpr (std::same_as<T, bool>) return Any(v);
      else if constexpr (std::is_floating_point_v<T>) return Any(static_cast<double>(v));
      else if constexpr (std::same_as<T, std::uint64_t>) {
        if (v > static_cast<std::uint64_t>(std::numeric_limits<std::int64_t>::max()))
          return Any(int_(Str(std::to_string(v))));         // OverflowError without --bigint
        return Any(Int(static_cast<std::int64_t>(v)));
      } else return Any(Int(static_cast<std::int64_t>(v)));
    });
  }
  Array element(char* q) const {                            // a[i]: a scalar
    Array out(new ndarray);
    out->kind = kind;
    out->scalar = true;
    out->p = out->own;
    std::memcpy(out->own, q, static_cast<std::size_t>(size_of(kind)));
    return out;
  }
  Array scalar_if_0d() {
    if (shape_.n == 0) scalar = true;
    return Array(this);
  }
  const char* the_one(const char* what) const {
    if (count() != 1) fail<TypeError>(std::string("only ") + (std::string_view(what) == "index" ? "integer scalar" : "length-1") +
                                      " arrays can be converted to " + (std::string_view(what) == "index" ? "a scalar index" : "Python scalars"));
    return p;
  }

  // ---- attributes
  VTuple<Int> shape() const {
    Buffer<Int> items;
    for (int i = 0; i < shape_.n; ++i) items.push_back(Int(shape_[i]));
    return VTuple<Int>::adopt(std::move(items));
  }
  template <class S>
  void set_shape(const S& s);
  Int ndim_() const { return shape_.n; }
  Int size() const { return count(); }
  Int itemsize() const { return size_of(kind); }
  Int nbytes() const { return count() * size_of(kind); }
  Ref<dtype> dtype_() const { return dtype::of(kind); }
  VTuple<Int> strides_() const;
  Array mT_() const;
  Array T() const {
    Dims s, t;
    for (int i = shape_.n - 1; i >= 0; --i) s.push(shape_[i]), t.push(strides[i]);
    return const_cast<ndarray*>(this)->view(p, s, t);
  }
  Array flat();

  // ---- the dynamic protocol
  Str py_type_name() override { return scalar ? name_of(kind) : "ndarray"; }
  Str py_error_name() override { return "numpy." + py_type_name().to_std(); }
  std::string_view py_module() override { return "numpy"; }
  Str py_repr() override;
  Str py_str() override;
  Str py_format(const Str& spec) override;
  bool py_bool() override;
  Int py_len() override {
    if (shape_.n == 0) {
      if (scalar) fail<TypeError>(std::string("object of type 'numpy.") + name_of(kind) + "' has no len()");
      fail<TypeError>("len() of unsized object");
    }
    return shape_[0];
  }
  Int py_hash() override {
    if (!scalar) fail<TypeError>("unhashable type: 'numpy.ndarray'");
    return hash(item_at(p));
  }
  bool py_eq(const Any& other) override;
  bool py_lt(const Any& other) override;
  bool py_le(const Any& other) override;
  bool py_gt(const Any& other) override;
  bool py_ge(const Any& other) override;
  bool py_contains(const Any& item) override;
  Any py_getitem(const Any& key) override;
  void py_setitem(const Any& key, const Any& value) override;
  Iter<Any> py_iter() override;
  Any py_call_method(std::string_view name, const Args& args) override;
  Any py_getattr(std::string_view name) override;
  bool py_hasattr(std::string_view name) override;
  bool py_binop(BinOp op, const Any& other, bool reflected, Any& result) override;
  bool py_ibinop(BinOp op, const Any& other, Any& result) override;
  bool py_unary(UnaryOp op, Any& result) override;
  Int py_int() override {
    if (kind == Kind::I64 && shape_.n == 0) return at<std::int64_t>();
    return int_(item_at(the_one("number")));
  }
  double py_float() override { return kind == Kind::F64 && shape_.n == 0 ? at<double>() : float_(item_at(the_one("number"))); }
  bool py_index(Int& i) override {
    if (kind == Kind::Bool || is_float(kind)) {
      if (scalar) return false;
      fail<TypeError>("only integer scalar arrays can be converted to a scalar index");
    }
    return i = item_at(the_one("index")).as_int(), true;
  }
  Ref<Object> py_copy(CopyMemo*) override { return Ref<Object>(copy().get()); }

  // ---- methods: mod_numpy_ops.hpp and mod_numpy.hpp
  Array copy() const { return astype(kind); }
  Array astype(Kind to) const;
  Array astype_(const Any& type, const Any& copy = true) const;
  Any tolist() const { return list_at(p, 0); }
  Bytes tobytes() const {
    const Array a = copy();
    return Bytes(std::string(a->p, static_cast<std::size_t>(a->count() * size_of(kind))));
  }
  Any list_at(const char* q, int axis) const {
    if (axis == shape_.n) return item_at(q);
    List<Any> out = List<Any>::make();
    for (std::int64_t i = 0; i < shape_[axis]; ++i) out.append(list_at(q + i * strides[axis], axis + 1));
    return Any(out);
  }
  template <class... I>
  Any item(const I&... index) const;
  template <class K, class V>
  void set(const K& key, const V& value);
  template <class V>
  void fill(const V& value);
  template <class... S>
  Array reshape(const S&... shape) const;
  Array reshaped(Dims want) const;
  Array ravel() const { return reshaped({-1}); }
  Array flatten() const { return copy()->reshaped({-1}); }
  template <class... S>
  Array reshape_order(const Str& order, const S&... shape) const;
  Array ravel_order(const Str& order) const;
  Array flatten_order(const Str& order) const;
  void setflags(bool write) { writeable = write; }
  Array squeeze(const Any& axis = None) const;
  template <class... S>
  Array transpose(const S&... axes) const;
  Array swapaxes(const Int& a, const Int& b) const;
  Array sum(const Any& axis = None, const Any& type = None, bool keepdims = false) const;
  Array prod(const Any& axis = None, const Any& type = None, bool keepdims = false) const;
  Array max(const Any& axis = None, bool keepdims = false) const;
  Array min(const Any& axis = None, bool keepdims = false) const;
  Array ptp(const Any& axis = None, bool keepdims = false) const;
  Array mean(const Any& axis = None, const Any& type = None, bool keepdims = false) const;
  Array var(const Any& axis = None, const Any& type = None, double ddof = 0, bool keepdims = false) const;
  Array std(const Any& axis = None, const Any& type = None, double ddof = 0, bool keepdims = false) const;
  Array all(const Any& axis = None, bool keepdims = false) const;
  Array any(const Any& axis = None, bool keepdims = false) const;
  Array argmax(const Any& axis = None, bool keepdims = false) const;
  Array argmin(const Any& axis = None, bool keepdims = false) const;
  Array cumsum(const Any& axis = None, const Any& type = None) const;
  Array cumprod(const Any& axis = None, const Any& type = None) const;
  void sort(const Int& axis = -1, const Any& kind = None);
  Array argsort(const Any& axis = -1, const Any& kind = None) const;
  Array clip(const Any& low = None, const Any& high = None) const;
  Array round(const Int& decimals = 0) const;
  Array absolute_() const;                                  // abs(a), round(a), divmod(a, b)
  Int round_() const;
  Array round_(const Int& digits) const;
  template <class X>
  Tuple<Array, Array> divmod_(const X& other) const;
  Array repeat(const Any& times, const Any& axis = None) const;
  Array diagonal(const Int& offset = 0) const;
  Array trace(const Int& offset = 0) const;
  Tuple<Array> nonzero1() const;
  VTuple<Array> nonzero() const;
  Array take(const Any& indices, const Any& axis = None) const;
  Array searchsorted(const Any& v, const Str& side = "left") const;
  bool is_integer() const { return !is_float(kind) || (std::isfinite(py_float_()) && std::floor(py_float_()) == py_float_()); }
  double py_float_() const { return const_cast<ndarray*>(this)->py_float(); }

  // `for row in a`
  struct Cursor {
    using value_type = Array;
    Array a;
    std::int64_t i = 0;
    bool step(Array& out) {
      if (i >= a->shape_[0]) return false;
      out = a->row(i++);
      return true;
    }
  };
  Cursor py_cursor() {
    if (shape_.n == 0)
      fail<TypeError>(scalar ? std::string("'numpy.") + name_of(kind) + "' object is not iterable" : "iteration over a 0-d array");
    return {Array(this)};
  }
  Array row(std::int64_t i) {
    char* at = p + i * strides[0];
    if (shape_.n == 1) return element(at);
    Dims s = shape_, t = strides;
    s.erase(0), t.erase(0);
    return view(at, s, t);
  }
};

}  // namespace types

// ---- Loops ----------------------------------------------------------------------------------
// inner(pointers, steps, n) for every line of N arrays that have the same shape.  Axes that lie
// behind each other in memory become one.  With `sorted`, the axis with the smallest step of the
// last array comes last, which is the order in which numpy adds.
template <int N>
using Line = void (*)(void* inner, const std::array<char*, N>& at, const std::array<std::int64_t, N>& by, std::int64_t n);
template <int N>
void every_line(const Dims& shape, const std::array<const Dims*, N>& steps, std::array<char*, N> at, Line<N> call, void* inner, bool sorted) {
  int axes[kMaxDims], n = 0;
  for (int i = 0; i < shape.n; ++i) {
    if (shape[i] == 0) return;
    if (shape[i] != 1) axes[n++] = i;
  }
  if (sorted)
    std::stable_sort(axes, axes + n, [&](int a, int b) { return std::abs((*steps[N - 1])[a]) > std::abs((*steps[N - 1])[b]); });
  std::int64_t size[kMaxDims], step[kMaxDims][N];
  int m = 0;
  for (int i = 0; i < n; ++i) {
    const std::int64_t len = shape[axes[i]];
    bool joins = m > 0;
    for (int k = 0; joins && k < N; ++k) joins = step[m - 1][k] == (*steps[k])[axes[i]] * len;
    if (joins) {
      size[m - 1] *= len;
      for (int k = 0; k < N; ++k) step[m - 1][k] = (*steps[k])[axes[i]];
    } else {
      size[m] = len;
      for (int k = 0; k < N; ++k) step[m][k] = (*steps[k])[axes[i]];
      ++m;
    }
  }
  if (m == 0) {
    std::array<std::int64_t, N> none{};
    return call(inner, at, none, 1);
  }
  std::array<std::int64_t, N> last;
  for (int k = 0; k < N; ++k) last[k] = step[m - 1][k];
  std::int64_t index[kMaxDims] = {};
  while (true) {
    call(inner, at, last, size[m - 1]);
    int d = m - 2;
    for (; d >= 0; --d) {
      for (int k = 0; k < N; ++k) at[k] += step[d][k];
      if (++index[d] < size[d]) break;
      for (int k = 0; k < N; ++k) at[k] -= step[d][k] * size[d];
      index[d] = 0;
    }
    if (d < 0) return;
  }
}
template <int N, class F>
void loop(const Dims& shape, std::array<const Dims*, N> steps, std::array<char*, N> at, F&& inner, bool sorted = false) {
  using G = std::remove_reference_t<F>;                     // the way through the axes is compiled once for all functions
  every_line<N>(shape, steps, at, [](void* f, const std::array<char*, N>& p, const std::array<std::int64_t, N>& by, std::int64_t n) { (*static_cast<G*>(f))(p, by, n); },
                const_cast<void*>(static_cast<const void*>(&inner)), sorted);
}

template <unsigned Mask>
const ClassTag* ScalarType::tag_of() {
  static constexpr auto among = [](const Any& x) {
    auto* a = detail::object_cast<ndarray>(x.object());
    return a && a->scalar && (Mask >> static_cast<int>(a->kind) & 1);
  };
  static const ClassTag tag{among, among, [] { return false; }, [](std::string_view, Any&) { return false; }};
  return &tag;
}
inline bool is_array(const Any& x) {
  auto* a = detail::object_cast<ndarray>(x.object());
  return a && !a->scalar;
}
inline bool is_whole(const Any& x) {                        // a numpy integer, not an array
  auto* a = detail::object_cast<ndarray>(x.object());
  return a && a->scalar && !is_float(a->kind) && a->kind != Kind::Bool;
}
inline bool is_python_float(const Any& x) {                 // isinstance(x, float)
  auto* a = detail::object_cast<ndarray>(x.object());
  return a ? a->scalar && a->kind == Kind::F64 : x.is_float();
}

inline Int index_of(const Array& a) { return to_index(Any(a)); }


// The shape that two arrays have together, and the steps of one array in it.
PYRT_NP Dims broadcast(const Dims& a, const Dims& b);
PYRT_NP Dims steps_in(const ndarray& a, const Dims& shape);
PYRT_NP Array broadcast_to(const Array& a, const Dims& shape);

// ---- What can become an array ------------------------------------------------------------------
namespace core {
struct Found {                                              // the shape and type of nested lists
  Dims shape;
  int kind = -1;
  bool closed = false;                                      // a number was seen: no deeper levels
};
PYRT_NP Kind joined_kind(Kind a, Kind b);
template <class X>
inline constexpr bool is_array = std::same_as<X, Array>;

[[noreturn, gnu::cold]] inline void ragged(const Dims& seen, std::size_t depth) {
  Dims known = seen;
  known.n = static_cast<int>(depth);
  fail("setting an array element with a sequence. The requested array has an inhomogeneous shape after " + std::to_string(depth) +
       " dimensions. The detected shape was " + known.text() + " + inhomogeneous part.");
}
PYRT_NP void saw(Found& f, int depth, Kind k);
PYRT_NP void saw_length(Found& f, int depth, std::int64_t n);
template <class X>
void look(const X& x, int depth, Found& f);
template <class X>
void put(const X& x, Kind k, char*& at);

template <class X>
concept Sequence = !Number<X> && !StrLike<X> && !std::same_as<X, Any> && !is_array<X> && requires(const X& x) { x.begin(); };
template <class X>
inline constexpr bool is_fixed_tuple = false;
template <class... T>
inline constexpr bool is_fixed_tuple<Tuple<T...>> = true;
template <class X>
inline constexpr std::size_t tuple_length = 0;
template <class... T>
inline constexpr std::size_t tuple_length<Tuple<T...>> = sizeof...(T);
template <std::size_t I, class X>
using ItemOf = std::remove_cvref_t<decltype(py::get<I>(std::declval<const X&>()))>;
template <class X, class F>
void each_item(const X& x, F f) {
  [&]<std::size_t... I>(std::index_sequence<I...>) { (f(py::get<I>(x)), ...); }(std::make_index_sequence<tuple_length<X>>());
}

inline void look_array(const ndarray& a, int depth, Found& f) {
  for (int i = 0; i < a.shape_.n; ++i) saw_length(f, depth + i, a.shape_[i]);
  saw(f, depth + a.shape_.n, a.kind);
}
PYRT_NP void look_any(const Any& x, int depth, Found& f);
template <class X>
void look(const X& x, int depth, Found& f) {
  if constexpr (std::same_as<X, bool>) saw(f, depth, Kind::Bool);
  else if constexpr (IntLike<X>) saw(f, depth, Kind::I64);
  else if constexpr (Number<X>) saw(f, depth, Kind::F64);
  else if constexpr (is_array<X>) look_array(*x, depth, f);
  else if constexpr (is_fixed_tuple<X>) {
    saw_length(f, depth, static_cast<std::int64_t>(tuple_length<X>));
    each_item(x, [&](const auto& item) { look(item, depth + 1, f); });
  } else if constexpr (Sequence<X>) {
    if constexpr (requires { x.size(); }) saw_length(f, depth, static_cast<std::int64_t>(x.size()));
    else saw_length(f, depth, len(x).to_i64());
    for (const auto& item : x) look(item, depth + 1, f);
  } else look_any(Any(x), depth, f);
}
template <class T>
T checked(std::int64_t v) {                                 // NumPy 2: no silent wrapping of Python ints
  if constexpr (std::is_integral_v<T> && !std::same_as<T, bool>)
    if (!std::in_range<T>(v)) fail<OverflowError>("Python integer " + std::to_string(v) + " out of bounds for " + name_of(kind_of<T>));
  return cast_number<T>(v);
}
PYRT_NP void put_array(const ndarray& a, Kind k, char*& at);
template <class S>
void put_number(S v, Kind k, char*& at) {
  visit(k, [&](auto t) {
    using T = decltype(t);
    T out;
    if constexpr (std::same_as<S, std::int64_t>) out = checked<T>(v);
    else {
      if constexpr (std::is_floating_point_v<S> && std::is_integral_v<T> && !std::same_as<T, bool>) {
        if (std::isnan(v)) fail("cannot convert float NaN to integer");
        if (std::isinf(v)) fail<OverflowError>("cannot convert float infinity to integer");
        out = checked<T>(static_cast<std::int64_t>(v));
      } else out = cast_number<T>(v);
    }
    std::memcpy(at, &out, sizeof out);
    at += sizeof out;
  });
}
PYRT_NP void put_any(const Any& x, Kind k, char*& at);
template <class X>
void put(const X& x, Kind k, char*& at) {
  if constexpr (IntLike<X>) {
    if constexpr (std::integral<X>) put_number(static_cast<std::int64_t>(x), k, at);
    else put_number(x.to_i64(), k, at);
  } else if constexpr (Number<X>) put_number(static_cast<double>(x), k, at);
  else if constexpr (is_array<X>) put_array(*x, k, at);
  else if constexpr (is_fixed_tuple<X>) each_item(x, [&](const auto& item) { put(item, k, at); });
  else if constexpr (Sequence<X>) {
    for (const auto& item : x) put(item, k, at);
  } else put_any(Any(x), k, at);
}
}  // namespace core

// np.array(x): always a new array.  np.asarray(x): x itself if it is one already.
template <class X>
Array array_of(const X& x, const Any& type = None) {
  if constexpr (std::same_as<X, Array>) {
    Array out = x->astype(type.is_none() ? x->kind : core::to_kind(type));
    out->scalar = false;
    return out;
  } else {
    core::Found f;
    core::look(x, 0, f);
    const Kind k = !type.is_none() ? core::to_kind(type) : f.kind < 0 ? Kind::F64 : static_cast<Kind>(f.kind);
    Array out = ndarray::make(k, f.shape);
    char* at = out->p;
    if (out->count()) core::put(x, k, at);
    return out;
  }
}
template <class X>
Array asarray_of(const X& x) {
  if constexpr (std::same_as<X, Array>) return x;
  else {
    if constexpr (std::same_as<X, Any>)
      if (auto* a = detail::object_cast<ndarray>(x.object())) return Array(a);
    return array_of(x);
  }
}

// A shape: 3, (2, 3), [2, 3] or an array.
template <class X>
void read_dims(const X& x, Dims& out) {
  if constexpr (IntLike<X>) {
    if constexpr (std::integral<X>) out.push(x);
    else out.push(x.to_i64());
  } else if constexpr (core::is_fixed_tuple<X>) core::each_item(x, [&](const auto& item) { read_dims(item, out); });
  else {
    const Any boxed(x);
    if (boxed.is_int() || boxed.is_bool()) return out.push(boxed.as_int().to_i64());
    if (auto* a = detail::object_cast<ndarray>(boxed.object()); a && a->shape_.n == 0) {
      Int i;
      if (a->py_index(i)) return out.push(i.to_i64());
    } else if (boxed.object()) {
      for (Any item : boxed) read_dims(item, out);
      return;
    }
    fail<TypeError>("'" + type_name(boxed).to_std() + "' object cannot be interpreted as an integer");
  }
}
template <class X>
Dims dims_of(const X& x) {
  Dims out;
  read_dims(x, out);
  return out;
}


// ---- Indexing ----------------------------------------------------------------------------------
namespace core {
struct Item {
  enum Type { Number, Range, New, Rest, List } type;
  std::int64_t number = 0;
  Ref<Slice> range{};
  Array list{};
};
using Items = std::vector<Item>;

[[noreturn, gnu::cold]] inline void bad_index() {
  fail<IndexError>("only integers, slices (`:`), ellipsis (`...`), numpy.newaxis (`None`) and integer or boolean arrays are valid indices");
}
PYRT_NP void add_array(Items& items, const Array& a);
template <class K>
void add_index(Items& items, const K& k) {
  if constexpr (std::same_as<K, bool>) fail<IndexError>("PyToCPP: indexing with a single bool is not supported");
  else if constexpr (IntLike<K>) {
    if constexpr (std::integral<K>) items.push_back({Item::Number, static_cast<std::int64_t>(k)});
    else items.push_back({Item::Number, k.to_i64()});
  } else if constexpr (std::same_as<K, Ref<Slice>>) items.push_back({Item::Range, 0, k});
  else if constexpr (std::same_as<K, NoneType>) items.push_back({Item::New});
  else if constexpr (std::same_as<K, Array>) add_array(items, k);
  else if constexpr (std::same_as<K, Any>) {
    if (k.is_none()) return items.push_back({Item::New});
    if (k.is_bool()) fail<IndexError>("PyToCPP: indexing with a single bool is not supported");
    if (k.is_int()) return items.push_back({Item::Number, k.as_int().to_i64()});
    Object* o = k.object();
    if (auto* s = detail::object_cast<Slice>(o)) return items.push_back({Item::Range, 0, Ref<Slice>(s)});
    if (auto* a = detail::object_cast<ndarray>(o)) return add_array(items, Array(a));
    if (o && is_value<py::List<Any>>(k)) return add_array(items, array_of(k));
    if (o && o->py_type_name() == "ellipsis") return items.push_back({Item::Rest});
    if (Int i; o && o->py_index(i)) return items.push_back({Item::Number, i.to_i64()});
    bad_index();
  } else if constexpr (Number<K> || StrLike<K>) bad_index();
  else if constexpr (Sequence<K>) add_array(items, array_of(k));
  else add_index(items, Any(k));
}
template <class X>
inline constexpr bool is_long_tuple = false;
template <class T>
inline constexpr bool is_long_tuple<VTuple<T>> = true;
template <class K>
Items items_of(const K& key) {
  Items items;
  if constexpr (is_fixed_tuple<K>) each_item(key, [&](const auto& k) { add_index(items, k); });
  else if constexpr (is_long_tuple<K>) {
    for (const auto& k : key) add_index(items, k);
  }
  else {
    if constexpr (std::same_as<K, Any>) {
      if (Object* o = key.object(); o && !detail::object_cast<ndarray>(o) && o->py_type_name() == "tuple") {
        for (Any k : key) add_index(items, k);
        return items;
      }
    } else if constexpr (requires { key->items; } && requires { typename K::element_type; } && !std::same_as<K, Array>) {
      if (Any(key).object()->py_type_name() == "tuple") return items_of(Any(key));
    }
    add_index(items, key);
  }
  return items;
}
inline std::int64_t in_axis(std::int64_t i, std::int64_t size, int axis) {
  if (i < -size || i >= size)
    fail<IndexError>("index " + std::to_string(i) + " is out of bounds for axis " + std::to_string(axis) + " with size " + std::to_string(size));
  return i < 0 ? i + size : i;
}
PYRT_NP std::vector<Array> nonzero_of(const ndarray& a);

// Where a[key] is: a view, or a list of positions if arrays are among the indices.
struct Place {
  Array view;
  bool listed = false;
  Dims shape;
  std::vector<std::int64_t> offsets;                        // bytes from view->p
};
PYRT_NP Place find(ndarray& a, Items items);
PYRT_NP Array taken(ndarray& a, Items items);
// The value of an assignment as an array of the element type of the target.
template <class V>
Array value_for(const V& value, Kind k) {
  Array v = asarray_of(value);
  if (v->kind == k) return v;
  if constexpr (Number<V>) {                                // checks the range
    Array out = ndarray::make(k, {});
    char* at = out->p;
    put(value, k, at);
    return out;
  } else if constexpr (std::same_as<V, Any>) {
    if (!value.object()) {
      Array out = ndarray::make(k, {});
      char* at = out->p;
      put_any(value, k, at);
      return out;
    }
  }
  return v->astype(k);
}
PYRT_NP void assign(ndarray& a, const Array& value);
[[noreturn, gnu::cold]] inline void read_only() { fail("assignment destination is read-only"); }
PYRT_NP void store(ndarray& a, Items items, const Array& value);
template <class K>
concept PlainInt = IntLike<K> && !std::same_as<K, bool>;
template <class K>
std::int64_t plain(const K& k) {
  if constexpr (std::integral<K>) return k;
  else return k.to_i64();
}
// The address of a[i] or a[i, j] when that is one element, else null.
template <class K>
char* direct(const ndarray& a, const K& key) {
  if constexpr (PlainInt<K>) {
    if (a.shape_.n == 1) return a.p + in_axis(plain(key), a.shape_[0], 0) * a.strides[0];
  } else if constexpr (is_fixed_tuple<K>) {
    if constexpr (tuple_length<K> == 2) {
      if constexpr (PlainInt<ItemOf<0, K>> && PlainInt<ItemOf<1, K>>)
      if (a.shape_.n == 2)
        return a.p + in_axis(plain(py::get<0>(key)), a.shape_[0], 0) * a.strides[0] +
               in_axis(plain(py::get<1>(key)), a.shape_[1], 1) * a.strides[1];
    }
  }
  return nullptr;
}
}  // namespace core

template <class K, class V>
void ndarray::set(const K& key, const V& value) {
  if (char* q = core::direct(*this, key); q && writeable) {
    if constexpr (Number<V>) return core::put(value, kind, q);
    else if constexpr (std::same_as<V, Array>)
      if (value->shape_.n == 0) {
        if (value->kind == kind) return void(std::memcpy(q, value->p, static_cast<std::size_t>(size_of(kind))));
        return core::put_array(*value, kind, q);
      }
  }
  core::store(*this, core::items_of(key), core::value_for(value, kind));
}
inline Any ndarray::py_getitem(const Any& key) {
  if (scalar) fail<IndexError>("invalid index to scalar variable.");
  return core::taken(*this, core::items_of(key));
}
inline void ndarray::py_setitem(const Any& key, const Any& value) {
  core::store(*this, core::items_of(key), core::value_for(value, kind));
}
template <class V>
void ndarray::fill(const V& value) { core::assign(*this, core::value_for(value, kind)); }


// ---- Printing ------------------------------------------------------------------------------------
struct PrintOptions {
  int precision = 8, edgeitems = 3, linewidth = 75;
  std::int64_t threshold = 1000;
  bool suppress = false;
};
inline PrintOptions& print_options() {
  static thread_local PrintOptions options;
  return options;
}

namespace core {
// The digits of a finite number: value = 0.d1d2d3... * 10^point.
struct Digits {
  std::string d;
  int point = 0;
};
template <class T>
Digits shortest(T v) {                                      // the fewest digits that give v again
  char text[64];
  const auto end = std::to_chars(text, text + sizeof text, std::fabs(v), std::chars_format::scientific).ptr;
  Digits out;
  const char* e = std::find(text, end, 'e');
  for (const char* c = text; c < e; ++c)
    if (*c != '.') out.d += *c;
  int power = 0;
  std::from_chars(e + (e[1] == '+' ? 2 : 1), end, power);
  out.point = power + 1;
  while (out.d.size() > 1 && out.d.back() == '0') out.d.pop_back();
  if (v == T(0)) out.d = "0", out.point = 1;
  return out;
}
struct NumberText {
  std::string whole, part;                                  // "-12" and "5" of -12.5
  std::string power;                                        // "e+08"
};
template <class T>
NumberText positional(T v, int precision, bool exact = false) {
  Digits x = shortest(v);
  if (exact && static_cast<int>(x.d.size()) < x.point) {   // in arrays the whole part has all its digits
    char text[512];
    std::snprintf(text, sizeof text, "%.0f", std::fabs(static_cast<double>(v)));
    x.d = text;
  }
  std::string s;
  if (static_cast<int>(x.d.size()) - x.point > precision) {  // too many: the exact value, rounded
    char text[512];
    std::snprintf(text, sizeof text, "%.*f", precision, std::fabs(static_cast<double>(v)));
    s = text;
    if (precision == 0) s += '.';
  } else {
    if (x.point <= 0) s = "0." + std::string(static_cast<std::size_t>(-x.point), '0') + x.d;
    else if (static_cast<int>(x.d.size()) <= x.point) s = x.d + std::string(static_cast<std::size_t>(x.point) - x.d.size(), '0') + ".";
    else s = x.d.substr(0, static_cast<std::size_t>(x.point)) + "." + x.d.substr(static_cast<std::size_t>(x.point));
  }
  while (s.back() == '0') s.pop_back();
  const std::size_t dot = s.find('.');
  return {(std::signbit(v) ? "-" : "") + s.substr(0, dot), s.substr(dot + 1), ""};
}
template <class T>
NumberText scientific(T v, int precision, bool fill = false) {
  Digits x = shortest(v);
  const int more = static_cast<int>(x.d.size()) - 1;
  if (more > precision || (fill && more < precision)) {     // numpy fills up with the digits the number really has
    char text[64];
    std::snprintf(text, sizeof text, "%.*e", precision, std::fabs(static_cast<double>(v)));
    std::string s = text;
    const std::size_t e = s.find('e');
    x.point = std::atoi(s.c_str() + e + 1) + 1;
    x.d = s.substr(0, 1) + (precision ? s.substr(2, e - 2) : "");
    while (x.d.size() > 1 && x.d.back() == '0') x.d.pop_back();
  }
  const int power = v == T(0) ? 0 : x.point - 1;
  std::string digits = std::to_string(std::abs(power));
  if (digits.size() < 2) digits.insert(0, 1, '0');
  return {(std::signbit(v) ? "-" : "") + x.d.substr(0, 1), x.d.substr(1), (power < 0 ? "e-" : "e+") + digits};
}

// One element as text; all have the same width.
class Formatter {
 public:
  template <class T>
  void measure(const std::vector<T>& values) {
    if constexpr (std::same_as<T, bool>) return;
    else if constexpr (std::is_integral_v<T>) {
      for (T v : values) left_ = std::max(left_, std::to_string(v).size());
    } else {
      const PrintOptions& o = print_options();
      precision_ = o.precision;
      T most = 0, least = 0;
      bool any = false, negative_infinity = false, nan = false, infinite = false;
      std::size_t finite = 0;
      for (T v : values) {
        if (!std::isfinite(v)) {
          nan |= std::isnan(v), infinite |= std::isinf(v), negative_infinity |= std::isinf(v) && v < 0;
          continue;
        }
        ++finite;
        if (v == T(0)) continue;
        const T size = std::fabs(v);
        most = any ? std::max(most, size) : size;
        least = any ? std::min(least, size) : size;
        any = true;
      }
      power_ = any && (most >= T(1.e8) || (!o.suppress && (least < T(0.0001) || most / least > T(1000.))));
      std::size_t part = 0;
      for (T v : values) {
        if (!std::isfinite(v)) continue;
        const NumberText t = power_ ? scientific(v, precision_) : positional(v, precision_, true);
        left_ = std::max(left_, t.whole.size());
        part = std::max(part, t.part.size());
        exponent_ = std::max(exponent_, t.power.size());
      }
      right_ = power_ ? exponent_ + part : part;
      if (power_) precision_ = static_cast<int>(part);
      if (finite != values.size()) {
        const std::size_t offset = right_ + 1;
        if (nan && 3 + 0 > offset) left_ = std::max(left_, 3 - offset);
        const std::size_t width = 3 + (negative_infinity ? 1 : 0);
        if (width > offset) left_ = std::max(left_, width - offset);
        (void)infinite;
        if (3 > offset) left_ = std::max(left_, 3 - offset);
      }
    }
  }
  template <class T>
  std::string text(T v, bool alone) const {
    if constexpr (std::same_as<T, bool>) return v ? (alone ? "True" : " True") : "False";
    else if constexpr (std::is_integral_v<T>) return padded(std::to_string(v), left_);
    else {
      if (!std::isfinite(v)) return padded(std::isnan(v) ? "nan" : v < 0 ? "-inf" : "inf", left_ + right_ + 1);
      if (power_) {
        NumberText t = scientific(v, precision_, true);
        t.part.resize(static_cast<std::size_t>(precision_), '0');
        while (t.power.size() < exponent_) t.power.insert(2, 1, '0');
        return padded(t.whole, left_) + "." + t.part + t.power;
      }
      NumberText t = positional(v, precision_, true);
      t.part.resize(right_, ' ');
      return padded(t.whole, left_) + "." + t.part;
    }
  }

 private:
  static std::string padded(const std::string& s, std::size_t width) {
    return s.size() < width ? std::string(width - s.size(), ' ') + s : s;
  }
  std::size_t left_ = 0, right_ = 0, exponent_ = 0;
  int precision_ = 8;
  bool power_ = false;
};

template <class T>
struct ArrayText {
  const ndarray& a;
  std::string separator;
  bool summary;
  std::int64_t edge;
  Formatter format{};

  void collect(const char* q, int axis, std::vector<T>& out) const {
    if (axis == a.shape_.n) return out.push_back(*reinterpret_cast<const T*>(q));
    const std::int64_t n = a.shape_[axis];
    for (std::int64_t i = 0; i < n; ++i) {
      if (summary && n > 2 * edge && i == edge) i = n - edge;
      collect(q + i * a.strides[axis], axis + 1, out);
    }
  }
  static std::string stripped(std::string s) {
    while (!s.empty() && s.back() == ' ') s.pop_back();
    return s;
  }
  static void extend(std::string& s, std::string& line, const std::string& word, std::int64_t width, const std::string& prefix) {
    if (static_cast<std::int64_t>(line.size() + word.size()) > width && line.size() > prefix.size()) {
      s += stripped(line) + "\n";
      line = prefix;
    }
    line += word;
  }
  std::string build(const char* q, int axis, const std::string& indent, std::int64_t width) const {
    const int left = a.shape_.n - axis;
    if (left == 0) return format.text(*reinterpret_cast<const T*>(q), a.shape_.n == 0);
    const std::string next = indent + " ";
    const std::int64_t n = a.shape_[axis], step = a.strides[axis];
    const bool shortened = summary && 2 * edge < n;
    const std::int64_t leading = shortened ? edge : 0, trailing = shortened ? edge : n;
    std::string s;
    if (left == 1) {
      const std::int64_t room = width - static_cast<std::int64_t>(std::max<std::size_t>(stripped(separator).size(), 1));
      std::string line = indent;
      for (std::int64_t i = 0; i < leading; ++i) extend(s, line, build(q + i * step, axis + 1, next, width - 1), room, indent), line += separator;
      if (shortened) extend(s, line, "...", room, indent), line += separator;
      for (std::int64_t i = trailing; i > 1; --i)
        extend(s, line, build(q + (n - i) * step, axis + 1, next, width - 1), room, indent), line += separator;
      extend(s, line, build(q + (n - 1) * step, axis + 1, next, width - 1), room, indent);
      s += line;
    } else {
      const std::string between = stripped(separator) + std::string(static_cast<std::size_t>(left - 1), '\n');
      for (std::int64_t i = 0; i < leading; ++i) s += indent + build(q + i * step, axis + 1, next, width - 1) + between;
      if (shortened) s += indent + "..." + between;
      for (std::int64_t i = trailing; i > 1; --i) s += indent + build(q + (n - i) * step, axis + 1, next, width - 1) + between;
      s += indent + build(q + (n - 1) * step, axis + 1, next, width - 1);
    }
    return "[" + s.substr(indent.size()) + "]";
  }
};
PYRT_NP std::string array_text(const ndarray& a, const std::string& separator, std::size_t prefix, std::size_t suffix);
PYRT_NP std::string float32_text(float v);
inline std::string scalar_text(const ndarray& a) {
  if (a.kind == Kind::F32) return float32_text(a.at<float>());
  return str(a.item_at(a.p)).to_std();
}
}  // namespace core

inline Str ndarray::py_str() {
  if (shape_.n == 0) return core::scalar_text(*this);
  return core::array_text(*this, " ", 0, 0);
}

}  // namespace py::numpy

namespace py {
// a[key]; keys are numbers, slices, None, lists, arrays and tuples of these.
template <class K>
numpy::Array index(const numpy::Array& a, const K& key) {
  if (const char* q = numpy::core::direct(*a, key)) return a->element(const_cast<char*>(q));
  if (a->scalar) numpy::fail<IndexError>("invalid index to scalar variable.");
  return numpy::core::taken(*a, numpy::core::items_of(key));
}
}  // namespace py
