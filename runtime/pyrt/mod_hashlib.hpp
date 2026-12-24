// Python's hashlib: md5, sha1, the sha2 and sha3 families, shake, blake2b, blake2s,
// and pbkdf2_hmac.  Tree hashing (blake2's fanout, depth...) and scrypt are not supported.
#pragma once

#include <array>
#include <bit>
#include <cstdint>
#include <cstring>
#include <memory>
#include <string>

#include "pyrt.hpp"

namespace py {
namespace hashlib {
namespace detail {
using py::detail::ByteView;

// Cube roots and square roots of the first primes, as FIPS 180-4 has them.  SHA-256
// uses the upper halves.
inline constexpr std::uint64_t kCubeRoots[80] = {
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
    0x431d67c49c100d4c, 0x4cc5d4becb3e42b6, 0x597f299cfc657e2a, 0x5fcb6fab3ad6faec, 0x6c44198c4a475817};
inline constexpr std::uint64_t kSquareRoots[16] = {
    0x6a09e667f3bcc908, 0xbb67ae8584caa73b, 0x3c6ef372fe94f82b, 0xa54ff53a5f1d36f1, 0x510e527fade682d1,
    0x9b05688c2b3e6c1f, 0x1f83d9abfb41bd6b, 0x5be0cd19137e2179, 0xcbbb9d5dc1059ed8, 0x629a292a367cd507,
    0x9159015a3070dd17, 0x152fecd8f70e5939, 0x67332667ffc00b31, 0x8eb44a8768581511, 0xdb0c2e0d64f98fa7,
    0x47b5481dbefa4fa4};
inline constexpr std::uint32_t kSines[64] = {
    0xd76aa478, 0xe8c7b756, 0x242070db, 0xc1bdceee, 0xf57c0faf, 0x4787c62a, 0xa8304613, 0xfd469501, 0x698098d8,
    0x8b44f7af, 0xffff5bb1, 0x895cd7be, 0x6b901122, 0xfd987193, 0xa679438e, 0x49b40821, 0xf61e2562, 0xc040b340,
    0x265e5a51, 0xe9b6c7aa, 0xd62f105d, 0x02441453, 0xd8a1e681, 0xe7d3fbc8, 0x21e1cde6, 0xc33707d6, 0xf4d50d87,
    0x455a14ed, 0xa9e3e905, 0xfcefa3f8, 0x676f02d9, 0x8d2a4c8a, 0xfffa3942, 0x8771f681, 0x6d9d6122, 0xfde5380c,
    0xa4beea44, 0x4bdecfa9, 0xf6bb4b60, 0xbebfbc70, 0x289b7ec6, 0xeaa127fa, 0xd4ef3085, 0x04881d05, 0xd9d4d039,
    0xe6db99e5, 0x1fa27cf8, 0xc4ac5665, 0xf4292244, 0x432aff97, 0xab9423a7, 0xfc93a039, 0x655b59c3, 0x8f0ccc92,
    0xffeff47d, 0x85845dd1, 0x6fa87e4f, 0xfe2ce6e0, 0xa3014314, 0x4e0811a1, 0xf7537e82, 0xbd3af235, 0x2ad7d2bb,
    0xeb86d391};

template <class W>
W load(const unsigned char* from, bool big) {
  W word;
  std::memcpy(&word, from, sizeof word);
  if constexpr (sizeof(W) == 8) return big ? __builtin_bswap64(word) : word;
  else return big ? __builtin_bswap32(word) : word;
}
template <class W>
void append(std::string& out, W word, bool big) {
  if constexpr (sizeof(W) == 8) word = big ? __builtin_bswap64(word) : word;
  else word = big ? __builtin_bswap32(word) : word;
  out.append(reinterpret_cast<const char*>(&word), sizeof word);
}

// One running computation.  Data is collected into blocks; blake2 needs to know which
// block is the last, so a full block waits until more data comes.
class Engine {
 public:
  explicit Engine(std::size_t block) : block_(block) {}
  virtual ~Engine() = default;
  virtual std::unique_ptr<Engine> clone() const = 0;
  // The digest; `length` counts only for shake.  The engine is used up then.
  virtual std::string finish(std::size_t length) = 0;

  void update(std::string_view data) {
    total_ += data.size();
    if (!rest_.empty()) {
      const std::size_t missing = std::min(block_ - rest_.size(), data.size());
      rest_.append(data.substr(0, missing));
      data.remove_prefix(missing);
      if (data.empty()) return;
      compress(reinterpret_cast<const unsigned char*>(rest_.data()), block_);
      rest_.clear();
    }
    for (; data.size() > block_; data.remove_prefix(block_)) compress(reinterpret_cast<const unsigned char*>(data.data()), block_);
    rest_ = data;
  }
  std::size_t block() const noexcept { return block_; }

 protected:
  virtual void compress(const unsigned char* block, std::size_t used) = 0;

  // The end of md5, sha1 and sha2: 0x80, zeros and the length in bits.
  void pad(std::size_t length_bytes, bool big) {
    const std::uint64_t bits = total_ * 8;
    std::string tail(1, '\x80');
    tail.append((2 * block_ - rest_.size() % block_ - 1 - length_bytes) % block_, '\0');
    if (big) tail.append(length_bytes - 8, '\0');
    append(tail, bits, big);
    update(tail);
    compress(reinterpret_cast<const unsigned char*>(rest_.data()), block_);
  }

  std::size_t block_;
  std::string rest_;
  std::uint64_t total_ = 0;
};

template <class Self, class Base = Engine>
class Cloning : public Base {
 public:
  using Base::Base;
  std::unique_ptr<Engine> clone() const override { return std::make_unique<Self>(static_cast<const Self&>(*this)); }
};

class Md5 final : public Cloning<Md5> {
 public:
  Md5() : Cloning(64) {}
  std::string finish(std::size_t) override {
    pad(8, false);
    std::string out;
    for (const std::uint32_t word : state_) append(out, word, false);
    return out;
  }

 private:
  void compress(const unsigned char* block, std::size_t) override {
    static constexpr int kTurns[4][4] = {{7, 12, 17, 22}, {5, 9, 14, 20}, {4, 11, 16, 23}, {6, 10, 15, 21}};
    std::uint32_t words[16], a = state_[0], b = state_[1], c = state_[2], d = state_[3];
    for (unsigned i = 0; i < 16; ++i) words[i] = load<std::uint32_t>(block + 4 * i, false);
    for (unsigned i = 0; i < 64; ++i) {
      std::uint32_t f;
      unsigned g;
      switch (i / 16) {
        case 0: f = (b & c) | (~b & d), g = i; break;
        case 1: f = (d & b) | (~d & c), g = (5 * i + 1) % 16; break;
        case 2: f = b ^ c ^ d, g = (3 * i + 5) % 16; break;
        default: f = c ^ (b | ~d), g = 7 * i % 16;
      }
      const std::uint32_t next = b + std::rotl(a + f + kSines[i] + words[g], kTurns[i / 16][i % 4]);
      a = d, d = c, c = b, b = next;
    }
    state_[0] += a, state_[1] += b, state_[2] += c, state_[3] += d;
  }
  std::uint32_t state_[4] = {0x67452301, 0xefcdab89, 0x98badcfe, 0x10325476};
};

class Sha1 final : public Cloning<Sha1> {
 public:
  Sha1() : Cloning(64) {}
  std::string finish(std::size_t) override {
    pad(8, true);
    std::string out;
    for (const std::uint32_t word : state_) append(out, word, true);
    return out;
  }

 private:
  void compress(const unsigned char* block, std::size_t) override {
    std::uint32_t w[80];
    for (unsigned i = 0; i < 16; ++i) w[i] = load<std::uint32_t>(block + 4 * i, true);
    for (unsigned i = 16; i < 80; ++i) w[i] = std::rotl(w[i - 3] ^ w[i - 8] ^ w[i - 14] ^ w[i - 16], 1);
    std::uint32_t a = state_[0], b = state_[1], c = state_[2], d = state_[3], e = state_[4];
    for (unsigned i = 0; i < 80; ++i) {
      const std::uint32_t f = i < 20   ? ((b & c) | (~b & d)) + 0x5a827999
                              : i < 40 ? (b ^ c ^ d) + 0x6ed9eba1
                              : i < 60 ? ((b & c) | (b & d) | (c & d)) + 0x8f1bbcdc
                                       : (b ^ c ^ d) + 0xca62c1d6;
      const std::uint32_t next = std::rotl(a, 5) + f + e + w[i];
      e = d, d = c, c = std::rotl(b, 30), b = a, a = next;
    }
    state_[0] += a, state_[1] += b, state_[2] += c, state_[3] += d, state_[4] += e;
  }
  std::uint32_t state_[5] = {0x67452301, 0xefcdab89, 0x98badcfe, 0x10325476, 0xc3d2e1f0};
};

// W is std::uint32_t for sha224 and sha256, std::uint64_t for sha384 and sha512.
template <class W>
class Sha2 final : public Cloning<Sha2<W>> {
  static constexpr bool kWide = sizeof(W) == 8;
  static constexpr unsigned kRounds = kWide ? 80 : 64;

 public:
  explicit Sha2(std::size_t digest) : Cloning<Sha2<W>>(16 * sizeof(W)), digest_(digest) {
    const bool short_one = digest < 8 * sizeof(W);
    for (unsigned i = 0; i < 8; ++i) {
      if constexpr (kWide) state_[i] = kSquareRoots[short_one ? 8 + i : i];
      else state_[i] = short_one ? static_cast<W>(kSquareRoots[8 + i]) : static_cast<W>(kSquareRoots[i] >> 32);
    }
  }
  std::string finish(std::size_t) override {
    this->pad(2 * sizeof(W), true);
    std::string out;
    for (const W word : state_) append(out, word, true);
    out.resize(digest_);
    return out;
  }

 private:
  static W mix(W x, int a, int b, int c) { return std::rotr(x, a) ^ std::rotr(x, b) ^ std::rotr(x, c); }
  static W mix_shift(W x, int a, int b, int c) { return std::rotr(x, a) ^ std::rotr(x, b) ^ (x >> c); }
  void compress(const unsigned char* block, std::size_t) override {
    W w[kRounds], s[8];
    for (unsigned i = 0; i < 16; ++i) w[i] = load<W>(block + sizeof(W) * i, true);
    for (unsigned i = 16; i < kRounds; ++i)
      w[i] = w[i - 16] + w[i - 7] + (kWide ? mix_shift(w[i - 15], 1, 8, 7) : mix_shift(w[i - 15], 7, 18, 3)) +
             (kWide ? mix_shift(w[i - 2], 19, 61, 6) : mix_shift(w[i - 2], 17, 19, 10));
    std::memcpy(s, state_, sizeof s);
    for (unsigned i = 0; i < kRounds; ++i) {
      const W k = kWide ? static_cast<W>(kCubeRoots[i]) : static_cast<W>(kCubeRoots[i] >> 32);
      const W one = s[7] + (kWide ? mix(s[4], 14, 18, 41) : mix(s[4], 6, 11, 25)) + ((s[4] & s[5]) ^ (~s[4] & s[6])) + k + w[i];
      const W two = (kWide ? mix(s[0], 28, 34, 39) : mix(s[0], 2, 13, 22)) + ((s[0] & s[1]) ^ (s[0] & s[2]) ^ (s[1] & s[2]));
      std::memmove(s + 1, s, 7 * sizeof(W));
      s[4] += one;
      s[0] = one + two;
    }
    for (unsigned i = 0; i < 8; ++i) state_[i] += s[i];
  }
  std::size_t digest_;
  W state_[8];
};

// sha3 and shake.  `suffix` tells them apart.
class Sha3 final : public Cloning<Sha3> {
 public:
  Sha3(std::size_t rate, std::size_t digest, unsigned char suffix) : Cloning(rate), digest_(digest), suffix_(suffix) {}
  std::string finish(std::size_t length) override {
    if (rest_.size() == block_) absorb();
    rest_ += static_cast<char>(suffix_);
    rest_.resize(block_, '\0');
    rest_.back() = static_cast<char>(rest_.back() | '\x80');
    absorb();
    const std::size_t wanted = digest_ ? digest_ : length;
    std::string out;
    while (true) {
      for (std::size_t i = 0; i < block_ / 8 && out.size() < wanted; ++i) append(out, state_[i], false);
      if (out.size() >= wanted) break;
      permute();
    }
    out.resize(wanted);
    return out;
  }

 private:
  void absorb() {
    compress(reinterpret_cast<const unsigned char*>(rest_.data()), block_);
    rest_.clear();
  }
  void compress(const unsigned char* block, std::size_t) override {
    for (std::size_t i = 0; i < block_ / 8; ++i) state_[i] ^= load<std::uint64_t>(block + 8 * i, false);
    permute();
  }
  void permute() {
    static constexpr int kTurns[24] = {1, 3, 6, 10, 15, 21, 28, 36, 45, 55, 2, 14, 27, 41, 56, 8, 25, 43, 62, 18, 39, 61, 20, 44};
    static constexpr int kPlaces[24] = {10, 7, 11, 17, 18, 3, 5, 16, 8, 21, 24, 4, 15, 23, 19, 13, 12, 2, 20, 14, 22, 9, 6, 1};
    std::uint64_t* const a = state_;
    unsigned lfsr = 1;
    for (int round = 0; round < 24; ++round) {
      std::uint64_t column[5];
      for (int x = 0; x < 5; ++x) column[x] = a[x] ^ a[x + 5] ^ a[x + 10] ^ a[x + 15] ^ a[x + 20];
      for (int i = 0; i < 25; ++i) a[i] ^= column[(i + 4) % 5] ^ std::rotl(column[(i + 1) % 5], 1);
      std::uint64_t moved = a[1];
      for (int i = 0; i < 24; ++i) moved = std::exchange(a[kPlaces[i]], std::rotl(moved, kTurns[i]));
      for (int y = 0; y < 25; y += 5) {
        std::uint64_t row[5];
        std::memcpy(row, a + y, sizeof row);
        for (int x = 0; x < 5; ++x) a[y + x] = row[x] ^ (~row[(x + 1) % 5] & row[(x + 2) % 5]);
      }
      for (int bit = 0; bit < 7; ++bit) {
        if (lfsr & 1) a[0] ^= std::uint64_t{1} << ((1 << bit) - 1);
        lfsr = lfsr << 1 ^ (lfsr >> 7 & 1) * 0x171;
      }
    }
  }

  std::size_t digest_;
  unsigned char suffix_;
  std::uint64_t state_[25] = {};
};

// W is std::uint64_t for blake2b, std::uint32_t for blake2s.
template <class W>
class Blake2 final : public Cloning<Blake2<W>> {
 public:
  static constexpr std::size_t kMost = 8 * sizeof(W);
  Blake2(std::size_t digest, std::string_view key, std::string_view salt, std::string_view person)
      : Cloning<Blake2<W>>(16 * sizeof(W)), digest_(digest) {
    unsigned char parameters[8 * sizeof(W)] = {static_cast<unsigned char>(digest), static_cast<unsigned char>(key.size()), 1, 1};
    if (!salt.empty()) std::memcpy(parameters + 4 * sizeof(W), salt.data(), salt.size());
    if (!person.empty()) std::memcpy(parameters + 6 * sizeof(W), person.data(), person.size());
    for (unsigned i = 0; i < 8; ++i) state_[i] = root(i) ^ load<W>(parameters + sizeof(W) * i, false);
    if (!key.empty()) {
      std::string block(key);
      block.resize(this->block_, '\0');
      this->update(block);
    }
  }
  std::string finish(std::size_t) override {
    const std::size_t used = this->rest_.size();
    this->rest_.resize(this->block_, '\0');
    last_ = true;
    compress(reinterpret_cast<const unsigned char*>(this->rest_.data()), used);
    std::string out;
    for (const W word : state_) append(out, word, false);
    out.resize(digest_);
    return out;
  }

 private:
  static W root(unsigned i) { return static_cast<W>(sizeof(W) == 8 ? kSquareRoots[i] : kSquareRoots[i] >> 32); }
  void compress(const unsigned char* block, std::size_t used) override {
    static constexpr unsigned char kOrder[10][16] = {
        {0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15}, {14, 10, 4, 8, 9, 15, 13, 6, 1, 12, 0, 2, 11, 7, 5, 3},
        {11, 8, 12, 0, 5, 2, 15, 13, 10, 14, 3, 6, 7, 1, 9, 4}, {7, 9, 3, 1, 13, 12, 11, 14, 2, 6, 5, 10, 4, 0, 15, 8},
        {9, 0, 5, 7, 2, 4, 10, 15, 14, 1, 11, 12, 6, 8, 3, 13}, {2, 12, 6, 10, 0, 11, 8, 3, 4, 13, 7, 5, 15, 14, 1, 9},
        {12, 5, 1, 15, 14, 13, 4, 10, 0, 7, 6, 3, 9, 2, 8, 11}, {13, 11, 7, 14, 12, 1, 3, 9, 5, 0, 15, 4, 8, 6, 2, 10},
        {6, 15, 14, 9, 11, 3, 0, 8, 12, 2, 13, 7, 1, 4, 10, 5}, {10, 2, 8, 4, 7, 6, 1, 5, 15, 11, 9, 14, 3, 12, 13, 0}};
    constexpr bool wide = sizeof(W) == 8;
    counted_ += used;
    W m[16], v[16];
    for (unsigned i = 0; i < 16; ++i) m[i] = load<W>(block + sizeof(W) * i, false);
    for (unsigned i = 0; i < 8; ++i) v[i] = state_[i], v[8 + i] = root(i);
    v[12] ^= static_cast<W>(counted_);
    if constexpr (!wide) v[13] ^= static_cast<W>(counted_ >> 32);
    if (last_) v[14] = ~v[14];
    const auto mix = [&](int a, int b, int c, int d, W x, W y) {
      v[a] += v[b] + x, v[d] = std::rotr(v[d] ^ v[a], wide ? 32 : 16);
      v[c] += v[d], v[b] = std::rotr(v[b] ^ v[c], wide ? 24 : 12);
      v[a] += v[b] + y, v[d] = std::rotr(v[d] ^ v[a], wide ? 16 : 8);
      v[c] += v[d], v[b] = std::rotr(v[b] ^ v[c], wide ? 63 : 7);
    };
    for (int round = 0; round < (wide ? 12 : 10); ++round) {
      const unsigned char* const s = kOrder[round % 10];
      for (int i = 0; i < 4; ++i) mix(i, 4 + i, 8 + i, 12 + i, m[s[2 * i]], m[s[2 * i + 1]]);
      for (int i = 0; i < 4; ++i) mix(i, 4 + (i + 1) % 4, 8 + (i + 2) % 4, 12 + (i + 3) % 4, m[s[8 + 2 * i]], m[s[9 + 2 * i]]);
    }
    for (unsigned i = 0; i < 8; ++i) state_[i] ^= v[i] ^ v[8 + i];
  }

  std::size_t digest_;
  std::uint64_t counted_ = 0;
  bool last_ = false;
  W state_[8];
};

// The bytes to hash; hashlib has its own words for wrong ones.
class Input {
 public:
  template <class T>
  explicit Input(const T& x) : store_(py::detail::byte_store(x)) {
    if (store_) return;
    if constexpr (std::convertible_to<const T&, Str>) throw_type_error("Strings must be encoded before hashing");
    else if constexpr (std::constructible_from<Any, const T&>)
      if (Any(x).template is<Str>()) throw_type_error("Strings must be encoded before hashing");
    throw_type_error("object supporting the buffer API required");
  }
  std::string_view operator*() const noexcept { return store_->view(); }

 private:
  Ref<ByteStore> store_;
};
}  // namespace detail

// What sha256(), new()... return.
class Hash final : public Object {
 public:
  Hash(Str name_, std::size_t digest, std::unique_ptr<detail::Engine> engine) : name(std::move(name_)), digest_(digest), engine_(std::move(engine)) {}

  Str name;
  Int digest_size() const { return digest_; }
  Int block_size() const { return engine_->block(); }
  template <class B>
  void update(const B& data) {
    const detail::Input input(data);
    engine_->update(*input);
  }
  Bytes digest() const { return check_length(false, "digest"), raw(0); }
  Bytes digest(const Int& length) const { return check_length(true, "digest"), raw(size_of(length)); }
  Str hexdigest() const { return check_length(false, "hexdigest"), raw(0).hex(); }
  Str hexdigest(const Int& length) const { return check_length(true, "hexdigest"), raw(size_of(length)).hex(); }
  Ref<Hash> copy() const { return make<Hash>(name, digest_, engine_->clone()); }

  Str py_type_name() override { return is_blake() ? name : digest_ ? Str("HASH") : Str("HASHXOF"); }
  std::string_view py_module() override { return is_blake() ? "_blake2" : "_hashlib"; }
  Str py_repr() override {
    if (is_blake()) return Object::py_repr();
    char place[32];
    std::snprintf(place, sizeof place, "%p", static_cast<void*>(this));
    return fmt("<{} _hashlib.{} object @ {}>", name, py_type_name(), Str(place));
  }
  Ref<Object> py_copy(CopyMemo*) override { throw_type_error(fmt("cannot pickle '{}.{}' object", Str(py_module()), py_type_name()).view()); }
  bool py_hasattr(std::string_view attribute) override {
    return attribute == "name" || attribute == "digest_size" || attribute == "block_size" || Object::py_hasattr(attribute);
  }
  Any py_getattr(std::string_view attribute) override {
    if (attribute == "name") return name;
    if (attribute == "digest_size") return digest_size();
    if (attribute == "block_size") return block_size();
    return Object::py_getattr(attribute);
  }
  [[gnu::cold]] Any py_call_method(std::string_view method, const Args& args) override {
    if (method == "update") return update(BoundArgs(method, args, {"data"}, 1)[0]), Any();
    if (method == "copy") return BoundArgs(method, args, {}, 0), copy();
    if (method == "digest" || method == "hexdigest") {
      const BoundArgs a(method, args, {"length"}, 0);
      if (method == "digest") return a.has(0) ? digest(to_index(a[0])) : digest();
      return a.has(0) ? hexdigest(to_index(a[0])) : hexdigest();
    }
    return Object::py_call_method(method, args);
  }

 private:
  bool is_blake() const { return name.view().starts_with("blake"); }
  void check_length(bool given, const char* method) const {
    if (given && digest_) throw_type_error(fmt("{}.{}() takes no arguments (1 given)", const_cast<Hash*>(this)->py_type_name(), Str(method)).view());
    if (!given && !digest_) throw_type_error(fmt("{}() missing required argument 'length' (pos 1)", Str(method)).view());
  }
  static std::size_t size_of(const Int& length) {
    if (length < 0 || length >= Int(1) * (std::int64_t{1} << 29)) throw_value_error("value must be positive");
    return static_cast<std::size_t>(length.to_i64());
  }
  Bytes raw(std::size_t length) const { return Bytes(engine_->clone()->finish(length)); }

  std::size_t digest_;
  std::unique_ptr<detail::Engine> engine_;
};

namespace detail {
template <class B>
Ref<Hash> start(const char* name, std::size_t digest, std::unique_ptr<Engine> engine, const B& data) {
  const Input input(data);
  engine->update(*input);
  return make<Hash>(Str(name), digest, std::move(engine));
}
inline const Bytes kEmpty{std::string()};

template <class W, class B, class K, class S, class P>
Ref<Hash> blake2(const char* name, const B& data, const Int& digest_size, const K& key, const S& salt, const P& person) {
  constexpr std::int64_t most = 8 * sizeof(W);
  const Input input(data);
  const ByteView key_view(key), salt_view(salt), person_view(person);
  if (digest_size < 1 || digest_size > most) throw_value_error("digest_size must be between 1 and " + std::to_string(most) + " bytes");
  if (static_cast<std::int64_t>((*salt_view).size()) > most / 4) throw_value_error("maximum salt length is " + std::to_string(most / 4) + " bytes");
  if (static_cast<std::int64_t>((*person_view).size()) > most / 4) throw_value_error("maximum person length is " + std::to_string(most / 4) + " bytes");
  if (static_cast<std::int64_t>((*key_view).size()) > most) throw_value_error("maximum key length is " + std::to_string(most) + " bytes");
  const auto size = static_cast<std::size_t>(digest_size.to_i64());
  return start(name, size, std::make_unique<Blake2<W>>(size, *key_view, *salt_view, *person_view), data);
}
}  // namespace detail

// Every function takes the first data and `usedforsecurity`, which changes nothing here.
template <class B = Bytes> Ref<Hash> md5(const B& data = detail::kEmpty, bool = true) { return detail::start("md5", 16, std::make_unique<detail::Md5>(), data); }
template <class B = Bytes> Ref<Hash> sha1(const B& data = detail::kEmpty, bool = true) { return detail::start("sha1", 20, std::make_unique<detail::Sha1>(), data); }
#define PYRT_SHA2(NAME, WORD, BYTES) \
  template <class B = Bytes> Ref<Hash> NAME(const B& data = detail::kEmpty, bool = true) { return detail::start(#NAME, BYTES, std::make_unique<detail::Sha2<WORD>>(BYTES), data); }
PYRT_SHA2(sha224, std::uint32_t, 28)
PYRT_SHA2(sha256, std::uint32_t, 32)
PYRT_SHA2(sha384, std::uint64_t, 48)
PYRT_SHA2(sha512, std::uint64_t, 64)
#undef PYRT_SHA2
#define PYRT_SHA3(NAME, RATE, BYTES, SUFFIX) \
  template <class B = Bytes> Ref<Hash> NAME(const B& data = detail::kEmpty, bool = true) { return detail::start(#NAME, BYTES, std::make_unique<detail::Sha3>(RATE, BYTES, SUFFIX), data); }
PYRT_SHA3(sha3_224, 144, 28, 0x06)
PYRT_SHA3(sha3_256, 136, 32, 0x06)
PYRT_SHA3(sha3_384, 104, 48, 0x06)
PYRT_SHA3(sha3_512, 72, 64, 0x06)
PYRT_SHA3(shake_128, 168, 0, 0x1f)
PYRT_SHA3(shake_256, 136, 0, 0x1f)
#undef PYRT_SHA3
template <class B = Bytes, class K = Bytes, class S = Bytes, class P = Bytes>
Ref<Hash> blake2b(const B& data = detail::kEmpty, const Int& digest_size = 64, const K& key = detail::kEmpty, const S& salt = detail::kEmpty,
                  const P& person = detail::kEmpty, bool = true) {
  return detail::blake2<std::uint64_t>("blake2b", data, digest_size, key, salt, person);
}
template <class B = Bytes, class K = Bytes, class S = Bytes, class P = Bytes>
Ref<Hash> blake2s(const B& data = detail::kEmpty, const Int& digest_size = 32, const K& key = detail::kEmpty, const S& salt = detail::kEmpty,
                  const P& person = detail::kEmpty, bool = true) {
  return detail::blake2<std::uint32_t>("blake2s", data, digest_size, key, salt, person);
}

template <class B = Bytes>
Ref<Hash> new_(const Str& name, const B& data = detail::kEmpty, bool = true) {
  const std::string key = name.lower().to_std();
#define PYRT_HASH(SPELLING, FUNCTION) if (key == SPELLING) return FUNCTION(data);
  PYRT_HASH("md5", md5) PYRT_HASH("sha1", sha1) PYRT_HASH("sha224", sha224) PYRT_HASH("sha256", sha256) PYRT_HASH("sha384", sha384)
  PYRT_HASH("sha512", sha512) PYRT_HASH("sha3_224", sha3_224) PYRT_HASH("sha3_256", sha3_256) PYRT_HASH("sha3_384", sha3_384)
  PYRT_HASH("sha3_512", sha3_512) PYRT_HASH("shake_128", shake_128) PYRT_HASH("shake_256", shake_256) PYRT_HASH("blake2b", blake2b)
  PYRT_HASH("blake2s", blake2s) PYRT_HASH("sha-1", sha1) PYRT_HASH("sha-224", sha224) PYRT_HASH("sha-256", sha256)
  PYRT_HASH("sha-384", sha384) PYRT_HASH("sha-512", sha512) PYRT_HASH("sha3-224", sha3_224) PYRT_HASH("sha3-256", sha3_256)
  PYRT_HASH("sha3-384", sha3_384) PYRT_HASH("sha3-512", sha3_512)
#undef PYRT_HASH
  throw_value_error("unsupported hash type " + name.to_std());
}

// The digest of the rest of an open binary file.
template <class F>
Ref<Hash> file_digest(const F& file, const Str& name) {
  const Ref<Hash> hash = new_(name);
  while (true) {
    const auto chunk = file->read(Int(1 << 18));
    if (chunk.view().empty()) return hash;
    hash->update(chunk);
  }
}

namespace detail {
// HMAC (RFC 2104) with one key: feed `inner`, then finish().
struct Mac {
  Ref<Hash> inner, outer;
  Mac(const Ref<Hash>& empty, std::string_view key) : inner(empty->copy()), outer(empty->copy()) {
    const auto block = static_cast<std::size_t>(empty->block_size().to_i64());
    std::string padded(key);
    if (padded.size() > block) {
      const Ref<Hash> shorter = empty->copy();
      shorter->update(Bytes(key));
      padded = shorter->digest().view();
    }
    padded.resize(block, '\0');
    for (char& c : padded) c = static_cast<char>(c ^ 0x36);
    inner->update(Bytes(padded));
    for (char& c : padded) c = static_cast<char>(c ^ 0x36 ^ 0x5c);
    outer->update(Bytes(padded));
  }
  Mac(const Mac& other) : inner(other.inner->copy()), outer(other.outer->copy()) {}
  Bytes finish() const {
    const Ref<Hash> last = outer->copy();
    last->update(inner->digest());
    return last->digest();
  }
};
}  // namespace detail

template <class P, class S>
Bytes pbkdf2_hmac(const Str& hash_name, const P& password, const S& salt, const Int& iterations, const OptInt& dklen = None) {
  const Ref<Hash> empty = new_(hash_name);
  const detail::ByteView secret(password), grain(salt);
  if (iterations < 1) throw_value_error("iteration value must be greater than 0.");
  if (!dklen.is_none() && *dklen < 1) throw_value_error("key length must be greater than 0.");
  const detail::Mac mac(empty, *secret);
  const auto wanted = static_cast<std::size_t>((dklen.is_none() ? empty->digest_size() : *dklen).to_i64());
  std::string out;
  for (std::uint32_t block = 1; out.size() < wanted; ++block) {
    detail::Mac first(mac);
    first.inner->update(Bytes(*grain));
    std::string number;
    detail::append(number, block, true);
    first.inner->update(Bytes(number));
    Bytes turn = first.finish();
    std::string sum(turn.view());
    for (std::int64_t i = 1; i < iterations.to_i64(); ++i) {
      detail::Mac next(mac);
      next.inner->update(turn);
      turn = next.finish();
      for (std::size_t k = 0; k < sum.size(); ++k) sum[k] = static_cast<char>(sum[k] ^ turn.view()[k]);
    }
    out += sum;
  }
  out.resize(wanted);
  return Bytes(std::move(out));
}

}  // namespace hashlib
}  // namespace py
