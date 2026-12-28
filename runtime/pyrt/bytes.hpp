// py::Bytes and py::ByteArray: Python's bytes and bytearray.  A null handle is None.
//
// Both point to a ByteStore.  A Bytes never changes while anybody else can see
// it, so `data += piece` appends in place when it is the only reference; a
// ByteArray is shared and changed in place, as in Python.  "" and the single
// bytes are shared objects, never allocated twice.
//
// Arguments that may be bytes or bytearray are templates: anything is accepted
// and checked by detail::ByteView, which raises CPython's TypeError for others.
#pragma once

#include "iter.hpp"
#include "list.hpp"
#include "tuple.hpp"

namespace py {

// What bytes and bytearray have in common, also behind a py::Any.
class ByteStore : public Object {
 public:
  std::string data;

  std::string_view view() const noexcept { return data; }

  std::string_view py_module() override { return "builtins"; }
  Str py_str() override { return py_repr(); }
  bool py_bool() override { return !data.empty(); }
  Int py_len() override { return data.size(); }
  bool py_eq(const Any& other) override;
  bool py_lt(const Any& other) override;
  bool py_le(const Any& other) override;
  bool py_gt(const Any& other) override;
  bool py_ge(const Any& other) override;
  bool py_contains(const Any& item) override;
  Int py_int() override;
  double py_float() override;

 protected:
  explicit ByteStore(std::string bytes) : data(std::move(bytes)) {}
};

class BytesObj final : public ByteStore {
 public:
  explicit BytesObj(std::string bytes) : ByteStore(std::move(bytes)) {}
  mutable std::int64_t hash = 0;  // 0: not computed yet

  Str py_type_name() override { return "bytes"; }
  Str py_repr() override;
  Int py_hash() override;
  Any py_getitem(const Any& key) override;
  Iter<Any> py_iter() override;
  bool py_binop(BinOp op, const Any& other, bool reflected, Any& result) override;
  Any py_call_method(std::string_view name, const Args& args) override;
  Ref<Object> py_copy(CopyMemo*) override { return Ref<Object>(this); }
};

class ByteArrayObj final : public ByteStore {
 public:
  explicit ByteArrayObj(std::string bytes) : ByteStore(std::move(bytes)) {}

  Str py_type_name() override { return "bytearray"; }
  Str py_repr() override;
  Int py_hash() override { throw_unhashable("bytearray"); }
  Any py_getitem(const Any& key) override;
  void py_setitem(const Any& key, const Any& value) override;
  void py_delitem(const Any& key) override;
  Iter<Any> py_iter() override;
  bool py_binop(BinOp op, const Any& other, bool reflected, Any& result) override;
  bool py_ibinop(BinOp op, const Any& other, Any& result) override;
  Any py_call_method(std::string_view name, const Args& args) override;
  Ref<Object> py_copy(CopyMemo*) override { return Ref<Object>(new ByteArrayObj(data)); }

  // Called before the size changes: BufferError while a memoryview looks at the bytes.
  void resizing(std::size_t size) const { if (views != 0 && size != data.size()) [[unlikely]] in_use(); }
  std::int64_t views = 0;

 private:
  [[noreturn]] static void in_use();
};

// Iterates over the values 0...255.  Looks at the size every time, because a
// bytearray may grow or shrink on the way.
class ByteIterator {
 public:
  using value_type = Int;
  using difference_type = std::ptrdiff_t;
  explicit ByteIterator(ByteStore* store) : store_(store) {}
  Int operator*() const noexcept { return static_cast<unsigned char>(store_.get()->data[at_]); }
  ByteIterator& operator++() noexcept { return ++at_, *this; }
  friend bool operator!=(const ByteIterator& it, IterEnd) noexcept { return it.at_ < it.store_.get()->data.size(); }

 private:
  Ref<ByteStore> store_;
  std::size_t at_ = 0;
};

template <class T>
concept ByteHandle = requires { typename T::byte_handle_tag; };

// The methods of both types.  Self is Bytes or ByteArray.
template <class Self, class Obj>
class ByteHandleBase {
 public:
  using object_type = Obj;
  using py_value_tag = void;     // see any.hpp
  using byte_handle_tag = void;

  Obj* get() const noexcept { return p_.get(); }
  bool is_none() const noexcept { return !p_.get(); }
  std::string_view view() const { return need("view")->view(); }
  std::int64_t size() const { return static_cast<std::int64_t>(need("len")->data.size()); }

  Int operator[](const Int& i) const;                 // 0...255; IndexError
  Self slice(const OptInt& start, const OptInt& stop = None, const OptInt& step = None) const;
  ByteIterator begin() const { return ByteIterator(need("iter")); }
  IterEnd end() const noexcept { return {}; }

  template <class T>
    requires(!std::same_as<T, Any>)
  friend Self operator+(const Self& a, const T& b) { return a.plus(b); }
  friend Self operator*(const Self& a, const Int& n) { return a.repeat(n); }
  friend Self operator*(const Int& n, const Self& a) { return a.repeat(n); }
  // printf-style formatting; x is a tuple, a dict for %(name)s, or a single value.
  template <class T>
    requires(!std::same_as<T, Any>)
  friend Self operator%(const Self& format, const T& x) { return format.percent(x); }

  // `item in self`: an int, or some bytes.
  template <class T> bool contains(const T& item) const;
  template <class T> Int count(const T& sub, const OptInt& start = None, const OptInt& end = None) const;
  template <class T> Int find(const T& sub, const OptInt& start = None, const OptInt& end = None) const;
  template <class T> Int rfind(const T& sub, const OptInt& start = None, const OptInt& end = None) const;
  template <class T> Int index(const T& sub, const OptInt& start = None, const OptInt& end = None) const;
  template <class T> Int rindex(const T& sub, const OptInt& start = None, const OptInt& end = None) const;
  // prefix: bytes, or a tuple of bytes
  template <class T> bool startswith(const T& prefix, const OptInt& start = None, const OptInt& end = None) const;
  template <class T> bool endswith(const T& suffix, const OptInt& start = None, const OptInt& end = None) const;

  Self lower() const;
  Self upper() const;
  Self title() const;
  Self capitalize() const;
  Self swapcase() const;

  bool isalnum() const;
  bool isalpha() const;
  bool isascii() const;
  bool isdigit() const;
  bool islower() const;
  bool isspace() const;
  bool istitle() const;
  bool isupper() const;

  template <class T = NoneType> Self strip(const T& chars = {}) const;
  template <class T = NoneType> Self lstrip(const T& chars = {}) const;
  template <class T = NoneType> Self rstrip(const T& chars = {}) const;
  template <class T> Self removeprefix(const T& prefix) const;
  template <class T> Self removesuffix(const T& suffix) const;
  template <class A, class B> Self replace(const A& old, const B& with, const Int& count = -1) const;
  Self center(const Int& width) const;
  Self ljust(const Int& width) const;
  Self rjust(const Int& width) const;
  template <class T> Self center(const Int& width, const T& fill) const;
  template <class T> Self ljust(const Int& width, const T& fill) const;
  template <class T> Self rjust(const Int& width, const T& fill) const;
  Self zfill(const Int& width) const;
  Self expandtabs(const Int& tabsize = 8) const;
  template <class T> Self translate(const T& table) const;
  template <class T, class D> Self translate(const T& table, const D& remove) const;

  template <class T = NoneType> List<Self> split(const T& sep = {}, const Int& maxsplit = -1) const;
  template <class T = NoneType> List<Self> rsplit(const T& sep = {}, const Int& maxsplit = -1) const;
  List<Self> splitlines(bool keepends = false) const;
  template <class T> Tuple<Self, Self, Self> partition(const T& sep) const;
  template <class T> Tuple<Self, Self, Self> rpartition(const T& sep) const;
  template <class It> Self join(const It& iterable) const;

  Str decode(const Str& encoding = "utf-8", const Str& errors = "strict") const;
  Str hex() const;
  template <class S> Str hex(const S& sep, const Int& bytes_per_sep = 1) const;
  static Self fromhex(const Str& digits);
  template <class A, class B> static Bytes maketrans(const A& from, const B& to);

  Self repeat(const Int& n) const;
  Any call_method(std::string_view name, const Args& args) const;  // self.name(...) by name

 protected:
  ByteHandleBase() noexcept = default;
  explicit ByteHandleBase(Obj* p) noexcept : p_(p) {}

  // The object behind the handle; the error Python raises for None if there is none.
  Obj* need(const char* method) const {
    if (!p_.get()) [[unlikely]] none_error(method);
    return p_.get();
  }
  [[noreturn]] static void none_error(const char* method);
  template <class T> Self plus(const T& other) const;
  template <class T> Self percent(const T& x) const;
  template <class T> Self pad(const char* method, const Int& width, const T& fill, int side) const;
  template <class T> Self trim(const char* method, const T& chars, int side) const;

  Ref<Obj> p_;
};

class Bytes : public ByteHandleBase<Bytes, BytesObj> {
 public:
  static constexpr const char* py_name = "bytes";

  Bytes() noexcept = default;
  Bytes(NoneType) noexcept {}
  explicit Bytes(BytesObj* p) noexcept : ByteHandleBase(p) {}
  explicit Bytes(std::string bytes) : ByteHandleBase(shared(std::move(bytes))) {}
  explicit Bytes(std::string_view bytes) : Bytes(std::string(bytes)) {}
  template <std::size_t N>
  explicit Bytes(const char (&literal)[N]) : Bytes(std::string(literal, N - 1)) {}  // may hold \0

  template <class T>
  Bytes& operator+=(const T& more);

 private:
  static BytesObj* shared(std::string bytes);
};

class ByteArray : public ByteHandleBase<ByteArray, ByteArrayObj> {
 public:
  static constexpr const char* py_name = "bytearray";

  ByteArray() noexcept = default;
  ByteArray(NoneType) noexcept {}
  explicit ByteArray(ByteArrayObj* p) noexcept : ByteHandleBase(p) {}
  explicit ByteArray(std::string bytes) : ByteHandleBase(new ByteArrayObj(std::move(bytes))) {}
  explicit ByteArray(std::string_view bytes) : ByteArray(std::string(bytes)) {}

  template <class V> void set(const Int& i, const V& value) const;     // self[i] = value
  void del_(const Int& i) const;
  template <class X>
  void set_slice(const OptInt& start, const OptInt& stop, const OptInt& step, const X& items) const;
  void del_slice(const OptInt& start, const OptInt& stop = None, const OptInt& step = None) const;

  template <class V> void append(const V& value) const;
  template <class X> void extend(const X& items) const;
  template <class V> void insert(const Int& i, const V& value) const;
  Int pop() const;
  Int pop(const Int& i) const;
  template <class V> void remove(const V& value) const;
  void reverse() const;
  void clear() const;
  ByteArray copy() const;

  template <class T>
  const ByteArray& operator+=(const T& more) const;
  const ByteArray& operator*=(const Int& n) const;
};

// memoryview: some of the bytes of a bytes or bytearray object, without a copy.
class MemoryView;
class MemoryViewObj final : public Object {
 public:
  MemoryViewObj(Ref<ByteStore> store, std::int64_t start, std::int64_t size, std::int64_t step);
  ~MemoryViewObj() override { let_go(); }

  // The object looked at; ValueError after release().
  ByteStore& store() const {
    if (!store_) [[unlikely]] is_released();
    return *store_;
  }
  const Ref<ByteStore>& owner() const { return store(), store_; }
  std::int64_t size() const { return store(), size_; }
  std::int64_t start() const { return start_; }
  std::int64_t step() const { return step_; }
  char& at(std::int64_t i) const { return store().data[static_cast<std::size_t>(start_ + i * step_)]; }
  std::string_view view() const;                              // BufferError with gaps between the bytes
  std::string copy() const;
  bool writable() const { return dynamic_cast<ByteArrayObj*>(&store()) != nullptr; }
  void check_writable() const;
  void let_go() noexcept;

  Str py_type_name() override { return "memoryview"; }
  std::string_view py_module() override { return "builtins"; }
  Str py_repr() override;
  bool py_bool() override { return size() != 0; }
  Int py_len() override { return size(); }
  Int py_hash() override;
  bool py_eq(const Any& other) override;
  Any py_getitem(const Any& key) override;
  void py_setitem(const Any& key, const Any& value) override;
  void py_delitem(const Any&) override { throw_type_error("cannot delete memory"); }
  Iter<Any> py_iter() override;
  Any py_call_method(std::string_view name, const Args& args) override;
  Any py_getattr(std::string_view name) override;
  Any py_enter() override { return store(), Any(this); }
  bool py_exit(const Any&, const Any&, const Any&) override { return let_go(), false; }

 private:
  [[noreturn]] static void is_released();
  Ref<ByteStore> store_;
  std::int64_t start_, size_, step_;
};
class ViewIterator {
 public:
  using value_type = Int;
  using difference_type = std::ptrdiff_t;
  explicit ViewIterator(const MemoryViewObj* view) : view_(const_cast<MemoryViewObj*>(view)) {}
  Int operator*() const { return static_cast<unsigned char>(view_->at(at_)); }
  ViewIterator& operator++() noexcept { return ++at_, *this; }
  friend bool operator!=(const ViewIterator& it, IterEnd) { return it.at_ < it.view_->size(); }

 private:
  Ref<MemoryViewObj> view_;
  std::int64_t at_ = 0;
};
class MemoryView {
 public:
  using object_type = MemoryViewObj;
  using py_value_tag = void;
  static constexpr const char* py_name = "memoryview";

  MemoryView() noexcept = default;
  MemoryView(NoneType) noexcept {}
  explicit MemoryView(MemoryViewObj* p) noexcept : p_(p) {}

  MemoryViewObj* get() const noexcept { return p_.get(); }
  bool is_none() const noexcept { return !p_.get(); }
  std::int64_t size() const { return need("len").size(); }
  Int operator[](const Int& i) const;
  MemoryView slice(const OptInt& start, const OptInt& stop = None, const OptInt& step = None) const;
  template <class V> void set(const Int& i, const V& value) const;
  template <class X>
  void set_slice(const OptInt& start, const OptInt& stop, const OptInt& step, const X& items) const;
  ViewIterator begin() const { return ViewIterator(&need("iter")); }
  IterEnd end() const noexcept { return {}; }
  template <class T> bool contains(const T& item) const;

  Bytes tobytes() const;
  List<Int> tolist() const;
  Str hex() const { return tobytes().hex(); }
  template <class S> Str hex(const S& sep, const Int& bytes_per_sep = 1) const { return tobytes().hex(sep, bytes_per_sep); }
  void release() const { if (p_) p_->let_go(); }
  MemoryView __enter__() const { return need("__enter__").store(), *this; }
  void __exit__() const { release(); }
  Int nbytes() const { return size(); }
  Int itemsize() const { return need("itemsize").store(), 1; }
  Int ndim() const { return need("ndim").store(), 1; }
  Str format() const { return need("format").store(), "B"; }
  bool readonly() const { return !need("readonly").writable(); }
  bool contiguous() const { return need("contiguous").step() == 1; }
  Any obj() const { return Any(need("obj").owner()); }

 private:
  MemoryViewObj& need(const char* name) const;
  Ref<MemoryViewObj> p_;
};
template <class T> MemoryView memoryview_(const T& x);  // memoryview(x)
namespace detail {
template <class T> Ref<ByteStore> byte_store(const T& x);  // the bytes behind x, or null
}

// b"..." in generated code: py::b<"GET ">() makes the object once and keeps it.
template <std::size_t N>
struct ByteText {
  char text[N];
  constexpr ByteText(const char (&s)[N]) {
    for (std::size_t i = 0; i < N; ++i) text[i] = s[i];
  }
};
template <ByteText Text>
const Bytes& b() {
  static const Bytes value(std::string(Text.text, sizeof Text.text - 1));
  return value;
}

template <ByteHandle A, ByteHandle B> bool eq(const A& a, const B& b);
template <ByteHandle A, ByteHandle B> bool lt(const A& a, const B& b);
template <ByteHandle A, ByteHandle B> bool le(const A& a, const B& b);
template <ByteHandle A, ByteHandle B> bool gt(const A& a, const B& b);
template <ByteHandle A, ByteHandle B> bool ge(const A& a, const B& b);
template <ByteHandle T> Int len(const T& x) { return x.size(); }
template <ByteHandle T> bool truthy(const T& x) { return x.get() && !x.get()->data.empty(); }
std::int64_t hash_raw(const Bytes& x);

// bytes(...) and bytearray(...).  x: a size, bytes, integers or an object with __bytes__().
inline Bytes bytes_() { return Bytes(std::string()); }
inline ByteArray bytearray_() { return ByteArray(std::string()); }
template <class T> Bytes bytes_(const T& x);
template <class T> ByteArray bytearray_(const T& x);
Bytes bytes_(const Str& text, const Str& encoding, const Str& errors = "strict");
ByteArray bytearray_(const Str& text, const Str& encoding, const Str& errors = "strict");
template <class T> Str str_decoded(const T& bytes, const Str& encoding, const Str& errors = "strict");  // str(b, "utf-8")

Bytes int_to_bytes(const Int& x, const Int& length = 1, const Str& byteorder = "big", bool is_signed = false);
template <class T> Int int_from_bytes(const T& bytes, const Str& byteorder = "big", bool is_signed = false);
template <ByteHandle T> Int ord(const T& c);
template <class A>
  requires(!StrLike<A> && !ByteHandle<A>)
Int ord(const A& c);
template <ByteHandle T> Int int_(const T& digits, const Int& base);

// ---- Text <-> bytes, also used by files -----------------------------------------------------
enum class Codec { Utf8, Utf8Sig, Ascii, Latin1, Cp1252, Utf16, Utf16LE, Utf16BE, Utf32, Utf32LE, Utf32BE };
Codec find_codec(const Str& encoding);  // LookupError
std::string encode_text(const Str& text, Codec codec, const Str& errors);    // UnicodeEncodeError
Str decode_bytes(std::string_view bytes, Codec codec, const Str& errors);    // UnicodeDecodeError

}  // namespace py
