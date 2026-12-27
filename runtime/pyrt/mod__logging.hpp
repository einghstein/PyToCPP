// The runtime half of logging; the rest is Python (pytocpp/library/logging.py).
#pragma once

#include "mod_types.hpp"
#ifdef PYRT_THREADS
#include "mod_threading.hpp"
#endif

namespace py::_logging {
// One event.  Its attributes are a dictionary, because `extra` and filters add their own.
class LogRecord final : public py::detail::NamespaceBase {
 public:
  using NamespaceBase::NamespaceBase;
  Str getMessage() {
    const Str message = str(py_getattr("msg"));
    const Any args = py_getattr("args");
    return truthy(args) ? message % args : message;
  }
  Str py_type_name() override { return "LogRecord"; }
  std::string_view py_module() override { return "logging"; }
  Str py_repr() override {
    return fmt("<LogRecord: {}, {}, {}, {}, \"{}\">", py_getattr("name"), py_getattr("levelno"), shown("pathname"), shown("lineno"),
               py_getattr("msg"));
  }
  Int py_hash() override { return Object::py_hash(); }
  bool py_hasattr(std::string_view name) override { return name == "getMessage" || NamespaceBase::py_hasattr(name); }
  [[gnu::cold]] Any py_call_method(std::string_view name, const Args& args) override {
    if (name == "getMessage") return BoundArgs(name, args, {}, 0), getMessage();
    return Object::py_call_method(name, args);
  }
  Ref<Object> py_copy(CopyMemo* memo) override { return copy_object(this, memo); }
  void py_copy_fields(const LogRecord& from, CopyMemo* memo) { copy_attributes(from, memo); }

 private:
  Any shown(std::string_view name) { return NamespaceBase::py_hasattr(name) ? py_getattr(name) : Any("?"); }
};

// The exception that an `except` block is handling now, or None.
inline Any current_exception() {
  const auto e = py::detail::handled_exception();
  if (e) e->py_raised = true;
  return Any(e);
}
// What an uncaught exception prints: without the lines of the program, which C++ does not know.
inline Str exception_text(const Any& exception) {
  const auto e = cast<Ref<BaseException>>(exception);
  std::string text;
  if (e) py::detail::append_traceback(text, *e);
  else text = "NoneType: None\n";
  text.pop_back();
  return text;
}
// "ValueError: message\n", for traceback.format_exception_only().
inline Str exception_line(const Any& exception) {
  std::string text;
  py::detail::append_exception(text, *cast<Ref<BaseException>>(exception));
  return text;
}
inline Str thread_name() {
#ifdef PYRT_THREADS
  return threading::current_thread()->name;
#else
  return "MainThread";
#endif
}
}  // namespace py::_logging
