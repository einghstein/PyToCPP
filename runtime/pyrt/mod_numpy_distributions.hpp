// numpy.random's distributions beyond uniform and normal.  The methods are numpy's own
// (numpy/random/src/distributions/distributions.c and src/legacy/legacy-distributions.c of NumPy 2.2.4;
// its licence is in numpy_ziggurat.hpp), so that equal seeds give equal numbers.
#pragma once

#include "mod_numpy.hpp"

namespace py::numpy_random {
enum class Law : std::uint8_t {
  Exponential, Gamma, Beta, ChiSquare, F, StandardT, Cauchy, Pareto, Weibull, Power, Laplace, Gumbel, Logistic, LogNormal, Rayleigh,
  Poisson, Binomial, NegativeBinomial, Geometric                 // from here on whole numbers
};
constexpr bool gives_int(Law law) { return law >= Law::Poisson; }

namespace core {
// Where the random bits come from: RandomState or Generator.
struct Stream {
  const bool legacy;
  explicit Stream(bool legacy) : legacy(legacy) {}
  virtual std::uint64_t word() = 0;
  virtual double part() = 0;                                // 0 <= x < 1
  virtual double bell() = 0;                                // standard normal

 protected:
  ~Stream() = default;
};
PYRT_NP void check(Law law, double a, double b, bool listed, bool legacy);
PYRT_NP double draw(Stream& s, Law law, double a, double b);
PYRT_NP std::int64_t draw_int(Stream& s, Law law, double a, double b);
// A number for each pair of arguments, in the shape `size` or the one they have together.
PYRT_NP numpy::Array sample(Stream& s, Law law, const numpy::Array& a, const numpy::Array& b, const numpy::Dims* size);
PYRT_NP numpy::Array triangular(Stream& s, double left, double mode, double right, const numpy::Dims& size);
PYRT_NP numpy::Array multinomial(Stream& s, const Int& n, const numpy::Array& chances, numpy::Dims size);
PYRT_NP numpy::Array dirichlet(Stream& s, const numpy::Array& alpha, numpy::Dims size);

template <class S>
numpy::Dims size_or_none(const S& size) {
  if constexpr (std::same_as<S, NoneType>) return {};
  else return numpy::dims_of(size);
}
template <Law law, class A, class B, class S>
auto by_law(Stream& s, const A& a, const B& b, const S& size) {
  if constexpr (Number<A> && Number<B> && std::same_as<S, NoneType>) {
    const double x = float_(a), y = float_(b);
    check(law, x, y, false, s.legacy);
    if constexpr (gives_int(law)) return Int(draw_int(s, law, x, y));
    else return draw(s, law, x, y);
  } else {
    const numpy::Array x = numpy::asarray_of(a), y = numpy::asarray_of(b);
    if constexpr (std::same_as<S, NoneType>) {
      const numpy::Array out = sample(s, law, x, y, nullptr);
      return out->shape_.n ? Any(out) : out->item_at(out->p);
    } else {
      const numpy::Dims shape = numpy::dims_of(size);
      return sample(s, law, x, y, &shape);
    }
  }
}
}  // namespace core

// The methods that RandomState and Generator have in common.
#define PYRT_NP_LAW1(name, law, a)                                                                       \
  template <class A = double, class S = NoneType>                                                        \
  auto name(const A& x a, const S& size = {}) { return core::by_law<Law::law>(stream(), x, 1.0, size); }
#define PYRT_NP_LAW2(name, law, a, b)                                                                    \
  template <class A = double, class B = double, class S = NoneType>                                      \
  auto name(const A& x a, const B& y b, const S& size = {}) { return core::by_law<Law::law>(stream(), x, y, size); }
#define PYRT_NP_LAWS                                                                                     \
  PYRT_NP_LAW1(exponential, Exponential, = 1.0)                                                          \
  PYRT_NP_LAW2(gamma, Gamma, , = 1.0)                                                                    \
  PYRT_NP_LAW1(standard_gamma, Gamma, )                                                                  \
  PYRT_NP_LAW2(beta, Beta, , )                                                                           \
  PYRT_NP_LAW1(chisquare, ChiSquare, )                                                                   \
  PYRT_NP_LAW2(f, F, , )                                                                                 \
  PYRT_NP_LAW1(standard_t, StandardT, )                                                                  \
  PYRT_NP_LAW1(pareto, Pareto, )                                                                         \
  PYRT_NP_LAW1(weibull, Weibull, )                                                                       \
  PYRT_NP_LAW1(power, Power, )                                                                           \
  PYRT_NP_LAW2(laplace, Laplace, = 0.0, = 1.0)                                                           \
  PYRT_NP_LAW2(gumbel, Gumbel, = 0.0, = 1.0)                                                             \
  PYRT_NP_LAW2(logistic, Logistic, = 0.0, = 1.0)                                                         \
  PYRT_NP_LAW2(lognormal, LogNormal, = 0.0, = 1.0)                                                       \
  PYRT_NP_LAW1(rayleigh, Rayleigh, = 1.0)                                                                \
  PYRT_NP_LAW1(poisson, Poisson, = 1.0)                                                                  \
  PYRT_NP_LAW2(binomial, Binomial, , )                                                                   \
  PYRT_NP_LAW2(negative_binomial, NegativeBinomial, , )                                                  \
  PYRT_NP_LAW1(geometric, Geometric, )                                                                   \
  template <class S = NoneType>                                                                          \
  auto standard_exponential(const S& size = {}) { return core::by_law<Law::Exponential>(stream(), 1.0, 1.0, size); } \
  template <class S = NoneType>                                                                          \
  auto standard_cauchy(const S& size = {}) { return core::by_law<Law::Cauchy>(stream(), 1.0, 1.0, size); } \
  double triangular(double left, double mode, double right, NoneType = None) {                           \
    return core::triangular(stream(), left, mode, right, {})->template at<double>();                     \
  }                                                                                                      \
  template <class S>                                                                                     \
  Array triangular(double left, double mode, double right, const S& size) {                              \
    return core::triangular(stream(), left, mode, right, numpy::dims_of(size));                          \
  }                                                                                                      \
  template <class P, class S = NoneType>                                                                 \
  Array multinomial(const Int& n, const P& chances, const S& size = {}) {                                \
    return core::multinomial(stream(), n, numpy::asarray_of(chances), core::size_or_none(size));         \
  }                                                                                                      \
  template <class P, class S = NoneType>                                                                 \
  Array dirichlet(const P& alpha, const S& size = {}) {                                                  \
    return core::dirichlet(stream(), numpy::asarray_of(alpha), core::size_or_none(size));                \
  }
}  // namespace py::numpy_random
