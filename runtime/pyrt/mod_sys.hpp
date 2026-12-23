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
// run_main calls this before the program starts.
inline const bool argv_is_set_at_startup = (startup_hook = [] {
  argv = List<Str>::make();
  argv_owner = argv;
  for (int i = 0; i < main_argc; ++i) argv.append(Str(static_cast<const char*>(main_argv[i])));
}, true);

// ---- Standard streams ------------------------------------------------------------------
class _StdIn : public Object {
 public:
  Str readline() const {
    std::string line;
    read_line(line);
    return line;
  }
  Str read() const {
    std::string text, line;
    while (read_line(line)) text += line;
    return text;
  }
  List<Str> readlines() const {
    List<Str> lines = List<Str>::make();
    for (std::string line; read_line(line);) lines.append(Str(line));
    return lines;
  }
  bool isatty() const { return ::isatty(0) != 0; }
  Int fileno() const { return 0; }
  Iter<Str> __iter__() const { return lines(); }

  Str py_type_name() override { return "TextIOWrapper"; }
  std::string_view py_module() override { return "_io"; }
  Iter<Any> py_iter() override { return Iter<Any>(lines()); }
  Any py_call_method(std::string_view name, const Args& args) override {
    if (name == "readline") return readline();
    if (name == "read") return read();
    if (name == "readlines") return cast<List<Any>>(List<Any>::make(lines()));
    if (name == "isatty") return isatty();
    return Object::py_call_method(name, args);
  }

 private:
  static Iter<Str> lines() {
    for (std::string line; read_line(line);) co_yield Str(line);
  }
};

class _StdOut : public Object {
 public:
  explicit _StdOut(int fd) : fd_(fd) {}

  Int write(const Str& text) const {
    if (text.is_none()) throw_type_error("write() argument must be str, not None");
    if (fd_ == 1) out.write(text.view());
    else write_err(text.view());
    return len(text);
  }
  template <class Lines>
  void writelines(const Lines& lines) const {
    for (const auto& line : lines) write(line);
  }
  void flush() const { out.flush(); }
  bool isatty() const { return ::isatty(fd_) != 0; }
  Int fileno() const { return fd_; }

  Str py_type_name() override { return "TextIOWrapper"; }
  std::string_view py_module() override { return "_io"; }
  Any py_call_method(std::string_view name, const Args& args) override {
    if (name == "write") return write(BoundArgs("write", args, {"text"}, 1).get<Str>(0));
    if (name == "flush") return flush(), Any();
    if (name == "isatty") return isatty();
    return Object::py_call_method(name, args);
  }

 private:
  int fd_;
};

inline const Ref<_StdIn> stdin_ = make<_StdIn>();
inline const Ref<_StdOut> stdout_ = make<_StdOut>(1);
inline const Ref<_StdOut> stderr_ = make<_StdOut>(2);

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
