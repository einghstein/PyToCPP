// Running a program: big stack, uncaught exceptions, exit codes.
#pragma once

#include <csignal>
#include <new>
#include <sys/mman.h>
#include <ucontext.h>

#ifdef PYRT_ASAN
#include <sanitizer/common_interface_defs.h>
#endif

#include "io_impl.hpp"

namespace py {

namespace detail {

// ---- Stack overflow -------------------------------------------------------------
struct StackGuard {
  char* low = nullptr;     // the protected pages at the end of the stack
  std::size_t size = 0;
};
inline thread_local StackGuard stack_guard;

inline void on_segv(int signal, siginfo_t* info, void*) {
  const auto* at = static_cast<const char*>(info->si_addr);
  const StackGuard& g = stack_guard;
  if (g.low && at >= g.low - (1 << 20) && at < g.low + g.size) {
    out.flush_in_signal_handler();
    constexpr std::string_view text =
        "Traceback (most recent call last):\nRecursionError: maximum recursion depth exceeded\n";
    write_fd(2, text.data(), text.size());
    ::_exit(1);
  }
  std::signal(signal, SIG_DFL);  // a real crash: die the usual way
}

}  // namespace detail

inline void watch_stack(void* stack, std::size_t guard_bytes) {
  if (::mprotect(stack, guard_bytes, PROT_NONE) != 0) return;
  detail::stack_guard = {static_cast<char*>(stack), guard_bytes};
  // The handler needs a stack of its own.  Never freed: one per thread.
  constexpr std::size_t kSize = 1 << 16;
  stack_t alternate{};
  alternate.ss_sp = ::mmap(nullptr, kSize, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
  alternate.ss_size = kSize;
  if (alternate.ss_sp == MAP_FAILED || ::sigaltstack(&alternate, nullptr) != 0) return;
  struct sigaction action{};
  action.sa_sigaction = detail::on_segv;
  action.sa_flags = SA_SIGINFO | SA_ONSTACK;
  ::sigemptyset(&action.sa_mask);
  ::sigaction(SIGSEGV, &action, nullptr);
  ::sigaction(SIGBUS, &action, nullptr);
}

// ---- Uncaught exceptions ----------------------------------------------------------
namespace detail {
// "ValueError: message" and the notes, each with a newline.
inline void append_exception(std::string& text, BaseException& e) {
  if (const auto module = e.py_module(); module != "builtins" && module != "__main__") (text += module) += '.';
  text += e.py_type_name().view();
  std::string message;
  try {
    message = e.py_str().view();
  } catch (const Raised&) {
    message = "<exception str() failed>";
  }
  if (!message.empty()) (text += ": ") += message;
  text += '\n';
  if (!is_none(e.__notes__))
    for (const Any& note : e.__notes__) (text += str(note).view()) += '\n';
}
inline void append_traceback(std::string& text, BaseException& e) {
  if (e.__cause__) {
    append_traceback(text, *e.__cause__);
    text += "\nThe above exception was the direct cause of the following exception:\n\n";
  } else if (e.__context__ && !e.__suppress_context__) {
    append_traceback(text, *e.__context__);
    text += "\nDuring handling of the above exception, another exception occurred:\n\n";
  }
  if (e.py_raised) text += "Traceback (most recent call last):\n";
  append_exception(text, e);
}
}  // namespace detail

inline int report_uncaught(const Raised& error) {
  if (auto e = error.as<SystemExit>()) {
    const Any& code = e->code;
    if (code.is_none()) return 0;
    if (code.is_int() || code.is_bool()) return static_cast<int>(clamp_i64(code.as_int()) & 0xFF);
    write_err(str(code).to_std() + "\n");
    return 1;
  }
  std::string text;
  const auto exception = error.exc();
  exception->py_raised = true;
  detail::append_traceback(text, *exception);
  write_err(text);
  return error.is<KeyboardInterrupt>() ? 130 : 1;
}

[[noreturn]] inline void exit_process(int code) {
  if (detail::exit_hook) detail::exit_hook();
  if (detail::exit_calls) detail::exit_calls();
  out.flush();
  std::fflush(nullptr);  // files the program left open; _Exit would lose their data
  std::_Exit(code);
}

namespace detail {

inline void (*main_program)() = nullptr;

[[noreturn]] inline void main_on_big_stack() {
#ifdef PYRT_ASAN
  __sanitizer_finish_switch_fiber(nullptr, nullptr, nullptr);
#endif
  int code = 0;
  try {
    main_program();
  } catch (const Raised& e) {
    code = report_uncaught(e);
  } catch (const std::bad_alloc&) {
    write_err("Traceback (most recent call last):\nMemoryError\n");
    code = 1;
  }
  shutdown_threads();
  exit_process(code);
}

}  // namespace detail

inline int run_main(int argc, char** argv, void (*program)()) {
  main_argc = argc;
  main_argv = argv;
  detail::main_program = program;
  if (startup_hook) startup_hook();
  std::signal(SIGPIPE, SIG_IGN);
  // Python code may recurse deeply, so leave the 8 MiB system stack.  Pages are
  // only committed when touched.
  for (std::size_t size = std::size_t{1} << 30; size >= std::size_t{1} << 23; size /= 2) {
    void* stack = ::mmap(nullptr, size, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS | MAP_NORESERVE | MAP_STACK, -1, 0);
    if (stack == MAP_FAILED) continue;
    watch_stack(stack);
    static ucontext_t context, unused;
    ::getcontext(&context);
    context.uc_stack.ss_sp = stack;
    context.uc_stack.ss_size = size;
    context.uc_link = nullptr;
    ::makecontext(&context, detail::main_on_big_stack, 0);
#ifdef PYRT_ASAN
    void* fake = nullptr;
    __sanitizer_start_switch_fiber(&fake, stack, size);
#endif
    ::swapcontext(&unused, &context);
  }
  detail::main_on_big_stack();
}

}  // namespace py
