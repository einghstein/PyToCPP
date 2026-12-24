// Python's binascii: base64, hexadecimal and crc32.  uuencode, quoted-printable
// and crc_hqx are not supported.
#pragma once

#include <array>
#include <cstdint>
#include <string>

#include "pyrt.hpp"

namespace py {
namespace binascii {

class Error : public PYRT_BASE ValueError {
 public:
  Str py_type_name() override { return "Error"; }
  std::string_view py_module() override { return "binascii"; }
};

namespace detail {
using py::detail::ByteView;

[[noreturn]] PYRT_COLD inline void fail(const std::string& message) { throw_new<Error>(Str(message)); }

// What the decoding functions take: some bytes, or a str of ASCII characters.
class Encoded {
 public:
  template <class T>
  explicit Encoded(const T& x, const char* message = "argument should be bytes, buffer or ASCII string, not '{}'")
      : store_(py::detail::byte_store(x)) {
    if (store_) {
      view_ = store_->view();
    } else {
      if constexpr (std::constructible_from<Any, const T&>)
        if (const Any any(x); any.template is<Str>()) text_ = cast<Str>(any);
      if (text_.is_none()) py::detail::wrong_bytes(message, x);
      if (!text_.isascii()) throw_value_error("string argument should contain only ASCII characters");
      view_ = text_.view();
    }
  }
  std::string_view operator*() const noexcept { return view_; }

 private:
  Ref<ByteStore> store_;
  Str text_;
  std::string_view view_;
};

inline constexpr const char* kBase64 = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";

// The value of every character of an alphabet, -1 for the others.
inline std::array<signed char, 256> values_of(std::string_view alphabet) {
  std::array<signed char, 256> values;
  values.fill(-1);
  for (std::size_t i = 0; i < alphabet.size(); ++i) values[static_cast<unsigned char>(alphabet[i])] = static_cast<signed char>(i);
  return values;
}

inline std::string to_base64(std::string_view data, std::string_view alphabet = kBase64) {
  std::string out;
  out.reserve((data.size() + 2) / 3 * 4 + 1);
  for (std::size_t i = 0; i < data.size(); i += 3) {
    const std::size_t given = std::min<std::size_t>(3, data.size() - i);
    std::uint32_t bits = 0;
    for (std::size_t k = 0; k < 3; ++k) bits = bits << 8 | (k < given ? static_cast<unsigned char>(data[i + k]) : 0u);
    for (std::size_t k = 0; k < 4; ++k) out += k <= given ? alphabet[bits >> (18 - 6 * k) & 63] : '=';
  }
  return out;
}

// The same steps as binascii.a2b_base64, so that bad input gives the same error.
inline std::string from_base64(std::string_view text, bool strict) {
  static const std::array<signed char, 256> values = values_of(kBase64);
  std::string out;
  out.reserve(text.size() / 4 * 3 + 3);
  int place = 0, pads = 0;
  unsigned left = 0;
  bool padding = false;
  if (strict && !text.empty() && text[0] == '=') fail("Leading padding not allowed");
  for (std::size_t i = 0; i < text.size(); ++i) {
    if (text[i] == '=') {
      padding = true;
      if (strict && place == 0) fail("Excess padding not allowed");
      if (strict && place == 1) break;
      if (place >= 2) ++pads;
      if (strict && place + pads > 4) fail("Excess padding not allowed");
      continue;
    }
    const signed char value = values[static_cast<unsigned char>(text[i])];
    if (value < 0) {
      if (strict) fail("Only base64 data is allowed");
      continue;
    }
    if (strict && padding) fail(place + pads == 4 ? "Excess data after padding" : "Discontinuous padding not allowed");
    pads = 0;
    const auto bits = static_cast<unsigned>(value);
    if (place > 0) out += static_cast<char>(left << (2 * place) | bits >> (6 - 2 * place));
    left = bits & (0x3fu >> (2 * place));
    place = (place + 1) % 4;
  }
  if (place == 1)
    fail("Invalid base64-encoded string: number of data characters (" + std::to_string(out.size() / 3 * 4 + 1) +
         ") cannot be 1 more than a multiple of 4");
  if (place != 0 && place + pads < 4) fail("Incorrect padding");
  return out;
}
inline std::string from_hex(std::string_view text) {
  static const std::array<signed char, 256> digits = [] {
    auto values = values_of("0123456789abcdef");
    for (int i = 10; i < 16; ++i) values[static_cast<std::size_t>('A' + i - 10)] = static_cast<signed char>(i);
    return values;
  }();
  if (text.size() % 2) fail("Odd-length string");
  std::string out;
  for (std::size_t i = 0; i < text.size(); i += 2) {
    const int high = digits[static_cast<unsigned char>(text[i])], low = digits[static_cast<unsigned char>(text[i + 1])];
    if (high < 0 || low < 0) fail("Non-hexadecimal digit found");
    out += static_cast<char>(high << 4 | low);
  }
  return out;
}
}  // namespace detail

template <class B>
Bytes b2a_base64(const B& data, bool newline = true) {
  return Bytes(detail::to_base64(*detail::ByteView(data)) + (newline ? "\n" : ""));
}
template <class T>
Bytes a2b_base64(const T& text, bool strict_mode = false) {
  return Bytes(detail::from_base64(*detail::Encoded(text), strict_mode));
}
template <class B>
Bytes hexlify(const B& data) {
  return Bytes(Bytes(*detail::ByteView(data)).hex().view());
}
template <class B, class S>
Bytes hexlify(const B& data, const S& sep, const Int& bytes_per_sep = 1) {
  return Bytes(Bytes(*detail::ByteView(data)).hex(sep, bytes_per_sep).view());
}
template <class T>
Bytes unhexlify(const T& text) {
  return Bytes(detail::from_hex(*detail::Encoded(text)));
}
template <class B>
Int crc32(const B& data, const Int& crc = 0) {
  static const auto table = [] {
    std::array<std::array<std::uint32_t, 256>, 8> t;
    for (std::uint32_t i = 0; i < 256; ++i) {
      std::uint32_t c = i;
      for (int bit = 0; bit < 8; ++bit) c = c & 1 ? c >> 1 ^ 0xEDB88320u : c >> 1;
      t[0][i] = c;
    }
    for (std::size_t k = 1; k < 8; ++k)
      for (std::uint32_t i = 0; i < 256; ++i) t[k][i] = t[k - 1][i] >> 8 ^ t[0][t[k - 1][i] & 255];
    return t;
  }();
  const detail::ByteView view(data);
  const auto* p = reinterpret_cast<const unsigned char*>((*view).data());
  std::size_t n = (*view).size();
  std::uint32_t c = ~static_cast<std::uint32_t>((crc & 0xFFFFFFFF).to_i64());
  for (; n >= 8; n -= 8, p += 8) {
    c ^= static_cast<std::uint32_t>(p[0]) | static_cast<std::uint32_t>(p[1]) << 8 | static_cast<std::uint32_t>(p[2]) << 16 |
         static_cast<std::uint32_t>(p[3]) << 24;
    c = table[7][c & 255] ^ table[6][c >> 8 & 255] ^ table[5][c >> 16 & 255] ^ table[4][c >> 24] ^ table[3][p[4]] ^ table[2][p[5]] ^
        table[1][p[6]] ^ table[0][p[7]];
  }
  for (; n > 0; --n, ++p) c = c >> 8 ^ table[0][(c ^ *p) & 255];
  return static_cast<std::int64_t>(~c);
}

}  // namespace binascii
}  // namespace py
