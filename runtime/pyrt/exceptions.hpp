// Raising and catching.  The exception classes themselves are defined in
// exceptions_impl.hpp, because they hold a VTuple<Any>.
//
// C++ code only ever throws py::Raised, which carries the Python exception:
//     try { ... }
//     catch (py::Raised& e1) {
//         if (auto e = e1.as<py::ValueError>()) { ... } else throw;
//     }
#pragma once

#include "any.hpp"

namespace py {

class BaseException;
class Exception;
class KeyError;
class StopIteration;
class SystemExit;
class OSError;
// name, base class.  Classes with state of their own are spelled out instead.
#define PYRT_SIMPLE_EXCEPTIONS(X)              \
  X(KeyboardInterrupt, BaseException)          \
  X(GeneratorExit, BaseException)              \
  X(ArithmeticError, Exception)                \
  X(OverflowError, ArithmeticError)            \
  X(ZeroDivisionError, ArithmeticError)        \
  X(FloatingPointError, ArithmeticError)       \
  X(AssertionError, Exception)                 \
  X(AttributeError, Exception)                 \
  X(BufferError, Exception)                    \
  X(EOFError, Exception)                       \
  X(ImportError, Exception)                    \
  X(ModuleNotFoundError, ImportError)          \
  X(LookupError, Exception)                    \
  X(IndexError, LookupError)                   \
  X(MemoryError, Exception)                    \
  X(NameError, Exception)                      \
  X(UnboundLocalError, NameError)              \
  X(ReferenceError, Exception)                 \
  X(RuntimeError, Exception)                   \
  X(NotImplementedError, RuntimeError)         \
  X(RecursionError, RuntimeError)              \
  X(StopAsyncIteration, Exception)             \
  X(SyntaxError, Exception)                    \
  X(SystemError, Exception)                    \
  X(TypeError, Exception)                      \
  X(ValueError, Exception)                     \
  X(UnicodeError, ValueError)                  \
  X(UnicodeDecodeError, UnicodeError)          \
  X(UnicodeEncodeError, UnicodeError)          \
  X(Warning, Exception)                        \
  X(DeprecationWarning, Warning)               \
  X(FutureWarning, Warning)                    \
  X(RuntimeWarning, Warning)                   \
  X(SyntaxWarning, Warning)                    \
  X(UserWarning, Warning)
#define PYRT_OS_EXCEPTIONS(X)                  \
  X(BlockingIOError, OSError)                  \
  X(ChildProcessError, OSError)                \
  X(ConnectionError, OSError)                  \
  X(BrokenPipeError, ConnectionError)          \
  X(ConnectionAbortedError, ConnectionError)   \
  X(ConnectionRefusedError, ConnectionError)   \
  X(ConnectionResetError, ConnectionError)     \
  X(FileExistsError, OSError)                  \
  X(FileNotFoundError, OSError)                \
  X(InterruptedError, OSError)                 \
  X(IsADirectoryError, OSError)                \
  X(NotADirectoryError, OSError)               \
  X(PermissionError, OSError)                  \
  X(ProcessLookupError, OSError)               \
  X(TimeoutError, OSError)
#define X(name, base) class name;
PYRT_SIMPLE_EXCEPTIONS(X)
PYRT_OS_EXCEPTIONS(X)
#undef X
using IOError = OSError;
using EnvironmentError = OSError;

// The one C++ exception type.
class Raised {
 public:
  template <class E>  // a template, so that E may still be incomplete here
  explicit Raised(const Ref<E>& exception) noexcept : exception_(exception) {}
  template <class E>
  bool is() const { return dynamic_cast<E*>(exception_.get()) != nullptr; }
  template <class E>
  Ref<E> as() const { return Ref<E>(dynamic_cast<E*>(exception_.get())); }  // null when not an E
  Ref<BaseException> exc() const;

 private:
  Ref<Object> exception_;
};

// raise e / raise e from cause (a null or None cause is `from None`).
template <class E>
[[noreturn]] void raise(const Ref<E>& e);
template <class E, class C>
[[noreturn]] void raise(const Ref<E>& e, const C& cause);
[[noreturn]] void raise(const Any& e);
[[noreturn]] void raise(const Any& e, const Any& cause);

// Errors raised by the runtime itself.
template <class E>
[[noreturn]] void throw_error(std::string_view message);
template <class E, class... A>
[[noreturn]] void throw_new(A&&... args);  // raise E(args...)
[[noreturn]] void throw_key_error(const Any& key);
[[noreturn]] void throw_index_error(const char* message);
[[noreturn]] void throw_stop_iteration();
[[noreturn]] void throw_stop_iteration(const Any& value);
[[noreturn]] void throw_attribute_error(std::string_view type, std::string_view attribute);

// A `finally:` body.  Runs at most once, and only when run() is called, so that
// it may raise; codegen calls run() on every way out.
template <class F>
class Finally {
 public:
  explicit Finally(F body) : body_(std::move(body)) {}
  void run() {
    if (std::exchange(done_, true)) return;
    body_();
  }

 private:
  F body_;
  bool done_ = false;
};

}  // namespace py
