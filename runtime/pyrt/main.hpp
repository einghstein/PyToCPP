// Program start and end.
#pragma once

#include "io.hpp"

namespace py {

inline int main_argc = 0;
inline char** main_argv = nullptr;   // for sys.argv
inline void (*startup_hook)() = nullptr;  // set by mod_sys.hpp to fill sys.argv

// Runs the program on a large stack and returns through exit_process().
int run_main(int argc, char** argv, void (*program)());
[[noreturn]] void exit_process(int code);   // flush and leave without destructors

// Prints an uncaught exception as CPython does; returns the exit code.
int report_uncaught(const Raised& error);
namespace detail {
inline void (*exit_hook)() = nullptr;  // called when the program has ended
inline void (*exit_calls)() = nullptr;  // then: what atexit.register() was given
}

// Reports a stack overflow of the calling thread as RecursionError.  `stack` is
// the lowest address of its stack.  Called by run_main and for each new thread.
void watch_stack(void* stack, std::size_t guard_bytes = 1 << 16);

}  // namespace py
