// Python's `string` module.
#pragma once

#include "pyrt.hpp"

namespace py::string {

inline const Str ascii_lowercase = "abcdefghijklmnopqrstuvwxyz";
inline const Str ascii_uppercase = "ABCDEFGHIJKLMNOPQRSTUVWXYZ";
inline const Str ascii_letters = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ";
inline const Str digits = "0123456789";
inline const Str hexdigits = "0123456789abcdefABCDEF";
inline const Str octdigits = "01234567";
inline const Str punctuation = "!\"#$%&'()*+,-./:;<=>?@[\\]^_`{|}~";
inline const Str whitespace = " \t\n\r\v\f";
inline const Str printable = digits + ascii_letters + punctuation + whitespace;

inline Str capwords(const Str& s, const Str& sep = None) {
  List<Str> words = List<Str>::make();
  for (const auto& word : s.split(sep)) words.append(word.capitalize());
  return (sep.is_none() ? Str(" ") : sep).join(words);
}

// "$name", "${name}" and "$$".
class Template : public Object {
 public:
  Str template_;
  explicit Template(const Str& text) : template_(text) {}

  Str substitute(const Any& mapping = None, const Dict<Str, Any>& kws = None) const { return filled(mapping, kws, true); }
  Str safe_substitute(const Any& mapping = None, const Dict<Str, Any>& kws = None) const { return filled(mapping, kws, false); }
  bool is_valid() const {
    bool ok = true;
    scan([&](Kind kind, std::string_view, std::size_t, std::size_t) { ok &= kind != Kind::Invalid; });
    return ok;
  }
  List<Str> get_identifiers() const {
    auto names = List<Str>::make();
    scan([&](Kind kind, std::string_view name, std::size_t, std::size_t) {
      if (kind == Kind::Name && !names.contains(Str(name))) names.append(Str(name));
    });
    return names;
  }

  Str py_type_name() override { return "Template"; }
  std::string_view py_module() override { return "string"; }
  Any py_getattr(std::string_view name) override { return name == "template" ? Any(template_) : Object::py_getattr(name); }
  Any py_call_method(std::string_view name, const Args& args) override {
    if (name == "substitute" || name == "safe_substitute") {
      auto kws = Dict<Str, Any>::make();
      for (const auto& [key, value] : args.kw) kws.set(Str(key), value);
      return filled(args.pos.empty() ? Any() : args.pos[0], kws, name == "substitute");
    }
    if (name == "is_valid") return is_valid();
    if (name == "get_identifiers") return get_identifiers();
    return Object::py_call_method(name, args);
  }

 private:
  enum class Kind { Dollar, Name, Invalid };
  static bool letter(char c) { return (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || c == '_'; }
  static std::size_t name_end(std::string_view s, std::size_t at) {
    if (at >= s.size() || !letter(s[at])) return at;
    while (at < s.size() && (letter(s[at]) || (s[at] >= '0' && s[at] <= '9'))) ++at;
    return at;
  }
  // Calls found(kind, name, start, end) for each `$`.
  template <class F>
  void scan(F&& found) const {
    const std::string_view s = template_.view();
    for (std::size_t at = s.find('$'); at != s.npos;) {
      std::size_t end = at + 1;
      if (s.substr(end, 1) == "$") {
        found(Kind::Dollar, {}, at, ++end);
      } else if (const std::size_t stop = name_end(s, end); stop != end) {
        found(Kind::Name, s.substr(end, stop - end), at, stop);
        end = stop;
      } else if (const std::size_t close = name_end(s, end + 1); s.substr(end, 1) == "{" && close != end + 1 && s.substr(close, 1) == "}") {
        found(Kind::Name, s.substr(end + 1, close - end - 1), at, close + 1);
        end = close + 1;
      } else {
        found(Kind::Invalid, {}, at, end);
      }
      at = s.find('$', end);
    }
  }
  Str filled(const Any& mapping, const Dict<Str, Any>& kws, bool strict) const {
    if (template_.is_none()) throw_type_error("expected string or bytes-like object, got 'NoneType'");
    const std::string_view s = template_.view();
    std::string text;
    std::size_t done = 0;
    scan([&](Kind kind, std::string_view name, std::size_t start, std::size_t end) {
      text += s.substr(done, start - done);
      done = end;
      if (kind == Kind::Dollar) {
        text += '$';
      } else if (kind == Kind::Invalid) {
        if (strict) complain(s, start);
        text += s.substr(start, end - start);
      } else if (const Str key(name); !is_none(kws) && kws.contains(key)) {
        text += str(kws[key]).view();
      } else if (!mapping.is_none()) {
        try {
          text += str(mapping[key]).view();
        } catch (const Raised& error) {
          if (strict || !error.is<KeyError>()) throw;
          text += s.substr(start, end - start);
        }
      } else if (strict) {
        throw_new<KeyError>(key);
      } else {
        text += s.substr(start, end - start);
      }
    });
    return text += s.substr(done);
  }
  [[noreturn]] static void complain(std::string_view s, std::size_t at) {
    const std::string_view before = s.substr(0, at + 1);
    std::size_t line = 1, start = 0;
    for (std::size_t i = 0; i < at; ++i)
      if (s[i] == '\n') ++line, start = i + 1;
    throw_value_error(fmt("Invalid placeholder in string: line {}, col {}", Int(static_cast<std::int64_t>(line)),
                          utf8_length(before.substr(start))).to_std());
  }
};

}  // namespace py::string
