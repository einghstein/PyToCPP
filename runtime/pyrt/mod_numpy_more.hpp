// numpy, part 4: functions made of the others, statistics, sums over labels (einsum) and calls of
// Python functions for every element.  Included by mod_numpy.hpp.
#pragma once

#include <map>

namespace py::numpy {

// ---- Statistics ---------------------------------------------------------------------------------------
PYRT_NP Array cov(const Any& m, const Any& y = None, bool rowvar = true, bool bias = false, const Any& ddof = None);
PYRT_NP Array corrcoef(const Any& m, const Any& y = None, bool rowvar = true);
template <class X>
Array nanvar(const X& x, const Any& axis = None, const Any& type = None, double ddof = 0) {
  const Array a = asarray_of(x);
  if (!is_float(a->kind)) return a->var(axis, type, ddof);
  const Array good = logical_not(isnan(a));
  const Array count_ = good->sum(axis, None, true);
  const Array filled = where(good, a, 0.0);
  const Array middle = truediv(filled->sum(axis, None, true), count_)->astype(a->kind);
  const Array off = where(good, a - middle, 0.0);
  const Array left = good->sum(axis)->astype(Kind::F64) - ddof;
  const Array out = truediv((off * off)->sum(axis), left);
  return where(numpy::greater(left, 0.0), out, nan)->astype(a->kind)->scalar_if_0d();
}
template <class X>
Array nanstd(const X& x, const Any& axis = None, const Any& type = None, double ddof = 0) { return sqrt(nanvar(x, axis, type, ddof)); }
template <class X>
Array nancumsum(const X& x, const Any& axis = None) {
  const Array a = asarray_of(x);
  return is_float(a->kind) ? where(isnan(a), 0.0, a)->cumsum(axis) : a->cumsum(axis);
}
template <class X>
Array nanargmax(const X& x, const Any& axis = None) {
  const Array a = asarray_of(x);
  if (!is_float(a->kind)) return a->argmax(axis);
  if (isnan(a)->all(axis)->any()->at<bool>()) fail("All-NaN slice encountered");
  return where(isnan(a), -inf, a)->argmax(axis);
}
template <class X>
Array nanargmin(const X& x, const Any& axis = None) {
  const Array a = asarray_of(x);
  if (!is_float(a->kind)) return a->argmin(axis);
  if (isnan(a)->all(axis)->any()->at<bool>()) fail("All-NaN slice encountered");
  return where(isnan(a), inf, a)->argmin(axis);
}
template <class X>
Array nan_to_num(const X& x, double nan_value = 0.0, const Any& high = None, const Any& low = None) {
  const Array a = asarray_of(x);
  if (!is_float(a->kind)) return a->copy()->scalar_if_0d();
  const double most = a->kind == Kind::F32 ? std::numeric_limits<float>::max() : std::numeric_limits<double>::max();
  const Array no_nan = where(isnan(a), nan_value, a);
  const Array no_high = where(numpy::equal(no_nan, inf), high.is_none() ? most : float_(high), no_nan);
  return where(numpy::equal(no_high, -inf), low.is_none() ? -most : float_(low), no_high)->scalar_if_0d();
}
// The slope at every place along one axis, for even spacing.
template <class X>
Array gradient_along(const X& x, double step, const Int& axis) {
  const Array a = asarray_of(x)->astype(asarray_of(x)->kind == Kind::F32 ? Kind::F32 : Kind::F64);
  const int along = core::axis_in(axis.to_i64(), a->shape_.n);
  const std::int64_t n = a->shape_[along];
  if (n < 2) fail("Shape of array too small to calculate a numerical gradient, at least (edge_order + 1) elements are required.");
  const auto part = [&](std::int64_t from, std::int64_t to) {
    core::Items items;
    for (int i = 0; i < along; ++i) items.push_back({core::Item::Range, 0, py::make<Slice>(None, None, None)});
    items.push_back({core::Item::Range, 0, py::make<Slice>(Any(Int(from)), Any(Int(to)), None)});
    return core::taken(*a, items);
  };
  std::vector<Array> parts{truediv(part(1, 2) - part(0, 1), step)};
  if (n > 2) parts.push_back(truediv(part(2, n) - part(0, n - 2), 2.0 * step));
  parts.push_back(truediv(part(n - 1, n) - part(n - 2, n - 1), step));
  return core::join(parts, along);
}
template <class X>
Array gradient(const X& x, double step = 1.0, const Any& axis = None) {
  const Array a = asarray_of(x);
  if (axis.is_none() && a->shape_.n != 1) fail("PyToCPP: np.gradient of an array with several axes needs axis=...");
  return gradient_along(a, step, axis.is_none() ? Int(0) : int_(axis));
}

// ---- Whole numbers --------------------------------------------------------------------------------------
namespace core {
template <class A, class B, class F>
Array of_whole(const A& a, const B& b, const char* name, F f) {
  const Operand x(a), y(b);
  const Kind k = common_kind(x, y);
  if (is_float(k) || k == Kind::Bool) no_loop(name);
  const Array p = x.as(k), q = y.as(k);
  const Dims shape = broadcast(p->shape_, q->shape_);
  const Array out = ndarray::make(k, shape);
  visit(k, [&](auto t) {
    using T = decltype(t);
    if constexpr (std::is_integral_v<T> && !std::same_as<T, bool>) apply2<T, T>(shape, *p, *q, *out, f);
  });
  return out->scalar_if_0d();
}
}  // namespace core
template <class A, class B>
Array gcd(const A& a, const B& b) { return core::of_whole(a, b, "gcd", [](auto x, auto y) { return static_cast<decltype(x)>(std::gcd(static_cast<std::int64_t>(x), static_cast<std::int64_t>(y))); }); }
template <class A, class B>
Array lcm(const A& a, const B& b) {
  return core::of_whole(a, b, "lcm", [](auto x, auto y) {
    const std::int64_t p = static_cast<std::int64_t>(x), q = static_cast<std::int64_t>(y), g = std::gcd(p, q);
    return static_cast<decltype(x)>(g == 0 ? 0 : std::abs(p / g * q));
  });
}
template <class X, class V>
Array heaviside(const X& x, const V& at_zero) {
  const Array a = asarray_of(x)->astype(Kind::F64);
  return where(isnan(a), a, where(numpy::less(a, 0.0), 0.0, where(numpy::greater(a, 0.0), 1.0, asarray_of(at_zero)->astype(Kind::F64))))->scalar_if_0d();
}
template <class X>
Array positive(const X& x) { return asarray_of(x)->copy()->scalar_if_0d(); }
template <class X>
bool isscalar(const X& x) {
  if constexpr (Number<X> || StrLike<X>) return true;
  else {
    const Any v(x);
    auto* a = detail::object_cast<ndarray>(v.object());
    return a ? a->scalar : v.is_bool() || v.is_int() || v.is_float() || v.is_str();
  }
}

// ---- Making and arranging ---------------------------------------------------------------------------------
template <class A, class B>
Array kron(const A& a, const B& b) {
  const Array x = asarray_of(a), y = asarray_of(b);
  const int n = std::max(x->shape_.n, y->shape_.n);
  Dims left, right, whole;
  for (int i = 0; i < n; ++i) {
    const std::int64_t p = i < n - x->shape_.n ? 1 : x->shape_[i - (n - x->shape_.n)], q = i < n - y->shape_.n ? 1 : y->shape_[i - (n - y->shape_.n)];
    left.push(p);
    left.push(1);
    right.push(1);
    right.push(q);
    whole.push(p * q);
  }
  return (x->reshaped(left) * y->reshaped(right))->reshaped(whole);
}
template <class S>
Array dstack(const S& arrays) {
  std::vector<Array> list = core::arrays_in(arrays);
  for (Array& a : list) {
    Dims s = a->shape_;
    if (s.n == 0) s.push(1);
    if (s.n == 1) s = Dims{1, s[0]};
    if (s.n == 2) s.push(1);
    a = a->reshaped(s);
  }
  return core::join(list, 2);
}
template <class X, class N>
List<Array> hsplit(const X& x, const N& parts) {
  const Array a = asarray_of(x);
  if (a->shape_.n == 0) fail("hsplit only works on arrays of 1 or more dimensions");
  return split(a, parts, a->shape_.n > 1 ? 1 : 0);
}
template <class X, class N>
List<Array> vsplit(const X& x, const N& parts) {
  const Array a = asarray_of(x);
  if (a->shape_.n < 2) fail("vsplit only works on arrays of 2 or more dimensions");
  return split(a, parts, 0);
}
inline Array tri(const Int& rows, const Any& columns = None, const Int& k = 0, const Any& type = None) {
  const Array all = ones(Tuple<Int, Int>{rows, columns.is_none() ? rows : int_(columns)}, type);
  return tril(all, k);
}
template <class A>
Array vander(const A& x, const Any& columns = None, bool increasing = false) {
  const Array a = asarray_of(x);
  if (a->shape_.n != 1) fail("x must be a one-dimensional array or sequence.");
  const std::int64_t n = columns.is_none() ? a->shape_[0] : int_(columns).to_i64();
  const Array v = a->kind == Kind::F64 || a->kind == Kind::F32 ? a : a->astype(Kind::I64);
  std::vector<Array> list;
  Array power = full_like(v, Int(1));
  for (std::int64_t i = 0; i < n; ++i) list.push_back(power->reshaped({-1, 1})), power = power * v;
  if (!increasing) std::reverse(list.begin(), list.end());
  if (list.empty()) return ndarray::make(v->kind, {a->shape_[0], 0});
  return core::join(list, 1);
}
PYRT_NP Array geomspace(double from, double to, const Int& count = 50, bool endpoint = true);
PYRT_NP Array indices(const Any& dimensions);
template <class V>
void fill_diagonal(const Array& a, const V& value) {
  if (a->shape_.n < 2) fail("array must be at least 2-d");
  if (a->shape_.n > 2) fail("PyToCPP: np.fill_diagonal needs a matrix");
  const Int n = std::min(a->shape_[0], a->shape_[1]);
  const Array at = arange(n);
  a->set(Tuple<Array, Array>{at, at}, value);
}
template <class X>
Array diagflat(const X& x, const Int& k = 0) { return diag(asarray_of(x)->reshaped({-1}), k); }
inline VTuple<Array> triu_indices(const Int& n, const Int& k = 0, const Any& m = None) { return nonzero(logical_not(tri(n, m, k - 1, Any(dtype::of(Kind::Bool))))); }
inline VTuple<Array> tril_indices(const Int& n, const Int& k = 0, const Any& m = None) { return nonzero(tri(n, m, k, Any(dtype::of(Kind::Bool)))); }
PYRT_NP VTuple<Array> diag_indices(const Int& n, const Int& ndim = 2);
template <class... X>
VTuple<Array> ix_(const X&... lists) {
  std::vector<Array> list{asarray_of(lists)...};
  Buffer<Array> out;
  for (std::size_t i = 0; i < list.size(); ++i) {
    Array a = list[i];
    if (a->shape_.n != 1) fail("Cross index must be 1 dimensional");
    if (a->kind == Kind::Bool) a = flatnonzero(a);
    if (a->count() == 0) a = a->astype(Kind::I64);
    Dims shape;
    for (std::size_t d = 0; d < list.size(); ++d) shape.push(d == i ? a->shape_[0] : 1);
    out.push_back(a->reshaped(shape));
  }
  return VTuple<Array>::adopt(std::move(out));
}
template <class X, class S>
VTuple<Array> unravel_index(const X& x, const S& given) {
  const Dims shape = dims_of(given);
  Array left = asarray_of(x);
  if (is_float(left->kind) || left->kind == Kind::Bool) fail<TypeError>("only int indices permitted");
  left = left->astype(Kind::I64);
  const std::int64_t all = shape.product();
  for (std::int64_t i = 0, n = left->count(); i < n; ++i)
    if (const std::int64_t v = reinterpret_cast<const std::int64_t*>(left->p)[i]; v < 0 || v >= all)
      fail("index " + std::to_string(v) + " is out of bounds for array with size " + std::to_string(all));
  std::vector<Array> out;
  for (int d = shape.n - 1; d >= 0; --d) {
    out.push_back(mod(left, Int(shape[d]))->scalar_if_0d());
    left = floordiv(left, Int(shape[d]));
  }
  Buffer<Array> items;
  for (std::size_t i = out.size(); i-- > 0;) items.push_back(out[i]);
  return VTuple<Array>::adopt(std::move(items));
}
template <class X, class S>
Array ravel_multi_index(const X& places, const S& given) {
  const Dims shape = dims_of(given);
  const std::vector<Array> list = core::arrays_in(places);
  if (static_cast<int>(list.size()) != shape.n) fail("parameter multi_index must be a sequence of length " + std::to_string(shape.n));
  Array out = ndarray::number(std::int64_t(0));
  for (int d = 0; d < shape.n; ++d) {
    if (binary(Op::Or, numpy::less(list[d], 0), numpy::greater_equal(list[d], Int(shape[d])))->any()->at<bool>()) fail("invalid entry in coordinates array");
    out = out * Int(shape[d]) + list[d];
  }
  return out->astype(Kind::I64)->scalar_if_0d();
}
template <class X>
Array lexsort(const X& keys) {                              // the last key is the first to look at
  const std::vector<Array> list = core::arrays_in(keys);
  if (list.empty()) fail<TypeError>("need sequence of keys with len > 0 in lexsort");
  Array order;
  for (const Array& key : list) {
    if (key->shape_.n != 1) fail("PyToCPP: np.lexsort supports keys with one axis");
    order = order.get() ? order->take(Any(key->take(Any(order))->argsort(Any(-1)))) : key->argsort(Any(-1));
  }
  return order;
}
template <class C, class X>
Array extract(const C& condition, const X& x) { return asarray_of(x)->reshaped({-1})->take(Any(flatnonzero(condition))); }
template <class C, class X>
Array select(const C& conditions, const X& choices, const Any& otherwise = Any(0)) {
  const std::vector<Array> tests = core::arrays_in(conditions), values = core::arrays_in(choices);
  if (tests.size() != values.size()) fail("list of cases must be same length as list of conditions");
  if (tests.empty()) fail("select with an empty condition list is not possible");
  Array out = asarray_of(otherwise);
  Kind k = out->kind;
  for (const Array& v : values) k = core::common_kind(Operand(ndarray::zeros(k, {1})), Operand(v));
  out = out->astype(k);
  for (std::size_t i = tests.size(); i-- > 0;) {
    if (tests[i]->kind != Kind::Bool) fail<TypeError>("invalid entry " + std::to_string(i) + " in condlist: should be boolean ndarray");
    out = where(tests[i], values[i]->astype(k), out);
  }
  return out;
}
template <class X>
void copyto(const Array& to, const X& from) { to->set(rest(), from); }
template <class I>
Array fromiter(const I& iterable, const Any& type, const Int& count = -1) {
  List<Any> items = List<Any>::make();
  Int left = count;
  if (left != Int(0))
    for (const auto& x : iterable) {
      items.append(Any(x));
      if (--left == Int(0)) break;
    }
  if (left > Int(0)) fail("iterator too short: Expected " + std::to_string(count.to_i64()) + " but iterator had only " + std::to_string((count - left).to_i64()) + " items.");
  return array_of(items, type);
}
PYRT_NP Array frombuffer(const Bytes& data, const Any& type = None, const Int& count = -1, const Int& offset = 0);

// ---- np.ndindex, np.ndenumerate -----------------------------------------------------------------------------
PYRT_NP Iter<VTuple<Int>> every_index(Dims shape);
template <class... N>
Iter<VTuple<Int>> ndindex(const N&... shape) {
  Dims all;
  (read_dims(shape, all), ...);
  return every_index(all);
}
PYRT_NP Iter<Tuple<VTuple<Int>, Array>> ndenumerate_of(Array a);
template <class X>
Iter<Tuple<VTuple<Int>, Array>> ndenumerate(const X& x) { return ndenumerate_of(asarray_of(x)); }

// ---- Python functions for every element or line ----------------------------------------------------------------
namespace core {
PYRT_NP void put_any(ndarray& out, std::int64_t i, const Any& v);
}  // namespace core
namespace types {
class vectorize final : public Object {
 public:
  Any function;
  Any type;
  explicit vectorize(const Any& f, const Any& otypes = None) : function(f), type(otypes) {
    if (type.object() && (is_value<List<Any>>(type) || type.object()->py_type_name() == "tuple")) type = type[Int(0)];
  }
  template <class... X>
  Array __call__(const X&... given) const {
    const Array args[] = {asarray_of(given)...};
    return over({args, sizeof...(X)});
  }
  Array over(std::span<const Array> given) const {
    Dims shape;
    for (const Array& a : given) shape = broadcast(shape, a->shape_);
    std::vector<Array> args;
    for (const Array& a : given) args.push_back(broadcast_to(a, shape)->copy());
    const std::int64_t n = shape.product();
    if (n == 0 && type.is_none()) fail("cannot call `vectorize` on size 0 inputs unless `otypes` is set");
    const auto result = [&](std::int64_t i) {
      Args call;
      for (const Array& a : args) call.pos.push_back(a->item_at(a->p + i * size_of(a->kind)));
      return function.call_args(call);
    };
    if (n == 0) return ndarray::make(core::to_kind(type), shape);
    const Any first = result(0);
    Array out = ndarray::make(type.is_none() ? array_of(first)->kind : core::to_kind(type), shape);
    core::put_any(*out, 0, first);
    for (std::int64_t i = 1; i < n; ++i) core::put_any(*out, i, result(i));
    return out;
  }
  Str py_type_name() override { return "vectorize"; }
  std::string_view py_module() override { return "numpy"; }
  Any py_call(const Args& args) override {
    if (!args.kw.empty()) fail<TypeError>("PyToCPP: a function of np.vectorize takes no keyword arguments");
    std::vector<Array> list;
    for (const Any& x : args.pos) list.push_back(asarray_of(x));
    return Any(over(list));
  }
};
}  // namespace types
using types::vectorize;

template <class X>
Array apply_along_axis(const Any& function, const Int& axis, const X& x) {
  const Array a = asarray_of(x);
  const int along = core::axis_in(axis.to_i64(), a->shape_.n);
  Dims others = a->shape_, line{a->shape_[along]}, step{a->strides[along]};
  others.erase(along);
  if (others.product() == 0) fail("Cannot apply_along_axis when any iteration dimensions are 0");
  std::vector<Array> results;
  Dims steps = a->strides;
  steps.erase(along);
  for (VTuple<Int> at : every_index(others)) {
    char* p = a->p;
    int d = 0;
    for (const Int& i : at) p += i.to_i64() * steps[d++];
    Array r = asarray_of(function(Any(a->view(p, line, step))));
    if (!results.empty()) {
      if (!(r->shape_ == results[0]->shape_)) fail("could not broadcast input array from shape " + r->shape_.joined() + " into shape " + results[0]->shape_.joined());
      r = r->astype(results[0]->kind);
    }
    results.push_back(r);
  }
  Dims shape = others;
  const int m = results[0]->shape_.n;
  for (int i = 0; i < m; ++i) shape.push(results[0]->shape_[i]);
  for (Array& r : results) r = core::with_axis(r, 0);
  const Array rows = core::join(results, 0);                // others..., result...
  Array out = rows->reshaped(shape);
  if (m == 0) return out->scalar_if_0d();
  Dims s, t;                                                // the axes of the result go where `axis` was
  const auto add = [&](int i) { s.push(out->shape_[i]), t.push(out->strides[i]); };
  for (int i = 0; i < along; ++i) add(i);
  for (int i = 0; i < m; ++i) add(others.n + i);
  for (int i = along; i < others.n; ++i) add(i);
  return out->view(out->p, s, t);
}

// ---- einsum ------------------------------------------------------------------------------------------------------
namespace core {
PYRT_NP Array einsum(const std::string& given, std::vector<Array> list);
}  // namespace core
template <class... X>
Array einsum(const Str& labels, const X&... operands) { return core::einsum(labels.to_std(), {asarray_of(operands)...}); }

// The polynomial of this degree closest to the points: least squares with Householder's reflections.
template <class A, class B>
Array polyfit(const A& given_x, const B& given_y, const Int& degree) {
  const Array x = asarray_of(given_x)->astype(Kind::F64), y = asarray_of(given_y)->astype(Kind::F64);
  const std::int64_t n = degree.to_i64() + 1, m = x->count();
  if (n < 1) fail("expected deg >= 0");
  if (x->shape_.n != 1) fail<TypeError>("expected 1D vector for x");
  if (m == 0) fail<TypeError>("expected non-empty vector for x");
  if (y->shape_.n != 1) fail<TypeError>("PyToCPP: np.polyfit supports a 1D vector for y");
  if (y->count() != m) fail<TypeError>("expected x and y to have same length");
  if (m < n) fail("PyToCPP: np.polyfit needs at least as many points as the polynomial has terms");
  Array a = vander(x, Any(Int(n)));
  const Array scale = sqrt((a * a)->sum(Any(0)));
  a = truediv(a, scale);
  double *p = reinterpret_cast<double*>(a->p), *b = reinterpret_cast<double*>(y->p);
  for (std::int64_t k = 0; k < n; ++k) {
    double size = 0;
    for (std::int64_t i = k; i < m; ++i) size += p[i * n + k] * p[i * n + k];
    size = std::sqrt(size);
    if (size < 1e-14) fail("PyToCPP: np.polyfit: the points do not determine the polynomial");
    const double top = p[k * n + k], beta = top > 0 ? -size : size, u = top - beta;
    double t = 0;
    for (std::int64_t j = k + 1; j < n; ++j) {
      t = u * p[k * n + j];
      for (std::int64_t i = k + 1; i < m; ++i) t += p[i * n + k] * p[i * n + j];
      t /= u * beta;
      p[k * n + j] += u * t;
      for (std::int64_t i = k + 1; i < m; ++i) p[i * n + j] += p[i * n + k] * t;
    }
    t = u * b[k];
    for (std::int64_t i = k + 1; i < m; ++i) t += p[i * n + k] * b[i];
    t /= u * beta;
    b[k] += u * t;
    for (std::int64_t i = k + 1; i < m; ++i) b[i] += p[i * n + k] * t;
    p[k * n + k] = beta;
  }
  Array out = ndarray::make(Kind::F64, {n});
  double* c = reinterpret_cast<double*>(out->p);
  for (std::int64_t i = n - 1; i >= 0; --i) {
    double v = b[i];
    for (std::int64_t j = i + 1; j < n; ++j) v -= p[i * n + j] * c[j];
    c[i] = v / p[i * n + i];
  }
  return truediv(out, scale);
}

// ---- with np.errstate(divide="ignore"): ----------------------------------------------------------------------------
// The translated program prints no warnings, so there is nothing to switch off; "raise" cannot be had.
namespace types {
class errstate final : public Object {
 public:
  explicit errstate(const Any& all = None, const Any& divide = None, const Any& over = None, const Any& under = None, const Any& invalid = None) {
    for (const Any& mode : {all, divide, over, under, invalid})
      if (!mode.is_none() && !(mode.is_str() && (mode.as_str().view() == "ignore" || mode.as_str().view() == "warn")))
        fail("PyToCPP: np.errstate and np.seterr support 'ignore' and 'warn' only");
  }
  NoneType __enter__() { return None; }
  bool __exit__(const Any& = None, const Any& = None, const Any& = None) { return false; }
  Str py_type_name() override { return "errstate"; }
  Any py_enter() override { return None; }
  bool py_exit(const Any&, const Any&, const Any&) override { return false; }
};
}  // namespace types
using types::errstate;
inline Dict<Str, Str> seterr(const Any& all = None, const Any& divide = None, const Any& over = None, const Any& under = None, const Any& invalid = None) {
  errstate(all, divide, over, under, invalid);
  return {{"divide", "warn"}, {"over", "warn"}, {"under", "ignore"}, {"invalid", "warn"}};
}
}  // namespace py::numpy
