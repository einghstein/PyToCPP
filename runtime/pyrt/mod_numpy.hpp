// numpy, part 3: the functions of the module and the rest of the methods.  Parts 1 and 2:
// mod_numpy_core.hpp and mod_numpy_ops.hpp.  Parameters written `const X&` take whatever
// np.asarray takes.
#pragma once

#include <numeric>

#include "mod_numpy_ops.hpp"

namespace py::numpy {
inline const double pi = M_PI, e = M_E, euler_gamma = 0.57721566490153286061, inf = std::numeric_limits<double>::infinity(),
                    nan = std::numeric_limits<double>::quiet_NaN();

#define PYRT_NP_SCALARS(X)                                                                                              \
  X(bool_, "bool", 0x001) X(int8, "int8", 0x002) X(int16, "int16", 0x004) X(int32, "int32", 0x008) X(int64, "int64", 0x010) \
  X(uint8, "uint8", 0x020) X(uint16, "uint16", 0x040) X(uint32, "uint32", 0x080) X(uint64, "uint64", 0x100)              \
  X(float32, "float32", 0x200) X(float64, "float64", 0x400) X(integer, "integer", 0x1fe) X(signedinteger, "signedinteger", 0x01e) \
  X(unsignedinteger, "unsignedinteger", 0x1e0) X(floating, "floating", 0x600) X(inexact, "inexact", 0x600)                \
  X(number, "number", 0x7fe) X(generic, "generic", 0x7ff)
#define PYRT_NP_SCALAR(id, name, mask) inline const Ref<ScalarType> id{new ScalarType(name, mask, ScalarType::tag_of<mask>())};
PYRT_NP_SCALARS(PYRT_NP_SCALAR)
#undef PYRT_NP_SCALAR
inline const Ref<ScalarType> bool__ = bool_;               // np.bool_; np.bool is bool_ in C++
#undef PYRT_NP_SCALARS

template <class X>
Array ScalarType::__call__(const X& x) const {              // np.float64(3), np.int32([1, 2])
  const Kind k = kind();
  if constexpr (!std::same_as<X, Str> && std::convertible_to<X, Str> && !std::same_as<X, Any>) return __call__(Str(x));
  else if constexpr (std::same_as<X, Str>) {
    if (is_float(k)) return ndarray::number(k, float_(x));
    char v[8], *at = v;
    core::put(int_(x), k, at);
    Array out = ndarray::make(k, {});
    std::memcpy(out->p, v, 8);
    return out->scalar_if_0d();
  } else {
    if constexpr (std::same_as<X, Any>)
      if (x.is_str()) return __call__(x.as_str());
    return array_of(x, Any(dtype::of(k)))->scalar_if_0d();
  }
}
inline Array ScalarType::__call__() const { return ndarray::number(kind(), 0.0); }
inline Any ScalarType::py_call(const Args& args) {
  if (args.pos.size() > 1 || !args.kw.empty()) fail<TypeError>(std::string(name) + "() takes at most 1 argument");
  return args.pos.empty() ? Any(__call__()) : Any(__call__(args.pos[0]));
}
PYRT_NP bool issubdtype(const Any& a, const Any& b);
inline Ref<dtype> dtype_of(const Any& x) { return dtype::of(core::to_kind(x)); }
template <class A, class B>
Ref<dtype> result_type(const A& a, const B& b) {
  const auto kind = [](const auto& x) {
    if (Kind k; core::read_kind(Any(x), k)) return Operand(ndarray::number(k, 0.0));
    return Operand(x);
  };
  return dtype::of(core::common_kind(kind(a), kind(b)));
}

class iinfo final : public Object {
 public:
  Kind kind;
  explicit iinfo(const Any& type) : kind(core::to_kind(type)) {
    if (!is_integer(kind)) fail(std::string("Invalid integer data type '") + dtype::of(kind)->kind_letter().to_std() + "'.");
  }
  Int bits() const { return size_of(kind) * 8; }
  Int max() const {
    if (kind == Kind::U64) return int_(Str("18446744073709551615"));
    return visit(kind, [](auto t) { return Int(static_cast<std::int64_t>(std::numeric_limits<decltype(t)>::max())); });
  }
  Int min() const { return visit(kind, [](auto t) { return Int(static_cast<std::int64_t>(std::numeric_limits<decltype(t)>::lowest())); }); }
  Str py_type_name() override { return "iinfo"; }
};
class finfo final : public Object {
 public:
  Kind kind;
  explicit finfo(const Any& type) : kind(core::to_kind(type)) {
    if (!is_float(kind)) fail("data type " + dtype::of(kind)->py_repr().to_std() + " not inexact");
  }
  Int bits() const { return size_of(kind) * 8; }
#define PYRT_NP_LIMIT(name, member) \
  Array name() const { return kind == Kind::F32 ? ndarray::number(std::numeric_limits<float>::member) : ndarray::number(std::numeric_limits<double>::member); }
  PYRT_NP_LIMIT(eps, epsilon())
  PYRT_NP_LIMIT(max, max())
  PYRT_NP_LIMIT(min, lowest())
  PYRT_NP_LIMIT(tiny, min())
#undef PYRT_NP_LIMIT
  Str py_type_name() override { return "finfo"; }
};

// ---- Creating ----------------------------------------------------------------------------------
template <class X>
Array array(const X& x, const Any& type = None, bool copy = true) {
  if constexpr (std::same_as<X, Array>)
    if (!copy) return x;
  return array_of(x, type);
}
template <class X>
Array asarray(const X& x, const Any& type = None) {
  Array a = asarray_of(x);
  if (a->scalar) a = array_of(a);
  if (type.is_none() || core::to_kind(type) == a->kind) return a;
  if constexpr (!std::same_as<X, Array>) return array_of(x, type);
  else return a->astype(core::to_kind(type));
}
template <class S>
Array zeros(const S& shape, const Any& type = None) { return ndarray::zeros(core::to_kind(type), dims_of(shape)); }
template <class S, class V>
Array full(const S& shape, const V& value, const Any& type = None) {
  const Operand v(value);
  Array out = ndarray::make(type.is_none() ? v.kind() : core::to_kind(type), dims_of(shape));
  core::assign(*out, core::value_for(value, out->kind));
  return out;
}
template <class S>
Array ones(const S& shape, const Any& type = None) { return full(shape, Int(1), type.is_none() ? Any(dtype::of(Kind::F64)) : type); }
template <class S>
Array empty(const S& shape, const Any& type = None) { return zeros(shape, type); }
template <class X>
Array zeros_like(const X& x, const Any& type = None) {
  const Array a = asarray_of(x);
  return ndarray::zeros(type.is_none() ? a->kind : core::to_kind(type), a->shape_);
}
template <class X, class V>
Array full_like(const X& x, const V& value, const Any& type = None) {
  Array out = zeros_like(x, type);
  core::assign(*out, core::value_for(value, out->kind));
  return out;
}
template <class X>
Array ones_like(const X& x, const Any& type = None) { return full_like(x, Int(1), type); }
template <class X>
Array empty_like(const X& x, const Any& type = None) { return zeros_like(x, type); }

namespace core {
PYRT_NP Array arange(const Operand& start, const Operand& stop, const Operand& step, const Any& type);
}  // namespace core
template <class A, class B = NoneType, class C = Int>
Array arange(const A& a, const B& b = B(), const C& step = C(1), const Any& type = None) {
  if constexpr (std::same_as<B, NoneType>) return core::arange(Operand(Int(0)), Operand(a), Operand(step), type);
  else return core::arange(Operand(a), Operand(b), Operand(step), type);
}
PYRT_NP Array linspace(double start, double stop, const Int& num = 50, bool endpoint = true, const Any& type = None);
inline Array logspace(double start, double stop, const Int& num = 50, bool endpoint = true, double base = 10.0) {
  return binary(Op::Pow, base, linspace(start, stop, num, endpoint));
}
PYRT_NP Array eye(const Int& n, const Any& columns = None, const Int& k = 0, const Any& type = None);
inline Array identity(const Int& n, const Any& type = None) { return eye(n, None, 0, type); }

// ---- Methods ------------------------------------------------------------------------------------
template <class S>
void ndarray::set_shape(const S& s) {
  const Array other = reshaped(dims_of(s));
  if (other->base.get() != this && other->base.get() != base.get()) fail<AttributeError>("Incompatible shape for in-place modification. Use `.reshape()` to make a copy with the desired shape.");
  shape_ = other->shape_, strides = other->strides;
}
template <class... I>
Any ndarray::item(const I&... index) const {
  if constexpr (sizeof...(I) == 0) {
    if (count() != 1) fail("can only convert an array of size 1 to a Python scalar");
    return item_at(p);
  } else if constexpr (sizeof...(I) == 1) {
    const Array flat = reshaped({-1});
    return item_at(core::taken(*flat, core::items_of(index...))->p);
  } else return item_at(core::taken(*const_cast<ndarray*>(this), core::items_of(Tuple<I...>(index...)))->p);
}
template <class... S>
Array ndarray::reshape(const S&... shape) const {
  Dims d;
  (read_dims(shape, d), ...);
  return reshaped(d);
}
inline Array ndarray::flat() { return reshaped({-1}); }
template <class... S>
Array ndarray::transpose(const S&... axes) const {
  Dims order;
  ([&] { if (!is_none(axes)) read_dims(axes, order); }(), ...);
  if (order.n == 0) return T();
  if (order.n != shape_.n) fail("axes don't match array");
  Dims s, t;
  unsigned seen = 0;
  for (int i = 0; i < order.n; ++i) {
    const int from = core::axis_in(order[i], shape_.n);
    if (seen >> from & 1) fail("repeated axis in transpose");
    seen |= 1u << from;
    s.push(shape_[from]), t.push(strides[from]);
  }
  return const_cast<ndarray*>(this)->view(p, s, t);
}
namespace core {
template <class T>
bool before(T a, T b) {                                     // nan comes last
  if constexpr (std::is_floating_point_v<T>) return a < b || (std::isnan(b) && !std::isnan(a));
  else return a < b;
}
}  // namespace core
inline Array ndarray::trace(const Int& offset) const { return diagonal(offset)->sum(-1); }

// ---- Functions like the methods ----------------------------------------------------------------------
#define PYRT_NP_REDUCE(name)                                                                              \
  template <class X>                                                                                      \
  Array name(const X& a, const Any& axis = None, bool keepdims = false) { return asarray_of(a)->name(axis, keepdims); }
PYRT_NP_REDUCE(max)
PYRT_NP_REDUCE(min)
PYRT_NP_REDUCE(ptp)
PYRT_NP_REDUCE(all)
PYRT_NP_REDUCE(any)
PYRT_NP_REDUCE(argmax)
PYRT_NP_REDUCE(argmin)
#undef PYRT_NP_REDUCE
#define PYRT_NP_REDUCE(name)                                                                              \
  template <class X>                                                                                      \
  Array name(const X& a, const Any& axis = None, const Any& type = None, bool keepdims = false) { return asarray_of(a)->name(axis, type, keepdims); }
PYRT_NP_REDUCE(sum)
PYRT_NP_REDUCE(prod)
PYRT_NP_REDUCE(mean)
#undef PYRT_NP_REDUCE
template <class X>
Array var(const X& a, const Any& axis = None, const Any& type = None, double ddof = 0, bool keepdims = false) { return asarray_of(a)->var(axis, type, ddof, keepdims); }
template <class X>
Array std(const X& a, const Any& axis = None, const Any& type = None, double ddof = 0, bool keepdims = false) { return asarray_of(a)->std(axis, type, ddof, keepdims); }
template <class X>
Array cumsum(const X& a, const Any& axis = None, const Any& type = None) { return asarray_of(a)->cumsum(axis, type); }
template <class X>
Array cumprod(const X& a, const Any& axis = None, const Any& type = None) { return asarray_of(a)->cumprod(axis, type); }
template <class X>
Array sort(const X& a, const Any& axis = -1, const Any& = None) {
  Array out = asarray_of(a)->copy();
  if (axis.is_none()) out = out->reshaped({-1});
  out->sort(axis.is_none() ? Int(-1) : axis.as_int());
  return out;
}
template <class X>
Array argsort(const X& a, const Any& axis = -1, const Any& = None) { return asarray_of(a)->argsort(axis); }
template <class X>
Array clip(const X& a, const Any& low = None, const Any& high = None) { return asarray_of(a)->clip(low, high)->scalar_if_0d(); }
template <class X>
Array round(const X& a, const Int& decimals = 0) { return asarray_of(a)->round(decimals)->scalar_if_0d(); }
template <class X, class S>
Array reshape(const X& a, const S& shape) { return asarray_of(a)->reshape(shape); }
template <class X>
Array ravel(const X& a) { return asarray_of(a)->ravel(); }
template <class X>
Array squeeze(const X& a, const Any& axis = None) { return asarray_of(a)->squeeze(axis); }
template <class X>
Array transpose(const X& a, const Any& axes = None) { return asarray_of(a)->transpose(axes); }
template <class X>
Array swapaxes(const X& a, const Int& i, const Int& j) { return asarray_of(a)->swapaxes(i, j); }
template <class X>
Array moveaxis(const X& x, const Int& source, const Int& target) {
  const Array a = asarray_of(x);
  const int from = core::axis_in(source.to_i64(), a->shape_.n), to = core::axis_in(target.to_i64(), a->shape_.n);
  Dims s = a->shape_, t = a->strides;
  const std::int64_t size = s[from], step = t[from];
  s.erase(from), t.erase(from), s.insert(to, size), t.insert(to, step);
  return a->view(a->p, s, t);
}
template <class X>
Array take(const X& a, const Any& indices, const Any& axis = None) { return asarray_of(a)->take(indices, axis); }
template <class X>
Array repeat(const X& a, const Any& times, const Any& axis = None) { return asarray_of(a)->repeat(times, axis); }
template <class X>
Array diagonal(const X& a, const Int& offset = 0) { return asarray_of(a)->diagonal(offset); }
template <class X>
Array trace(const X& a, const Int& offset = 0) { return asarray_of(a)->trace(offset); }
template <class X>
VTuple<Array> nonzero(const X& a) { return asarray_of(a)->nonzero(); }
template <class X, class V>
Array searchsorted(const X& a, const V& v, const Str& side = "left") { return asarray_of(a)->searchsorted(Any(asarray_of(v)), side)->scalar_if_0d(); }
template <class X>
Array copy(const X& a) { return array_of(a); }
template <class X>
VTuple<Int> shape(const X& a) { return asarray_of(a)->shape(); }
template <class X>
Int ndim(const X& a) { return asarray_of(a)->ndim_(); }
template <class X>
Int size(const X& a) { return asarray_of(a)->size(); }
template <class X>
Int count_nonzero(const X& a, NoneType = None) { return asarray_of(a)->astype(Kind::Bool)->sum()->py_int(); }
template <class X>
Array count_nonzero(const X& a, const Any& axis, bool keepdims = false) { return asarray_of(a)->astype(Kind::Bool)->sum(axis, None, keepdims); }
template <class X>
Array flatnonzero(const X& a) { return core::nonzero_of(*asarray_of(a)->reshaped({-1}))[0]; }

// ---- Elementwise functions of two arguments ------------------------------------------------------------
#define PYRT_NP_BINARY(name, op) \
  template <class A, class B>    \
  Array name(const A& a, const B& b) { return apply<Op::op>(a, b); }
PYRT_NP_BINARY(add, Add)
PYRT_NP_BINARY(subtract, Sub)
PYRT_NP_BINARY(multiply, Mul)
PYRT_NP_BINARY(divide, Div)
PYRT_NP_BINARY(floor_divide, FloorDiv)
PYRT_NP_BINARY(remainder, Mod)
PYRT_NP_BINARY(fmod, FMod)
PYRT_NP_BINARY(power, Pow)
PYRT_NP_BINARY(maximum, Max)
PYRT_NP_BINARY(minimum, Min)
PYRT_NP_BINARY(fmax, FMax)
PYRT_NP_BINARY(fmin, FMin)
PYRT_NP_BINARY(arctan2, Atan2)
PYRT_NP_BINARY(hypot, Hypot)
PYRT_NP_BINARY(copysign, CopySign)
PYRT_NP_BINARY(bitwise_and, And)
PYRT_NP_BINARY(bitwise_or, Or)
PYRT_NP_BINARY(bitwise_xor, Xor)
PYRT_NP_BINARY(left_shift, LShift)
PYRT_NP_BINARY(right_shift, RShift)
PYRT_NP_BINARY(logical_and, LogicalAnd)
PYRT_NP_BINARY(logical_or, LogicalOr)
PYRT_NP_BINARY(logical_xor, LogicalXor)
PYRT_NP_BINARY(equal, Eq)
PYRT_NP_BINARY(not_equal, Ne)
PYRT_NP_BINARY(less, Lt)
PYRT_NP_BINARY(less_equal, Le)
PYRT_NP_BINARY(greater, Gt)
PYRT_NP_BINARY(greater_equal, Ge)
#undef PYRT_NP_BINARY
#define PYRT_NP_UNARY(name, function) \
  template <class X>                  \
    requires(!std::same_as<X, Array>) \
  Array name(const X& x) { return function(asarray_of(x)); }
PYRT_NP_UNARY(negative, negative)
PYRT_NP_UNARY(absolute, absolute)
PYRT_NP_UNARY(invert, invert)
PYRT_NP_UNARY(square, square)
PYRT_NP_UNARY(reciprocal, reciprocal)
PYRT_NP_UNARY(sign, sign)
PYRT_NP_UNARY(floor, floor)
PYRT_NP_UNARY(ceil, ceil)
PYRT_NP_UNARY(trunc, trunc)
PYRT_NP_UNARY(isnan, isnan)
PYRT_NP_UNARY(isinf, isinf)
PYRT_NP_UNARY(isfinite, isfinite)
PYRT_NP_UNARY(signbit, signbit)
PYRT_NP_UNARY(logical_not, logical_not)
#undef PYRT_NP_UNARY
template <class A, class B>
Array matmul_(const A& a, const B& b) { return matmul(Operand(a), Operand(b)); }
template <class A, class B>
Array dot_(const A& a, const B& b) { return dot(Operand(a), Operand(b)); }
template <class A, class B>
Array inner(const A& a, const B& b) {
  const Operand x(a), y(b);
  if (x.ndim() == 0 || y.ndim() == 0) return binary(Op::Mul, x, y);
  return dot(x, y.ndim() < 2 ? y.a : y.a->swapaxes(-1, -2));
}
template <class A, class B>
Array outer(const A& a, const B& b) {
  const Array x = asarray_of(a)->reshaped({-1, 1}), y = asarray_of(b)->reshaped({1, -1});
  return binary(Op::Mul, x, y);
}

// ---- Joining and splitting --------------------------------------------------------------------------------
namespace core {
template <class S>
std::vector<Array> arrays_in(const S& list) {
  std::vector<Array> out;
  if constexpr (is_fixed_tuple<S>) each_item(list, [&](const auto& x) { out.push_back(asarray_of(x)); });
  else if constexpr (std::same_as<S, Any>) {
    for (Any x : list) out.push_back(asarray_of(x));
  } else {
    for (const auto& x : list) out.push_back(asarray_of(x));
  }
  if (out.empty()) fail("need at least one array to concatenate");
  return out;
}
PYRT_NP Array join(std::vector<Array> list, int axis, const Any& type = None);
PYRT_NP Array with_axis(const Array& a, int axis);
PYRT_NP Array at_least(const Array& a, int n);
}  // namespace core
template <class S>
Array concatenate(const S& arrays, const Any& axis = Int(0), const Any& type = None) {
  std::vector<Array> list = core::arrays_in(arrays);
  if (axis.is_none())
    for (Array& a : list) a = a->reshaped({-1});
  const int along = axis.is_none() ? 0 : static_cast<int>(axis.as_int().to_i64());
  if (!axis.is_none() && list[0]->shape_.n) core::axis_in(along, list[0]->shape_.n);
  return core::join(list, along, type);
}
template <class S>
Array stack(const S& arrays, const Int& axis = 0) {
  std::vector<Array> list = core::arrays_in(arrays);
  const int along = core::axis_in(axis.to_i64(), list[0]->shape_.n + 1);
  for (const Array& a : list)
    if (!(a->shape_ == list[0]->shape_)) fail("all input arrays must have the same shape");
  for (Array& a : list) a = core::with_axis(a, along);
  return core::join(list, along);
}
template <class S>
Array vstack(const S& arrays) {
  std::vector<Array> list = core::arrays_in(arrays);
  for (Array& a : list) a = core::at_least(a, 2);
  return core::join(list, 0);
}
template <class S>
Array hstack(const S& arrays) {
  std::vector<Array> list = core::arrays_in(arrays);
  for (Array& a : list) a = core::at_least(a, 1);
  return core::join(list, list[0]->shape_.n == 1 ? 0 : 1);
}
template <class S>
Array column_stack(const S& arrays) {
  std::vector<Array> list = core::arrays_in(arrays);
  for (Array& a : list)
    if (a->shape_.n < 2) a = core::at_least(a, 1)->reshaped({-1, 1});
  return core::join(list, 1);
}
template <class X>
Array atleast_1d(const X& x) { return core::at_least(asarray_of(x), 1); }
template <class X>
Array atleast_2d(const X& x) { return core::at_least(asarray_of(x), 2); }
template <class X, class V>
Array append(const X& x, const V& values, const Any& axis = None) {
  const Array a = asarray_of(x), b = asarray_of(values);
  if (axis.is_none()) return core::join({a->reshaped({-1}), b->reshaped({-1})}, 0);
  return core::join({a, b}, static_cast<int>(axis.as_int().to_i64()));
}
template <class X, class N>
List<Array> array_split(const X& x, const N& parts, const Int& axis = 0) {
  const Array a = asarray_of(x);
  const int along = core::axis_in(axis.to_i64(), a->shape_.n);
  const std::int64_t n = a->shape_[along];
  std::vector<std::int64_t> cuts{0};
  if constexpr (IntLike<N>) {
    const std::int64_t k = Int(parts).to_i64();
    if (k <= 0) fail("number sections must be larger than 0.");
    for (std::int64_t i = 0; i < k; ++i) cuts.push_back(cuts.back() + n / k + (i < n % k));
  } else {
    const Dims at = dims_of(parts);
    for (int i = 0; i < at.n; ++i) cuts.push_back(at[i]);
    cuts.push_back(n);
  }
  List<Array> out = List<Array>::make();
  for (std::size_t i = 0; i + 1 < cuts.size(); ++i) {
    core::Items items;
    for (int d = 0; d < along; ++d) items.push_back({core::Item::Range, 0, py::make<Slice>(None, None)});
    items.push_back({core::Item::Range, 0, py::make<Slice>(Any(Int(cuts[i])), Any(Int(cuts[i + 1])))});
    out.append(core::taken(*a, items));
  }
  return out;
}
template <class X, class N>
List<Array> split(const X& x, const N& parts, const Int& axis = 0) {
  if constexpr (IntLike<N>) {
    const Array a = asarray_of(x);
    const std::int64_t n = a->shape_[core::axis_in(axis.to_i64(), a->shape_.n)], k = Int(parts).to_i64();
    if (k > 0 && n % k) fail("array split does not result in an equal division");
  }
  return array_split(x, parts, axis);
}

// ---- Rearranging ---------------------------------------------------------------------------------------------
template <class X>
Array expand_dims(const X& x, const Int& axis) {
  const Array a = asarray_of(x);
  return core::with_axis(a, core::axis_in(axis.to_i64(), a->shape_.n + 1));
}
template <class X, class S>
Array broadcast_to_(const X& x, const S& shape) { return broadcast_to(asarray_of(x), dims_of(shape)); }
template <class X>
Array flip(const X& x, const Any& axis = None) {
  const Array a = asarray_of(x);
  const unsigned axes = core::axes_of(axis, a->shape_.n);
  Dims t = a->strides;
  char* at = a->p;
  for (int i = 0; i < t.n; ++i)
    if (axes >> i & 1) at += std::max<std::int64_t>(a->shape_[i] - 1, 0) * t[i], t[i] = -t[i];
  return a->view(at, a->shape_, t)->scalar_if_0d();
}
template <class X>
Array flipud(const X& x) { return flip(x, Int(0)); }
template <class X>
Array fliplr(const X& x) { return flip(x, Int(1)); }
template <class X>
Array rot90(const X& x, const Int& k = 1) {
  const Array a = asarray_of(x);
  if (a->shape_.n < 2) fail("Axes must be different.");
  switch (((k.to_i64() % 4) + 4) % 4) {
    case 0: return a->view(a->p, a->shape_, a->strides);
    case 1: return flip(a, Int(1))->swapaxes(0, 1);
    case 2: return flip(flip(a, Int(0)), Int(1));
    default: return flip(a->swapaxes(0, 1), Int(1));
  }
}
template <class X>
Array roll(const X& x, const Int& shift, const Any& axis = None) {
  const Array a = asarray_of(x);
  if (axis.is_none()) return a->shape_.n == 1 ? roll(a, shift, Int(0)) : roll(a->reshaped({-1}), shift, Int(0))->reshaped(a->shape_);
  const int along = core::axis_in(axis.as_int().to_i64(), a->shape_.n);
  const std::int64_t n = a->shape_[along];
  if (n == 0) return a->copy();
  const std::int64_t k = ((shift.to_i64() % n) + n) % n;
  Array which = ndarray::make(Kind::I64, {n});
  for (std::int64_t i = 0; i < n; ++i) reinterpret_cast<std::int64_t*>(which->p)[i] = (i - k + n) % n;
  return a->take(Any(which), Any(Int(along)));
}
template <class X, class S>
Array tile(const X& x, const S& times) {
  Array a = asarray_of(x);
  Dims by = dims_of(times);
  while (by.n < a->shape_.n) by.insert(0, 1);
  while (a->shape_.n < by.n) a = core::with_axis(a, 0);
  for (int i = 0; i < by.n; ++i) {
    if (by[i] == 0) {
      Dims none = a->shape_;
      none[i] = 0;
      a = ndarray::make(a->kind, none);
    } else a = core::join(std::vector<Array>(static_cast<std::size_t>(by[i]), a), i);
  }
  return a;
}
template <class X>
Array diag(const X& x, const Int& k = 0) {
  const Array a = asarray_of(x);
  if (a->shape_.n == 2) return a->diagonal(k);
  if (a->shape_.n != 1) fail("Input must be 1- or 2-d.");
  const std::int64_t shift = k.to_i64(), n = a->shape_[0] + std::abs(shift);
  Array out = ndarray::zeros(a->kind, {n, n});
  Array line = out->diagonal(k);
  core::assign(*line, a);
  return out;
}
namespace core {
PYRT_NP Array triangle(const Array& a, std::int64_t k, bool upper);
}  // namespace core
template <class X>
Array triu(const X& x, const Int& k = 0) { return core::triangle(asarray_of(x), k.to_i64(), true); }
template <class X>
Array tril(const X& x, const Int& k = 0) { return core::triangle(asarray_of(x), k.to_i64(), false); }
template <class X, class I>
Array delete_(const X& x, const I& index, const Any& axis = None) {
  Array a = asarray_of(x);
  if (axis.is_none()) a = a->reshaped({-1});
  const int along = axis.is_none() ? 0 : core::axis_in(axis.as_int().to_i64(), a->shape_.n);
  const std::int64_t n = a->shape_[along];
  Array keep = ones(Int(n), Any(dtype::of(Kind::Bool)));
  core::store(*keep, core::items_of(index), ndarray::number(false));
  return a->take(Any(flatnonzero(keep)), Any(Int(along)));
}
namespace core {
PYRT_NP Array insert_many(const Array& a, const Array& places, const Array& values, int along);
}  // namespace core
template <class X, class I, class V>
Array insert(const X& x, const I& index, const V& values, const Any& axis = None) {
  Array a = asarray_of(x);
  if (axis.is_none()) a = a->reshaped({-1});
  const int along = axis.is_none() ? 0 : core::axis_in(axis.as_int().to_i64(), a->shape_.n);
  const std::int64_t n = a->shape_[along];
  if constexpr (!IntLike<I>)
    if (const Array places = asarray_of(index); places->shape_.n) return core::insert_many(a, places, asarray_of(values), along);
  std::int64_t at = int_(Any(index)).to_i64();
  if (at < -n || at > n) fail<IndexError>("index " + std::to_string(at) + " is out of bounds for axis " + std::to_string(along) + " with size " + std::to_string(n));
  if (at < 0) at += n;
  Array v = core::value_for(values, a->kind);
  if (a->shape_.n == 1) v = v->reshaped({-1});
  else {
    Dims s = a->shape_;
    s[along] = 1;
    v = broadcast_to(v->shape_.n == a->shape_.n - 1 ? core::with_axis(v, along) : v, s);
  }
  const List<Array> sides = array_split(a, List<Int>{Int(at)}, Int(along));
  return core::join({sides[0], v, sides[1]}, along);
}
PYRT_NP Array pad_by(const Any& a, const Any& width, const Str& mode, const Any& constant_values = Any(0), const Any& end_values = Any(0));
template <class X, class W>
Array pad(const X& x, const W& width, const Str& mode = "constant", const Any& value = Int(0)) {
  const Array a = asarray_of(x);
  if (mode.view() != "constant" && mode.view() != "edge") return pad_by(Any(a), Any(width), mode);
  const Array w = broadcast_to(array_of(width, Any(dtype::of(Kind::I64))), Dims{a->shape_.n, 2})->copy();
  const std::int64_t* by = reinterpret_cast<const std::int64_t*>(w->p);
  if (mode.view() == "edge") {
    Array out = a;
    for (int d = 0; d < a->shape_.n; ++d) {
      if (a->shape_[d] == 0 && (by[2 * d] || by[2 * d + 1]))
        fail("can't extend empty axis " + std::to_string(d) + " using modes other than 'constant' or 'empty'");
      Array which = ndarray::make(Kind::I64, {by[2 * d] + a->shape_[d] + by[2 * d + 1]});
      for (std::int64_t i = 0; i < which->shape_[0]; ++i)
        reinterpret_cast<std::int64_t*>(which->p)[i] = std::clamp<std::int64_t>(i - by[2 * d], 0, a->shape_[d] - 1);
      out = out->take(Any(which), Any(Int(d)));
    }
    return out;
  }
  Dims shape = a->shape_;
  for (int d = 0; d < shape.n; ++d) shape[d] += by[2 * d] + by[2 * d + 1];
  if (const Array v = asarray_of(value); v->shape_.n) return pad_by(Any(a), Any(width), mode, value, Any(0));
  Array out = ndarray::make(a->kind, shape);
  core::assign(*out, core::value_for(value, a->kind));
  char* at = out->p;
  for (int d = 0; d < shape.n; ++d) at += by[2 * d] * out->strides[d];
  core::assign(*out->view(at, a->shape_, out->strides), a);
  return out;
}
PYRT_NP VTuple<Array> meshgrid_star(const Str& indexing, const List<Any>& given);
template <class... X>
VTuple<Array> meshgrid(const Str& indexing, const X&... xs) { return meshgrid_star(indexing, List<Any>{Any(xs)...}); }

// ---- Choosing and searching -------------------------------------------------------------------------------------
template <class C, class A, class B>
Array where(const C& condition, const A& a, const B& b) {
  const Array flags = asarray_of(condition)->astype(Kind::Bool);
  const Operand x(a), y(b);
  const Kind k = core::common_kind(x, y);
  const auto wrapped = [k](const Operand& o) {              // where() lets a Python int wrap around
    return o.weak == Operand::WeakInt && is_integer(k) ? ndarray::number(o.i)->astype(k) : o.as(k);
  };
  const Array p = wrapped(x), q = wrapped(y);
  const Dims shape = broadcast(broadcast(flags->shape_, p->shape_), q->shape_);
  Array out = ndarray::make(k, shape);
  const Dims sf = steps_in(*flags, shape), sp = steps_in(*p, shape), sq = steps_in(*q, shape);
  visit(k, [&](auto t) {
    using T = decltype(t);
    loop<4>(shape, {&out->strides, &sf, &sp, &sq}, {out->p, flags->p, p->p, q->p}, [](std::array<char*, 4> at, std::array<std::int64_t, 4> by, std::int64_t n) {
      for (std::int64_t i = 0; i < n; ++i)
        *reinterpret_cast<T*>(at[0] + i * by[0]) = *reinterpret_cast<const T*>(at[1][i * by[1]] ? at[2] + i * by[2] : at[3] + i * by[3]);
    });
  });
  return out;
}
template <class C>
VTuple<Array> where(const C& condition) { return nonzero(condition); }
template <class X>
Array argwhere(const X& x) {
  const std::vector<Array> found = core::nonzero_of(*asarray_of(x));
  if (found.empty()) fail("PyToCPP: np.argwhere of a single number is not supported");
  std::vector<Array> columns;
  for (const Array& f : found) columns.push_back(core::with_axis(f, 1));
  return core::join(columns, 1);
}
namespace core {
PYRT_NP Array unique_values(const Array& a);
PYRT_NP void sort_numbers(Kind k, char* p, std::int64_t n);
struct Unique {
  Array values, first, inverse, counts;
};
template <class X>
Unique unique(const X& x) {
  const Array a = asarray_of(x)->reshaped({-1}), order = a->argsort();
  const Array sorted = a->take(Any(order));
  const std::int64_t n = a->count(), *at = reinterpret_cast<const std::int64_t*>(order->p);
  std::vector<std::int64_t> starts;
  Unique u;
  u.inverse = ndarray::make(Kind::I64, {n});
  visit(a->kind, [&](auto t) {
    using T = decltype(t);
    const T* v = reinterpret_cast<const T*>(sorted->p);
    for (std::int64_t i = 0; i < n; ++i) {
      if (i == 0 || (v[i] != v[i - 1] && (v[i] == v[i] || v[i - 1] == v[i - 1]))) starts.push_back(i);
      reinterpret_cast<std::int64_t*>(u.inverse->p)[at[i]] = static_cast<std::int64_t>(starts.size()) - 1;
    }
  });
  const std::int64_t m = static_cast<std::int64_t>(starts.size());
  Array where_ = ndarray::make(Kind::I64, {m});
  u.counts = ndarray::make(Kind::I64, {m});
  for (std::int64_t i = 0; i < m; ++i) {
    reinterpret_cast<std::int64_t*>(where_->p)[i] = starts[i];
    reinterpret_cast<std::int64_t*>(u.counts->p)[i] = (i + 1 < m ? starts[i + 1] : n) - starts[i];
  }
  u.values = sorted->take(Any(where_));
  u.first = order->take(Any(where_));
  return u;
}
inline void only_true(bool flag, const char* name) {
  if (!flag) fail<TypeError>(std::string("PyToCPP: this function expects ") + name + "=True written out, or no " + name + " at all");
}
}  // namespace core
template <class X>
Array unique(const X& x) {
  const Array a = asarray_of(x);
  return a->count() < 64 ? core::unique(a).values : core::unique_values(a);
}
template <class X>
Tuple<Array, Array> unique_index(const X& x, bool flag) {
  core::only_true(flag, "return_index");
  const core::Unique u = core::unique(x);
  return {u.values, u.first};
}
template <class X>
Tuple<Array, Array> unique_inverse(const X& x, bool flag) {
  core::only_true(flag, "return_inverse");
  const core::Unique u = core::unique(x);
  return {u.values, u.inverse->reshaped(asarray_of(x)->shape_)};
}
template <class X>
Tuple<Array, Array> unique_counts(const X& x, bool flag) {
  core::only_true(flag, "return_counts");
  const core::Unique u = core::unique(x);
  return {u.values, u.counts};
}
template <class X, class V>
Array isin(const X& x, const V& values) {
  const Operand a(x), b(values);
  const Kind k = core::common_kind(a, b);
  const Array sorted = sort(b.as(k)->reshaped({-1}));
  return visit(k, [&](auto t) -> Array {
    using T = decltype(t);
    const T *first = reinterpret_cast<const T*>(sorted->p), *last = first + sorted->count();
    Array out = core::map<T, bool>(*a.as(k), [=](T v) { return std::binary_search(first, last, v, core::before<T>) && v == v; });
    out->scalar = false;
    return out;
  });
}
template <class A, class B>
Array intersect1d(const A& a, const B& b) {
  const Array x = unique(a);
  return core::taken(*x, core::items_of(isin(x, asarray_of(b))));
}
template <class A, class B>
Array setdiff1d(const A& a, const B& b) {
  const Array x = unique(a);
  return core::taken(*x, core::items_of(logical_not(isin(x, asarray_of(b)))));
}
template <class A, class B>
Array union1d(const A& a, const B& b) { return unique(core::join({asarray_of(a)->reshaped({-1}), asarray_of(b)->reshaped({-1})}, 0)); }

// ---- Comparing ------------------------------------------------------------------------------------------------------
template <class A, class B>
Array isclose(const A& a, const B& b, double rtol = 1e-05, double atol = 1e-08, bool equal_nan = false) {
  const Operand p(a), q(b);
  const Array x = p.as(Kind::F64), y = q.as(Kind::F64);
  const Dims shape = broadcast(x->shape_, y->shape_);
  Array out = ndarray::make(Kind::Bool, shape);
  core::apply2<double, bool>(shape, *x, *y, *out, [=](double u, double v) {
    if (u == v) return true;
    if (std::isnan(u) || std::isnan(v)) return equal_nan && std::isnan(u) && std::isnan(v);
    return std::isfinite(v) && std::isfinite(u) && std::fabs(u - v) <= atol + rtol * std::fabs(v);
  });
  return out->scalar_if_0d();
}
template <class A, class B>
bool allclose(const A& a, const B& b, double rtol = 1e-05, double atol = 1e-08, bool equal_nan = false) {
  return isclose(a, b, rtol, atol, equal_nan)->all()->template at<bool>();
}
template <class A, class B>
bool array_equal(const A& a, const B& b) {
  const Array x = asarray_of(a), y = asarray_of(b);
  return x->shape_ == y->shape_ && binary(Op::Eq, x, y)->all()->template at<bool>();
}

// ---- Statistics -----------------------------------------------------------------------------------------------------
namespace core {
// f(numbers of the line in order, has it a nan?, where the results go) for each line along `axis`.
template <class T, class F>
Array sorted_lines(const Array& input, const Any& axis, Kind to, std::int64_t many, bool keepdims, F f) {
  Array a = input->astype(kind_of<T>);
  if (axis.is_none() || a->shape_.n == 0) a = a->reshaped({-1});
  const int along = axis.is_none() ? 0 : axis_in(axis.as_int().to_i64(), a->shape_.n);
  Dims shape = a->shape_, full, steps;
  shape.erase(along);
  full.push(many);
  for (int i = 0; i < shape.n; ++i) full.push(shape[i]);
  Array out = ndarray::make(to, full);
  steps = out->strides;
  steps.erase(0);
  const std::int64_t each = shape.product() * size_of(to);
  const Array first = out->view(out->p, shape, steps);
  std::vector<T> line;
  lines(*a, along, *first, 0, [&](const char* p, std::int64_t step, std::int64_t n, char* q) {
    line.clear();
    bool bad = n == 0;
    for (std::int64_t i = 0; i < n; ++i) {
      const T v = *reinterpret_cast<const T*>(p + i * step);
      if (v != v) bad = true;
      else line.push_back(v);
    }
    if constexpr (std::same_as<T, bool>) std::sort(line.begin(), line.end());
    else if (std::ssize(line) < 1500) std::sort(line.begin(), line.end());
    else sort_numbers(kind_of<T>, reinterpret_cast<char*>(line.data()), std::ssize(line));
    f(line, bad, q, each);
  });
  if (!keepdims) return out;
  Dims kept = input->shape_;
  for (int i = 0; i < kept.n; ++i)
    if (axis.is_none() || i == along) kept[i] = 1;
  return out->reshaped(kept);
}
PYRT_NP Array one_result(const Array& out, bool keepdims);
// q goes from 0 to 1.  The type of the numbers, the type of q and the order of the steps are numpy's.
template <class T, class P>
Array quantiles(const Array& a, const Array& q, const Any& axis, bool scalar) {
  using R = std::common_type_t<T, P>;
  const Array places = q->astype(kind_of<P>)->reshaped({-1});
  const P* at = reinterpret_cast<const P*>(places->p);
  const std::int64_t many = places->count();
  const Array out = sorted_lines<T>(a, axis, kind_of<R>, many, false, [&](const std::vector<T>& line, bool bad, char* to, std::int64_t each) {
    for (std::int64_t i = 0; i < many; ++i) {
      R& r = *reinterpret_cast<R*>(to + i * each);
      if (bad) {
        r = std::numeric_limits<R>::quiet_NaN();
        continue;
      }
      const P place = static_cast<P>(line.size() - 1) * at[i], low = std::floor(place), t = place - low;
      const std::size_t j = static_cast<std::size_t>(low), k = std::min(j + 1, line.size() - 1);
      const T x = line[j], y = line[k], d = y - x;
      r = t >= P(0.5) ? R(y) - R(d) * (R(1) - R(t)) : R(x) + R(d) * R(t);
    }
  });
  return scalar ? one_result(out, false) : out;
}
template <class X, class Q>
Array quantile(const X& x, const Q& q, double top, const Any& axis) {
  const Array a = asarray_of(x);
  if (a->kind == Kind::Bool) no_loop("subtract");
  const bool small = a->kind == Kind::F32;
  Array part = asarray_of(q);
  const bool scalar = part->shape_.n == 0;
  bool weak = Number<Q>;                                    // a Python number takes the type of the array
  if constexpr (std::same_as<Q, Any>) weak = q.is_int() || q.is_float() || q.is_bool();
  const Kind k = small && (weak || part->kind == Kind::F32) ? Kind::F32 : Kind::F64;
  part = part->astype(k);
  if (top != 1) part = binary(Op::Div, part, top);
  const Array inside = binary(Op::And, binary(Op::Ge, part, 0.0), binary(Op::Le, part, 1.0));
  if (!inside->all()->at<bool>()) fail(top != 1 ? "Percentiles must be in the range [0, 100]" : "Quantiles must be in the range [0, 1]");
  if (!small) return quantiles<double, double>(a, part, axis, scalar);
  return k == Kind::F32 ? quantiles<float, float>(a, part, axis, scalar) : quantiles<float, double>(a, part, axis, scalar);
}
template <class T>
Array median(const Array& a, const Any& axis, bool keepdims) {
  return one_result(sorted_lines<T>(a, axis, kind_of<T>, 1, keepdims, [](const std::vector<T>& line, bool bad, char* to, std::int64_t) {
    const std::size_t n = line.size();
    *reinterpret_cast<T*>(to) = bad ? std::numeric_limits<T>::quiet_NaN() : n % 2 ? line[n / 2] : (line[n / 2 - 1] + line[n / 2]) / T(2);
  }), keepdims);
}
}  // namespace core
template <class X>
Array median(const X& x, const Any& axis = None, bool keepdims = false) {
  const Array a = asarray_of(x);
  return a->kind == Kind::F32 ? core::median<float>(a, axis, keepdims) : core::median<double>(a, axis, keepdims);
}
template <class X, class Q>
Array quantile(const X& x, const Q& q, const Any& axis = None) { return core::quantile(x, q, 1, axis); }
template <class X, class Q>
Array percentile(const X& x, const Q& q, const Any& axis = None) { return core::quantile(x, q, 100, axis); }
template <class X>
Array average(const X& x, const Any& axis = None, const Any& weights = None) {
  const Array a = asarray_of(x);
  if (weights.is_none()) return a->mean(axis);
  Array w = asarray_of(weights);
  if (!(w->shape_ == a->shape_)) {
    if (axis.is_none()) fail<TypeError>("Axis must be specified when shapes of a and weights differ.");
    const int along = core::axis_in(axis.as_int().to_i64(), a->shape_.n);
    if (w->shape_.n != 1 || w->shape_[0] != a->shape_[along]) fail("Shape of weights must be consistent with shape of a along specified axis.");
    Dims s, t;
    for (int i = 0; i < a->shape_.n; ++i) s.push(i == along ? w->shape_[0] : 1), t.push(i == along ? w->strides[0] : 0);
    w = broadcast_to(w->view(w->p, s, t), a->shape_);
  }
  const Array scale = w->sum(axis, Any(dtype::of(Kind::F64)));
  if (binary(Op::Eq, scale, 0.0)->any()->at<bool>()) fail<ZeroDivisionError>("Weights sum to zero, can't be normalized");
  return binary(Op::Div, binary(Op::Mul, a, w)->astype(Kind::F64)->sum(axis), scale);
}
#define PYRT_NP_NAN(name, method, fill)                                                                     \
  template <class X>                                                                                        \
  Array name(const X& x, const Any& axis = None) {                                                          \
    const Array a = asarray_of(x);                                                                          \
    return is_float(a->kind) ? where(isnan(a), Operand(fill).as(a->kind), a)->method(axis) : a->method(axis); \
  }
PYRT_NP_NAN(nansum, sum, 0.0)
PYRT_NP_NAN(nanprod, prod, 1.0)
PYRT_NP_NAN(nanmax_, max, -inf)
PYRT_NP_NAN(nanmin_, min, inf)
#undef PYRT_NP_NAN
template <class X>
Array nanmax(const X& x, const Any& axis = None) {
  const Array a = asarray_of(x), r = nanmax_(a, axis);
  return is_float(a->kind) ? where(isnan(a)->all(axis), Operand(nan).as(a->kind), r)->scalar_if_0d() : r;
}
template <class X>
Array nanmin(const X& x, const Any& axis = None) {
  const Array a = asarray_of(x), r = nanmin_(a, axis);
  return is_float(a->kind) ? where(isnan(a)->all(axis), Operand(nan).as(a->kind), r)->scalar_if_0d() : r;
}
template <class X>
Array nanmean(const X& x, const Any& axis = None) {
  const Array a = asarray_of(x);
  if (!is_float(a->kind)) return a->mean(axis);
  return binary(Op::Div, nansum(a, axis), logical_not(isnan(a))->sum(axis)->astype(a->kind));
}
template <class X>
Array diff(const X& x, const Int& n = 1, const Int& axis = -1) {
  Array a = asarray_of(x);
  if (a->shape_.n == 0) fail("diff requires input that is at least one dimensional");
  const int along = core::axis_in(axis.to_i64(), a->shape_.n);
  for (std::int64_t i = n.to_i64(); i > 0; --i) {
    Dims s = a->shape_;
    s[along] = std::max<std::int64_t>(s[along] - 1, 0);
    a = binary(a->kind == Kind::Bool ? Op::Ne : Op::Sub, a->view(a->p + a->strides[along], s, a->strides), a->view(a->p, s, a->strides));
  }
  return a;
}
template <class X, class P, class F>
Array interp(const X& x, const P& xp, const F& fp) {
  const Array q = asarray_of(x)->astype(Kind::F64), a = asarray_of(xp)->astype(Kind::F64), b = asarray_of(fp)->astype(Kind::F64);
  const std::int64_t n = a->count();
  if (n != b->count()) fail("fp and xp are not of the same length.");
  if (n == 0) fail("array of sample points is empty");
  const double *px = reinterpret_cast<const double*>(a->p), *py_ = reinterpret_cast<const double*>(b->p);
  return core::map<double, double>(*q, [=](double v) {
    if (std::isnan(v)) return v;
    if (v > px[n - 1]) return py_[n - 1];
    if (v < px[0]) return py_[0];
    const std::int64_t j = std::upper_bound(px, px + n, v) - px - 1;
    if (j == n - 1 || px[j] == v) return py_[j];
    const double slope = (py_[j + 1] - py_[j]) / (px[j + 1] - px[j]);
    return slope * (v - px[j]) + py_[j];
  });
}
template <class Y>
Array trapezoid(const Y& y, const Any& x = None, double dx = 1.0) {
  const Array a = asarray_of(y);
  if (a->shape_.n != 1) fail("PyToCPP: np.trapezoid supports arrays with one dimension only");
  Dims s = a->shape_;
  s[0] = std::max<std::int64_t>(s[0] - 1, 0);
  const Array both = binary(Op::Add, a->view(a->p + a->strides[0], s, a->strides), a->view(a->p, s, a->strides));
  return binary(Op::Div, x.is_none() ? binary(Op::Mul, dx, both) : binary(Op::Mul, diff(asarray_of(x)), both), 2.0)->sum();
}
template <class X>
Array bincount(const X& x, const Any& weights = None, const Int& minlength = 0) {
  const Array a = asarray_of(x);
  if (a->shape_.n != 1) fail("object of too small depth for desired array");
  if (is_float(a->kind) && a->count()) fail<TypeError>(std::string("Cannot cast array data from dtype('") + name_of(a->kind) + "') to dtype('int64') according to the rule 'safe'");
  const Array v = a->astype(Kind::I64);
  const std::int64_t *p = reinterpret_cast<const std::int64_t*>(v->p), n = v->count();
  std::int64_t size = minlength.to_i64();
  for (std::int64_t i = 0; i < n; ++i) {
    if (p[i] < 0) fail("'list' argument must have no negative elements");
    size = std::max(size, p[i] + 1);
  }
  if (weights.is_none()) {
    Array out = ndarray::zeros(Kind::I64, {size});
    for (std::int64_t i = 0; i < n; ++i) ++reinterpret_cast<std::int64_t*>(out->p)[p[i]];
    return out;
  }
  const Array w = asarray_of(weights)->astype(Kind::F64);
  if (w->count() != n) fail("The weights and list don't have the same length.");
  Array out = ndarray::zeros(Kind::F64, {size});
  for (std::int64_t i = 0; i < n; ++i) reinterpret_cast<double*>(out->p)[p[i]] += reinterpret_cast<const double*>(w->p)[i];
  return out;
}
template <class X, class B>
Tuple<Array, Array> histogram(const X& x, const B& bins, const Any& range = None) {
  const Array a = asarray_of(x)->reshaped({-1})->astype(Kind::F64);
  const double* p = reinterpret_cast<const double*>(a->p);
  const std::int64_t n = a->count();
  Array edges;
  if constexpr (IntLike<B>) {
    const std::int64_t k = Int(bins).to_i64();
    if (k < 1) fail("`bins` must be positive, when an integer");
    double low = 0, high = 1;
    if (!range.is_none()) low = float_(range.getitem(Int(0))), high = float_(range.getitem(Int(1)));
    else if (n) low = a->min()->py_float(), high = a->max()->py_float();
    if (low > high) fail("max must be larger than min in range parameter.");
    if (low == high) low -= 0.5, high += 0.5;
    edges = linspace(low, high, Int(k + 1));
    Array counts = ndarray::zeros(Kind::I64, {k});
    const double* e_ = reinterpret_cast<const double*>(edges->p);
    for (std::int64_t i = 0; i < n; ++i) {
      if (!(p[i] >= low && p[i] <= high)) continue;
      std::int64_t j = static_cast<std::int64_t>((p[i] - low) / (high - low) * static_cast<double>(k));
      if (j == k) --j;
      if (p[i] < e_[j]) --j;
      else if (p[i] >= e_[j + 1] && j != k - 1) ++j;
      ++reinterpret_cast<std::int64_t*>(counts->p)[j];
    }
    return {counts, edges};
  } else {
    const Array given = asarray_of(bins);
    edges = given->astype(Kind::F64);
    const double* e_ = reinterpret_cast<const double*>(edges->p);
    const std::int64_t m = edges->count();
    Array counts = ndarray::zeros(Kind::I64, {std::max<std::int64_t>(m - 1, 0)});
    for (std::int64_t i = 0; i < n; ++i) {
      if (!(p[i] >= e_[0] && p[i] <= e_[m - 1])) continue;
      const std::int64_t j = p[i] == e_[m - 1] ? m - 2 : std::upper_bound(e_, e_ + m, p[i]) - e_ - 1;
      ++reinterpret_cast<std::int64_t*>(counts->p)[j];
    }
    return {counts, given};
  }
}
template <class X, class B>
Array digitize(const X& x, const B& bins, bool right = false) {
  const Array edges = asarray_of(bins);
  if (edges->shape_.n != 1) fail("object too deep for desired array");
  const std::int64_t n = edges->count();
  if (const Array steps = diff(edges); n > 1 && !binary(Op::Ge, steps, 0.0)->all()->template at<bool>()) {
    if (!binary(Op::Le, steps, 0.0)->all()->template at<bool>()) fail("bins must be monotonically increasing or decreasing");
    return binary(Op::Sub, Int(n), flip(edges)->searchsorted(Any(asarray_of(x)), right ? "left" : "right"))->scalar_if_0d();
  }
  return edges->searchsorted(Any(asarray_of(x)), right ? "left" : "right")->scalar_if_0d();
}
template <class A, class B>
Array cross(const A& a, const B& b) {
  const Array x = asarray_of(a), y = asarray_of(b);
  if (x->shape_.n == 0 || y->shape_.n == 0) fail("At least one array has zero dimension");
  const int nx = x->shape_.n - 1, ny = y->shape_.n - 1;
  if ((x->shape_[nx] != 3 && x->shape_[nx] != 2) || (y->shape_[ny] != 3 && y->shape_[ny] != 2)) fail("incompatible dimensions for cross product\n(dimension must be 2 or 3)");
  if (x->shape_[nx] != 3 || y->shape_[ny] != 3) fail("PyToCPP: np.cross supports vectors of length 3 only");
  const auto at = [](const Array& v, int i) {
    Dims s = v->shape_, t = v->strides;
    const int d = s.n - 1;
    const std::int64_t by = t[d];
    s.erase(d), t.erase(d);
    return v->view(v->p + i * by, s, t);
  };
  const auto part = [&](int i, int j) { return binary(Op::Sub, binary(Op::Mul, at(x, i), at(y, j)), binary(Op::Mul, at(x, j), at(y, i))); };
  return stack(std::array<Array, 3>{part(1, 2), part(2, 0), part(0, 1)}, -1);
}
template <class P, class X>
Array polyval(const P& p, const X& x) {
  const Array c = asarray_of(p), v = asarray_of(x);
  Array y = ndarray::zeros(v->kind, v->shape_);
  for (Array k; const Any& each : c->tolist()) y = binary(Op::Add, binary(Op::Mul, y, v), Operand(each));
  return y->scalar_if_0d();
}
template <class A, class B>
Array convolve(const A& a, const B& b, const Str& mode = "full") {
  Array x = asarray_of(a), y = asarray_of(b);
  const Kind k = core::joined_kind(x->kind, y->kind);
  if (x->count() < y->count()) std::swap(x, y);
  x = x->astype(k), y = y->astype(k);
  const std::int64_t n = x->count(), m = y->count();
  if (m == 0) fail("v cannot be empty");
  Array out = ndarray::zeros(k, {n + m - 1});
  visit(k, [&](auto t) {
    using T = decltype(t);
    const T *p = reinterpret_cast<const T*>(x->p), *q = reinterpret_cast<const T*>(y->p);
    for (std::int64_t i = 0; i < n + m - 1; ++i) {
      T sum{};
      for (std::int64_t j = std::max<std::int64_t>(0, i - m + 1); j <= std::min(i, n - 1); ++j) sum = static_cast<T>(sum + p[j] * q[i - j]);
      reinterpret_cast<T*>(out->p)[i] = sum;
    }
  });
  const std::string_view how = mode.view();
  if (how == "full") return out;
  const std::int64_t from = how == "same" ? (m - 1) / 2 : m - 1, size = how == "same" ? n : n - m + 1;
  if (how != "same" && how != "valid") fail("mode must be one of 'valid', 'same', or 'full' (got '" + mode.to_std() + "')");
  return out->view(out->p + from * size_of(k), {size}, out->strides)->copy();
}

PYRT_NP void set_printoptions(const Any& precision = None, const Any& threshold = None, const Any& edgeitems = None, const Any& linewidth = None, const Any& suppress = None);

// ---- By name, for a value in a py::Any -------------------------------------------------------------------------------
}  // namespace py::numpy

#include "mod_numpy_more.hpp"
#include "mod_numpy_files.hpp"
#include "mod_numpy_extra.hpp"

#if !defined(PYRT_NUMPY_OBJECT) || PYRT_NUMPY_OBJECT == 1
#include "mod_numpy_ops_impl.hpp"
#endif
#if !defined(PYRT_NUMPY_OBJECT) || PYRT_NUMPY_OBJECT == 2
#include "mod_numpy_core_impl.hpp"
#include "mod_numpy_more_impl.hpp"
#endif
#if !defined(PYRT_NUMPY_OBJECT) || PYRT_NUMPY_OBJECT == 3
#include "mod_numpy_files_impl.hpp"
#include "mod_numpy_impl.hpp"
#endif
#if !defined(PYRT_NUMPY_OBJECT) || PYRT_NUMPY_OBJECT == 4
#include "mod_numpy_extra_impl.hpp"
#endif
#if defined(PYRT_NUMPY_OBJECT) && PYRT_NUMPY_OBJECT == 4
#include "mod_numpy_distributions.hpp"
#include "mod_numpy_distributions_impl.hpp"
#endif
