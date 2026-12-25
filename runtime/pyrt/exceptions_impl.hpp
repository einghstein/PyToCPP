// The exception classes and the functions that raise them.
#pragma once

#include <cerrno>
#include <tuple>

#include "exceptions.hpp"
#include "bytes.hpp"
#include "func.hpp"

namespace py {

class BaseException : public PYRT_BASE Object {
 public:
  VTuple<Any> args;
  Ref<BaseException> __cause__;       // raise ... from X
  Ref<BaseException> __context__;     // what was being handled when this was raised
  bool __suppress_context__ = false;  // set by `from`
  bool py_raised = false;             // it has a traceback
  List<Any> __notes__;                // made by add_note()
  bool py_var(std::size_t, Str&, Any&) override { return false; }

  template <class... A>
  void __init__(const A&... a) { set_args(a...); }
  // Called by py::make before __init__, as BaseException.__new__ does.
  template <class... A>
  void py_new_args(const A&... a) { set_args(a...); }

  Str py_type_name() override { return "BaseException"; }
  std::string_view py_module() override { return "builtins"; }
  Str py_str() override;
  Str py_repr() override;
  Any py_getattr(std::string_view name) override;
  bool py_hasattr(std::string_view name) override;
  Any py_call_method(std::string_view name, const Args& call) override;

  void add_note(const Str& note) {
    if (is_none(__notes__)) __notes__ = List<Any>::make();
    __notes__.append(note);
  }
  Ref<BaseException> with_traceback(const Any&) { return self(this); }

 private:
  template <class... A>
  void set_args(const A&... a) {
    std::vector<Any> values;
    values.reserve(sizeof...(A));
    (values.push_back(Any(a)), ...);
    args = VTuple<Any>::from(std::move(values));
  }
};

class Exception : public PYRT_BASE BaseException {
 public:
  Str py_type_name() override { return "Exception"; }
};

#define X(name, base)                              \
  class name : public PYRT_BASE base {                       \
   public:                                         \
    Str py_type_name() override { return #name; }  \
  };
PYRT_SIMPLE_EXCEPTIONS(X)

// Assigning to a frozen dataclass.
class FrozenInstanceError : public PYRT_BASE AttributeError {
 public:
  Str py_type_name() override { return "FrozenInstanceError"; }
  std::string_view py_module() override { return "dataclasses"; }
};

// bytes that are no text, and text that an encoding cannot express.
template <class Text>
class CodecError : public PYRT_BASE UnicodeError {
 public:
  Str encoding;
  Text object;
  Int start, end;
  Str reason;
  template <class... A>
  void __init__(const A&... a) {
    BaseException::__init__(a...);
    if constexpr (sizeof...(A) == 5) set_fields();
    else throw_type_error("function takes exactly 5 arguments (" + std::to_string(sizeof...(A)) + " given)");
  }
  Any py_getattr(std::string_view name) override;

 private:
  void set_fields();
};
class UnicodeDecodeError : public PYRT_BASE CodecError<Bytes> {
 public:
  Str py_type_name() override { return "UnicodeDecodeError"; }
  Str py_str() override;
};
class UnicodeEncodeError : public PYRT_BASE CodecError<Str> {
 public:
  Str py_type_name() override { return "UnicodeEncodeError"; }
  Str py_str() override;
};

class KeyError : public PYRT_BASE LookupError {
 public:
  Str py_type_name() override { return "KeyError"; }
  Str py_str() override;  // repr of the key
};

class StopIteration : public PYRT_BASE Exception {
 public:
  Any value;
  template <class... A>
  void __init__(const A&... a) {
    BaseException::__init__(a...);
    if constexpr (sizeof...(A) > 0) value = args[0];
  }
  Str py_type_name() override { return "StopIteration"; }
  Any py_getattr(std::string_view name) override;
};

class SystemExit : public PYRT_BASE BaseException {
 public:
  Any code;
  template <class... A>
  void __init__(const A&... a) {
    BaseException::__init__(a...);
    if constexpr (sizeof...(A) == 1) code = args[0];
    if constexpr (sizeof...(A) > 1) code = Any(args);
  }
  Str py_type_name() override { return "SystemExit"; }
  Any py_getattr(std::string_view name) override;
};

class OSError : public PYRT_BASE Exception {
 public:
  Any errno_, strerror, filename, filename2;
  template <class... A>
  void __init__(const A&... a) {
    BaseException::__init__(a...);
    if constexpr (sizeof...(A) >= 2) {
      errno_ = args[0];
      strerror = args[1];
      if constexpr (sizeof...(A) >= 3) filename = args[2];
      if constexpr (sizeof...(A) >= 5) filename2 = args[4];  // the fourth is for Windows
      args = VTuple<Any>::from(std::vector<Any>{errno_, strerror});
    }
  }
  Str py_type_name() override { return "OSError"; }
  Str py_str() override;
  Any py_getattr(std::string_view name) override;
};
PYRT_OS_EXCEPTIONS(X)
#undef X

// ---- Bodies ----------------------------------------------------------------
inline Str BaseException::py_str() {
  const Int n = len(args);
  if (n == 0) return "";
  return n == 1 ? str(args[0]) : repr(args);
}
inline Str BaseException::py_repr() {
  std::string out = py_type_name().to_std();
  if (len(args) == 1) {
    out += '(';
    append_repr(out, args[0]);
    out += ')';
  } else {
    append_repr(out, args);
  }
  return out;
}
inline Any BaseException::py_getattr(std::string_view name) {
  if (name == "args") return args;
  if (name == "__cause__") return __cause__;
  if (name == "__context__") return __context__;
  if (name == "__suppress_context__") return __suppress_context__;
  if (name == "__traceback__") return None;
  if (name == "__notes__" && !is_none(__notes__)) return __notes__;
  return Object::py_getattr(name);
}
inline bool BaseException::py_hasattr(std::string_view name) {
  if (name == "__notes__") return !is_none(__notes__);
  return name == "args" || name == "__cause__" || name == "__context__" || name == "__traceback__" ||
         Object::py_hasattr(name);
}
inline Any BaseException::py_call_method(std::string_view name, const Args& call) {
  if (name == "add_note") {
    add_note(BoundArgs(name, call, {"note"}, 1).get<Str>(0));
    return None;
  }
  if (name == "with_traceback") return self(this);
  return Object::py_call_method(name, call);
}
inline Str KeyError::py_str() { return len(args) == 1 ? repr(args[0]) : BaseException::py_str(); }
inline Any StopIteration::py_getattr(std::string_view name) {
  return name == "value" ? value : BaseException::py_getattr(name);
}
inline Any SystemExit::py_getattr(std::string_view name) {
  return name == "code" ? code : BaseException::py_getattr(name);
}
inline Str OSError::py_str() {
  if (errno_.is_none() && strerror.is_none()) return BaseException::py_str();
  std::string out = "[Errno ";
  append_str(out, errno_);
  out += "] ";
  append_str(out, strerror);
  if (!filename.is_none()) {
    out += ": ";
    append_repr(out, filename);
    if (!filename2.is_none()) append_repr(out += " -> ", filename2);
  }
  return out;
}
template <class Text>
void CodecError<Text>::set_fields() {
  encoding = cast<Str>(args[0]);
  if constexpr (std::same_as<Text, Bytes>) {
    object = bytes_(args[1]);
    if (!object.is_none() && args[1].template is<ByteArray>())
      args = VTuple<Any>::from(std::vector<Any>{args[0], object, args[2], args[3], args[4]});
  } else {
    object = cast<Str>(args[1]);
  }
  start = cast<Int>(args[2]);
  end = cast<Int>(args[3]);
  reason = cast<Str>(args[4]);
}
template <class Text>
Any CodecError<Text>::py_getattr(std::string_view name) {
  if (name == "encoding") return encoding;
  if (name == "object") return object;
  if (name == "start") return start;
  if (name == "end") return end;
  if (name == "reason") return reason;
  return BaseException::py_getattr(name);
}
inline Str UnicodeDecodeError::py_str() {
  if (encoding.is_none()) return "";
  if (start >= 0 && start < object.size() && end == start + 1)
    return fmt("'{}' codec can't decode byte 0x{:02x} in position {}: {}", encoding, object[start], start, reason);
  return fmt("'{}' codec can't decode bytes in position {}-{}: {}", encoding, start, end - 1, reason);
}
inline Str UnicodeEncodeError::py_str() {
  if (encoding.is_none()) return "";
  if (start >= 0 && start < object.size() && end == start + 1) {
    const auto c = static_cast<std::uint32_t>(object.code_point(start.to_i64()));
    char shown[12];
    std::snprintf(shown, sizeof shown, c < 0x100 ? "\\x%02x" : c < 0x10000 ? "\\u%04x" : "\\U%08x", c);
    return fmt("'{}' codec can't encode character '{}' in position {}: {}", encoding, static_cast<const char*>(shown), start, reason);
  }
  return fmt("'{}' codec can't encode characters in position {}-{}: {}", encoding, start, end - 1, reason);
}
inline Any OSError::py_getattr(std::string_view name) {
  if (name == "errno") return errno_;
  if (name == "strerror") return strerror;
  if (name == "filename") return filename;
  if (name == "filename2") return filename2;
  return BaseException::py_getattr(name);
}

// OSError(errno, text...) makes an object of the class that belongs to the number.
template <class... A>
Ref<OSError> make_os_error(const A&... a) {
  if constexpr (sizeof...(A) >= 2) {
    const Any number(std::get<0>(std::tie(a...)));
    if (number.is_int()) {
      const auto code = number.as_int();
      const auto is = [&](auto... n) { return ((code == n) || ...); };
      if (is(ENOENT)) return make<FileNotFoundError>(a...);
      if (is(EEXIST)) return make<FileExistsError>(a...);
      if (is(EACCES, EPERM)) return make<PermissionError>(a...);
      if (is(EISDIR)) return make<IsADirectoryError>(a...);
      if (is(ENOTDIR)) return make<NotADirectoryError>(a...);
      if (is(EAGAIN, EALREADY, EWOULDBLOCK, EINPROGRESS)) return make<BlockingIOError>(a...);
      if (is(EPIPE, ESHUTDOWN)) return make<BrokenPipeError>(a...);
      if (is(ECHILD)) return make<ChildProcessError>(a...);
      if (is(ECONNABORTED)) return make<ConnectionAbortedError>(a...);
      if (is(ECONNREFUSED)) return make<ConnectionRefusedError>(a...);
      if (is(ECONNRESET)) return make<ConnectionResetError>(a...);
      if (is(EINTR)) return make<InterruptedError>(a...);
      if (is(ESRCH)) return make<ProcessLookupError>(a...);
      if (is(ETIMEDOUT)) return make<TimeoutError>(a...);
    }
  }
  return make<OSError>(a...);
}

// An exception class used as a value: called with any number of arguments.
template <class E>
Ref<E> make_star(const VTuple<Any>& xs) {
  const auto with = [&](const auto&... a) -> Ref<E> {
    if constexpr (std::same_as<E, OSError>) return make_os_error(a...);
    else return make<E>(a...);
  };
  switch (len(xs).to_i64()) {
    case 0: return with();
    case 1: return with(xs[0]);
    case 2: return with(xs[0], xs[1]);
    case 3: return with(xs[0], xs[1], xs[2]);
    case 4: return with(xs[0], xs[1], xs[2], xs[3]);
    case 5: return with(xs[0], xs[1], xs[2], xs[3], xs[4]);
  }
  const auto e = with();
  e->args = xs;
  return e;
}

inline Ref<BaseException> Raised::exc() const { return as<BaseException>(); }

namespace detail {

// The Python exception being handled right now, for __context__.
PYRT_COLD inline Ref<BaseException> handled_exception() {
  if (const auto current = std::current_exception()) {
    try {
      std::rethrow_exception(current);
    } catch (const Raised& r) {
      return r.exc();
    } catch (...) {
    }
  }
  return None;
}

PYRT_COLD inline void link_context(const Ref<BaseException>& e) {
  e->py_raised = true;
  auto context = handled_exception();
  // Never link an exception to itself, however indirectly.
  for (auto* x = context.get(); x; x = x->__context__.get())
    if (x == e.get()) context = None;
  if (context && !e->__context__) e->__context__ = context;
}
// Inlined: every C++ frame that has to be unwound costs time.
[[noreturn]] PYRT_INLINE void do_raise(const Ref<BaseException>& e) {
  link_context(e);
  throw Raised(e);
}

inline Ref<BaseException> as_exception(const Any& e) {
  auto* x = dynamic_cast<BaseException*>(e.object());
  if (!x && e.object() && e.object()->py_class()) {  // `raise kind`, where kind holds a class
    const Any made = e.call_args(Args{});
    if (dynamic_cast<BaseException*>(made.object())) return as_exception(made);
  }
  if (!x) throw_type_error("exceptions must derive from BaseException");
  return Ref<BaseException>(x);
}

}  // namespace detail

template <class E>
[[noreturn]] void raise(const Ref<E>& e) {
  if (!e) throw_type_error("exceptions must derive from BaseException");
  detail::do_raise(e);
}
template <class E, class C>
[[noreturn]] void raise(const Ref<E>& e, const C& cause) {
  if (!e) throw_type_error("exceptions must derive from BaseException");
  Ref<BaseException> x = e;
  const Any c(cause);
  x->__cause__ = c.is_none() ? Ref<BaseException>() : detail::as_exception(c);
  x->__suppress_context__ = true;
  detail::do_raise(x);
}
[[noreturn]] inline void raise(const Any& e) { detail::do_raise(detail::as_exception(e)); }
[[noreturn]] inline void raise(const Any& e, const Any& cause) { raise(detail::as_exception(e), cause); }

template <class E, class... A>
[[noreturn]] PYRT_COLD void throw_new(A&&... args) {
  detail::do_raise(make<E>(std::forward<A>(args)...));
}
template <class E>
[[noreturn]] PYRT_COLD void throw_error(std::string_view message) {
  detail::do_raise(make<E>(Str(message)));
}

[[noreturn]] PYRT_COLD inline void throw_int_overflow() {
  throw_error<OverflowError>("integer result too large for 64 bits (translate with --bigint)");
}
[[noreturn]] PYRT_COLD inline void throw_zero_division(const char* m) { throw_error<ZeroDivisionError>(m); }
[[noreturn]] PYRT_COLD inline void throw_value_error(std::string_view m) { throw_error<ValueError>(m); }
[[noreturn]] PYRT_COLD inline void throw_type_error(std::string_view m) { throw_error<TypeError>(m); }
[[noreturn]] PYRT_COLD inline void throw_overflow_error(std::string_view m) { throw_error<OverflowError>(m); }
[[noreturn]] PYRT_COLD inline void throw_index_error(const char* m) { throw_error<IndexError>(m); }
[[noreturn]] PYRT_COLD inline void throw_key_error(const Any& key) { throw_new<KeyError>(key); }
[[noreturn]] PYRT_COLD inline void throw_stop_iteration() { throw Raised(make<StopIteration>()); }
[[noreturn]] PYRT_COLD inline void throw_stop_iteration(const Any& v) { throw Raised(make<StopIteration>(v)); }
[[noreturn]] PYRT_COLD inline void throw_attribute_error(std::string_view type, std::string_view attribute) {
  throw_error<AttributeError>("'" + std::string(type) + "' object has no attribute '" + std::string(attribute) + "'");
}
[[noreturn]] PYRT_COLD inline void throw_none_attribute() {
  throw_error<AttributeError>("'NoneType' object has no such attribute");
}

}  // namespace py
