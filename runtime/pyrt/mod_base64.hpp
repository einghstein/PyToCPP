// Python's base64: base 64, 32, 16 and 85, with the errors of CPython's module.
#pragma once

#include "mod_binascii.hpp"

namespace py {
namespace base64 {
namespace detail {
using binascii::detail::fail;
using binascii::detail::values_of;
using py::detail::ByteView;

inline constexpr const char* kWrongText = "argument should be a bytes-like object or ASCII string, not '{}'";
class Encoded : public binascii::detail::Encoded {
 public:
  template <class T>
  explicit Encoded(const T& x) : binascii::detail::Encoded(x, kWrongText) {}
};

// The two characters that replace + and /.
template <class A>
void check_altchars(const A& altchars, std::size_t size) {
  if (size != 2) throw_error<AssertionError>(repr(altchars).view());
}

inline constexpr std::string_view kBase32 = "ABCDEFGHIJKLMNOPQRSTUVWXYZ234567", kBase32Hex = "0123456789ABCDEFGHIJKLMNOPQRSTUV";
inline std::string to_base32(std::string_view data, std::string_view alphabet) {
  static constexpr std::size_t kUsed[] = {0, 2, 4, 5, 7, 8};
  std::string out;
  for (std::size_t i = 0; i < data.size(); i += 5) {
    const std::size_t given = std::min<std::size_t>(5, data.size() - i);
    std::uint64_t bits = 0;
    for (std::size_t k = 0; k < 5; ++k) bits = bits << 8 | (k < given ? static_cast<unsigned char>(data[i + k]) : 0u);
    for (std::size_t k = 0; k < 8; ++k) out += k < kUsed[given] ? alphabet[bits >> (35 - 5 * k) & 31] : '=';
  }
  return out;
}
inline std::string from_base32(std::string text, std::string_view alphabet, bool casefold) {
  if (text.size() % 8) fail("Incorrect padding");
  if (casefold)
    for (char& c : text) c = c >= 'a' && c <= 'z' ? static_cast<char>(c - 32) : c;
  const auto values = values_of(alphabet);
  const std::size_t used = text.find_last_not_of('=') + 1, pads = text.size() - used;  // npos + 1 is 0
  std::string out;
  for (std::size_t i = 0; i < used; i += 8) {
    const std::size_t given = std::min<std::size_t>(8, used - i);
    std::uint64_t bits = 0;
    for (std::size_t k = 0; k < given; ++k) {
      const signed char value = values[static_cast<unsigned char>(text[i + k])];
      if (value < 0) fail("Non-base32 digit found");
      bits = bits << 5 | static_cast<std::uint64_t>(value);
    }
    bits <<= 5 * (8 - given);
    for (int k = 4; k >= 0; --k) out += static_cast<char>(bits >> (8 * k));
  }
  if (pads != 0 && pads != 1 && pads != 3 && pads != 4 && pads != 6) fail("Incorrect padding");
  if (pads && !out.empty()) out.resize(out.size() - 5 + (43 - 5 * pads) / 8);
  return out;
}

inline constexpr std::string_view kBase85 =
    "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz!#$%&()*+-;<=>?@^_`{|}~";
inline constexpr std::string_view kZ85 = "0123456789abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ.-:+=^!/*?&<>()[]{}@%$#";
inline std::uint32_t four_bytes(std::string_view data, std::size_t at) {
  std::uint32_t word = 0;
  for (std::size_t k = 0; k < 4; ++k) word = word << 8 | (at + k < data.size() ? static_cast<unsigned char>(data[at + k]) : 0u);
  return word;
}
inline void add_four(std::string& out, std::uint64_t word) {
  for (int k = 3; k >= 0; --k) out += static_cast<char>(word >> (8 * k));
}
inline std::string five_digits(std::uint32_t word, std::string_view alphabet) {
  std::string digits(5, ' ');
  for (std::size_t k = 5; k-- > 0; word /= 85) digits[k] = alphabet[word % 85];
  return digits;
}
inline std::string to_base85(std::string_view data, std::string_view alphabet, bool pad) {
  std::string out;
  for (std::size_t i = 0; i < data.size(); i += 4) out += five_digits(four_bytes(data, i), alphabet);
  if (!pad) out.resize(out.size() - (4 - data.size() % 4) % 4);
  return out;
}
inline std::string from_base85(std::string text, std::string_view alphabet, const std::string& name) {
  const auto values = values_of(alphabet);
  const std::size_t missing = (5 - text.size() % 5) % 5;
  text.append(missing, alphabet[84]);
  std::string out;
  for (std::size_t i = 0; i < text.size(); i += 5) {
    std::uint64_t word = 0;
    for (std::size_t k = 0; k < 5; ++k) {
      const signed char value = values[static_cast<unsigned char>(text[i + k])];
      if (value < 0) throw_value_error("bad " + name + " character at position " + std::to_string(i + k));
      word = word * 85 + static_cast<std::uint64_t>(value);
    }
    if (word >> 32) throw_value_error(name + " overflow in hunk starting at byte " + std::to_string(i));
    add_four(out, word);
  }
  out.resize(out.size() - missing);
  return out;
}
// The older functions check their argument themselves.
template <class B>
std::string legacy(const B& x) {
  const Ref<ByteStore> store(py::detail::byte_store(x));
  if (!store) py::detail::wrong_bytes("expected bytes-like object, not {}", x);
  return store->data;
}
}  // namespace detail
inline constexpr const char* kNeeded = "memoryview: a bytes-like object is required, not '{}'";

template <class B, class A = NoneType>
Bytes b64encode(const B& s, const A& altchars = {}) {
  const detail::ByteView view(s);
  std::string out = binascii::detail::to_base64(*view);
  if (!is_none(altchars)) {
    const detail::ByteView two(altchars);
    detail::check_altchars(altchars, (*two).size());
    for (char& c : out) c = c == '+' ? (*two)[0] : c == '/' ? (*two)[1] : c;
  }
  return Bytes(std::move(out));
}
template <class T, class A = NoneType>
Bytes b64decode(const T& s, const A& altchars = {}, bool validate = false) {
  const detail::Encoded text(s);
  if (is_none(altchars)) return Bytes(binascii::detail::from_base64(*text, validate));
  const detail::Encoded two(altchars);
  detail::check_altchars(Bytes(*two), (*two).size());
  std::string plain(*text);
  for (char& c : plain) c = c == (*two)[1] ? '/' : c == (*two)[0] ? '+' : c;
  return Bytes(binascii::detail::from_base64(plain, validate));
}
template <class B>
Bytes standard_b64encode(const B& s) { return b64encode(s); }
template <class T>
Bytes standard_b64decode(const T& s) { return b64decode(s); }
template <class B>
Bytes urlsafe_b64encode(const B& s) { return b64encode(s, Bytes("-_")); }
template <class T>
Bytes urlsafe_b64decode(const T& s) { return b64decode(s, Bytes("-_")); }

template <class B>
Bytes b32encode(const B& s) { return Bytes(detail::to_base32(*detail::ByteView(s, kNeeded), detail::kBase32)); }
template <class B>
Bytes b32hexencode(const B& s) { return Bytes(detail::to_base32(*detail::ByteView(s, kNeeded), detail::kBase32Hex)); }
template <class T, class M = NoneType>
Bytes b32decode(const T& s, bool casefold = false, const M& map01 = {}) {
  std::string text(*detail::Encoded(s));
  if (!is_none(map01)) {
    if (text.size() % 8) detail::fail("Incorrect padding");
    const detail::Encoded one(map01);
    if ((*one).size() != 1) throw_error<AssertionError>(repr(Bytes(*one)).view());
    for (char& c : text) c = c == '0' ? 'O' : c == '1' ? (*one)[0] : c;
  }
  return Bytes(detail::from_base32(std::move(text), detail::kBase32, casefold));
}
template <class T>
Bytes b32hexdecode(const T& s, bool casefold = false) {
  return Bytes(detail::from_base32(std::string(*detail::Encoded(s)), detail::kBase32Hex, casefold));
}

template <class B>
Bytes b16encode(const B& s) { return binascii::hexlify(s).upper(); }
template <class T>
Bytes b16decode(const T& s, bool casefold = false) {
  const detail::Encoded text(s);
  for (const char c : *text)
    if (!((c >= '0' && c <= '9') || (c >= 'A' && c <= 'F') || (casefold && c >= 'a' && c <= 'f'))) detail::fail("Non-base16 digit found");
  return Bytes(binascii::detail::from_hex(*text));
}

template <class B>
Bytes b85encode(const B& b, bool pad = false) {
  return Bytes(detail::to_base85(*detail::ByteView(b, kNeeded), detail::kBase85, pad));
}
template <class T>
Bytes b85decode(const T& b) { return Bytes(detail::from_base85(std::string(*detail::Encoded(b)), detail::kBase85, "base85")); }
template <class B>
Bytes z85encode(const B& s) {
  return Bytes(detail::to_base85(*detail::ByteView(s, kNeeded), detail::kZ85, false));
}
template <class T>
Bytes z85decode(const T& s) { return Bytes(detail::from_base85(std::string(*detail::Encoded(s)), detail::kZ85, "z85")); }

template <class B>
Bytes a85encode(const B& b, bool foldspaces = false, const Int& wrapcol = 0, bool pad = false, bool adobe = false) {
  const detail::ByteView view(b, kNeeded);
  const std::string_view data = *view;
  static const std::string alphabet = [] {
    std::string s;
    for (char c = 33; c < 118; ++c) s += c;
    return s;
  }();
  std::string out = adobe ? "<~" : "";
  for (std::size_t i = 0; i < data.size(); i += 4) {
    const std::uint32_t word = detail::four_bytes(data, i);
    const std::size_t missing = i + 4 > data.size() && !pad ? i + 4 - data.size() : 0;
    if (word == 0 && !missing) out += 'z';
    else if (foldspaces && word == 0x20202020) out += "y";
    else out += detail::five_digits(word, alphabet).substr(0, 5 - missing);
  }
  if (wrapcol != 0) {
    const auto width = static_cast<std::size_t>(max(Int(adobe ? 2 : 1), wrapcol).to_i64());
    std::string lines;
    for (std::size_t i = 0; i < out.size(); i += width) lines += (i ? "\n" : "") + out.substr(i, width);
    if (adobe && (out.size() - 1) % width + 1 + 2 > width) lines += '\n';
    out = std::move(lines);
  }
  return Bytes(adobe ? out + "~>" : out);
}
template <class T>
Bytes a85decode(const T& b, bool foldspaces, bool adobe, const auto& ignorechars) {
  std::string text(*detail::Encoded(b));
  const std::string ignored(*detail::ByteView(ignorechars));
  if (adobe) {
    if (!text.ends_with("~>")) throw_value_error("Ascii85 encoded byte sequences must end with b'~>'");
    text = text.starts_with("<~") ? text.substr(2, text.size() < 4 ? 0 : text.size() - 4) : text.substr(0, text.size() - 2);
  }
  text += "uuuu";
  std::string out;
  std::uint64_t word = 0;
  std::size_t digits = 0;
  for (const char c : text) {
    if (c >= '!' && c <= 'u') {
      word = word * 85 + static_cast<std::uint64_t>(c - 33);
      if (++digits < 5) continue;
      if (word >> 32) throw_value_error("Ascii85 overflow");
      detail::add_four(out, word);
      word = digits = 0;
    } else if (c == 'z' || (foldspaces && c == 'y')) {
      if (digits) throw_value_error(std::string(1, c) + " inside Ascii85 5-tuple");
      out.append(4, c == 'z' ? '\0' : ' ');
    } else if (ignored.find(c) == std::string::npos) {
      throw_value_error("Non-Ascii85 digit found: " + Str::from_code_point(static_cast<unsigned char>(c)).to_std());
    }
  }
  const std::size_t missing = 4 - digits;
  out.resize(out.size() - std::min(out.size(), missing));
  return Bytes(std::move(out));
}
template <class T>
Bytes a85decode(const T& b, bool foldspaces = false, bool adobe = false) {
  return a85decode(b, foldspaces, adobe, Bytes(" \t\n\r\v"));
}

template <class B>
Bytes encodebytes(const B& s) {
  const std::string data = detail::legacy(s);
  std::string out;
  for (std::size_t i = 0; i < data.size(); i += 57) out += binascii::detail::to_base64(std::string_view(data).substr(i, 57)) + "\n";
  return Bytes(std::move(out));
}
template <class B>
Bytes decodebytes(const B& s) { return Bytes(binascii::detail::from_base64(detail::legacy(s), false)); }

}  // namespace base64
}  // namespace py
