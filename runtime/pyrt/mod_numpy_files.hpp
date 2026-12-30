// numpy, part 5: np.mgrid and np.r_, the ways to call np.add and the like, and files of numbers.
#pragma once

#include "file.hpp"

namespace py::numpy {

// ---- np.mgrid[0:2, 0:3], np.ogrid, np.r_[1:4, 7], np.c_[a, b] ------------------------------------------------
namespace types {
class nd_grid final : public Object {
 public:
  enum Way { Full, Rows, Columns };
  Way way;
  explicit nd_grid(Way w) : way(w) {}
  Str py_type_name() override { return way == Full ? "MGridClass" : way == Rows ? "RClass" : "CClass"; }
  Any py_getitem(const Any& key) override;
};
}  // namespace types
using types::nd_grid;
namespace types {
class open_grid final : public Object {
 public:
  Str py_type_name() override { return "OGridClass"; }
  Any py_getitem(const Any& key) override;
};
}  // namespace types
using types::open_grid;
inline const Ref<open_grid> ogrid{new open_grid()};
inline const Ref<nd_grid> mgrid{new nd_grid(nd_grid::Full)}, r_{new nd_grid(nd_grid::Rows)},
    c_{new nd_grid(nd_grid::Columns)};

namespace core {
PYRT_NP Array range_of(const Any& k);
template <class K>
std::vector<Any> keys_of(const K& key) {
  std::vector<Any> out;
  if constexpr (is_fixed_tuple<K>) each_item(key, [&](const auto& k) { out.push_back(Any(k)); });
  else {
    const Any k(key);
    if (Object* o = k.object(); o && !detail::object_cast<ndarray>(o) && o->py_type_name() == "tuple")
      for (Any x : k) out.push_back(x);
    else out.push_back(k);
  }
  return out;
}
PYRT_NP std::vector<Array> ranges_of(const std::vector<Any>& keys, bool open);
PYRT_NP Array grid(const nd_grid& g, const std::vector<Any>& keys);
}  // namespace core
inline Any nd_grid::py_getitem(const Any& key) { return core::grid(*this, core::keys_of(key)); }

// ---- np.add(a, b, out=c), np.add.at, np.add.reduce ... --------------------------------------------------------
// The translator writes np.add.at(a, i, b) as add_at(a, i, b).
#define PYRT_NP_CALLS(name, op)                                                                                      \
  template <class A, class B, class C>                                                                               \
  C name##_out(const A& a, const B& b, const C& out) { return core::into(Op::op, out, Operand(a), Operand(b)); }                         \
  template <class A, class B>                                                                                        \
  Array name##_outer(const A& a, const B& b) {                                                                       \
    const Array x = asarray_of(a), y = asarray_of(b);                                                                \
    Dims s = x->shape_;                                                                                              \
    for (int i = 0; i < y->shape_.n; ++i) s.push(1);                                                                 \
    return numpy::name(x->reshaped(s), y);                                                                                  \
  }                                                                                                                  \
  template <class K, class B>                                                                                        \
  void name##_at(const Array& a, const K& key, const B& b) {                                                         \
    core::at_places(*a, core::items_of(key), asarray_of(b), [](const Array& x, const Array& y) { return numpy::name(x, y); }); \
  }
namespace core {
PYRT_NP Array into(Op op, const Array& out, const Operand& a, const Operand& b);
template <class F>
void at_places(ndarray& a, const Items& items, const Array& values, F f) {
  const Place place = find(a, items);                       // the same place may be there more than once
  const Dims& shape = place.listed ? place.shape : place.view->shape_;
  const Array v = broadcast_to(values, shape)->copy();
  if (!a.writeable) fail("assignment destination is read-only");
  const std::int64_t size = size_of(v->kind);
  const auto one = [&](char* q, std::int64_t i) {
    const Array x = place.view->element(q), y = v->element(v->p + i * size);
    const Array r = f(x, y);
    if (is_float(r->kind) && !is_float(a.kind))
      fail<TypeError>("Cannot cast ufunc 'add' output from " + dtype::of(r->kind)->py_repr().to_std() + " to " + dtype::of(a.kind)->py_repr().to_std() +
                      " with casting rule 'same_kind'");
    std::memcpy(q, r->astype(a.kind)->p, static_cast<std::size_t>(size_of(a.kind)));
  };
  if (place.listed) {
    for (std::size_t i = 0; i < place.offsets.size(); ++i) one(place.view->p + place.offsets[i], static_cast<std::int64_t>(i));
    return;
  }
  std::int64_t i = 0;
  for (const VTuple<Int>& at : every_index(shape)) {
    char* q = place.view->p;
    int d = 0;
    for (const Int& n : at) q += n.to_i64() * place.view->strides[d++];
    one(q, i++);
  }
}
}  // namespace core
PYRT_NP_CALLS(add, Add) PYRT_NP_CALLS(subtract, Sub) PYRT_NP_CALLS(multiply, Mul) PYRT_NP_CALLS(divide, Div)
PYRT_NP_CALLS(maximum, Max) PYRT_NP_CALLS(minimum, Min) PYRT_NP_CALLS(power, Pow)
#undef PYRT_NP_CALLS
template <class X> Array add_reduce(const X& x, const Any& axis = Any(0)) { return asarray_of(x)->sum(axis); }
template <class X> Array multiply_reduce(const X& x, const Any& axis = Any(0)) { return asarray_of(x)->prod(axis); }
template <class X> Array maximum_reduce(const X& x, const Any& axis = Any(0)) { return asarray_of(x)->max(axis); }
template <class X> Array minimum_reduce(const X& x, const Any& axis = Any(0)) { return asarray_of(x)->min(axis); }
template <class X> Array logical_and_reduce(const X& x, const Any& axis = Any(0)) { return asarray_of(x)->all(axis); }
template <class X> Array logical_or_reduce(const X& x, const Any& axis = Any(0)) { return asarray_of(x)->any(axis); }
template <class X> Array add_accumulate(const X& x, const Any& axis = Any(0)) { return asarray_of(x)->cumsum(axis); }
template <class X> Array multiply_accumulate(const X& x, const Any& axis = Any(0)) { return asarray_of(x)->cumprod(axis); }
namespace core {
PYRT_NP Array best_so_far(const Array& given, const Any& axis, bool most);
PYRT_NP Array bits_together(const Array& given, const Any& axis, Op op);
}  // namespace core
template <class X> Array maximum_accumulate(const X& x, const Any& axis = Any(0)) { return core::best_so_far(asarray_of(x), axis, true); }
template <class X> Array minimum_accumulate(const X& x, const Any& axis = Any(0)) { return core::best_so_far(asarray_of(x), axis, false); }

template <class X> Array bitwise_and_reduce(const X& x, const Any& axis = Any(0)) { return core::bits_together(asarray_of(x), axis, Op::And); }
template <class X> Array bitwise_or_reduce(const X& x, const Any& axis = Any(0)) { return core::bits_together(asarray_of(x), axis, Op::Or); }
template <class X> Array bitwise_xor_reduce(const X& x, const Any& axis = Any(0)) { return core::bits_together(asarray_of(x), axis, Op::Xor); }

// ---- Files: np.save, np.load (.npy), np.savetxt, np.loadtxt -----------------------------------------------------
namespace core {
inline bool is_path(const Any& file) { return file.is_str() || (file.object() && file.object()->py_hasattr("__fspath__")); }
inline Str path_of(const Any& file) { return file.is_str() ? file.as_str() : cast<Str>(file.call_method("__fspath__")); }
}  // namespace core
PYRT_NP void save(const Any& file, const Any& data);
PYRT_NP Array load(const Any& file);
PYRT_NP void savetxt(const Any& file, const Any& data, const Any& fmt = Any("%.18e"), const Str& delimiter = " ", const Str& newline = "\n",
                    const Str& header = "", const Str& footer = "", const Str& comments = "# ");
PYRT_NP Array loadtxt(const Any& file, const Any& type = None, const Any& comments = Any("#"), const Any& delimiter = None, const Int& skiprows = 0,
                     const Any& usecols = None, bool unpack = false, const Int& ndmin = 0, const Any& max_rows = None);
}  // namespace py::numpy

namespace py {
template <class K>
numpy::Array index(const Ref<numpy::nd_grid>& g, const K& key) { return numpy::core::grid(*g, numpy::core::keys_of(key)); }
template <class K>
Any index(const Ref<numpy::open_grid>& g, const K& key) { return g->py_getitem(Any(key)); }
}  // namespace py
