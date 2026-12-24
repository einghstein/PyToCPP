// Python's struct: numbers and bytes <-> packed binary data.
//
// unpack<R>() returns R: a py::Tuple<...> when the translator knows the format,
// else a py::VTuple<Any>.  Formats are parsed once and kept.
#pragma once

#include <bit>
#include <cmath>
#include <cstring>
#include <limits>
#include <memory>
#include <string>
#include <unordered_map>
#include <vector>

#include "pyrt.hpp"

namespace py {
namespace struct_ {

class error : public PYRT_BASE Exception {
 public:
  Str py_type_name() override { return "error"; }
  std::string_view py_module() override { return "struct"; }
};

namespace detail {
using py::detail::ByteView;

[[noreturn]] PYRT_COLD inline void fail(const std::string& message) { throw_new<error>(Str(message)); }

// `repeat` values of one kind; for 's', 'p' and 'x' one of `size` bytes.
struct Run {
  char code;
  bool native_float;   // "@f" makes huge numbers infinite, "<f" refuses them
  std::int64_t size, repeat, at;
};

struct Format {
  std::vector<Run> runs;
  std::int64_t size = 0, values = 0;
  bool big = false;

  explicit Format(std::string_view text) {
    std::size_t i = 0;
    bool native = true;
    if (!text.empty() && std::string_view("@=<>!").find(text[0]) != std::string_view::npos) {
      native = text[i] == '@';
      big = text[i] == '>' || text[i] == '!';
      ++i;
    }
    const auto too_long = [](std::int64_t a, std::int64_t b, std::int64_t c) {  // a * b + c
      std::int64_t n;
      return __builtin_mul_overflow(a, b, &n) || __builtin_add_overflow(n, c, &n);
    };
    while (i < text.size()) {
      char c = text[i++];
      if (c == ' ' || (c >= '\t' && c <= '\r')) continue;
      std::int64_t count = 1;
      if (c >= '0' && c <= '9') {
        for (count = c - '0'; i < text.size() && text[i] >= '0' && text[i] <= '9'; ++i) {
          if (too_long(count, 10, text[i] - '0')) fail("total struct size too long");
          count = count * 10 + (text[i] - '0');
        }
        if (i == text.size()) fail("repeat count given without format specifier");
        c = text[i++];
      }
      const int width = width_of(c, native);
      if (width == 0) fail("bad char in struct format");
      if (native && size % width != 0) {
        if (too_long(1, width, size)) fail("total struct size too long");
        size += width - size % width;
      }
      if (too_long(count, width, size)) fail("total struct size too long");
      const bool one = c == 's' || c == 'p';
      if (c != 'x' && (one || count > 0))
        runs.push_back({c, native, one ? count : width, one ? 1 : count, size}), values += one ? 1 : count;
      size += count * width;
    }
  }

  static int width_of(char c, bool native) {
    switch (c) {
      case 'x': case 'c': case 'b': case 'B': case '?': case 's': case 'p': return 1;
      case 'h': case 'H': case 'e': return 2;
      case 'i': case 'I': case 'f': return 4;
      case 'l': case 'L': return native ? sizeof(long) : 4;
      case 'q': case 'Q': case 'd': return 8;
      case 'n': case 'N': case 'P': return native ? 8 : 0;
      default: return 0;
    }
  }
};
using FormatPtr = std::shared_ptr<const Format>;

struct TextHash {
  using is_transparent = void;
  std::size_t operator()(std::string_view text) const noexcept { return std::hash<std::string_view>()(text); }
};
inline FormatPtr format_of(const Str& text) {
  thread_local std::unordered_map<std::string, FormatPtr, TextHash, std::equal_to<>> known;
  const std::string_view view = text.view();
  if (const auto it = known.find(view); it != known.end()) return it->second;
  FormatPtr made = std::make_shared<const Format>(view);
  if (known.size() >= 100) known.clear();
  known.emplace(view, made);
  return made;
}

// ---- Numbers as bytes ------------------------------------------------------------------
inline std::uint64_t load(const char* from, std::int64_t size, bool big) {
  std::uint64_t bits = 0;
  std::memcpy(&bits, from, static_cast<std::size_t>(size));
  return big ? __builtin_bswap64(bits) >> (64 - 8 * size) : bits;
}
inline void store(char* to, std::uint64_t bits, std::int64_t size, bool big) {
  if (big) bits = __builtin_bswap64(bits) >> (64 - 8 * size);
  std::memcpy(to, &bits, static_cast<std::size_t>(size));
}
inline bool is_signed(char code) { return code >= 'a' && code <= 'z'; }

inline Int load_int(const char* from, const Run& run, bool big) {
  const std::uint64_t bits = load(from, run.size, big);
  if (is_signed(run.code)) {
    const auto shift = static_cast<int>(64 - 8 * run.size);
    return static_cast<std::int64_t>(bits << shift) >> shift;
  }
  if (bits >> 63 == 0) return static_cast<std::int64_t>(bits);
  return Int(static_cast<std::int64_t>(bits >> 1)) * 2 + static_cast<std::int64_t>(bits & 1);
}

inline double half_to_double(std::uint64_t bits) {
  const int exponent = static_cast<int>(bits >> 10) & 0x1f;
  const double fraction = static_cast<double>(bits & 0x3ff);
  double x = exponent == 0x1f ? (fraction != 0 ? std::numeric_limits<double>::quiet_NaN() : std::numeric_limits<double>::infinity())
             : exponent == 0  ? std::ldexp(fraction, -24)
                              : std::ldexp(fraction + 1024, exponent - 25);
  return bits >> 15 & 1 ? -x : x;
}
inline std::uint64_t double_to_half(double x) {
  const std::uint64_t sign = std::signbit(x) ? 0x8000 : 0;
  x = std::fabs(x);
  if (x == 0) return sign;
  if (std::isinf(x)) return sign | 0x7c00;
  if (std::isnan(x)) return sign | 0x7e00;
  int exponent;
  std::frexp(x, &exponent);                       // x = m * 2^exponent, 0.5 <= m < 1
  const int unit = std::max(exponent - 11, -24);  // the last bit is worth 2^unit
  const double rounded = std::nearbyint(std::ldexp(x, -unit));  // to even
  if (std::ldexp(rounded, unit) >= 65536) throw_overflow_error("float too large to pack with e format");
  auto bits = static_cast<std::uint64_t>(rounded);
  if (bits >= 1024) bits += static_cast<std::uint64_t>(unit + 24) << 10;
  return sign | bits;
}
inline double load_float(const char* from, const Run& run, bool big) {
  const std::uint64_t bits = load(from, run.size, big);
  if (run.code == 'd') return std::bit_cast<double>(bits);
  if (run.code == 'f') return std::bit_cast<float>(static_cast<std::uint32_t>(bits));
  return half_to_double(bits);
}

// ---- Reading values --------------------------------------------------------------------
// A value for a place of type T, which is its own type or Any.
template <class T, class V>
T fit(V&& value) {
  if constexpr (std::constructible_from<T, V&&>) return T(std::forward<V>(value));
  else return cast<T>(Any(std::forward<V>(value)));
}

class Reader {
 public:
  Reader(const Format& format, const char* data) : format_(format), data_(data) {}

  template <class T>
  T next() {
    const Run& run = format_.runs[run_];
    const char* from = data_ + run.at + done_ * run.size;
    if (++done_ == run.repeat) ++run_, done_ = 0;
    switch (run.code) {
      case 'c':
      case 's': return fit<T>(Bytes(std::string_view(from, static_cast<std::size_t>(run.size))));
      case 'p': {
        const std::int64_t length = run.size ? std::min<std::int64_t>(static_cast<unsigned char>(*from), run.size - 1) : 0;
        return fit<T>(Bytes(std::string_view(from + (run.size != 0), static_cast<std::size_t>(length))));
      }
      case '?': return fit<T>(*from != 0);
      case 'e': case 'f': case 'd': return fit<T>(load_float(from, run, format_.big));
      default: return fit<T>(load_int(from, run, format_.big));
    }
  }

 private:
  const Format& format_;
  const char* data_;
  std::size_t run_ = 0;
  std::int64_t done_ = 0;
};

template <class R>
struct ReadAs;  // R is Any
template <class... E>
struct ReadAs<Tuple<E...>> {
  static Tuple<E...> read(const Format& format, const char* data) {
    if (format.values != static_cast<std::int64_t>(sizeof...(E))) throw_type_error("the struct format is not the one PyToCPP saw");
    [[maybe_unused]] Reader reader(format, data);
    return Tuple<E...>{reader.template next<E>()...};  // braces: from left to right
  }
};
template <class E>
struct ReadAs<VTuple<E>> {
  static VTuple<E> read(const Format& format, const char* data) {
    Reader reader(format, data);
    std::vector<E> items;
    items.reserve(static_cast<std::size_t>(format.values));
    for (std::int64_t i = 0; i < format.values; ++i) items.push_back(reader.template next<E>());
    return VTuple<E>::from(std::move(items));
  }
};
template <>
struct ReadAs<Any> {
  static Any read(const Format& format, const char* data) { return ReadAs<VTuple<Any>>::read(format, data); }
};

// ---- Writing values --------------------------------------------------------------------
[[noreturn]] PYRT_COLD inline void out_of_range(char code, int width) {
  const std::uint64_t most = ~std::uint64_t{0} >> (64 - width);
  fail(std::string("'") + code + "' format requires " + (is_signed(code) ? "-" + std::to_string(most + 1) : "0") +
       " <= number <= " + std::to_string(most));
}
template <class X>
std::uint64_t int_bits(const X& x, const Run& run) {
  Int value;
  if constexpr (IntLike<X>) {
    value = Int(x);
  } else {
    const Any any(x);
    if (any.is_int() || any.is_bool()) value = any.as_int();
    else if (!any.object() || !any.object()->py_index(value)) fail("required argument is not an integer");
  }
  const auto width = static_cast<int>(8 * run.size - (is_signed(run.code) ? 1 : 0));
  const bool address = run.code == 'P';
#ifdef PYRT_BIGINT
  if (!value.fits_i64()) {
    if (width == 64 && value > 0)
      if (const std::string bytes = py::detail::magnitude_bytes(value); bytes.size() <= 8) return load(bytes.data(), 8, false);
    if (address) fail("int too large to convert");
    out_of_range(run.code, width);
  }
#endif
  const std::int64_t v = value.to_i64();
  const bool fits = is_signed(run.code) ? (v < 0 ? ~v : v) >> std::min(width, 63) == 0 || width == 63
                                        : address || (v >= 0 && (width == 64 || v >> width == 0));
  if (!fits) out_of_range(run.code, width);
  return static_cast<std::uint64_t>(v);
}
template <class X>
double float_of(const X& x) {
  if constexpr (std::floating_point<X>) return x;
  else if constexpr (IntLike<X>) {
    const double d = to_double(Int(x));
    if (std::isinf(d)) fail("required argument is not a float");
    return d;
  } else {
    const Any value(x);
    if (value.is_int() || value.is_bool()) return float_of(value.as_int());
    if (value.is_float()) return value.as_float();
    Object* const object = value.object();
    if (Int index; object && object->py_index(index)) return float_of(index);
    if (!object || !object->py_hasattr("__float__")) fail("required argument is not a float");
    return object->py_float();
  }
}

class Writer {
 public:
  Writer(const Format& format, char* data) : format_(format), data_(data) {}

  template <class X>
  void put(const X& x) {
    const Run& run = format_.runs[run_];
    char* to = data_ + run.at + done_ * run.size;
    if (++done_ == run.repeat) ++run_, done_ = 0;
    switch (run.code) {
      case 'c': {
        const Ref<ByteStore> bytes(py::detail::byte_store(x));
        if (!bytes || bytes->data.size() != 1 || !is_bytes(bytes)) fail("char format requires a bytes object of length 1");
        *to = bytes->data[0];
        return;
      }
      case 's':
      case 'p': {
        const Ref<ByteStore> bytes(py::detail::byte_store(x));
        if (!bytes) fail(std::string("argument for '") + run.code + "' must be a bytes object");
        const bool counted = run.code == 'p';
        if (counted && run.size == 0) return;
        const std::size_t length = std::min(bytes->data.size(), static_cast<std::size_t>(run.size - counted));
        std::memcpy(to + counted, bytes->data.data(), length);
        if (counted) *to = static_cast<char>(std::min<std::size_t>(length, 255));
        return;
      }
      case '?': *to = truthy(x) ? 1 : 0; return;
      case 'e': return store(to, double_to_half(float_of(x)), 2, format_.big);
      case 'd': return store(to, std::bit_cast<std::uint64_t>(float_of(x)), 8, format_.big);
      case 'f': {
        const double value = float_of(x);
        const auto single = static_cast<float>(value);
        if (std::isinf(single) && !std::isinf(value) && !run.native_float) throw_overflow_error("float too large to pack with f format");
        return store(to, std::bit_cast<std::uint32_t>(single), 4, format_.big);
      }
      default: return store(to, int_bits(x, run), run.size, format_.big);
    }
  }

 private:
  static bool is_bytes(const Ref<ByteStore>& bytes) { return dynamic_cast<BytesObj*>(bytes.get()) != nullptr; }

  const Format& format_;
  char* data_;
  std::size_t run_ = 0;
  std::int64_t done_ = 0;
};

inline void check_count(const Format& format, std::int64_t given, const char* function) {
  if (given == format.values) return;
  fail(std::string(function) + " expected " + std::to_string(format.values) + " items for packing (got " + std::to_string(given) + ")");
}
template <class X>
std::vector<Any> boxed(const X& items) {
  std::vector<Any> out;
  for (const auto& item : items) out.emplace_back(item);
  return out;
}

template <class... A>
Bytes pack(const Format& format, const A&... values) {
  check_count(format, sizeof...(A), "pack");
  std::string out(static_cast<std::size_t>(format.size), '\0');
  [[maybe_unused]] Writer writer(format, out.data());
  (writer.put(values), ...);
  return Bytes(std::move(out));
}
inline Bytes pack_items(const Format& format, const std::vector<Any>& values) {
  check_count(format, static_cast<std::int64_t>(values.size()), "pack");
  std::string out(static_cast<std::size_t>(format.size), '\0');
  Writer writer(format, out.data());
  for (const Any& value : values) writer.put(value);
  return Bytes(std::move(out));
}

// Where `offset` lies in a buffer of `length` bytes that must hold `size` more.
inline std::int64_t place(const Int& offset, std::int64_t length, std::int64_t size, bool packing) {
  const std::string shown = str(offset).to_std();
  if (offset < 0) {
    if (offset + size > 0)
      fail(packing ? "no space to pack " + std::to_string(size) + " bytes at offset " + shown
                   : "not enough data to unpack " + std::to_string(size) + " bytes at offset " + shown);
    if (offset + length < 0) fail("offset " + shown + " out of range for " + std::to_string(length) + "-byte buffer");
    return (offset + length).to_i64();
  }
  if (offset > length - size)
    fail(std::string(packing ? "pack_into" : "unpack_from") + " requires a buffer of at least " + str(offset + size).to_std() +
         " bytes for " + (packing ? "packing " : "unpacking ") + std::to_string(size) + " bytes at offset " + shown +
         " (actual buffer size is " + std::to_string(length) + ")");
  return offset.to_i64();
}
template <class B, class Fill>
void pack_into(const Format& format, const B& buffer, const Int& offset, std::int64_t given, Fill&& fill) {
  check_count(format, given, "pack_into");
  const Ref<ByteStore> store(py::detail::byte_store(buffer));
  auto* target = dynamic_cast<ByteArrayObj*>(store.get());
  if (!target) py::detail::wrong_bytes("argument must be read-write bytes-like object, not {}", buffer);
  const std::int64_t at = place(offset, static_cast<std::int64_t>(target->data.size()), format.size, true);
  char* to = target->data.data() + at;
  std::memset(to, 0, static_cast<std::size_t>(format.size));
  Writer writer(format, to);
  fill(writer);
}

template <class R, class B>
R unpack(const Format& format, const B& buffer) {
  const ByteView view(buffer);
  if (static_cast<std::int64_t>((*view).size()) != format.size)
    fail("unpack requires a buffer of " + std::to_string(format.size) + " bytes");
  return ReadAs<R>::read(format, (*view).data());
}
template <class R, class B>
R unpack_from(const Format& format, const B& buffer, const Int& offset) {
  const ByteView view(buffer);
  return ReadAs<R>::read(format, (*view).data() + place(offset, static_cast<std::int64_t>((*view).size()), format.size, false));
}
template <class R>
Iter<R> each(FormatPtr format, Ref<ByteStore> store) {
  for (std::int64_t at = 0; at + format->size <= static_cast<std::int64_t>(store->data.size()); at += format->size)
    co_yield ReadAs<R>::read(*format, store->data.data() + at);
}
template <class R, class B>
Iter<R> iter_unpack(FormatPtr format, const B& buffer) {
  if (format->size == 0) fail("cannot iteratively unpack with a struct of length 0");
  const ByteView view(buffer);
  if ((*view).size() % static_cast<std::size_t>(format->size) != 0)
    fail("iterative unpacking requires a buffer of a multiple of " + std::to_string(format->size) + " bytes");
  return each<R>(std::move(format), Ref<ByteStore>(view.store()));
}
}  // namespace detail

inline Int calcsize(const Str& format) { return detail::format_of(format)->size; }

template <class... A>
Bytes pack(const Str& format, const A&... values) {
  return detail::pack(*detail::format_of(format), values...);
}
template <class X>
Bytes pack_star(const Str& format, const X& items) {
  return detail::pack_items(*detail::format_of(format), detail::boxed(items));
}
template <class B, class... A>
void pack_into(const Str& format, const B& buffer, const Int& offset, const A&... values) {
  detail::pack_into(*detail::format_of(format), buffer, offset, sizeof...(A), [&]([[maybe_unused]] detail::Writer& w) { (w.put(values), ...); });
}
template <class B, class X>
void pack_into_star(const Str& format, const B& buffer, const Int& offset, const X& items) {
  const std::vector<Any> values = detail::boxed(items);
  detail::pack_into(*detail::format_of(format), buffer, offset, static_cast<std::int64_t>(values.size()), [&](detail::Writer& w) {
    for (const Any& value : values) w.put(value);
  });
}
template <class R, class B>
R unpack(const Str& format, const B& buffer) {
  return detail::unpack<R>(*detail::format_of(format), buffer);
}
template <class R, class B>
R unpack_from(const Str& format, const B& buffer, const Int& offset = 0) {
  return detail::unpack_from<R>(*detail::format_of(format), buffer, offset);
}
template <class R, class B>
Iter<R> iter_unpack(const Str& format, const B& buffer) {
  return detail::iter_unpack<R>(detail::format_of(format), buffer);
}

// struct.Struct; R is what unpack() returns.
template <class R>
class Struct : public Object {
 public:
  explicit Struct(const Str& format) : format(format), parsed_(detail::format_of(format)) {}

  Str format;
  Int size() const { return parsed_->size; }

  template <class... A>
  Bytes pack(const A&... values) const { return detail::pack(*parsed_, values...); }
  template <class X>
  Bytes pack_star(const X& items) const { return detail::pack_items(*parsed_, detail::boxed(items)); }
  template <class B, class... A>
  void pack_into(const B& buffer, const Int& offset, const A&... values) const { struct_::pack_into(format, buffer, offset, values...); }
  template <class B, class X>
  void pack_into_star(const B& buffer, const Int& offset, const X& items) const { struct_::pack_into_star(format, buffer, offset, items); }
  template <class B>
  R unpack(const B& buffer) const { return detail::unpack<R>(*parsed_, buffer); }
  template <class B>
  R unpack_from(const B& buffer, const Int& offset = 0) const { return detail::unpack_from<R>(*parsed_, buffer, offset); }
  template <class B>
  Iter<R> iter_unpack(const B& buffer) const { return detail::iter_unpack<R>(parsed_, buffer); }

  Str py_type_name() override { return "Struct"; }
  std::string_view py_module() override { return "_struct"; }
  Str py_repr() override { return fmt("Struct({!r})", format); }
  bool py_hasattr(std::string_view name) override { return name == "format" || name == "size" || Object::py_hasattr(name); }
  Any py_getattr(std::string_view name) override {
    if (name == "format") return format;
    if (name == "size") return size();
    return Object::py_getattr(name);
  }
  [[gnu::cold]] Any py_call_method(std::string_view name, const Args& args) override {
    if (name == "pack" && args.kw.empty()) return detail::pack_items(*parsed_, args.pos);
    if (name == "pack_into" && args.kw.empty() && args.pos.size() > 1)
      return pack_into_star(args.pos[0], to_index(args.pos[1]), std::vector<Any>(args.pos.begin() + 2, args.pos.end())), Any();
    if (name == "unpack") return Any(unpack(BoundArgs(name, args, {"buffer"}, 1)[0]));
    if (name == "iter_unpack") return Any(iter_unpack(BoundArgs(name, args, {"buffer"}, 1)[0]));
    if (name == "unpack_from") {
      const BoundArgs a(name, args, {"buffer", "offset"}, 1);
      return Any(unpack_from(a[0], a.has(1) ? to_index(a[1]) : Int(0)));
    }
    return Object::py_call_method(name, args);
  }

 private:
  detail::FormatPtr parsed_;
};

}  // namespace struct_
}  // namespace py
