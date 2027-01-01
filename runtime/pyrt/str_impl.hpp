// Str: storage, indexing and methods.
#pragma once

#include "exceptions_impl.hpp"
#include "str_unicode.hpp"

namespace py {

// ---- UTF-8 -------------------------------------------------------------------
inline char32_t utf8_decode(const char*& p) noexcept {
  const auto byte = [&](int i) { return static_cast<char32_t>(static_cast<unsigned char>(p[i])); };
  const char32_t b = byte(0);
  if (b < 0x80) {
    p += 1;
    return b;
  }
  if (b < 0xE0) {
    const char32_t c = (b & 0x1F) << 6 | (byte(1) & 0x3F);
    p += 2;
    return c;
  }
  if (b < 0xF0) {
    const char32_t c = (b & 0x0F) << 12 | (byte(1) & 0x3F) << 6 | (byte(2) & 0x3F);
    p += 3;
    return c;
  }
  const char32_t c = (b & 0x07) << 18 | (byte(1) & 0x3F) << 12 | (byte(2) & 0x3F) << 6 | (byte(3) & 0x3F);
  p += 4;
  return c;
}
inline void utf8_append(std::string& out, char32_t c) {
  if (c < 0x80) {
    out += static_cast<char>(c);
  } else if (c < 0x800) {
    out += static_cast<char>(0xC0 | c >> 6);
    out += static_cast<char>(0x80 | (c & 0x3F));
  } else if (c < 0x10000) {
    out += static_cast<char>(0xE0 | c >> 12);
    out += static_cast<char>(0x80 | (c >> 6 & 0x3F));
    out += static_cast<char>(0x80 | (c & 0x3F));
  } else {
    out += static_cast<char>(0xF0 | c >> 18);
    out += static_cast<char>(0x80 | (c >> 12 & 0x3F));
    out += static_cast<char>(0x80 | (c >> 6 & 0x3F));
    out += static_cast<char>(0x80 | (c & 0x3F));
  }
}
inline std::size_t utf8_length(std::string_view s) noexcept {
  std::size_t n = 0;
  for (const char c : s) n += (static_cast<unsigned char>(c) & 0xC0) != 0x80;  // vectorises
  return n;
}
inline std::int64_t hash_bytes(std::string_view s) noexcept {
  // Eight bytes at a time through a 128-bit multiply (like wyhash).
  const auto mix = [](std::uint64_t a, std::uint64_t b) {
    const detail::u128 m = static_cast<detail::u128>(a) * b;
    return static_cast<std::uint64_t>(m) ^ static_cast<std::uint64_t>(m >> 64);
  };
  std::uint64_t h = 0x9E3779B97F4A7C15u ^ s.size();
  const char* p = s.data();
  std::size_t n = s.size();
  for (; n >= 8; p += 8, n -= 8) {
    std::uint64_t w;
    std::memcpy(&w, p, 8);
    h = mix(h ^ w, 0xA0761D6478BD642Fu);
  }
  std::uint64_t w = 0;
  for (std::size_t i = 0; i < n; ++i) w |= static_cast<std::uint64_t>(static_cast<unsigned char>(p[i])) << (8 * i);
  h = mix(h ^ w, 0xE7037ED1A0B428DBu);
  const auto r = static_cast<std::int64_t>(h);
  return r == 0 || r == -1 ? 1 : r;
}

// ---- Character properties ------------------------------------------------------
namespace unicode {

// The flags of str_unicode.hpp for any character.
inline std::uint32_t properties(char32_t c) noexcept {
  if (c < 0x80) {
    if (c >= 'a' && c <= 'z') return kAlpha | kLower | kPrintable | kIdStart | kIdContinue;
    if (c >= 'A' && c <= 'Z') return kAlpha | kUpper | kPrintable | kIdStart | kIdContinue;
    if (c >= '0' && c <= '9') return kDecimal | kPrintable | kIdContinue;
    if (c == '_') return kPrintable | kIdStart | kIdContinue;
    if (c == ' ') return kSpace | kPrintable;
    if (c == '\'' || c == '.' || c == ':' || c == '^' || c == '`') return kPrintable | kCaseIgnorable;
    if (c < 0x20) return (c >= 9 && c <= 13) || c >= 0x1C ? +kSpace : 0;
    return c == 0x7F ? 0 : +kPrintable;
  }
  constexpr std::uint32_t kMask = (1u << 21) - 1;
  const auto* run = std::upper_bound(std::begin(kRuns), std::end(kRuns), c,
                                     [](char32_t x, std::uint32_t r) { return x < (r & kMask); });
  return run[-1] & ~kMask;
}
inline bool is(char32_t c, std::uint32_t flag) noexcept { return (properties(c) & flag) != 0; }
inline std::uint32_t case_of(char32_t c) noexcept { return properties(c) & kCaseMask; }

template <std::size_t N, std::size_t M>
void append_mapped(std::string& out, char32_t c, const CaseRun (&runs)[N], const CaseSpecial (&specials)[M]) {
  const auto* s = std::lower_bound(std::begin(specials), std::end(specials), c,
                                   [](const CaseSpecial& e, char32_t x) { return e.from < x; });
  if (s != std::end(specials) && s->from == c) {
    for (const char32_t x : s->to)
      if (x) utf8_append(out, x);
    return;
  }
  const auto v = static_cast<std::int32_t>(c);
  // Runs of different strides may interleave, so look at the few before v.
  const auto* r = std::upper_bound(std::begin(runs), std::end(runs), v,
                                   [](std::int32_t x, const CaseRun& e) { return x < e.first; });
  for (int i = 0; i < 4 && r != std::begin(runs); ++i) {
    --r;
    if (v <= r->last && (v - r->first) % r->stride == 0) return utf8_append(out, static_cast<char32_t>(v + r->delta));
  }
  utf8_append(out, c);
}
inline void append_lower(std::string& out, char32_t c) {
  if (c < 0x80) out += static_cast<char>(c >= 'A' && c <= 'Z' ? c + 32 : c);
  else append_mapped(out, c, kLower_, kLowerSpecial);
}
inline void append_upper(std::string& out, char32_t c) {
  if (c < 0x80) out += static_cast<char>(c >= 'a' && c <= 'z' ? c - 32 : c);
  else append_mapped(out, c, kUpper_, kUpperSpecial);
}
inline void append_title(std::string& out, char32_t c) {
  if (c < 0x80) append_upper(out, c);
  else append_mapped(out, c, kTitle_, kTitleSpecial);
}
inline void append_fold(std::string& out, char32_t c) {
  if (c < 0x80) append_lower(out, c);
  else append_mapped(out, c, kFold_, kFoldSpecial);
}

}  // namespace unicode

// ---- Storage --------------------------------------------------------------------
inline StrObj* StrObj::alloc(std::size_t capacity) {
  auto* p = new (capacity + 1) StrObj;
  p->capacity = capacity;
  p->data()[0] = '\0';
  return p;
}
inline Str StrObj::py_type_name() { return "str"; }

namespace detail {
// "" and the single ASCII characters, never freed.
struct CommonStrings {
  StrObj* empty;
  StrObj* ascii[128];
  CommonStrings() {
    empty = StrObj::alloc(0);
    empty->py_incref();
    for (int i = 0; i < 128; ++i) {
      ascii[i] = StrObj::alloc(1);
      ascii[i]->py_incref();
      ascii[i]->data()[0] = static_cast<char>(i);
      ascii[i]->data()[1] = '\0';
      ascii[i]->size = ascii[i]->length = 1;
    }
  }
};
inline const CommonStrings& common_strings() {
  static const CommonStrings strings;
  return strings;
}

// A new string from a piece of text whose length in code points is known.
inline Str str_piece(std::string_view bytes, std::size_t length) {
  if (bytes.size() <= 1) {
    if (bytes.empty()) return Str(common_strings().empty);
    if (static_cast<unsigned char>(bytes[0]) < 0x80) return Str::from_ascii(bytes[0]);
  }
  StrObj* p = StrObj::alloc(bytes.size());
  std::memcpy(p->data(), bytes.data(), bytes.size());
  p->data()[bytes.size()] = '\0';
  p->size = bytes.size();
  p->length = length;
  return Str(p);
}
// A piece of s: needs no counting when s is ASCII.
inline Str str_part(const StrObj& s, std::string_view bytes) {
  return str_piece(bytes, s.ascii() ? bytes.size() : utf8_length(bytes));
}
}  // namespace detail

inline Str::Str(std::string_view s) : Str(detail::str_piece(s, s.size() <= 1 ? s.size() : utf8_length(s))) {}
namespace detail {
struct KnownLiteral {
  const char* at;
  StrObj* made;  // kept for good, or until another literal needs the place
};
inline KnownLiteral known_literals[512];
}  // namespace detail
inline StrObj* Str::known(const char* literal, std::size_t size) {
  if (size <= 1 && (size == 0 || static_cast<unsigned char>(*literal) < 0x80))
    return size ? detail::common_strings().ascii[static_cast<unsigned char>(*literal)] : detail::common_strings().empty;
  const auto where = reinterpret_cast<std::uintptr_t>(literal);
  detail::KnownLiteral& place = detail::known_literals[(where ^ where >> 9) % 512];
  // The text is compared, too: an array that is no literal can change.
  if (place.at == literal && place.made->size == size && std::memcmp(place.made->data(), literal, size) == 0) return place.made;
  const Str made(std::string_view(literal, size));
  made.p_->py_incref();
  if (place.made) place.made->py_decref();
  place = {literal, made.p_};
  return made.p_;
}
inline Str Str::from_ascii(char c) noexcept { return Str(detail::common_strings().ascii[static_cast<unsigned char>(c)]); }
inline Str Str::from_code_point(char32_t c) {
  if (c < 0x80) return from_ascii(static_cast<char>(c));
  std::string s;
  utf8_append(s, c);
  return detail::str_piece(s, 1);
}
inline Str Str::uninit(std::size_t bytes, std::size_t length) {
  if (bytes == 0) return Str(detail::common_strings().empty);
  StrObj* p = StrObj::alloc(bytes);
  p->data()[bytes] = '\0';
  p->size = bytes;
  p->length = length;
  return Str(p);
}
[[noreturn]] PYRT_COLD inline void Str::none_error(const char* method) {
  if (std::string_view(method) == "len") throw_type_error("object of type 'NoneType' has no len()");
  if (std::string_view(method) == "[]") throw_type_error("'NoneType' object is not subscriptable");
  if (std::string_view(method) == "str") throw_type_error("expected str, got NoneType");
  throw_attribute_error("NoneType", method);
}

inline Str& Str::operator+=(const Str& b) {
  if (!p_ || !b.p_) [[unlikely]] {
    if (p_) throw_type_error("can only concatenate str (not \"NoneType\") to str");
    throw_type_error(std::string("unsupported operand type(s) for +: 'NoneType' and '") + (b.p_ ? "str'" : "NoneType'"));
  }
  const std::size_t n = b.p_->size, old = p_->size;
  if (n == 0) return *this;
  if (old == 0) return *this = b;
  if (p_->py_refcount() == 1 && b.p_ != p_) {
    if (p_->capacity - old >= n) {
      std::memcpy(p_->data() + old, b.p_->data(), n + 1);
      p_->size += n;
      p_->length += b.p_->length;
      p_->hash = 0;
      delete[] std::exchange(p_->index, nullptr);
      return *this;
    }
  }
  // Leave room to grow only when this string is being built up in place.
  StrObj* r = StrObj::alloc(p_->py_refcount() == 1 ? (old + n) * 3 / 2 + 16 : old + n);
  std::memcpy(r->data(), p_->data(), old);
  std::memcpy(r->data() + old, b.p_->data(), n + 1);
  r->size = old + n;
  r->length = p_->length + b.p_->length;
  return *this = Str(r);
}

inline Str Str::repeat(const Int& count) const {
  if (!p_) throw_type_error("unsupported operand type(s) for *: 'NoneType' and 'int'");
  const std::int64_t n = clamp_i64(count);
  if (n <= 0 || p_->size == 0) return "";
  if (n == 1) return *this;
  if (static_cast<std::uint64_t>(n) > (std::uint64_t{1} << 40) / p_->size) throw_new<MemoryError>();
  const std::size_t size = p_->size, total = size * static_cast<std::size_t>(n);
  Str r = uninit(total, p_->length * static_cast<std::size_t>(n));
  char* d = r.p_->data();
  if (size == 1) {
    std::memset(d, p_->data()[0], total);
  } else {
    std::memcpy(d, p_->data(), size);
    for (std::size_t done = size; done < total; done *= 2) std::memcpy(d + done, d, std::min(done, total - done));
  }
  return r;
}

// ---- Comparison and hashing --------------------------------------------------------
inline bool str_equal(const Str& a, const Str& b) noexcept {
  const StrObj *x = a.get(), *y = b.get();
  if (x == y) return true;
  return x && y && x->size == y->size && std::memcmp(x->data(), y->data(), x->size) == 0;
}
// UTF-8 orders like the code points it encodes.
inline int str_compare(const Str& a, const Str& b) { return a.view().compare(b.view()); }

// ---- Positions ------------------------------------------------------------------------
inline std::int64_t clamp_i64(const Int& v) noexcept {
  if (v.fits_i64()) return v.to_i64();
  return v < 0 ? std::numeric_limits<std::int64_t>::min() / 2 : std::numeric_limits<std::int64_t>::max() / 2;
}
inline SliceRange resolve_slice(const OptInt& start, const OptInt& stop, const OptInt& step, std::int64_t n) {
  const std::int64_t k = step.is_none() ? 1 : std::max(clamp_i64(*step), -std::numeric_limits<std::int64_t>::max());
  if (k == 0) throw_value_error("slice step cannot be zero");
  const auto bound = [&](const OptInt& v, std::int64_t fallback) {
    if (v.is_none()) return fallback;
    std::int64_t i = clamp_i64(*v);
    if (i < 0) i = i < -n ? -1 : i + n;
    return k > 0 ? std::clamp<std::int64_t>(i, 0, n) : std::clamp<std::int64_t>(i, -1, n - 1);
  };
  SliceRange r{bound(start, k > 0 ? 0 : n - 1), bound(stop, k > 0 ? n : -1), k, 0};
  if (k > 0 && r.start < r.stop) r.count = (r.stop - r.start - 1) / k + 1;
  if (k < 0 && r.stop < r.start) r.count = (r.start - r.stop - 1) / -k + 1;
  return r;
}

inline std::size_t Str::byte_offset(std::int64_t i) const {
  const auto at = static_cast<std::size_t>(i);
  if (p_->ascii()) return at;
  if (at >= p_->length) return p_->size;
  const char* d = p_->data();
  if (!p_->index && p_->length > 64) {
    auto* index = new std::uint32_t[p_->length / 64 + 1];
    std::size_t byte = 0;
    for (std::size_t c = 0; c < p_->length; ++c) {
      if (c % 64 == 0) index[c / 64] = static_cast<std::uint32_t>(byte);
      byte += utf8_width(d[byte]);
    }
    p_->index = index;
  }
  std::size_t byte = p_->index ? p_->index[at / 64] : 0;
  for (std::size_t c = p_->index ? at % 64 : at; c > 0; --c) byte += utf8_width(d[byte]);
  return byte;
}
inline char32_t Str::code_point(std::int64_t i) const {
  const char* p = p_->data() + byte_offset(i);
  return utf8_decode(p);
}
template <std::same_as<Any> A>
Str Str::operator[](const A& key) const { return cast<Str>(Any(*this).getitem(key)); }
inline Str Str::operator[](const Int& index) const {
  const StrObj& s = *need("[]");
  const auto n = static_cast<std::int64_t>(s.length);
  std::int64_t i = clamp_i64(index);
  if (i < 0) i += n;
  if (i < 0 || i >= n) [[unlikely]] throw_index_error("string index out of range");
  if (s.ascii()) return from_ascii(s.data()[i]);
  return from_code_point(code_point(i));
}
inline Str Str::slice(const OptInt& start, const OptInt& stop, const OptInt& step) const {
  const StrObj& s = *need("[]");
  const SliceRange r = resolve_slice(start, stop, step, static_cast<std::int64_t>(s.length));
  if (r.count == 0) return "";
  if (r.step == 1) {
    if (static_cast<std::size_t>(r.count) == s.length) return *this;
    const std::size_t from = byte_offset(r.start), to = byte_offset(r.start + r.count);
    return detail::str_piece(s.view().substr(from, to - from), static_cast<std::size_t>(r.count));
  }
  if (s.ascii()) {
    if (r.count == 1) return from_ascii(s.data()[r.start]);
    Str out = uninit(static_cast<std::size_t>(r.count), static_cast<std::size_t>(r.count));
    for (std::int64_t i = 0; i < r.count; ++i) out.p_->data()[i] = s.data()[r.start + i * r.step];
    return out;
  }
  std::string out;
  for (std::int64_t i = 0; i < r.count; ++i) utf8_append(out, code_point(r.start + i * r.step));
  return out;
}
inline StrIterator Str::begin() const {
  if (!p_) throw_type_error("'NoneType' object is not iterable");
  return {*this, 0};
}
inline StrIterator Str::end() const { return {Str(), p_->size}; }
inline Str StrIterator::operator*() const {
  const char* p = s_.get()->data() + pos_;
  if (static_cast<unsigned char>(*p) < 0x80) return Str::from_ascii(*p);
  return Str::from_code_point(utf8_decode(p));
}
inline StrIterator& StrIterator::operator++() {
  pos_ += utf8_width(s_.get()->data()[pos_]);
  return *this;
}

// ---- Searching ------------------------------------------------------------------------
namespace detail {
// The bytes of s[start:end] and where they begin.  `valid` is false when start
// lies beyond the end, where not even "" is found.
struct Window {
  std::string_view bytes;
  std::size_t offset = 0;
  bool valid = true;
};
inline Window window(const Str& s, const OptInt& start, const OptInt& end) {
  if (start.is_none() && end.is_none()) return {s.get()->view(), 0, true};
  const auto n = static_cast<std::int64_t>(s.get()->length);
  const auto position = [&](const OptInt& v, std::int64_t fallback) {
    if (v.is_none()) return fallback;
    const std::int64_t i = clamp_i64(*v);
    return i < 0 ? std::max<std::int64_t>(i + n, 0) : i;
  };
  const std::int64_t a = position(start, 0), b = std::min(position(end, n), n);
  if (a > b) return {{}, 0, false};
  const std::size_t from = s.byte_offset(a), to = s.byte_offset(b);
  return {s.get()->view().substr(from, to - from), from, true};
}
inline std::string_view operand(const Str& s, const char* method) {
  if (s.is_none()) throw_type_error(std::string(method) + "() argument must be str, not None");
  return s.get()->view();
}
inline Int found_at(const Str& s, const Window& w, std::size_t pos) {
  if (pos == std::string_view::npos) return -1;
  const std::string_view before = s.get()->view().substr(0, w.offset + pos);
  return s.get()->ascii() ? before.size() : utf8_length(before);
}
}  // namespace detail

inline bool Str::contains(const Str& sub) const {
  if (!p_) throw_type_error("argument of type 'NoneType' is not iterable");
  if (!sub.p_) throw_type_error("'in <string>' requires string as left operand, not NoneType");
  return p_->view().find(sub.p_->view()) != std::string_view::npos;
}
inline Int Str::find(const Str& sub, const OptInt& start, const OptInt& end) const {
  need("find");
  const auto w = detail::window(*this, start, end);
  return w.valid ? detail::found_at(*this, w, w.bytes.find(detail::operand(sub, "find"))) : Int(-1);
}
inline Int Str::rfind(const Str& sub, const OptInt& start, const OptInt& end) const {
  need("rfind");
  const auto w = detail::window(*this, start, end);
  return w.valid ? detail::found_at(*this, w, w.bytes.rfind(detail::operand(sub, "rfind"))) : Int(-1);
}
inline Int Str::index(const Str& sub, const OptInt& start, const OptInt& end) const {
  need("index");
  const Int i = find(sub, start, end);
  if (i < 0) throw_value_error("substring not found");
  return i;
}
inline Int Str::rindex(const Str& sub, const OptInt& start, const OptInt& end) const {
  need("rindex");
  const Int i = rfind(sub, start, end);
  if (i < 0) throw_value_error("substring not found");
  return i;
}
inline Int Str::count(const Str& sub, const OptInt& start, const OptInt& end) const {
  need("count");
  const auto w = detail::window(*this, start, end);
  const std::string_view needle = detail::operand(sub, "count");
  if (!w.valid) return 0;
  if (needle.empty()) return utf8_length(w.bytes) + 1;
  std::int64_t n = 0;
  for (std::size_t i = 0; (i = w.bytes.find(needle, i)) != std::string_view::npos; i += needle.size()) ++n;
  return n;
}
inline bool Str::startswith(const Str& prefix, const OptInt& start, const OptInt& end) const {
  need("startswith");
  const auto w = detail::window(*this, start, end);
  return w.valid && w.bytes.starts_with(detail::operand(prefix, "startswith"));
}
inline bool Str::endswith(const Str& suffix, const OptInt& start, const OptInt& end) const {
  need("endswith");
  const auto w = detail::window(*this, start, end);
  return w.valid && w.bytes.ends_with(detail::operand(suffix, "endswith"));
}
namespace detail {
// Applies test to a str, or to each str of a tuple until one succeeds.
template <class T, class F>
bool any_affix(const T& x, const char* method, F test) {
  if constexpr (std::same_as<T, Any>) {
    if (x.is_str()) return test(x.as_str());
    if (!x.template is<VTuple<Any>>())
      throw_type_error(std::string(method) + " first arg must be str or a tuple of str, not " + type_name_std(x));
  }
  for (const auto& item : x)
    if (test(cast<Str>(item))) return true;
  return false;
}
template <class... Ts, class F>
bool any_affix(const Tuple<Ts...>& x, const char*, F test) {
  return [&]<std::size_t... I>(std::index_sequence<I...>) {
    return (test(cast<Str>(get<I>(x))) || ...);
  }(std::index_sequence_for<Ts...>());
}
}  // namespace detail
template <class T>
  requires(!std::convertible_to<const T&, Str>)
bool Str::startswith(const T& prefixes, const OptInt& start, const OptInt& end) const {
  return detail::any_affix(prefixes, "startswith", [&](const Str& s) { return startswith(s, start, end); });
}
template <class T>
  requires(!std::convertible_to<const T&, Str>)
bool Str::endswith(const T& suffixes, const OptInt& start, const OptInt& end) const {
  return detail::any_affix(suffixes, "endswith", [&](const Str& s) { return endswith(s, start, end); });
}

// ---- Case --------------------------------------------------------------------------------
namespace detail {
template <class F>
Str map_ascii(const StrObj& s, F f) {
  if (s.size == 0) return "";
  Str r = Str::uninit(s.size, s.length);
  char* d = r.get()->data();
  const char* p = s.data();
  for (std::size_t i = 0; i < s.size; ++i) d[i] = f(p[i]);
  return r;
}
inline char ascii_lower(char c) { return c >= 'A' && c <= 'Z' ? static_cast<char>(c + 32) : c; }
inline char ascii_upper(char c) { return c >= 'a' && c <= 'z' ? static_cast<char>(c - 32) : c; }

// Calls f(out, c, position) for every character.
template <class F>
Str map_chars(std::string_view s, F f) {
  std::string out;
  out.reserve(s.size());
  for (const char *p = s.data(), *end = p + s.size(); p != end;) {
    const char* at = p;
    const char32_t c = utf8_decode(p);
    f(out, c, at);
  }
  return out;
}
// Lower case, with the Greek sigma's special form at the end of a word.
inline void lower_in_context(std::string& out, char32_t c, const char* at, std::string_view s) {
  if (c != 0x3A3) return unicode::append_lower(out, c);
  const auto cased = [](char32_t x) { return unicode::case_of(x) != 0; };
  bool before = false, after = false;
  for (const char* p = at; p != s.data();) {
    do --p;
    while ((static_cast<unsigned char>(*p) & 0xC0) == 0x80);
    const char* q = p;
    const char32_t x = utf8_decode(q);
    if (unicode::is(x, unicode::kCaseIgnorable)) continue;
    before = cased(x);
    break;
  }
  for (const char* p = at + 2; p != s.data() + s.size();) {
    const char32_t x = utf8_decode(p);
    if (unicode::is(x, unicode::kCaseIgnorable)) continue;
    after = cased(x);
    break;
  }
  utf8_append(out, before && !after ? 0x3C2 : 0x3C3);
}
}  // namespace detail

inline Str Str::lower() const {
  const StrObj& s = *need("lower");
  if (s.ascii()) return detail::map_ascii(s, detail::ascii_lower);
  return detail::map_chars(s.view(), [&](std::string& out, char32_t c, const char* at) {
    detail::lower_in_context(out, c, at, s.view());
  });
}
inline Str Str::upper() const {
  const StrObj& s = *need("upper");
  if (s.ascii()) return detail::map_ascii(s, detail::ascii_upper);
  return detail::map_chars(s.view(), [](std::string& out, char32_t c, const char*) { unicode::append_upper(out, c); });
}
inline Str Str::casefold() const {
  const StrObj& s = *need("casefold");
  if (s.ascii()) return detail::map_ascii(s, detail::ascii_lower);
  return detail::map_chars(s.view(), [](std::string& out, char32_t c, const char*) { unicode::append_fold(out, c); });
}
inline Str Str::title() const {
  const StrObj& s = *need("title");
  bool in_word = false;
  return detail::map_chars(s.view(), [&](std::string& out, char32_t c, const char* at) {
    if (in_word) detail::lower_in_context(out, c, at, s.view());
    else unicode::append_title(out, c);
    in_word = unicode::case_of(c) != 0;
  });
}
inline Str Str::capitalize() const {
  const StrObj& s = *need("capitalize");
  return detail::map_chars(s.view(), [&](std::string& out, char32_t c, const char* at) {
    if (at == s.data()) unicode::append_title(out, c);
    else detail::lower_in_context(out, c, at, s.view());
  });
}
inline Str Str::swapcase() const {
  const StrObj& s = *need("swapcase");
  return detail::map_chars(s.view(), [&](std::string& out, char32_t c, const char* at) {
    const auto kind = unicode::case_of(c);
    if (kind == unicode::kUpper) detail::lower_in_context(out, c, at, s.view());
    else if (kind == unicode::kLower) unicode::append_upper(out, c);
    else utf8_append(out, c);
  });
}

// ---- Classification ----------------------------------------------------------------------
namespace detail {
// Is there at least one character, and do all satisfy the test?
template <class F>
bool all_chars(std::string_view s, F test) {
  for (const char *p = s.data(), *end = p + s.size(); p != end;)
    if (!test(unicode::properties(utf8_decode(p)))) return false;
  return !s.empty();
}
}  // namespace detail
inline bool Str::isalpha() const {
  return detail::all_chars(need("isalpha")->view(), [](std::uint32_t f) { return (f & unicode::kAlpha) != 0; });
}
inline bool Str::isalnum() const {
  return detail::all_chars(need("isalnum")->view(), [](std::uint32_t f) { return (f & (unicode::kAlpha | unicode::kNumberMask)) != 0; });
}
inline bool Str::isdecimal() const {
  return detail::all_chars(need("isdecimal")->view(), [](std::uint32_t f) { return (f & unicode::kNumberMask) == unicode::kDecimal; });
}
inline bool Str::isdigit() const {
  return detail::all_chars(need("isdigit")->view(), [](std::uint32_t f) { return (f & unicode::kNumberMask) >= unicode::kDigit; });
}
inline bool Str::isnumeric() const {
  return detail::all_chars(need("isnumeric")->view(), [](std::uint32_t f) { return (f & unicode::kNumberMask) != 0; });
}
inline bool Str::isspace() const {
  return detail::all_chars(need("isspace")->view(), [](std::uint32_t f) { return (f & unicode::kSpace) != 0; });
}
inline bool Str::isprintable() const {
  const auto s = need("isprintable")->view();
  return s.empty() || detail::all_chars(s, [](std::uint32_t f) { return (f & unicode::kPrintable) != 0; });
}
inline bool Str::isidentifier() const {
  std::uint32_t wanted = unicode::kIdStart;
  return detail::all_chars(need("isidentifier")->view(), [&](std::uint32_t f) { return (f & std::exchange(wanted, +unicode::kIdContinue)) != 0; });
}
inline bool Str::islower() const {
  bool cased = false;
  return detail::all_chars(need("islower")->view(), [&](std::uint32_t f) {
    cased |= (f & unicode::kCaseMask) == unicode::kLower;
    return (f & unicode::kUpper) == 0;  // neither upper nor title case
  }) && cased;
}
inline bool Str::isupper() const {
  bool cased = false;
  return detail::all_chars(need("isupper")->view(), [&](std::uint32_t f) {
    cased |= (f & unicode::kCaseMask) == unicode::kUpper;
    return (f & unicode::kLower) == 0;  // neither lower nor title case
  }) && cased;
}
inline bool Str::istitle() const {
  bool cased = false, in_word = false;
  return detail::all_chars(need("istitle")->view(), [&](std::uint32_t f) {
    const auto kind = f & unicode::kCaseMask;
    const bool ok = kind == 0 || (kind == unicode::kLower) == in_word;
    in_word = kind != 0;
    cased |= in_word;
    return ok;
  }) && cased;
}

// ---- Trimming, padding, replacing ------------------------------------------------------------
namespace detail {
enum Side { kLeft = 1, kRight = 2, kBoth = 3 };
inline Str strip(const Str& s, const Str& chars, int side) {
  const StrObj& o = *s.get();
  std::string_view v = o.view();
  if (chars.is_none() && o.ascii()) {
    if (side & kLeft)
      while (!v.empty() && is_ascii_space(v.front())) v.remove_prefix(1);
    if (side & kRight)
      while (!v.empty() && is_ascii_space(v.back())) v.remove_suffix(1);
  } else {
    const auto drop = [&](std::string_view c) {
      if (!chars.is_none()) return chars.get()->view().find(c) != std::string_view::npos;
      const char* p = c.data();
      return unicode::is(utf8_decode(p), unicode::kSpace);
    };
    if (side & kLeft)
      while (!v.empty() && drop(v.substr(0, utf8_width(v[0])))) v.remove_prefix(utf8_width(v[0]));
    if (side & kRight)
      while (!v.empty()) {
        std::size_t i = v.size() - 1;
        while ((static_cast<unsigned char>(v[i]) & 0xC0) == 0x80) --i;
        if (!drop(v.substr(i))) break;
        v = v.substr(0, i);
      }
  }
  return v.size() == o.size ? s : str_part(o, v);
}
inline Str pad(const Str& s, std::int64_t left, std::int64_t right, const Str& fill) {
  const std::string_view f = fill.view();
  if (fill.get()->length != 1) throw_type_error("The fill character must be exactly one character long");
  if (left <= 0 && right <= 0) return s;
  std::string out;
  for (; left > 0; --left) out += f;
  out += s.view();
  for (; right > 0; --right) out += f;
  return out;
}
}  // namespace detail
inline Str Str::strip(const Str& chars) const { need("strip"); return detail::strip(*this, chars, detail::kBoth); }
inline Str Str::lstrip(const Str& chars) const { need("lstrip"); return detail::strip(*this, chars, detail::kLeft); }
inline Str Str::rstrip(const Str& chars) const { need("rstrip"); return detail::strip(*this, chars, detail::kRight); }
inline Str Str::removeprefix(const Str& prefix) const {
  const auto v = need("removeprefix")->view(), x = detail::operand(prefix, "removeprefix");
  return !x.empty() && v.starts_with(x) ? detail::str_part(*p_, v.substr(x.size())) : *this;
}
inline Str Str::removesuffix(const Str& suffix) const {
  const auto v = need("removesuffix")->view(), x = detail::operand(suffix, "removesuffix");
  return !x.empty() && v.ends_with(x) ? detail::str_part(*p_, v.substr(0, v.size() - x.size())) : *this;
}
inline Str Str::center(const Int& width, const Str& fill) const {
  const std::int64_t w = clamp_i64(width), room = w - static_cast<std::int64_t>(need("center")->length);
  const std::int64_t left = room / 2 + (room & w & 1);  // CPython's choice of side
  return detail::pad(*this, room > 0 ? left : 0, room - left, fill);
}
inline Str Str::ljust(const Int& width, const Str& fill) const {
  return detail::pad(*this, 0, clamp_i64(width) - static_cast<std::int64_t>(need("ljust")->length), fill);
}
inline Str Str::rjust(const Int& width, const Str& fill) const {
  return detail::pad(*this, clamp_i64(width) - static_cast<std::int64_t>(need("rjust")->length), 0, fill);
}
inline Str Str::zfill(const Int& width) const {
  const std::int64_t room = clamp_i64(width) - static_cast<std::int64_t>(need("zfill")->length);
  if (room <= 0) return *this;
  const auto v = p_->view();
  const bool sign = !v.empty() && (v[0] == '+' || v[0] == '-');
  std::string out(v.substr(0, sign));
  out.append(static_cast<std::size_t>(room), '0') += v.substr(sign);
  return out;
}
inline Str Str::expandtabs(const Int& tabsize) const {
  const std::int64_t tab = clamp_i64(tabsize);
  std::int64_t column = 0;
  return detail::map_chars(need("expandtabs")->view(), [&](std::string& out, char32_t c, const char*) {
    if (c == '\t') {
      const std::int64_t n = tab > 0 ? tab - column % tab : 0;
      out.append(static_cast<std::size_t>(n), ' ');
      column += n;
    } else {
      utf8_append(out, c);
      column = c == '\n' || c == '\r' ? 0 : column + 1;
    }
  });
}
inline Str Str::replace(const Str& old, const Str& with, const Int& count) const {
  const auto v = need("replace")->view(), from = detail::operand(old, "replace"), to = detail::operand(with, "replace");
  std::int64_t left = clamp_i64(count);
  if (left == 0) return *this;
  std::string out;
  std::size_t done = 0;
  if (from.empty()) {  // between all characters
    for (; left != 0; --left) {
      out += to;
      if (done == v.size()) break;
      const std::size_t w = utf8_width(v[done]);
      out += v.substr(done, w);
      done += w;
    }
  } else {
    std::size_t i = v.find(from);
    if (i == std::string_view::npos) return *this;
    out.reserve(v.size());
    for (; i != std::string_view::npos && left != 0; i = v.find(from, done), --left) {
      out += v.substr(done, i - done);
      out += to;
      done = i + from.size();
    }
  }
  return out += v.substr(done);
}

// ---- Splitting and joining --------------------------------------------------------------------
namespace detail {
inline std::size_t space_width(std::string_view v, std::size_t i) {  // 0 if v[i] is no white space
  if (static_cast<unsigned char>(v[i]) < 0x80) return is_ascii_space(v[i]);
  const char* p = v.data() + i;
  return unicode::is(utf8_decode(p), unicode::kSpace) ? utf8_width(v[i]) : 0;
}
}  // namespace detail
inline List<Str> Str::split(const Str& sep, const Int& maxsplit) const {
  const StrObj& s = *need("split");
  const std::string_view v = s.view();
  std::int64_t left = clamp_i64(maxsplit);
  auto out = List<Str>::make();
  if (sep.is_none()) {
    std::size_t i = 0;
    const auto skip = [&] { while (i < v.size()) if (const auto w = detail::space_width(v, i)) i += w; else break; };
    for (skip(); i < v.size(); skip()) {
      if (left-- == 0) {  // the rest, with any trailing white space
        out.append(detail::str_part(s, v.substr(i)));
        break;
      }
      const std::size_t from = i;
      while (i < v.size() && !detail::space_width(v, i)) i += utf8_width(v[i]);
      out.append(detail::str_part(s, v.substr(from, i - from)));
    }
    return out;
  }
  const std::string_view x = sep.p_->view();
  if (x.empty()) throw_value_error("empty separator");
  std::size_t from = 0;
  for (std::size_t i; left != 0 && (i = v.find(x, from)) != std::string_view::npos; --left) {
    out.append(detail::str_part(s, v.substr(from, i - from)));
    from = i + x.size();
  }
  out.append(detail::str_part(s, v.substr(from)));
  return out;
}
inline List<Str> Str::rsplit(const Str& sep, const Int& maxsplit) const {
  const StrObj& s = *need("rsplit");
  std::int64_t left = clamp_i64(maxsplit);
  if (left < 0) return split(sep);
  std::string_view v = s.view();
  std::vector<Str> parts;  // last first
  if (sep.is_none()) {
    const auto last_width = [&] {
      std::size_t i = v.size() - 1;
      while ((static_cast<unsigned char>(v[i]) & 0xC0) == 0x80) --i;
      return v.size() - i;
    };
    const auto ends_in_space = [&] { return !v.empty() && detail::space_width(v, v.size() - last_width()) != 0; };
    while (true) {
      while (ends_in_space()) v.remove_suffix(last_width());
      if (v.empty()) break;
      if (left-- == 0) {
        parts.push_back(detail::str_part(s, v));
        break;
      }
      const std::string_view whole = v;
      while (!v.empty() && !ends_in_space()) v.remove_suffix(last_width());
      parts.push_back(detail::str_part(s, whole.substr(v.size())));
    }
  } else {
    const std::string_view x = sep.p_->view();
    if (x.empty()) throw_value_error("empty separator");
    for (std::size_t i; left != 0 && (i = v.rfind(x)) != std::string_view::npos; --left) {
      parts.push_back(detail::str_part(s, v.substr(i + x.size())));
      v = v.substr(0, i);
    }
    parts.push_back(detail::str_part(s, v));
  }
  auto out = List<Str>::make();
  for (auto it = parts.rbegin(); it != parts.rend(); ++it) out.append(*it);
  return out;
}
inline List<Str> Str::splitlines(bool keepends) const {
  const StrObj& s = *need("splitlines");
  const std::string_view v = s.view();
  auto out = List<Str>::make();
  std::size_t from = 0;
  for (std::size_t i = 0; i < v.size();) {
    const char* p = v.data() + i;
    const char32_t c = utf8_decode(p);
    std::size_t next = i + utf8_width(v[i]);
    if ((c >= '\n' && c <= '\r') || (c >= 0x1C && c <= 0x1E) || c == 0x85 || c == 0x2028 || c == 0x2029) {
      if (c == '\r' && next < v.size() && v[next] == '\n') ++next;
      out.append(detail::str_part(s, v.substr(from, (keepends ? next : i) - from)));
      from = next;
    }
    i = next;
  }
  if (from < v.size()) out.append(detail::str_part(s, v.substr(from)));
  return out;
}
inline Tuple<Str, Str, Str> Str::partition(const Str& sep) const {
  const auto v = need("partition")->view(), x = detail::operand(sep, "partition");
  if (x.empty()) throw_value_error("empty separator");
  const std::size_t i = v.find(x);
  if (i == std::string_view::npos) return Tuple<Str, Str, Str>(*this, Str(""), Str(""));
  return Tuple<Str, Str, Str>(detail::str_part(*p_, v.substr(0, i)), sep, detail::str_part(*p_, v.substr(i + x.size())));
}
inline Tuple<Str, Str, Str> Str::rpartition(const Str& sep) const {
  const auto v = need("rpartition")->view(), x = detail::operand(sep, "rpartition");
  if (x.empty()) throw_value_error("empty separator");
  const std::size_t i = v.rfind(x);
  if (i == std::string_view::npos) return Tuple<Str, Str, Str>(Str(""), Str(""), *this);
  return Tuple<Str, Str, Str>(detail::str_part(*p_, v.substr(0, i)), sep, detail::str_part(*p_, v.substr(i + x.size())));
}
template <class It>
Str Str::join(const It& iterable) const {
  const std::string_view sep = need("join")->view();
  if constexpr (std::same_as<It, Any>)
    if (!iterable.is_object() && !iterable.is_str()) throw_type_error("can only join an iterable");
  std::string out;
  Str only;  // a single item is returned as it is
  std::size_t n = 0;
  for (const auto& item : iterable) {
    using T = std::remove_cvref_t<decltype(item)>;
    if constexpr (std::same_as<T, Str>) {
      only = item;
    } else {
      const Any boxed = detail::enum_plain(Any(item));         // a StrEnum member is a str
      if (boxed.is_str()) only = boxed.as_str();
      else only = None;
    }
    if (only.is_none())
      throw_type_error("sequence item " + std::to_string(n) + ": expected str instance, " + type_name_std(Any(item)) + " found");
    if (n++ > 0) out += sep;
    out += only.p_->view();
  }
  return n == 1 ? only : Str(out);
}

// ---- repr, translate, ord, chr -----------------------------------------------------------------
inline Str Str::quoted() const {
  if (!p_) return "None";
  const std::string_view v = p_->view();
  const char quote = v.find('\'') != v.npos && v.find('"') == v.npos ? '"' : '\'';
  std::string out(1, quote);
  out.reserve(v.size() + 2);
  for (const char *p = v.data(), *end = p + v.size(); p != end;) {
    const char32_t c = utf8_decode(p);
    if (c == static_cast<char32_t>(quote) || c == '\\') {
      out += '\\';
      out += static_cast<char>(c);
    } else if (c == '\n') {
      out += "\\n";
    } else if (c == '\r') {
      out += "\\r";
    } else if (c == '\t') {
      out += "\\t";
    } else if (c >= ' ' && c < 0x7F) {
      out += static_cast<char>(c);
    } else if (unicode::is(c, unicode::kPrintable)) {
      utf8_append(out, c);
    } else {
      char buf[12];
      std::snprintf(buf, sizeof buf, c < 0x100 ? "\\x%02x" : c < 0x10000 ? "\\u%04x" : "\\U%08x", static_cast<unsigned>(c));
      out += buf;
    }
  }
  return out += quote;
}

namespace detail {
inline void append_translated(std::string& out, const Any& v) {  // a value of a translate() table
  if (v.is_none()) return;
  if (v.is_str()) out += v.as_str().view();
  else if (v.is_int()) out += chr(v.as_int()).view();
  else throw_type_error("character mapping must return integer, None or str");
}
}  // namespace detail
template <class K, class V>
Str Str::translate(const Dict<K, V>& table) const {
  return detail::map_chars(need("translate")->view(), [&](std::string& out, char32_t c, const char*) {
    const Int key(static_cast<std::int64_t>(c));
    if (table.contains(key)) detail::append_translated(out, Any(table[cast<K>(key)]));
    else utf8_append(out, c);
  });
}
inline Str Str::translate(const Any& table) const {
  return detail::map_chars(need("translate")->view(), [&](std::string& out, char32_t c, const char*) {
    try {
      detail::append_translated(out, table.getitem(Int(static_cast<std::int64_t>(c))));
    } catch (const Raised& e) {
      if (!e.is<LookupError>()) throw;
      utf8_append(out, c);
    }
  });
}
template <class K, class V>
Dict<Any, Any> Str::maketrans(const Dict<K, V>& table) {
  auto out = Dict<Any, Any>::make();
  for (const auto& key : table) {
    const Any k(key);
    if (k.is_str() && k.as_str().size() != 1) throw_value_error("string keys in translate table must be of length 1");
    out.set(k.is_str() ? Any(ord(k.as_str())) : k, Any(table[key]));
  }
  return out;
}
inline Dict<Any, Any> Str::maketrans(const Str& from, const Str& to, const Str& remove) {
  if (from.size() != to.size()) throw_value_error("the first two maketrans arguments must have equal length");
  auto out = Dict<Any, Any>::make();
  auto t = to.begin();
  for (const Str& c : from) {
    out.set(Any(ord(c)), Any(ord(*t)));
    ++t;
  }
  if (!remove.is_none())
    for (const Str& c : remove) out.set(Any(ord(c)), Any());
  return out;
}

inline Int ord(const Str& c) {
  if (c.is_none()) throw_type_error("ord() expected string of length 1, but NoneType found");
  if (c.size() != 1)
    throw_type_error("ord() expected a character, but string of length " + std::to_string(c.size()) + " found");
  return static_cast<std::int64_t>(c.code_point(0));
}
inline Str chr(const Int& code) {
  if (code < 0 || code > 0x10FFFF) throw_value_error("chr() arg not in range(0x110000)");
  return Str::from_code_point(static_cast<char32_t>(code.to_i64()));
}

}  // namespace py
