// numpy: the bodies of the functions declared in mod_numpy_extra.hpp.  See PYRT_NUMPY_OBJECT in mod_numpy_core.hpp.
#pragma once

#include "mod_binascii.hpp"

namespace py::numpy {
namespace core {
PYRT_NP VTuple<Array> tuple_of(const std::vector<Array>& list) {
  Buffer<Array> out;
  for (const Array& a : list) out.push_back(a);
  return VTuple<Array>::adopt(std::move(out));
}
// a[from:to:step] along one axis.
inline Array part_of(const Array& a, int axis, std::int64_t from, std::int64_t to) {
  Dims s = a->shape_;
  s[axis] = std::max<std::int64_t>(to - from, 0);
  return a->view(a->p + from * a->strides[axis], s, a->strides);
}
inline Array places_of(const std::vector<std::int64_t>& list) {
  Array out = ndarray::make(Kind::I64, {std::ssize(list)});
  if (!list.empty()) std::memcpy(out->p, list.data(), list.size() * 8);
  return out;
}
PYRT_NP Array masked_into(const Array& result, const Array& out, const Any& where_, const char* name) {
  if (!out->writeable) fail("output array is read-only");
  if (is_float(result->kind) ? !is_float(out->kind) : result->kind != Kind::Bool && (out->kind == Kind::Bool || (is_signed(result->kind) && is_unsigned(out->kind))))
    fail<UFuncTypeError>(std::string("Cannot cast ufunc '") + name + "' output from " + dtype::of(result->kind)->py_repr().to_std() + " to " +
                    dtype::of(out->kind)->py_repr().to_std() + " with casting rule 'same_kind'");
  const Array flags = asarray_of(where_);
  if (flags->kind != Kind::Bool) fail<TypeError>("Cannot cast array data from " + dtype::of(flags->kind)->py_repr().to_std() + " to dtype('bool') according to the rule 'safe'");
  const auto fits = [&](const Dims& s) {
    bool ok = s.n <= out->shape_.n;
    for (int i = 1; ok && i <= s.n; ++i) ok = s[s.n - i] == out->shape_[out->shape_.n - i] || s[s.n - i] == 1;
    return ok;
  };
  if (!fits(result->shape_)) fail("operands could not be broadcast together with shapes " + result->shape_.joined() + " " + out->shape_.joined() + " ");
  if (!fits(flags->shape_)) fail("non-broadcastable output operand with shape " + out->shape_.joined() + " doesn't match the broadcast shape " + flags->shape_.joined());
  const Array from = broadcast_to(result->astype(out->kind), out->shape_), which = broadcast_to(flags, out->shape_);
  const std::int64_t size = size_of(out->kind);
  loop<3>(out->shape_, {&out->strides, &from->strides, &which->strides}, {out->p, from->p, which->p}, [size](std::array<char*, 3> at, std::array<std::int64_t, 3> by, std::int64_t n) {
    for (std::int64_t i = 0; i < n; ++i)
      if (at[2][i * by[2]]) std::memcpy(at[0] + i * by[0], at[1] + i * by[1], static_cast<std::size_t>(size));
  });
  return out;
}

// The slopes along one axis.  `steps` are the distances between neighbours, or one distance for all.
template <class T>
void slopes(const ndarray& f, const ndarray& out, int along, const std::vector<double>& steps, bool sharper) {
  const std::int64_t to_step = out.strides[along];
  lines(f, along, out, 1, [&](const char* p, std::int64_t step, std::int64_t n, char* q) {
    const auto at = [&](std::int64_t i) { return *reinterpret_cast<const T*>(p + i * step); };
    const auto set = [&](std::int64_t i, auto v) { *reinterpret_cast<T*>(q + i * to_step) = static_cast<T>(v); };
    if (steps.size() == 1) {
      const T h = static_cast<T>(steps[0]), twice = static_cast<T>(2. * steps[0]);
      for (std::int64_t i = 1; i < n - 1; ++i) set(i, (at(i + 1) - at(i - 1)) / twice);
      if (!sharper) {
        set(0, (at(1) - at(0)) / h);
        set(n - 1, (at(n - 1) - at(n - 2)) / h);
      } else {
        const T a = static_cast<T>(-1.5 / steps[0]), b = static_cast<T>(2. / steps[0]), c = static_cast<T>(-0.5 / steps[0]);
        const T d = static_cast<T>(0.5 / steps[0]), e = static_cast<T>(-2. / steps[0]), g = static_cast<T>(1.5 / steps[0]);
        set(0, a * at(0) + b * at(1) + c * at(2));
        set(n - 1, d * at(n - 3) + e * at(n - 2) + g * at(n - 1));
      }
      return;
    }
    for (std::int64_t i = 1; i < n - 1; ++i) {
      const double x = steps[static_cast<std::size_t>(i - 1)], y = steps[static_cast<std::size_t>(i)];
      const double a = -y / (x * (x + y)), b = (y - x) / (x * y), c = x / (y * (x + y));
      set(i, a * at(i - 1) + b * at(i) + c * at(i + 1));
    }
    if (!sharper) {
      set(0, (at(1) - at(0)) / steps.front());
      set(n - 1, (at(n - 1) - at(n - 2)) / steps.back());
      return;
    }
    double x = steps[0], y = steps[1];
    set(0, -(2. * x + y) / (x * (x + y)) * at(0) + (x + y) / (x * y) * at(1) + -x / (y * (x + y)) * at(2));
    x = steps[steps.size() - 2], y = steps.back();
    set(n - 1, y / (x * (x + y)) * at(n - 3) + -(y + x) / (x * y) * at(n - 2) + (2. * y + x) / (y * (x + y)) * at(n - 1));
  });
}
PYRT_NP std::vector<Array> gradients(const Array& given, const std::vector<Any>& spacing, const Any& axis, int edge_order) {
  const int nd = given->shape_.n;
  std::vector<int> axes;
  if (axis.is_none())
    for (int i = 0; i < nd; ++i) axes.push_back(i);
  else {
    const Dims listed = dims_of(axis);
    unsigned seen = 0;
    for (int i = 0; i < listed.n; ++i) {
      axes.push_back(axis_in(listed[i], nd));
      if (seen >> axes.back() & 1) fail("repeated axis");
      seen |= 1u << axes.back();
    }
  }
  std::vector<std::vector<double>> steps(axes.size(), std::vector<double>{1.0});
  if (spacing.size() == 1 && asarray_of(spacing[0])->shape_.n == 0) std::fill(steps.begin(), steps.end(), std::vector<double>{asarray_of(spacing[0])->py_float()});
  else if (!spacing.empty()) {
    if (spacing.size() != axes.size()) fail<TypeError>("invalid number of arguments");
    for (std::size_t k = 0; k < axes.size(); ++k) {
      const Array d = asarray_of(spacing[k]);
      if (d->shape_.n == 0) {
        steps[k] = {d->py_float()};
        continue;
      }
      if (d->shape_.n != 1) fail("distances must be either scalars or 1d");
      if (d->shape_[0] != given->shape_[axes[k]]) fail("when 1d, distances must match the length of the corresponding dimension");
      const Array x = d->astype(Kind::F64);
      const double* p = reinterpret_cast<const double*>(x->p);
      steps[k].clear();
      for (std::int64_t i = 0; i + 1 < x->count(); ++i) steps[k].push_back(p[i + 1] - p[i]);
      if (!steps[k].empty() && std::all_of(steps[k].begin(), steps[k].end(), [&](double v) { return v == steps[k][0]; })) steps[k].resize(1);
    }
  }
  if (edge_order > 2) fail("'edge_order' greater than 2 not supported");
  const Kind k = given->kind == Kind::F32 ? Kind::F32 : Kind::F64;
  if (given->kind == Kind::Bool) no_loop("subtract");
  const Array f = given->astype(k);
  std::vector<Array> out;
  for (std::size_t i = 0; i < axes.size(); ++i) {
    if (f->shape_[axes[i]] < edge_order + 1)
      fail("Shape of array too small to calculate a numerical gradient, at least (edge_order + 1) elements are required.");
    out.push_back(ndarray::make(k, f->shape_));
    if (k == Kind::F32) slopes<float>(*f, *out.back(), axes[i], steps[i], edge_order == 2);
    else slopes<double>(*f, *out.back(), axes[i], steps[i], edge_order == 2);
  }
  return out;
}
PYRT_NP Array insert_many(const Array& a, const Array& given, const Array& values, int along) {
  Array places = given;
  if (places->kind == Kind::Bool) places = flatnonzero(places);
  if (places->shape_.n != 1) fail("index array argument obj to insert must be one dimensional or scalar");
  if (places->count() && is_float(places->kind)) fail<IndexError>("arrays used as indices must be of integer (or boolean) type");
  places = places->astype(Kind::I64);
  std::int64_t* p = reinterpret_cast<std::int64_t*>(places->p);
  const std::int64_t n = a->shape_[along], m = places->count();
  if (m == 1 && (p[0] < -n || p[0] > n)) fail<IndexError>("index " + std::to_string(p[0]) + " is out of bounds for axis " + std::to_string(along) + " with size " + std::to_string(n));
  for (std::int64_t i = 0; i < m; ++i)
    if (p[i] < 0) p[i] += n;
  const Array order = places->argsort();
  for (std::int64_t i = 0; i < m; ++i) p[reinterpret_cast<const std::int64_t*>(order->p)[i]] += i;
  std::vector<bool> fresh(static_cast<std::size_t>(n + m));
  std::vector<std::int64_t> from(static_cast<std::size_t>(n + m), -1);
  for (std::int64_t i = 0; i < m; ++i) {
    if (p[i] < 0 || p[i] >= n + m) fail<IndexError>("index " + std::to_string(p[i]) + " is out of bounds for axis " + std::to_string(along) + " with size " + std::to_string(n + m));
    from[static_cast<std::size_t>(p[i])] = n + i;
  }
  Dims shape = a->shape_;
  shape[along] = m;
  const Array both = join({a, broadcast_to(values->astype(a->kind), shape)}, along);
  std::int64_t old = 0;
  for (std::int64_t& f : from)
    if (f < 0) f = old++;
  return both->take(Any(places_of(from)), Any(Int(along)));
}
}  // namespace core

PYRT_NP Array clip_out(const Any& a, const Any& low, const Any& high, const Array& out) { return core::masked_into(clip(a, low, high), out, true, "clip"); }

// ---- Statistics -----------------------------------------------------------------------------------------------------
PYRT_NP Array max_initial(const Any& x, const Any& axis, bool keepdims, const Any& initial) {
  const Array a = asarray_of(x);
  const Array start = Operand(initial).as(a->kind);
  if (a->count() == 0) {
    core::Reduced r = core::reduced(*a, core::axes_of(axis, a->shape_.n), a->kind);
    core::assign(*r.out, start);
    return core::finished(r, *a, core::axes_of(axis, a->shape_.n), keepdims);
  }
  return maximum(a->max(axis, keepdims), start);
}
PYRT_NP Array min_initial(const Any& x, const Any& axis, bool keepdims, const Any& initial) {
  const Array a = asarray_of(x);
  const Array start = Operand(initial).as(a->kind);
  if (a->count() == 0) {
    core::Reduced r = core::reduced(*a, core::axes_of(axis, a->shape_.n), a->kind);
    core::assign(*r.out, start);
    return core::finished(r, *a, core::axes_of(axis, a->shape_.n), keepdims);
  }
  return minimum(a->min(axis, keepdims), start);
}
namespace core {
inline Array many_results(const Array& out, const Array& a, const Any& axis, bool scalar, bool keepdims) {   // (q, the other axes)
  Dims shape = out->shape_;
  if (keepdims) {
    shape = a->shape_;
    const int along = axis.is_none() ? -1 : axis_in(int_(axis).to_i64(), a->shape_.n);
    for (int i = 0; i < shape.n; ++i)
      if (along < 0 || i == along) shape[i] = 1;
    shape.insert(0, out->shape_[0]);
  }
  if (scalar) shape.erase(0);
  return out->reshaped(shape)->scalar_if_0d();
}
inline Array fractions(const Any& q, double top, const Array& a, bool& scalar) {
  Array part = asarray_of(q);
  if (part->shape_.n > 1) fail("PyToCPP: np.percentile supports a number or a list of them");
  scalar = part->shape_.n == 0;
  if (a->kind == Kind::F32) fail("PyToCPP: this kind of np.percentile does not support float32: convert with astype(float)");
  part = part->astype(Kind::F64);
  if (top != 1) part = binary(Op::Div, part, top);
  if (!binary(Op::And, binary(Op::Ge, part, 0.0), binary(Op::Le, part, 1.0))->all()->at<bool>())
    fail(top != 1 ? "Percentiles must be in the range [0, 100]" : "Quantiles must be in the range [0, 1]");
  return part->reshaped({-1});
}
inline double between(double x, double y, double t) { return t >= 0.5 ? y - (y - x) * (1 - t) : x + (y - x) * t; }
Array quantile_by(const Any& x, const Any& q, double top, const Any& axis, std::string_view method, bool keepdims, bool skip_nan) {
  const Array a = asarray_of(x);
  if (a->kind == Kind::Bool) no_loop("subtract");
  bool scalar;
  const Array parts = fractions(q, top, a, scalar);
  const double* at = reinterpret_cast<const double*>(parts->p);
  const std::int64_t many = parts->count();
  double alpha = 1, beta = 1;
  const bool whole = method == "lower" || method == "higher" || method == "nearest", halves = method == "midpoint";
  if (method == "hazen") alpha = beta = 0.5;
  else if (method == "weibull") alpha = beta = 0;
  else if (method == "median_unbiased") alpha = beta = 1 / 3.0;
  else if (method == "normal_unbiased") alpha = beta = 3 / 8.0;
  else if (method == "interpolated_inverted_cdf") alpha = 0;
  else if (method == "inverted_cdf" || method == "averaged_inverted_cdf" || method == "closest_observation")
    fail("PyToCPP: the method '" + std::string(method) + "' of np.percentile is not supported");
  else if (!whole && !halves && method != "linear")
    fail("'" + std::string(method) + "' is not a valid method. Use one of: dict_keys(['inverted_cdf', 'averaged_inverted_cdf', 'closest_observation', "
         "'interpolated_inverted_cdf', 'hazen', 'weibull', 'linear', 'median_unbiased', 'normal_unbiased', 'lower', 'higher', 'midpoint', 'nearest'])");
  const bool linear = method == "linear";
  if (whole)
    return visit(a->kind, [&](auto t) -> Array {
      using T = decltype(t);
      const Array out = sorted_lines<T>(a, axis, kind_of<T>, many, false, [&](const std::vector<T>& line, bool bad, char* to, std::int64_t each) {
        for (std::int64_t i = 0; i < many; ++i) {
          T& r = *reinterpret_cast<T*>(to + i * each);
          if (line.empty() || bad) {
            if constexpr (std::is_floating_point_v<T>) r = std::numeric_limits<T>::quiet_NaN();
            else fail<IndexError>("index -1 is out of bounds for axis 0 with size 0");
            continue;
          }
          const double place = static_cast<double>(line.size() - 1) * at[i];
          r = line[static_cast<std::size_t>(method == "lower" ? std::floor(place) : method == "higher" ? std::ceil(place) : std::nearbyint(place))];
        }
      });
      return many_results(out, a, axis, scalar, keepdims);
    });
  const Array out = sorted_lines<double>(a, axis, Kind::F64, many, false, [&](const std::vector<double>& line, bool bad, char* to, std::int64_t each) {
    const double n = static_cast<double>(line.size());
    for (std::int64_t i = 0; i < many; ++i) {
      double& r = *reinterpret_cast<double*>(to + i * each);
      if (line.empty() || (bad && !skip_nan)) {
        r = nan;
        continue;
      }
      double place = (n - 1) * at[i];
      if (halves) place = 0.5 * (std::floor(place) + std::ceil(place));
      else if (!linear) place = n * at[i] + (alpha + at[i] * (1 - alpha - beta)) - 1;
      if (place <= 0) r = line.front();
      else if (place >= n - 1) r = line.back();
      else {
        const double low = std::floor(place);
        r = between(line[static_cast<std::size_t>(low)], line[static_cast<std::size_t>(low) + 1], place - low);
      }
    }
  });
  return many_results(out, a, axis, scalar, keepdims);
}
}  // namespace core
PYRT_NP Array quantile_by(const Any& a, const Any& q, const Any& axis, const Str& method, bool keepdims) { return core::quantile_by(a, q, 1, axis, method.view(), keepdims, false); }
PYRT_NP Array percentile_by(const Any& a, const Any& q, const Any& axis, const Str& method, bool keepdims) { return core::quantile_by(a, q, 100, axis, method.view(), keepdims, false); }
PYRT_NP Array nanquantile(const Any& a, const Any& q, const Any& axis, bool keepdims) { return core::quantile_by(a, q, 1, axis, "linear", keepdims, true); }
PYRT_NP Array nanpercentile(const Any& a, const Any& q, const Any& axis, bool keepdims) { return core::quantile_by(a, q, 100, axis, "linear", keepdims, true); }
PYRT_NP Array nanmedian(const Any& x, const Any& axis, bool keepdims) {
  const Array a = asarray_of(x);
  const auto middle = [&](auto t) {
    using T = decltype(t);
    return core::one_result(core::sorted_lines<T>(a, axis, kind_of<T>, 1, keepdims, [](const std::vector<T>& line, bool, char* to, std::int64_t) {
      const std::size_t n = line.size();
      *reinterpret_cast<T*>(to) = n == 0 ? std::numeric_limits<T>::quiet_NaN() : n % 2 ? line[n / 2] : (line[n / 2 - 1] + line[n / 2]) / T(2);
    }), keepdims);
  };
  return a->kind == Kind::F32 ? middle(float()) : middle(double());
}
PYRT_NP Tuple<Array, Array> average_returned(const Any& x, const Any& axis, const Any& weights, bool returned) {
  core::only_true(returned, "returned");
  const Array a = asarray_of(x), mean = average(x, axis, weights);
  if (weights.is_none()) {
    const Array count = where(isnan(mean), 1.0, 1.0);
    return {mean, (count * truediv(Int(a->count()), Int(std::max<std::int64_t>(mean->count(), 1))))->scalar_if_0d()};
  }
  Array w = asarray_of(weights);
  if (!(w->shape_ == a->shape_)) {
    const int along = core::axis_in(int_(axis).to_i64(), a->shape_.n);
    Dims s, t;
    for (int i = 0; i < a->shape_.n; ++i) s.push(i == along ? w->shape_[0] : 1), t.push(i == along ? w->strides[0] : 0);
    w = broadcast_to(w->view(w->p, s, t), a->shape_);
  }
  return {mean, w->sum(axis, Any(dtype::of(Kind::F64)))};
}
namespace core {
inline Array edges_of(const Array& values, const Any& bins, const Any& range) {
  if (is_list(bins)) return asarray_of(bins);
  if (!bins.is_int() && !is_whole(bins)) fail<TypeError>("PyToCPP: bins must be a whole number or a list of edges");
  return py::get<1>(histogram(values, int_(bins), range));
}
}  // namespace core
PYRT_NP Array histogram_bin_edges(const Any& a, const Any& bins, const Any& range) { return core::edges_of(asarray_of(a), bins, range); }
PYRT_NP Tuple<Array, Array> histogram_by(const Any& x, const Any& bins, const Any& range, bool density, const Any& weights) {
  const Array a = asarray_of(x);
  Array counts, edges;
  if (weights.is_none()) {
    const Tuple<Array, Array> plain = core::is_list(bins) ? histogram(a, asarray_of(bins), range) : histogram(a, int_(bins), range);
    counts = py::get<0>(plain), edges = py::get<1>(plain);
  } else {
    const Array w = asarray_of(weights);
    if (!(w->shape_ == a->shape_)) fail("weights should have the same shape as a.");
    edges = core::edges_of(a, bins, range);
    const Array v = a->astype(Kind::F64)->reshaped({-1}), by = w->astype(Kind::F64)->reshaped({-1}), e = edges->astype(Kind::F64);
    const double *p = reinterpret_cast<const double*>(v->p), *q = reinterpret_cast<const double*>(by->p), *b = reinterpret_cast<const double*>(e->p);
    const std::int64_t n = v->count(), m = e->count() - 1;
    constexpr std::int64_t kBlock = 65536;                  // numpy adds block by block
    Array total = ndarray::zeros(Kind::F64, {std::max<std::int64_t>(m, 0)});
    double* to = reinterpret_cast<double*>(total->p);
    std::vector<double> sum;
    if (!core::is_list(bins)) {
      for (std::int64_t from = 0; from < n; from += kBlock) {
        sum.assign(static_cast<std::size_t>(m), 0.0);
        for (std::int64_t i = from; i < std::min(n, from + kBlock); ++i) {
          if (!(p[i] >= b[0] && p[i] <= b[m])) continue;
          std::int64_t j = std::min(static_cast<std::int64_t>((p[i] - b[0]) / (b[m] - b[0]) * static_cast<double>(m)), m - 1);
          if (p[i] < b[j]) --j;
          else if (p[i] >= b[j + 1] && j != m - 1) ++j;
          sum[static_cast<std::size_t>(j)] += q[i];
        }
        for (std::int64_t j = 0; j < m; ++j) to[j] += sum[static_cast<std::size_t>(j)];
      }
    } else {
      std::vector<double> up(static_cast<std::size_t>(m + 1), 0.0);
      for (std::int64_t from = 0; from < n; from += kBlock) {
        const std::int64_t k = std::min(kBlock, n - from);
        const Array piece = v->view(v->p + from * 8, {k}, v->strides), order = piece->argsort(), sorted = piece->take(Any(order));
        const double* s = reinterpret_cast<const double*>(sorted->p);
        sum.assign(1, 0.0);
        for (std::int64_t i = 0; i < k; ++i) sum.push_back(sum.back() + q[from + reinterpret_cast<const std::int64_t*>(order->p)[i]]);
        for (std::int64_t j = 0; j <= m; ++j) up[static_cast<std::size_t>(j)] += sum[static_cast<std::size_t>((j == m ? std::upper_bound(s, s + k, b[j]) : std::lower_bound(s, s + k, b[j])) - s)];
      }
      for (std::int64_t j = 0; j < m; ++j) to[j] = up[static_cast<std::size_t>(j + 1)] - up[static_cast<std::size_t>(j)];
    }
    counts = is_float(w->kind) && w->kind != Kind::F32 ? total : total->astype(w->kind);
  }
  if (density) counts = truediv(truediv(counts, diff(edges)->astype(Kind::F64)), counts->sum());
  return {counts, edges};
}
PYRT_NP Tuple<Array, Array, Array> histogram2d(const Any& x, const Any& y, const Any& bins, const Any& range, bool density, const Any& weights) {
  const Array values[2] = {asarray_of(x)->reshaped({-1})->astype(Kind::F64), asarray_of(y)->reshaped({-1})->astype(Kind::F64)};
  if (values[0]->count() != values[1]->count()) fail("x and y must have the same length.");
  Any each[2] = {bins, bins}, ranges[2] = {None, None};
  if (core::is_list(bins) && len(bins) == Int(2)) each[0] = bins[Int(0)], each[1] = bins[Int(1)];
  if (!range.is_none()) ranges[0] = range[Int(0)], ranges[1] = range[Int(1)];
  Array edges[2];
  std::vector<std::int64_t> cell[2];
  for (int d = 0; d < 2; ++d) {
    edges[d] = core::edges_of(values[d], each[d], ranges[d]);
    const Array e = edges[d]->astype(Kind::F64);
    const double *b = reinterpret_cast<const double*>(e->p), *p = reinterpret_cast<const double*>(values[d]->p);
    const std::int64_t m = e->count();
    if (m < 2) fail("`bins[" + std::to_string(d) + "]` must be positive, when an integer");
    for (std::int64_t i = 0; i < values[d]->count(); ++i) {
      const std::int64_t at = std::isnan(p[i]) ? m : std::upper_bound(b, b + m, p[i]) - b;
      cell[d].push_back(p[i] == b[m - 1] ? m - 2 : at - 1);
    }
  }
  const std::int64_t rows = edges[0]->count() - 1, cols = edges[1]->count() - 1;
  Array out = ndarray::zeros(Kind::F64, {rows, cols});
  const Array w = weights.is_none() ? Array() : asarray_of(weights)->reshaped({-1})->astype(Kind::F64);
  if (w.get() && w->count() != values[0]->count()) fail("The weights and list don't have the same length.");
  for (std::size_t i = 0; i < cell[0].size(); ++i)
    if (const std::int64_t r = cell[0][i], c = cell[1][i]; r >= 0 && r < rows && c >= 0 && c < cols)
      reinterpret_cast<double*>(out->p)[r * cols + c] += w.get() ? reinterpret_cast<const double*>(w->p)[i] : 1.0;
  if (density) {
    const Array sum = out->sum();
    out = truediv(truediv(truediv(out, diff(edges[0])->reshaped({-1, 1})), diff(edges[1])->reshaped({1, -1})), sum);
  }
  return {out, edges[0], edges[1]};
}
namespace core {
inline Array cumulative(const Any& x, const Any& axis, const Any& type, bool initial, bool product) {
  const Array a = asarray_of(x);
  if (a->shape_.n > 1 && axis.is_none()) fail("For arrays which have more than one dimension ``axis`` argument is required.");
  const Any along = axis.is_none() ? Any(Int(0)) : axis;
  const Array out = product ? a->cumprod(along, type) : a->cumsum(along, type);
  if (!initial) return out;
  Dims one = out->shape_;
  const int d = axis_in(int_(along).to_i64(), out->shape_.n);
  one[d] = 1;
  Array first = ndarray::make(out->kind, one);
  assign(*first, ndarray::number(out->kind, product ? 1.0 : 0.0));
  return join({first, out}, d);
}
}  // namespace core
PYRT_NP Array cumulative_sum(const Any& x, const Any& axis, const Any& type, bool initial) { return core::cumulative(x, axis, type, initial, false); }
PYRT_NP Array cumulative_prod(const Any& x, const Any& axis, const Any& type, bool initial) { return core::cumulative(x, axis, type, initial, true); }
namespace core {
PYRT_NP std::vector<Array> unique_along(const Array& a, const Any& axis, unsigned answers) {
  std::vector<Array> out;
  if (axis.is_none()) {
    const Unique u = unique(a);
    out.push_back(u.values);
    if (answers & 1) out.push_back(u.first);
    if (answers & 2) out.push_back(u.inverse->reshaped(a->shape_));
    if (answers & 4) out.push_back(u.counts);
    return out;
  }
  const int along = axis_in(int_(axis).to_i64(), a->shape_.n);
  const Array rows = moveaxis(a, Int(along), Int(0))->copy();
  const std::int64_t n = rows->shape_[0], m = n ? rows->count() / n : 0;
  std::vector<std::int64_t> order(static_cast<std::size_t>(n)), first, counts, inverse(static_cast<std::size_t>(n));
  std::iota(order.begin(), order.end(), 0);
  visit(rows->kind, [&](auto t) {
    using T = decltype(t);
    const T* p = reinterpret_cast<const T*>(rows->p);
    if constexpr (std::is_floating_point_v<T>)
      if (std::any_of(p, p + rows->count(), [](T v) { return std::isnan(v); })) fail("PyToCPP: np.unique along an axis does not support nan");
    std::stable_sort(order.begin(), order.end(), [&](std::int64_t i, std::int64_t j) { return std::lexicographical_compare(p + i * m, p + (i + 1) * m, p + j * m, p + (j + 1) * m); });
    for (std::int64_t k = 0; k < n; ++k) {
      const std::int64_t i = order[static_cast<std::size_t>(k)];
      if (first.empty() || !std::equal(p + i * m, p + (i + 1) * m, p + first.back() * m)) first.push_back(i), counts.push_back(0);
      ++counts.back();
      inverse[static_cast<std::size_t>(i)] = std::ssize(first) - 1;
    }
  });
  out.push_back(a->take(Any(places_of(first)), Any(Int(along))));
  if (answers & 1) out.push_back(places_of(first));
  if (answers & 2) out.push_back(places_of(inverse));
  if (answers & 4) out.push_back(places_of(counts));
  return out;
}

// ---- Signals ------------------------------------------------------------------------------------------------------------
template <class F>
Array window(const Int& size, F f) {
  const std::int64_t m = size.to_i64();
  Array out = ndarray::make(Kind::F64, {std::max<std::int64_t>(m, 0)});
  double* p = reinterpret_cast<double*>(out->p);
  if (m == 1) p[0] = 1.0;
  else
    for (std::int64_t i = 0; i < m; ++i) p[i] = f(static_cast<double>(1 - m + 2 * i), static_cast<double>(m - 1));
  return out;
}
// f of two numbers in float32 or float64.
template <class F>
Array of_floats(const Any& a, const Any& b, const char* name, F f, bool always_double = false) {
  const Operand x(a), y(b);
  Kind k = common_kind(x, y);
  if (always_double) k = Kind::F64;
  else if (!is_float(k)) {
    if (size_of(k) == 1) no_float16(name);
    k = size_of(k) == 2 ? Kind::F32 : Kind::F64;
  }
  const Array p = x.as(k), q = y.as(k);
  const Dims shape = broadcast(p->shape_, q->shape_);
  const Array out = ndarray::make(k, shape);
  if (k == Kind::F32) apply2<float, float>(shape, *p, *q, *out, [f](float u, float v) { return static_cast<float>(f(u, v)); });
  else apply2<double, double>(shape, *p, *q, *out, f);
  return out->scalar_if_0d();
}
}  // namespace core
PYRT_NP Array hanning(const Int& m) { return core::window(m, [](double n, double k) { return 0.5 + 0.5 * std::cos(M_PI * n / k); }); }
PYRT_NP Array hamming(const Int& m) { return core::window(m, [](double n, double k) { return 0.54 + 0.46 * std::cos(M_PI * n / k); }); }
PYRT_NP Array blackman(const Int& m) { return core::window(m, [](double n, double k) { return 0.42 + 0.5 * std::cos(M_PI * n / k) + 0.08 * std::cos(2.0 * M_PI * n / k); }); }
PYRT_NP Array bartlett(const Int& m) { return core::window(m, [](double n, double k) { return n <= 0 ? 1 + n / k : 1 - n / k; }); }
PYRT_NP Array sinc(const Any& x) {
  const Array y = pi * where(equal(x, Int(0)), 1.0e-20, x);
  return truediv(sin(y), y)->scalar_if_0d();
}
PYRT_NP Array correlate(const Any& a, const Any& v, const Str& mode) {
  const Array x = asarray_of(a), y = asarray_of(v);
  if (x->shape_.n != 1 || y->shape_.n != 1) fail("object too deep for desired array");
  if (x->count() == 0) fail("first array argument cannot be empty");
  if (y->count() == 0) fail("second array argument cannot be empty");
  if (x->count() >= y->count()) return convolve(x, flip(y), mode);
  return flip(convolve(y, flip(x), mode))->copy();
}
PYRT_NP Array unwrap(const Any& given, const Any& discont, const Int& axis, double period) {
  const Array p = asarray_of(given);
  if (!is_float(p->kind) && std::floor(period) == period) fail("PyToCPP: np.unwrap of whole numbers with a whole period is not supported: convert with astype(float)");
  const Array a = p->kind == Kind::F32 ? p->copy() : p->astype(Kind::F64);
  const int along = core::axis_in(axis.to_i64(), a->shape_.n);
  const double limit = discont.is_none() ? period / 2 : float_(discont), high = period / 2;
  visit(a->kind, [&](auto t) {
    using T = decltype(t);
    if constexpr (std::is_floating_point_v<T>) {
      const Array from = a->copy();
      const std::int64_t by = a->strides[along];
      const T span = static_cast<T>(period), top = static_cast<T>(high), low = static_cast<T>(-high);
      core::lines(*from, along, *a, 1, [&](const char* s, std::int64_t step, std::int64_t n, char* q) {
        T sum = 0;
        for (std::int64_t i = 1; i < n; ++i) {
          const T now = *reinterpret_cast<const T*>(s + i * step), d = now - *reinterpret_cast<const T*>(s + (i - 1) * step);
          T m = core::modulo<T>(d - low, span) + low;
          if (m == low && d > 0) m = top;
          sum += std::fabs(d) < static_cast<T>(limit) ? T(0) : m - d;
          *reinterpret_cast<T*>(q + i * by) = now + sum;
        }
      });
    }
  });
  return a;
}
PYRT_NP Array ediff1d(const Any& x, const Any& to_end, const Any& to_begin) {
  const Array d = diff(asarray_of(x)->reshaped({-1}));
  std::vector<Array> list{d};
  const auto add = [&](const Any& more, bool front) {
    if (more.is_none()) return;
    const Array m = asarray_of(more);
    if (is_float(m->kind) && !is_float(d->kind)) fail<TypeError>(std::string("dtype of `") + (front ? "to_begin" : "to_end") + "` must be compatible with input `ary` under the `same_kind` rule.");
    list.insert(front ? list.begin() : list.end(), m->astype(d->kind)->reshaped({-1}));
  };
  add(to_begin, true);
  add(to_end, false);
  return core::join(list, 0);
}
PYRT_NP Array diff_with(const Any& x, const Int& n, const Int& axis, const Any& prepend, const Any& append) {
  const Array a = asarray_of(x);
  if (n == Int(0)) return a;
  if (a->shape_.n == 0) fail("diff requires input that is at least one dimensional");
  const int along = core::axis_in(axis.to_i64(), a->shape_.n);
  std::vector<Array> list{a};
  const auto add = [&](const Any& more, bool front) {
    if (more.is_none()) return;
    Array m = asarray_of(more);
    if (m->shape_.n == 0) {
      Dims s = a->shape_;
      s[along] = 1;
      m = broadcast_to(m, s);
    }
    list.insert(front ? list.begin() : list.end(), m);
  };
  add(prepend, true);
  add(append, false);
  return diff(core::join(list, along), n, Int(along));
}
PYRT_NP Array interp_sides(const Any& x, const Any& xp, const Any& fp, const Any& left, const Any& right) {
  const Array q = asarray_of(x)->astype(Kind::F64), a = asarray_of(xp)->astype(Kind::F64);
  Array out = interp(q, a, fp);
  if (!left.is_none()) out = where(less(q, a->min()), float_(left), out);          // the points are in rising order
  if (!right.is_none()) out = where(greater(q, a->max()), float_(right), out);
  return out->scalar_if_0d();
}
PYRT_NP Array trapezoid_axis(const Any& y, const Any& x, double dx, const Int& axis) {
  const Array a = asarray_of(y);
  const int along = core::axis_in(axis.to_i64(), a->shape_.n);
  const std::int64_t n = a->shape_[along];
  const Array both = core::part_of(a, along, 1, n) + core::part_of(a, along, 0, n - 1);
  if (x.is_none()) return truediv(dx * both, 2.0)->sum(Any(Int(along)));
  Array d = asarray_of(x);
  if (d->shape_.n == 1) {
    d = diff(d);
    Dims s;
    for (int i = 0; i < a->shape_.n; ++i) s.push(i == along ? d->shape_[0] : 1);
    d = d->reshaped(s);
  } else d = diff(d, 1, Int(along));
  return truediv(d * both, 2.0)->sum(Any(Int(along)));
}
PYRT_NP Array logaddexp(const Any& a, const Any& b) {
  return core::of_floats(a, b, "logaddexp", [](auto x, auto y) -> decltype(x) {
    using T = decltype(x);
    if (x == y) return x + T(0.693147180559945309417232121458176568);
    const T d = x - y;
    return d > 0 ? x + std::log1p(std::exp(-d)) : d <= 0 ? y + std::log1p(std::exp(d)) : d;
  });
}
PYRT_NP Array logaddexp2(const Any& a, const Any& b) {
  return core::of_floats(a, b, "logaddexp2", [](auto x, auto y) -> decltype(x) {
    using T = decltype(x);
    if (x == y) return x + 1;
    const T d = x - y, by = T(1.442695040888963407359924681001892137);
    return d > 0 ? x + by * std::log1p(std::exp2(-d)) : d <= 0 ? y + by * std::log1p(std::exp2(d)) : d;
  });
}
PYRT_NP Array nextafter(const Any& a, const Any& b) { return core::of_floats(a, b, "nextafter", [](auto x, auto y) { return std::nextafter(x, y); }); }
PYRT_NP Array float_power(const Any& a, const Any& b) { return core::of_floats(a, b, "float_power", [](double x, double y) { return std::pow(x, y); }, true); }
PYRT_NP Array ldexp(const Any& a, const Any& b) {
  if (is_float(Operand(b).kind())) core::no_loop("ldexp");
  const Array x = Operand(a).as(Operand(a).kind());
  return core::of_floats(x->kind == Kind::F32 ? Any(x) : Any(x->astype(Kind::F64)), b, "ldexp", [](auto u, auto v) { return std::ldexp(u, static_cast<int>(v)); });
}
PYRT_NP Array spacing(const Any& x) {
  return core::map_float(asarray_of(x), "spacing", [](auto v) -> decltype(v) { return std::isinf(v) ? static_cast<decltype(v)>(nan) : std::nextafter(v, std::copysign(static_cast<decltype(v)>(inf), v)) - v; });
}
PYRT_NP Tuple<Array, Array> modf(const Any& x) {
  const Array a = asarray_of(x);
  return {core::map_float(a, "modf", [](auto v) -> decltype(v) { decltype(v) whole; return std::modf(v, &whole); }),
          core::map_float(a, "modf", [](auto v) -> decltype(v) { return std::trunc(v); })};
}
PYRT_NP Tuple<Array, Array> frexp(const Any& x) {
  const Array a = asarray_of(x);
  return {core::map_float(a, "frexp", [](auto v) -> decltype(v) { int e; return std::frexp(v, &e); }),
          core::map<double, std::int32_t>(*a->astype(Kind::F64), [](double v) { int e = 0; if (std::isfinite(v)) (void)std::frexp(v, &e); return static_cast<std::int32_t>(e); })};
}
PYRT_NP Array isposinf(const Any& x) { return test_float(asarray_of(x), false, [](auto v) { return std::isinf(v) && v > 0; }); }
PYRT_NP Array isneginf(const Any& x) { return test_float(asarray_of(x), false, [](auto v) { return std::isinf(v) && v < 0; }); }
PYRT_NP Array bitwise_count(const Any& x) {
  const Array a = asarray_of(x);
  return visit(a->kind, [&](auto t) -> Array {
    using T = decltype(t);
    if constexpr (std::is_integral_v<T> && !std::same_as<T, bool>)
      return core::map<T, std::uint8_t>(*a, [](T v) {
        const auto u = static_cast<std::make_unsigned_t<T>>(v);
        return static_cast<std::uint8_t>(std::popcount(v < 0 ? static_cast<std::make_unsigned_t<T>>(0 - u) : u));
      });
    else core::no_loop("bitwise_count");
  });
}

// ---- Shapes ---------------------------------------------------------------------------------------------------------------
PYRT_NP Array sliding_window_view(const Any& x, const Any& window, const Any& axis) {
  const Array a = asarray_of(x);
  const Dims size = dims_of(window);
  for (int i = 0; i < size.n; ++i)
    if (size[i] < 0) fail("`window_shape` cannot contain negative values");
  Dims axes;
  if (axis.is_none()) {
    for (int i = 0; i < a->shape_.n; ++i) axes.push(i);
    if (size.n != axes.n)
      fail("Since axis is `None`, must provide window_shape for all dimensions of `x`; got " + std::to_string(size.n) + " window_shape elements and `x.ndim` is " + std::to_string(axes.n) + ".");
  } else {
    axes = dims_of(axis);
    for (int i = 0; i < axes.n; ++i) axes[i] = core::axis_in(axes[i], a->shape_.n);
    if (size.n != axes.n) fail("Must provide matching length window_shape and axis; got " + std::to_string(size.n) + " window_shape elements and " + std::to_string(axes.n) + " axes elements.");
  }
  Dims s = a->shape_, t = a->strides;
  for (int i = 0; i < axes.n; ++i) {
    const int d = static_cast<int>(axes[i]);
    if (s[d] < size[i]) fail("window shape cannot be larger than input array shape");
    s[d] -= size[i] - 1;
  }
  for (int i = 0; i < axes.n; ++i) s.push(size[i]), t.push(a->strides[static_cast<int>(axes[i])]);
  Array out = a->view(a->p, s, t);
  out->writeable = false;
  return out;
}
PYRT_NP Array pad_by(const Any& x, const Any& width, const Str& mode, const Any& constant_values, const Any& end_values) {
  const std::string_view how = mode.view();
  Array a = asarray_of(x);
  const auto pairs = [&](const Any& v, Kind k) { return broadcast_to(array_of(v, Any(dtype::of(k))), Dims{a->shape_.n, 2})->copy(); };
  const Array w = pairs(width, Kind::I64);
  const std::int64_t* by = reinterpret_cast<const std::int64_t*>(w->p);
  for (int i = 0; i < 2 * a->shape_.n; ++i)
    if (by[i] < 0) fail("index can't contain negative values");
  if (how == "constant") {
    const Array values = pairs(constant_values, a->kind);
    for (int d = 0; d < a->shape_.n; ++d) {
      std::vector<Array> list;
      for (int side = 0; side < 2; ++side) {
        Dims s = a->shape_;
        s[d] = by[2 * d + side];
        Array part = ndarray::make(a->kind, s);
        core::assign(*part, values->element(values->p + (2 * d + side) * size_of(a->kind)));
        list.push_back(part);
      }
      a = core::join({list[0], a, list[1]}, d);
    }
    return a;
  }
  const bool edge = how == "edge", reflect = how == "reflect", symmetric = how == "symmetric", wrap = how == "wrap";
  const bool most = how == "maximum", least = how == "minimum", mean_ = how == "mean", ramp = how == "linear_ramp";
  if (how == "median" || how == "empty") fail("PyToCPP: np.pad does not support the mode '" + mode.to_std() + "'");
  if (!(edge || reflect || symmetric || wrap || most || least || mean_ || ramp)) fail("mode '" + mode.to_std() + "' is not supported");
  const Array ends = ramp ? pairs(end_values, a->kind) : Array();
  for (int d = 0; d < a->shape_.n; ++d) {
    const std::int64_t n = a->shape_[d], before = by[2 * d], after = by[2 * d + 1];
    if (n == 0 && before + after > 0) fail("can't extend empty axis " + std::to_string(d) + " using modes other than 'constant' or 'empty'");
    if (most || least || mean_) {
      Array one = most ? a->max(Any(Int(d)), true) : least ? a->min(Any(Int(d)), true) : a->mean(Any(Int(d)), None, true);
      if (mean_ && !is_float(a->kind)) one = rint(one);
      Dims s = a->shape_;
      s[d] = before;
      const Array left = broadcast_to(one->astype(a->kind), s);
      s[d] = after;
      a = core::join({left, a, broadcast_to(one->astype(a->kind), s)}, d);
      continue;
    }
    if (ramp) {
      const auto line = [&](std::int64_t size, int side) {
        const Array near = core::part_of(a, d, side ? n - 1 : 0, side ? n : 1)->astype(Kind::F64);
        const double end = ends->element(ends->p + (2 * d + side) * size_of(a->kind))->py_float();
        Dims s;
        for (int i = 0; i < a->shape_.n; ++i) s.push(i == d ? size : 1);
        Array places = arange(Int(size))->astype(Kind::F64)->reshaped(s);
        if (side) places = flip(places, Any(Int(d)));
        Array out = places * truediv(near - end, static_cast<double>(size)) + end;
        return (is_float(a->kind) ? out : numpy::floor(out))->astype(a->kind);
      };
      std::vector<Array> list;
      if (before) list.push_back(line(before, 0));
      list.push_back(a);
      if (after) list.push_back(line(after, 1));
      a = core::join(list, d);
      continue;
    }
    std::vector<std::int64_t> from;
    for (std::int64_t i = -before; i < n + after; ++i) {
      std::int64_t k = i;
      if (edge || n == 1) k = std::clamp<std::int64_t>(i, 0, n - 1);
      else if (wrap) k = ((i % n) + n) % n;
      else {
        const std::int64_t round = symmetric ? 2 * n : 2 * (n - 1);
        k = ((i % round) + round) % round;
        if (k >= n) k = symmetric ? round - 1 - k : round - k;
      }
      from.push_back(k);
    }
    a = a->take(Any(core::places_of(from)), Any(Int(d)));
  }
  return a->base.get() ? a->copy() : a;
}
namespace core {
// Where the first element is, as places in the lists; -1 is an empty list.  All must be equally deep.
using Places = std::vector<std::int64_t>;
inline std::string place_name(const Places& at) {
  std::string out = "arrays";
  for (const std::int64_t i : at)
    if (i >= 0) out += "[" + std::to_string(i) + "]";
  return out;
}
inline Places first_place(const Any& x, Places at) {
  if (x.object() && x.object()->py_type_name() == "tuple")
    fail<TypeError>(place_name(at) + " is a tuple. Only lists can be used to arrange blocks, and np.block does not allow implicit conversion from tuple to ndarray.");
  if (!is_plain_list(x)) return at;
  Places first;
  at.push_back(-1);
  for (const Any& item : x) {
    ++at.back();
    Places here = first_place(item, at);
    if (first.empty()) first = std::move(here);
    else if (here.size() != first.size())
      fail("List depths are mismatched. First element was at depth " + std::to_string(first.size()) + ", but there is an element at depth " +
           std::to_string(here.size()) + " (" + place_name(here) + ")");
    else if (here.back() < 0) first = std::move(here);
  }
  return first.empty() ? at : first;
}
inline int depth_of(const Any& x) {
  const Places first = first_place(x, {});
  if (!first.empty() && first.back() < 0) fail("List at " + place_name(first) + " cannot be empty");
  return static_cast<int>(first.size());
}
inline int most_axes(const Any& x, int depth) {
  if (depth == 0) return asarray_of(x)->shape_.n;
  int most = 0;
  for (const Any& item : x) most = std::max(most, most_axes(item, depth - 1));
  return most;
}
inline Array blocks(const Any& x, int depth, int level, int axes) {
  if (level == depth) {
    Array a = asarray_of(x);
    while (a->shape_.n < axes) a = with_axis(a, 0);
    return a;
  }
  std::vector<Array> list;
  for (const Any& item : x) list.push_back(blocks(item, depth, level + 1, axes));
  return join(list, axes - depth + level);
}
}  // namespace core
PYRT_NP Array block(const Any& x) {
  const int depth = core::depth_of(x);
  const Array out = core::blocks(x, depth, 0, std::max(core::most_axes(x, depth), depth));
  return depth ? out : out->copy();
}
PYRT_NP Array resize(const Any& x, const Any& shape) {
  const Array a = asarray_of(x)->reshaped({-1});
  const Dims s = dims_of(shape);
  for (int i = 0; i < s.n; ++i)
    if (s[i] < 0) fail("all elements of `new_shape` must be non-negative");
  const std::int64_t n = a->count(), m = s.product();
  if (n == 0 || m == 0) return ndarray::zeros(a->kind, s);
  std::vector<std::int64_t> from(static_cast<std::size_t>(m));
  for (std::int64_t i = 0; i < m; ++i) from[static_cast<std::size_t>(i)] = i % n;
  return a->take(Any(core::places_of(from)))->reshaped(s);
}
PYRT_NP Array trim_zeros(const Array& a, const Str& trim) {
  if (a->shape_.n != 1) fail("PyToCPP: np.trim_zeros supports arrays with one axis");
  const Array used = flatnonzero(a);
  const std::int64_t n = a->shape_[0], m = used->count();
  const std::int64_t* p = reinterpret_cast<const std::int64_t*>(used->p);
  const std::string how = trim.to_std();
  const bool front = how.find_first_of("fF") != std::string::npos, back = how.find_first_of("bB") != std::string::npos;
  if (m == 0) return core::part_of(a, 0, 0, front || back ? 0 : n);
  return core::part_of(a, 0, front ? p[0] : 0, back ? p[m - 1] + 1 : n);
}
namespace core {
inline bool by_columns(const Str& order) {
  if (order == "F") return true;
  if (order != "C") fail("PyToCPP: the order must be 'C' or 'F'");
  return false;
}
}  // namespace core
PYRT_NP Array reshape_order(const Any& x, const Any& shape, const Str& order) {
  const Array a = asarray_of(x);
  Dims s = dims_of(shape);
  if (!core::by_columns(order)) return a->reshaped(s);
  std::reverse(s.v, s.v + s.n);
  return a->T()->reshaped(s)->T();
}
PYRT_NP Array ravel_order(const Any& x, const Str& order) {
  const Array a = asarray_of(x);
  return core::by_columns(order) ? a->T()->reshaped({-1}) : a->ravel();
}
PYRT_NP Array moveaxis_many(const Any& x, const Any& from, const Any& to) {
  const Array a = asarray_of(x);
  Dims source = dims_of(from), target = dims_of(to), order;
  if (source.n != target.n) fail("`source` and `destination` arguments must have the same number of elements");
  const int n = a->shape_.n;
  unsigned seen = 0, used = 0;
  for (int i = 0; i < source.n; ++i) {
    source[i] = core::axis_in(source[i], n), target[i] = core::axis_in(target[i], n);
    if (seen >> source[i] & 1) fail("repeated axis in `source` argument");
    if (used >> target[i] & 1) fail("repeated axis in `destination` argument");
    seen |= 1u << source[i], used |= 1u << target[i];
  }
  Dims s, t;
  int next = 0;
  for (int i = 0; i < n; ++i) {
    int d = -1;
    for (int k = 0; k < target.n; ++k)
      if (target[k] == i) d = static_cast<int>(source[k]);
    if (d < 0) {
      while (seen >> next & 1) ++next;
      d = next++;
    }
    s.push(a->shape_[d]), t.push(a->strides[d]);
  }
  return a->view(a->p, s, t);
}
PYRT_NP Array rollaxis(const Any& x, const Int& axis, const Int& start) {
  const Array a = asarray_of(x);
  const int n = a->shape_.n, from = core::axis_in(axis.to_i64(), n);
  std::int64_t to = start.to_i64();
  if (to < 0) to += n;
  if (to < 0 || to > n) core::axis_in(start.to_i64(), n + 1);
  if (from < to) --to;
  return moveaxis(a, Int(from), Int(to));
}
PYRT_NP Array roll_many(const Any& x, const Any& shift, const Any& axis) {
  Array a = asarray_of(x);
  const Dims by = dims_of(shift), axes = dims_of(axis);
  const int n = std::max(by.n, axes.n);
  if ((by.n != n && by.n != 1) || (axes.n != n && axes.n != 1)) fail("shape mismatch: objects cannot be broadcast to a single shape");
  for (int i = 0; i < n; ++i) a = roll(a, Int(by[by.n == 1 ? 0 : i]), Any(Int(axes[axes.n == 1 ? 0 : i])));
  return a;
}
PYRT_NP Array expand_dims_many(const Any& x, const Any& axis) {
  const Array a = asarray_of(x);
  const Dims axes = dims_of(axis);
  const int n = a->shape_.n + axes.n;
  unsigned fresh = 0;
  for (int i = 0; i < axes.n; ++i) {
    const unsigned bit = 1u << core::axis_in(axes[i], n);
    if (fresh & bit) fail("repeated axis");
    fresh |= bit;
  }
  Dims s;
  for (int i = 0, k = 0; i < n; ++i) s.push(fresh >> i & 1 ? 1 : a->shape_[k++]);
  return a->reshaped(s);
}
PYRT_NP Array atleast_3d(const Any& x) {
  const Array a = asarray_of(x);
  Dims s = a->shape_;
  if (s.n == 0) s = Dims{1, 1, 1};
  else if (s.n == 1) s = Dims{1, s[0], 1};
  else if (s.n == 2) s.push(1);
  return a->reshaped(s);
}
PYRT_NP List<Array> dsplit(const Any& x, const Any& parts) {
  const Array a = asarray_of(x);
  if (a->shape_.n < 3) fail("dsplit only works on arrays of 3 or more dimensions");
  if (parts.is_int()) return split(a, parts.as_int(), 2);
  return split(a, asarray_of(parts), 2);
}
PYRT_NP VTuple<Array> unstack(const Any& x, const Int& axis) {
  const Array a = asarray_of(x);
  if (a->shape_.n == 0) fail("Input array must be at least 1-d.");
  const Array rows = moveaxis(a, axis, Int(0));
  std::vector<Array> out;
  for (std::int64_t i = 0; i < rows->shape_[0]; ++i) out.push_back(rows->row(i));
  return core::tuple_of(out);
}
namespace core {
PYRT_NP Dims together(const std::vector<Dims>& shapes) {
  Dims all;
  for (const Dims& s : shapes) all.n = std::max(all.n, s.n);
  for (int d = 0; d < all.n; ++d) {
    std::size_t from = 0;
    all[d] = 1;
    for (std::size_t k = 0; k < shapes.size(); ++k) {
      const int i = d - all.n + shapes[k].n;
      if (i < 0 || shapes[k][i] == 1) continue;
      if (all[d] == 1) all[d] = shapes[k][i], from = k;
      else if (all[d] != shapes[k][i])
        fail("shape mismatch: objects cannot be broadcast to a single shape.  Mismatch is between arg " + std::to_string(from) + " with shape " +
             shapes[from].text() + " and arg " + std::to_string(k) + " with shape " + shapes[k].text() + ".");
    }
  }
  return all;
}
}  // namespace core
PYRT_NP VTuple<Array> broadcast_arrays_of(const std::vector<Any>& given) {
  std::vector<Array> list;
  std::vector<Dims> shapes;
  for (const Any& x : given) list.push_back(asarray_of(x)), shapes.push_back(list.back()->shape_);
  const Dims shape = core::together(shapes);
  for (Array& a : list) a = broadcast_to(a, shape);
  return core::tuple_of(list);
}
PYRT_NP VTuple<Int> broadcast_shapes_of(const std::vector<Any>& given) {
  std::vector<Dims> shapes;
  for (const Any& x : given) shapes.push_back(dims_of(x));
  const Dims shape = core::together(shapes);
  Buffer<Int> out;
  for (int i = 0; i < shape.n; ++i) out.push_back(Int(shape[i]));
  return VTuple<Int>::adopt(std::move(out));
}
PYRT_NP Tuple<Array, Array> linspace_step(double start, double stop, const Int& num, bool endpoint, const Any& type, bool retstep) {
  core::only_true(retstep, "retstep");
  const std::int64_t div = num.to_i64() - (endpoint ? 1 : 0);
  return {linspace(start, stop, num, endpoint, type), ndarray::number(div > 0 ? (stop - start) / static_cast<double>(div) : nan)};
}
PYRT_NP Array matrix_transpose(const Any& x) {
  const Array a = asarray_of(x);
  if (a->shape_.n < 2) fail("Input array must be at least 2-dimensional, but it is " + std::to_string(a->shape_.n));
  return a->swapaxes(-1, -2);
}

// ---- Choosing and putting ----------------------------------------------------------------------------------------------------
namespace core {
// f(element of a, element of the indices' partner) for each of `indices`, which hold places along `along`.
template <class F>
void along_axis(const Array& a, const Array& indices, int along, const Array& other, const Dims& shape, F f) {
  Dims one = a->shape_;
  one[along] = 1;
  const std::int64_t n = a->shape_[along], step = a->strides[along];
  const Array first = a->view(a->p, one, a->strides);
  const Dims sa = steps_in(*first, shape), si = steps_in(*indices, shape);
  loop<3>(shape, {&other->strides, &si, &sa}, {other->p, indices->p, a->p}, [&](std::array<char*, 3> at, std::array<std::int64_t, 3> by, std::int64_t m) {
    for (std::int64_t i = 0; i < m; ++i) {
      const std::int64_t k = in_axis(*reinterpret_cast<const std::int64_t*>(at[1] + i * by[1]), n, along);
      f(at[2] + i * by[2] + k * step, at[0] + i * by[0]);
    }
  });
}
inline Array checked_places(const Array& a, const Any& given) {
  const Array i = asarray_of(given);
  if (!is_integer(i->kind)) fail<IndexError>("`indices` must be an integer array");
  if (i->shape_.n != a->shape_.n) fail("`indices` and `arr` must have the same number of dimensions");
  return i->astype(Kind::I64);
}
inline Dims shape_along(const Array& a, const Array& indices, int along) {
  Dims one = a->shape_, other = indices->shape_;
  one[along] = other[along] = 1;
  Dims shape = broadcast(one, other);
  shape[along] = indices->shape_[along];
  return shape;
}
}  // namespace core
PYRT_NP Array take_along_axis(const Any& x, const Any& given, const Any& axis) {
  Array a = asarray_of(x);
  if (axis.is_none()) a = a->reshaped({-1});
  const Array indices = core::checked_places(a, given);
  const int along = axis.is_none() ? 0 : core::axis_in(int_(axis).to_i64(), a->shape_.n);
  const Dims shape = core::shape_along(a, indices, along);
  const Array out = ndarray::make(a->kind, shape);
  const std::size_t size = static_cast<std::size_t>(size_of(a->kind));
  core::along_axis(a, indices, along, out, shape, [size](const char* from, char* to) { std::memcpy(to, from, size); });
  return out;
}
PYRT_NP void put_along_axis(const Array& x, const Any& given, const Any& values, const Any& axis) {
  const Array a = axis.is_none() ? x->reshaped({-1}) : x;
  if (!x->writeable) core::read_only();
  if (axis.is_none() && !x->contiguous()) fail("PyToCPP: np.put_along_axis with axis=None needs an array that is not a slice");
  const Array indices = core::checked_places(a, given);
  const int along = axis.is_none() ? 0 : core::axis_in(int_(axis).to_i64(), a->shape_.n);
  const Dims shape = core::shape_along(a, indices, along);
  const Array from = broadcast_to(core::value_for(values, a->kind), shape);
  const std::size_t size = static_cast<std::size_t>(size_of(a->kind));
  core::along_axis(a, indices, along, from, shape, [size](char* to, const char* v) { std::memcpy(to, v, size); });
}
namespace core {
inline void check_kth(const Array& a, const Any& kth, const Any& axis) {
  const std::int64_t n = axis.is_none() ? a->count() : a->shape_[axis_in(int_(axis).to_i64(), a->shape_.n)];
  const Dims places = dims_of(kth);
  for (int i = 0; i < places.n; ++i)
    if (places[i] < -n || places[i] >= n) fail("kth(=" + std::to_string(places[i] < 0 ? places[i] + n : places[i]) + ") out of bounds (" + std::to_string(n) + ")");
}
}  // namespace core
PYRT_NP Array partition(const Any& x, const Any& kth, const Any& axis) {
  const Array a = asarray_of(x);
  core::check_kth(a, kth, axis);
  return sort(a, axis);
}
PYRT_NP Array argpartition(const Any& x, const Any& kth, const Any& axis) {
  const Array a = asarray_of(x);
  core::check_kth(a, kth, axis);
  return a->argsort(axis);
}
PYRT_NP void putmask(const Array& a, const Any& mask, const Any& values) {
  if (!a->writeable) core::read_only();
  const Array flags = asarray_of(mask)->astype(Kind::Bool)->reshaped({-1}), v = core::value_for(values, a->kind)->copy()->reshaped({-1});
  if (flags->count() != a->count()) fail("putmask: mask and data must be the same size");
  const std::int64_t n = v->count(), size = size_of(a->kind);
  if (n == 0) return;
  std::int64_t i = 0;
  loop<1>(a->shape_, {&a->strides}, {a->p}, [&](std::array<char*, 1> at, std::array<std::int64_t, 1> by, std::int64_t m) {
    for (std::int64_t k = 0; k < m; ++k, ++i)
      if (flags->p[i]) std::memcpy(at[0] + k * by[0], v->p + i % n * size, static_cast<std::size_t>(size));
  });
}
PYRT_NP void place(const Array& a, const Any& mask, const Any& values) {
  if (!a->writeable) core::read_only();
  const Array flags = asarray_of(mask)->astype(Kind::Bool)->reshaped({-1}), v = core::value_for(values, a->kind)->copy()->reshaped({-1});
  if (flags->count() != a->count()) fail("place: mask and data must be the same size");
  const std::int64_t n = v->count(), size = size_of(a->kind);
  if (n == 0) {
    if (flags->any()->at<bool>()) fail("Cannot insert from an empty array!");
    return;
  }
  std::int64_t i = 0, used = 0;
  loop<1>(a->shape_, {&a->strides}, {a->p}, [&](std::array<char*, 1> at, std::array<std::int64_t, 1> by, std::int64_t m) {
    for (std::int64_t k = 0; k < m; ++k, ++i)
      if (flags->p[i]) std::memcpy(at[0] + k * by[0], v->p + used++ % n * size, static_cast<std::size_t>(size));
  });
}
PYRT_NP void put(const Array& a, const Any& given, const Any& values) {
  if (!a->writeable) core::read_only();
  const Array places = asarray_of(given), v = core::value_for(values, a->kind)->copy()->reshaped({-1});
  if (is_float(places->kind) && places->count()) fail<TypeError>("Cannot cast array data from " + dtype::of(places->kind)->py_repr().to_std() + " to dtype('int64') according to the rule 'safe'");
  const Array at = places->astype(Kind::I64);
  const std::int64_t n = v->count(), size = size_of(a->kind), all = a->count();
  if (n == 0) return;
  for (std::int64_t i = 0; i < at->count(); ++i) {
    std::int64_t k = reinterpret_cast<const std::int64_t*>(at->p)[i];
    if (k < -all || k >= all) fail<IndexError>("index " + std::to_string(k) + " is out of bounds for axis 0 with size " + std::to_string(all));
    if (k < 0) k += all;
    char* q = a->p;
    for (int d = a->shape_.n - 1; d >= 0; --d) q += k % a->shape_[d] * a->strides[d], k /= a->shape_[d];
    std::memcpy(q, v->p + i % n * size, static_cast<std::size_t>(size));
  }
}
PYRT_NP Array compress(const Any& condition, const Any& x, const Any& axis) {
  const Array flags = asarray_of(condition);
  if (flags->shape_.n != 1) fail("condition must be a 1-d array");
  return asarray_of(x)->take(Any(flatnonzero(flags)), axis);
}
PYRT_NP Array choose(const Any& given, const Any& choices, const Str& mode) {
  const Array which = asarray_of(given);
  if (is_float(which->kind)) fail<TypeError>("Cannot cast array data from " + dtype::of(which->kind)->py_repr().to_std() + " to dtype('int64') according to the rule 'safe'");
  std::vector<Array> list = core::arrays_in(choices);
  Kind k = list[0]->kind;
  Dims shape = which->shape_;
  for (const Array& a : list) k = core::joined_kind(k, a->kind), shape = broadcast(shape, a->shape_);
  for (Array& a : list) a = broadcast_to(a->astype(k), shape)->copy();
  const Array at = broadcast_to(which->astype(Kind::I64), shape)->copy(), out = ndarray::make(k, shape);
  const std::int64_t m = std::ssize(list), size = size_of(k);
  for (std::int64_t i = 0, n = out->count(); i < n; ++i) {
    std::int64_t w = reinterpret_cast<const std::int64_t*>(at->p)[i];
    if (w < 0 || w >= m) {
      if (mode == "clip") w = std::clamp<std::int64_t>(w, 0, m - 1);
      else if (mode == "wrap") w = ((w % m) + m) % m;
      else fail("invalid entry in choice array");
    }
    std::memcpy(out->p + i * size, list[static_cast<std::size_t>(w)]->p + i * size, static_cast<std::size_t>(size));
  }
  return out->scalar_if_0d();
}
PYRT_NP Array setxor1d(const Any& a, const Any& b) {
  const Array x = setdiff1d(a, b), y = setdiff1d(b, a);
  return sort(core::join({x, y}, 0));
}
PYRT_NP bool array_equiv(const Any& a, const Any& b) {
  const Array x = asarray_of(a), y = asarray_of(b);
  for (int i = 1; i <= std::min(x->shape_.n, y->shape_.n); ++i)
    if (const std::int64_t p = x->shape_[x->shape_.n - i], q = y->shape_[y->shape_.n - i]; p != q && p != 1 && q != 1) return false;
  return binary(Op::Eq, x, y)->all()->at<bool>();
}
PYRT_NP Array piecewise(const Any& given, const Any& conditions, const Any& functions) {
  const Array x = asarray_of(given);
  std::vector<Any> tests, what;
  const bool alone = !core::is_list(conditions) || (asarray_of(conditions[Int(0)])->shape_.n == 0 && x->shape_.n != 0);
  if (alone) tests.push_back(conditions);
  else
    for (const Any& c : conditions) tests.push_back(c);
  for (const Any& f : functions) what.push_back(f);
  if (what.size() != tests.size() && what.size() != tests.size() + 1)
    fail("with " + std::to_string(tests.size()) + " condition(s), either " + std::to_string(tests.size()) + " or " + std::to_string(tests.size() + 1) + " functions are expected");
  std::vector<Array> flags;
  Array none = ndarray::make(Kind::Bool, x->shape_);
  core::assign(*none, ndarray::number(true));
  for (const Any& c : tests) {
    flags.push_back(broadcast_to(asarray_of(c)->astype(Kind::Bool), x->shape_)->copy());
    none = binary(Op::And, none, logical_not(flags.back()));
  }
  if (what.size() > tests.size()) flags.push_back(none);
  Array out = ndarray::zeros(x->kind, x->shape_);
  for (std::size_t i = 0; i < flags.size(); ++i) {
    const Any& f = what[i];
    const core::Items where_ = core::items_of(flags[i]);
    if (f.is_int() || f.is_float() || f.is_bool() || detail::object_cast<ndarray>(f.object())) core::store(*out, where_, core::value_for(f, out->kind));
    else if (const Array some = core::taken(*x, where_); some->count()) core::store(*out, where_, core::value_for(f(Any(some)), out->kind));
  }
  return out;
}
PYRT_NP Array fromfunction(const Any& function, const Any& shape, const Any& type) {
  const Array places = indices(shape)->astype(core::to_kind(type));
  Args args;
  for (std::int64_t i = 0; i < places->shape_[0]; ++i) args.pos.push_back(Any(places->row(i)));
  return asarray_of(function.call_args(args));
}
namespace core {
inline Array bits(const Any& x, const Any& axis, bool pack) {
  Array a = asarray_of(x);
  if (pack ? is_float(a->kind) : a->kind != Kind::U8) fail<TypeError>(pack ? "Expected an input array of integer or boolean data type" : "Expected an input array of unsigned byte data type");
  if (pack) a = a->astype(Kind::Bool);
  if (axis.is_none()) a = a->reshaped({-1});
  const int along = axis.is_none() ? 0 : axis_in(int_(axis).to_i64(), a->shape_.n);
  Dims shape = a->shape_;
  shape[along] = pack ? (shape[along] + 7) / 8 : shape[along] * 8;
  const Array out = ndarray::zeros(Kind::U8, shape);
  const std::int64_t by = out->strides[along];
  lines(*a, along, *out, 1, [&](const char* p, std::int64_t step, std::int64_t n, char* q) {
    for (std::int64_t i = 0; i < (pack ? n : 8 * n); ++i) {
      const int shift = 7 - static_cast<int>(i % 8);
      if (pack) q[i / 8 * by] = static_cast<char>(q[i / 8 * by] | (p[i * step] ? 1 << shift : 0));
      else q[i * by] = static_cast<char>(p[i / 8 * step] >> shift & 1);
    }
  });
  return out;
}
}  // namespace core
PYRT_NP Array packbits(const Any& a, const Any& axis) { return core::bits(a, axis, true); }
PYRT_NP Array unpackbits(const Any& a, const Any& axis) { return core::bits(a, axis, false); }
PYRT_NP Array add_reduceat(const Any& x, const Any& given, const Int& axis) {
  const Array a = asarray_of(x), places = asarray_of(given)->astype(Kind::I64);
  const int along = core::axis_in(axis.to_i64(), a->shape_.n);
  const std::int64_t n = a->shape_[along], m = places->count();
  const std::int64_t* p = reinterpret_cast<const std::int64_t*>(places->p);
  std::vector<Array> out;
  for (std::int64_t i = 0; i < m; ++i) {
    if (p[i] < 0 || p[i] >= n) fail<IndexError>("index " + std::to_string(p[i]) + " out-of-bounds in add.reduceat [0, " + std::to_string(n) + ")");
    const std::int64_t to = i + 1 < m ? p[i + 1] : n;
    out.push_back(core::part_of(a, along, p[i], std::max(to, p[i] + 1))->sum(Any(Int(along)), None, true));
  }
  if (out.empty()) return core::part_of(a, along, 0, 0)->copy();
  return core::join(out, along);
}

// ---- Products, types and texts ---------------------------------------------------------------------------------------------------
PYRT_NP Array tensordot(const Any& given_a, const Any& given_b, const Any& axes) {
  const Array a = asarray_of(given_a), b = asarray_of(given_b);
  Dims of_a, of_b;
  if (!core::is_list(axes)) {
    const std::int64_t n = int_(axes).to_i64();
    for (std::int64_t i = 0; i < n; ++i) of_a.push(i - n), of_b.push(i);
  } else of_a = dims_of(axes[Int(0)]), of_b = dims_of(axes[Int(1)]);
  bool fits = of_a.n == of_b.n && of_a.n <= a->shape_.n && of_b.n <= b->shape_.n;
  unsigned used_a = 0, used_b = 0;
  for (int i = 0; fits && i < of_a.n; ++i) {
    of_a[i] = core::axis_in(of_a[i], a->shape_.n), of_b[i] = core::axis_in(of_b[i], b->shape_.n);
    fits = a->shape_[static_cast<int>(of_a[i])] == b->shape_[static_cast<int>(of_b[i])];
    used_a |= 1u << of_a[i], used_b |= 1u << of_b[i];
  }
  if (!fits) fail("shape-mismatch for sum");
  Dims shape, sa, ta, sb, tb;
  std::int64_t inner_ = 1, rows = 1, cols = 1;
  for (int i = 0; i < a->shape_.n; ++i)
    if (!(used_a >> i & 1)) sa.push(a->shape_[i]), ta.push(a->strides[i]), shape.push(a->shape_[i]), rows *= a->shape_[i];
  for (int i = 0; i < of_a.n; ++i) {
    const int p = static_cast<int>(of_a[i]), q = static_cast<int>(of_b[i]);
    sa.push(a->shape_[p]), ta.push(a->strides[p]), sb.push(b->shape_[q]), tb.push(b->strides[q]), inner_ *= a->shape_[p];
  }
  for (int i = 0; i < b->shape_.n; ++i)
    if (!(used_b >> i & 1)) sb.push(b->shape_[i]), tb.push(b->strides[i]), shape.push(b->shape_[i]), cols *= b->shape_[i];
  const Array out = dot(Operand(a->view(a->p, sa, ta)->reshaped({rows, inner_})), Operand(b->view(b->p, sb, tb)->reshaped({inner_, cols})))->reshaped(shape);
  out->scalar = false;
  return out;
}
PYRT_NP Array vecdot(const Any& a, const Any& b, const Int& axis) {
  const Array x = asarray_of(a), y = asarray_of(b);
  const int p = core::axis_in(axis.to_i64(), x->shape_.n), q = core::axis_in(axis.to_i64(), y->shape_.n);
  if (x->shape_[p] != y->shape_[q])
    fail("vecdot: Input operand 1 has a mismatch in its core dimension 0, with gufunc signature (n),(n)->() (size " + std::to_string(y->shape_[q]) + " is different from " + std::to_string(x->shape_[p]) + ")");
  return (moveaxis(x, Int(p), Int(-1)) * moveaxis(y, Int(q), Int(-1)))->sum(Any(Int(-1)), Any(dtype::of(core::joined_kind(x->kind, y->kind))));
}
PYRT_NP Str array2string(const Any& x, const Any& precision, const Any& suppress_small, const Str& separator) {
  const Array a = asarray_of(x);
  const PrintOptions kept = print_options();
  struct Back {
    const PrintOptions& o;
    ~Back() { print_options() = o; }
  } back{kept};
  set_printoptions(precision, None, None, None, suppress_small);
  if (a->shape_.n == 0) return core::scalar_text(*a);
  return core::array_text(*a, separator.to_std(), 0, 0);
}
PYRT_NP VTuple<Int> strides_of(const ndarray& a) {
  Buffer<Int> out;
  for (int i = 0; i < a.strides.n; ++i) out.push_back(Int(a.strides[i]));
  return VTuple<Int>::adopt(std::move(out));
}

// ---- np.savez, np.load of .npz -----------------------------------------------------------------------------------------------------
namespace core {
inline std::uint32_t little(std::string_view s, std::size_t at, int bytes) {
  std::uint32_t v = 0;
  if (at + static_cast<std::size_t>(bytes) > s.size()) fail("PyToCPP: np.load: the .npz file is damaged");
  for (int i = 0; i < bytes; ++i) v |= std::uint32_t(static_cast<unsigned char>(s[at + static_cast<std::size_t>(i)])) << (8 * i);
  return v;
}
// What zlib calls inflate (RFC 1951), for files written by np.savez_compressed.
class Inflate {
 public:
  explicit Inflate(std::string_view s) : s_(s) {}
  std::string run(std::size_t size) {
    out_.reserve(size);
    for (bool last = false; !last;) {
      last = bits(1);
      const std::uint32_t way = bits(2);
      if (way == 0) stored();
      else if (way == 3) damaged();
      else {
        Table letters, distances;
        if (way == 1) {
          std::array<std::uint8_t, 320> n{};
          for (int i = 0; i < 288; ++i) n[static_cast<std::size_t>(i)] = i < 144 ? 8 : i < 256 ? 9 : i < 280 ? 7 : 8;
          letters.build(n.data(), 288);
          std::array<std::uint8_t, 30> d;
          d.fill(5);
          distances.build(d.data(), 30);
        } else read_tables(letters, distances);
        block(letters, distances);
      }
      if (out_.size() > size) damaged();
    }
    if (out_.size() != size) damaged();
    return std::move(out_);
  }

 private:
  struct Table {
    std::array<std::uint16_t, 16> count{};
    std::array<std::uint16_t, 320> symbol{};
    void build(const std::uint8_t* length, int n) {
      for (int i = 0; i < n; ++i) ++count[length[i]];
      count[0] = 0;
      std::array<std::uint16_t, 17> start{};
      for (std::size_t i = 1; i < 16; ++i) start[i + 1] = static_cast<std::uint16_t>(start[i] + count[i]);
      for (int i = 0; i < n; ++i)
        if (length[i]) symbol[start[length[i]]++] = static_cast<std::uint16_t>(i);
    }
  };
  [[noreturn]] static void damaged() { fail("PyToCPP: np.load: the .npz file is damaged"); }
  std::uint32_t bits(int n) {
    while (have_ < n) {
      if (at_ >= s_.size()) damaged();
      hold_ |= std::uint64_t(static_cast<unsigned char>(s_[at_++])) << have_;
      have_ += 8;
    }
    const std::uint32_t v = static_cast<std::uint32_t>(hold_ & ((std::uint64_t(1) << n) - 1));
    hold_ >>= n, have_ -= n;
    return v;
  }
  int symbol(const Table& t) {
    int code = 0, first = 0, index = 0;
    for (std::size_t n = 1; n < 16; ++n) {
      code |= static_cast<int>(bits(1));
      const int count = t.count[n];
      if (code - count < first) return t.symbol[static_cast<std::size_t>(index + code - first)];
      index += count, first = (first + count) << 1, code <<= 1;
    }
    damaged();
  }
  void stored() {
    hold_ = 0, have_ = 0;
    const std::uint32_t n = little(s_, at_, 2), other = little(s_, at_ + 2, 2);
    at_ += 4;
    if (n != (~other & 0xffff) || at_ + n > s_.size()) damaged();
    out_.append(s_.substr(at_, n));
    at_ += n;
  }
  void read_tables(Table& letters, Table& distances) {
    const int a = static_cast<int>(bits(5)) + 257, b = static_cast<int>(bits(5)) + 1, c = static_cast<int>(bits(4)) + 4;
    if (a > 286 || b > 30) damaged();
    static constexpr std::uint8_t order[19] = {16, 17, 18, 0, 8, 7, 9, 6, 10, 5, 11, 4, 12, 3, 13, 2, 14, 1, 15};
    std::array<std::uint8_t, 320> n{};
    for (int i = 0; i < c; ++i) n[order[i]] = static_cast<std::uint8_t>(bits(3));
    Table lengths;
    lengths.build(n.data(), 19);
    n.fill(0);
    for (int i = 0; i < a + b;) {
      const int v = symbol(lengths);
      if (v < 16) {
        n[static_cast<std::size_t>(i++)] = static_cast<std::uint8_t>(v);
        continue;
      }
      if (v == 16 && i == 0) damaged();
      const std::uint8_t again = v == 16 ? n[static_cast<std::size_t>(i - 1)] : std::uint8_t(0);
      for (int k = v == 16 ? 3 + static_cast<int>(bits(2)) : v == 17 ? 3 + static_cast<int>(bits(3)) : 11 + static_cast<int>(bits(7)); k > 0; --k) {
        if (i >= a + b) damaged();
        n[static_cast<std::size_t>(i++)] = again;
      }
    }
    letters.build(n.data(), a);
    distances.build(n.data() + a, b);
  }
  void block(const Table& letters, const Table& distances) {
    static constexpr std::uint16_t length[29] = {3, 4, 5, 6, 7, 8, 9, 10, 11, 13, 15, 17, 19, 23, 27, 31, 35, 43, 51, 59, 67, 83, 99, 115, 131, 163, 195, 227, 258};
    static constexpr std::uint8_t more[29] = {0, 0, 0, 0, 0, 0, 0, 0, 1, 1, 1, 1, 2, 2, 2, 2, 3, 3, 3, 3, 4, 4, 4, 4, 5, 5, 5, 5, 0};
    static constexpr std::uint16_t far[30] = {1, 2, 3, 4, 5, 7, 9, 13, 17, 25, 33, 49, 65, 97, 129, 193, 257, 385, 513, 769, 1025, 1537, 2049, 3073, 4097, 6145, 8193, 12289, 16385, 24577};
    static constexpr std::uint8_t farther[30] = {0, 0, 0, 0, 1, 1, 2, 2, 3, 3, 4, 4, 5, 5, 6, 6, 7, 7, 8, 8, 9, 9, 10, 10, 11, 11, 12, 12, 13, 13};
    for (;;) {
      const int v = symbol(letters);
      if (v == 256) return;
      if (v < 256) {
        out_ += static_cast<char>(v);
        continue;
      }
      if (v > 285) damaged();
      const std::size_t n = length[v - 257] + bits(more[v - 257]);
      const int d = symbol(distances);
      if (d > 29) damaged();
      const std::size_t back = far[d] + bits(farther[d]);
      if (back > out_.size()) damaged();
      for (std::size_t i = 0; i < n; ++i) out_ += out_[out_.size() - back];
    }
  }
  std::string_view s_;
  std::string out_;
  std::size_t at_ = 0;
  std::uint64_t hold_ = 0;
  int have_ = 0;
};
PYRT_NP void save_zip(const Any& file, const Dict<Str, Any>& named, const std::vector<Any>& others) {
  std::vector<std::pair<std::string, std::string>> parts;
  for (const auto& [key, value] : named.items()) parts.emplace_back(key.to_std(), npy_bytes(value));
  for (std::size_t i = 0; i < others.size(); ++i) {
    const std::string name = "arr_" + std::to_string(i);
    for (const auto& part : parts)
      if (part.first == name) fail("Cannot use un-named variables and keyword " + name);
    parts.emplace_back(name, npy_bytes(others[i]));
  }
  std::string out, listing;
  const auto put = [](std::string& to, std::uint64_t v, int bytes) {
    for (int i = 0; i < bytes; ++i) to += static_cast<char>(v >> (8 * i) & 255);
  };
  for (const auto& [name, data] : parts) {
    if (data.size() >= 0xffffffffu || out.size() >= 0xffffffffu) fail("PyToCPP: np.savez supports files up to 4 GB");
    const std::uint64_t sum = static_cast<std::uint64_t>(binascii::crc32(Bytes(data)).to_i64());
    std::string common;                                     // version, flags, stored, 1 January 1980, sum, sizes
    put(common, 20, 2), put(common, 0x0800, 2), put(common, 0, 2), put(common, 0, 2), put(common, 33, 2), put(common, sum, 4);
    put(common, data.size(), 4), put(common, data.size(), 4), put(common, name.size() + 4, 2), put(common, 0, 2);
    listing += "PK\x01\x02";
    put(listing, 20, 2);
    listing += common;
    put(listing, 0, 2), put(listing, 0, 2), put(listing, 0, 2), put(listing, 0, 4), put(listing, out.size(), 4);
    listing += name + ".npy";
    out += "PK\x03\x04" + common + name + ".npy" + data;
  }
  const std::size_t from = out.size();
  out += listing + "PK\x05\x06";
  put(out, 0, 4), put(out, parts.size(), 2), put(out, parts.size(), 2), put(out, listing.size(), 4), put(out, from, 4), put(out, 0, 2);
  if (!is_path(file)) return void(file.call_method("write", Bytes(out)));
  std::string name = path_of(file).to_std();
  if (!name.ends_with(".npz")) name += ".npz";
  const Ref<BinaryFile> f = open_binary(Str(name), "wb");
  f->write(Bytes(out));
  f->close();
}
inline Bytes contents(const Any& file) {
  if (!is_path(file)) return cast<Bytes>(file.call_method("read"));
  const Ref<BinaryFile> f = open_binary(path_of(file), "rb");
  const Bytes data = f->read();
  f->close();
  return data;
}
inline Ref<NpzFile> read_zip(const Any& file, std::string_view s) {
  Ref<NpzFile> out(new NpzFile);
  out->name = is_path(file) ? path_of(file) : Str("object");
  const std::size_t end = s.rfind("PK\x05\x06");
  if (end == std::string_view::npos) fail("File is not a zip file");
  const std::uint32_t count = little(s, end + 10, 2);
  std::size_t at = little(s, end + 16, 4);
  for (std::uint32_t i = 0; i < count; ++i) {
    if (s.substr(std::min(at, s.size()), 4) != "PK\x01\x02") fail("PyToCPP: np.load: the .npz file is damaged or larger than 4 GB");
    const std::uint32_t way = little(s, at + 10, 2), packed = little(s, at + 20, 4), size = little(s, at + 24, 4), name = little(s, at + 28, 2),
                        extra = little(s, at + 30, 2), note = little(s, at + 32, 2);
    const std::size_t head = little(s, at + 42, 4), from = head + 30 + little(s, head + 26, 2) + little(s, head + 28, 2);
    std::string key(s.substr(at + 46, name));
    if (from + packed > s.size()) fail("PyToCPP: np.load: the .npz file is damaged or larger than 4 GB");
    if (way != 0 && way != 8) fail("PyToCPP: np.load: this way of packing a .npz file is not supported");
    const std::string_view data = s.substr(from, packed);
    if (key.ends_with(".npy")) key.resize(key.size() - 4);
    out->parts.emplace_back(Str(key), way == 0 ? Bytes(std::string(data)) : Bytes(Inflate(data).run(size)));
    at += 46 + name + extra + note;
  }
  return out;
}
}  // namespace core
PYRT_NP Ref<NpzFile> load_npz(const Any& file) {
  const Bytes data = core::contents(file);
  if (!data.view().starts_with("PK")) fail("PyToCPP: np.load: this is not a .npz file");
  return core::read_zip(file, data.view());
}
PYRT_NP Any load_any(const Any& file) {
  const Bytes data = core::contents(file);
  return data.view().starts_with("PK") ? Any(core::read_zip(file, data.view())) : Any(core::npy_array(data.view()));
}
PYRT_NP List<Str> NpzFile::files() const {
  List<Str> out = List<Str>::make();
  for (const auto& part : parts) out.append(part.first);
  return out;
}
PYRT_NP bool NpzFile::has(const Any& key) const {
  return key.is_str() && std::any_of(parts.begin(), parts.end(), [&](const auto& p) { return p.first == key.as_str(); });
}
PYRT_NP Array NpzFile::get(const Str& key) const {
  for (const auto& [name_, data] : parts)
    if (name_ == key || name_ + ".npy" == key) return core::npy_array(data.view());
  raise_key(Any(key));
}
PYRT_NP Any NpzFile::raise_key(const Any& key) const { throw_key_error(Any(Str(str(key).to_std() + " is not a file in the archive"))); }
PYRT_NP List<Tuple<Str, Array>> NpzFile::items() const {
  List<Tuple<Str, Array>> out = List<Tuple<Str, Array>>::make();
  for (const auto& [name_, data] : parts) out.append({name_, core::npy_array(data.view())});
  return out;
}
PYRT_NP List<Array> NpzFile::values() const {
  List<Array> out = List<Array>::make();
  for (const auto& [name_, data] : parts) out.append(core::npy_array(data.view()));
  return out;
}
PYRT_NP Str NpzFile::py_repr() {
  std::string out = "NpzFile " + repr(name).to_std() + " with keys: ";
  for (std::size_t i = 0; i < parts.size() && i < 5; ++i) out += (i ? ", " : "") + parts[i].first.to_std();
  return out + (parts.size() > 5 ? "..." : "");
}
}  // namespace py::numpy
