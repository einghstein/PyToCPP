// Python's numpy.linalg: a part of it, for single matrices.  The methods are LAPACK's, the last digit
// of a result can differ, as it does between two builds of numpy.
#pragma once

#include "mod_numpy.hpp"

namespace py::numpy_linalg {
using numpy::Array;
using numpy::Kind;

class LinAlgError : public PYRT_BASE ValueError {
 public:
  Str py_type_name() override { return "LinAlgError"; }
  std::string_view py_module() override { return "numpy.linalg"; }
};

namespace core {
template <class X>
Array square(const X& x) {
  Array a = numpy::asarray_of(x);
  if (a->shape_.n < 2) throw_new<LinAlgError>(Str(std::to_string(a->shape_.n) + "-dimensional array given. Array must be at least two-dimensional"));
  if (a->shape_.n > 2) numpy::fail("PyToCPP: numpy.linalg supports stacks of matrices in det() and inv() only");
  if (a->shape_[0] != a->shape_[1]) throw_new<LinAlgError>(Str("Last 2 dimensions of the array must be square"));
  return a;
}
// PA = LU in place, as LAPACK does it.  Returns the sign of the permutation, 0 if singular.
template <class T>
int factor(T* a, std::int64_t n, std::vector<std::int64_t>& order) {
  int sign = 1;
  bool singular = false;
  order.resize(static_cast<std::size_t>(n));
  std::iota(order.begin(), order.end(), std::int64_t(0));
  for (std::int64_t k = 0; k < n; ++k) {
    std::int64_t best = k;
    for (std::int64_t i = k + 1; i < n; ++i)
      if (std::fabs(a[i * n + k]) > std::fabs(a[best * n + k])) best = i;
    if (a[best * n + k] == T(0)) {
      singular = true;
      continue;
    }
    if (best != k) {
      std::swap_ranges(a + k * n, a + (k + 1) * n, a + best * n);
      std::swap(order[k], order[best]);
      sign = -sign;
    }
    const T by = T(1) / a[k * n + k];
    for (std::int64_t i = k + 1; i < n; ++i) {
      const T f = a[i * n + k] *= by;
      if (f != T(0))
        for (std::int64_t j = k + 1; j < n; ++j) a[i * n + j] -= f * a[k * n + j];
    }
  }
  return singular ? 0 : sign;
}
// f of each matrix of a stack; the results are stacked the same way.
template <class F>
Array each_matrix(const Array& a, F f) {
  const int d = a->shape_.n;
  if (a->shape_[d - 1] != a->shape_[d - 2]) throw_new<LinAlgError>(Str("Last 2 dimensions of the array must be square"));
  const std::int64_t n = a->shape_[d - 1];
  numpy::Dims shape = a->shape_;
  shape.erase(d - 1), shape.erase(d - 2);
  const std::int64_t count = shape.product();
  if (count == 0 || n == 0) numpy::fail("PyToCPP: numpy.linalg does not support empty stacks of matrices");
  const Array all = a->reshaped({count, n, n});
  std::vector<Array> out;
  for (std::int64_t i = 0; i < count; ++i) out.push_back(f(all->view(all->p + i * all->strides[0], {n, n}, {all->strides[1], all->strides[2]})));
  if (out[0]->shape_.n == 2) shape.push(n), shape.push(n);
  return numpy::stack(out)->reshaped(shape);
}
}  // namespace core

template <class X>
Array det(const X& x) {
  if (const Array given = numpy::asarray_of(x); given->shape_.n > 2) return core::each_matrix(given, [](const Array& m) { return det(m); });
  const Array a = core::square(x);
  const Kind k = a->kind == Kind::F32 ? Kind::F32 : Kind::F64;
  const Array lu = a->astype(k);
  return numpy::visit(k, [&](auto t) -> Array {
    using T = decltype(t);
    if constexpr (std::is_floating_point_v<T>) {
      std::vector<std::int64_t> order;
      T* p = reinterpret_cast<T*>(lu->p);
      const std::int64_t n = lu->shape_[0];
      const int sign = core::factor(p, n, order);
      if (!sign) return numpy::ndarray::number(T(0));
      T s = static_cast<T>(sign), log = 0;                  // numpy multiplies e^(sum of the logarithms)
      for (std::int64_t i = 0; i < n; ++i) {
        const T d = p[i * n + i];
        if (d < 0) s = -s;
        log += std::log(std::fabs(d));
      }
      return numpy::ndarray::number(static_cast<T>(s * std::exp(log)));
    } else return lu;
  });
}
template <class X, class B>
Array solve(const X& x, const B& b) {
  const Array a = core::square(x), right = numpy::asarray_of(b);
  const std::int64_t n = a->shape_[0];
  if (right->shape_.n == 0 || right->shape_.n > 2) numpy::fail("PyToCPP: np.linalg.solve supports a vector or a matrix on the right side");
  if (right->shape_[0] != n)
    numpy::fail("solve: Input operand 1 has a mismatch in its core dimension 0, with gufunc signature " +
                std::string(right->shape_.n == 1 ? "(m,m),(m)->(m)" : "(m,m),(m,n)->(m,n)") + " (size " + std::to_string(right->shape_[0]) +
                " is different from " + std::to_string(n) + ")");
  const Kind k = a->kind == Kind::F32 && right->kind == Kind::F32 ? Kind::F32 : Kind::F64;
  const Array lu = a->astype(k), values = right->astype(k);
  const std::int64_t columns = right->shape_.n == 1 ? 1 : right->shape_[1];
  Array out = numpy::ndarray::make(k, right->shape_);
  numpy::visit(k, [&](auto t) {
    using T = decltype(t);
    if constexpr (std::is_floating_point_v<T>) {
      std::vector<std::int64_t> order;
      T *p = reinterpret_cast<T*>(lu->p), *o = reinterpret_cast<T*>(out->p);
      const T* v = reinterpret_cast<const T*>(values->p);
      if (!core::factor(p, n, order)) throw_new<LinAlgError>(Str("Singular matrix"));
      for (std::int64_t i = 0; i < n; ++i) std::copy(v + order[i] * columns, v + (order[i] + 1) * columns, o + i * columns);
      for (std::int64_t i = 0; i < n; ++i)
        for (std::int64_t j = 0; j < i; ++j)
          for (std::int64_t c = 0; c < columns; ++c) o[i * columns + c] -= p[i * n + j] * o[j * columns + c];
      for (std::int64_t i = n - 1; i >= 0; --i) {
        for (std::int64_t j = i + 1; j < n; ++j)
          for (std::int64_t c = 0; c < columns; ++c) o[i * columns + c] -= p[i * n + j] * o[j * columns + c];
        for (std::int64_t c = 0; c < columns; ++c) o[i * columns + c] /= p[i * n + i];
      }
    }
  });
  return out;
}
template <class X>
Array inv(const X& x) {
  if (const Array given = numpy::asarray_of(x); given->shape_.n > 2) return core::each_matrix(given, [](const Array& m) { return inv(m); });
  const Array a = core::square(x);
  return solve(a, numpy::eye(Int(a->shape_[0]), None, 0, Any(numpy::dtype::of(a->kind == Kind::F32 ? Kind::F32 : Kind::F64))));
}
template <class X>
Array matrix_power(const X& x, const Int& power) {
  Array a = core::square(x);
  std::int64_t n = power.to_i64();
  if (n < 0) a = inv(a), n = -n;
  Array out = numpy::eye(Int(a->shape_[0]), None, 0, Any(numpy::dtype::of(a->kind)));
  if (n == 0) return out;
  bool any = false;
  for (; n; n >>= 1) {
    if (n & 1) out = any ? numpy::matmul(out, a) : a->copy(), any = true;
    if (n > 1) a = numpy::matmul(a, a);
  }
  return out;
}
template <class X>
Array norm(const X& x, const Any& ord = None, const Any& axis = None, bool keepdims = false) {
  Array a = numpy::asarray_of(x);
  if (!numpy::is_float(a->kind)) a = a->astype(Kind::F64);
  if (axis.is_none() && ord.is_none()) {
    const Array flat = a->reshaped({-1});
    const Array r = numpy::sqrt(numpy::dot(flat, flat));
    if (!keepdims) return r;
    numpy::Dims ones;
    for (int i = 0; i < a->shape_.n; ++i) ones.push(1);
    return r->reshaped(ones);
  }
  const bool vector = axis.is_int() || (axis.is_none() && a->shape_.n == 1);
  const double p = ord.is_none() ? 2.0 : ord.is_str() ? (ord.as_str().view() == "fro" && !vector ? 2.0 : numpy::nan) : float_(ord);
  if (std::isnan(p)) numpy::fail("Invalid norm order for vectors.");
  if (!vector) {
    if (!(ord.is_none() || ord.is_str())) {
      if (a->shape_.n != 2 || !axis.is_none() || (p != 1 && p != -1 && p != numpy::inf && p != -numpy::inf))
        numpy::fail("PyToCPP: np.linalg.norm of a matrix supports the orders None, 'fro', 1, -1, inf and -inf");
      const Array sums = numpy::absolute(a)->sum(Any(std::fabs(p) == 1 ? 0 : 1));
      const Array r = p > 0 ? sums->max() : sums->min();
      return keepdims ? r->reshaped({1, 1}) : r;
    }
    return numpy::sqrt(numpy::binary(numpy::Op::Mul, a, a)->sum(axis, None, keepdims));
  }
  const Array size = numpy::absolute(a);
  if (p == numpy::inf) return size->max(axis, keepdims);
  if (p == -numpy::inf) return size->min(axis, keepdims);
  if (p == 0) return numpy::binary(numpy::Op::Ne, a, 0.0)->astype(a->kind)->sum(axis, None, keepdims);
  if (p == 1) return size->sum(axis, None, keepdims);
  if (p == 2) return numpy::sqrt(numpy::binary(numpy::Op::Mul, a, a)->sum(axis, None, keepdims));
  return numpy::binary(numpy::Op::Pow, numpy::binary(numpy::Op::Pow, size, p)->sum(axis, None, keepdims), 1.0 / p);
}
template <class X>
Array cholesky(const X& x) {
  const Array a = core::square(x)->astype(Kind::F64);
  const std::int64_t n = a->shape_[0];
  Array out = numpy::ndarray::zeros(Kind::F64, a->shape_);
  double* l = reinterpret_cast<double*>(out->p);
  const double* p = reinterpret_cast<const double*>(a->p);
  for (std::int64_t i = 0; i < n; ++i)
    for (std::int64_t j = 0; j <= i; ++j) {
      double sum = p[i * n + j];
      for (std::int64_t k = 0; k < j; ++k) sum -= l[i * n + k] * l[j * n + k];
      if (i == j) {
        if (!(sum > 0)) throw_new<LinAlgError>(Str("Matrix is not positive definite"));
        l[i * n + i] = std::sqrt(sum);
      } else l[i * n + j] = sum / l[j * n + j];
    }
  return out;
}

// ---- Results with names: eigh(a).eigenvalues, or w, v = eigh(a) ------------------------------------------------
class Result final : public Object {
 public:
  const char* name;
  std::vector<std::pair<const char*, Array>> items;
  Result(const char* name, std::vector<std::pair<const char*, Array>> items) : name(name), items(std::move(items)) {}
  Array first() const { return items[0].second; }
  Array second() const { return items[1].second; }
  Array third() const { return items[2].second; }
  Array __getitem__(const Int& i) const {
    const std::int64_t n = static_cast<std::int64_t>(items.size()), k = i.to_i64() < 0 ? i.to_i64() + n : i.to_i64();
    if (k < 0 || k >= n) throw_new<IndexError>(Str("tuple index out of range"));
    return items[static_cast<std::size_t>(k)].second;
  }
  Int __len__() const { return static_cast<std::int64_t>(items.size()); }
  Iter<Array> __iter__() const { return each(Ref<Result>(const_cast<Result*>(this))); }
  static Iter<Array> each(Ref<Result> r) {
    for (std::size_t i = 0; i < r->items.size(); ++i) co_yield r->items[i].second;
  }
  static Iter<Any> each_any(Ref<Result> r) {
    for (std::size_t i = 0; i < r->items.size(); ++i) co_yield Any(r->items[i].second);
  }
  Str py_type_name() override { return name; }
  std::string_view py_module() override { return "numpy.linalg._linalg"; }
  bool py_is_tuple() override { return true; }
  Int py_len() override { return __len__(); }
  Iter<Any> py_iter() override { return each_any(Ref<Result>(this)); }
  Any py_getitem(const Any& i) override { return __getitem__(int_(i)); }
  Any py_getattr(std::string_view attribute) override {
    for (const auto& [n, a] : items)
      if (attribute == n) return a;
    return Object::py_getattr(attribute);
  }
  Str py_repr() override {
    std::string out = std::string(name) + "(";
    for (std::size_t i = 0; i < items.size(); ++i) out += std::string(i ? ", " : "") + items[i].first + "=" + repr(Any(items[i].second)).to_std();
    return out + ")";
  }
};

namespace core {
// A matrix of doubles by columns, which is how the methods below walk through it.
struct Columns {
  std::int64_t m, n;
  std::vector<double> v;
  Columns(std::int64_t m, std::int64_t n) : m(m), n(n), v(static_cast<std::size_t>(m * n)) {}
  double* operator[](std::int64_t j) { return v.data() + j * m; }
  const double* operator[](std::int64_t j) const { return v.data() + j * m; }
};
inline Array matrix(const Array& a) {
  if (a->shape_.n < 2) throw_new<LinAlgError>(Str(std::to_string(a->shape_.n) + "-dimensional array given. Array must be at least two-dimensional"));
  if (a->shape_.n > 2) numpy::fail("PyToCPP: numpy.linalg supports stacks of matrices in det() and inv() only");
  return a;
}
inline Kind result_kind(const Array& a) { return a->kind == Kind::F32 ? Kind::F32 : Kind::F64; }
inline Columns read(const Array& a, bool turned = false) {
  const Array x = turned ? a->astype(Kind::F64) : a->T()->astype(Kind::F64);                 // astype() writes row after row
  Columns out(x->shape_[1], x->shape_[0]);
  if (x->count()) std::memcpy(out.v.data(), x->p, out.v.size() * 8);
  return out;
}
inline Array write(const Columns& c, Kind k, bool turned = false) {
  Array a = numpy::ndarray::make(Kind::F64, {c.n, c.m});
  if (!c.v.empty()) std::memcpy(a->p, c.v.data(), c.v.size() * 8);
  return (turned ? a : a->T())->astype(k);
}
inline Array write(const std::vector<double>& v, Kind k) {
  Array a = numpy::ndarray::make(Kind::F64, {static_cast<std::int64_t>(v.size())});
  if (!v.empty()) std::memcpy(a->p, v.data(), v.size() * 8);
  return a->astype(k);
}
inline double times(const double* a, const double* b, std::int64_t n) {
  double s = 0;
  for (std::int64_t i = 0; i < n; ++i) s += a[i] * b[i];
  return s;
}
inline void turn(double* a, double* b, std::int64_t n, double c, double s) {
  for (std::int64_t i = 0; i < n; ++i) {
    const double x = a[i], y = b[i];
    a[i] = c * x - s * y, b[i] = s * x + c * y;
  }
}
inline void finite(const Columns& a, const char* what) {
  for (double x : a.v)
    if (!std::isfinite(x)) throw_new<LinAlgError>(Str(what));
}
// Eigenvalues of a symmetric matrix, the smallest first, by Jacobi's rotations; the columns of `v` are the vectors.
inline std::vector<double> symmetric(Columns& a, Columns& v) {
  const std::int64_t n = a.n;
  for (std::int64_t i = 0; i < n; ++i) v[i][i] = 1;
  for (int round = 0; round < 100; ++round) {
    double off = 0, all = 0;
    for (std::int64_t j = 0; j < n; ++j)
      for (std::int64_t i = 0; i < n; ++i) (i == j ? all : off) += a[j][i] * a[j][i];
    if (off <= 1e-36 * (off + all)) break;
    for (std::int64_t p = 0; p < n; ++p)
      for (std::int64_t q = p + 1; q < n; ++q) {
        const double x = a[q][p];
        if (std::fabs(x) <= 1e-300) continue;
        const double theta = (a[q][q] - a[p][p]) / (2 * x), t = (theta < 0 ? -1 : 1) / (std::fabs(theta) + std::hypot(theta, 1.0));
        const double c = 1 / std::hypot(t, 1.0), s = t * c;
        turn(a[p], a[q], n, c, s);
        for (std::int64_t k = 0; k < n; ++k) {
          const double u = a[k][p], w = a[k][q];
          a[k][p] = c * u - s * w, a[k][q] = s * u + c * w;
        }
        turn(v[p], v[q], n, c, s);
      }
  }
  std::vector<std::int64_t> order(static_cast<std::size_t>(n));
  std::iota(order.begin(), order.end(), std::int64_t(0));
  std::stable_sort(order.begin(), order.end(), [&](std::int64_t i, std::int64_t j) { return a[i][i] < a[j][j]; });
  std::vector<double> values;
  Columns sorted(n, n);
  for (std::int64_t k = 0; k < n; ++k) {
    values.push_back(a[order[k]][order[k]]);
    std::copy(v[order[k]], v[order[k]] + n, sorted[k]);
  }
  v = std::move(sorted);
  return values;
}
// A = U diag(s) V^T for m >= n, the largest s first: Jacobi's rotations of the columns (Hestenes).
inline std::vector<double> singular(Columns& u, Columns& v) {
  const std::int64_t m = u.m, n = u.n;
  for (std::int64_t i = 0; i < n; ++i) v[i][i] = 1;
  bool again = true;
  for (int round = 0; again && round < 100; ++round) {
    again = false;
    for (std::int64_t p = 0; p < n; ++p)
      for (std::int64_t q = p + 1; q < n; ++q) {
        const double a = times(u[p], u[p], m), b = times(u[q], u[q], m), x = times(u[p], u[q], m);
        if (std::fabs(x) <= 1e-16 * std::sqrt(a * b) || x == 0) continue;
        again = true;
        const double theta = (b - a) / (2 * x), t = (theta < 0 ? -1 : 1) / (std::fabs(theta) + std::hypot(theta, 1.0));
        const double c = 1 / std::hypot(t, 1.0), s = t * c;
        turn(u[p], u[q], m, c, s);
        turn(v[p], v[q], n, c, s);
      }
  }
  std::vector<double> size(static_cast<std::size_t>(n)), values;
  for (std::int64_t j = 0; j < n; ++j) size[j] = std::sqrt(times(u[j], u[j], m));
  std::vector<std::int64_t> order(static_cast<std::size_t>(n));
  std::iota(order.begin(), order.end(), std::int64_t(0));
  std::stable_sort(order.begin(), order.end(), [&](std::int64_t i, std::int64_t j) { return size[i] > size[j]; });
  Columns us(m, n), vs(n, n);
  const double least = n ? size[order[0]] * 1e-15 * static_cast<double>(std::max(m, n)) : 0;
  for (std::int64_t k = 0; k < n; ++k) {
    const std::int64_t j = order[k];
    values.push_back(size[j]);
    std::copy(v[j], v[j] + n, vs[k]);
    if (size[j] > least)
      for (std::int64_t i = 0; i < m; ++i) us[k][i] = u[j][i] / size[j];
  }
  u = std::move(us), v = std::move(vs);
  return values;
}
// Makes the columns that are zero, or not there yet, into unit vectors at right angles to the others.
inline Columns completed(const Columns& u, std::int64_t columns) {
  Columns out(u.m, columns);
  std::copy(u.v.begin(), u.v.end(), out.v.begin());
  std::int64_t next = 0;
  std::vector<char> done(static_cast<std::size_t>(columns));
  for (std::int64_t j = 0; j < u.n; ++j) done[j] = times(u[j], u[j], u.m) > 0.25;
  for (std::int64_t j = 0; j < columns; ++j) {
    while (!done[j]) {
      double* c = out[j];
      std::fill(c, c + u.m, 0.0);
      c[next++] = 1;
      for (int twice = 0; twice < 2; ++twice)
        for (std::int64_t k = 0; k < columns; ++k)
          if (done[k]) {
            const double by = times(c, out[k], u.m);
            for (std::int64_t i = 0; i < u.m; ++i) c[i] -= by * out[k][i];
          }
      const double size = std::sqrt(times(c, c, u.m));
      if (size < 1e-3 && next < u.m) continue;
      for (std::int64_t i = 0; i < u.m; ++i) c[i] /= size;
      done[j] = true;
    }
  }
  return out;
}
struct Parts {
  Columns u, v;
  std::vector<double> s;
};
inline Parts parts_of(const Array& a) {                     // U, V by columns
  const bool wide = a->shape_[0] < a->shape_[1];
  Columns u = read(a, wide), v(u.n, u.n);
  finite(u, "SVD did not converge");
  std::vector<double> s = singular(u, v);
  if (wide) return {std::move(v), std::move(u), std::move(s)};
  return {std::move(u), std::move(v), std::move(s)};
}
inline double least_of(const std::vector<double>& s, double by) { return s.empty() ? 0 : s[0] * by; }
inline double epsilon(Kind k) { return k == Kind::F32 ? static_cast<double>(std::numeric_limits<float>::epsilon()) : std::numeric_limits<double>::epsilon(); }

inline Ref<Result> eigh(const Array& a, const Str& uplo, bool vectors) {
  const std::int64_t n = square(a)->shape_[0];
  const std::string_view half = uplo.view();
  if (half != "L" && half != "U" && half != "l" && half != "u") numpy::fail("UPLO argument must be 'L' or 'U'");
  const bool lower = half == "L" || half == "l";
  Columns c = read(a), v(n, n);
  for (std::int64_t j = 0; j < n; ++j)
    for (std::int64_t i = 0; i < n; ++i)
      if (lower ? i < j : i > j) c[j][i] = c[i][j];
  finite(c, "Eigenvalues did not converge");
  const std::vector<double> values = symmetric(c, v);
  std::vector<std::pair<const char*, Array>> items{{"eigenvalues", write(values, result_kind(a))}};
  if (vectors) items.push_back({"eigenvectors", write(v, result_kind(a))});
  return Ref<Result>(new Result("EighResult", std::move(items)));
}
inline Ref<Result> svd(const Array& given, bool full, bool vectors) {
  const Array a = matrix(given);
  const Kind k = result_kind(a);
  Parts p = parts_of(a);
  if (!vectors) return Ref<Result>(new Result("SVDResult", {{"S", write(p.s, k)}}));
  const std::int64_t least = std::min(a->shape_[0], a->shape_[1]);
  return Ref<Result>(new Result("SVDResult", {{"U", write(completed(p.u, full ? a->shape_[0] : least), k)}, {"S", write(p.s, k)},
                                              {"Vh", write(completed(p.v, full ? a->shape_[1] : least), k, true)}}));
}
inline Ref<Result> qr(const Array& given, const Str& mode) {  // Householder's reflections with the signs of LAPACK
  const Array a = matrix(given);
  const bool complete = mode.view() == "complete";
  if (!complete && mode.view() != "reduced") numpy::fail("PyToCPP: np.linalg.qr supports the modes 'reduced' and 'complete'");
  const std::int64_t m = a->shape_[0], n = a->shape_[1], least = std::min(m, n), size = complete ? m : least;
  Columns r = read(a), q(m, size);
  std::vector<std::vector<double>> mirrors;
  std::vector<double> weights;
  for (std::int64_t k = 0; k < least; ++k) {
    std::vector<double> v(r[k] + k, r[k] + m);
    const double rest = times(v.data() + 1, v.data() + 1, m - k - 1), top = v[0];
    double weight = 0;
    if (rest > 0) {
      const double beta = -std::copysign(std::hypot(top, std::sqrt(rest)), top);
      weight = (beta - top) / beta;
      for (double& x : v) x /= top - beta;
      v[0] = 1;
      for (std::int64_t j = k; j < n; ++j) {
        const double by = weight * times(v.data(), r[j] + k, m - k);
        for (std::int64_t i = k; i < m; ++i) r[j][i] -= by * v[static_cast<std::size_t>(i - k)];
      }
      r[k][k] = beta;
      std::fill(r[k] + k + 1, r[k] + m, 0.0);
    }
    mirrors.push_back(std::move(v)), weights.push_back(weight);
  }
  for (std::int64_t j = 0; j < size; ++j) {
    q[j][j] = 1;
    for (std::int64_t k = least - 1; k >= 0; --k) {
      const double by = weights[k] * times(mirrors[k].data(), q[j] + k, m - k);
      for (std::int64_t i = k; i < m; ++i) q[j][i] -= by * mirrors[k][static_cast<std::size_t>(i - k)];
    }
  }
  Columns top(size, n);
  for (std::int64_t j = 0; j < n; ++j)
    for (std::int64_t i = 0; i < std::min(j + 1, size); ++i) top[j][i] = r[j][i];
  return Ref<Result>(new Result("QRResult", {{"Q", write(q, result_kind(a))}, {"R", write(top, result_kind(a))}}));
}
inline Array inverse(const Array& a, double by) {            // V diag(1/s) U^T, small s left out
  const Parts p = parts_of(a);
  const double least = least_of(p.s, by);
  Columns out(a->shape_[1], a->shape_[0]);
  for (std::size_t k = 0; k < p.s.size(); ++k)
    if (p.s[k] > least)
      for (std::int64_t j = 0; j < out.n; ++j)
        for (std::int64_t i = 0; i < out.m; ++i) out[j][i] += p.v[static_cast<std::int64_t>(k)][i] / p.s[k] * p.u[static_cast<std::int64_t>(k)][j];
  return write(out, result_kind(a));
}
inline Tuple<Array, Array, Array, Array> lstsq(const Array& given, const Array& b, const Any& rcond) {
  const Array a = matrix(given);
  const std::int64_t m = a->shape_[0], n = a->shape_[1];
  if (b->shape_.n != 1 && b->shape_.n != 2) numpy::fail("PyToCPP: np.linalg.lstsq supports a vector or a matrix on the right side");
  if (b->shape_[0] != m) throw_new<LinAlgError>(Str("Incompatible dimensions"));
  const Kind k = a->kind == Kind::F32 && b->kind == Kind::F32 ? Kind::F32 : Kind::F64;
  const Parts p = parts_of(a);
  const double least = least_of(p.s, rcond.is_none() ? epsilon(k) * static_cast<double>(std::max(m, n)) : float_(rcond));
  const Columns y = read(b->shape_.n == 1 ? b->reshaped({-1, 1}) : b);
  Columns x(n, y.n);
  std::int32_t rank = 0;
  for (double s : p.s) rank += s > least;
  for (std::int64_t c = 0; c < y.n; ++c)
    for (std::int32_t i = 0; i < rank; ++i) {
      const double by = times(p.u[i], y[c], m) / p.s[static_cast<std::size_t>(i)];
      for (std::int64_t j = 0; j < n; ++j) x[c][j] += by * p.v[i][j];
    }
  std::vector<double> left;
  if (rank == n && m > n) {
    const Columns rows = read(a);
    for (std::int64_t c = 0; c < y.n; ++c) {
      std::vector<double> off(y[c], y[c] + m);
      for (std::int64_t j = 0; j < n; ++j)
        for (std::int64_t i = 0; i < m; ++i) off[static_cast<std::size_t>(i)] -= rows[j][i] * x[c][j];
      left.push_back(times(off.data(), off.data(), m));
    }
  }
  const Array out = write(x, k);
  return {b->shape_.n == 1 ? out->reshaped({-1}) : out, write(left, k), numpy::ndarray::number(rank), write(p.s, k)};
}
}  // namespace core

template <class X>
Ref<Result> eigh(const X& a, const Str& uplo = "L") { return core::eigh(numpy::asarray_of(a), uplo, true); }
template <class X>
Array eigvalsh(const X& a, const Str& uplo = "L") { return core::eigh(numpy::asarray_of(a), uplo, false)->first(); }
template <class X>
Ref<Result> svd(const X& a, bool full_matrices = true) { return core::svd(numpy::asarray_of(a), full_matrices, true); }
template <class X>
Array svdvals(const X& a) { return core::svd(numpy::asarray_of(a), false, false)->first(); }
template <class X>
Array svd_values(const X& a, bool, bool compute_uv) {        // svd(a, compute_uv=False)
  if (compute_uv) numpy::fail("PyToCPP: np.linalg.svd: compute_uv must be a plain False, or left out");
  return svdvals(a);
}
template <class X>
Ref<Result> qr(const X& a, const Str& mode = "reduced") { return core::qr(numpy::asarray_of(a), mode); }
template <class X>
Array pinv(const X& x, const Any& rcond = None) {
  const Array a = core::matrix(numpy::asarray_of(x));
  return core::inverse(a, rcond.is_none() ? 1e-15 : float_(rcond));
}
template <class X>
Array matrix_rank(const X& x, const Any& tol = None) {
  const Array a = numpy::asarray_of(x);
  if (a->shape_.n < 2) return numpy::ndarray::number(static_cast<std::int64_t>(numpy::binary(numpy::Op::Ne, a, 0)->any()->template at<bool>()));
  const std::vector<double> s = core::parts_of(core::matrix(a)).s;
  const double least = tol.is_none() ? core::least_of(s, core::epsilon(core::result_kind(a)) * static_cast<double>(std::max(a->shape_[0], a->shape_[1]))) : float_(tol);
  return numpy::ndarray::number(static_cast<std::int64_t>(std::count_if(s.begin(), s.end(), [&](double v) { return v > least; })));
}
template <class X>
Array cond(const X& x) {
  const Array a = core::matrix(numpy::asarray_of(x));
  if (a->count() == 0) throw_new<LinAlgError>(Str("cond is not defined on empty arrays"));
  const std::vector<double> s = core::parts_of(a).s;
  return numpy::ndarray::number(core::result_kind(a), s.back() == 0 ? numpy::inf : s[0] / s.back());
}
template <class X>
Ref<Result> slogdet(const X& x) {
  const Array a = core::square(x);
  const Kind k = core::result_kind(a);
  const Array lu = a->astype(Kind::F64);
  std::vector<std::int64_t> order;
  double* p = reinterpret_cast<double*>(lu->p);
  const std::int64_t n = lu->shape_[0];
  double sign = core::factor(p, n, order), log = sign == 0 ? -numpy::inf : 0;
  for (std::int64_t i = 0; sign != 0 && i < n; ++i) {
    if (p[i * n + i] < 0) sign = -sign;
    log += std::log(std::fabs(p[i * n + i]));
  }
  return Ref<Result>(new Result("SlogdetResult", {{"sign", numpy::ndarray::number(k, sign)}, {"logabsdet", numpy::ndarray::number(k, log)}}));
}
template <class X, class B>
Tuple<Array, Array, Array, Array> lstsq(const X& a, const B& b, const Any& rcond = None) { return core::lstsq(numpy::asarray_of(a), numpy::asarray_of(b), rcond); }
}  // namespace py::numpy_linalg
