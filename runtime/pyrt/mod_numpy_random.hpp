// Python's numpy.random: a part of it, with numpy's own generators and methods, so that equal seeds
// give equal numbers.
//
//   seed(), rand(), randint()...   the functions of one hidden RandomState (MT19937)
//   RandomState                    the same as an object
//   default_rng(), Generator       PCG64
#pragma once

#include <mutex>
#include <unordered_set>

#include "mod_numpy.hpp"
#include "mod_random.hpp"
#include "mod_numpy_distributions.hpp"
#if !defined(PYRT_NUMPY_OBJECT)
#include "mod_numpy_distributions_impl.hpp"
#endif
#include "numpy_ziggurat.hpp"

namespace py::numpy_random {
using numpy::Array;
using numpy::Dims;
using numpy::fail;
using numpy::Kind;
using numpy::ndarray;

namespace core {
// Random bits with what numpy builds from them.  Bits has next32(), next64() and next_double().
template <class Bits>
struct Source {
  Bits bits;
  static constexpr bool masked = Bits::legacy;              // how a number is brought below a limit

  // 0 <= the result <= top
  std::uint64_t below(std::uint64_t top) {
    if (top == 0) return 0;
    if (top <= 0xffffffffu) {
      if (top == 0xffffffffu) return bits.next32();
      return masked ? by_mask(top, [&] { return bits.next32(); }) : lemire32(static_cast<std::uint32_t>(top));
    }
    if (top == ~std::uint64_t(0)) return bits.next64();
    return masked ? by_mask(top, [&] { return bits.next64(); }) : lemire64(top);
  }
  template <class F>
  static std::uint64_t by_mask(std::uint64_t top, F next) {
    const std::uint64_t mask = std::bit_ceil(top + 1) - 1;
    std::uint64_t v;
    do v = next() & mask;
    while (v > top);
    return v;
  }
  std::uint32_t lemire32(std::uint32_t top) {
    const std::uint32_t n = top + 1;
    std::uint64_t m = std::uint64_t(bits.next32()) * n;
    if (static_cast<std::uint32_t>(m) < n) {
      const std::uint32_t least = (0xffffffffu - top) % n;
      while (static_cast<std::uint32_t>(m) < least) m = std::uint64_t(bits.next32()) * n;
    }
    return static_cast<std::uint32_t>(m >> 32);
  }
  std::uint64_t lemire64(std::uint64_t top) {
    __extension__ using Wide = unsigned __int128;
    const std::uint64_t n = top + 1;
    Wide m = Wide(bits.next64()) * n;
    if (static_cast<std::uint64_t>(m) < n) {
      const std::uint64_t least = (~std::uint64_t(0) - top) % n;
      while (static_cast<std::uint64_t>(m) < least) m = Wide(bits.next64()) * n;
    }
    return static_cast<std::uint64_t>(m >> 64);
  }
  // Small integers share the 32 bits of one draw.
  template <class T>
  struct Small {
    std::uint32_t store = 0;
    int left = 0;
    T next(Bits& bits) {
      if (left == 0) store = bits.next32(), left = 4 / static_cast<int>(sizeof(T));
      else store >>= 8 * sizeof(T);
      --left;
      return static_cast<T>(store);
    }
    T below(Bits& bits, T top) {
      if (top == 0) return 0;
      if (top == static_cast<T>(~T(0))) return next(bits);
      if constexpr (masked) return static_cast<T>(by_mask(top, [&] { return next(bits); }));
      else {
        const T n = static_cast<T>(top + 1);
        std::uint32_t m = std::uint32_t(next(bits)) * n;
        if (static_cast<T>(m) < n) {
          const T least = static_cast<T>(static_cast<T>(~T(0) - top) % n);
          while (static_cast<T>(m) < least) m = std::uint32_t(next(bits)) * n;
        }
        return static_cast<T>(m >> (8 * sizeof(T)));
      }
    }
  };

  Array integers(const Int& low, const Any& high, const Dims& shape, bool scalar, const Any& type, bool endpoint) {
    const Kind k = type.is_none() ? Kind::I64 : numpy::core::to_kind(type);
    if (numpy::is_float(k)) throw_type_error("Unsupported dtype dtype('" + std::string(numpy::name_of(k)) + "') for randint");
    const Int first = high.is_none() ? Int(0) : low, last = (high.is_none() ? low : int_(high)) - (endpoint ? 0 : 1);
    Array out = ndarray::make(k, shape);
    out->scalar = scalar;
    if (out->count() == 0) return out;
    numpy::visit(k, [&](auto t) {
      using T = decltype(t);
      if constexpr (!std::is_floating_point_v<T>) {
        if (first < Int(std::numeric_limits<T>::min())) fail(std::string("low is out of bounds for ") + numpy::name_of(k));
        if (last > Int(std::numeric_limits<T>::max())) fail(std::string("high is out of bounds for ") + numpy::name_of(k));
        if (first > last) fail(endpoint ? "low > high" : "low >= high");
        const T from = static_cast<T>(first.to_i64());
        const std::uint64_t top = static_cast<std::uint64_t>(last.to_i64()) - static_cast<std::uint64_t>(first.to_i64());
        T* p = reinterpret_cast<T*>(out->p);
        const std::int64_t n = out->count();
        if constexpr (std::is_same_v<T, bool>) {
          std::uint32_t store = 0;
          for (std::int64_t i = 0, left = 0; i < n; ++i) {
            if (top == 0) { p[i] = from; continue; }
            if (left == 0) store = bits.next32(), left = 32;
            else store >>= 1;
            --left;
            p[i] = store & 1;
          }
        } else if constexpr (sizeof(T) < 4) {
          using U = std::make_unsigned_t<T>;
          Small<U> small;
          for (std::int64_t i = 0; i < n; ++i) p[i] = static_cast<T>(static_cast<U>(from) + small.below(bits, static_cast<U>(top)));
        } else {
          for (std::int64_t i = 0; i < n; ++i) p[i] = static_cast<T>(static_cast<std::uint64_t>(from) + below(top));
        }
      }
    });
    return out;
  }
  // The same where `low` or `high` is an array.
  static bool listed(const Any& x) {
    auto* a = detail::object_cast<ndarray>(x.object());
    return a ? a->shape_.n > 0 : x.object() && !x.is_int() && !x.is_str();
  }
  Array integers_over(const Array& first, const Any& high, const Dims* size, const Any& type, bool endpoint) {
    const Kind k = type.is_none() ? Kind::I64 : numpy::core::to_kind(type);
    if (numpy::is_float(k)) throw_type_error("Unsupported dtype dtype('" + std::string(numpy::name_of(k)) + "') for randint");
    if (k == Kind::Bool || k == Kind::U64) fail("PyToCPP: random integers of this type need whole numbers as limits, not arrays");
    Array low = first->astype(Kind::I64), top = high.is_none() ? low : numpy::asarray_of(high)->astype(Kind::I64);
    if (high.is_none()) low = ndarray::number(std::int64_t(0));
    if (size) numpy::core::together({low->shape_, top->shape_, *size});
    const Dims together = numpy::broadcast(low->shape_, top->shape_), shape = size ? *size : together;
    if (size && !(numpy::broadcast(together, shape) == shape)) fail("Output size " + shape.text() + " is not compatible with broadcast dimensions of inputs " + together.text() + ".");
    low = numpy::broadcast_to(low, shape)->copy(), top = numpy::broadcast_to(top, shape)->copy();
    const std::int64_t *a = reinterpret_cast<const std::int64_t*>(low->p), *b = reinterpret_cast<const std::int64_t*>(top->p), n = low->count();
    Array out = ndarray::make(k, shape);
    numpy::visit(k, [&](auto t) {
      using T = decltype(t);
      if constexpr (std::is_integral_v<T> && !std::is_same_v<T, bool> && !std::is_same_v<T, std::uint64_t>) {
        const std::int64_t less = endpoint ? 0 : 1;
        for (std::int64_t i = 0; i < n; ++i)
          if (a[i] < std::int64_t(std::numeric_limits<T>::min())) fail(std::string("low is out of bounds for ") + numpy::name_of(k));
        for (std::int64_t i = 0; i < n; ++i)
          if (b[i] > std::numeric_limits<std::int64_t>::min() && b[i] - less > std::int64_t(std::numeric_limits<T>::max())) fail(std::string("high is out of bounds for ") + numpy::name_of(k));
        for (std::int64_t i = 0; i < n; ++i)
          if (endpoint ? a[i] > b[i] : a[i] >= b[i]) fail(endpoint ? "low > high" : "low >= high");
        T* p = reinterpret_cast<T*>(out->p);
        using U = std::conditional_t<(sizeof(T) < 4), std::make_unsigned_t<T>, std::uint8_t>;
        Small<U> small;
        for (std::int64_t i = 0; i < n; ++i) {
          const std::uint64_t range = static_cast<std::uint64_t>(b[i]) - static_cast<std::uint64_t>(a[i]) - static_cast<std::uint64_t>(less);
          if constexpr (sizeof(T) < 4) p[i] = static_cast<T>(static_cast<U>(a[i]) + small.below(bits, static_cast<U>(range)));
          else p[i] = static_cast<T>(static_cast<std::uint64_t>(a[i]) + below(range));
        }
      }
    });
    return out;
  }
  // f(low, high) for numbers or arrays of them; without a size, in the shape the two give together.
  template <class A, class B, class S, class F>
  static auto spread(const A& a, const B& b, const S& size, F f) {
    if constexpr (Number<A> && Number<B>) {
      const double x = float_(a), y = float_(b);
      if constexpr (std::same_as<S, NoneType>) return f(x, y);
      else return floats(numpy::dims_of(size), [&] { return f(x, y); });
    } else {
      Array x = numpy::asarray_of(a)->astype(Kind::F64), y = numpy::asarray_of(b)->astype(Kind::F64);
      const auto each = [&](const Dims& shape) {
        x = numpy::broadcast_to(x, shape);
        y = numpy::broadcast_to(y, shape);
        Array out = ndarray::make(Kind::F64, shape);
        numpy::loop<3>(shape, {&out->strides, &x->strides, &y->strides}, {out->p, x->p, y->p}, [&](std::array<char*, 3> at, std::array<std::int64_t, 3> by, std::int64_t n) {
          for (std::int64_t i = 0; i < n; ++i)
            *reinterpret_cast<double*>(at[0] + i * by[0]) = f(*reinterpret_cast<const double*>(at[1] + i * by[1]), *reinterpret_cast<const double*>(at[2] + i * by[2]));
        });
        return out;
      };
      if constexpr (std::same_as<S, NoneType>) {
        const Dims shape = numpy::broadcast(x->shape_, y->shape_);
        return shape.n ? Any(each(shape)) : Any(f(x->at<double>(), y->at<double>()));
      } else return each(numpy::dims_of(size));
    }
  }
  template <class F>
  static Array floats(const Dims& shape, F next) {
    Array out = ndarray::make(Kind::F64, shape);
    double* p = reinterpret_cast<double*>(out->p);
    for (std::int64_t i = 0, n = out->count(); i < n; ++i) p[i] = next();
    return out;
  }

  // Exchanges elements of `n`, from the last one down to `first`.  Only choice() has the newer way
  // to bring a number below a limit here.
  template <class F>
  void mix(std::int64_t n, std::int64_t first, F exchange, bool by_choice = false) {
    for (std::int64_t i = n - 1; i >= first; --i) {
      const std::uint64_t top = static_cast<std::uint64_t>(i);
      const std::int64_t j = static_cast<std::int64_t>(
          by_choice ? below(top) : top <= 0xffffffffu ? by_mask(top, [&] { return bits.next32(); }) : by_mask(top, [&] { return bits.next64(); }));
      if (i != j) exchange(i, j);
    }
  }
  void shuffle(const Array& a) {
    if (a->scalar || a->shape_.n == 0) throw_type_error("PyToCPP: shuffle() needs an array or a list");
    if (!a->writeable) fail("array is read-only");
    if (a->shape_.n == 1) {
      const std::int64_t step = a->strides[0], size = numpy::size_of(a->kind);
      mix(a->shape_[0], 1, [&](std::int64_t i, std::int64_t j) { std::swap_ranges(a->p + i * step, a->p + i * step + size, a->p + j * step); });
      return;
    }
    mix(a->shape_[0], 1, [&](std::int64_t i, std::int64_t j) {
      const Array x = index(a, Int(i)), y = index(a, Int(j)), kept = x->copy();
      a->set(Int(i), y);
      a->set(Int(j), kept);
    });
  }
  template <class T>
  void shuffle(const List<T>& list) {
    mix(len(list).to_i64(), 1, [&](std::int64_t i, std::int64_t j) {
      std::swap(list.data()[i], list.data()[j]);
    });
  }
  Array numbers(std::int64_t n) {                           // 0 ... n-1 in random order
    Array out = numpy::arange(Int(n));
    shuffle(out);
    return out;
  }
  template <class X>
  Array permutation(const X& x) {
    if constexpr (std::is_integral_v<X> || std::is_same_v<X, Int>) return numbers(Int(x).to_i64());
    else {
      const Array a = numpy::asarray_of(x);
      if (a->shape_.n == 0) return numbers(a->py_int().to_i64());
      if (a->shape_.n == 1) {
        Array out = a->copy();
        shuffle(out);
        return out;
      }
      return a->take(Any(numbers(a->shape_[0])), Any(0));
    }
  }

  // The places that choice() takes out of `n`.
  Array places(std::int64_t n, const Dims& shape, bool replace, const Any& chances, bool shuffled, bool empty_list) {
    const std::int64_t size = shape.product();
    if (n == 0 && size != 0) {
      if (empty_list) fail(masked ? "'a' cannot be empty unless no samples are taken" : "a cannot be empty unless no samples are taken");
      fail(masked ? "a must be greater than 0 unless no samples are taken" : "a must be a positive integer unless no samples are taken");
    }
    if (n < 0) fail(masked ? "a must be greater than 0 unless no samples are taken" : "a must be a positive integer unless no samples are taken");
    if (!chances.is_none()) return by_chance(n, shape, size, replace, chances, shuffled);
    if (replace) {
      if (size == 0) return ndarray::make(Kind::I64, shape);
      return integers(0, Any(Int(n)), shape, false, None, false);
    }
    if (size > n) too_many();
    Array out;
    if (masked) {
      const Array all = numbers(n);
      out = ndarray::make(Kind::I64, shape);
      std::memcpy(out->p, all->p, static_cast<std::size_t>(size) * 8);
      return out;
    }
    if (n > 10000 && size > n / (shuffled ? 50 : 20)) {
      out = numpy::arange(Int(n));
      std::int64_t* p = reinterpret_cast<std::int64_t*>(out->p);
      mix(n, std::max<std::int64_t>(n - size, 1), [&](std::int64_t i, std::int64_t j) { std::swap(p[i], p[j]); }, true);
      Array tail = ndarray::make(Kind::I64, shape);
      std::copy(p + (n - size), p + n, reinterpret_cast<std::int64_t*>(tail->p));
      return tail;
    }
    out = ndarray::make(Kind::I64, shape);                  // Floyd's algorithm
    std::int64_t* p = reinterpret_cast<std::int64_t*>(out->p);
    std::unordered_set<std::uint64_t> seen;
    for (std::int64_t j = n - size; j < n; ++j) {
      std::uint64_t v = below(static_cast<std::uint64_t>(j));
      if (!seen.insert(v).second) seen.insert(v = static_cast<std::uint64_t>(j));
      p[j - n + size] = static_cast<std::int64_t>(v);
    }
    if (shuffled) mix(size, 1, [&](std::int64_t i, std::int64_t j) { std::swap(p[i], p[j]); }, true);
    return out;
  }
  [[noreturn, gnu::cold]] static void too_many() {
    fail(masked ? "Cannot take a larger sample than population when 'replace=False'"
                : "Cannot take a larger sample than population when replace is False");
  }
  Array by_chance(std::int64_t n, const Dims& shape, std::int64_t size, bool replace, const Any& chances, bool) {
    const Array given = numpy::asarray_of(chances), p = given->astype(Kind::F64);
    if (p->shape_.n != 1) fail(masked ? "'p' must be 1-dimensional" : "p must be 1-dimensional");
    if (p->shape_[0] != n) fail(masked ? "'a' and 'p' must have same size" : "a and p must have same size");
    double* c = reinterpret_cast<double*>(p->p);
    double sum = n ? c[0] : 0, lost = 0;                    // Kahan's sum
    bool negative = false;
    for (std::int64_t i = 0; i < n; ++i) negative |= c[i] < 0;
    for (std::int64_t i = 1; i < n; ++i) {
      const double y = c[i] - lost, t = sum + y;
      lost = (t - sum) - y;
      sum = t;
    }
    if (std::isnan(sum)) fail(masked ? "probabilities contain NaN" : "Probabilities contain NaN");
    if (negative) fail(masked ? "probabilities are not non-negative" : "Probabilities are not non-negative");
    const double near = std::sqrt(given->kind == Kind::F32 ? double(std::numeric_limits<float>::epsilon()) : std::numeric_limits<double>::epsilon());
    if (std::fabs(sum - 1) > near)
      fail(masked ? "probabilities do not sum to 1" : "Probabilities do not sum to 1. See Notes section of docstring for more information.");
    Array out = ndarray::make(Kind::I64, shape);
    std::int64_t* o = reinterpret_cast<std::int64_t*>(out->p);
    std::vector<double> steps(static_cast<std::size_t>(n));
    const auto prepare = [&] {
      double total = 0;
      for (std::int64_t i = 0; i < n; ++i) steps[static_cast<std::size_t>(i)] = total += c[i];
      for (double& s : steps) s /= total;
    };
    const auto draw = [&](double x) { return std::upper_bound(steps.begin(), steps.end(), x) - steps.begin(); };
    if (replace) {
      prepare();
      for (std::int64_t i = 0; i < size; ++i) o[i] = draw(bits.next_double());
      return out;
    }
    if (size > n) too_many();
    if (std::count_if(c, c + n, [](double x) { return x > 0; }) < size) fail("Fewer non-zero entries in p than size");
    for (std::int64_t have = 0; have < size;) {
      std::vector<double> xs(static_cast<std::size_t>(size - have));
      for (double& x : xs) x = bits.next_double();
      for (std::int64_t i = 0; i < have; ++i) c[o[i]] = 0;
      prepare();
      std::unordered_set<std::int64_t> fresh;
      for (double x : xs)
        if (const std::int64_t at = draw(x); fresh.insert(at).second) o[have++] = at;
    }
    return out;
  }
  template <class X>
  Array choice(const X& x, const Dims& shape, bool scalar, bool replace, const Any& chances, bool shuffled) {
    if constexpr (std::is_integral_v<X> || std::is_same_v<X, Int>) {
      Array out = places(Int(x).to_i64(), shape, replace, chances, shuffled, false);
      return scalar ? out->scalar_if_0d() : out;
    } else {
      const Array a = numpy::asarray_of(x);
      if (a->shape_.n == 0) {
        Array out = places(a->py_int().to_i64(), shape, replace, chances, shuffled, false);
        return scalar ? out->scalar_if_0d() : out;
      }
      if (masked && a->shape_.n != 1) fail("a must be 1-dimensional");
      Array out = a->take(Any(places(a->shape_[0], shape, replace, chances, shuffled, true)), Any(0));
      return scalar && a->shape_.n == 1 ? out->scalar_if_0d() : out;
    }
  }
};

struct Mersenne {
  static constexpr bool legacy = true;
  random::detail::Twister twister;
  std::uint32_t next32() { return twister.next32(); }
  std::uint64_t next64() {
    const std::uint64_t high = next32();
    return high << 32 | next32();
  }
  double next_double() { return twister.next_double(); }
};

struct Pcg64 {
  static constexpr bool legacy = false;
  __extension__ using Wide = unsigned __int128;
  Wide state = 0, step = 0;
  std::uint32_t kept = 0;
  bool has_kept = false;

  void advance() { state = state * ((Wide(2549297995355413924ULL) << 64) + 4865540595714422341ULL) + step; }
  std::uint64_t next64() {
    advance();
    return std::rotr(static_cast<std::uint64_t>(state >> 64) ^ static_cast<std::uint64_t>(state), static_cast<int>(state >> 122));
  }
  std::uint32_t next32() {
    if (has_kept) return has_kept = false, kept;
    const std::uint64_t v = next64();
    has_kept = true;
    kept = static_cast<std::uint32_t>(v >> 32);
    return static_cast<std::uint32_t>(v);
  }
  double next_double() { return static_cast<double>(next64() >> 11) * (1.0 / 9007199254740992.0); }

  // numpy's SeedSequence(words).generate_state(4, uint64)
  void seed(const std::vector<std::uint32_t>& words) {
    std::uint32_t pool[4], by = 0x43b0d7e5u;
    const auto hash = [&](std::uint32_t v) {
      v ^= by;
      by *= 0x931e8875u;
      v *= by;
      return v ^ v >> 16;
    };
    const auto mix = [](std::uint32_t x, std::uint32_t y) {
      const std::uint32_t r = 0xca01f9ddu * x - 0x4973f715u * y;
      return r ^ r >> 16;
    };
    for (std::size_t i = 0; i < 4; ++i) pool[i] = hash(i < words.size() ? words[i] : 0);
    for (int from = 0; from < 4; ++from)
      for (int to = 0; to < 4; ++to)
        if (from != to) pool[to] = mix(pool[to], hash(pool[from]));
    for (std::size_t i = 4; i < words.size(); ++i)
      for (std::uint32_t& p : pool) p = mix(p, hash(words[i]));
    std::uint32_t out[8];
    by = 0x8b51f9ddu;
    for (int i = 0; i < 8; ++i) {
      std::uint32_t v = pool[i % 4] ^ by;
      by *= 0x58f38dedu;
      v *= by;
      out[i] = v ^ v >> 16;
    }
    const auto word = [&](int i) { return std::uint64_t(out[2 * i + 1]) << 32 | out[2 * i]; };
    step = (Wide(word(2)) << 64 | word(3)) << 1 | 1;
    state = 0;
    advance();
    state += Wide(word(0)) << 64 | word(1);
    advance();
    has_kept = false;
  }
};

inline std::vector<std::uint32_t> words_of(Int n) {
  std::vector<std::uint32_t> out;
  do {
    out.push_back(static_cast<std::uint32_t>(mod(n, Int(4294967296LL)).to_i64()));
    n = floordiv(n, Int(4294967296LL));
  } while (n > Int(0));
  return out;
}
inline std::vector<std::uint32_t> any_words() {
  std::random_device device;
  std::vector<std::uint32_t> out(8);
  for (std::uint32_t& w : out) w = device();
  return out;
}
inline double no_negative(double scale) {
  if (scale < 0 || (scale == 0 && std::signbit(scale))) fail("scale < 0");
  return scale;
}
}  // namespace core

class RandomState final : public Object, public core::Stream {
 public:
  RandomState(const Any& number = None) : Stream(true) { seed(number); }
  Stream& stream() { return *this; }
  std::uint64_t word() override { return source_.bits.next64(); }
  double part() override { return random(); }
  double bell() override { return gauss(); }
  PYRT_NP_LAWS

  void seed(const Any& number = None) {
    has_gauss_ = false;
    if (number.is_none()) return source_.bits.twister.init(core::any_words());
    if (!number.is_int()) fail("PyToCPP: np.random.seed supports whole numbers only");
    const Int n = int_(number);
    if (n < Int(0) || n > Int(4294967295LL)) fail("Seed must be between 0 and 2**32 - 1");
    std::uint32_t s = static_cast<std::uint32_t>(n.to_i64());
    random::detail::Twister& t = source_.bits.twister;
    for (std::size_t i = 0; i < random::detail::Twister::N; ++i) {
      t.word(i) = s;
      s = 1812433253U * (s ^ (s >> 30)) + static_cast<std::uint32_t>(i) + 1;
    }
    t.set_position(random::detail::Twister::N);
  }
  double random() { return source_.bits.next_double(); }
  template <class S>
  Array random(const S& size) { return source_.floats(numpy::dims_of(size), [&] { return random(); }); }
  double rand() { return random(); }
  template <class... N>
  Array rand(const Int& n, const N&... more) { return random(Tuple<Int, std::conditional_t<true, Int, N>...>{n, more...}); }
  double randn() { return gauss(); }
  template <class... N>
  Array randn(const Int& n, const N&... more) { return normal(0, 1, Tuple<Int, std::conditional_t<true, Int, N>...>{n, more...}); }
  template <class A = double, class B = double, class S = NoneType>
  auto uniform(const A& low = 0, const B& high = 1, const S& size = {}) {
    return source_.spread(low, high, size, [&](double x, double y) {
      if (!std::isfinite(y - x)) throw_new<OverflowError>(Str("Range exceeds valid bounds"));
      return x + (y - x) * random();
    });
  }
  template <class A = double, class B = double, class S = NoneType>
  auto normal(const A& loc = 0, const B& scale = 1, const S& size = {}) {
    return source_.spread(loc, scale, size, [&](double x, double y) { return x + core::no_negative(y) * gauss(); });
  }
  double standard_normal() { return gauss(); }
  template <class S>
  Array standard_normal(const S& size) { return normal(0, 1, size); }
  template <class H>
    requires(numpy::core::Sequence<H> || std::same_as<H, Array>)
  Any randint(const Int& low, const H& high, NoneType = None, const Any& type = None) {
    return randint(ndarray::number(low.to_i64()), Any(high), None, type);
  }
  Int randint(const Int& low, const Any& high = None, NoneType = None, const Any& type = None) {
    if (source_.listed(high)) fail("PyToCPP: np.random.randint() with a list of unknown type as `high` needs low to be an array, too");
    return source_.integers(low, high, {}, true, type, false)->py_int();
  }
  template <class S>
  Array randint(const Int& low, const Any& high, const S& size, const Any& type = None) {
    if (source_.listed(high)) return randint(ndarray::number(low.to_i64()), high, size, type);
    return source_.integers(low, high, numpy::dims_of(size), false, type, false);
  }
  template <class X, class S = NoneType>
    requires(!IntLike<X>)
  auto randint(const X& low, const Any& high = None, const S& size = {}, const Any& type = None) {
    const Array first = numpy::asarray_of(low);
    if constexpr (std::same_as<S, NoneType>) {
      if (first->shape_.n == 0 && !source_.listed(high)) return Any(source_.integers(int_(first->item_at(first->p)), high, {}, true, type, false)->py_int());
      return Any(source_.integers_over(first, high, nullptr, type, false));
    } else {
      const Dims shape = numpy::dims_of(size);
      if (first->shape_.n == 0 && !source_.listed(high)) return source_.integers(int_(first->item_at(first->p)), high, shape, false, type, false);
      return source_.integers_over(first, high, &shape, type, false);
    }
  }
  Int choice(const Int& a, NoneType = None, bool replace = true, const Any& p = None) {
    return source_.choice(a, {}, true, replace, p, true)->py_int();
  }
  template <class X>
  Array choice(const X& a, NoneType = None, bool replace = true, const Any& p = None) { return source_.choice(a, {}, true, replace, p, true); }
  template <class X, class S>
  Array choice(const X& a, const S& size, bool replace = true, const Any& p = None) {
    return source_.choice(a, numpy::dims_of(size), false, replace, p, true);
  }
  template <class X>
  void shuffle(const X& x) { source_.shuffle(x); }
  template <class X>
  Array permutation(const X& x) { return source_.permutation(x); }

  Str py_type_name() override { return "RandomState"; }
  std::string_view py_module() override { return "numpy.random.mtrand"; }
  Str py_repr() override { return "RandomState(MT19937)"; }

 private:
  double gauss() {
    if (has_gauss_) return has_gauss_ = false, gauss_;
    double x, y, r;
    do {
      x = 2.0 * random() - 1.0;
      y = 2.0 * random() - 1.0;
      r = x * x + y * y;
    } while (r >= 1.0 || r == 0.0);
    const double f = std::sqrt(-2.0 * std::log(r) / r);
    gauss_ = f * x;
    has_gauss_ = true;
    return f * y;
  }
  core::Source<core::Mersenne> source_;
  double gauss_ = 0;
  bool has_gauss_ = false;
};

class Generator final : public Object, public core::Stream {
 public:
  Stream& stream() { return *this; }
  std::uint64_t word() override { return source_.bits.next64(); }
  double part() override { return random(); }
  double bell() override { return gauss(); }
  PYRT_NP_LAWS
  Generator(const Any& seed = None) : Stream(false) {
    if (seed.is_none()) {
      source_.bits.seed(core::any_words());
      return;
    }
    std::vector<std::uint32_t> words;
    const auto add = [&](const Any& x) {
      if (!x.is_int() && !numpy::is_whole(x)) throw_type_error("PyToCPP: np.random.default_rng takes a whole number or a list of them");
      const Int n = int_(x);
      if (n < Int(0)) fail("expected non-negative integer");
      for (std::uint32_t w : core::words_of(n)) words.push_back(w);
    };
    if (seed.is_int() || numpy::is_whole(seed)) add(seed);
    else
      for (const Any& x : seed) add(x);
    source_.bits.seed(words);
  }
  double random(NoneType = None) { return source_.bits.next_double(); }
  template <class S>
  Array random(const S& size) { return source_.floats(numpy::dims_of(size), [&] { return random(); }); }
  template <class A = double, class B = double, class S = NoneType>
  auto uniform(const A& low = 0, const B& high = 1, const S& size = {}) {
    return source_.spread(low, high, size, [&](double x, double y) {
      if (!std::isfinite(y - x)) throw_new<OverflowError>(Str("high - low range exceeds valid bounds"));
      if (y < x) fail("high - low < 0");
      return x + (y - x) * random();
    });
  }
  template <class A = double, class B = double, class S = NoneType>
  auto normal(const A& loc = 0, const B& scale = 1, const S& size = {}) {
    return source_.spread(loc, scale, size, [&](double x, double y) { return x + core::no_negative(y) * gauss(); });
  }
  double standard_normal(NoneType = None) { return gauss(); }
  template <class S>
  Array standard_normal(const S& size) { return normal(0, 1, size); }
  template <class X, class S = NoneType>
    requires(!IntLike<X>)
  Array integers(const X& low, const Any& high = None, const S& size = {}, const Any& type = None, bool endpoint = false) {
    const Array first = numpy::asarray_of(low);
    const Dims shape = core::size_or_none(size);
    constexpr bool alone = std::same_as<S, NoneType>;
    if (first->shape_.n == 0 && !source_.listed(high)) return source_.integers(int_(first->item_at(first->p)), high, shape, alone, type, endpoint);
    return source_.integers_over(first, high, alone ? nullptr : &shape, type, endpoint);
  }
  Array integers(const Int& low, const Any& high = None, NoneType = None, const Any& type = None, bool endpoint = false) {
    if (source_.listed(high)) return integers(ndarray::number(low.to_i64()), high, None, type, endpoint);
    return source_.integers(low, high, {}, true, type, endpoint);
  }
  template <class S>
  Array integers(const Int& low, const Any& high, const S& size, const Any& type = None, bool endpoint = false) {
    if (source_.listed(high)) return integers(ndarray::number(low.to_i64()), high, size, type, endpoint);
    return source_.integers(low, high, numpy::dims_of(size), false, type, endpoint);
  }
  Int choice(const Int& a, NoneType = None, bool replace = true, const Any& p = None, bool shuffled = true) {
    return source_.choice(a, {}, true, replace, p, shuffled)->py_int();
  }
  template <class X>
  Array choice(const X& a, NoneType = None, bool replace = true, const Any& p = None, bool shuffled = true) {
    return source_.choice(a, {}, true, replace, p, shuffled);
  }
  template <class X, class S>
  Array choice(const X& a, const S& size, bool replace = true, const Any& p = None, bool shuffled = true) {
    return source_.choice(a, numpy::dims_of(size), false, replace, p, shuffled);
  }
  template <class X>
  void shuffle(const X& x) { source_.shuffle(x); }
  template <class X>
  Array permutation(const X& x) { return source_.permutation(x); }

  Str py_type_name() override { return "Generator"; }
  std::string_view py_module() override { return "numpy.random._generator"; }
  Str py_repr() override { return "Generator(PCG64)"; }

 private:
  double gauss() {                                          // numpy's ziggurat
    constexpr double edge = 3.6541528853610087963519472518, inverse = 0.27366123732975827203338247596;
    for (;;) {
      std::uint64_t r = source_.bits.next64();
      const int i = static_cast<int>(r & 0xff);
      r >>= 8;
      const std::uint64_t size = r >> 1 & 0x000fffffffffffffULL;
      double x = static_cast<double>(size) * std::bit_cast<double>(tables::wi[i]);
      if (r & 1) x = -x;
      if (size < tables::ki[i]) return x;
      if (i == 0) {
        for (;;) {
          const double a = -inverse * std::log1p(-random()), b = -std::log1p(-random());
          if (b + b > a * a) return size >> 8 & 1 ? -(edge + a) : edge + a;
        }
      }
      const double low = std::bit_cast<double>(tables::fi[i]), high = std::bit_cast<double>(tables::fi[i - 1]);
      if ((high - low) * random() + low < std::exp(-0.5 * x * x)) return x;
    }
  }
  core::Source<core::Pcg64> source_;
};

inline Ref<Generator> default_rng(const Any& seed = None) { return Ref<Generator>(new Generator(seed)); }

// The functions of the module share one RandomState.  numpy has a lock around each call.
inline RandomState& shared() {
  static const Ref<RandomState> one(new RandomState);
  return *one;
}
inline std::mutex& shared_lock() {
  static std::mutex lock;
  return lock;
}
#define PYRT_NP_SHARED(name)                                              \
  template <class... A>                                                   \
  auto name(const A&... a) {                                              \
    std::lock_guard hold(shared_lock());                                  \
    return shared().name(a...);                                           \
  }
PYRT_NP_SHARED(seed)
PYRT_NP_SHARED(random)
PYRT_NP_SHARED(rand)
PYRT_NP_SHARED(randn)
PYRT_NP_SHARED(uniform)
PYRT_NP_SHARED(normal)
PYRT_NP_SHARED(standard_normal)
PYRT_NP_SHARED(exponential)
PYRT_NP_SHARED(standard_exponential)
PYRT_NP_SHARED(gamma)
PYRT_NP_SHARED(standard_gamma)
PYRT_NP_SHARED(beta)
PYRT_NP_SHARED(chisquare)
PYRT_NP_SHARED(f)
PYRT_NP_SHARED(standard_t)
PYRT_NP_SHARED(standard_cauchy)
PYRT_NP_SHARED(pareto)
PYRT_NP_SHARED(weibull)
PYRT_NP_SHARED(power)
PYRT_NP_SHARED(laplace)
PYRT_NP_SHARED(gumbel)
PYRT_NP_SHARED(logistic)
PYRT_NP_SHARED(lognormal)
PYRT_NP_SHARED(rayleigh)
PYRT_NP_SHARED(triangular)
PYRT_NP_SHARED(poisson)
PYRT_NP_SHARED(binomial)
PYRT_NP_SHARED(negative_binomial)
PYRT_NP_SHARED(geometric)
PYRT_NP_SHARED(multinomial)
PYRT_NP_SHARED(dirichlet)
PYRT_NP_SHARED(randint)
PYRT_NP_SHARED(choice)
PYRT_NP_SHARED(shuffle)
PYRT_NP_SHARED(permutation)
#undef PYRT_NP_SHARED
}  // namespace py::numpy_random
