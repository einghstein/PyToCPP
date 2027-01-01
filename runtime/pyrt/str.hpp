// py::Str: Python's str.  A null handle is None.
//
// Storage is immutable, reference counted UTF-8.  Positions are code points:
// O(1) for ASCII text, and through a cached index of every 64th code point
// otherwise.  Single ASCII characters and "" are shared, never allocated.
// `s += t` appends in place while nobody else refers to the string, so building
// a string piece by piece is linear, as in CPython.
#pragma once

#include "int.hpp"

namespace py {

// An `int | None` argument (slice bounds, start/end of str.find...).
class OptInt {
 public:
  OptInt() noexcept = default;
  OptInt(NoneType) noexcept {}
  OptInt(const Int& v) : set_(true), v_(v) {}
  template <std::integral T>
  OptInt(T v) : set_(true), v_(v) {}
  template <std::same_as<Any> A>
  OptInt(const A& v);  // TypeError unless an int, a bool or None

  bool is_none() const noexcept { return !set_; }
  const Int& operator*() const noexcept { return v_; }

 private:
  bool set_ = false;
  Int v_;
};

// The positions selected by [start:stop:step] in a sequence of `length` items:
// `count` items beginning at `start`, `step` apart.
struct SliceRange {
  std::int64_t start, stop, step, count;
};
SliceRange resolve_slice(const OptInt& start, const OptInt& stop, const OptInt& step, std::int64_t length);
// An integer clamped to int64, as sequence code does with huge indices.
std::int64_t clamp_i64(const Int& v) noexcept;

class StrObj final : public Object {
 public:
  static StrObj* alloc(std::size_t capacity);
  static void operator delete(void* p) { ::operator delete(p); }
  ~StrObj() override { delete[] index; }

  char* data() noexcept { return reinterpret_cast<char*>(this + 1); }
  const char* data() const noexcept { return reinterpret_cast<const char*>(this + 1); }
  std::string_view view() const noexcept { return {data(), size}; }
  bool ascii() const noexcept { return size == length; }
  Str py_type_name() override;

  std::size_t size = 0;      // bytes
  std::size_t length = 0;    // code points
  std::size_t capacity = 0;  // bytes available in data()
  mutable std::int64_t hash = 0;           // 0: not computed yet
  mutable std::uint32_t* index = nullptr;  // byte offset of code points 0, 64, 128...

 private:
  StrObj() = default;
  static void* operator new(std::size_t header, std::size_t bytes) { return ::operator new(header + bytes); }
  static void operator delete(void* p, std::size_t) { ::operator delete(p); }
};

class StrIterator;

class Str {
 public:
  using object_type = StrObj;

  Str() noexcept = default;
  Str(NoneType) noexcept {}
  Str(std::string_view utf8);
  Str(const std::string& utf8) : Str(std::string_view(utf8)) {}
  template <std::size_t N>
  Str(const char (&literal)[N]) : Str(known(literal, N - 1)) {}  // may hold \0
  template <std::size_t N>
  Str(char (&buffer)[N]) : Str(std::string_view(buffer)) {}
  template <class P>
    requires std::same_as<P, const char*> || std::same_as<P, char*>
  Str(P c_string) : Str(std::string_view(c_string)) {}
  // The string made from this literal before, found by its address: `d["name"]` needs no new one each time.
  static StrObj* known(const char* literal, std::size_t size);
  explicit Str(StrObj* p) noexcept : p_(p) { if (p_) p_->py_incref(); }
  Str(const Str& o) noexcept : p_(o.p_) { if (p_) p_->py_incref(); }
  Str(Str&& o) noexcept : p_(std::exchange(o.p_, nullptr)) {}
  Str& operator=(Str o) noexcept { std::swap(p_, o.p_); return *this; }
  ~Str() { if (p_) p_->py_decref(); }

  static Str from_code_point(char32_t c);  // chr() without the range check
  static Str from_ascii(char c) noexcept;
  // Uninitialised storage for `bytes` bytes holding `length` code points; fill obj()->data().
  static Str uninit(std::size_t bytes, std::size_t length);

  StrObj* get() const noexcept { return p_; }
  bool is_none() const noexcept { return !p_; }
  // The UTF-8 bytes; TypeError if this is None.
  std::string_view view() const { return need("str")->view(); }
  std::string to_std() const { return std::string(view()); }
  std::int64_t size() const { return static_cast<std::int64_t>(need("len")->length); }  // code points
  char32_t code_point(std::int64_t i) const;       // no range check
  std::size_t byte_offset(std::int64_t i) const;   // of code point i, 0 <= i <= size()

  Str operator[](const Int& i) const;              // IndexError
  template <std::same_as<Any> A>
  Str operator[](const A& key) const;              // an int or a slice
  Str slice(const OptInt& start, const OptInt& stop = None, const OptInt& step = None) const;
  StrIterator begin() const;
  StrIterator end() const;

  friend Str operator+(Str a, const Str& b) { a += b; return a; }
  Str& operator+=(const Str& b);
  friend Str operator*(const Str& s, const Int& n) { return s.repeat(n); }
  friend Str operator*(const Int& n, const Str& s) { return s.repeat(n); }
  // printf-style formatting; x is a tuple, a dict for %(name)s, or a single value.
  template <class T>
  friend Str operator%(const Str& format, const T& x) { return format.percent(x); }

  bool contains(const Str& sub) const;
  Int count(const Str& sub, const OptInt& start = None, const OptInt& end = None) const;
  Int find(const Str& sub, const OptInt& start = None, const OptInt& end = None) const;
  Int rfind(const Str& sub, const OptInt& start = None, const OptInt& end = None) const;
  Int index(const Str& sub, const OptInt& start = None, const OptInt& end = None) const;
  Int rindex(const Str& sub, const OptInt& start = None, const OptInt& end = None) const;
  bool startswith(const Str& prefix, const OptInt& start = None, const OptInt& end = None) const;
  bool endswith(const Str& suffix, const OptInt& start = None, const OptInt& end = None) const;
  template <class T>  // a tuple of str, or Any
    requires(!std::convertible_to<const T&, Str>)
  bool startswith(const T& prefixes, const OptInt& start = None, const OptInt& end = None) const;
  template <class T>
    requires(!std::convertible_to<const T&, Str>)
  bool endswith(const T& suffixes, const OptInt& start = None, const OptInt& end = None) const;

  Str lower() const;
  Str upper() const;
  Str title() const;
  Str capitalize() const;
  Str swapcase() const;
  Str casefold() const;

  bool isalnum() const;
  bool isalpha() const;
  bool isascii() const { return need("isascii")->ascii(); }
  bool isdecimal() const;
  bool isdigit() const;
  bool isidentifier() const;
  bool islower() const;
  bool isnumeric() const;
  bool isprintable() const;
  bool isspace() const;
  bool istitle() const;
  bool isupper() const;

  Str strip(const Str& chars = None) const;
  Str lstrip(const Str& chars = None) const;
  Str rstrip(const Str& chars = None) const;
  Str removeprefix(const Str& prefix) const;
  Str removesuffix(const Str& suffix) const;
  Str replace(const Str& old, const Str& with, const Int& count = -1) const;
  Str center(const Int& width, const Str& fill = " ") const;
  Str ljust(const Int& width, const Str& fill = " ") const;
  Str rjust(const Int& width, const Str& fill = " ") const;
  Str zfill(const Int& width) const;
  Str expandtabs(const Int& tabsize = 8) const;

  List<Str> split(const Str& sep = None, const Int& maxsplit = -1) const;
  List<Str> rsplit(const Str& sep = None, const Int& maxsplit = -1) const;
  List<Str> splitlines(bool keepends = false) const;
  Tuple<Str, Str, Str> partition(const Str& sep) const;
  Tuple<Str, Str, Str> rpartition(const Str& sep) const;
  template <class It>
  Str join(const It& iterable) const;

  // str.format.  format_kw also takes the keyword arguments; format_star one
  // iterable holding all positional ones.
  template <class... A>
  Str format(const A&... args) const;
  template <class... A>
  Str format_kw(const Dict<Str, Any>& kwargs, const A&... args) const;
  template <class It>
  Str format_star(const It& args) const;
  Str format_args(const Args& args) const;
  template <class M>
  Str format_map(const M& mapping) const;  // looks names up in a dict, defaultdict or object

  template <class K, class V>
  Str translate(const Dict<K, V>& table) const;
  Str translate(const Any& table) const;
  template <class K, class V>
  static Dict<Any, Any> maketrans(const Dict<K, V>& table);
  static Dict<Any, Any> maketrans(const Str& from, const Str& to, const Str& remove = None);

  Bytes encode(const Str& encoding = "utf-8", const Str& errors = "strict") const;  // bytes_impl.hpp

  Str repeat(const Int& n) const;
  Str quoted() const;            // repr(s)
  Any call_method(std::string_view name, const Args& args) const;  // s.name(...) by name

 private:
  // The object behind the handle; AttributeError naming the method if None.
  StrObj* need(const char* method) const {
    if (!p_) [[unlikely]] none_error(method);
    return p_;
  }
  [[noreturn]] static void none_error(const char* method);
  template <class T>
  Str percent(const T& x) const;

  StrObj* p_ = nullptr;
};

// Iterates over one-character strings; shares ownership of the text.
class StrIterator {
 public:
  using value_type = Str;
  using difference_type = std::ptrdiff_t;
  StrIterator() = default;
  StrIterator(Str s, std::size_t pos) : s_(std::move(s)), pos_(pos) {}
  Str operator*() const;
  StrIterator& operator++();
  void operator++(int) { ++*this; }
  friend bool operator==(const StrIterator& a, const StrIterator& b) { return a.pos_ == b.pos_; }

 private:
  Str s_;
  std::size_t pos_ = 0;  // byte offset
};

// ---- UTF-8 helpers ----------------------------------------------------------
inline std::size_t utf8_width(char lead) noexcept {  // bytes in the character starting with `lead`
  const auto b = static_cast<unsigned char>(lead);
  return b < 0x80 ? 1 : b < 0xE0 ? 2 : b < 0xF0 ? 3 : 4;
}
char32_t utf8_decode(const char*& p) noexcept;       // reads one, advances p
void utf8_append(std::string& out, char32_t c);
std::size_t utf8_length(std::string_view bytes) noexcept;

bool str_equal(const Str& a, const Str& b) noexcept;  // None equals only None
int str_compare(const Str& a, const Str& b);          // by code point
std::int64_t hash_bytes(std::string_view bytes) noexcept;

Int ord(const Str& c);
Str chr(const Int& code);

}  // namespace py
