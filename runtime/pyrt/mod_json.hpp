// Python's `json` module: dumps() for every static type, loads() to py::Any.
#pragma once

#include <functional>

#include "pyrt.hpp"

namespace py::json {

class JSONDecodeError : public PYRT_BASE ValueError {
 public:
  Str msg, doc;
  Int pos, lineno, colno;

  JSONDecodeError() = default;
  // `at` is a byte offset; Python counts characters.
  void __init__(const std::string& message, std::string_view text, std::size_t at) {
    const std::string_view before = text.substr(0, at);
    const std::size_t line_start = before.rfind('\n') == before.npos ? 0 : before.rfind('\n') + 1;
    msg = message;
    doc = Str(text);
    pos = Int(utf8_length(before));
    lineno = Int(std::count(before.begin(), before.end(), '\n') + 1);
    colno = Int(utf8_length(before.substr(line_start))) + 1;
    ValueError::__init__(fmt("{}: line {} column {} (char {})", msg, lineno, colno, pos));
  }
  Str py_type_name() override { return "JSONDecodeError"; }
  std::string_view py_module() override { return "json.decoder"; }
  Any py_getattr(std::string_view name) override {
    if (name == "msg") return msg;
    if (name == "doc") return doc;
    if (name == "pos") return pos;
    if (name == "lineno") return lineno;
    if (name == "colno") return colno;
    return ValueError::py_getattr(name);
  }
};

namespace detail {

// ---- Writing -------------------------------------------------------------------------
template <class T>
inline constexpr bool is_dict = false;
template <class K, class V>
inline constexpr bool is_dict<Dict<K, V>> = true;
template <class T>
inline constexpr bool is_array = false;
template <class T>
inline constexpr bool is_array<List<T>> = true;
template <class T>
inline constexpr bool is_array<VTuple<T>> = true;
template <class... Ts>
inline constexpr bool is_array<Tuple<Ts...>> = true;

struct Format {
  bool skipkeys, ensure_ascii, allow_nan, sort_keys, pretty;
  std::string indent, item_separator, key_separator;
  std::function<Any(const Any&)> fallback;  // default=
};

class Writer {
 public:
  explicit Writer(const Format& format) : format_(format) {}
  std::string out;

  template <class T>
  void write(const T& x) {
    if constexpr (std::same_as<T, bool>) out += x ? "true" : "false";
    else if constexpr (std::same_as<T, Int>) append_repr(out, x);
    else if constexpr (std::floating_point<T>) write_float(x);
    else if constexpr (std::same_as<T, NoneType>) out += "null";
    else if constexpr (std::same_as<T, Str>) x.is_none() ? void(out += "null") : write_string(x.view());
    else if constexpr (std::same_as<T, Any>) write_any(x);
    else if constexpr (is_array<T>) write_array(x);
    else if constexpr (is_dict<T>) write_object(x);
    else if constexpr (requires(const T& d) { []<class K, class V>(const Dict<K, V>&) {}(d); }) {
      []<class K, class V>(Writer& self, const Dict<K, V>& d) { self.write_object(d); }(*this, x);
    } else write_any(Any(x));
  }

 private:
  void write_any(const Any& x) {
    if (x.is_none()) out += "null";
    else if (x.is_bool()) write(x.as_bool());
    else if (x.is_int()) write(x.as_int());
    else if (x.is_float()) write_float(x.as_float());
    else if (x.is_str()) write_string(x.as_str().view());
    else if (x.is<List<Any>>()) write_array(cast<List<Any>>(x));
    else if (x.is<VTuple<Any>>()) write_array(py::detail::tuple_items(x));
    else if (auto* counts = dynamic_cast<DictObj<Any, Int>*>(x.object())) write_object(Dict<Any, Int>(counts));  // a Counter
    else if (x.is<Dict<Any, Any>>()) write_object(cast<Dict<Any, Any>>(x));
    else if (const auto* member = dynamic_cast<Enum*>(x.object()); member && member->py_acts_as_value()) write(member->value);
    else if (format_.fallback) {
      const Nested guard(*this, x.object());
      write(format_.fallback(x));
    } else {
      throw_type_error("Object of type " + type_name_std(x) + " is not JSON serializable");
    }
  }

  std::string number(double x) const {
    if (std::isfinite(x)) return repr(x).to_std();
    if (!format_.allow_nan) throw_error<ValueError>("Out of range float values are not JSON compliant: " + repr(x).to_std());
    return std::isnan(x) ? "NaN" : x > 0 ? "Infinity" : "-Infinity";
  }
  void write_float(double x) { out += number(x); }

  void write_string(std::string_view s) {
    out += '"';
    for (const char *p = s.data(), *end = p + s.size(); p < end;) {
      const char* start = p;
      const char32_t c = utf8_decode(p);
      if (c == '"') out += "\\\"";
      else if (c == '\\') out += "\\\\";
      else if (c == '\n') out += "\\n";
      else if (c == '\r') out += "\\r";
      else if (c == '\t') out += "\\t";
      else if (c == '\b') out += "\\b";
      else if (c == '\f') out += "\\f";
      else if (c < 0x20 || (format_.ensure_ascii && c > 0x7E)) {
        if (c == 0x7F) out += '\x7F';
        else if (c < 0x10000) escape(c);
        else {
          escape(0xD800 + ((c - 0x10000) >> 10));
          escape(0xDC00 + ((c - 0x10000) & 0x3FF));
        }
      } else out.append(start, p);
    }
    out += '"';
  }
  void escape(char32_t unit) {
    char buffer[8];
    std::snprintf(buffer, sizeof buffer, "\\u%04x", static_cast<unsigned>(unit));
    out += buffer;
  }

  // One level of nesting; notices containers that contain themselves.
  class Nested {
   public:
    Nested(Writer& writer, const Object* container) : writer_(writer) {
      if (container && std::ranges::find(writer_.open_, container) != writer_.open_.end())
        throw_error<ValueError>("Circular reference detected");
      writer_.open_.push_back(container);
    }
    ~Nested() { writer_.open_.pop_back(); }

   private:
    Writer& writer_;
  };
  template <class T>
  static const Object* identity(const T& x) {
    if constexpr (Handle<T>) return x.get();
    else return nullptr;
  }

  void new_line(std::size_t depth) {
    if (!format_.pretty) return;
    out += '\n';
    for (std::size_t i = 0; i < depth; ++i) out += format_.indent;
  }
  void before_item(bool& first) {
    if (!std::exchange(first, false)) out += format_.item_separator;
    ++depth_;
    new_line(depth_);
    --depth_;
  }

  template <class T>
  void write_array(const T& xs) {
    if (is_none(xs)) return void(out += "null");
    const Nested guard(*this, identity(xs));
    out += '[';
    bool first = true;
    const auto item = [&](const auto& x) {
      before_item(first);
      ++depth_;
      write(x);
      --depth_;
    };
    if constexpr (requires { xs.template at<0>(); }) {
      [&]<std::size_t... I>(std::index_sequence<I...>) { (item(xs.template at<I>()), ...); }(
          std::make_index_sequence<T::size()>());
    } else {
      for (const auto& x : xs) item(x);
    }
    if (!first) new_line(depth_);
    out += ']';
  }

  template <class K, class V>
  void write_object(const Dict<K, V>& d) {
    if (is_none(d)) return void(out += "null");
    const Nested guard(*this, d.get());
    std::vector<std::pair<K, V>> items;
    for (const auto& [key, value] : d.items()) items.emplace_back(key, value);
    if (format_.sort_keys)
      std::ranges::stable_sort(items, [](const auto& a, const auto& b) { return lt(a.first, b.first); });
    out += '{';
    bool first = true;
    for (const auto& [key, value] : items) {
      const std::optional<std::string> name = key_text(Any(key));
      if (!name) continue;
      before_item(first);
      write_string(*name);
      out += format_.key_separator;
      ++depth_;
      write(value);
      --depth_;
    }
    if (!first) new_line(depth_);
    out += '}';
  }

  std::optional<std::string> key_text(const Any& key) const {
    if (key.is_str()) return key.as_str().to_std();
    if (key.is_float()) return number(key.as_float());
    if (key.is_bool()) return key.as_bool() ? "true" : "false";
    if (key.is_none()) return "null";
    if (key.is_int()) return repr(key).to_std();
    if (const auto* member = dynamic_cast<Enum*>(key.object()); member && member->py_acts_as_value())
      return key_text(member->value);
    if (format_.skipkeys) return std::nullopt;
    throw_type_error("keys must be str, int, float, bool or None, not " + type_name_std(key));
  }

  const Format& format_;
  std::vector<const Object*> open_;
  std::size_t depth_ = 0;
};

// ---- Reading --------------------------------------------------------------------------
class Reader {
 public:
  explicit Reader(std::string_view text) : text_(text) {}

  Any document() {
    skip_space();
    Any value = read();
    skip_space();
    if (at_ != text_.size()) fail("Extra data", at_);
    return value;
  }

 private:
  [[noreturn]] void fail(const char* message, std::size_t at) const {
    raise(make<JSONDecodeError>(std::string(message), text_, at));
  }
  char peek() const { return at_ < text_.size() ? text_[at_] : '\0'; }
  void skip_space() {
    while (at_ < text_.size() && (peek() == ' ' || peek() == '\t' || peek() == '\n' || peek() == '\r')) ++at_;
  }
  bool take(std::string_view word) {
    if (!text_.substr(at_).starts_with(word)) return false;
    at_ += word.size();
    return true;
  }

  Any read() {
    const char c = peek();
    if (c == '"') {
      ++at_;
      return read_string();
    }
    if (c == '{') return read_object();
    if (c == '[') return read_array();
    if (take("null")) return None;
    if (take("true")) return true;
    if (take("false")) return false;
    if (take("NaN")) return std::numeric_limits<double>::quiet_NaN();
    if (take("Infinity")) return std::numeric_limits<double>::infinity();
    if (take("-Infinity")) return -std::numeric_limits<double>::infinity();
    return read_number();
  }

  std::size_t digits_from(std::size_t i) const {
    while (i < text_.size() && text_[i] >= '0' && text_[i] <= '9') ++i;
    return i;
  }
  Any read_number() {
    const std::size_t start = at_;
    std::size_t i = at_ + (peek() == '-' ? 1 : 0);
    const std::size_t whole = i;
    i = i < text_.size() && text_[i] == '0' ? i + 1 : digits_from(i);
    if (i == whole) fail("Expecting value", start);
    bool is_float = false;
    if (i + 1 < text_.size() && text_[i] == '.' && digits_from(i + 1) > i + 1) {
      i = digits_from(i + 1);
      is_float = true;
    }
    if (i < text_.size() && (text_[i] == 'e' || text_[i] == 'E')) {
      const std::size_t exponent = i + 1 + (i + 1 < text_.size() && (text_[i + 1] == '+' || text_[i + 1] == '-') ? 1 : 0);
      if (digits_from(exponent) > exponent) {
        i = digits_from(exponent);
        is_float = true;
      }
    }
    at_ = i;
    const std::string_view number = text_.substr(start, i - start);
    if (is_float) return parse_float(number);
    return parse_int(number, 10);
  }

  // After the opening quote.
  Str read_string() {
    const std::size_t start = at_ - 1;
    std::string s;
    while (true) {
      if (at_ >= text_.size()) fail("Unterminated string starting at", start);
      const char c = text_[at_];
      if (c == '"') {
        ++at_;
        return s;
      }
      if (static_cast<unsigned char>(c) < 0x20) fail("Invalid control character at", at_);
      ++at_;
      if (c != '\\') {
        s += c;
        continue;
      }
      if (at_ >= text_.size()) fail("Unterminated string starting at", start);
      static constexpr std::string_view kNames = "\"\\/bfnrt", kValues = "\"\\/\b\f\n\r\t";
      const char name = text_[at_++];
      if (const std::size_t i = kNames.find(name); i != kNames.npos) {
        s += kValues[i];
      } else if (name == 'u') {
        char32_t unit = read_hex();
        if (unit >= 0xD800 && unit < 0xDC00 && text_.substr(at_).starts_with("\\u")) {
          const std::size_t back = at_;
          at_ += 2;
          const char32_t low = read_hex();
          if (low >= 0xDC00 && low < 0xE000) unit = 0x10000 + ((unit - 0xD800) << 10) + (low - 0xDC00);
          else at_ = back;
        }
        s += Str::from_code_point(unit).view();
      } else {
        fail("Invalid \\escape", at_ - 2);
      }
    }
  }
  char32_t read_hex() {
    char32_t value = 0;
    for (std::size_t i = at_; i < at_ + 4; ++i) {
      const char c = i < text_.size() ? text_[i] : '\0';
      if (!std::isxdigit(static_cast<unsigned char>(c))) fail("Invalid \\uXXXX escape", at_ - 1);
      value = value * 16 + static_cast<char32_t>(c <= '9' ? c - '0' : (c | 0x20) - 'a' + 10);
    }
    at_ += 4;
    return value;
  }

  Any read_array() {
    ++at_;
    List<Any> items = List<Any>::make();
    skip_space();
    if (take("]")) return items;
    while (true) {
      items.append(read());
      skip_space();
      if (take("]")) return items;
      const std::size_t comma = at_;
      if (!take(",")) fail("Expecting ',' delimiter", at_);
      skip_space();
      if (peek() == ']') fail("Illegal trailing comma before end of array", comma);
    }
  }
  Any read_object() {
    ++at_;
    Dict<Any, Any> items = Dict<Any, Any>::make();
    skip_space();
    if (take("}")) return items;
    while (true) {
      if (!take("\"")) fail("Expecting property name enclosed in double quotes", at_);
      const Str key = read_string();
      skip_space();
      if (!take(":")) fail("Expecting ':' delimiter", at_);
      skip_space();
      items.set(key, read());
      skip_space();
      if (take("}")) return items;
      const std::size_t comma = at_;
      if (!take(",")) fail("Expecting ',' delimiter", at_);
      skip_space();
      if (peek() == '}') fail("Illegal trailing comma before end of object", comma);
    }
  }

  std::string_view text_;
  std::size_t at_ = 0;
};

}  // namespace detail

template <class T, class D = NoneType>
Str dumps(const T& obj, bool skipkeys = false, bool ensure_ascii = true, bool allow_nan = true, const Any& indent = None,
          const Any& separators = None, D fallback = {}, bool sort_keys = false) {
  detail::Format format{skipkeys, ensure_ascii, allow_nan, sort_keys, !indent.is_none(), "", ", ", ": ", {}};
  if (format.pretty) {
    format.item_separator = ",";
    format.indent = indent.is_str() ? indent.as_str().to_std()
                                    : std::string(static_cast<std::size_t>(std::max<std::int64_t>(0, to_index(indent).to_i64())), ' ');
  }
  if (!separators.is_none()) {
    format.item_separator = cast<Str>(separators.getitem(0)).to_std();
    format.key_separator = cast<Str>(separators.getitem(1)).to_std();
  }
  if constexpr (!std::same_as<D, NoneType>) format.fallback = [&fallback](const Any& x) { return Any(fallback(x)); };
  detail::Writer writer(format);
  writer.write(obj);
  return writer.out;
}

inline Any loads(const Str& s) {
  if (s.is_none()) throw_type_error("the JSON object must be str, bytes or bytearray, not NoneType");
  return detail::Reader(s.view()).document();
}
// bytes or bytearray in UTF-8, UTF-16 or UTF-32, or an Any holding one of those or a str.
template <class T>
  requires(!StrLike<T>)
Any loads(const T& s) {
  if constexpr (std::same_as<T, Any>)
    if (s.is_str()) return loads(s.as_str());
  const py::detail::ByteView text(s, "the JSON object must be str, bytes or bytearray, not {}");
  const std::string_view v = *text;
  const auto zero = [&](std::size_t i) { return v[i] == 0; };
  Codec codec = Codec::Utf8Sig;
  if (v.starts_with(std::string_view("\0\0\xFE\xFF", 4)) || v.starts_with(std::string_view("\xFF\xFE\0\0", 4))) codec = Codec::Utf32;
  else if (v.starts_with("\xFE\xFF") || v.starts_with("\xFF\xFE")) codec = Codec::Utf16;
  else if (v.size() >= 4 && zero(0)) codec = zero(1) ? Codec::Utf32BE : Codec::Utf16BE;
  else if (v.size() >= 4 && zero(1)) codec = zero(2) && zero(3) ? Codec::Utf32LE : Codec::Utf16LE;
  else if (v.size() == 2 && zero(0)) codec = Codec::Utf16BE;
  else if (v.size() == 2 && zero(1)) codec = Codec::Utf16LE;
  return loads(decode_bytes(v, codec, "strict"));
}

}  // namespace py::json

namespace py::json {

// load(file) and dump(obj, file, options of dumps...): the file is anything with
// read() or write(), such as an open file or sys.stdout.
template <class F>
Any load(const F& file) {
  if constexpr (std::same_as<F, Any>) return loads(file.call_method("read"));
  else return loads(file->read());
}
template <class T, class F, class... Options>
void dump(const T& obj, const F& file, Options&&... options) {
  const Str text = dumps(obj, std::forward<Options>(options)...);
  if constexpr (std::same_as<F, Any>) file.call_method("write", text);
  else file->write(text);
}

}  // namespace py::json
