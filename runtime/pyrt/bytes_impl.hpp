// Bytes and ByteArray: text encodings, methods, conversions and the dynamic protocol.
#pragma once

#include "bytes.hpp"
#include "builtins.hpp"
#include "format_impl.hpp"

namespace py {

namespace detail {

// ---- Arguments ----------------------------------------------------------------------------
template <class T>
std::string any_type_name(const T& x) {
  if constexpr (std::constructible_from<Any, const T&>) return type_name_std(Any(x));
  else return "generator";
}
template <class T>
MemoryViewObj* memory_view(const T& x) noexcept {
  if constexpr (std::same_as<T, MemoryView>) return x.get();
  else if constexpr (std::same_as<T, Any>) return dynamic_cast<MemoryViewObj*>(x.object());
  else return nullptr;
}
// The bytes behind x, or null if x is something else.  For a memoryview: a copy to read.
template <class T>
Ref<ByteStore> byte_store(const T& x) {
  if constexpr (ByteHandle<T>) return Ref<ByteStore>(x.get());
  else if constexpr (std::same_as<T, Any>)
    if (auto* store = dynamic_cast<ByteStore*>(x.object())) return Ref<ByteStore>(store);
  if (const MemoryViewObj* view = memory_view(x)) return Ref<ByteStore>(new BytesObj(std::string(view->view())));
  return {};
}
// `message` with the type of x in place of {}.
template <class T>
[[noreturn]] PYRT_COLD void wrong_bytes(std::string message, const T& x) {
  const std::size_t at = message.find("{}");
  throw_type_error(at == message.npos ? message : message.replace(at, 2, any_type_name(x)));
}
inline constexpr const char* kBytesNeeded = "a bytes-like object is required, not '{}'";
inline constexpr const char* kNeedleNeeded = "argument should be integer or bytes-like object, not '{}'";

// An argument that must be bytes, a bytearray or a memoryview.
class ByteView {
 public:
  template <class T>
  explicit ByteView(const T& x, const char* message = kBytesNeeded) {
    if (const MemoryViewObj* view = memory_view(x)) {              // no copy
      store_ = view->owner();
      view_ = view->view();
      return;
    }
    store_ = byte_store(x);
    if (!store_) wrong_bytes(message, x);
    view_ = store_->view();
  }
  std::string_view operator*() const noexcept { return view_; }
  const Ref<ByteStore>& store() const noexcept { return store_; }   // keeps the bytes alive

 private:
  Ref<ByteStore> store_;
  std::string_view view_;
};

// An argument that is written to: a bytearray, or a memoryview of one.
class ByteTarget {
 public:
  template <class T>
  ByteTarget(const T& x, const char* message) : store_(memory_view(x) ? memory_view(x)->owner() : byte_store(x)) {
    auto* target = dynamic_cast<ByteArrayObj*>(store_.get());
    const MemoryViewObj* view = memory_view(x);
    if (!target) wrong_bytes(message, x);
    if (view) view->view();                                       // must lie in one piece
    data_ = target->data.data() + (view ? view->start() : 0);
    size_ = view ? static_cast<std::size_t>(view->size()) : target->data.size();
  }
  char* data() const noexcept { return data_; }
  std::size_t size() const noexcept { return size_; }

 private:
  Ref<ByteStore> store_;
  char* data_;
  std::size_t size_;
};

template <class T>
char byte_value(const T& x, const char* message = "byte must be in range(0, 256)") {
  Int v;
  if constexpr (IntLike<T>) v = Int(x);
  else v = to_index(Any(x));
  if (v < 0 || v > 255) [[unlikely]] throw_value_error(message);
  return static_cast<char>(v.to_i64());
}
template <class T>
bool is_integer_value(const T& x) {
  if constexpr (IntLike<T>) return true;
  else if constexpr (std::same_as<T, Any>) return is_integer(x);
  else return false;
}

// What find(), count() and `in` look for: a byte given as a number, or some bytes.
class ByteNeedle {
 public:
  template <class T>
  explicit ByteNeedle(const T& x, const char* message = kNeedleNeeded) {
    if (is_integer_value(x)) {
      if constexpr (IntLike<T> || std::same_as<T, Any>) byte_ = byte_value(x);
      view_ = {&byte_, 1};
    } else {
      store_ = byte_store(x);
      if (!store_) wrong_bytes(message, x);
      view_ = store_->view();
    }
  }
  ByteNeedle(const ByteNeedle&) = delete;
  std::string_view operator*() const noexcept { return view_; }

 private:
  Ref<ByteStore> store_;
  std::string_view view_;
  char byte_ = 0;
};

// The bytes of v[start:end].  Not valid when start lies beyond the end, where not even b"" is found.
inline Window byte_window(std::string_view v, const OptInt& start, const OptInt& end) {
  if (start.is_none() && end.is_none()) return {v, 0, true};
  const auto n = static_cast<std::int64_t>(v.size());
  const auto position = [&](const OptInt& x, std::int64_t fallback) {
    if (x.is_none()) return fallback;
    const std::int64_t i = clamp_i64(*x);
    return i < 0 ? std::max<std::int64_t>(i + n, 0) : i;
  };
  const std::int64_t a = position(start, 0), z = std::min(position(end, n), n);
  if (a > z) return {{}, 0, false};
  return {v.substr(static_cast<std::size_t>(a), static_cast<std::size_t>(z - a)), static_cast<std::size_t>(a), true};
}

// ---- ASCII --------------------------------------------------------------------------------------
inline bool byte_lower(char c) { return c >= 'a' && c <= 'z'; }
inline bool byte_upper(char c) { return c >= 'A' && c <= 'Z'; }
inline bool byte_alpha(char c) { return byte_lower(c) || byte_upper(c); }
inline bool byte_digit(char c) { return c >= '0' && c <= '9'; }
inline bool byte_space(char c) { return c == ' ' || (c >= '\t' && c <= '\r'); }
template <class F>
std::string map_bytes(std::string_view v, F f) {
  std::string out(v);
  for (char& c : out) c = f(c);
  return out;
}

inline void append_byte_repr(std::string& out, std::string_view v, bool array) {
  const char quote = v.find('\'') != v.npos && v.find('"') == v.npos ? '"' : '\'';
  out += 'b';
  out += quote;
  for (const char c : v) {
    if (c == '\\' || (array ? c == '\'' : c == quote)) (out += '\\') += c;
    else if (c == '\t') out += "\\t";
    else if (c == '\n') out += "\\n";
    else if (c == '\r') out += "\\r";
    else if (c >= ' ' && c < 0x7F) out += c;
    else {
      constexpr const char* kDigits = "0123456789abcdef";
      const auto u = static_cast<unsigned char>(c);
      ((out += "\\x") += kDigits[u >> 4]) += kDigits[u & 15];
    }
  }
  out += quote;
}
inline std::string byte_repr(std::string_view v) {
  std::string out;
  append_byte_repr(out, v, false);
  return out;
}

// Appends the bytes of a tuple, list, generator... of integers.
template <class X>
void append_byte_values(std::string& out, const X& items, const char* message) {
  if constexpr (requires { { items.size() } -> std::convertible_to<std::int64_t>; } && Handle<X>)
    if (items.get()) out.reserve(out.size() + static_cast<std::size_t>(items.size()));
  if constexpr (requires { std::tuple_size<X>::value; }) {
    [&]<std::size_t... I>(std::index_sequence<I...>) {
      ((out += byte_value(get<I>(items), message)), ...);
    }(std::make_index_sequence<std::tuple_size_v<X>>());
  } else {
    for (const auto& item : items) out += byte_value(item, message);
  }
}

// The contents of bytes(x) or bytearray(x).
template <class T>
std::string bytes_from(const T& x, bool array, bool sizes = true) {
  const std::string name = array ? "bytearray" : "bytes";
  const char* const range = array ? "byte must be in range(0, 256)" : "bytes must be in range(0, 256)";
  const auto cannot = [&] { throw_type_error("cannot convert '" + any_type_name(x) + "' object to " + name); };
  if (const MemoryViewObj* view = memory_view(x)) return view->copy();
  if (const Ref<ByteStore> store = byte_store(x)) return store->data;
  if constexpr (NoneLike<T>) {
    cannot();
  } else if constexpr (StrLike<T>) {
    if (is_none(x) || !sizes) cannot();
    throw_type_error("string argument without an encoding");
  } else if constexpr (IntLike<T>) {
    if (!sizes) cannot();
    const Int n(x);
    if (n < 0) throw_value_error("negative count");
    if (!n.fits_i64()) throw_overflow_error("cannot fit 'int' into an index-sized integer");
    if (n > (std::int64_t{1} << 40)) throw_new<MemoryError>();
    return std::string(static_cast<std::size_t>(n.to_i64()), '\0');
  } else if constexpr (std::same_as<T, Any>) {
    if (is_integer(x)) return bytes_from(x.as_int(), array, sizes);
    if (Int size; sizes && x.object() && x.object()->py_index(size)) return bytes_from(size, array, sizes);
    if (x.is_str()) return bytes_from(x.as_str(), array, sizes);
    if (!x.object()) cannot();
    if (Any made; x.object()->py_bytes(made)) return std::string(*ByteView(made, "__bytes__ returned non-bytes (type {})"));
    std::string out;
    append_byte_values(out, x, range);
    return out;
  } else if constexpr (requires { x->__bytes__(); }) {
    return std::string(*ByteView(x->__bytes__(), "__bytes__ returned non-bytes (type {})"));
  } else if constexpr (Iterable<const T> || requires { std::tuple_size<T>::value; }) {
    if constexpr (Nullable<T>)
      if (is_none(x)) cannot();
    if constexpr (requires(Int& size) { x->py_index(size); })
      if (Int size; sizes && x->py_index(size)) return bytes_from(size, array, sizes);
    std::string out;
    append_byte_values(out, x, range);
    return out;
  } else {
    if constexpr (std::constructible_from<Any, const T&> && !Number<T> && !NoneLike<T>) return bytes_from(Any(x), array, sizes);
    else cannot();
  }
  return {};
}

// ---- Text encodings -------------------------------------------------------------------------------
enum class OnError { Strict, Ignore, Replace, Backslash, XmlReference, SurrogateEscape };
inline OnError find_error_handler(const Str& name) {
  static constexpr std::pair<std::string_view, OnError> kHandlers[] = {
      {"strict", OnError::Strict}, {"ignore", OnError::Ignore}, {"replace", OnError::Replace},
      {"backslashreplace", OnError::Backslash}, {"xmlcharrefreplace", OnError::XmlReference},
      {"surrogateescape", OnError::SurrogateEscape}};
  if (name.is_none()) return OnError::Strict;
  for (const auto& [n, handler] : kHandlers)
    if (name.view() == n) return handler;
  if (name.view() == "surrogatepass" || name.view() == "namereplace")
    throw_error<LookupError>("error handler '" + name.to_std() + "' is not supported by PyToCPP");
  throw_error<LookupError>("unknown error handler name '" + name.to_std() + "'");
}
inline const char* codec_name(Codec codec) {
  switch (codec) {
    case Codec::Utf8:
    case Codec::Utf8Sig: return "utf-8";
    case Codec::Ascii: return "ascii";
    case Codec::Latin1: return "latin-1";
    case Codec::Cp1252: return "charmap";
    case Codec::Utf16: return "utf-16";
    case Codec::Utf16LE: return "utf-16-le";
    case Codec::Utf16BE: return "utf-16-be";
    case Codec::Utf32: return "utf-32";
    case Codec::Utf32LE: return "utf-32-le";
    case Codec::Utf32BE: break;
  }
  return "utf-32-be";
}
// Windows-1252: Latin-1, but with other characters at 0x80 to 0x9F.  0: this byte means nothing.
inline constexpr char32_t kCp1252[32] = {
    0x20ac, 0, 0x201a, 0x192, 0x201e, 0x2026, 0x2020, 0x2021, 0x2c6, 0x2030, 0x160, 0x2039, 0x152, 0, 0x17d, 0,
    0, 0x2018, 0x2019, 0x201c, 0x201d, 0x2022, 0x2013, 0x2014, 0x2dc, 0x2122, 0x161, 0x203a, 0x153, 0, 0x17e, 0x178};
inline bool wide(Codec codec) { return codec >= Codec::Utf16; }

// Adds one character to encoded text; false if this encoding has no such character.
inline bool encode_char(std::string& out, char32_t c, Codec codec) {
  const auto put = [&](char32_t unit, int bytes, bool big) {
    for (int i = 0; i < bytes; ++i) out += static_cast<char>(unit >> 8 * (big ? bytes - 1 - i : i));
  };
  if (codec == Codec::Ascii || codec == Codec::Latin1) {
    if (c >= (codec == Codec::Ascii ? 0x80u : 0x100u)) return false;
    out += static_cast<char>(c);
    return true;
  }
  if (codec == Codec::Cp1252) {
    if (c >= 0x80 && c < 0xA0) return false;
    if (c >= 0x100) {
      const auto* const at = std::find(std::begin(kCp1252), std::end(kCp1252), c);
      if (at == std::end(kCp1252)) return false;
      c = static_cast<char32_t>(0x80 + (at - kCp1252));
    }
    out += static_cast<char>(c);
    return true;
  }
  if (c >= 0xD800 && c < 0xE000) return false;
  switch (codec) {
    case Codec::Utf16:
    case Codec::Utf16LE:
    case Codec::Utf16BE: {
      const bool big = codec == Codec::Utf16BE;
      if (c >= 0x10000) {
        put(0xD800 + ((c - 0x10000) >> 10), 2, big);
        put(0xDC00 + ((c - 0x10000) & 0x3FF), 2, big);
      } else {
        put(c, 2, big);
      }
      return true;
    }
    case Codec::Utf32:
    case Codec::Utf32LE:
    case Codec::Utf32BE: put(c, 4, codec == Codec::Utf32BE); return true;
    default: break;
  }
  utf8_append(out, c);
  return true;
}

// A decoder's complaint: `size` bytes from `at` do not make sense.
struct BadBytes {
  std::size_t size = 0;  // 0: all is well
  const char* reason = nullptr;
};
// Checks the UTF-8 character at v[i]; `width` becomes its length.
inline BadBytes check_utf8(std::string_view v, std::size_t i, std::size_t& width) {
  const auto lead = static_cast<unsigned char>(v[i]);
  if (lead < 0x80) return width = 1, BadBytes{};
  if (lead < 0xC2 || lead > 0xF4) return {1, "invalid start byte"};
  width = lead >= 0xF0 ? 4 : lead >= 0xE0 ? 3 : 2;
  for (std::size_t k = 1; k < width; ++k) {
    if (i + k == v.size()) return {k, "unexpected end of data"};
    const auto next = static_cast<unsigned char>(v[i + k]);
    const unsigned low = k > 1 ? 0x80 : lead == 0xE0 ? 0xA0 : lead == 0xF0 ? 0x90 : 0x80;
    const unsigned high = k > 1 ? 0xBF : lead == 0xED ? 0x9F : lead == 0xF4 ? 0x8F : 0xBF;
    if (next < low || next > high) return {k, "invalid continuation byte"};
  }
  return {};
}
inline char32_t read_unit(std::string_view v, std::size_t i, std::size_t bytes, bool big) {
  char32_t unit = 0;
  for (std::size_t k = 0; k < bytes; ++k)
    unit |= static_cast<char32_t>(static_cast<unsigned char>(v[i + (big ? bytes - 1 - k : k)])) << 8 * k;
  return unit;
}
// The UTF-16 or UTF-32 character at v[i].
inline BadBytes read_wide(std::string_view v, std::size_t i, Codec codec, char32_t& c, std::size_t& width) {
  const std::size_t left = v.size() - i;
  if (codec >= Codec::Utf32) {
    if (left < 4) return {left, "truncated data"};
    c = read_unit(v, i, width = 4, codec == Codec::Utf32BE);
    if (c > 0x10FFFF) return {4, "code point not in range(0x110000)"};
    if (c >= 0xD800 && c < 0xE000) return {4, "code point in surrogate code point range(0xd800, 0xe000)"};
    return {};
  }
  if (left < 2) return {left, "truncated data"};
  const bool big = codec == Codec::Utf16BE;
  c = read_unit(v, i, width = 2, big);
  if (c < 0xD800 || c >= 0xE000) return {};
  if (c >= 0xDC00) return {2, "illegal encoding"};
  if (left < 4) return {left, "unexpected end of data"};
  const char32_t low = read_unit(v, i + 2, 2, big);
  if (low < 0xDC00 || low >= 0xE000) return {2, "illegal UTF-16 surrogate"};
  c = 0x10000 + ((c - 0xD800) << 10) + (low - 0xDC00);
  width = 4;
  return {};
}

[[noreturn]] PYRT_COLD inline void bad_bytes(Codec codec, std::string_view all, std::size_t at, const BadBytes& bad) {
  throw_new<UnicodeDecodeError>(Str(codec_name(codec)), Bytes(all), Int(at), Int(at + bad.size), Str(bad.reason));
}
// What an error handler puts in the place of bytes that cannot be decoded.
PYRT_COLD inline void replace_bad_bytes(std::string& out, Codec codec, std::string_view all, std::size_t at,
                                        const BadBytes& bad, const Str& errors) {
  const OnError handler = find_error_handler(errors);
  if (handler == OnError::Strict) bad_bytes(codec, all, at, bad);
  if (handler == OnError::Replace) utf8_append(out, 0xFFFD);
  if (handler == OnError::XmlReference) throw_type_error("don't know how to handle UnicodeDecodeError in error callback");
  if (handler != OnError::Backslash && handler != OnError::SurrogateEscape) return;
  for (std::size_t k = 0; k < bad.size; ++k) {
    const auto byte = static_cast<unsigned char>(all[at + k]);
    if (handler == OnError::Backslash) {
      char text[8];
      std::snprintf(text, sizeof text, "\\x%02x", byte);
      out += text;
    } else {
      if (byte < 0x80) bad_bytes(codec, all, at, bad);
      utf8_append(out, 0xDC00 + byte);
    }
  }
}

}  // namespace detail

inline Codec find_codec(const Str& encoding) {
  if (encoding.is_none()) return Codec::Utf8;
  std::string key;  // "UTF-8", "utf_8" and "utf 8" are the same
  for (const char c : encoding.view()) {
    if (std::isalnum(static_cast<unsigned char>(c))) key += detail::ascii_lower(c);
    else if (!key.empty() && key.back() != '_') key += '_';
  }
  static constexpr std::pair<std::string_view, Codec> kNames[] = {
      {"utf_8", Codec::Utf8}, {"utf8", Codec::Utf8}, {"u8", Codec::Utf8}, {"utf", Codec::Utf8}, {"cp65001", Codec::Utf8},
      {"utf_8_sig", Codec::Utf8Sig}, {"utf8_sig", Codec::Utf8Sig},
      {"ascii", Codec::Ascii}, {"us_ascii", Codec::Ascii}, {"646", Codec::Ascii},
      {"latin_1", Codec::Latin1}, {"latin1", Codec::Latin1}, {"latin", Codec::Latin1}, {"l1", Codec::Latin1},
      {"iso_8859_1", Codec::Latin1}, {"iso8859_1", Codec::Latin1}, {"8859", Codec::Latin1}, {"cp819", Codec::Latin1},
      {"cp1252", Codec::Cp1252}, {"windows_1252", Codec::Cp1252}, {"1252", Codec::Cp1252},
      {"utf_16", Codec::Utf16}, {"utf16", Codec::Utf16}, {"u16", Codec::Utf16},
      {"utf_16_le", Codec::Utf16LE}, {"utf_16le", Codec::Utf16LE}, {"utf_16_be", Codec::Utf16BE}, {"utf_16be", Codec::Utf16BE},
      {"utf_32", Codec::Utf32}, {"utf32", Codec::Utf32}, {"u32", Codec::Utf32},
      {"utf_32_le", Codec::Utf32LE}, {"utf_32le", Codec::Utf32LE}, {"utf_32_be", Codec::Utf32BE}, {"utf_32be", Codec::Utf32BE}};
  for (const auto& [name, codec] : kNames)
    if (name == key) return codec;
  throw_error<LookupError>("encoding " + encoding.quoted().to_std() + " is not supported by PyToCPP "
                           "(use utf-8, ascii, latin-1, cp1252, utf-16 or utf-32)");
}

inline std::string encode_text(const Str& text, Codec codec, const Str& errors) {
  const std::string_view v = text.view();
  std::string out;
  if (codec == Codec::Utf8Sig) out = "\xEF\xBB\xBF";
  if (codec == Codec::Utf16) out = "\xFF\xFE";
  if (codec == Codec::Utf32) out = std::string("\xFF\xFE\0\0", 4);
  if (!detail::wide(codec) && text.isascii()) return out += v;
  if (codec == Codec::Utf8 && v.find('\xED') == v.npos) return std::string(v);  // no lone surrogates
  std::int64_t position = 0;
  for (const char *p = v.data(), *end = p + v.size(); p != end; ++position) {
    const char* const from = p;
    const char32_t c = utf8_decode(p);
    if (detail::encode_char(out, c, codec)) continue;
    const auto handler = detail::find_error_handler(errors);
    if (handler == detail::OnError::SurrogateEscape && c >= 0xDC80 && c < 0xDD00 && !detail::wide(codec)) {
      out += static_cast<char>(c - 0xDC00);
      continue;
    }
    if (handler == detail::OnError::Strict || handler == detail::OnError::SurrogateEscape) {
      std::int64_t stop = position + 1;  // the error names all such characters in a row
      std::string scratch;
      for (const char* q = p; q != end && !detail::encode_char(scratch, utf8_decode(q), codec); ++stop) {}
      throw_new<UnicodeEncodeError>(Str(detail::codec_name(codec)), text, Int(position), Int(stop),
                                    Str(codec == Codec::Ascii    ? "ordinal not in range(128)"
                                        : codec == Codec::Latin1 ? "ordinal not in range(256)"
                                        : codec == Codec::Cp1252 ? "character maps to <undefined>"
                                                                 : "surrogates not allowed"));
    }
    std::string shown;
    if (handler == detail::OnError::Replace) shown = "?";
    if (handler == detail::OnError::XmlReference) shown = "&#" + std::to_string(static_cast<std::uint32_t>(c)) + ";";
    if (handler == detail::OnError::Backslash) {
      const std::string quoted = ascii(Str(std::string_view(from, static_cast<std::size_t>(p - from)))).to_std();
      shown = quoted.substr(1, quoted.size() - 2);
    }
    for (const char s : shown) detail::encode_char(out, static_cast<char32_t>(s), codec);
  }
  return out;
}

inline Str decode_bytes(std::string_view v, Codec codec, const Str& errors) {
  std::size_t i = 0;
  if (codec == Codec::Utf8Sig) {
    if (v.starts_with("\xEF\xBB\xBF")) v.remove_prefix(3);
    codec = Codec::Utf8;
  }
  if (codec == Codec::Utf16) {
    const bool big = v.starts_with("\xFE\xFF");
    if (big || v.starts_with("\xFF\xFE")) i = 2;
    codec = big ? Codec::Utf16BE : Codec::Utf16LE;
  } else if (codec == Codec::Utf32) {
    const bool big = v.starts_with(std::string_view("\0\0\xFE\xFF", 4));
    if (big || v.starts_with(std::string_view("\xFF\xFE\0\0", 4))) i = 4;
    codec = big ? Codec::Utf32BE : Codec::Utf32LE;
  }
  std::string out;
  if (detail::wide(codec)) {
    while (i < v.size()) {
      char32_t c = 0;
      std::size_t width = 0;
      const auto bad = detail::read_wide(v, i, codec, c, width);
      if (bad.size) detail::replace_bad_bytes(out, codec, v, i, bad, errors);
      else utf8_append(out, c);
      i += bad.size ? bad.size : width;
    }
    return Str(out);
  }
  while (i < v.size() && static_cast<signed char>(v[i]) >= 0) ++i;
  if (i == v.size()) return detail::str_piece(v, v.size());
  if (codec == Codec::Latin1) {
    out.reserve(v.size() + v.size() / 2);
    for (const char c : v) utf8_append(out, static_cast<unsigned char>(c));
    return detail::str_piece(out, v.size());
  }
  if (codec == Codec::Cp1252) {
    for (i = 0; i < v.size(); ++i) {
      const auto byte = static_cast<unsigned char>(v[i]);
      const char32_t c = byte >= 0x80 && byte < 0xA0 ? detail::kCp1252[byte - 0x80] : byte;
      if (c == 0 && byte != 0) detail::replace_bad_bytes(out, codec, v, i, {1, "character maps to <undefined>"}, errors);
      else utf8_append(out, c);
    }
    return Str(out);
  }
  std::size_t clean = 0;  // everything before it is in `out`
  while (i < v.size()) {
    std::size_t width = 1;
    detail::BadBytes bad;
    if (codec == Codec::Utf8) bad = detail::check_utf8(v, i, width);
    else if (static_cast<signed char>(v[i]) < 0) bad = {1, "ordinal not in range(128)"};
    if (bad.size) [[unlikely]] {
      out += v.substr(clean, i - clean);
      detail::replace_bad_bytes(out, codec, v, i, bad, errors);
      clean = i += bad.size;
    } else {
      i += width;
    }
  }
  if (clean == 0) return Str(v);
  return Str(out += v.substr(clean));
}

// ---- Punycode (RFC 3492), for names of web sites; only with errors="strict" ----
namespace detail {
inline bool is_punycode(const Str& encoding, const Str& errors) {
  if (encoding.is_none() || encoding.size() != 8) return false;
  std::string key;
  for (const char c : encoding.view()) key += ascii_lower(c);
  if (key != "punycode") return false;
  if (!errors.is_none() && errors.view() != "strict") throw_error<LookupError>("punycode with errors= is not supported by PyToCPP");
  return true;
}
struct PunycodeBias {
  std::uint64_t value = 72;
  std::uint64_t limit(std::uint64_t k) const { return k <= value ? 1 : k >= value + 26 ? 26 : k - value; }
  void adapt(std::uint64_t delta, bool first, std::uint64_t count) {
    delta /= first ? 700 : 2;
    delta += delta / count;
    std::uint64_t k = 0;
    for (; delta > 455; k += 36) delta /= 35;
    value = k + 36 * delta / (delta + 38);
  }
};
inline std::string punycode_encode(const Str& text) {
  std::vector<char32_t> chars;
  std::string out;
  for (std::int64_t i = 0, n = text.size(); i < n; ++i) {
    chars.push_back(text.code_point(i));
    if (chars.back() < 0x80) out += static_cast<char>(chars.back());
  }
  std::uint64_t done = out.size(), delta = 0;
  const std::uint64_t basic = done;
  if (basic) out += '-';
  PunycodeBias bias;
  for (char32_t n = 0x80; done < chars.size(); ++n, ++delta) {
    char32_t next = 0x110000;
    for (const char32_t c : chars) if (c >= n && c < next) next = c;
    delta += std::uint64_t(next - n) * (done + 1);
    n = next;
    for (const char32_t c : chars) {
      if (c < n) ++delta;
      if (c != n) continue;
      std::uint64_t q = delta;
      const auto digit = [&](std::uint64_t d) { out += static_cast<char>(d < 26 ? 'a' + d : '0' + d - 26); };
      for (std::uint64_t k = 36;; k += 36) {
        const std::uint64_t t = bias.limit(k);
        if (q < t) break;
        digit(t + (q - t) % (36 - t));
        q = (q - t) / (36 - t);
      }
      digit(q);
      bias.adapt(delta, done == basic, done + 1);
      delta = 0;
      ++done;
    }
  }
  return out;
}
inline Str punycode_decode(std::string_view v) {
  const auto fail = [&](const char* codec, std::size_t from, const std::string& reason) {
    throw_new<UnicodeDecodeError>(Str(codec), Bytes(std::string(v)), Int(std::int64_t(from)), Int(std::int64_t(from) + 1), Str(reason));
  };
  const std::size_t dash = v.rfind('-');
  std::vector<char32_t> chars;
  for (std::size_t k = 0; dash != v.npos && k < dash; ++k) {
    if (static_cast<signed char>(v[k]) < 0) fail("ascii", k, "ordinal not in range(128)");
    chars.push_back(static_cast<char32_t>(v[k]));
  }
  PunycodeBias bias;
  std::uint64_t code = 0x80, at = 0;
  bool first = true;
  for (std::size_t i = dash == v.npos ? 0 : dash + 1; i < v.size(); first = false) {
    std::uint64_t delta = 0, weight = 1;
    for (std::uint64_t k = 36;; k += 36) {
      if (i == v.size()) fail("punycode", i, "incomplete punycode string");
      const char c = ascii_lower(v[i++]);
      if (!(c >= 'a' && c <= 'z') && !(c >= '0' && c <= '9'))
        fail("punycode", i - 1, "Invalid extended code point '" + std::to_string(static_cast<unsigned char>(v[i - 1])) + "'");
      const std::uint64_t digit = static_cast<std::uint64_t>(c >= 'a' ? c - 'a' : c - '0' + 26), t = bias.limit(k);
      delta += digit * weight;
      if (digit < t) break;
      weight *= 36 - t;
      if (delta > (1ull << 45) || weight > (1ull << 45)) fail("punycode", i - 1, "Invalid character");
    }
    at += delta;
    code += at / (chars.size() + 1);
    at %= chars.size() + 1;
    if (code > 0x10FFFF) {
      char shown[32];
      std::snprintf(shown, sizeof shown, "Invalid character U+%llx", static_cast<unsigned long long>(code));
      fail("punycode", i - 1, shown);
    }
    chars.insert(chars.begin() + static_cast<std::ptrdiff_t>(at++), static_cast<char32_t>(code));
    bias.adapt(delta, first, chars.size());
  }
  std::string out;
  for (const char32_t c : chars) out += Str::from_code_point(c).view();
  return Str(out);
}
}  // namespace detail

inline Bytes Str::encode(const Str& encoding, const Str& errors) const {
  need("encode");
  if (detail::is_punycode(encoding, errors)) return Bytes(detail::punycode_encode(*this));
  return Bytes(encode_text(*this, find_codec(encoding), errors));
}
template <class T>
Str str_decoded(const T& bytes, const Str& encoding, const Str& errors) {
  if constexpr (std::same_as<T, Any>) {
    if (bytes.is_str()) throw_type_error("decoding str is not supported");
  } else if constexpr (StrLike<T>) {
    throw_type_error("decoding str is not supported");
  }
  const detail::ByteView v(bytes, "decoding to str: need a bytes-like object, {} found");
  if (detail::is_punycode(encoding, errors)) return detail::punycode_decode(*v);
  return decode_bytes(*v, find_codec(encoding), errors);
}

// ---- Bytes: storage ---------------------------------------------------------------------------------
inline BytesObj* Bytes::shared(std::string bytes) {
  struct Common {  // b"" and the single bytes, never freed
    BytesObj* empty;
    BytesObj* single[256];
    Common() {
      (empty = new BytesObj(""))->py_incref();
      for (int i = 0; i < 256; ++i) (single[i] = new BytesObj(std::string(1, static_cast<char>(i))))->py_incref();
    }
  };
  if (bytes.size() > 1) [[likely]] return new BytesObj(std::move(bytes));
  static const Common common;
  return bytes.empty() ? common.empty : common.single[static_cast<unsigned char>(bytes[0])];
}
template <class T>
Bytes& Bytes::operator+=(const T& more) {
  if (BytesObj* p = p_.get(); p && p->py_refcount() == 1) {
    if (const Ref<ByteStore> other = detail::byte_store(more)) {
      p->hash = 0;
      if (other.get() == p) p->data += std::string(other->data);
      else p->data += other->data;
      return *this;
    }
  }
  return *this = plus(more);
}

// ---- Methods of both types --------------------------------------------------------------------------
template <class Self, class Obj>
[[noreturn]] PYRT_COLD void ByteHandleBase<Self, Obj>::none_error(const char* method) {
  const std::string_view m(method);
  if (m == "len") throw_type_error("object of type 'NoneType' has no len()");
  if (m == "[]") throw_type_error("'NoneType' object is not subscriptable");
  if (m == "[]=") throw_type_error("'NoneType' object does not support item assignment");
  if (m == "del") throw_type_error("'NoneType' object doesn't support item deletion");
  if (m == "iter") throw_type_error("'NoneType' object is not iterable");
  if (m == "in") throw_type_error("argument of type 'NoneType' is not iterable");
  if (m == "view") throw_type_error("a bytes-like object is required, not 'NoneType'");
  throw_attribute_error("NoneType", method);
}
namespace detail {
[[noreturn]] PYRT_COLD inline void byte_index_error(bool array) {
  throw_index_error(array ? "bytearray index out of range" : "index out of range");
}
inline std::size_t byte_position(const Int& index, std::size_t size, bool array) {
  std::int64_t i = clamp_i64(index);
  const auto n = static_cast<std::int64_t>(size);
  if (i < 0) i += n;
  if (i < 0 || i >= n) [[unlikely]] byte_index_error(array);
  return static_cast<std::size_t>(i);
}
template <class Self>
inline constexpr bool is_array = std::same_as<Self, ByteArray>;
template <class T>
using Triple = Tuple<T, T, T>;
}  // namespace detail

#define PYRT_BYTES_METHOD(result) \
  template <class Self, class Obj> \
  result ByteHandleBase<Self, Obj>
#define PYRT_BYTES_TEMPLATE(result, ...) \
  template <class Self, class Obj>        \
  template <__VA_ARGS__>                  \
  result ByteHandleBase<Self, Obj>

PYRT_BYTES_METHOD(Int)::operator[](const Int& i) const {
  const std::string& data = need("[]")->data;
  return static_cast<unsigned char>(data[detail::byte_position(i, data.size(), detail::is_array<Self>)]);
}
PYRT_BYTES_METHOD(Self)::slice(const OptInt& start, const OptInt& stop, const OptInt& step) const {
  const std::string_view v = need("[]")->view();
  const SliceRange r = resolve_slice(start, stop, step, static_cast<std::int64_t>(v.size()));
  if (r.step == 1) {
    if constexpr (!detail::is_array<Self>)
      if (static_cast<std::size_t>(r.count) == v.size()) return static_cast<const Self&>(*this);
    return Self(v.substr(r.count ? static_cast<std::size_t>(r.start) : 0, static_cast<std::size_t>(r.count)));
  }
  std::string out(static_cast<std::size_t>(r.count), '\0');
  for (std::int64_t i = 0; i < r.count; ++i) out[static_cast<std::size_t>(i)] = v[static_cast<std::size_t>(r.start + i * r.step)];
  return Self(std::move(out));
}
PYRT_BYTES_TEMPLATE(Self, class T)::plus(const T& other) const {
  const std::string name = Self::py_name;
  if (!p_.get()) throw_type_error("unsupported operand type(s) for +: 'NoneType' and '" + detail::any_type_name(other) + "'");
  const detail::ByteView v(other, detail::is_array<Self> ? "can't concat {} to bytearray" : "can't concat {} to bytes");
  std::string out;
  out.reserve(p_->data.size() + (*v).size());
  return Self((out += p_->data) += *v);
}
PYRT_BYTES_METHOD(Self)::repeat(const Int& count) const {
  if (!p_.get()) throw_type_error("unsupported operand type(s) for *: 'NoneType' and 'int'");
  if (!count.fits_i64()) throw_overflow_error("cannot fit 'int' into an index-sized integer");
  const std::string_view v = p_->view();
  const std::int64_t n = count.to_i64();
  if (n <= 0 || v.empty()) return Self(std::string());
  if (static_cast<std::uint64_t>(n) > (std::uint64_t{1} << 40) / v.size()) throw_new<MemoryError>();
  if (v.size() == 1) return Self(std::string(static_cast<std::size_t>(n), v[0]));
  if constexpr (!detail::is_array<Self>)
    if (n == 1) return static_cast<const Self&>(*this);
  std::string out;
  out.reserve(v.size() * static_cast<std::size_t>(n));
  for (std::int64_t i = 0; i < n; ++i) out += v;
  return Self(std::move(out));
}
PYRT_BYTES_TEMPLATE(Self, class T)::percent(const T& x) const {
  if (!p_.get()) throw_type_error("unsupported operand type(s) for %: 'NoneType' and '" + detail::any_type_name(x) + "'");
  return Self(detail::percent_apply(p_->view(), x, true));
}

// -- searching
PYRT_BYTES_TEMPLATE(bool, class T)::contains(const T& item) const {
  return need("in")->view().find(*detail::ByteNeedle(item, detail::kBytesNeeded)) != std::string_view::npos;
}
PYRT_BYTES_TEMPLATE(Int, class T)::find(const T& sub, const OptInt& start, const OptInt& end) const {
  const auto w = detail::byte_window(need("find")->view(), start, end);
  const detail::ByteNeedle needle(sub);
  const std::size_t i = w.valid ? w.bytes.find(*needle) : w.bytes.npos;
  return i == w.bytes.npos ? Int(-1) : Int(w.offset + i);
}
PYRT_BYTES_TEMPLATE(Int, class T)::rfind(const T& sub, const OptInt& start, const OptInt& end) const {
  const auto w = detail::byte_window(need("rfind")->view(), start, end);
  const detail::ByteNeedle needle(sub);
  const std::size_t i = w.valid ? w.bytes.rfind(*needle) : w.bytes.npos;
  return i == w.bytes.npos ? Int(-1) : Int(w.offset + i);
}
PYRT_BYTES_TEMPLATE(Int, class T)::index(const T& sub, const OptInt& start, const OptInt& end) const {
  need("index");
  const Int i = find(sub, start, end);
  if (i < 0) throw_value_error("subsection not found");
  return i;
}
PYRT_BYTES_TEMPLATE(Int, class T)::rindex(const T& sub, const OptInt& start, const OptInt& end) const {
  need("rindex");
  const Int i = rfind(sub, start, end);
  if (i < 0) throw_value_error("subsection not found");
  return i;
}
PYRT_BYTES_TEMPLATE(Int, class T)::count(const T& sub, const OptInt& start, const OptInt& end) const {
  const auto w = detail::byte_window(need("count")->view(), start, end);
  const detail::ByteNeedle needle(sub);
  const std::string_view x = *needle;
  if (!w.valid) return 0;
  if (x.empty()) return Int(w.bytes.size()) + 1;
  if (x.size() == 1) return static_cast<std::int64_t>(std::count(w.bytes.begin(), w.bytes.end(), x[0]));
  std::int64_t n = 0;
  for (std::size_t i = 0; (i = w.bytes.find(x, i)) != w.bytes.npos; i += x.size()) ++n;
  return n;
}
namespace detail {
// Applies test to some bytes, or to each item of a tuple until one succeeds.
template <class T, class F>
bool any_byte_affix(const T& x, const char* method, F test) {
  if (const Ref<ByteStore> store = byte_store(x)) return test(store->view());
  if constexpr (requires { std::tuple_size<T>::value; }) {
    return [&]<std::size_t... I>(std::index_sequence<I...>) {
      return (test(*ByteView(get<I>(x))) || ...);
    }(std::make_index_sequence<std::tuple_size_v<T>>());
  } else if constexpr (is_vtuple<T>) {
    if (!x.null()) {
      for (const auto& item : x)
        if (test(*ByteView(item))) return true;
      return false;
    }
  } else if constexpr (std::same_as<T, Any>) {
    if (x.template is<VTuple<Any>>()) return any_byte_affix(detail::tuple_items(x), method, test);
  }
  wrong_bytes(std::string(method) + " first arg must be bytes or a tuple of bytes, not {}", x);
}
}  // namespace detail
PYRT_BYTES_TEMPLATE(bool, class T)::startswith(const T& prefix, const OptInt& start, const OptInt& end) const {
  const auto w = detail::byte_window(need("startswith")->view(), start, end);
  return detail::any_byte_affix(prefix, "startswith", [&](std::string_view x) { return w.valid && w.bytes.starts_with(x); });
}
PYRT_BYTES_TEMPLATE(bool, class T)::endswith(const T& suffix, const OptInt& start, const OptInt& end) const {
  const auto w = detail::byte_window(need("endswith")->view(), start, end);
  return detail::any_byte_affix(suffix, "endswith", [&](std::string_view x) { return w.valid && w.bytes.ends_with(x); });
}

// -- case and classification, ASCII only
PYRT_BYTES_METHOD(Self)::lower() const { return Self(detail::map_bytes(need("lower")->view(), detail::ascii_lower)); }
PYRT_BYTES_METHOD(Self)::upper() const { return Self(detail::map_bytes(need("upper")->view(), detail::ascii_upper)); }
PYRT_BYTES_METHOD(Self)::swapcase() const {
  return Self(detail::map_bytes(need("swapcase")->view(), [](char c) { return detail::byte_lower(c) ? detail::ascii_upper(c) : detail::ascii_lower(c); }));
}
PYRT_BYTES_METHOD(Self)::title() const {
  bool in_word = false;
  return Self(detail::map_bytes(need("title")->view(), [&](char c) {
    return std::exchange(in_word, detail::byte_alpha(c)) ? detail::ascii_lower(c) : detail::ascii_upper(c);
  }));
}
PYRT_BYTES_METHOD(Self)::capitalize() const {
  bool first = true;
  return Self(detail::map_bytes(need("capitalize")->view(), [&](char c) {
    return std::exchange(first, false) ? detail::ascii_upper(c) : detail::ascii_lower(c);
  }));
}
PYRT_BYTES_METHOD(bool)::isalpha() const {
  const auto v = need("isalpha")->view();
  return !v.empty() && std::ranges::all_of(v, detail::byte_alpha);
}
PYRT_BYTES_METHOD(bool)::isdigit() const {
  const auto v = need("isdigit")->view();
  return !v.empty() && std::ranges::all_of(v, detail::byte_digit);
}
PYRT_BYTES_METHOD(bool)::isalnum() const {
  const auto v = need("isalnum")->view();
  return !v.empty() && std::ranges::all_of(v, [](char c) { return detail::byte_alpha(c) || detail::byte_digit(c); });
}
PYRT_BYTES_METHOD(bool)::isspace() const {
  const auto v = need("isspace")->view();
  return !v.empty() && std::ranges::all_of(v, detail::byte_space);
}
PYRT_BYTES_METHOD(bool)::isascii() const {
  return std::ranges::all_of(need("isascii")->view(), [](char c) { return static_cast<signed char>(c) >= 0; });
}
PYRT_BYTES_METHOD(bool)::islower() const {
  const auto v = need("islower")->view();
  return std::ranges::any_of(v, detail::byte_lower) && std::ranges::none_of(v, detail::byte_upper);
}
PYRT_BYTES_METHOD(bool)::isupper() const {
  const auto v = need("isupper")->view();
  return std::ranges::any_of(v, detail::byte_upper) && std::ranges::none_of(v, detail::byte_lower);
}
PYRT_BYTES_METHOD(bool)::istitle() const {
  bool cased = false, in_word = false;
  for (const char c : need("istitle")->view()) {
    const bool letter = detail::byte_alpha(c);
    if (letter && detail::byte_lower(c) != in_word) return false;
    in_word = letter;
    cased |= letter;
  }
  return cased;
}

// -- trimming, padding, replacing
PYRT_BYTES_TEMPLATE(Self, class T)::trim(const char* method, const T& chars, int side) const {
  std::string_view v = need(method)->view();
  const std::size_t size = v.size();
  const auto cut = [&](auto drop) {
    if (side & detail::kLeft)
      while (!v.empty() && drop(v.front())) v.remove_prefix(1);
    if (side & detail::kRight)
      while (!v.empty() && drop(v.back())) v.remove_suffix(1);
  };
  if (py::is_none(chars)) {
    cut(detail::byte_space);
  } else {
    const detail::ByteView set(chars);
    cut([&](char c) { return (*set).find(c) != std::string_view::npos; });
  }
  if constexpr (!detail::is_array<Self>)
    if (v.size() == size) return static_cast<const Self&>(*this);
  return Self(v);
}
PYRT_BYTES_TEMPLATE(Self, class T)::strip(const T& chars) const { return trim("strip", chars, detail::kBoth); }
PYRT_BYTES_TEMPLATE(Self, class T)::lstrip(const T& chars) const { return trim("lstrip", chars, detail::kLeft); }
PYRT_BYTES_TEMPLATE(Self, class T)::rstrip(const T& chars) const { return trim("rstrip", chars, detail::kRight); }
PYRT_BYTES_TEMPLATE(Self, class T)::removeprefix(const T& prefix) const {
  std::string_view v = need("removeprefix")->view();
  const detail::ByteView x(prefix);
  if (v.starts_with(*x)) v.remove_prefix((*x).size());
  return Self(v);
}
PYRT_BYTES_TEMPLATE(Self, class T)::removesuffix(const T& suffix) const {
  std::string_view v = need("removesuffix")->view();
  const detail::ByteView x(suffix);
  if (v.ends_with(*x)) v.remove_suffix((*x).size());
  return Self(v);
}
PYRT_BYTES_TEMPLATE(Self, class A, class B)::replace(const A& old, const B& with, const Int& count) const {
  const std::string_view v = need("replace")->view();
  const detail::ByteView from(old), to(with);
  const std::string_view x = *from;
  std::int64_t left = clamp_i64(count);
  std::string out;
  out.reserve(v.size());
  std::size_t done = 0;
  if (x.empty()) {  // between all bytes
    for (; left != 0; --left) {
      out += *to;
      if (done == v.size()) break;
      out += v[done++];
    }
  } else {
    for (std::size_t i; left != 0 && (i = v.find(x, done)) != v.npos; --left) {
      (out += v.substr(done, i - done)) += *to;
      done = i + x.size();
    }
  }
  return Self(out += v.substr(done));
}
PYRT_BYTES_TEMPLATE(Self, class T)::pad(const char* method, const Int& width, const T& fill, int side) const {
  const std::string_view v = need(method)->view();
  const Ref<ByteStore> store = detail::byte_store(fill);
  if (!store || store->data.size() != 1)
    detail::wrong_bytes(std::string(method) + "() argument 2 must be a byte string of length 1, not {}", fill);
  const std::int64_t w = clamp_i64(width), room = std::max<std::int64_t>(w - static_cast<std::int64_t>(v.size()), 0);
  const std::int64_t left = side == detail::kBoth ? room / 2 + (room & w & 1) : side == detail::kLeft ? room : 0;
  std::string out(static_cast<std::size_t>(left), store->data[0]);
  return Self((out += v).append(static_cast<std::size_t>(room - left), store->data[0]));
}
PYRT_BYTES_METHOD(Self)::center(const Int& width) const { return center(width, b<" ">()); }
PYRT_BYTES_METHOD(Self)::ljust(const Int& width) const { return ljust(width, b<" ">()); }
PYRT_BYTES_METHOD(Self)::rjust(const Int& width) const { return rjust(width, b<" ">()); }
PYRT_BYTES_TEMPLATE(Self, class T)::center(const Int& width, const T& fill) const { return pad("center", width, fill, detail::kBoth); }
PYRT_BYTES_TEMPLATE(Self, class T)::ljust(const Int& width, const T& fill) const { return pad("ljust", width, fill, detail::kRight); }
PYRT_BYTES_TEMPLATE(Self, class T)::rjust(const Int& width, const T& fill) const { return pad("rjust", width, fill, detail::kLeft); }
PYRT_BYTES_METHOD(Self)::zfill(const Int& width) const {
  const std::string_view v = need("zfill")->view();
  const std::int64_t room = clamp_i64(width) - static_cast<std::int64_t>(v.size());
  const bool sign = !v.empty() && (v[0] == '+' || v[0] == '-');
  std::string out(v.substr(0, sign));
  if (room > 0) out.append(static_cast<std::size_t>(room), '0');
  return Self(out += v.substr(sign));
}
PYRT_BYTES_METHOD(Self)::expandtabs(const Int& tabsize) const {
  const std::int64_t tab = clamp_i64(tabsize);
  std::int64_t column = 0;
  std::string out;
  for (const char c : need("expandtabs")->view()) {
    if (c == '\t') {
      const std::int64_t n = tab > 0 ? tab - column % tab : 0;
      out.append(static_cast<std::size_t>(n), ' ');
      column += n;
    } else {
      out += c;
      column = c == '\n' || c == '\r' ? 0 : column + 1;
    }
  }
  return Self(std::move(out));
}
PYRT_BYTES_TEMPLATE(Self, class T)::translate(const T& table) const { return translate(table, b<"">()); }
PYRT_BYTES_TEMPLATE(Self, class T, class D)::translate(const T& table, const D& remove) const {
  const std::string_view v = need("translate")->view();
  bool drop[256] = {};
  for (const char c : *detail::ByteView(remove)) drop[static_cast<unsigned char>(c)] = true;
  char map[256];
  for (int i = 0; i < 256; ++i) map[i] = static_cast<char>(i);
  if (!py::is_none(table)) {
    const detail::ByteView t(table);
    if ((*t).size() != 256) throw_value_error("translation table must be 256 characters long");
    std::memcpy(map, (*t).data(), 256);
  }
  std::string out;
  out.reserve(v.size());
  for (const char c : v)
    if (!drop[static_cast<unsigned char>(c)]) out += map[static_cast<unsigned char>(c)];
  return Self(std::move(out));
}
PYRT_BYTES_TEMPLATE(Bytes, class A, class B)::maketrans(const A& from, const B& to) {
  const detail::ByteView x(from), y(to);
  if ((*x).size() != (*y).size()) throw_value_error("maketrans arguments must have same length");
  std::string table(256, '\0');
  for (std::size_t i = 0; i < 256; ++i) table[i] = static_cast<char>(i);
  for (std::size_t i = 0; i < (*x).size(); ++i) table[static_cast<unsigned char>((*x)[i])] = (*y)[i];
  return Bytes(std::move(table));
}

// -- splitting and joining
PYRT_BYTES_TEMPLATE(List<Self>, class T)::split(const T& sep, const Int& maxsplit) const {
  const std::string_view v = need("split")->view();
  std::int64_t left = clamp_i64(maxsplit);
  auto out = List<Self>::make();
  std::size_t i = 0;
  if (py::is_none(sep)) {
    const auto skip = [&](bool space) { while (i < v.size() && detail::byte_space(v[i]) == space) ++i; };
    for (skip(true); i < v.size(); skip(true)) {
      if (left-- == 0) {  // the rest, with any trailing white space
        out.append(Self(v.substr(i)));
        break;
      }
      const std::size_t from = i;
      skip(false);
      out.append(Self(v.substr(from, i - from)));
    }
    return out;
  }
  const detail::ByteView x(sep);
  if ((*x).empty()) throw_value_error("empty separator");
  for (std::size_t next; left != 0 && (next = v.find(*x, i)) != v.npos; --left) {
    out.append(Self(v.substr(i, next - i)));
    i = next + (*x).size();
  }
  out.append(Self(v.substr(i)));
  return out;
}
PYRT_BYTES_TEMPLATE(List<Self>, class T)::rsplit(const T& sep, const Int& maxsplit) const {
  std::string_view v = need("rsplit")->view();
  std::int64_t left = clamp_i64(maxsplit);
  auto out = List<Self>::make();
  if (py::is_none(sep)) {
    const auto trim_end = [&](bool space) { while (!v.empty() && detail::byte_space(v.back()) == space) v.remove_suffix(1); };
    for (trim_end(true); !v.empty(); trim_end(true)) {
      if (left-- == 0) {
        out.append(Self(v));
        break;
      }
      const std::string_view whole = v;
      trim_end(false);
      out.append(Self(whole.substr(v.size())));
    }
  } else {
    const detail::ByteView x(sep);
    if ((*x).empty()) throw_value_error("empty separator");
    for (std::size_t i; left != 0 && (i = v.rfind(*x)) != v.npos; --left) {
      out.append(Self(v.substr(i + (*x).size())));
      v = v.substr(0, i);
    }
    out.append(Self(v));
  }
  out.reverse();
  return out;
}
PYRT_BYTES_METHOD(List<Self>)::splitlines(bool keepends) const {
  const std::string_view v = need("splitlines")->view();
  auto out = List<Self>::make();
  for (std::size_t from = 0; from < v.size();) {
    const std::size_t i = std::min(v.find_first_of("\r\n", from), v.size());
    const std::size_t next = i == v.size() ? i : i + (v.substr(i, 2) == "\r\n" ? 2 : 1);
    out.append(Self(v.substr(from, (keepends ? next : i) - from)));
    from = next;
  }
  return out;
}
PYRT_BYTES_TEMPLATE(detail::Triple<Self>, class T)::partition(const T& sep) const {
  const std::string_view v = need("partition")->view();
  const detail::ByteView x(sep);
  if ((*x).empty()) throw_value_error("empty separator");
  const std::size_t i = v.find(*x);
  if (i == v.npos) return {Self(v), Self(std::string()), Self(std::string())};
  return {Self(v.substr(0, i)), Self(*x), Self(v.substr(i + (*x).size()))};
}
PYRT_BYTES_TEMPLATE(detail::Triple<Self>, class T)::rpartition(const T& sep) const {
  const std::string_view v = need("rpartition")->view();
  const detail::ByteView x(sep);
  if ((*x).empty()) throw_value_error("empty separator");
  const std::size_t i = v.rfind(*x);
  if (i == v.npos) return {Self(std::string()), Self(std::string()), Self(v)};
  return {Self(v.substr(0, i)), Self(*x), Self(v.substr(i + (*x).size()))};
}
PYRT_BYTES_TEMPLATE(Self, class It)::join(const It& iterable) const {
  const std::string_view sep = need("join")->view();
  std::string out;
  std::size_t n = 0;
  const auto add = [&](const auto& item) {
    const Ref<ByteStore> store = detail::byte_store(item);
    if (!store) detail::wrong_bytes("sequence item " + std::to_string(n) + ": expected a bytes-like object, {} found", item);
    if (n++ > 0) out += sep;
    out += store->data;
  };
  if constexpr (requires { std::tuple_size<It>::value; }) {
    [&]<std::size_t... I>(std::index_sequence<I...>) { (add(py::get<I>(iterable)), ...); }(
        std::make_index_sequence<std::tuple_size_v<It>>());
  } else if constexpr (Iterable<const It>) {
    if constexpr (std::same_as<It, Any>)
      if (!iterable.is_object() && !iterable.is_str()) throw_type_error("can only join an iterable");
    for (const auto& item : iterable) add(item);
  } else {
    throw_type_error("can only join an iterable");
  }
  return Self(std::move(out));
}

// -- text
PYRT_BYTES_METHOD(Str)::decode(const Str& encoding, const Str& errors) const {
  if (detail::is_punycode(encoding, errors)) return detail::punycode_decode(need("decode")->view());
  return decode_bytes(need("decode")->view(), find_codec(encoding), errors);
}
namespace detail {
inline Str hex_text(std::string_view v, char sep, std::int64_t group) {
  constexpr const char* kDigits = "0123456789abcdef";
  const auto n = static_cast<std::int64_t>(v.size()), every = group < 0 ? -group : group;
  std::string out;
  out.reserve(v.size() * 2 + (every ? v.size() / static_cast<std::size_t>(every) : 0));
  for (std::int64_t i = 0; i < n; ++i) {
    // Groups are counted from the right, or from the left if `group` is negative.
    if (every && i > 0 && (group > 0 ? (n - i) % every : i % every) == 0) out += sep;
    const auto c = static_cast<unsigned char>(v[static_cast<std::size_t>(i)]);
    (out += kDigits[c >> 4]) += kDigits[c & 15];
  }
  return str_piece(out, out.size());
}
}  // namespace detail
PYRT_BYTES_METHOD(Str)::hex() const { return detail::hex_text(need("hex")->view(), 0, 0); }
PYRT_BYTES_TEMPLATE(Str, class S)::hex(const S& sep, const Int& bytes_per_sep) const {
  const std::string_view v = need("hex")->view();
  const Any boxed(sep);
  const Ref<ByteStore> store = detail::byte_store(boxed);
  if (!store && !boxed.is_str()) {
    if (boxed.is_none() || detail::is_number(boxed)) throw_type_error("object of type '" + type_name_std(boxed) + "' has no len()");
    throw_type_error("sep must be str or bytes.");
  }
  if (py::len(boxed) != 1) throw_value_error("sep must be length 1.");
  const Str text = store ? Str() : boxed.as_str();
  const char c = store ? store->data[0] : text.view()[0];
  if (static_cast<signed char>(c) < 0) throw_value_error("sep must be ASCII.");
  return detail::hex_text(v, c, clamp_i64(bytes_per_sep));
}
PYRT_BYTES_METHOD(Self)::fromhex(const Str& digits) {
  if (digits.is_none()) throw_type_error("fromhex() argument must be str, not None");
  const std::string_view v = digits.view();
  std::string out;
  const auto digit = [&](std::size_t i) {
    const int d = i < v.size() ? detail::digit_value(v[i]) : 99;
    if (d >= 16)
      throw_value_error("non-hexadecimal number found in fromhex() arg at position " + std::to_string(utf8_length(v.substr(0, i))));
    return d;
  };
  for (std::size_t i = 0; i < v.size();) {
    if (detail::byte_space(v[i])) {
      ++i;
      continue;
    }
    const int high = digit(i);
    out += static_cast<char>(high * 16 + digit(i + 1));
    i += 2;
  }
  return Self(std::move(out));
}
#undef PYRT_BYTES_METHOD
#undef PYRT_BYTES_TEMPLATE

// ---- ByteArray: changing it --------------------------------------------------------------------------
template <class V>
void ByteArray::set(const Int& i, const V& value) const {
  std::string& data = need("[]=")->data;
  // CPython looks at the value first, then at the index.
  const char c = detail::byte_value(value);
  data[detail::byte_position(i, data.size(), true)] = c;
}
inline void ByteArray::del_(const Int& i) const {
  std::string& data = need("del")->data;
  const auto at = detail::byte_position(i, data.size(), true);
  p_->resizing(data.size() - 1);
  data.erase(at, 1);
}
template <class X>
void ByteArray::set_slice(const OptInt& start, const OptInt& stop, const OptInt& step, const X& items) const {
  std::string& data = need("[]=")->data;
  constexpr const char* kWrong = "can assign only bytes, buffers, or iterables of ints in range(0, 256)";
  std::string with;
  if constexpr (std::same_as<X, Any>) {
    if (!items.is_object()) throw_type_error(kWrong);
    with = detail::bytes_from(items, true);
  } else if constexpr (Number<X> || StrLike<X> || detail::NoneLike<X>) {
    throw_type_error(kWrong);
  } else {
    with = detail::bytes_from(items, true);
  }
  const SliceRange r = resolve_slice(start, stop, step, static_cast<std::int64_t>(data.size()));
  if (r.step == 1) {
    p_->resizing(data.size() - static_cast<std::size_t>(r.count) + with.size());
    data.replace(static_cast<std::size_t>(r.start), static_cast<std::size_t>(r.count), with);
    return;
  }
  if (with.size() != static_cast<std::size_t>(r.count))
    throw_value_error("attempt to assign bytes of size " + std::to_string(with.size()) + " to extended slice of size " +
                      std::to_string(r.count));
  for (std::int64_t i = 0; i < r.count; ++i) data[static_cast<std::size_t>(r.start + i * r.step)] = with[static_cast<std::size_t>(i)];
}
inline void ByteArray::del_slice(const OptInt& start, const OptInt& stop, const OptInt& step) const {
  std::string& data = need("del")->data;
  const SliceRange r = resolve_slice(start, stop, step, static_cast<std::int64_t>(data.size()));
  if (r.count == 0) return;
  p_->resizing(data.size() - static_cast<std::size_t>(r.count));
  if (r.step == 1) {
    data.erase(static_cast<std::size_t>(r.start), static_cast<std::size_t>(r.count));
    return;
  }
  const std::int64_t stride = r.step < 0 ? -r.step : r.step, first = r.step < 0 ? r.start + (r.count - 1) * r.step : r.start;
  std::size_t out = static_cast<std::size_t>(first);
  for (std::size_t i = out; i < data.size(); ++i) {
    const std::int64_t from = static_cast<std::int64_t>(i) - first;
    if (from % stride != 0 || from / stride >= r.count) data[out++] = data[i];
  }
  data.resize(out);
}
template <class V>
void ByteArray::append(const V& value) const {
  ByteArrayObj* p = need("append");
  const char c = detail::byte_value(value);
  p->resizing(p->data.size() + 1);
  p->data += c;
}
template <class X>
void ByteArray::extend(const X& items) const {
  std::string& data = need("extend")->data;
  if constexpr (StrLike<X>) {
    throw_type_error("expected iterable of integers; got: 'str'");
  } else if constexpr (Number<X> || detail::NoneLike<X>) {
    detail::wrong_bytes("can't extend bytearray with {}", items);
  } else {
    if constexpr (std::same_as<X, Any>) {
      if (items.is_str()) throw_type_error("expected iterable of integers; got: 'str'");
      if (!items.is_object()) detail::wrong_bytes("can't extend bytearray with {}", items);
    }
    const std::string more = detail::bytes_from(items, true);
    p_->resizing(data.size() + more.size());
    data += more;
  }
}
template <class V>
void ByteArray::insert(const Int& index, const V& value) const {
  std::string& data = need("insert")->data;
  const auto n = static_cast<std::int64_t>(data.size());
  std::int64_t i = clamp_i64(index);
  if (i < 0) i += n;
  const char c = detail::byte_value(value);
  p_->resizing(data.size() + 1);
  data.insert(static_cast<std::size_t>(std::clamp<std::int64_t>(i, 0, n)), 1, c);
}
inline Int ByteArray::pop() const {
  std::string& data = need("pop")->data;
  if (data.empty()) throw_index_error("pop from empty bytearray");
  p_->resizing(data.size() - 1);
  const auto last = static_cast<unsigned char>(data.back());
  data.pop_back();
  return last;
}
inline Int ByteArray::pop(const Int& index) const {
  std::string& data = need("pop")->data;
  const auto n = static_cast<std::int64_t>(data.size());
  if (n == 0) throw_index_error("pop from empty bytearray");
  std::int64_t i = clamp_i64(index);
  if (i < 0) i += n;
  if (i < 0 || i >= n) throw_index_error("pop index out of range");
  const auto value = static_cast<unsigned char>(data[static_cast<std::size_t>(i)]);
  p_->resizing(data.size() - 1);
  data.erase(static_cast<std::size_t>(i), 1);
  return value;
}
template <class V>
void ByteArray::remove(const V& value) const {
  std::string& data = need("remove")->data;
  const std::size_t i = data.find(detail::byte_value(value));
  if (i == data.npos) throw_value_error("value not found in bytearray");
  p_->resizing(data.size() - 1);
  data.erase(i, 1);
}
inline void ByteArray::reverse() const { std::ranges::reverse(need("reverse")->data); }
inline void ByteArray::clear() const {
  need("clear")->resizing(0);
  p_->data.clear();
}
inline ByteArray ByteArray::copy() const { return ByteArray(need("copy")->data); }
template <class T>
const ByteArray& ByteArray::operator+=(const T& more) const {
  if (!p_.get()) throw_type_error("unsupported operand type(s) for +=: 'NoneType' and '" + detail::any_type_name(more) + "'");
  const detail::ByteView v(more, "can't concat {} to bytearray");
  p_->resizing(p_->data.size() + (*v).size());
  if (v.store().get() == p_.get()) p_->data += std::string(*v);
  else p_->data += *v;
  return *this;
}
inline const ByteArray& ByteArray::operator*=(const Int& n) const {
  std::string made = std::move(repeat(n).p_->data);
  p_->resizing(made.size());
  p_->data = std::move(made);
  return *this;
}

// ---- Comparison -------------------------------------------------------------------------------------------
template <ByteHandle A, ByteHandle B>
bool eq(const A& x, const B& y) {
  return x.get() && y.get() ? x.get()->data == y.get()->data : !x.get() && !y.get();
}
#define PYRT_BYTES_ORDER(name, op, order)                             \
  template <ByteHandle A, ByteHandle B>                               \
  bool name(const A& x, const B& y) {                                 \
    if (x.get() && y.get()) return x.get()->view() op y.get()->view(); \
    return detail::any_order(detail::Order::order, Any(x), Any(y));   \
  }
PYRT_BYTES_ORDER(lt, <, Lt)
PYRT_BYTES_ORDER(le, <=, Le)
PYRT_BYTES_ORDER(gt, >, Gt)
PYRT_BYTES_ORDER(ge, >=, Ge)
#undef PYRT_BYTES_ORDER
inline std::int64_t hash_raw(const Bytes& x) {
  const BytesObj* p = x.get();
  if (!p) return detail::kHashNone;
  if (p->hash == 0) p->hash = hash_bytes(p->view());
  return p->hash;
}

// ---- Conversions ------------------------------------------------------------------------------------------
template <class T>
Bytes bytes_(const T& x) {
  if constexpr (std::same_as<T, Bytes>) {
    if (x.get()) return x;
  } else if constexpr (std::same_as<T, Any>) {
    if (x.template is<Bytes>()) return cast<Bytes>(x);
  }
  return Bytes(detail::bytes_from(x, false));
}
template <class T>
ByteArray bytearray_(const T& x) { return ByteArray(detail::bytes_from(x, true)); }
inline Bytes bytes_(const Str& text, const Str& encoding, const Str& errors) {
  if (text.is_none()) throw_type_error("encoding without a string argument");
  return text.encode(encoding, errors);
}
inline ByteArray bytearray_(const Str& text, const Str& encoding, const Str& errors) {
  return ByteArray(bytes_(text, encoding, errors).view());
}

namespace detail {
inline bool is_big_endian(const Str& byteorder) {
  if (!byteorder.is_none() && byteorder.view() == "big") return true;
  if (byteorder.is_none() || byteorder.view() != "little") throw_value_error("byteorder must be either 'little' or 'big'");
  return false;
}
#ifndef PYRT_BIGINT
// |x| as bytes, the lowest first, without zeros at the end.
inline std::string magnitude_bytes(const Int& x) {
  std::uint64_t m = x < 0 ? 0 - static_cast<std::uint64_t>(x.to_i64()) : static_cast<std::uint64_t>(x.to_i64());
  std::string out;
  for (; m; m >>= 8) out += static_cast<char>(m);
  return out;
}
inline Int int_from_magnitude(std::string_view low_first, bool negative) {
  std::uint64_t m = 0;
  for (std::size_t i = low_first.size(); i-- > 0;) {
    if (m >> 56) throw_int_overflow();
    m = m << 8 | static_cast<unsigned char>(low_first[i]);
  }
  if (m > static_cast<std::uint64_t>(std::numeric_limits<std::int64_t>::max()) + negative) throw_int_overflow();
  return static_cast<std::int64_t>(negative ? 0 - m : m);
}
#else
inline std::string magnitude_bytes(const Int& x) {
  const BigView v(x);
  std::string out(v.n * 8, '\0');
  for (std::size_t i = 0; i < out.size(); ++i) out[i] = static_cast<char>(v.d[i / 8] >> 8 * (i % 8));
  while (!out.empty() && out.back() == '\0') out.pop_back();
  return out;
}
inline Int int_from_magnitude(std::string_view low_first, bool negative) {
  Limbs limbs(low_first.size() / 8 + 1);
  for (std::size_t i = 0; i < low_first.size(); ++i)
    limbs[i / 8] |= static_cast<std::uint64_t>(static_cast<unsigned char>(low_first[i])) << 8 * (i % 8);
  mag_trim(limbs);
  return BigAccess::make(std::move(limbs), negative);
}
#endif
}  // namespace detail

inline Bytes int_to_bytes(const Int& x, const Int& length, const Str& byteorder, bool is_signed) {
  const bool big = detail::is_big_endian(byteorder);
  if (length < 0) throw_value_error("length argument must be non-negative");
  if (length > (std::int64_t{1} << 40)) throw_new<MemoryError>();
  const auto n = static_cast<std::size_t>(length.to_i64());
  if (x < 0 && !is_signed) throw_overflow_error("can't convert negative int to unsigned");
  if (x == -1 && n == 0) return Bytes(std::string());  // as CPython has it
  // A negative number is stored as the complement of -x - 1.
  std::string out = detail::magnitude_bytes(x < 0 ? ~x : x);
  if (out.size() > n) throw_overflow_error("int too big to convert");
  out.resize(n, '\0');
  if (is_signed && n > 0 && static_cast<signed char>(out.back()) < 0) throw_overflow_error("int too big to convert");
  if (x < 0)
    for (char& c : out) c = static_cast<char>(~c);
  if (big) std::ranges::reverse(out);
  return Bytes(std::move(out));
}
template <class T>
Int int_from_bytes(const T& bytes, const Str& byteorder, bool is_signed) {
  const bool big = detail::is_big_endian(byteorder);
  std::string data = detail::bytes_from(bytes, false, false);
  if (big) std::ranges::reverse(data);
  if (!is_signed || data.empty() || static_cast<signed char>(data.back()) >= 0) return detail::int_from_magnitude(data, false);
  for (char& c : data) c = static_cast<char>(~c);
  return ~detail::int_from_magnitude(data, false);
}
template <ByteHandle T>
Int ord(const T& c) {
  if (c.is_none()) throw_type_error("ord() expected string of length 1, but NoneType found");
  if (c.size() != 1) throw_type_error("ord() expected a character, but string of length " + std::to_string(c.size()) + " found");
  return static_cast<unsigned char>(c.view()[0]);
}
template <class A>
  requires(!StrLike<A> && !ByteHandle<A>)
Int ord(const A& x) {
  const Any c(x);
  if (c.is_str()) return ord(c.as_str());
  if (c.template is<Bytes>()) return ord(cast<Bytes>(c));
  if (c.template is<ByteArray>()) return ord(cast<ByteArray>(c));
  throw_type_error("ord() expected string of length 1, but " + type_name_std(c) + " found");
}
namespace detail {
inline Int parse_int_bytes(ByteStore& digits, std::int64_t base) {
  if (Bytes(digits.view()).isascii()) try {
    return parse_int(digits.view(), base);
  } catch (const Raised& e) {
    if (!e.is<ValueError>() || str(e.exc()).view().find("invalid literal") == std::string_view::npos) throw;
  }
  throw_value_error("invalid literal for int() with base " + std::to_string(base) + ": " + digits.py_repr().to_std());
}
}  // namespace detail
template <ByteHandle T>
Int int_(const T& digits, const Int& base) {
  if (digits.is_none()) throw_type_error("int() can't convert non-string with explicit base");
  return detail::parse_int_bytes(*digits.get(), clamp_i64(base));
}

// ---- The dynamic protocol ------------------------------------------------------------------------------------
inline bool ByteStore::py_eq(const Any& other) {
  if (auto* seen = detail::memory_view(other)) return seen->py_eq(Any(this));
  const Ref<ByteStore> o = detail::byte_store(other);
  return o && data == o->data;
}
inline bool ByteStore::py_lt(const Any& other) {
  const Ref<ByteStore> o = detail::byte_store(other);
  return o ? view() < o->view() : Object::py_lt(other);
}
inline bool ByteStore::py_le(const Any& other) {
  const Ref<ByteStore> o = detail::byte_store(other);
  return o ? view() <= o->view() : Object::py_le(other);
}
inline bool ByteStore::py_gt(const Any& other) {
  const Ref<ByteStore> o = detail::byte_store(other);
  return o ? view() > o->view() : Object::py_gt(other);
}
inline bool ByteStore::py_ge(const Any& other) {
  const Ref<ByteStore> o = detail::byte_store(other);
  return o ? view() >= o->view() : Object::py_ge(other);
}
inline bool ByteStore::py_contains(const Any& item) {
  return view().find(*detail::ByteNeedle(item, detail::kBytesNeeded)) != std::string_view::npos;
}
inline Int ByteStore::py_int() { return detail::parse_int_bytes(*this, 10); }
inline double ByteStore::py_float() {
  if (Bytes(view()).isascii()) try {
    return parse_float(view());
  } catch (const Raised& e) {
    if (!e.is<ValueError>()) throw;
  }
  throw_value_error("could not convert string to float: " + py_repr().to_std());
}
namespace detail {
template <class Self>
Any byte_item(const Self& self, const Any& key) {
  if (is_integer(key)) return self[key.as_int()];
  if (auto* s = object_cast<Slice>(key.object())) return self.slice(s->start, s->stop, s->step);
  throw_type_error(std::string(is_array<Self> ? "bytearray" : "byte") + " indices must be integers or slices, not " + type_name_std(key));
}
template <class Self>
bool byte_binop(const Self& self, BinOp op, const Any& other, bool reflected, Any& result) {
  if (op == BinOp::Mul && is_integer(other)) return result = self * other.as_int(), true;
  if (reflected) return false;
  if (op == BinOp::Add && byte_store(other)) return result = self + Bytes(byte_store(other)->view()), true;
  if (op == BinOp::Mod) return result = Self(percent_apply(self.view(), other, true)), true;
  return false;
}
}  // namespace detail
inline Str BytesObj::py_repr() { return detail::byte_repr(data); }
inline Str ByteArrayObj::py_repr() {
  std::string out = "bytearray(";
  detail::append_byte_repr(out, data, true);
  return out += ')';
}
inline Int BytesObj::py_hash() { return hash_raw(Bytes(this)); }
inline Any BytesObj::py_getitem(const Any& key) { return detail::byte_item(Bytes(this), key); }
inline Any ByteArrayObj::py_getitem(const Any& key) { return detail::byte_item(ByteArray(this), key); }
inline void ByteArrayObj::py_setitem(const Any& key, const Any& value) {
  if (detail::is_integer(key)) return ByteArray(this).set(key.as_int(), value);
  if (auto* s = detail::object_cast<Slice>(key.object())) return ByteArray(this).set_slice(s->start, s->stop, s->step, value);
  throw_type_error("bytearray indices must be integers or slices, not " + type_name_std(key));
}
inline void ByteArrayObj::py_delitem(const Any& key) {
  if (detail::is_integer(key)) return ByteArray(this).del_(key.as_int());
  if (auto* s = detail::object_cast<Slice>(key.object())) return ByteArray(this).del_slice(s->start, s->stop, s->step);
  throw_type_error("bytearray indices must be integers or slices, not " + type_name_std(key));
}
inline Iter<Any> BytesObj::py_iter() { return Iter<Any>(Bytes(this)); }
inline Iter<Any> ByteArrayObj::py_iter() { return Iter<Any>(ByteArray(this)); }
inline bool BytesObj::py_binop(BinOp op, const Any& other, bool reflected, Any& result) {
  return detail::byte_binop(Bytes(this), op, other, reflected, result);
}
inline bool ByteArrayObj::py_binop(BinOp op, const Any& other, bool reflected, Any& result) {
  return detail::byte_binop(ByteArray(this), op, other, reflected, result);
}
inline bool ByteArrayObj::py_ibinop(BinOp op, const Any& other, Any& result) {
  const ByteArray self(this);
  if (op == BinOp::Add) self += other;
  else if (op == BinOp::Mul && detail::is_integer(other)) self *= other.as_int();
  else return false;
  result = self;
  return true;
}

template <class Self, class Obj>
Any ByteHandleBase<Self, Obj>::call_method(std::string_view name, const Args& args) const {
  const Self& self = static_cast<const Self&>(*this);
  const auto bind = [&](std::initializer_list<const char*> names, std::size_t required) {
    return BoundArgs(name, args, names, required);
  };
  const auto none = [&] { bind({}, 0); };
  using S = const ByteHandleBase;
  static constexpr std::pair<std::string_view, Self (ByteHandleBase::*)() const> kPlain[] = {
      {"upper", &S::upper}, {"lower", &S::lower}, {"title", &S::title}, {"capitalize", &S::capitalize}, {"swapcase", &S::swapcase}};
  for (const auto& [n, f] : kPlain)
    if (n == name) return none(), (self.*f)();
  static constexpr std::pair<std::string_view, bool (ByteHandleBase::*)() const> kTests[] = {
      {"isdigit", &S::isdigit}, {"isalpha", &S::isalpha}, {"isalnum", &S::isalnum}, {"isspace", &S::isspace},
      {"isupper", &S::isupper}, {"islower", &S::islower}, {"istitle", &S::istitle}, {"isascii", &S::isascii}};
  for (const auto& [n, f] : kTests)
    if (n == name) return none(), (self.*f)();
  if (name == "decode") {
    const auto a = bind({"encoding", "errors"}, 0);
    return decode(a.template get<Str>(0, "utf-8"), a.template get<Str>(1, "strict"));
  }
  if (name == "hex") {
    const auto a = bind({"sep", "bytes_per_sep"}, 0);
    return a.has(0) ? hex(a[0], a.template get<Int>(1, 1)) : hex();
  }
  if (name == "strip") return strip(bind({"bytes"}, 0)[0]);
  if (name == "lstrip") return lstrip(bind({"bytes"}, 0)[0]);
  if (name == "rstrip") return rstrip(bind({"bytes"}, 0)[0]);
  static constexpr std::pair<std::string_view, Int (ByteHandleBase::*)(const Any&, const OptInt&, const OptInt&) const> kFinds[] = {
      {"find", &S::template find<Any>}, {"rfind", &S::template rfind<Any>}, {"index", &S::template index<Any>},
      {"rindex", &S::template rindex<Any>}, {"count", &S::template count<Any>}};
  for (const auto& [n, f] : kFinds)
    if (n == name) {
      const auto a = bind({"sub", "start", "end"}, 1);
      return (self.*f)(a[0], a[1], a[2]);
    }
  if (name == "center" || name == "ljust" || name == "rjust") {
    const auto a = bind({"width", "fillchar"}, 1);
    const Any fill = a.has(1) ? a[1] : Any(b<" ">());
    const Int width = to_index(a[0]);
    return name == "center" ? center(width, fill) : name == "ljust" ? ljust(width, fill) : rjust(width, fill);
  }
  if (name == "split" || name == "rsplit") {
    const auto a = bind({"sep", "maxsplit"}, 0);
    const Int n = a.template get<Int>(1, -1);
    return cast<List<Any>>(name == "split" ? split(a[0], n) : rsplit(a[0], n));
  }
  if (name == "join") return join(bind({"iterable_of_bytes"}, 1)[0]);
  if (name == "replace") {
    const auto a = bind({"old", "new", "count"}, 2);
    return replace(a[0], a[1], a.template get<Int>(2, -1));
  }
  if (name == "startswith" || name == "endswith") {
    const auto a = bind({"prefix", "start", "end"}, 1);
    return name == "startswith" ? startswith(a[0], a[1], a[2]) : endswith(a[0], a[1], a[2]);
  }
  if (name == "splitlines") return cast<List<Any>>(splitlines(truthy(bind({"keepends"}, 0)[0])));
  if (name == "partition") return partition(bind({"sep"}, 1)[0]);
  if (name == "rpartition") return rpartition(bind({"sep"}, 1)[0]);
  if (name == "removeprefix") return removeprefix(bind({"prefix"}, 1)[0]);
  if (name == "removesuffix") return removesuffix(bind({"suffix"}, 1)[0]);
  if (name == "zfill") return zfill(to_index(bind({"width"}, 1)[0]));
  if (name == "expandtabs") return expandtabs(bind({"tabsize"}, 0).template get<Int>(0, 8));
  if (name == "translate") {
    const auto a = bind({"table", "delete"}, 1);
    return a.has(1) ? translate(a[0], a[1]) : translate(a[0]);
  }
  if (name == "fromhex") return fromhex(bind({"string"}, 1).template get<Str>(0));
  if (name == "maketrans") {
    const auto a = bind({"frm", "to"}, 2);
    return maketrans(a[0], a[1]);
  }
  if constexpr (detail::is_array<Self>) {
    if (name == "append") return self.append(bind({"item"}, 1)[0]), Any();
    if (name == "extend") return self.extend(bind({"iterable_of_ints"}, 1)[0]), Any();
    if (name == "insert") {
      const auto a = bind({"index", "item"}, 2);
      return self.insert(to_index(a[0]), a[1]), Any();
    }
    if (name == "pop") {
      const auto a = bind({"index"}, 0);
      return a.has(0) ? self.pop(to_index(a[0])) : self.pop();
    }
    if (name == "remove") return self.remove(bind({"value"}, 1)[0]), Any();
    if (name == "reverse") return none(), self.reverse(), Any();
    if (name == "clear") return none(), self.clear(), Any();
    if (name == "copy") return none(), self.copy();
  }
  return p_->Object::py_call_method(name, args);
}
inline Any BytesObj::py_call_method(std::string_view name, const Args& args) { return Bytes(this).call_method(name, args); }
inline Any ByteArrayObj::py_call_method(std::string_view name, const Args& args) { return ByteArray(this).call_method(name, args); }

// ---- memoryview -----------------------------------------------------------------------------------------------
[[noreturn]] PYRT_COLD inline void ByteArrayObj::in_use() {
  throw_error<BufferError>("Existing exports of data: object cannot be re-sized");
}
inline MemoryViewObj::MemoryViewObj(Ref<ByteStore> store, std::int64_t start, std::int64_t size, std::int64_t step)
    : store_(std::move(store)), start_(start), size_(size), step_(step) {
  if (auto* array = dynamic_cast<ByteArrayObj*>(store_.get())) ++array->views;
}
inline void MemoryViewObj::let_go() noexcept {
  if (auto* array = dynamic_cast<ByteArrayObj*>(store_.get())) --array->views;
  store_ = {};
}
[[noreturn]] PYRT_COLD inline void MemoryViewObj::is_released() {
  throw_value_error("operation forbidden on released memoryview object");
}
inline std::string_view MemoryViewObj::view() const {
  if (step_ != 1 && size() > 1) throw_error<BufferError>("memoryview: underlying buffer is not C-contiguous");
  return store().view().substr(static_cast<std::size_t>(start_), static_cast<std::size_t>(size_));
}
inline std::string MemoryViewObj::copy() const {
  if (step_ == 1) return std::string(view());
  std::string out;
  out.reserve(static_cast<std::size_t>(size()));
  for (std::int64_t i = 0; i < size_; ++i) out += at(i);
  return out;
}
inline void MemoryViewObj::check_writable() const {
  if (!writable()) throw_type_error("cannot modify read-only memory");
}
inline Str MemoryViewObj::py_repr() {
  char text[48];
  std::snprintf(text, sizeof text, "<%smemory at 0x%012llx>", store_ ? "" : "released ",
                static_cast<unsigned long long>(reinterpret_cast<std::uintptr_t>(this)));
  return Str(std::string(text));
}
inline Int MemoryViewObj::py_hash() {
  if (writable()) throw_value_error("cannot hash writable memoryview object");
  return hash_raw(Bytes(copy()));
}
inline bool MemoryViewObj::py_eq(const Any& other) {
  if (other.object() == this) return true;
  if (!store_) return false;
  if (const auto* view = detail::memory_view(other)) return view->store_ && copy() == view->copy();
  const Ref<ByteStore> o = detail::byte_store(other);
  return o && (step_ == 1 ? view() == o->view() : copy() == o->data);
}
inline Iter<Any> MemoryViewObj::py_iter() { return Iter<Any>(MemoryView(this)); }
inline Any MemoryViewObj::py_getitem(const Any& key) {
  if (detail::is_integer(key)) return MemoryView(this)[key.as_int()];
  if (auto* s = detail::object_cast<Slice>(key.object())) return MemoryView(this).slice(s->start, s->stop, s->step);
  throw_type_error("memoryview: invalid slice key");
}
inline void MemoryViewObj::py_setitem(const Any& key, const Any& value) {
  check_writable();
  if (detail::is_integer(key)) return MemoryView(this).set(key.as_int(), value);
  if (auto* s = detail::object_cast<Slice>(key.object())) return MemoryView(this).set_slice(s->start, s->stop, s->step, value);
  throw_type_error("memoryview: invalid slice key");
}

inline MemoryViewObj& MemoryView::need(const char* name) const {
  if (!p_) [[unlikely]] {
    const std::string_view m(name);
    if (m == "len") throw_type_error("object of type 'NoneType' has no len()");
    if (m == "iter") throw_type_error("'NoneType' object is not iterable");
    if (m == "[]") throw_type_error("'NoneType' object is not subscriptable");
    if (m == "[]=") throw_type_error("'NoneType' object does not support item assignment");
    throw_attribute_error("NoneType", name);
  }
  return *p_;
}
namespace detail {
inline std::int64_t view_position(const Int& i, std::int64_t size) {
  std::int64_t at = clamp_i64(i);
  if (at < 0) at += size;
  if (at < 0 || at >= size) throw_index_error("index out of bounds on dimension 1");
  return at;
}
}  // namespace detail
inline Int MemoryView::operator[](const Int& i) const {
  const MemoryViewObj& v = need("[]");
  return static_cast<unsigned char>(v.at(detail::view_position(i, v.size())));
}
inline MemoryView MemoryView::slice(const OptInt& start, const OptInt& stop, const OptInt& step) const {
  const MemoryViewObj& v = need("[]");
  const SliceRange r = resolve_slice(start, stop, step, v.size());
  return MemoryView(new MemoryViewObj(v.owner(), v.start() + r.start * v.step(), r.count, r.step * v.step()));
}
template <class V>
void MemoryView::set(const Int& i, const V& value) const {
  const MemoryViewObj& v = need("[]=");
  v.check_writable();
  char& place = v.at(detail::view_position(i, v.size()));
  if (!detail::is_integer_value(value)) throw_type_error("memoryview: invalid type for format 'B'");
  place = detail::byte_value(value, "memoryview: invalid value for format 'B'");
}
template <class X>
void MemoryView::set_slice(const OptInt& start, const OptInt& stop, const OptInt& step, const X& items) const {
  const MemoryViewObj& v = need("[]=");
  v.check_writable();
  std::string with;                                           // a copy: both may be the same bytes
  if (const auto* from = detail::memory_view(items)) with = from->copy();
  else with = *detail::ByteView(items);
  const MemoryView to = slice(start, stop, step);
  if (to.size() != static_cast<std::int64_t>(with.size()))
    throw_value_error("memoryview assignment: lvalue and rvalue have different structures");
  for (std::size_t i = 0; i < with.size(); ++i) to.get()->at(static_cast<std::int64_t>(i)) = with[i];
}
template <class T>
bool MemoryView::contains(const T& item) const {
  for (const Int& one : *this)
    if (eq(one, item)) return true;
  return false;
}
inline Bytes MemoryView::tobytes() const { return Bytes(need("tobytes").copy()); }
inline List<Int> MemoryView::tolist() const { return List<Int>::make(*this); }
template <class T>
MemoryView memoryview_(const T& x) {
  if (const MemoryViewObj* v = detail::memory_view(x)) return MemoryView(new MemoryViewObj(v->owner(), v->start(), v->size(), v->step()));
  Ref<ByteStore> store = detail::byte_store(x);
  if (!store) detail::wrong_bytes("memoryview: a bytes-like object is required, not '{}'", x);
  const auto size = static_cast<std::int64_t>(store->data.size());
  return MemoryView(new MemoryViewObj(std::move(store), 0, size, 1));
}

inline Any MemoryViewObj::py_getattr(std::string_view name) {
  const MemoryView self(this);
  if (name == "nbytes") return self.nbytes();
  if (name == "itemsize") return self.itemsize();
  if (name == "ndim") return self.ndim();
  if (name == "format") return self.format();
  if (name == "readonly") return self.readonly();
  if (name == "contiguous") return self.contiguous();
  if (name == "obj") return self.obj();
  return Object::py_getattr(name);
}
inline Any MemoryViewObj::py_call_method(std::string_view name, const Args& args) {
  const MemoryView self(this);
  if (name == "hex") {
    const BoundArgs a("hex", args, {"sep", "bytes_per_sep"}, 0);
    return a.has(0) ? self.hex(a[0], a.get<Int>(1, 1)) : self.hex();
  }
  if (name == "tobytes") return BoundArgs(name, args, {}, 0), self.tobytes();
  if (name == "tolist") return BoundArgs(name, args, {}, 0), self.tolist();
  if (name == "release") return BoundArgs(name, args, {}, 0), self.release(), Any();
  return Object::py_call_method(name, args);
}

}  // namespace py
