// The format mini-language, f-strings, str.format and `%` formatting.
#pragma once

#include "func_impl.hpp"

namespace py {

namespace detail {

// [[fill]align][sign][z][#][0][width][grouping][.precision][type]
struct FormatSpec {
  std::string fill = " ";
  char align = 0;      // < > = ^
  char sign = 0;       // + - space
  bool no_negative_zero = false;
  bool alternate = false;
  bool zero = false;
  std::int64_t width = -1;
  char grouping = 0;   // , _
  int precision = -1;
  char type = 0;
};

inline FormatSpec parse_spec(std::string_view s, std::string_view type_name) {
  FormatSpec r;
  const std::string_view whole = s;
  const auto peek = [&](std::size_t i = 0) { return i < s.size() ? s[i] : '\0'; };
  const auto is_align = [](char c) { return c == '<' || c == '>' || c == '=' || c == '^'; };
  const auto number = [&] {
    std::int64_t n = 0;
    for (; !s.empty() && s[0] >= '0' && s[0] <= '9'; s.remove_prefix(1)) {
      n = n * 10 + (s[0] - '0');
      if (n > std::numeric_limits<int>::max()) throw_value_error("Too many decimal digits in format string");
    }
    return n;
  };
  const std::size_t first = s.empty() ? 0 : utf8_width(s[0]);
  const bool has_fill = first && is_align(peek(first));
  if (has_fill) {
    r.fill = s.substr(0, first);
    r.align = s[first];
    s.remove_prefix(first + 1);
  } else if (is_align(peek())) {
    r.align = s[0];
    s.remove_prefix(1);
  }
  const auto accept = [&](char c) {
    if (peek() != c) return false;
    s.remove_prefix(1);
    return true;
  };
  for (const char c : {'+', '-', ' '})
    if (!r.sign && accept(c)) r.sign = c;
  r.no_negative_zero = accept('z');
  r.alternate = accept('#');
  if (!has_fill && peek() == '0') {
    r.fill = "0";
    if (!r.align) {
      r.zero = true;
      r.align = '=';
    }
  }
  if (peek() >= '0' && peek() <= '9') r.width = number();
  if (accept(',')) r.grouping = ',';
  if (accept('_')) {
    if (r.grouping) throw_value_error("Cannot specify both ',' and '_'.");
    r.grouping = '_';
  }
  if (peek() == ',' && r.grouping) throw_value_error(r.grouping == ',' ? "Cannot specify ',' with ','." : "Cannot specify both ',' and '_'.");
  if (accept('.')) {
    if (!(peek() >= '0' && peek() <= '9')) throw_value_error("Format specifier missing precision");
    r.precision = static_cast<int>(number());
  }
  if (s.size() > 1)
    throw_value_error("Invalid format specifier '" + std::string(whole) + "' for object of type '" + std::string(type_name) + "'");
  if (!s.empty()) r.type = s[0];
  if (r.grouping && r.type && !std::strchr(r.grouping == ',' ? "defgEG%F" : "defgEG%FboxX", r.type))
    throw_value_error(std::string("Cannot specify '") + r.grouping + "' with '" + r.type + "'.");
  return r;
}

[[noreturn]] PYRT_COLD inline void unknown_code(char type, std::string_view type_name) {
  throw_value_error(std::string("Unknown format code '") + type + "' for object of type '" + std::string(type_name) + "'");
}

// Appends text padded to the width; `prefix` (sign, 0x) stays in front for '='.
inline void append_padded(std::string& out, const FormatSpec& f, std::string_view prefix, std::string_view text, char default_align) {
  const auto length = static_cast<std::int64_t>(utf8_length(prefix) + utf8_length(text));
  const std::int64_t room = std::max<std::int64_t>(f.width - length, 0);
  const char align = f.align ? f.align : default_align;
  const auto fill = [&](std::int64_t n) { for (; n > 0; --n) out += f.fill; };
  const std::int64_t left = align == '<' || align == '=' ? 0 : align == '^' ? room / 2 : room;
  fill(left);
  out += prefix;
  if (align == '=') fill(room);
  out += text;
  if (align != '=') fill(room - left);
}

// Number text = digits + rest (".5e+10", "%"): inserts separators into the
// digits, zero padding included, then pads.
inline void append_number(std::string& out, const FormatSpec& f, std::string_view prefix, std::string_view digits,
                          std::string_view rest) {
  std::string body;
  if (f.grouping) {
    const std::size_t group = f.type && std::strchr("boxX", f.type) ? 4 : 3;
    const std::int64_t least = f.fill == "0" && f.align == '=' ? f.width - static_cast<std::int64_t>(prefix.size() + rest.size()) : 0;
    std::string reversed;
    std::size_t n = 0;
    for (std::size_t i = digits.size(); i > 0 || static_cast<std::int64_t>(reversed.size()) < least; ++n) {
      if (n > 0 && n % group == 0) reversed += f.grouping;
      reversed += i > 0 ? digits[--i] : '0';
    }
    body.assign(reversed.rbegin(), reversed.rend());
  } else if (f.fill.size() == 1) {  // all of it has one byte for a character
    const std::int64_t room = std::max<std::int64_t>(f.width - static_cast<std::int64_t>(prefix.size() + digits.size() + rest.size()), 0);
    const std::int64_t left = f.align == '<' || f.align == '=' ? 0 : f.align == '^' ? room / 2 : room;
    out.append(static_cast<std::size_t>(left), f.fill[0]).append(prefix);
    if (f.align == '=') out.append(static_cast<std::size_t>(room), f.fill[0]);
    out.append(digits).append(rest);
    if (f.align != '=') out.append(static_cast<std::size_t>(room - left), f.fill[0]);
    return;
  } else {
    body = digits;
  }
  body += rest;
  append_padded(out, f, prefix, body, '>');
}

inline std::string sign_text(bool negative, char sign) { return negative ? "-" : sign == '+' ? "+" : sign == ' ' ? " " : ""; }

// |d| in the style of type e f g % or 0 (repr-like), without sign.
inline std::string float_digits(double d, char type, int precision, bool alternate) {
  const char lower = static_cast<char>(type | 0x20);
  const bool upper = type >= 'A' && type <= 'Z';
  std::string s;
  if (!std::isfinite(d)) {
    s = std::isnan(d) ? "nan" : "inf";
  } else if (type == 0 && precision < 0) {
    s = float_repr(std::fabs(d));
  } else {
    if (precision < 0) precision = 6;
    if (type == '%') d *= 100;
    d = std::fabs(d);
    char small[400];
    std::string large;
    const std::size_t size = static_cast<std::size_t>(precision) + 340;
    if (size > sizeof small) large.resize(size);
    char* const buffer = size > sizeof small ? large.data() : small;
    const auto print = [&](const char* format, int p) {
      const int n = std::snprintf(buffer, size, format, p, d);
      return std::string(buffer, static_cast<std::size_t>(n));
    };
    if (std::uint64_t whole; (type == '%' || lower == 'f') && !alternate && scaled_exactly(d, precision, whole)) {
      char* const end = small + 32;
      char* at = end;
      for (int i = 0; i < precision; ++i, whole /= 10) *--at = static_cast<char>('0' + whole % 10);
      if (precision) *--at = '.';
      do *--at = static_cast<char>('0' + whole % 10); while (whole /= 10);
      s.assign(at, end);
    } else if (type == '%' || lower == 'f') {
      s = print(alternate ? "%#.*f" : "%.*f", precision);
    } else if (lower == 'e') {
      s = print(alternate ? "%#.*e" : "%.*e", precision);
    } else if (type != 0) {
      s = print(alternate ? "%#.*g" : "%.*g", precision);
    } else {  // no type but a precision: like g, keeping ".0"
      precision = std::max(precision, 1);
      const std::string e = print("%.*e", precision - 1);
      const int exponent = std::atoi(e.c_str() + e.find('e') + 1);
      if (d != 0 && (exponent < -4 || exponent >= precision - 1)) {
        s = e;
        const std::size_t at = s.find('e');
        std::size_t keep = at;
        if (s.find('.') < at && !alternate) {
          while (s[keep - 1] == '0') --keep;
          if (s[keep - 1] == '.') --keep;
        }
        s.erase(keep, at - keep);
      } else {
        s = print("%.*f", std::max(precision - 1 - (d == 0 ? 0 : exponent), 1));
        if (!alternate)
          while (s.back() == '0' && s[s.size() - 2] != '.') s.pop_back();
      }
    }
  }
  if (type == '%') s += '%';
  if (upper)
    for (char& c : s)
      if (c >= 'a' && c <= 'z') c = static_cast<char>(c - 32);
  return s;
}

inline void format_double(std::string& out, double x, const FormatSpec& f, std::string_view type_name) {
  if (f.type && !std::strchr("eEfFgGn%", f.type)) unknown_code(f.type, type_name);
  const char type = f.type == 'n' ? 'g' : f.type;
  const std::string s = float_digits(x, type, f.precision, f.alternate);
  bool negative = std::signbit(x) && !std::isnan(x);
  if (f.no_negative_zero && negative && s.find_first_of("123456789iI") == std::string::npos) negative = false;
  std::size_t split = 0;
  while (split < s.size() && s[split] >= '0' && s[split] <= '9') ++split;
  append_number(out, f, sign_text(negative, f.sign), std::string_view(s).substr(0, split), std::string_view(s).substr(split));
}

inline void format_int(std::string& out, const Int& x, const FormatSpec& f, std::string_view type_name) {
  if (f.type && std::strchr("eEfFgG%", f.type)) return format_double(out, to_double(x), f, type_name);
  if (f.precision >= 0) throw_value_error("Precision not allowed in integer format specifier");
  if (f.no_negative_zero) throw_value_error("Negative zero coercion (z) not allowed in integer format specifier");
  int base = 10;
  switch (f.type) {
    case 0: case 'd': case 'n': break;
    case 'b': base = 2; break;
    case 'o': base = 8; break;
    case 'x': case 'X': base = 16; break;
    case 'c':
      if (f.sign) throw_value_error("Sign not allowed with integer format specifier 'c'");
      if (f.alternate) throw_value_error("Alternate form (#) not allowed with integer format specifier 'c'");
      if (x < 0 || x > 0x10FFFF) throw_overflow_error("%c arg not in range(0x110000)");
      return append_padded(out, f, "", chr(x).view(), '>');
    default: unknown_code(f.type, type_name);
  }
  std::string digits;
  if (base == 10) append_int(digits, x);
  else digits = int_to_base(x, base, f.type == 'X');
  const bool negative = digits[0] == '-';
  std::string prefix = sign_text(negative, f.sign);
  if (f.alternate && base != 10) (prefix += '0') += f.type;
  append_number(out, f, prefix, std::string_view(digits).substr(negative), "");
}

inline void format_text(std::string& out, std::string_view s, FormatSpec f) {
  if (f.type && f.type != 's') unknown_code(f.type, "str");
  if (f.sign) throw_value_error(f.sign == ' ' ? "Space not allowed in string format specifier" : "Sign not allowed in string format specifier");
  if (f.no_negative_zero) throw_value_error("Negative zero coercion (z) not allowed in string format specifier");
  if (f.alternate) throw_value_error("Alternate form (#) not allowed in string format specifier");
  if (f.grouping) throw_value_error(std::string("Cannot specify '") + f.grouping + "' with 's'.");
  if (f.align == '=') {
    if (!f.zero) throw_value_error("'=' alignment not allowed in string format specifier");
    f.align = '<';  // '05' on a string pads on the right with zeros
  }
  if (f.precision >= 0) {
    std::size_t bytes = 0;
    for (int i = 0; i < f.precision && bytes < s.size(); ++i) bytes += utf8_width(s[bytes]);
    s = s.substr(0, bytes);
  }
  append_padded(out, f, "", s, '<');
}

}  // namespace detail

inline void format_to(std::string& out, const Int& x, std::string_view spec) {
  if (spec.empty()) append_int(out, x);
  else detail::format_int(out, x, detail::parse_spec(spec, "int"), "int");
}
inline void format_to(std::string& out, double x, std::string_view spec) {
  if (spec.empty()) out += float_repr(x);
  else detail::format_double(out, x, detail::parse_spec(spec, "float"), "float");
}
inline void format_to(std::string& out, const Str& x, std::string_view spec) {
  if (x.is_none()) return format_to(out, Any(), spec);
  if (spec.empty()) out += x.view();
  else detail::format_text(out, x.view(), detail::parse_spec(spec, "str"));
}
inline void format_to(std::string& out, const Any& x, std::string_view spec) {
  if (x.is_str()) format_to(out, x.as_str(), spec);
  else if (x.is_float()) format_to(out, x.as_float(), spec);
  else if (x.is_int()) format_to(out, x.as_int(), spec);
  else if (x.is_bool()) {
    if (spec.empty()) out += x.as_bool() ? "True" : "False";
    else detail::format_int(out, x.as_int(), detail::parse_spec(spec, "bool"), "bool");
  } else if (x.is_none()) {
    if (!spec.empty()) throw_type_error("unsupported format string passed to NoneType.__format__");
    out += "None";
  } else {
    out += x.object()->py_format(Str(spec)).view();
  }
}
template <class T>
void format_to(std::string& out, const T& x, std::string_view spec) {
  if constexpr (std::same_as<T, bool>) format_to(out, Any(x), spec);
  else if constexpr (IntLike<T>) format_to(out, Int(x), spec);
  else if constexpr (std::floating_point<T>) format_to(out, static_cast<double>(x), spec);
  else if constexpr (StrLike<T>) format_to(out, Str(x), spec);
  else if (spec.empty() && !Handle<T>) append_str(out, x);
  else format_to(out, Any(x), spec);
}
template <class T>
Str format(const T& x, const Str& spec) {
  std::string out;
  format_to(out, x, spec.view());
  return out;
}

template <class T>
FmtArg FmtArg::of(const T& x) {
  return {std::addressof(x),
          [](std::string& out, const void* p, char conversion, std::string_view spec) {
            const T& v = *static_cast<const T*>(p);
            if (conversion == 0) return format_to(out, v, spec);
            const Str s = conversion == 'r' ? repr(v) : conversion == 'a' ? ascii(v) : str(v);
            format_to(out, s, spec);
          },
          [](const void* p) -> Any { return Any(*static_cast<const T*>(p)); }};
}

namespace detail {

// Where the fields of a format string get their values.
struct FormatFields {
  const FmtArg* args;
  std::size_t count;
  const Args* named = nullptr;   // keyword arguments
  std::size_t next = 0;          // automatic numbering
  bool manual = false;
  const void* mapping = nullptr;  // str.format_map: read(mapping, name) gives a value
  Any (*read)(const void* mapping, const Str& name) = nullptr;
};

void format_fields(std::string& out, std::string_view s, FormatFields& fields, int depth);

inline void format_field(std::string& out, std::string_view name, char conversion, std::string_view spec, FormatFields& fields) {
  const std::size_t end = std::min(name.find_first_of(".["), name.size());
  const std::string_view head = name.substr(0, end);
  std::string_view path = name.substr(end);
  const bool numeric = !head.empty() && head.find_first_not_of("0123456789") == std::string_view::npos;
  Any named;
  FmtArg arg{};
  if (fields.mapping) {
    if (head.empty() || numeric) throw_value_error("Format string contains positional fields");
    named = fields.read(fields.mapping, Str(head));
    arg = FmtArg::of(named);
  } else if (head.empty() || numeric) {
    if (head.empty() ? fields.manual : fields.next > 0)
      throw_value_error(head.empty() ? "cannot switch from manual field specification to automatic field numbering"
                                     : "cannot switch from automatic field numbering to manual field specification");
    std::size_t i = fields.next;
    if (numeric) {
      i = 0;
      std::from_chars(head.data(), head.data() + head.size(), i);
      fields.manual = true;
    } else {
      ++fields.next;
    }
    if (i >= fields.count) throw_error<IndexError>("Replacement index " + std::to_string(i) + " out of range for positional args tuple");
    arg = fields.args[i];
  } else {
    bool found = false;
    if (fields.named)
      for (const auto& [key, value] : fields.named->kw)
        if (key.view() == head) {
          named = value;
          found = true;
        }
    if (!found) throw_key_error(Str(head));
    arg = FmtArg::of(named);
  }
  Any inner;
  if (!path.empty()) {
    inner = arg.box(arg.value);
    while (!path.empty()) {
      if (path[0] == '.') {
        const std::size_t stop = std::min(path.find_first_of(".[", 1), path.size());
        inner = inner.getattr(path.substr(1, stop - 1));
        path.remove_prefix(stop);
      } else {
        const std::size_t close = path.find(']');
        if (path[0] != '[' || close == std::string_view::npos) throw_value_error("Missing ']' in format string");
        const std::string_view key = path.substr(1, close - 1);
        std::int64_t i = 0;
        const bool integer = !key.empty() && key.find_first_not_of("0123456789") == std::string_view::npos;
        if (integer) std::from_chars(key.data(), key.data() + key.size(), i);
        inner = inner.getitem(integer ? Any(i) : Any(key));
        path.remove_prefix(close + 1);
      }
    }
    arg = FmtArg::of(inner);
  }
  if (spec.find('{') == std::string_view::npos) return arg.write(out, arg.value, conversion, spec);
  std::string expanded;
  format_fields(expanded, spec, fields, 1);
  arg.write(out, arg.value, conversion, expanded);
}

inline void format_fields(std::string& out, std::string_view s, FormatFields& fields, int depth) {
  if (depth > 1) throw_value_error("Max string recursion exceeded");
  while (!s.empty()) {
    const std::size_t brace = s.find_first_of("{}");
    if (brace == std::string_view::npos) {
      out += s;
      return;
    }
    out += s.substr(0, brace);
    const char c = s[brace];
    s.remove_prefix(brace + 1);
    if (!s.empty() && s[0] == c) {  // {{ or }}
      out += c;
      s.remove_prefix(1);
      continue;
    }
    if (c == '}') throw_value_error("Single '}' encountered in format string");
    if (s.empty()) throw_value_error("Single '{' encountered in format string");
    std::size_t end = 0;
    for (int open = 1; end < s.size(); ++end) {
      open += s[end] == '{' ? 1 : s[end] == '}' ? -1 : 0;
      if (open == 0) break;
    }
    if (end == s.size()) throw_value_error("expected '}' before end of string");
    const std::string_view field = s.substr(0, end);
    s.remove_prefix(end + 1);
    std::size_t name_end = 0;  // the name may hold ! and : inside [...]
    for (bool in_key = false; name_end < field.size(); ++name_end) {
      if (field[name_end] == '[') in_key = true;
      if (field[name_end] == ']') in_key = false;
      if (!in_key && (field[name_end] == '!' || field[name_end] == ':')) break;
    }
    std::string_view rest = field.substr(name_end);
    char conversion = 0;
    if (!rest.empty() && rest[0] == '!') {
      if (rest.size() < 2) throw_value_error("end of string while looking for conversion specifier");
      conversion = rest[1];
      if (!std::strchr("rsa", conversion)) throw_value_error(std::string("Unknown conversion specifier '") + conversion + "'");
      rest.remove_prefix(2);
      if (!rest.empty() && rest[0] != ':') throw_value_error("expected ':' after conversion specifier");
    }
    if (!rest.empty()) rest.remove_prefix(1);
    format_field(out, field.substr(0, name_end), conversion, rest, fields);
  }
}

}  // namespace detail

inline Str fmt_args(std::string_view format, const FmtArg* args, std::size_t count) {
  detail::FormatFields fields{args, count};
  thread_local std::string kept;  // its memory serves the next text; a __format__ in between finds it empty
  std::string out = std::move(kept);
  out.clear();
  out.reserve(format.size() + 16 * count);
  detail::format_fields(out, format, fields, 0);
  Str made(std::string_view{out});
  if (out.capacity() <= 4096) kept = std::move(out);
  return made;
}

// ---- str.format ----------------------------------------------------------------
inline Str Str::format_args(const Args& args) const {
  std::vector<FmtArg> list;
  for (const Any& x : args.pos) list.push_back(FmtArg::of(x));
  detail::FormatFields fields{list.data(), list.size(), &args};
  std::string out;
  detail::format_fields(out, need("format")->view(), fields, 0);
  return out;
}
template <class... A>
Str Str::format(const A&... args) const {
  return fmt(need("format")->view(), args...);
}
template <class... A>
Str Str::format_kw(const Dict<Str, Any>& kwargs, const A&... args) const {
  Args all = Args::of(args...);
  for (const auto& key : kwargs) all.kw.emplace_back(key, kwargs[key]);
  return format_args(all);
}
template <class M>
Str Str::format_map(const M& mapping) const {
  detail::FormatFields fields{nullptr, 0};
  fields.mapping = &mapping;
  fields.read = [](const void* m, const Str& name) -> Any {
    M handle = *static_cast<const M*>(m);
    if constexpr (requires { handle[name]; } && !std::same_as<M, Any>) return Any(handle[name]);
    else return Any(handle).getitem(name);
  };
  std::string out;
  detail::format_fields(out, need("format_map")->view(), fields, 0);
  return out;
}
template <class It>
Str Str::format_star(const It& args) const {
  Args all;
  for (const auto& x : args) all.pos.push_back(Any(x));
  return format_args(all);
}

// ---- printf-style ------------------------------------------------------------------
namespace detail {

// The text for %s and %b in a bytes format: raw bytes only.
inline std::string percent_bytes(const Any& v) {
  if (const Ref<ByteStore> store = byte_store(v)) return store->data;
  Any made;
  if (!v.object() || !v.object()->py_bytes(made))
    throw_type_error("%b requires a bytes-like object, or an object that implements __bytes__, not '" + type_name_std(v) + "'");
  if (!made.is<Bytes>()) throw_type_error("__bytes__ returned non-bytes (type " + type_name_std(made) + ")");
  return cast<Bytes>(made).get()->data;
}
// `format % args`.  mapping: the right side is a dict, so %(name)s works.  raw: a bytes format.
// %d takes an IntEnum, and whatever else has __index__().
inline Any plain_number(const Any& v) {
  Int index;
  Object* const object = v.object();
  return object && object->py_index(index) ? Any(index) : v;
}

inline std::string percent_format(std::string_view s, const std::vector<FmtArg>& args, const Any* mapping, bool raw) {
  const std::string_view whole = s;
  std::string out;
  std::size_t next = 0;
  bool used_mapping = false;
  const auto take = [&]() -> const FmtArg& {
    if (next >= args.size()) throw_type_error("not enough arguments for format string");
    return args[next++];
  };
  while (true) {
    const std::size_t percent = s.find('%');
    out += s.substr(0, percent);
    if (percent == std::string_view::npos) break;
    s.remove_prefix(percent + 1);
    const auto peek = [&] {
      if (s.empty()) throw_value_error("incomplete format");
      return s[0];
    };
    Any item;
    FmtArg from_mapping{};
    if (peek() == '(') {
      std::size_t end = 0;
      for (int open = 0; end < s.size(); ++end) {
        open += s[end] == '(' ? 1 : s[end] == ')' ? -1 : 0;
        if (open == 0) break;
      }
      if (end == s.size()) throw_value_error("incomplete format key");
      if (!mapping) throw_type_error("format requires a mapping");
      const std::string_view key = s.substr(1, end - 1);
      item = mapping->getitem(raw ? Any(Bytes(key)) : Any(Str(key)));
      from_mapping = FmtArg::of(item);
      used_mapping = true;
      s.remove_prefix(end + 1);
    }
    FormatSpec f;
    bool left = false;
    for (bool flag = true; flag;) {
      switch (peek()) {
        case '-': left = true; break;
        case '+': f.sign = '+'; break;
        case ' ': if (!f.sign) f.sign = ' '; break;
        case '#': f.alternate = true; break;
        case '0': f.zero = true; break;
        default: flag = false;
      }
      if (flag) s.remove_prefix(1);
    }
    const auto number = [&]() -> std::int64_t {
      if (peek() == '*') {
        s.remove_prefix(1);
        const FmtArg& a = take();
        const Any v = plain_number(a.box(a.value));
        if (!is_integer(v)) throw_type_error("* wants int");
        return v.as_int().to_i64();
      }
      std::int64_t n = 0;
      for (; peek() >= '0' && peek() <= '9'; s.remove_prefix(1)) n = n * 10 + (s[0] - '0');
      return n;
    };
    f.width = number();
    if (f.width < 0) {
      left = true;
      f.width = -f.width;
    }
    if (peek() == '.') {
      s.remove_prefix(1);
      f.precision = static_cast<int>(std::max<std::int64_t>(number(), 0));
    }
    while (peek() == 'h' || peek() == 'l' || peek() == 'L') s.remove_prefix(1);
    const char type = peek();
    s.remove_prefix(1);
    if (type == '%') {
      out += '%';
      continue;
    }
    if (raw && static_cast<signed char>(type) < 0) throw_overflow_error("character argument not in range(0x110000)");
    if (!std::strchr(raw ? "diuoxXeEfFgGcrsab" : "diuoxXeEfFgGcrsa", type))
      throw_value_error(std::string("unsupported format character '") + type + "' (0x" + int_to_base(static_cast<unsigned char>(type), 16) +
                        ") at index " + std::to_string(raw ? whole.size() - s.size() - 1 : utf8_length(whole) - utf8_length(s) - 1));
    const FmtArg& arg = from_mapping.value ? from_mapping : take();
    f.align = left ? '<' : f.zero ? '=' : '>';
    if (f.align == '=') f.fill = "0";
    if (raw && std::strchr("rsabc", type)) {
      const Any v = arg.box(arg.value);
      std::string text;
      if (type == 'c') {
        if (is_integer(v)) {
          if (v.as_int() < 0 || v.as_int() > 255) throw_overflow_error("%c arg not in range(256)");
          text = static_cast<char>(v.as_int().to_i64());
        } else {
          const Ref<ByteStore> store = byte_store(v);
          if (!store || store->data.size() != 1) throw_type_error("%c requires an integer in range(256) or a single byte");
          text = store->data;
        }
      } else {
        text = type == 's' || type == 'b' ? percent_bytes(v) : ascii(v).to_std();
        if (f.precision >= 0) text = text.substr(0, static_cast<std::size_t>(f.precision));
      }
      const std::size_t room = static_cast<std::size_t>(std::max<std::int64_t>(f.width - static_cast<std::int64_t>(text.size()), 0));
      if (!left) out.append(room, ' ');
      out += text;
      if (left) out.append(room, ' ');
      continue;
    }
    if (std::strchr("rsa", type)) {
      std::string text;
      arg.write(text, arg.value, type, "");
      f.align = left ? '<' : '>';
      f.fill = " ";
      f.sign = 0;
      f.alternate = f.zero = false;
      format_text(out, text, f);
      continue;
    }
    Any v = plain_number(arg.box(arg.value));
    if (type == 'c') {
      f.fill = " ";
      f.align = left ? '<' : '>';
      if (!is_integer(v) && !(v.is_str() && v.as_str().size() == 1)) throw_type_error("%c requires int or char");
      append_padded(out, f, "", v.is_str() ? v.as_str().view() : chr(v.as_int()).view(), '>');
    } else if (std::strchr("eEfFgG", type)) {
      const bool converts = !is_number(v) && v.object() && v.object()->py_hasattr("__float__");  // a Fraction
      if (!is_number(v) && !converts) throw_type_error("must be real number, not " + type_name_std(v));
      f.type = type;
      format_double(out, converts ? v.object()->py_float() : number_as_double(v), f, "float");
    } else {
      const bool decimal = std::strchr("diu", type) != nullptr;
      if (decimal && v.object() && !is_integer(v) && v.object()->py_hasattr("__int__")) v = v.object()->py_int();
      if (!(is_integer(v) || (decimal && v.is_float())))
        throw_type_error(std::string("%") + type + " format: " + (decimal ? "a real number is required, not " : "an integer is required, not ") +
                         type_name_std(v));
      const int base = decimal ? 10 : type == 'o' ? 8 : 16;
      std::string digits = int_to_base(v.is_float() ? float_to_int(v.as_float()) : v.as_int(), base, type == 'X');
      std::string prefix = sign_text(digits[0] == '-', f.sign);
      if (digits[0] == '-') digits.erase(0, 1);
      if (f.precision > static_cast<int>(digits.size())) digits.insert(0, static_cast<std::size_t>(f.precision) - digits.size(), '0');
      if (f.alternate && !decimal) (prefix += '0') += type;
      append_padded(out, f, prefix, digits, '>');
    }
  }
  if (next < args.size() && !mapping && !used_mapping) throw_type_error(raw ? "not all arguments converted during bytes formatting" : "not all arguments converted during string formatting");
  return out;
}

template <class T>
inline constexpr bool is_tuple = false;
template <class... Ts>
inline constexpr bool is_tuple<Tuple<Ts...>> = true;
template <class T, std::size_t... I>
std::vector<FmtArg> tuple_args([[maybe_unused]] const T& x, std::index_sequence<I...>) {
  return {FmtArg::of(get<I>(x))...};
}
template <class T>
inline constexpr bool is_vtuple = false;
template <class T>
inline constexpr bool is_vtuple<VTuple<T>> = true;
template <class T>
inline constexpr bool is_dict = false;
template <class K, class V>
inline constexpr bool is_dict<Dict<K, V>> = true;

}  // namespace detail

namespace detail {
// `s % x` for any x.
template <class T>
std::string percent_apply(std::string_view s, const T& x, bool raw) {
  if constexpr (is_tuple<T>) {
    return percent_format(s, tuple_args(x, std::make_index_sequence<std::tuple_size_v<T>>()), nullptr, raw);
  } else if constexpr (is_vtuple<T>) {
    std::vector<Any> items;
    for (const auto& item : x) items.push_back(Any(item));
    std::vector<FmtArg> args;
    for (const Any& item : items) args.push_back(FmtArg::of(item));
    return percent_format(s, args, nullptr, raw);
  } else {
    if constexpr (std::same_as<T, Any>)
      if (x.template is<VTuple<Any>>()) return percent_apply(s, detail::tuple_items(x), raw);
    if constexpr (requires { x->py_is_tuple(); })              // a named tuple
      if (x.get() && (x->py_is_tuple() || !x->py_container().empty())) return percent_apply(s, Any(x), raw);
    if constexpr (is_dict<T> || std::same_as<T, Any>) {
      const Any boxed(x);
      const bool mapping = is_dict<T> || (boxed.is_object() && (type_name_std(boxed) == "dict" || (!boxed.object()->py_container().empty() && boxed.object()->py_container() != "list")));
      return percent_format(s, {FmtArg::of(x)}, mapping ? &boxed : nullptr, raw);
    } else {
      return percent_format(s, {FmtArg::of(x)}, nullptr, raw);
    }
  }
}
}  // namespace detail

template <class T>
Str Str::percent(const T& x) const {
  if (!p_) throw_type_error("unsupported operand type(s) for %: 'NoneType' and '" + type_name_std(Any(x)) + "'");
  return detail::percent_apply(p_->view(), x, false);
}

}  // namespace py
