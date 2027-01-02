// numpy.random: the bodies of the functions declared in mod_numpy_distributions.hpp.
// See PYRT_NUMPY_OBJECT in mod_numpy_core.hpp.  The methods are NumPy's (licence: numpy_ziggurat.hpp).
#pragma once

#include "numpy_ziggurat.hpp"

namespace py::numpy_random::core {
namespace laws {
using numpy::fail;
inline double exponential(Stream& s) {
  if (s.legacy) return -std::log(1.0 - s.part());
  for (;;) {
    std::uint64_t r = s.word() >> 3;
    const int i = static_cast<int>(r & 0xff);
    r >>= 8;
    const double x = static_cast<double>(r) * std::bit_cast<double>(tables::we[i]);
    if (r < tables::ke[i]) return x;
    if (i == 0) return 7.69711747013104972 - std::log1p(-s.part());
    const double low = std::bit_cast<double>(tables::fe[i]), high = std::bit_cast<double>(tables::fe[i - 1]);
    if ((high - low) * s.part() + low < std::exp(-x)) return x;
  }
}
inline double gamma(Stream& s, double shape) {
  if (shape == 1.0) return exponential(s);
  if (shape == 0.0) return 0.0;
  if (shape < 1.0) {
    for (;;) {
      const double u = s.part(), v = exponential(s);
      if (u <= 1.0 - shape) {
        const double x = std::pow(u, 1. / shape);
        if (x <= v) return x;
      } else {
        const double y = -std::log((1 - u) / shape), x = std::pow(1.0 - shape + shape * y, 1. / shape);
        if (x <= v + y) return x;
      }
    }
  }
  const double b = shape - 1. / 3., c = 1. / std::sqrt(9 * b);
  for (;;) {
    double x, v;
    do {
      x = s.bell();
      v = 1.0 + c * x;
    } while (v <= 0.0);
    v = v * v * v;
    const double u = s.part();
    if (u < 1.0 - 0.0331 * (x * x) * (x * x)) return b * v;
    if (std::log(u) < 0.5 * x * x + b * (1. - v + std::log(v))) return b * v;
  }
}
inline double beta(Stream& s, double a, double b) {
  if (!(a <= 1.0 && b <= 1.0)) {
    const double x = gamma(s, a), y = gamma(s, b);
    return x / (x + y);
  }
  if (!s.legacy && a < 3e-103 && b < 3e-103) return (a + b) * s.part() < a ? 1.0 : 0.0;
  for (;;) {
    const double u = s.part(), v = s.part(), x = std::pow(u, 1.0 / a), y = std::pow(v, 1.0 / b), both = x + y;
    if (both <= 1.0 && (s.legacy || u + v > 0.0)) {
      if (s.legacy ? both > 0 : x > 0 && y > 0) return x / both;
      double p = std::log(u) / a, q = std::log(v) / b;
      if (!s.legacy) {
        const double apart = p - q;
        return apart > 0 ? std::exp(-std::log1p(std::exp(-apart))) : std::exp(apart - std::log1p(std::exp(apart)));
      }
      const double most = p > q ? p : q;
      p -= most, q -= most;
      return std::exp(p - std::log(std::exp(p) + std::exp(q)));
    }
  }
}
inline double chisquare(Stream& s, double df) { return 2.0 * gamma(s, df / 2.0); }
inline double log_gamma(double x) {
  static constexpr double a[10] = {8.333333333333333e-02, -2.777777777777778e-03, 7.936507936507937e-04, -5.952380952380952e-04, 8.417508417508418e-04,
                                   -1.917526917526918e-03, 6.410256410256410e-03, -2.955065359477124e-02, 1.796443723688307e-01, -1.39243221690590e+00};
  if (x == 1.0 || x == 2.0) return 0.0;
  const std::int64_t n = x < 7.0 ? static_cast<std::int64_t>(7 - x) : 0;
  double y = x + static_cast<double>(n);
  const double square = (1.0 / y) * (1.0 / y);
  double sum = a[9];
  for (int k = 8; k >= 0; --k) sum = sum * square + a[k];
  double out = sum / y + 0.5 * 1.8378770664093453e+00 + (y - 0.5) * std::log(y) - y;
  for (std::int64_t k = 1; k <= n; ++k) out -= std::log(y - 1.0), y -= 1.0;
  return out;
}
inline std::int64_t poisson(Stream& s, double lam) {
  if (lam == 0) return 0;
  if (lam < 10) {
    const double least = std::exp(-lam);
    std::int64_t x = 0;
    for (double product = 1.0;; ++x)
      if (!((product *= s.part()) > least)) return x;
  }
  const double root = std::sqrt(lam), loglam = std::log(lam), b = 0.931 + 2.53 * root, a = -0.059 + 0.02483 * b;
  const double inverse = 1.1239 + 1.1328 / (b - 3.4), vr = 0.9277 - 3.6224 / (b - 2);
  for (;;) {
    const double u = s.part() - 0.5, v = s.part(), us = 0.5 - std::fabs(u);
    const std::int64_t k = static_cast<std::int64_t>(std::floor((2 * a / us + b) * u + lam + 0.43));
    if (us >= 0.07 && v <= vr) return k;
    if (k < 0 || (us < 0.013 && v > us)) continue;
    if (std::log(v) + std::log(inverse) - std::log(a / (us * us) + b) <= -lam + static_cast<double>(k) * loglam - log_gamma(static_cast<double>(k + 1))) return k;
  }
}
inline std::int64_t binomial_small(Stream& s, std::int64_t n, double p) {
  const double q = 1.0 - p, nd = static_cast<double>(n), first = std::exp(nd * std::log1p(-p)), np = nd * p;
  const std::int64_t bound = static_cast<std::int64_t>(std::min(nd, np + 10.0 * std::sqrt(np * q + 1)));
  std::int64_t x = 0;
  double px = first, u = s.part();
  while (u > px) {
    if (++x > bound) {
      x = 0, px = first, u = s.part();
    } else {
      u -= px;
      px = (static_cast<double>(n - x + 1) * p * px) / (static_cast<double>(x) * q);
    }
  }
  return x;
}
inline std::int64_t binomial_large(Stream& s, std::int64_t n, double p) {       // Kachitvichyanukul and Schmeiser's BTPE
  const double nd = static_cast<double>(n), r = std::min(p, 1.0 - p), q = 1.0 - r, fm = nd * r + r;
  const std::int64_t m = static_cast<std::int64_t>(std::floor(fm));
  const double md = static_cast<double>(m), p1 = std::floor(2.195 * std::sqrt(nd * r * q) - 4.6 * q) + 0.5, xm = md + 0.5, xl = xm - p1, xr = xm + p1;
  const double c = 0.134 + 20.5 / (15.3 + md);
  double a = (fm - xl) / (fm - xl * r);
  const double left = a * (1.0 + a / 2.0);
  a = (xr - fm) / (xr * q);
  const double right = a * (1.0 + a / 2.0), p2 = p1 * (1.0 + 2.0 * c), p3 = p2 + c / left, p4 = p3 + c / right, nrq = nd * r * q;
  std::int64_t y;
  for (;;) {
    const double u = s.part() * p4;
    double v = s.part();
    if (u <= p1) {
      y = static_cast<std::int64_t>(std::floor(xm - p1 * v + u));
      break;
    }
    if (u <= p2) {
      const double x = xl + (u - p1) / c;
      v = v * c + 1.0 - std::fabs(md - x + 0.5) / p1;
      if (v > 1.0) continue;
      y = static_cast<std::int64_t>(std::floor(x));
    } else if (u <= p3) {
      y = static_cast<std::int64_t>(std::floor(xl + std::log(v) / left));
      if (y < 0 || v == 0.0) continue;
      v = v * (u - p2) * left;
    } else {
      y = static_cast<std::int64_t>(std::floor(xr - std::log(v) / right));
      if (y > n || v == 0.0) continue;
      v = v * (u - p3) * right;
    }
    const std::int64_t k = std::abs(y - m);
    const double kd = static_cast<double>(k);
    if (!(k > 20 && kd < nrq / 2.0 - 1)) {
      const double ratio = r / q, step = ratio * static_cast<double>(n + 1);
      double f = 1.0;
      for (std::int64_t i = m + 1; i <= y; ++i) f *= step / static_cast<double>(i) - ratio;
      for (std::int64_t i = y + 1; i <= m; ++i) f /= step / static_cast<double>(i) - ratio;
      if (v > f) continue;
      break;
    }
    const double rho = (kd / nrq) * ((kd * (kd / 3.0 + 0.625) + 0.16666666666666666) / nrq + 0.5), t = static_cast<double>(-k * k) / (2 * nrq), la = std::log(v);
    if (la < t - rho) break;
    if (la > t + rho) continue;
    const double x1 = static_cast<double>(y + 1), f1 = static_cast<double>(m + 1), z = static_cast<double>(n + 1 - m), w = static_cast<double>(n - y + 1);
    const auto tail = [](double x) { const double x2 = x * x; return (13680. - (462. - (132. - (99. - 140. / x2) / x2) / x2) / x2) / x / 166320.; };
    if (la > xm * std::log(f1 / x1) + (static_cast<double>(n - m) + 0.5) * std::log(z / w) + static_cast<double>(y - m) * std::log(w * r / (x1 * q)) + tail(f1) +
                 tail(z) + tail(x1) + tail(w))
      continue;
    break;
  }
  return p > 0.5 ? n - y : y;
}
inline std::int64_t binomial(Stream& s, double p, std::int64_t n) {
  if (!s.legacy && (n == 0 || p == 0.0)) return 0;
  const double nd = static_cast<double>(n);
  if (p <= 0.5) return p * nd <= 30.0 ? binomial_small(s, n, p) : binomial_large(s, n, p);
  const double q = 1.0 - p;
  return n - (q * nd <= 30.0 ? binomial_small(s, n, q) : binomial_large(s, n, q));
}
inline std::int64_t geometric(Stream& s, double p) {
  if (p >= 0.333333333333333333333333) {
    std::int64_t x = 1;
    double sum = p, product = p;
    const double q = 1.0 - p, u = s.part();
    while (u > sum) product *= q, sum += product, ++x;
    return x;
  }
  const double z = s.legacy ? std::ceil(std::log1p(-s.part()) / std::log1p(-p)) : std::ceil(-exponential(s) / std::log1p(-p));
  return z >= 9.223372036854776e+18 ? std::numeric_limits<std::int64_t>::max() : static_cast<std::int64_t>(z);
}
inline bool negative(double x) { return x < 0 || (x == 0 && std::signbit(x)); }
inline constexpr double kMostPoisson = 9223372036854775807.0 - 3037000499.9760499 * 10;      // numpy's POISSON_LAM_MAX
}  // namespace laws

PYRT_NP void check(Law law, double a, double b, bool listed, bool legacy) {
  using laws::negative, numpy::fail;
  switch (law) {
    case Law::Exponential:
    case Law::Rayleigh:
      if (negative(a)) fail("scale < 0");
      return;
    case Law::Gamma:
      if (negative(a)) fail("shape < 0");
      if (negative(b)) fail("scale < 0");
      return;
    case Law::Beta:
      if (!(a > 0)) fail("a <= 0");
      if (!(b > 0)) fail("b <= 0");
      return;
    case Law::ChiSquare:
    case Law::StandardT:
      if (!(a > 0)) fail("df <= 0");
      return;
    case Law::F:
      if (!(a > 0)) fail("dfnum <= 0");
      if (!(b > 0)) fail("dfden <= 0");
      return;
    case Law::Pareto:
    case Law::Power:
      if (!(a > 0)) fail("a <= 0");
      return;
    case Law::Weibull:
      if (negative(a)) fail("a < 0");
      return;
    case Law::Laplace:
    case Law::Gumbel:
    case Law::Logistic:
      if (negative(b)) fail("scale < 0");
      return;
    case Law::LogNormal:
      if (negative(b)) fail("sigma < 0");
      return;
    case Law::Cauchy: return;
    case Law::Poisson:
      if (!(a >= 0) || std::signbit(a)) fail(listed ? "lam < 0 or lam contains NaNs" : "lam < 0 or lam is NaN");
      if (a > laws::kMostPoisson) fail("lam value too large");
      return;
    case Law::Binomial:
      if (a < 0) fail("n < 0");
      if (!(b >= 0 && b <= 1)) fail(listed ? "p < 0, p > 1 or p contains NaNs" : "p < 0, p > 1 or p is NaN");
      return;
    case Law::NegativeBinomial:
      if (!(a > 0)) fail("n <= 0");
      if (legacy) {                                          // 0 is let through, and gives the smallest integer
        if (!(b >= 0 && b <= 1)) fail(listed ? "p < 0, p > 1 or p contains NaNs" : "p < 0, p > 1 or p is NaN");
        return;
      }
      if (!(b > 0 && b <= 1)) fail("p <= 0, p > 1 or p contains NaNs");
      if ((1 - b) / b * (a + 10 * std::sqrt(a)) > laws::kMostPoisson) fail("n too large or p too small, see Generator.negative_binomial Notes");
      return;
    case Law::Geometric:
      if (!(a > 0 && a <= 1)) fail("p <= 0, p > 1 or p contains NaNs");
      return;
  }
}
PYRT_NP double draw(Stream& s, Law law, double a, double b) {
  using namespace laws;
  switch (law) {
    case Law::Exponential: return a * laws::exponential(s);
    case Law::Gamma: return b * laws::gamma(s, a);
    case Law::Beta: return laws::beta(s, a, b);
    case Law::ChiSquare: return laws::chisquare(s, a);
    case Law::F: {
      const double top = laws::chisquare(s, a) * b;
      return top / (laws::chisquare(s, b) * a);
    }
    case Law::StandardT: {
      const double top = s.bell(), below = laws::gamma(s, a / 2);
      return std::sqrt(a / 2) * top / std::sqrt(below);
    }
    case Law::Cauchy: {
      const double top = s.bell();
      return top / s.bell();
    }
    case Law::Pareto: return s.legacy ? std::exp(laws::exponential(s) / a) - 1 : std::expm1(laws::exponential(s) / a);
    case Law::Weibull: return a == 0.0 ? 0.0 : std::pow(laws::exponential(s), 1. / a);
    case Law::Power: return s.legacy ? std::pow(1 - std::exp(-laws::exponential(s)), 1. / a) : std::pow(-std::expm1(-laws::exponential(s)), 1. / a);
    case Law::Laplace:
      for (;;) {
        const double u = s.part();
        if (u >= 0.5) return a - b * std::log(2.0 - u - u);
        if (u > 0.0) return a + b * std::log(u + u);
      }
    case Law::Gumbel:
      for (;;)
        if (const double u = 1.0 - s.part(); u < 1.0) return a - b * std::log(-std::log(u));
    case Law::Logistic:
      for (;;)
        if (const double u = s.part(); u > 0.0) return a + b * std::log(u / (1.0 - u));
    case Law::LogNormal: return std::exp(a + b * s.bell());
    case Law::Rayleigh: return s.legacy ? a * std::sqrt(-2.0 * std::log1p(-s.part())) : a * std::sqrt(2.0 * laws::exponential(s));
    default: return static_cast<double>(draw_int(s, law, a, b));
  }
}
PYRT_NP std::int64_t draw_int(Stream& s, Law law, double a, double b) {
  switch (law) {
    case Law::Poisson: return laws::poisson(s, a);
    case Law::Binomial: return laws::binomial(s, b, static_cast<std::int64_t>(a));
    case Law::NegativeBinomial: return laws::poisson(s, (1 - b) / b * laws::gamma(s, a));
    default: return laws::geometric(s, a);
  }
}
PYRT_NP numpy::Array sample(Stream& s, Law law, const numpy::Array& first, const numpy::Array& second, const numpy::Dims* size) {
  using namespace numpy;
  if (law == Law::Binomial && first->shape_.n && is_float(first->kind))
    fail<TypeError>("Cannot cast array data from dtype('" + std::string(name_of(first->kind)) + "') to dtype('int64') according to the rule 'safe'");
  Array a = first->astype(Kind::F64), b = second->astype(Kind::F64);
  const bool listed = a->shape_.n || b->shape_.n;
  // numpy names the arguments by number: the size comes first
  if (size && listed) numpy::core::together({*size, a->shape_, b->shape_});                   // numpy's messages count the size as the first argument
  else if (listed) numpy::core::together({a->shape_, b->shape_});
  const Dims together = broadcast(a->shape_, b->shape_);
  for (std::int64_t i = 0, n = std::max<std::int64_t>(a->count(), 1); i < n; ++i)    // everything is looked at before the first number is drawn
    for (std::int64_t j = 0, m = std::max<std::int64_t>(b->count(), 1); j < m; ++j) {
      if (i && j) break;
      if (a->count() && b->count()) check(law, reinterpret_cast<const double*>(a->p)[i], reinterpret_cast<const double*>(b->p)[j], listed, s.legacy);
    }
  const Dims shape = size ? *size : together;
  if (size && !(broadcast(together, shape) == shape)) fail("Output size " + shape.text() + " is not compatible with broadcast dimensions of inputs " + together.text() + ".");
  a = broadcast_to(a, shape), b = broadcast_to(b, shape);
  const bool whole = gives_int(law);
  Array out = ndarray::make(whole ? Kind::I64 : Kind::F64, shape);
  char* to = out->p;
  const std::int64_t n = out->count();
  std::int64_t index[kMaxDims] = {};
  const char *p = a->p, *q = b->p;
  for (std::int64_t i = 0; i < n; ++i, to += 8) {
    const double x = *reinterpret_cast<const double*>(p), y = *reinterpret_cast<const double*>(q);
    if (whole) *reinterpret_cast<std::int64_t*>(to) = draw_int(s, law, x, y);
    else *reinterpret_cast<double*>(to) = draw(s, law, x, y);
    if (!listed) continue;
    for (int d = shape.n - 1; d >= 0; --d) {
      p += a->strides[d], q += b->strides[d];
      if (++index[d] < shape[d]) break;
      p -= a->strides[d] * shape[d], q -= b->strides[d] * shape[d], index[d] = 0;
    }
  }
  return out;
}
PYRT_NP numpy::Array triangular(Stream& s, double left, double mode, double right, const numpy::Dims& size) {
  using numpy::fail;
  if (left > mode) fail("left > mode");
  if (mode > right) fail("mode > right");
  if (left == right) fail("left == right");
  const double base = right - left, low = mode - left, ratio = low / base, lows = low * base, highs = (right - mode) * base;
  numpy::Array out = numpy::ndarray::make(numpy::Kind::F64, size);
  for (std::int64_t i = 0, n = out->count(); i < n; ++i) {
    const double u = s.part();
    reinterpret_cast<double*>(out->p)[i] = u <= ratio ? left + std::sqrt(u * lows) : right - std::sqrt((1.0 - u) * highs);
  }
  return out;
}
PYRT_NP numpy::Array multinomial(Stream& s, const Int& count, const numpy::Array& chances, numpy::Dims size) {
  using namespace numpy;
  if (chances->shape_.n != 1) fail("PyToCPP: multinomial() supports one list of probabilities");
  const Array p = chances->astype(Kind::F64);
  const double* c = reinterpret_cast<const double*>(p->p);
  const std::int64_t d = p->count(), n = count.to_i64();
  if (d == 0) fail("pvals must have at least 1 dimension and the last dimension of pvals must be greater than 0.");
  if (n < 0) fail("n < 0");
  for (std::int64_t i = 0; i < d; ++i)
    if (!(c[i] >= 0 && c[i] <= 1)) fail("pvals < 0, pvals > 1 or pvals contains NaNs");
  double sum = d > 1 ? c[0] : 0, lost = 0;                  // Kahan's sum
  for (std::int64_t i = 1; i < d - 1; ++i) {
    const double y = c[i] - lost, t = sum + y;
    lost = (t - sum) - y;
    sum = t;
  }
  if (sum > 1.0 + 1e-12)
    fail(is_float(chances->kind) && chances->kind != Kind::F64
             ? "sum(pvals[:-1].astype(np.float64)) > 1.0. The pvals array is cast to 64-bit floating point prior to checking the sum. Precision changes when casting may cause problems even if the sum of the original pvals is valid."
             : "sum(pvals[:-1]) > 1.0");
  size.push(d);
  Array out = ndarray::zeros(Kind::I64, size);
  for (std::int64_t i = 0, all = out->count() / d; i < all; ++i) {
    std::int64_t* row = reinterpret_cast<std::int64_t*>(out->p) + i * d;
    double rest = 1.0;
    std::int64_t left = n;
    for (std::int64_t j = 0; j < d - 1; ++j) {
      row[j] = laws::binomial(s, c[j] / rest, left);
      left -= row[j];
      if (left <= 0) break;
      rest -= c[j];
    }
    if (left > 0) row[d - 1] = left;
  }
  return out;
}
PYRT_NP numpy::Array dirichlet(Stream& s, const numpy::Array& given, numpy::Dims size) {
  using namespace numpy;
  if (given->shape_.n != 1) fail(given->shape_.n ? "object too deep for desired array" : "PyToCPP: dirichlet() needs a list of numbers");
  const Array alpha = given->astype(Kind::F64);
  const double* a = reinterpret_cast<const double*>(alpha->p);
  const std::int64_t k = alpha->count();
  double most = 0;
  for (std::int64_t i = 0; i < k; ++i) {
    if (s.legacy ? !(a[i] > 0) : laws::negative(a[i]) || a[i] != a[i]) fail(s.legacy ? "alpha <= 0" : "alpha < 0");
    most = std::max(most, a[i]);
  }
  size.push(k);
  Array out = ndarray::zeros(Kind::F64, size);
  const std::int64_t all = k ? out->count() / k : 0;
  double* row = reinterpret_cast<double*>(out->p);
  if (!s.legacy && k && most < 0.1) {                       // small numbers: break pieces off a stick
    if (most == 0) return out;
    std::vector<double> after(static_cast<std::size_t>(k));
    double sum = 0;
    for (std::int64_t j = k - 1; j >= 0; --j) after[static_cast<std::size_t>(j)] = sum += a[j];
    for (std::int64_t i = 0; i < all; ++i, row += k) {
      double left = 1.0;
      for (std::int64_t j = 0; j < k - 1; ++j) {
        const double v = after[static_cast<std::size_t>(j + 1)] == 0 ? 1.0 : laws::beta(s, a[j], after[static_cast<std::size_t>(j + 1)]);
        row[j] = left * v;
        left *= 1.0 - v;
        if (after[static_cast<std::size_t>(j + 1)] == 0) break;
      }
      row[k - 1] = left;
    }
    return out;
  }
  for (std::int64_t i = 0; i < all; ++i, row += k) {
    double sum = 0;
    for (std::int64_t j = 0; j < k; ++j) sum += row[j] = laws::gamma(s, a[j]);
    const double by = 1 / sum;
    for (std::int64_t j = 0; j < k; ++j) row[j] *= by;
  }
  return out;
}
}  // namespace py::numpy_random::core
