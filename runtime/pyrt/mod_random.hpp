// Python's random: the same Mersenne Twister, seeding and algorithms as
// CPython 3.13, so equal seeds give equal sequences.
//
//   Random        class Random, a Ref<Random>
//   random(), randint(a, b)...   methods of one hidden instance
#pragma once

#include <numbers>
#include <random>

#include "pyrt.hpp"

namespace py::random {

namespace detail {

// MT19937 with the 53-bit random() of CPython.
class Twister {
 public:
  static constexpr std::size_t N = 624;

  void init(const std::vector<std::uint32_t>& key) {
    init_one(19650218U);
    std::size_t i = 1, j = 0;
    const auto mix = [&](std::uint32_t factor) { return mt_[i] ^ ((mt_[i - 1] ^ (mt_[i - 1] >> 30)) * factor); };
    const auto next = [&] {
      if (++i >= N) {
        mt_[0] = mt_[N - 1];
        i = 1;
      }
    };
    for (std::size_t k = std::max(N, key.size()); k > 0; --k) {
      mt_[i] = mix(1664525U) + key[j] + static_cast<std::uint32_t>(j);
      next();
      if (++j >= key.size()) j = 0;
    }
    for (std::size_t k = N - 1; k > 0; --k) {
      mt_[i] = mix(1566083941U) - static_cast<std::uint32_t>(i);
      next();
    }
    mt_[0] = 0x80000000U;
  }
  std::uint32_t next32() {
    if (at_ >= N) refill();
    std::uint32_t y = mt_[at_++];
    y ^= y >> 11;
    y ^= (y << 7) & 0x9d2c5680U;
    y ^= (y << 15) & 0xefc60000U;
    return y ^ (y >> 18);
  }
  double next_double() {
    const std::uint32_t a = next32() >> 5, b = next32() >> 6;
    return (a * 67108864.0 + b) * (1.0 / 9007199254740992.0);
  }

  std::uint32_t& word(std::size_t i) { return mt_[i]; }
  std::size_t position() const { return at_; }
  void set_position(std::size_t i) { at_ = i; }

 private:
  void init_one(std::uint32_t s) {
    mt_[0] = s;
    for (std::size_t i = 1; i < N; ++i) mt_[i] = 1812433253U * (mt_[i - 1] ^ (mt_[i - 1] >> 30)) + static_cast<std::uint32_t>(i);
    at_ = N;
  }
  void refill() {
    for (std::size_t i = 0; i < N; ++i) {
      const std::uint32_t y = (mt_[i] & 0x80000000U) | (mt_[(i + 1) % N] & 0x7fffffffU);
      mt_[i] = mt_[(i + 397) % N] ^ (y >> 1) ^ ((y & 1U) ? 0x9908b0dfU : 0U);
    }
    at_ = 0;
  }
  std::array<std::uint32_t, N> mt_{};
  std::size_t at_ = N;
};

// SHA-512, which CPython uses to turn a str seed into a number.
inline std::array<std::uint8_t, 64> sha512(std::string_view text) {
  // Fractional parts of the cube roots of the first 80 primes...
  static constexpr std::array<std::uint64_t, 80> kRound = {
      0x428a2f98d728ae22, 0x7137449123ef65cd, 0xb5c0fbcfec4d3b2f, 0xe9b5dba58189dbbc, 0x3956c25bf348b538,
      0x59f111f1b605d019, 0x923f82a4af194f9b, 0xab1c5ed5da6d8118, 0xd807aa98a3030242, 0x12835b0145706fbe,
      0x243185be4ee4b28c, 0x550c7dc3d5ffb4e2, 0x72be5d74f27b896f, 0x80deb1fe3b1696b1, 0x9bdc06a725c71235,
      0xc19bf174cf692694, 0xe49b69c19ef14ad2, 0xefbe4786384f25e3, 0x0fc19dc68b8cd5b5, 0x240ca1cc77ac9c65,
      0x2de92c6f592b0275, 0x4a7484aa6ea6e483, 0x5cb0a9dcbd41fbd4, 0x76f988da831153b5, 0x983e5152ee66dfab,
      0xa831c66d2db43210, 0xb00327c898fb213f, 0xbf597fc7beef0ee4, 0xc6e00bf33da88fc2, 0xd5a79147930aa725,
      0x06ca6351e003826f, 0x142929670a0e6e70, 0x27b70a8546d22ffc, 0x2e1b21385c26c926, 0x4d2c6dfc5ac42aed,
      0x53380d139d95b3df, 0x650a73548baf63de, 0x766a0abb3c77b2a8, 0x81c2c92e47edaee6, 0x92722c851482353b,
      0xa2bfe8a14cf10364, 0xa81a664bbc423001, 0xc24b8b70d0f89791, 0xc76c51a30654be30, 0xd192e819d6ef5218,
      0xd69906245565a910, 0xf40e35855771202a, 0x106aa07032bbd1b8, 0x19a4c116b8d2d0c8, 0x1e376c085141ab53,
      0x2748774cdf8eeb99, 0x34b0bcb5e19b48a8, 0x391c0cb3c5c95a63, 0x4ed8aa4ae3418acb, 0x5b9cca4f7763e373,
      0x682e6ff3d6b2b8a3, 0x748f82ee5defb2fc, 0x78a5636f43172f60, 0x84c87814a1f0ab72, 0x8cc702081a6439ec,
      0x90befffa23631e28, 0xa4506cebde82bde9, 0xbef9a3f7b2c67915, 0xc67178f2e372532b, 0xca273eceea26619c,
      0xd186b8c721c0c207, 0xeada7dd6cde0eb1e, 0xf57d4f7fee6ed178, 0x06f067aa72176fba, 0x0a637dc5a2c898a6,
      0x113f9804bef90dae, 0x1b710b35131c471b, 0x28db77f523047d84, 0x32caab7b40c72493, 0x3c9ebe0a15c9bebc,
      0x431d67c49c100d4c, 0x4cc5d4becb3e42b6, 0x597f299cfc657e2a, 0x5fcb6fab3ad6faec, 0x6c44198c4a475817,
  };
  // ... and of the square roots of the first 8.
  std::array<std::uint64_t, 8> h = {
      0x6a09e667f3bcc908, 0xbb67ae8584caa73b, 0x3c6ef372fe94f82b, 0xa54ff53a5f1d36f1, 0x510e527fade682d1,
      0x9b05688c2b3e6c1f, 0x1f83d9abfb41bd6b, 0x5be0cd19137e2179,
  };

  std::string data(text);
  data += '\x80';
  while (data.size() % 128 != 120) data += '\0';
  for (int shift = 56; shift >= 0; shift -= 8) data += static_cast<char>((static_cast<std::uint64_t>(text.size()) * 8) >> shift);

  for (std::size_t block = 0; block < data.size(); block += 128) {
    std::array<std::uint64_t, 80> w{};
    for (std::size_t i = 0; i < 128; ++i) w[i / 8] = w[i / 8] << 8 | static_cast<std::uint8_t>(data[block + i]);
    for (std::size_t i = 16; i < 80; ++i) {
      const std::uint64_t a = w[i - 15], b = w[i - 2];
      w[i] = w[i - 16] + (std::rotr(a, 1) ^ std::rotr(a, 8) ^ (a >> 7)) + w[i - 7] + (std::rotr(b, 19) ^ std::rotr(b, 61) ^ (b >> 6));
    }
    auto v = h;
    for (std::size_t i = 0; i < 80; ++i) {
      const std::uint64_t e = v[4], a = v[0];
      const std::uint64_t t1 = v[7] + (std::rotr(e, 14) ^ std::rotr(e, 18) ^ std::rotr(e, 41)) + ((e & v[5]) ^ (~e & v[6])) + kRound[i] + w[i];
      const std::uint64_t t2 = (std::rotr(a, 28) ^ std::rotr(a, 34) ^ std::rotr(a, 39)) + ((a & v[1]) ^ (a & v[2]) ^ (v[1] & v[2]));
      v = {t1 + t2, v[0], v[1], v[2], v[3] + t1, v[4], v[5], v[6]};
    }
    for (std::size_t i = 0; i < 8; ++i) h[i] += v[i];
  }
  std::array<std::uint8_t, 64> digest{};
  for (std::size_t i = 0; i < 64; ++i) digest[i] = static_cast<std::uint8_t>(h[i / 8] >> (56 - 8 * (i % 8)));
  return digest;
}

// A nonnegative int as 32-bit words, the least significant first.
inline std::vector<std::uint32_t> words_of(Int n) {
  std::vector<std::uint32_t> words;
  do {
    words.push_back(static_cast<std::uint32_t>((n & Int(0xffffffff)).to_i64()));
    n = rshift(n, Int(32));
  } while (n > Int(0));
  return words;
}
// The bytes of the text and of its SHA-512, read as one big-endian number.
inline std::vector<std::uint32_t> words_of(std::string_view text) {
  std::string bytes(text);
  for (const std::uint8_t b : sha512(text)) bytes += static_cast<char>(b);
  std::vector<std::uint32_t> words((bytes.size() + 3) / 4);
  for (std::size_t i = 0; i < bytes.size(); ++i) {
    words[i / 4] |= static_cast<std::uint32_t>(static_cast<std::uint8_t>(bytes[bytes.size() - 1 - i])) << (8 * (i % 4));
  }
  while (words.size() > 1 && words.back() == 0) words.pop_back();
  return words;
}

}  // namespace detail

class Random final : public Object {
 public:
  Random() { seed(); }
  template <class T>
  explicit Random(const T& x) { seed(x); }

  // ---- State ----
  void seed() {
    std::random_device device;
    std::vector<std::uint32_t> key(8);
    for (std::uint32_t& word : key) word = device();
    start(key);
  }
  template <class T>
  void seed(const T& a) {
    if constexpr (std::same_as<T, NoneType>) {
      seed();
    } else if constexpr (IntLike<T>) {
      const Int n = a;
      start(detail::words_of(n < Int(0) ? -n : n));
    } else if constexpr (std::floating_point<T>) {
      const auto h = static_cast<std::uint64_t>(hash_raw(static_cast<double>(a)));
      start(h >> 32 ? std::vector{static_cast<std::uint32_t>(h), static_cast<std::uint32_t>(h >> 32)}
                    : std::vector{static_cast<std::uint32_t>(h)});
    } else if constexpr (StrLike<T>) {
      const Str text = a;
      is_none(text) ? seed() : start(detail::words_of(text.view()));
    } else {
      const Any value(a);
      if (value.is_none()) return seed();
      if (value.is_int() || value.is_bool()) return seed(value.as_int());
      if (value.is_float()) return seed(value.as_float());
      if (value.is_str()) return seed(value.as_str());
      throw_type_error("The only supported seed types are:\nNone, int, float, str, bytes, and bytearray.");
    }
  }
  Any getstate() {
    auto words = List<Any>::make();
    for (std::size_t i = 0; i < detail::Twister::N; ++i) words.append(Int(twister_.word(i)));
    words.append(Int(twister_.position()));
    return Any(VTuple<Any>{Int(3), VTuple<Any>::make(words), has_gauss_ ? Any(gauss_) : Any()});
  }
  void setstate(const Any& state) {
    const auto parts = List<Any>::make(state);
    if (parts.size() != 3 || !eq(parts[0], 3)) throw_value_error("state with an unknown version passed to Random.setstate()");
    const auto words = List<Any>::make(parts[1]);
    if (words.size() != detail::Twister::N + 1) throw_value_error("state vector is the wrong size");
    for (std::size_t i = 0; i < detail::Twister::N; ++i) twister_.word(i) = static_cast<std::uint32_t>(cast<Int>(words[Int(i)]).to_i64());
    twister_.set_position(static_cast<std::size_t>(cast<Int>(words[-1]).to_i64()));
    has_gauss_ = !is_none(parts[2]);
    if (has_gauss_) gauss_ = cast<double>(parts[2]);
  }

  // ---- Integers ----
  double random() { return twister_.next_double(); }
  Int getrandbits(const Int& k) {
    if (k < Int(0)) throw_value_error("number of bits must be non-negative");
    Int result = 0;
    std::int64_t left = clamp_i64(k);
    for (std::int64_t shift = 0; left > 0; shift += 32, left -= 32) {
      std::uint32_t word = twister_.next32();
      if (left < 32) word >>= 32 - left;
      if (word != 0) result = result | lshift(Int(word), Int(shift));
    }
    return result;
  }
  Bytes randbytes(const Int& n) {
    if (n < Int(0)) throw_value_error("number of bits must be non-negative");
    const std::int64_t size = clamp_i64(n);
    std::string out;
    for (std::int64_t left = size * 8; left > 0; left -= 32) {
      std::uint32_t word = twister_.next32();
      if (left < 32) word >>= 32 - left;
      for (int i = 0; i < 4 && i * 8 < left; ++i) out += static_cast<char>(word >> 8 * i);
    }
    return Bytes(std::move(out));
  }
  Int randrange(const Int& stop) {
    if (stop <= Int(0)) throw_value_error("empty range for randrange()");
    return below(stop);
  }
  Int randrange(const Int& start, const OptInt& stop, const Int& step = 1) {
    if (stop.is_none()) {
      if (step != Int(1)) throw_type_error("Missing a non-None stop argument");
      return randrange(start);
    }
    const Int width = *stop - start;
    if (step == Int(1)) {
      if (width <= Int(0)) throw_empty_range(start, *stop);
      return start + below(width);
    }
    if (step == Int(0)) throw_value_error("zero step for randrange()");
    const Int n = floordiv(width + step + Int(step > Int(0) ? -1 : 1), step);
    if (n <= Int(0)) throw_empty_range(start, *stop, ", " + repr(step).to_std());
    return start + step * below(n);
  }
  Int randint(const Int& a, const Int& b) { return randrange(a, OptInt(b + Int(1))); }

  // ---- Sequences ----
  template <class X>
  auto choice(const X& seq) {
    const Int n = len(seq);
    if (n == Int(0)) throw_index_error("Cannot choose from an empty sequence");
    const Int i = below(n);
    if constexpr (std::same_as<X, Any>) {
      return seq[i];
    } else {
      return value_t<decltype(index(seq, i))>(index(seq, i));
    }
  }
  template <class X, class W = NoneType, class C = NoneType>
  auto choices(const X& population, const W& weights = {}, const C& cum_weights = {}, const Int& k = 1) {
    using T = elem_t<X>;
    const auto items = List<T>::make(population);
    auto out = List<T>::make();
    std::vector<double> sums;
    if (!is_none(cum_weights)) {
      if (!is_none(weights)) throw_type_error("Cannot specify both weights and cumulative weights");
      each_double(cum_weights, [&](double w) { sums.push_back(w); });
    } else if (!is_none(weights)) {
      each_double(weights, [&](double w) { sums.push_back(sums.empty() ? w : sums.back() + w); });
    } else {
      const auto n = static_cast<double>(items.size());
      for (Int i = 0; i < k; ++i) out.append(items[float_floor(random() * n)]);
      return out;
    }
    if (sums.size() != items.size()) throw_value_error("The number of weights does not match the population");
    if (sums.empty()) throw_index_error("list index out of range");
    const double total = sums.back();
    if (total <= 0.0) throw_value_error("Total of weights must be greater than zero");
    if (!std::isfinite(total)) throw_value_error("Total of weights must be finite");
    for (Int i = 0; i < k; ++i) {
      const auto at = std::upper_bound(sums.begin(), sums.end() - 1, random() * total);
      out.append(items.data()[at - sums.begin()]);
    }
    return out;
  }
  template <class T>
  void shuffle(const List<T>& x) {
    for (std::size_t i = x.size(); i-- > 1;) std::swap(x.data()[i], x.data()[small_below(i + 1)]);
  }
  void shuffle(const Any& x) {
    for (Int i = len(x) - 1; i > Int(0); --i) {
      const Any j = below(i + Int(1)), item = x[i];
      x.setitem(i, x[j]);
      x.setitem(j, item);
    }
  }
  template <class X, class C = NoneType>
  auto sample(const X& population, const Int& k, const C& counts = {}) {
    using T = elem_t<X>;
    require_sequence(population);
    const auto items = List<T>::make(population);
    if (is_none(counts)) return sample_of(items, k);
    std::vector<std::int64_t> sums;
    if constexpr (Iterable<C>) {
      for (const auto& c : List<elem_t<C>>::make(counts)) sums.push_back((sums.empty() ? 0 : sums.back()) + cast<Int>(c).to_i64());
    }
    if (sums.size() != items.size()) throw_value_error("The number of counts does not match the population");
    const std::int64_t total = sums.empty() ? 0 : sums.back();
    if (total < 0) throw_value_error("Counts must be non-negative");
    auto out = List<T>::make();
    for (const Int& i : sample_of(List<Int>::make(range(total)), k)) {
      out.append(items.data()[std::upper_bound(sums.begin(), sums.end() - 1, i.to_i64()) - sums.begin()]);
    }
    return out;
  }

  // ---- Real-valued distributions ----
  double uniform(double a, double b) { return a + (b - a) * random(); }
  double triangular(double low = 0.0, double high = 1.0, const Any& mode = None) {
    double u = random();
    if (high == low && !is_none(mode)) return low;
    double c = is_none(mode) ? 0.5 : (cast<double>(mode) - low) / (high - low);
    if (u > c) {
      u = 1.0 - u;
      c = 1.0 - c;
      std::swap(low, high);
    }
    return low + (high - low) * std::sqrt(u * c);
  }
  double normalvariate(double mu = 0.0, double sigma = 1.0) {
    static const double magic = 4 * std::exp(-0.5) / std::sqrt(2.0);
    while (true) {
      const double u1 = random(), u2 = 1.0 - random();
      const double z = magic * (u1 - 0.5) / u2;
      if (z * z / 4.0 <= -std::log(u2)) return mu + z * sigma;
    }
  }
  double gauss(double mu = 0.0, double sigma = 1.0) {
    double z = gauss_;
    if (!std::exchange(has_gauss_, false)) {
      const double angle = random() * (2.0 * std::numbers::pi);
      const double radius = std::sqrt(-2.0 * std::log(1.0 - random()));
      z = std::cos(angle) * radius;
      gauss_ = std::sin(angle) * radius;
      has_gauss_ = true;
    }
    return mu + z * sigma;
  }
  double lognormvariate(double mu = 0.0, double sigma = 1.0) { return std::exp(normalvariate(mu, sigma)); }
  double expovariate(double lambd = 1.0) { return truediv(-std::log(1.0 - random()), lambd); }
  double gammavariate(double alpha, double beta) {
    if (alpha <= 0.0 || beta <= 0.0) throw_value_error("gammavariate: alpha and beta must be > 0.0");
    if (alpha > 1.0) {
      const double ainv = std::sqrt(2.0 * alpha - 1.0), bbb = alpha - std::log(4.0), ccc = alpha + ainv;
      while (true) {
        const double u1 = random();
        if (!(1e-7 < u1 && u1 < 0.9999999)) continue;
        const double u2 = 1.0 - random();
        const double v = std::log(u1 / (1.0 - u1)) / ainv, x = alpha * std::exp(v);
        const double z = u1 * u1 * u2, r = bbb + ccc * v - x;
        if (r + (1.0 + std::log(4.5)) - 4.5 * z >= 0.0 || r >= std::log(z)) return x * beta;
      }
    }
    if (alpha == 1.0) return -std::log(1.0 - random()) * beta;
    while (true) {
      const double b = (std::numbers::e + alpha) / std::numbers::e, p = b * random();
      const double x = p <= 1.0 ? std::pow(p, 1.0 / alpha) : -std::log((b - p) / alpha);
      const double u1 = random();
      if (p > 1.0 ? u1 <= std::pow(x, alpha - 1.0) : u1 <= std::exp(-x)) return x * beta;
    }
  }
  double betavariate(double alpha, double beta) {
    const double y = gammavariate(alpha, 1.0);
    return y != 0.0 ? y / (y + gammavariate(beta, 1.0)) : 0.0;
  }

  Str py_type_name() override { return "Random"; }
  std::string_view py_module() override { return "random"; }
  Any py_call_method(std::string_view name, const Args& args) override {
    if (name == "random" && args.pos.empty()) return random();
    if (name == "seed") return seed(BoundArgs(name, args, {"a"}, 0)[0]), None;
    if (name == "choice") return choice(BoundArgs(name, args, {"seq"}, 1)[0]);
    if (name == "shuffle") return shuffle(BoundArgs(name, args, {"x"}, 1)[0]), None;
    if (name == "randbytes") return randbytes(to_index(BoundArgs(name, args, {"n"}, 1)[0]));
    if (name == "getrandbits") return getrandbits(to_index(BoundArgs(name, args, {"k"}, 1)[0]));
    if (name == "randint" || name == "uniform") {
      const BoundArgs a(name, args, {"a", "b"}, 2);
      return name == "randint" ? Any(randint(to_index(a[0]), to_index(a[1]))) : Any(uniform(a.get<double>(0), a.get<double>(1)));
    }
    if (name == "randrange") {
      const BoundArgs a(name, args, {"start", "stop", "step"}, 1);
      return randrange(to_index(a[0]), OptInt(a[1]), a.has(2) ? to_index(a[2]) : Int(1));
    }
    if (name == "sample") {
      const BoundArgs a(name, args, {"population", "k", "counts"}, 2);
      if (a.has(2) && !a[2].is_none()) return Any(sample(a[0], to_index(a[1]), a[2]));
      return Any(sample(a[0], to_index(a[1])));
    }
    if (name == "choices") {
      const BoundArgs a(name, args, {"population", "weights", "cum_weights", "k"}, 1);
      if (args.pos.size() > 2) throw_type_error("Random.choices() takes from 2 to 3 positional arguments");
      return Any(choices(a[0], a[1], a[2], a.has(3) ? to_index(a[3]) : Int(1)));
    }
    if (name == "getstate" && args.pos.empty()) return getstate();
    if (name == "setstate") return setstate(BoundArgs(name, args, {"state"}, 1)[0]), None;
    if (name == "triangular") {
      const BoundArgs a(name, args, {"low", "high", "mode"}, 0);
      return triangular(a.get<double>(0, 0.0), a.get<double>(1, 1.0), a.has(2) ? a[2] : Any());
    }
    if (name == "expovariate") return expovariate(BoundArgs(name, args, {"lambd"}, 0).get<double>(0, 1.0));
    if (name == "gammavariate" || name == "betavariate") {
      const BoundArgs a(name, args, {"alpha", "beta"}, 2);
      return name == "gammavariate" ? gammavariate(a.get<double>(0), a.get<double>(1)) : betavariate(a.get<double>(0), a.get<double>(1));
    }
    if (name == "lognormvariate") {
      const BoundArgs a(name, args, {"mu", "sigma"}, 0);
      return lognormvariate(a.get<double>(0, 0.0), a.get<double>(1, 1.0));
    }
    if (name == "gauss" || name == "normalvariate") {
      const BoundArgs a(name, args, {"mu", "sigma"}, 0);
      const double mu = a.get<double>(0, 0.0), sigma = a.get<double>(1, 1.0);
      return name == "gauss" ? gauss(mu, sigma) : normalvariate(mu, sigma);
    }
    return Object::py_call_method(name, args);
  }

 private:
  void start(const std::vector<std::uint32_t>& key) {
    twister_.init(key);
    has_gauss_ = false;
  }
  // A number in [0, n), n > 0: as many bits as n has, until they fit.
  Int below(const Int& n) {
    const Int k = bit_length(n);
    Int r = getrandbits(k);
    while (r >= n) r = getrandbits(k);
    return r;
  }
  std::size_t small_below(std::size_t n) { return static_cast<std::size_t>(below(Int(n)).to_i64()); }

  template <class T>
  List<T> sample_of(const List<T>& population, const Int& size) {
    const std::size_t n = population.size();
    if (size < Int(0) || size > Int(n)) throw_value_error("Sample larger than population or is negative");
    const auto k = static_cast<std::size_t>(size.to_i64());
    auto out = List<T>::make();
    double set_size = 21;
    if (k > 5) set_size += std::pow(4, std::ceil(std::log(static_cast<double>(k * 3)) / std::log(4.0)));
    if (static_cast<double>(n) <= set_size) {
      const auto pool = population.copy();
      for (std::size_t i = 0; i < k; ++i) {
        const std::size_t j = small_below(n - i);
        out.append(pool.data()[j]);
        pool.data()[j] = pool.data()[n - i - 1];
      }
    } else {
      auto selected = Set<Int>::make();
      for (std::size_t i = 0; i < k; ++i) {
        std::size_t j = small_below(n);
        while (selected.contains(Int(j))) j = small_below(n);
        selected.add(Int(j));
        out.append(population.data()[j]);
      }
    }
    return out;
  }
  template <class X>
  static void require_sequence(const X& population) {
    std::string kind;
    if constexpr (requires { X::py_name; }) kind = X::py_name;
    if constexpr (std::same_as<X, Any>) kind = type_name_std(population);
    if (kind == "set" || kind == "frozenset" || kind == "dict")
      throw_type_error("Population must be a sequence.  For dicts or sets, use sorted(d).");
  }
  template <class X, class F>
  static void each_double(const X& weights, F f) {
    if constexpr (Iterable<X>) {
      for (const auto& w : List<elem_t<X>>::make(weights)) f(cast<double>(w));
    }
  }
  [[noreturn]] static void throw_empty_range(const Int& start, const Int& stop, const std::string& step = "") {
    throw_value_error("empty range in randrange(" + repr(start).to_std() + ", " + repr(stop).to_std() + step + ")");
  }

  detail::Twister twister_;
  double gauss_ = 0.0;  // the second value of the last gauss() pair
  bool has_gauss_ = false;
};

// ---- The hidden instance ---------------------------------------------------
inline Random& shared() {
  static Random* const instance = new Random;
  return *instance;
}
#define PYRT_RANDOM_FUNCTION(name)                                   \
  template <class... A>                                              \
  decltype(auto) name(const A&... args) { return shared().name(args...); }
PYRT_RANDOM_FUNCTION(seed)
PYRT_RANDOM_FUNCTION(getstate)
PYRT_RANDOM_FUNCTION(setstate)
PYRT_RANDOM_FUNCTION(random)
PYRT_RANDOM_FUNCTION(getrandbits)
PYRT_RANDOM_FUNCTION(randbytes)
PYRT_RANDOM_FUNCTION(randrange)
PYRT_RANDOM_FUNCTION(randint)
PYRT_RANDOM_FUNCTION(choice)
PYRT_RANDOM_FUNCTION(choices)
PYRT_RANDOM_FUNCTION(shuffle)
PYRT_RANDOM_FUNCTION(sample)
PYRT_RANDOM_FUNCTION(uniform)
PYRT_RANDOM_FUNCTION(triangular)
PYRT_RANDOM_FUNCTION(gauss)
PYRT_RANDOM_FUNCTION(normalvariate)
PYRT_RANDOM_FUNCTION(lognormvariate)
PYRT_RANDOM_FUNCTION(expovariate)
PYRT_RANDOM_FUNCTION(gammavariate)
PYRT_RANDOM_FUNCTION(betavariate)
#undef PYRT_RANDOM_FUNCTION

}  // namespace py::random
