// numpy, part 6: more functions: pictures (windows that slide, padding), signals, statistics, choosing and
// putting, and np.savez.  The bodies are in mod_numpy_extra_impl.hpp.  A parameter of type Any takes
// whatever np.asarray takes.
#pragma once

namespace py::numpy {
namespace core {
inline bool is_list(const Any& x) {                         // an array with axes, a list or a tuple
  auto* a = detail::object_cast<ndarray>(x.object());
  return a ? a->shape_.n > 0 : x.object() && !x.is_int() && !x.is_str();
}
PYRT_NP Array masked_into(const Array& result, const Array& out, const Any& where, const char* name);
PYRT_NP std::vector<Array> gradients(const Array& f, const std::vector<Any>& spacing, const Any& axis, int edge_order);
PYRT_NP Array insert_many(const Array& a, const Array& places, const Array& values, int along);
PYRT_NP Dims together(const std::vector<Dims>& shapes);
PYRT_NP VTuple<Array> tuple_of(const std::vector<Array>& list);
}  // namespace core

// ---- np.log(x, out=y, where=m), np.divide(a, b, out=c, where=m) -------------------------------------------------
#define PYRT_NP_INTO(name)                                                                                    \
  template <class X>                                                                                          \
  Array name##_into(const X& x, const Array& out, const Any& where = true) { return core::masked_into(numpy::name(x), out, where, #name); }
PYRT_NP_INTO(sqrt) PYRT_NP_INTO(exp) PYRT_NP_INTO(log) PYRT_NP_INTO(log2) PYRT_NP_INTO(log10) PYRT_NP_INTO(log1p)
PYRT_NP_INTO(sin) PYRT_NP_INTO(cos) PYRT_NP_INTO(tanh) PYRT_NP_INTO(absolute) PYRT_NP_INTO(negative) PYRT_NP_INTO(square)
PYRT_NP_INTO(reciprocal) PYRT_NP_INTO(floor)
#undef PYRT_NP_INTO
#define PYRT_NP_INTO(name)                                                                                    \
  template <class A, class B>                                                                                 \
  Array name##_where(const A& a, const B& b, const Array& out, const Any& where) { return core::masked_into(numpy::name(a, b), out, where, #name); }
PYRT_NP_INTO(add) PYRT_NP_INTO(subtract) PYRT_NP_INTO(multiply) PYRT_NP_INTO(divide)
#undef PYRT_NP_INTO
PYRT_NP Array clip_out(const Any& a, const Any& low, const Any& high, const Array& out);

// ---- Statistics ---------------------------------------------------------------------------------------------------
PYRT_NP Array max_initial(const Any& a, const Any& axis, bool keepdims, const Any& initial);
PYRT_NP Array min_initial(const Any& a, const Any& axis, bool keepdims, const Any& initial);
namespace core {
inline Array kept(const Array& r, const Array& a, const Any& axis, bool keepdims) {
  if (!keepdims) return r;
  Dims shape = a->shape_;
  const auto axes = axes_of(axis, shape.n);
  for (int i = 0; i < shape.n; ++i)
    if (axes >> i & 1) shape[i] = 1;
  return r->reshaped(shape);
}
}  // namespace core
#define PYRT_NP_KEEP(name) \
  inline Array name##_keep(const Any& a, const Any& axis, bool keepdims) { return core::kept(name(a, axis), asarray_of(a), axis, keepdims); }
PYRT_NP_KEEP(nansum) PYRT_NP_KEEP(nanprod) PYRT_NP_KEEP(nanmax) PYRT_NP_KEEP(nanmin) PYRT_NP_KEEP(nanmean)
#undef PYRT_NP_KEEP
inline Array nanvar_keep(const Any& a, const Any& axis, double ddof, bool keepdims) { return core::kept(nanvar(a, axis, None, ddof), asarray_of(a), axis, keepdims); }
inline Array nanstd_keep(const Any& a, const Any& axis, double ddof, bool keepdims) { return core::kept(nanstd(a, axis, None, ddof), asarray_of(a), axis, keepdims); }
PYRT_NP Array nanmedian(const Any& a, const Any& axis = None, bool keepdims = false);
PYRT_NP Array nanquantile(const Any& a, const Any& q, const Any& axis = None, bool keepdims = false);
PYRT_NP Array nanpercentile(const Any& a, const Any& q, const Any& axis = None, bool keepdims = false);
PYRT_NP Array quantile_by(const Any& a, const Any& q, const Any& axis = None, const Str& method = "linear", bool keepdims = false);
PYRT_NP Array percentile_by(const Any& a, const Any& q, const Any& axis = None, const Str& method = "linear", bool keepdims = false);
PYRT_NP Tuple<Array, Array> average_returned(const Any& a, const Any& axis, const Any& weights, bool returned);
PYRT_NP Tuple<Array, Array, Array> histogram2d(const Any& x, const Any& y, const Any& bins = Any(10), const Any& range = None, bool density = false, const Any& weights = None);
PYRT_NP Array histogram_bin_edges(const Any& a, const Any& bins = Any(10), const Any& range = None);
PYRT_NP Tuple<Array, Array> histogram_by(const Any& a, const Any& bins = Any(10), const Any& range = None, bool density = false, const Any& weights = None);
PYRT_NP Array cumulative_sum(const Any& x, const Any& axis = None, const Any& type = None, bool include_initial = false);
PYRT_NP Array cumulative_prod(const Any& x, const Any& axis = None, const Any& type = None, bool include_initial = false);
// np.unique with several answers, or along an axis: `answers` has a bit for index, inverse and counts.
namespace core {
PYRT_NP std::vector<Array> unique_along(const Array& a, const Any& axis, unsigned answers);
}  // namespace core
inline Array unique_axis(const Any& a, const Any& axis) { return core::unique_along(asarray_of(a), axis, 0)[0]; }
#define PYRT_NP_UNIQUE2(name, bits, text)                                                                       \
  inline Tuple<Array, Array> name(const Any& a, bool flag, const Any& axis) {                                 \
    core::only_true(flag, text);                                                                              \
    const std::vector<Array> u = core::unique_along(asarray_of(a), axis, bits);                               \
    return {u[0], u[1]};                                                                                      \
  }
PYRT_NP_UNIQUE2(unique_index_axis, 1, "return_index")
PYRT_NP_UNIQUE2(unique_inverse_axis, 2, "return_inverse")
PYRT_NP_UNIQUE2(unique_counts_axis, 4, "return_counts")
#undef PYRT_NP_UNIQUE2
#define PYRT_NP_UNIQUE3(name, bits, first, second)                                                              \
  inline Tuple<Array, Array, Array> name(const Any& a, bool one, bool two, const Any& axis = None) {           \
    core::only_true(one, first), core::only_true(two, second);                                                \
    const std::vector<Array> u = core::unique_along(asarray_of(a), axis, bits);                               \
    return {u[0], u[1], u[2]};                                                                                \
  }
PYRT_NP_UNIQUE3(unique_index_inverse, 3, "return_index", "return_inverse")
PYRT_NP_UNIQUE3(unique_index_counts, 5, "return_index", "return_counts")
PYRT_NP_UNIQUE3(unique_inverse_counts, 6, "return_inverse", "return_counts")
#undef PYRT_NP_UNIQUE3
inline Tuple<Array, Array, Array, Array> unique_all(const Any& a, bool index, bool inverse, bool counts, const Any& axis = None) {
  core::only_true(index, "return_index"), core::only_true(inverse, "return_inverse"), core::only_true(counts, "return_counts");
  const std::vector<Array> u = core::unique_along(asarray_of(a), axis, 7);
  return {u[0], u[1], u[2], u[3]};
}

// ---- Slopes ---------------------------------------------------------------------------------------------------------
inline Array gradient(const Any& f, const Any& spacing = None, const Any& axis = None, const Int& edge_order = 1) {
  std::vector<Any> by;
  if (!spacing.is_none()) by.push_back(spacing);
  const std::vector<Array> out = core::gradients(asarray_of(f), by, axis, static_cast<int>(edge_order.to_i64()));
  if (out.size() != 1) fail("PyToCPP: np.gradient of an array with several axes gives a tuple: write it as `gy, gx = np.gradient(a)`, or use axis=");
  return out[0];
}
template <class... S>
VTuple<Array> gradient_all(const Any& axis, const Int& edge_order, const Any& f, const S&... spacing) {
  const Array a = asarray_of(f);
  const std::vector<Array> out = core::gradients(a, {Any(spacing)...}, axis, static_cast<int>(edge_order.to_i64()));
  if (out.size() == 1) fail("PyToCPP: np.gradient along one axis gives one array, which cannot be unpacked here: store it in a variable first");
  return core::tuple_of(out);
}

inline VTuple<Array> gradient_two(const Any& f, const Any& dy, const Any& dx, const Any& axis = None, const Int& edge_order = 1) { return gradient_all(axis, edge_order, f, dy, dx); }
inline VTuple<Array> gradient_three(const Any& f, const Any& dz, const Any& dy, const Any& dx, const Any& axis = None, const Int& edge_order = 1) {
  return gradient_all(axis, edge_order, f, dz, dy, dx);
}

// ---- Signals ----------------------------------------------------------------------------------------------------------
PYRT_NP Array hanning(const Int& m);
PYRT_NP Array hamming(const Int& m);
PYRT_NP Array blackman(const Int& m);
PYRT_NP Array bartlett(const Int& m);
PYRT_NP Array sinc(const Any& x);
PYRT_NP Array correlate(const Any& a, const Any& v, const Str& mode = "valid");
PYRT_NP Array unwrap(const Any& p, const Any& discont = None, const Int& axis = -1, double period = 2 * M_PI);
PYRT_NP Array ediff1d(const Any& a, const Any& to_end = None, const Any& to_begin = None);
PYRT_NP Array diff_with(const Any& a, const Int& n = 1, const Int& axis = -1, const Any& prepend = None, const Any& append = None);
PYRT_NP Array interp_sides(const Any& x, const Any& xp, const Any& fp, const Any& left = None, const Any& right = None);
PYRT_NP Array trapezoid_axis(const Any& y, const Any& x = None, double dx = 1.0, const Int& axis = -1);
PYRT_NP Array logaddexp(const Any& a, const Any& b);
PYRT_NP Array logaddexp2(const Any& a, const Any& b);
PYRT_NP Array nextafter(const Any& a, const Any& b);
PYRT_NP Array float_power(const Any& a, const Any& b);
PYRT_NP Array ldexp(const Any& a, const Any& b);
PYRT_NP Array spacing(const Any& x);
PYRT_NP Tuple<Array, Array> modf(const Any& x);
PYRT_NP Tuple<Array, Array> frexp(const Any& x);
template <class A, class B>
Tuple<Array, Array> divmod(const A& a, const B& b) { return {floor_divide(a, b), remainder(a, b)}; }
PYRT_NP Array isposinf(const Any& x);
PYRT_NP Array isneginf(const Any& x);
PYRT_NP Array bitwise_count(const Any& x);

// ---- Shapes -------------------------------------------------------------------------------------------------------------
PYRT_NP Array sliding_window_view(const Any& x, const Any& window, const Any& axis = None);
PYRT_NP Array block(const Any& arrays);
PYRT_NP Array resize(const Any& a, const Any& shape);
PYRT_NP Array trim_zeros(const Array& a, const Str& trim = "fb");
PYRT_NP Array reshape_order(const Any& a, const Any& shape, const Str& order);
inline Array asfortranarray(const Any& a) { return asarray_of(a)->T()->copy()->T(); }
PYRT_NP Array ravel_order(const Any& a, const Str& order);
PYRT_NP Array moveaxis_many(const Any& a, const Any& from, const Any& to);
PYRT_NP Array rollaxis(const Any& a, const Int& axis, const Int& start = 0);
PYRT_NP Array roll_many(const Any& a, const Any& shift, const Any& axis);
PYRT_NP Array expand_dims_many(const Any& a, const Any& axis);
PYRT_NP Array atleast_3d(const Any& x);
PYRT_NP List<Array> dsplit(const Any& x, const Any& parts);
PYRT_NP VTuple<Array> unstack(const Any& x, const Int& axis = 0);
PYRT_NP VTuple<Array> broadcast_arrays_of(const std::vector<Any>& list);
template <class... X>
VTuple<Array> broadcast_arrays(const X&... xs) { return broadcast_arrays_of({Any(xs)...}); }
PYRT_NP VTuple<Int> broadcast_shapes_of(const std::vector<Any>& list);
template <class... X>
VTuple<Int> broadcast_shapes(const X&... xs) { return broadcast_shapes_of({Any(xs)...}); }
PYRT_NP Tuple<Array, Array> linspace_step(double start, double stop, const Int& num, bool endpoint, const Any& type, bool retstep);
inline Int size_along(const Any& x, const Int& axis) {
  const Array a = asarray_of(x);
  return a->shape_[core::axis_in(axis.to_i64(), a->shape_.n)];
}
PYRT_NP Array matrix_transpose(const Any& x);

// ---- Choosing and putting --------------------------------------------------------------------------------------------------
PYRT_NP Array take_along_axis(const Any& a, const Any& indices, const Any& axis);
PYRT_NP void put_along_axis(const Array& a, const Any& indices, const Any& values, const Any& axis);
PYRT_NP Array partition(const Any& a, const Any& kth, const Any& axis = -1);
PYRT_NP Array argpartition(const Any& a, const Any& kth, const Any& axis = -1);
inline void partition_(const Array& a, const Any& kth, const Int& axis = -1) { (void)argpartition(Any(a), kth, Any(axis)), a->sort(axis); }
PYRT_NP void putmask(const Array& a, const Any& mask, const Any& values);
PYRT_NP void place(const Array& a, const Any& mask, const Any& values);
PYRT_NP void put(const Array& a, const Any& places, const Any& values);
PYRT_NP Array compress(const Any& condition, const Any& a, const Any& axis = None);
inline Array compress_(const Array& a, const Any& condition, const Any& axis = None) { return compress(condition, Any(a), axis); }
template <class A, class B>
Array isin_invert(const A& a, const B& b, bool invert) { return invert ? logical_not(isin(a, b)) : isin(a, b); }
PYRT_NP Array choose(const Any& which, const Any& choices, const Str& mode = "raise");
PYRT_NP Array setxor1d(const Any& a, const Any& b);
PYRT_NP bool array_equiv(const Any& a, const Any& b);
PYRT_NP Array piecewise(const Any& x, const Any& conditions, const Any& functions);
PYRT_NP Array fromfunction(const Any& function, const Any& shape, const Any& type = None);
PYRT_NP Array packbits(const Any& a, const Any& axis = None);
PYRT_NP Array unpackbits(const Any& a, const Any& axis = None);
PYRT_NP Array add_reduceat(const Any& a, const Any& places, const Int& axis = 0);
inline VTuple<Array> triu_indices_from(const Array& a, const Int& k = 0) {
  if (a->shape_.n != 2) fail("input array must be 2-d");
  return triu_indices(Int(a->shape_[0]), k, Any(Int(a->shape_[1])));
}
inline VTuple<Array> tril_indices_from(const Array& a, const Int& k = 0) {
  if (a->shape_.n != 2) fail("input array must be 2-d");
  return tril_indices(Int(a->shape_[0]), k, Any(Int(a->shape_[1])));
}

// ---- Products, types and texts -------------------------------------------------------------------------------------------------
PYRT_NP Array tensordot(const Any& a, const Any& b, const Any& axes = Any(2));
PYRT_NP Array vecdot(const Any& a, const Any& b, const Int& axis = -1);
inline Array multi_dot(const Any& list) {
  Array out;
  for (const Any& x : list) out = out.get() ? dot(Operand(out), Operand(asarray_of(x))) : asarray_of(x);
  if (!out.get()) fail("Expecting at least two arrays.");
  return out;
}
inline Ref<dtype> promote_types(const Any& a, const Any& b) { return dtype::of(core::joined_kind(core::to_kind(a), core::to_kind(b))); }
inline Array astype(const Any& a, const Any& type) { return asarray_of(a)->astype_(type); }
PYRT_NP Str array2string(const Any& a, const Any& precision = None, const Any& suppress_small = None, const Str& separator = " ");
inline Str array_str(const Any& a) { return asarray_of(a)->py_str(); }
inline Str array_repr(const Any& a) { return asarray_of(a)->py_repr(); }
PYRT_NP VTuple<Int> strides_of(const ndarray& a);
inline VTuple<Int> ndarray::strides_() const { return strides_of(*this); }
inline Array ndarray::mT_() const {
  if (shape_.n < 2) fail("matrix transpose with ndim < 2 is undefined");
  return numpy::matrix_transpose(Any(Array(const_cast<ndarray*>(this))));
}
template <class... S>
Array ndarray::reshape_order(const Str& order, const S&... shape) const {
  Dims d;
  (read_dims(shape, d), ...);
  List<Int> sizes = List<Int>::make();
  for (int i = 0; i < d.n; ++i) sizes.append(Int(d[i]));
  return numpy::reshape_order(Any(Array(const_cast<ndarray*>(this))), Any(sizes), order);
}
inline Array ndarray::ravel_order(const Str& order) const { return numpy::ravel_order(Any(Array(const_cast<ndarray*>(this))), order); }
inline Array ndarray::flatten_order(const Str& order) const { return ravel_order(order)->copy(); }

// ---- np.savez, np.load of .npz ---------------------------------------------------------------------------------------------------
namespace types {
class NpzFile final : public Object {
 public:
  Str name;
  std::vector<std::pair<Str, Bytes>> parts;                 // the .npy files in it
  List<Str> files() const;
  Array get(const Str& key) const;
  bool has(const Any& key) const;
  Int py_len() override { return static_cast<std::int64_t>(parts.size()); }
  Any py_getitem(const Any& key) override { return key.is_str() ? Any(get(key.as_str())) : raise_key(key); }
  bool py_contains(const Any& key) override { return has(key); }
  Iter<Any> py_iter() override { return iter(Any(files())); }
  Iter<Str> begin_names() const { return iter(files()); }
  List<Tuple<Str, Array>> items() const;
  List<Array> values() const;
  void close() {}
  Ref<NpzFile> __enter__() { return Ref<NpzFile>(this); }
  bool __exit__(const Any& = None, const Any& = None, const Any& = None) { return false; }
  Any py_enter() override { return Any(Ref<NpzFile>(this)); }
  bool py_exit(const Any&, const Any&, const Any&) override { return false; }
  Any py_getattr(std::string_view attribute) override { return attribute == "files" ? Any(files()) : Object::py_getattr(attribute); }
  Any py_call_method(std::string_view method, const Args& args) override {
    if (args.pos.empty() && args.kw.empty()) {
      if (method == "close") return None;
      if (method == "keys") return Any(files());
      if (method == "items") return Any(items());
      if (method == "values") return Any(values());
    }
    return Object::py_call_method(method, args);
  }
  Str py_type_name() override { return "NpzFile"; }
  std::string_view py_module() override { return "numpy.lib.npyio"; }
  Str py_repr() override;

 private:
  [[noreturn]] Any raise_key(const Any& key) const;
};
}  // namespace types
using types::NpzFile;
namespace core {
PYRT_NP std::string npy_bytes(const Any& data);
PYRT_NP Array npy_array(std::string_view s);
PYRT_NP void save_zip(const Any& file, const Dict<Str, Any>& named, const std::vector<Any>& others);
}  // namespace core
template <class... X>
void savez(const Any& file, const Dict<Str, Any>& named, const X&... others) { core::save_zip(file, named, {Any(others)...}); }
PYRT_NP Ref<NpzFile> load_npz(const Any& file);
PYRT_NP Any load_any(const Any& file);
}  // namespace py::numpy

namespace py {
template <class K>
  requires std::convertible_to<const K&, Str>
numpy::Array index(const Ref<numpy::NpzFile>& z, const K& key) { return z->get(key); }
inline bool contains(const Ref<numpy::NpzFile>& z, const Any& key) { return z->has(key); }
}  // namespace py
