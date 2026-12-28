// Python's `sys` module.
#pragma once

#include <cfloat>
#include <limits>
#include <unistd.h>

#include "pyrt.hpp"

namespace py::sys {

// ---- Constants ------------------------------------------------------------------
inline const Int maxsize = std::numeric_limits<std::int64_t>::max();
inline const Int maxunicode = 0x10FFFF;
inline const Str platform = "linux";
inline const Str byteorder = "little";
inline const Str version = "3.13.0 (PyToCPP) [C++20]";

class _VersionInfo : public Object {
 public:
  Int major_ = 3, minor_ = 13, micro = 0;
  Str releaselevel = "final";
  Int serial = 0;

  VTuple<Any> fields() const { return VTuple<Any>{major_, minor_, micro, releaselevel, serial}; }
  Any __getitem__(const Any& key) const { return Any(fields()).getitem(key); }
  Int __len__() const { return 5; }

  Str py_type_name() override { return "version_info"; }
  std::string_view py_module() override { return "sys"; }
  Str py_repr() override {
    return fmt("sys.version_info(major={}, minor={}, micro={}, releaselevel={!r}, serial={})", major_, minor_, micro,
               releaselevel, serial);
  }
  Int py_len() override { return 5; }
  bool py_eq(const Any& other) override { return other.object() == this || eq(Any(fields()), other); }
  bool py_lt(const Any& other) override { return lt(Any(fields()), other); }
  bool py_le(const Any& other) override { return le(Any(fields()), other); }
  bool py_gt(const Any& other) override { return gt(Any(fields()), other); }
  bool py_ge(const Any& other) override { return ge(Any(fields()), other); }
  Any py_getitem(const Any& key) override { return __getitem__(key); }
  Iter<Any> py_iter() override { return Iter<Any>(fields()); }
  Any py_getattr(std::string_view name) override {
    if (name == "major") return major_;
    if (name == "minor") return minor_;
    if (name == "micro") return micro;
    return Object::py_getattr(name);
  }
};
inline const Ref<_VersionInfo> version_info = make<_VersionInfo>();

class _FloatInfo : public Object {
 public:
  double max = DBL_MAX, min = DBL_MIN, epsilon = DBL_EPSILON;
  Int dig = DBL_DIG, mant_dig = DBL_MANT_DIG, max_exp = DBL_MAX_EXP, min_exp = DBL_MIN_EXP;
  Int max_10_exp = DBL_MAX_10_EXP, min_10_exp = DBL_MIN_10_EXP, radix = 2, rounds = 1;
  Str py_type_name() override { return "float_info"; }
};
inline const Ref<_FloatInfo> float_info = make<_FloatInfo>();

// ---- argv ---------------------------------------------------------------------------
inline List<Str> argv;
inline List<Str> argv_owner;  // a second reference: boxing then shares the list instead of moving it
inline Str executable = "";
inline List<Str> path;  // only the folder of the program: a translated program looks for no modules
inline List<Str> path_owner;
// run_main calls this before the program starts.
inline const bool argv_is_set_at_startup = (startup_hook = [] {
  argv = List<Str>::make();
  argv_owner = argv;
  path = List<Str>::make();
  path_owner = path;
  {
    char* const whole = ::realpath("/proc/self/exe", nullptr);
    std::string folder = whole ? whole : "";
    std::free(whole);
    path.append(Str(folder.substr(0, folder.rfind('/'))));
  }
  for (int i = 0; i < main_argc; ++i) argv.append(Str(static_cast<const char*>(main_argv[i])));
}, true);

// ---- Standard streams ------------------------------------------------------------------
// sys.stdin.buffer
class _StdInBuffer : public Object {
 public:
  Bytes read(const OptInt& size = None) const {
    const std::int64_t limit = size.is_none() ? -1 : (*size).to_i64();
    if (limit < -1) throw_value_error("read length must be non-negative or -1");
    return Bytes(take(limit < 0 ? std::string::npos : static_cast<std::size_t>(limit)));
  }
  Bytes read1(const Int& size = -1) const {
    if (size == 0 || (stdin_buffer.at == stdin_buffer.end && !stdin_buffer.fill())) return Bytes(std::string());
    const std::size_t ready = std::min<std::size_t>(stdin_buffer.end - stdin_buffer.at, 8192);
    return Bytes(take(size < 0 ? ready : std::min(ready, static_cast<std::size_t>(clamp_i64(size)))));
  }
  Bytes readline(const OptInt& size = None) const {
    const std::int64_t limit = size.is_none() ? -1 : (*size).to_i64();
    std::string line;
    if (limit < 0) read_line(line);
    else line = take(static_cast<std::size_t>(limit), true);
    return Bytes(std::move(line));
  }
  List<Bytes> readlines() const { return List<Bytes>::make(lines()); }
  template <class B>
  Int readinto(const B& buffer) const {
    const detail::ByteTarget target(buffer, "readinto() argument must be read-write bytes-like object, not {}");
    const std::string data = take(target.size());
    std::memcpy(target.data(), data.data(), data.size());
    return data.size();
  }
  bool isatty() const { return ::isatty(0) != 0; }
  Int fileno() const { return 0; }
  Iter<Bytes> __iter__() const { return lines(); }

  Str py_type_name() override { return "BufferedReader"; }
  std::string_view py_module() override { return "_io"; }
  Str py_repr() override { return "<_io.BufferedReader name='<stdin>'>"; }
  Iter<Any> py_iter() override { return Iter<Any>(lines()); }
  Any py_call_method(std::string_view name, const Args& args) override {
    if (name == "read" || name == "readline") {
      const OptInt size(BoundArgs(name, args, {"size"}, 0)[0]);
      return name == "read" ? read(size) : readline(size);
    }
    if (name == "read1") return read1(BoundArgs(name, args, {"size"}, 0).get<Int>(0, -1));
    if (name == "readinto") return readinto(BoundArgs(name, args, {"buffer"}, 1)[0]);
    if (name == "readlines") return cast<List<Any>>(readlines());
    if (name == "isatty") return isatty();
    if (name == "fileno") return fileno();
    return Object::py_call_method(name, args);
  }

 private:
  // Up to n bytes, or up to the end of the line.
  static std::string take(std::size_t n, bool one_line = false) {
    std::string all;
    while (all.size() < n && (stdin_buffer.at != stdin_buffer.end || stdin_buffer.fill())) {
      std::string_view ready(stdin_buffer.data + stdin_buffer.at, stdin_buffer.end - stdin_buffer.at);
      ready = ready.substr(0, n - all.size());
      const std::size_t stop = one_line ? ready.find('\n') : ready.npos;
      if (stop != ready.npos) ready = ready.substr(0, stop + 1);
      all += ready;
      stdin_buffer.at += ready.size();
      if (stop != ready.npos) break;
    }
    return all;
  }
  static Iter<Bytes> lines() {
    for (std::string line; read_line(line);) co_yield Bytes(line);
  }
};

// sys.stdout.buffer and sys.stderr.buffer.  Bytes and text go through the same
// buffer here, so they come out in the order in which they were written.
class _StdOutBuffer : public Object {
 public:
  explicit _StdOutBuffer(int fd) : fd_(fd) {}

  template <class B>
  Int write(const B& data) const {
    const detail::ByteView bytes(data);
    if (fd_ == 1) out.write(*bytes);
    else write_err(*bytes);
    return (*bytes).size();
  }
  template <class Lines>
  void writelines(const Lines& lines) const {
    for (const auto& line : lines) write(line);
  }
  void flush() const { out.flush(); }
  bool isatty() const { return ::isatty(fd_) != 0; }
  Int fileno() const { return fd_; }

  Str py_type_name() override { return "BufferedWriter"; }
  std::string_view py_module() override { return "_io"; }
  Str py_repr() override { return fd_ == 1 ? "<_io.BufferedWriter name='<stdout>'>" : "<_io.BufferedWriter name='<stderr>'>"; }
  Any py_call_method(std::string_view name, const Args& args) override {
    if (name == "write") return write(BoundArgs(name, args, {"buffer"}, 1)[0]);
    if (name == "writelines") return writelines(BoundArgs(name, args, {"lines"}, 1)[0]), Any();
    if (name == "flush") return flush(), Any();
    if (name == "isatty") return isatty();
    if (name == "fileno") return fileno();
    return Object::py_call_method(name, args);
  }

 private:
  int fd_;
};

class _StdIn : public Object {
 public:
  Ref<_StdInBuffer> buffer() const {
    static const auto bytes = make<_StdInBuffer>();
    return bytes;
  }
  Str readline(const OptInt& size = None) const {
    if (!size.is_none() && *size >= 0) return take(clamp_i64(*size), true);
    std::string line;
    read_line(line);
    return line;
  }
  Str read(const OptInt& size = None) const {
    if (!size.is_none() && *size >= 0) return take(clamp_i64(*size), false);
    std::string text, line;
    while (read_line(line)) text += line;
    return text;
  }
  List<Str> readlines() const {
    List<Str> lines = List<Str>::make();
    for (std::string line; read_line(line);) lines.append(Str(line));
    return lines;
  }
  bool isatty() const { return check(), ::isatty(0) != 0; }
  Int fileno() const { return check(), 0; }
  Iter<Str> __iter__() const { return lines(); }
  bool closed() const { return stdin_buffer.closed; }
  void close() const {
    stdin_buffer.at = stdin_buffer.end = 0;
    stdin_buffer.closed = true;
  }
  Ref<_StdIn> __enter__() const { return check(), self(const_cast<_StdIn*>(this)); }
  void __exit__(const Any& = None, const Any& = None, const Any& = None) const { close(); }
  Any py_enter() override { return __enter__(); }
  bool py_exit(const Any&, const Any&, const Any&) override { return close(), false; }

  Str py_type_name() override { return "TextIOWrapper"; }
  std::string_view py_module() override { return "_io"; }
  Iter<Any> py_iter() override { return Iter<Any>(lines()); }
  Any py_call_method(std::string_view name, const Args& args) override {
    if (name == "readline") return readline(OptInt(BoundArgs(name, args, {"size"}, 0)[0]));
    if (name == "read") return read(OptInt(BoundArgs(name, args, {"size"}, 0)[0]));
    if (name == "readlines") return cast<List<Any>>(List<Any>::make(lines()));
    if (name == "isatty") return isatty();
    if (name == "fileno") return fileno();
    if (name == "close") return close(), Any();
    return Object::py_call_method(name, args);
  }
  Any py_getattr(std::string_view name) override {
    if (name == "buffer") return buffer();
    if (name == "closed") return closed();
    if (name == "name") return "<stdin>";
    return Object::py_getattr(name);
  }

 private:
  static void check() {
    if (stdin_buffer.closed) throw_value_error("I/O operation on closed file");
  }
  // Up to n characters, or up to the end of the line.
  static Str take(std::int64_t n, bool one_line) {
    std::string text;
    auto& in = stdin_buffer;
    for (; n > 0 && (in.at != in.end || in.fill()); --n) {
      const auto c = static_cast<unsigned char>(in.data[in.at]);
      for (int size = c < 0xC0 ? 1 : c < 0xE0 ? 2 : c < 0xF0 ? 3 : 4; size > 0 && (in.at != in.end || in.fill()); --size)
        text += in.data[in.at++];
      if (one_line && c == '\n') break;
    }
    return text;
  }
  static Iter<Str> lines() {
    for (std::string line; read_line(line);) co_yield Str(line);
  }
};

class _StdOut : public Object {
 public:
  explicit _StdOut(int fd) : fd_(fd), buffer_(make<_StdOutBuffer>(fd)) {}
  _StdOut(int fd, const Any& target) : target(target), fd_(fd), buffer_(make<_StdOutBuffer>(fd)) {}
  const Any target;  // what the program put in place of the stream; None for the real one
  Ref<_StdOutBuffer> buffer() const { return buffer_; }

  Int write(const Str& text) const {
    if (!target.is_none()) return cast<Int>(target.call_method("write", text));
    if (text.is_none()) throw_type_error("write() argument must be str, not None");
    if (closed()) throw_value_error("I/O operation on closed file.");
    if (fd_ == 1) out.write(text.view());
    else write_err(text.view());
    return len(text);
  }
  template <class Lines>
  void writelines(const Lines& lines) const {
    for (const auto& line : lines) write(cast<Str>(line));
  }
  void flush() const { target.is_none() ? out.flush() : void(target.call_method("flush")); }
  bool isatty() const { return target.is_none() ? ::isatty(fd_) != 0 : truthy(target.call_method("isatty")); }
  Int fileno() const { return target.is_none() ? Int(fd_) : cast<Int>(target.call_method("fileno")); }
  bool closed() const { return !target.is_none() ? truthy(target.getattr("closed")) : fd_ == 1 ? out.closed() : closed_; }
  void close() const { !target.is_none() ? void(target.call_method("close")) : fd_ == 1 ? out.close() : void(closed_ = true); }
  Ref<_StdOut> __enter__() const {
    if (closed()) throw_value_error("I/O operation on closed file.");
    return self(const_cast<_StdOut*>(this));
  }
  void __exit__(const Any& = None, const Any& = None, const Any& = None) const { close(); }
  Any py_enter() override { return __enter__(); }
  bool py_exit(const Any&, const Any&, const Any&) override { return close(), false; }

  Str py_type_name() override { return "TextIOWrapper"; }
  std::string_view py_module() override { return "_io"; }
  Any py_call_method(std::string_view name, const Args& args) override {
    if (name == "write") return write(BoundArgs("write", args, {"text"}, 1).get<Str>(0));
    if (name == "writelines") return writelines(BoundArgs(name, args, {"lines"}, 1)[0]), Any();
    if (name == "flush") return flush(), Any();
    if (name == "isatty") return isatty();
    if (name == "fileno") return fileno();
    if (name == "close") return close(), Any();
    return Object::py_call_method(name, args);
  }
  Any py_getattr(std::string_view name) override {
    if (name == "buffer") return buffer();
    if (name == "closed") return closed();
    if (name == "name") return fd_ == 1 ? "<stdout>" : "<stderr>";
    return Object::py_getattr(name);
  }

 private:
  int fd_;
  mutable bool closed_ = false;
  Ref<_StdOutBuffer> buffer_;
};

inline const Ref<_StdIn> stdin_ = make<_StdIn>();
inline const Ref<_StdOut> __stdout__ = make<_StdOut>(1);
inline const Ref<_StdOut> __stderr__ = make<_StdOut>(2);
inline Ref<_StdOut> stdout_ = __stdout__;
inline Ref<_StdOut> stderr_ = __stderr__;

// sys.stdout = x.  A stream read from sys.stdout earlier can come back.
inline void set_stream(int fd, Ref<_StdOut>& stream, Any& target, const Any& x) {
  if (x.is_none()) throw_type_error("sys.stdout and sys.stderr cannot be None here");
  const auto* known = dynamic_cast<const _StdOut*>(x.object());
  stream = known ? Ref<_StdOut>(const_cast<_StdOut*>(known)) : make<_StdOut>(fd, x);
  target = stream == (fd == 1 ? __stdout__ : __stderr__) ? Any() : known && known->target.is_none() ? x : stream->target;
}
inline void set_stdout(const Any& x) { set_stream(1, stdout_, print_target, x); }
inline void set_stderr(const Any& x) { set_stream(2, stderr_, error_target, x); }

// ---- Functions -----------------------------------------------------------------------------
[[noreturn]] inline void exit(const Any& status = None) {
  if (status.is_none()) throw_new<SystemExit>();
  throw_new<SystemExit>(status);
}

// Recursion is limited only by the stack (1 GiB); the number is just remembered.
inline Int recursion_limit = 1000;
inline Int getrecursionlimit() { return recursion_limit; }
inline void setrecursionlimit(const Int& limit) {
  if (limit < 1) throw_error<ValueError>("recursion limit must be greater or equal than 1");
  recursion_limit = limit;
}

inline Str intern(const Str& s) { return s; }
inline Str getdefaultencoding() { return "utf-8"; }
inline Str getfilesystemencoding() { return "utf-8"; }
inline void set_int_max_str_digits(const Int&) {}

#ifdef PYRT_THREADS
inline double getswitchinterval() { return gil.switch_interval(); }
inline void setswitchinterval(double seconds) {
  if (seconds <= 0) throw_error<ValueError>("switch interval must be strictly positive");
  gil.set_switch_interval(seconds);
}
#else
inline double getswitchinterval() { return 0.005; }
inline void setswitchinterval(double) {}
#endif

}  // namespace py::sys
