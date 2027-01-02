// numpy: the bodies of the functions declared in mod_numpy.hpp (functions and methods).
// See PYRT_NUMPY_OBJECT in mod_numpy_core.hpp.
#pragma once

namespace py::numpy {
PYRT_NP bool issubdtype(const Any& a, const Any& b) {
  auto* t = detail::object_cast<ScalarType>(b.object());
  const unsigned mask = t ? t->mask : 1u << static_cast<int>(core::to_kind(b));
  auto* s = detail::object_cast<ScalarType>(a.object());
  const unsigned given = s ? s->mask : 1u << static_cast<int>(core::to_kind(a));
  return (given & ~mask) == 0;
}
namespace core {
PYRT_NP Array arange(const Operand& start, const Operand& stop, const Operand& step, const Any& type) {
  const Kind k = !type.is_none() ? to_kind(type) : common_kind(common_kind(start, stop) >= Kind::F32 || is_float(step.kind()) ? Operand(0.0) : Operand(Int(0)), step);
  const auto number = [](const Operand& x) { return x.weak ? x.d : x.a->py_float(); };
  if (number(step) == 0) fail<ZeroDivisionError>("Maximum allowed size exceeded");
  if (is_float(k)) {
    const double a = number(start), b = number(stop), s = number(step);
    const std::int64_t n = std::max<std::int64_t>(static_cast<std::int64_t>(std::ceil((b - a) / s)), 0);
    Array out = ndarray::make(k, {n});
    visit(k, [&](auto t) {
      using T = decltype(t);
      T* o = reinterpret_cast<T*>(out->p);
      const T first = static_cast<T>(a), by = static_cast<T>(static_cast<T>(a + s) - first);
      for (std::int64_t i = 0; i < n; ++i) o[i] = i == 0 ? first : i == 1 ? static_cast<T>(a + s) : static_cast<T>(first + static_cast<T>(i) * by);
    });
    return out;
  }
  const auto whole = [](const Operand& x) { return x.weak ? x.i : x.a->py_int().to_i64(); };
  if (is_float(start.kind()) || is_float(stop.kind()) || is_float(step.kind())) return arange(start, stop, step, None)->astype(k);
  const std::int64_t a = whole(start), b = whole(stop), s = whole(step);
  const std::int64_t n = s > 0 ? (b > a ? (b - a + s - 1) / s : 0) : (a > b ? (a - b - s - 1) / -s : 0);
  Array out = ndarray::make(k, {n});
  visit(k, [&](auto t) {
    using T = decltype(t);
    T* o = reinterpret_cast<T*>(out->p);
    for (std::int64_t i = 0; i < n; ++i) o[i] = static_cast<T>(a + i * s);
  });
  return out;
}
}  // namespace core
PYRT_NP Array linspace(double start, double stop, const Int& num, bool endpoint, const Any& type) {
  const std::int64_t n = num.to_i64();
  if (n < 0) fail("Number of samples, " + std::to_string(n) + ", must be non-negative.");
  Array out = ndarray::make(Kind::F64, {n});
  double* o = reinterpret_cast<double*>(out->p);
  const std::int64_t parts = endpoint ? n - 1 : n;
  const double delta = stop - start, step = delta / static_cast<double>(parts);
  for (std::int64_t i = 0; i < n; ++i)
    o[i] = (parts <= 0 ? static_cast<double>(i) * delta : step == 0 ? static_cast<double>(i) / static_cast<double>(parts) * delta : static_cast<double>(i) * step) + start;
  if (endpoint && n > 1) o[n - 1] = stop;
  if (type.is_none()) return out;
  const Kind k = core::to_kind(type);
  return is_integer(k) ? floor(out)->astype(k) : out->astype(k);
}
PYRT_NP Array eye(const Int& n, const Any& columns, const Int& k, const Any& type) {
  const std::int64_t rows = n.to_i64(), cols = columns.is_none() ? rows : int_(columns).to_i64(), shift = k.to_i64();
  Array out = ndarray::zeros(core::to_kind(type), {rows, cols});
  const Array one = ndarray::number(out->kind, 1.0);
  for (std::int64_t i = std::max<std::int64_t>(0, -shift); i < rows && i + shift < cols; ++i)
    std::memcpy(out->p + (i * cols + i + shift) * size_of(out->kind), one->p, static_cast<std::size_t>(size_of(out->kind)));
  return out;
}
PYRT_NP Array ndarray::astype_(const Any& type, const Any& copied) const {
  const Kind to = core::to_kind(type);
  if (to == kind && !copied.is_none() && !truthy(copied)) return Array(const_cast<ndarray*>(this));
  return astype(to);
}
PYRT_NP Array ndarray::squeeze(const Any& axis) const {
  Dims s, t;
  const unsigned axes = axis.is_none() ? ~0u : core::axes_of(axis, shape_.n);
  for (int i = 0; i < shape_.n; ++i) {
    if (shape_[i] == 1 && (axes >> i & 1)) continue;
    if (!axis.is_none() && (axes >> i & 1)) fail("cannot select an axis to squeeze out which has size not equal to one");
    s.push(shape_[i]), t.push(strides[i]);
  }
  return const_cast<ndarray*>(this)->view(p, s, t);
}
PYRT_NP Array ndarray::swapaxes(const Int& a, const Int& b) const {
  Dims s = shape_, t = strides;
  const int x = core::axis_in(a.to_i64(), shape_.n), y = core::axis_in(b.to_i64(), shape_.n);
  std::swap(s[x], s[y]), std::swap(t[x], t[y]);
  return const_cast<ndarray*>(this)->view(p, s, t);
}
namespace core {
// Long lines are sorted digit by digit, from the lowest: the numbers as unsigned ones in the same order.
template <class T>
using Digits11 = std::conditional_t<sizeof(T) == 8, std::uint64_t, std::conditional_t<sizeof(T) == 4, std::uint32_t, std::uint16_t>>;
inline constexpr std::int64_t kLong = 1500;
template <class T>
Digits11<T> as_digits(T v) {
  using U = Digits11<T>;
  constexpr U top = U(1) << (sizeof(U) * 8 - 1);
  if constexpr (std::is_floating_point_v<T>) {
    const U u = std::bit_cast<U>(v);
    return u & top ? static_cast<U>(~u) : static_cast<U>(u | top);
  } else if constexpr (std::is_signed_v<T>) return static_cast<U>(static_cast<U>(static_cast<std::make_signed_t<U>>(v)) ^ top);
  else return static_cast<U>(v);
}
template <class T>
T from_digits(Digits11<T> u) {
  using U = Digits11<T>;
  constexpr U top = U(1) << (sizeof(U) * 8 - 1);
  if constexpr (std::is_floating_point_v<T>) return std::bit_cast<T>(u & top ? static_cast<U>(u ^ top) : static_cast<U>(~u));
  else if constexpr (std::is_signed_v<T>) return static_cast<T>(static_cast<std::make_signed_t<U>>(u ^ top));
  else return static_cast<T>(u);
}
// Sorts from[0..n) with the help of spare[0..n); the result is in `from`.  Equal keys stay in their order.
template <class U, class E, class F>
void by_digits(E*& from, E*& spare, std::int64_t n, F key) {
  constexpr int kBits = 11, kTurns = (static_cast<int>(sizeof(U)) * 8 + kBits - 1) / kBits;
  using Counts = std::array<std::array<std::int64_t, 1 << kBits>, kTurns>;
  const auto counts = std::make_unique<Counts>();
  for (std::int64_t i = 0; i < n; ++i)
    for (int t = 0; t < kTurns; ++t) ++(*counts)[t][key(from[i]) >> (t * kBits) & ((1 << kBits) - 1)];
  for (int t = 0; t < kTurns; ++t) {
    auto& c = (*counts)[t];
    if (c[key(from[0]) >> (t * kBits) & ((1 << kBits) - 1)] == n) continue;            // all have this digit
    std::int64_t at = 0;
    for (std::int64_t& x : c) at += std::exchange(x, at);
    for (std::int64_t i = 0; i < n; ++i) spare[c[key(from[i]) >> (t * kBits) & ((1 << kBits) - 1)]++] = from[i];
    std::swap(from, spare);
  }
}
template <class T>
void sort_line(T* p, std::int64_t n) {
  if constexpr (std::same_as<T, bool>) std::sort(p, p + n);
  else if (n < kLong) std::sort(p, p + n);
  else {
    using U = Digits11<T>;
    const auto space = std::make_unique_for_overwrite<U[]>(static_cast<std::size_t>(2 * n));
    U *from = space.get(), *spare = from + n;
    for (std::int64_t i = 0; i < n; ++i) from[i] = as_digits(p[i]);
    by_digits<U>(from, spare, n, [](U u) { return u; });
    for (std::int64_t i = 0; i < n; ++i) p[i] = from_digits<T>(from[i]);
  }
}
PYRT_NP void sort_numbers(Kind k, char* p, std::int64_t n) {
  visit(k, [&](auto t) { sort_line(reinterpret_cast<decltype(t)*>(p), n); });
}
PYRT_NP Array unique_values(const Array& a) {
  const Array sorted = a->copy()->reshaped({-1});
  sorted->sort();
  std::int64_t n = sorted->count(), m = 0;
  visit(a->kind, [&](auto t) {
    using T = decltype(t);
    T* v = reinterpret_cast<T*>(sorted->p);
    for (std::int64_t i = 0; i < n; ++i)
      if (i == 0 || (v[i] != v[m - 1] && (v[i] == v[i] || v[m - 1] == v[m - 1]))) v[m++] = v[i];
  });
  return sorted->view(sorted->p, {m}, sorted->strides)->copy();
}
}  // namespace core
PYRT_NP void ndarray::sort(const Int& axis, const Any&) {
  if (!writeable) fail("sort array is read-only");
  const int along = core::axis_in(axis.to_i64(), shape_.n);
  visit(kind, [&](auto t) {
    using T = decltype(t);
    struct Line { std::unique_ptr<T[]> data; } line{std::make_unique<T[]>(static_cast<std::size_t>(shape_[along]))};
    core::lines(*this, along, *this, 1, [&](const char* from, std::int64_t step, std::int64_t n, char* to) {
      for (std::int64_t i = 0; i < n; ++i) line.data[i] = *reinterpret_cast<const T*>(from + i * step);
      T* end = line.data.get() + n;
      if constexpr (std::is_floating_point_v<T>) end = std::partition(line.data.get(), end, [](T v) { return !std::isnan(v); });   // nan comes last
      core::sort_line(line.data.get(), end - line.data.get());
      for (std::int64_t i = 0; i < n; ++i) *reinterpret_cast<T*>(to + i * step) = line.data[i];
    });
  });
}
PYRT_NP Array ndarray::argsort(const Any& axis, const Any&) const {
  if (axis.is_none() || shape_.n == 0) return reshaped({-1})->argsort(axis.is_none() ? Any(-1) : axis);
  const int along = core::axis_in(axis.as_int().to_i64(), shape_.n);
  Array out = make(Kind::I64, shape_);
  visit(kind, [&](auto t) {
    using T = decltype(t);
    struct Pair { T key; std::int64_t at; };
    std::vector<Pair> order(static_cast<std::size_t>(shape_[along]));
    using U = core::Digits11<T>;
    struct Place { U key; std::uint32_t at; };
    std::vector<Place> places, spare;
    if (shape_[along] >= core::kLong && shape_[along] < (std::int64_t(1) << 32) && !std::same_as<T, bool>) places.resize(order.size()), spare.resize(order.size());
    core::lines(*this, along, *out, 1, [&](const char* from, std::int64_t step, std::int64_t n, char* to) {
      if (!places.empty()) {
        for (std::int64_t i = 0; i < n; ++i) {
          T v = *reinterpret_cast<const T*>(from + i * step);
          U key = 0;
          if constexpr (std::is_floating_point_v<T>) key = std::isnan(v) ? std::numeric_limits<U>::max() : core::as_digits<T>(v == 0 ? T(0) : v);   // -0.0 is 0.0
          else if constexpr (!std::same_as<T, bool>) key = core::as_digits<T>(v);
          places[static_cast<std::size_t>(i)] = {key, static_cast<std::uint32_t>(i)};
        }
        Place *a = places.data(), *b = spare.data();
        core::by_digits<U>(a, b, n, [](const Place& p) { return p.key; });
        for (std::int64_t i = 0; i < n; ++i) *reinterpret_cast<std::int64_t*>(to + i * out->strides[along]) = a[i].at;
        return;
      }
      for (std::int64_t i = 0; i < n; ++i) order[i] = {*reinterpret_cast<const T*>(from + i * step), i};
      std::sort(order.begin(), order.end(), [](const Pair& a, const Pair& b) {                // equal ones stay in their order
        return core::before<T>(a.key, b.key) || (!core::before<T>(b.key, a.key) && a.at < b.at);
      });
      for (std::int64_t i = 0; i < n; ++i) *reinterpret_cast<std::int64_t*>(to + i * out->strides[along]) = order[i].at;
    });
  });
  return out;
}
PYRT_NP Array ndarray::clip(const Any& low, const Any& high) const {
  Array out(const_cast<ndarray*>(this));
  if (low.is_none() && high.is_none()) return copy();
  if (!low.is_none()) out = binary(Op::Max, out, Operand(low));
  if (!high.is_none()) out = binary(Op::Min, out, Operand(high));
  return out;
}
PYRT_NP Array ndarray::take(const Any& indices, const Any& axis) const {
  const Array self(const_cast<ndarray*>(this));
  if (axis.is_none()) return core::taken(*reshaped({-1}), core::items_of(indices));
  core::Items items;
  for (int i = core::axis_in(axis.as_int().to_i64(), shape_.n); i > 0; --i) items.push_back({core::Item::Range, 0, py::make<Slice>(None, None)});
  core::add_index(items, indices);
  return core::taken(*self, items);
}
PYRT_NP Array ndarray::repeat(const Any& times, const Any& axis) const {
  const Array a = axis.is_none() ? reshaped({-1}) : Array(const_cast<ndarray*>(this));
  const int along = axis.is_none() ? 0 : core::axis_in(axis.as_int().to_i64(), shape_.n);
  const Array count = array_of(times, Any(dtype::of(Kind::I64)))->reshaped({-1});
  const std::int64_t n = a->shape_[along], given = count->count();
  if (given != 1 && given != n) fail("operands could not be broadcast together with shape (" + std::to_string(n) + ",) (" + std::to_string(given) + ",)");
  std::vector<std::int64_t> which;
  for (std::int64_t i = 0; i < n; ++i) {
    const std::int64_t c = reinterpret_cast<const std::int64_t*>(count->p)[given == 1 ? 0 : i];
    if (c < 0) fail("repeats may not contain negative values.");
    which.insert(which.end(), static_cast<std::size_t>(c), i);
  }
  Array list = make(Kind::I64, {static_cast<std::int64_t>(which.size())});
  if (!which.empty()) std::memcpy(list->p, which.data(), which.size() * 8);
  return a->take(Any(list), Any(Int(along)));
}
PYRT_NP Array ndarray::diagonal(const Int& offset) const {
  if (shape_.n < 2) fail("diag requires an array of at least two dimensions");
  const std::int64_t k = offset.to_i64();
  Dims s = shape_, t = strides;
  char* at = p + (k >= 0 ? k * strides[1] : -k * strides[0]);
  const std::int64_t n = std::max<std::int64_t>(0, std::min(k >= 0 ? shape_[0] : shape_[0] + k, k >= 0 ? shape_[1] - k : shape_[1]));
  s.erase(0), s.erase(0), t.erase(0), t.erase(0);
  s.push(n), t.push(strides[0] + strides[1]);
  Array out = const_cast<ndarray*>(this)->view(n ? at : p, s, t);
  out->writeable = false;
  return out;
}
PYRT_NP VTuple<Array> ndarray::nonzero() const {
  if (shape_.n == 0) fail("Calling nonzero on 0d arrays is not allowed. Use np.atleast_1d(scalar).nonzero() instead. If the context of this error is of the form `arr[nonzero(cond)]`, just use `arr[cond]`.");
  Buffer<Array> items;
  for (const Array& a : core::nonzero_of(*this)) items.push_back(a);
  return VTuple<Array>::adopt(std::move(items));
}
PYRT_NP Array ndarray::searchsorted(const Any& v, const Str& side) const {
  const Operand value(v);
  const Kind k = core::common_kind(Operand(Array(const_cast<ndarray*>(this))), value);
  const Array a = astype(k), x = value.as(k);
  const bool right = side.view() == "right";
  return visit(k, [&](auto t) -> Array {
    using T = decltype(t);
    const T *first = reinterpret_cast<const T*>(a->p), *last = first + a->count();
    return core::map<T, std::int64_t>(*x, [=](T y) -> std::int64_t {
      return (right ? std::upper_bound(first, last, y, core::before<T>) : std::lower_bound(first, last, y, core::before<T>)) - first;
    });
  });
}
namespace core {
PYRT_NP Array join(std::vector<Array> list, int axis, const Any& type) {
  const Array& first = list[0];
  if (first->shape_.n == 0) fail("zero-dimensional arrays cannot be concatenated");
  axis = axis_in(axis, first->shape_.n);
  Kind k = first->kind;
  Dims shape = first->shape_;
  for (std::size_t i = 1; i < list.size(); ++i) {
    const Dims& s = list[i]->shape_;
    if (s.n != shape.n)
      fail("all the input array dimensions except for the concatenation axis must match exactly, but along dimension 0, the array at index 0 has " +
           std::to_string(shape.n) + " dimension(s) and the array at index " + std::to_string(i) + " has " + std::to_string(s.n) + " dimension(s)");
    for (int d = 0; d < s.n; ++d)
      if (d != axis && s[d] != shape[d])
        fail("all the input array dimensions except for the concatenation axis must match exactly, but along dimension " + std::to_string(d) +
             ", the array at index 0 has size " + std::to_string(shape[d]) + " and the array at index " + std::to_string(i) + " has size " + std::to_string(s[d]));
    shape[axis] += s[axis];
    k = joined_kind(k, list[i]->kind);
  }
  if (!type.is_none()) k = to_kind(type);
  Array out = ndarray::make(k, shape);
  std::int64_t at = 0;
  for (const Array& a : list) {
    Array part = out->view(out->p + at * out->strides[axis], a->shape_, out->strides);
    if (a->count()) assign(*part, a->kind == k ? a : a->astype(k));
    at += a->shape_[axis];
  }
  return out;
}
PYRT_NP Array with_axis(const Array& a, int axis) {
  Dims s = a->shape_, t = a->strides;
  s.insert(axis, 1), t.insert(axis, 0);
  return a->view(a->p, s, t);
}
PYRT_NP Array at_least(const Array& a, int n) {
  if (a->shape_.n >= n) return a->scalar ? array_of(a) : a;
  if (n == 1) return a->reshaped({1});
  if (a->shape_.n == 0) return a->reshaped({1, 1});
  return with_axis(a, 0);
}
PYRT_NP Array triangle(const Array& a, std::int64_t k, bool upper) {
  if (a->shape_.n == 0) fail<TypeError>("tri() missing 1 required positional argument: 'N'");
  Array out = a->copy();
  if (a->shape_.n == 1) {                                   // the row once for each of its elements
    Dims square;
    square.push(a->shape_[0]);
    square.push(a->shape_[0]);
    out = broadcast_to(a, square)->copy();
  }
  const int n = out->shape_.n;
  const std::int64_t rows = out->shape_[n - 2], cols = out->shape_[n - 1], size = size_of(a->kind);
  char* p = out->p;
  for (std::int64_t block = out->count() / std::max<std::int64_t>(rows * cols, 1); block > 0; --block)
    for (std::int64_t i = 0; i < rows; ++i)
      for (std::int64_t j = 0; j < cols; ++j, p += size)
        if (upper ? j - i < k : j - i > k) std::memset(p, 0, static_cast<std::size_t>(size));
  return out;
}
}  // namespace core
PYRT_NP VTuple<Array> meshgrid_star(const Str& indexing, const List<Any>& given) {
  std::vector<Array> xs;
  for (Any x : given) xs.push_back(asarray_of(x)->reshaped({-1}));
  const bool xy = indexing.view() == "xy" && xs.size() > 1;
  Dims shape;
  for (const Array& x : xs) shape.push(x->shape_[0]);
  if (xy) std::swap(shape[0], shape[1]);
  Buffer<Array> out;
  for (std::size_t i = 0; i < xs.size(); ++i) {
    Dims one;
    for (std::size_t d = 0; d < xs.size(); ++d) one.push(1);
    one[xy && i < 2 ? 1 - static_cast<int>(i) : static_cast<int>(i)] = xs[i]->shape_[0];
    out.push_back(broadcast_to(xs[i]->reshaped(one), shape)->copy());
  }
  return VTuple<Array>::adopt(std::move(out));
}
namespace core {
PYRT_NP Array one_result(const Array& out, bool keepdims) {  // without the axis for `many`
  if (keepdims) return out->scalar_if_0d();
  Dims shape = out->shape_;
  shape.erase(0);
  return out->reshaped(shape)->scalar_if_0d();
}
}  // namespace core
PYRT_NP void set_printoptions(const Any& precision, const Any& threshold, const Any& edgeitems, const Any& linewidth, const Any& suppress) {
  PrintOptions& o = print_options();
  if (!precision.is_none()) o.precision = static_cast<int>(precision.as_int().to_i64());
  if (!threshold.is_none()) o.threshold = threshold.is_int() ? threshold.as_int().to_i64() : std::numeric_limits<std::int64_t>::max();
  if (!edgeitems.is_none()) o.edgeitems = static_cast<int>(edgeitems.as_int().to_i64());
  if (!linewidth.is_none()) o.linewidth = static_cast<int>(linewidth.as_int().to_i64());
  if (!suppress.is_none()) o.suppress = truthy(suppress);
}
PYRT_NP bool ndarray::py_hasattr(std::string_view name) {
  if (name == "__index__") return !scalar || !is_float(kind);
  if (name == "__round__") return scalar && kind != Kind::Bool;
  if (name == "__len__" || name == "__iter__" || name == "__setitem__" || name == "__contains__" || name == "partition" || name == "argpartition" || name == "dot" || name == "mT" ||
      name == "ctypes")
    return !scalar;
  if (name == "is_integer") return scalar && kind != Kind::Bool;
  if (name == "__getitem__" || name == "__float__" || name == "__int__" || name == "__array__") return true;
  static constexpr std::string_view kNames[] = {                  // everything numpy has, also what is missing here
      "T", "all", "any", "argmax", "argmin", "argsort", "astype", "base", "byteswap", "choose",
      "clip", "compress", "conj", "conjugate", "copy", "cumprod", "cumsum", "data", "device", "diagonal",
      "dtype", "dump", "dumps", "fill", "flags", "flat", "flatten", "getfield", "imag", "item", "itemsize",
      "max", "mean", "min", "nbytes", "ndim", "nonzero", "prod", "put", "ravel", "real", "repeat",
      "reshape", "resize", "round", "searchsorted", "setfield", "setflags", "shape", "size", "sort", "squeeze",
      "std", "strides", "sum", "swapaxes", "take", "to_device", "tobytes", "tofile", "tolist", "tostring", "trace",
      "transpose", "var", "view"};
  return std::find(std::begin(kNames), std::end(kNames), name) != std::end(kNames);
}
PYRT_NP Any ndarray::py_getattr(std::string_view name) {
  if (name == "shape") return Any(shape());
  if (name == "ndim") return ndim_();
  if (name == "size") return size();
  if (name == "dtype") return Any(dtype_());
  if (name == "T") return Any(T());
  if (name == "itemsize") return itemsize();
  if (name == "nbytes") return nbytes();
  if (name == "flat") return Any(flat());
  return Object::py_getattr(name);
}
PYRT_NP Any ndarray::py_call_method(std::string_view name, const Args& args) {
#define PYRT_NP_METHOD(method)                                                   \
  if (name == #method) {                                                         \
    BoundArgs a(#method, args, {"axis", "keepdims"}, 0);                         \
    return Any(method(a.get<Any>(0, None), a.get<bool>(1, false)));              \
  }
  PYRT_NP_METHOD(max)
  PYRT_NP_METHOD(min)
  PYRT_NP_METHOD(all)
  PYRT_NP_METHOD(any)
  PYRT_NP_METHOD(argmax)
  PYRT_NP_METHOD(argmin)
#undef PYRT_NP_METHOD
#define PYRT_NP_METHOD(method)                                                                       \
  if (name == #method) {                                                                             \
    BoundArgs a(#method, args, {"axis", "dtype", "keepdims"}, 0);                                    \
    return Any(method(a.get<Any>(0, None), a.get<Any>(1, None), a.get<bool>(2, false)));             \
  }
  PYRT_NP_METHOD(sum)
  PYRT_NP_METHOD(prod)
  PYRT_NP_METHOD(mean)
#undef PYRT_NP_METHOD
#define PYRT_NP_METHOD(method)                                                                       \
  if (name == #method) {                                                                             \
    BoundArgs a(#method, args, {"axis", "dtype", "ddof", "keepdims"}, 0);                            \
    return Any(method(a.get<Any>(0, None), a.get<Any>(1, None), a.get<double>(2, 0.0), a.get<bool>(3, false))); \
  }
  PYRT_NP_METHOD(std)
  PYRT_NP_METHOD(var)
#undef PYRT_NP_METHOD
  const auto plain = [&](std::size_t most) {
    if (!args.kw.empty() || args.pos.size() > most) fail<TypeError>("PyToCPP: ndarray." + std::string(name) + "() with these arguments needs a variable whose type is known: annotate it as np.ndarray");
  };
  const auto first = [&] { return args.pos.empty() ? Any(None) : args.pos[0]; };
  if (name == "tolist") return plain(0), tolist();
  if (name == "item") return plain(1), args.pos.empty() ? item() : item(args.pos[0]);
  if (name == "copy") return plain(0), Any(copy());
  if (name == "flatten") return plain(0), Any(flatten());
  if (name == "ravel") return plain(0), Any(ravel());
  if (name == "astype") return plain(1), Any(astype_(first()));
  if (name == "transpose") return plain(0), Any(T());
  if (name == "cumsum") return plain(1), Any(cumsum(first()));
  if (name == "round") return plain(1), Any(round(args.pos.empty() ? Int(0) : int_(args.pos[0])));
  if (name == "argsort") return plain(0), Any(argsort());
  if (name == "sort") return plain(0), sort(), None;
  if (name == "fill") return plain(1), fill(first()), None;
  if (name == "is_integer") return plain(0), Any(is_integer());
  if (name == "dot") return plain(1), Any(dot(Array(this), Operand(first())));
  if (name == "reshape") {
    plain(kMaxDims);
    Dims d;
    for (const Any& x : args.pos) read_dims(x, d);
    return Any(reshaped(d));
  }
  return Object::py_call_method(name, args);
}
}  // namespace py::numpy
