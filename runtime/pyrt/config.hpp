// Build switches, standard headers and small macros shared by the runtime.
//
// Generated code may define these before including pyrt.hpp:
//   PYRT_BIGINT   py::Int has unlimited size (translate with --bigint)
//   PYRT_THREADS  the program starts threads; a GIL is compiled in
//   PYRT_SHARED_BASES  a class inherits from several exception classes, or from an exception
//                 or Thread and something else: the runtime classes inherit virtually
// Every translation unit of a program must use the same settings.
#pragma once

#include <algorithm>
#include <array>
#include <bit>
#include <charconv>
#include <cmath>
#include <concepts>
#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <limits>
#include <memory>
#include <optional>
#include <span>
#include <string>
#include <string_view>
#include <type_traits>
#include <utility>
#include <vector>

#if __cplusplus < 202002L
#error "pyrt needs C++20 (-std=c++20)"
#endif

// Slow paths (raising, reallocating) are kept out of line so that the fast
// path inlines well.
#define PYRT_COLD [[gnu::cold, gnu::noinline]]
// Functions that only build a big table: optimising them takes minutes and gains nothing.
#if defined(__GNUC__) && !defined(__clang__)
#define PYRT_TABLE [[gnu::optimize("O0")]]
#else
#define PYRT_TABLE
#endif
#define PYRT_INLINE [[gnu::always_inline]] inline
#ifdef PYRT_SHARED_BASES
#define PYRT_BASE virtual
#else
#define PYRT_BASE
#endif
#define PYRT_LIKELY(x) __builtin_expect(static_cast<bool>(x), 1)

#if defined(__SANITIZE_ADDRESS__)
#define PYRT_ASAN 1
#elif defined(__has_feature)
#if __has_feature(address_sanitizer)
#define PYRT_ASAN 1
#endif
#endif

namespace py {

// C++ number types that mix freely with Int and double.
template <class T>
concept CInt = std::integral<std::remove_cvref_t<T>>;
template <class T>
concept CFloat = std::floating_point<std::remove_cvref_t<T>>;
template <class T>
concept CBool = std::same_as<std::remove_cvref_t<T>, bool>;

// Raising helpers used by the lowest layers, defined in exceptions_impl.hpp.
[[noreturn]] void throw_int_overflow();                // OverflowError, 64 bit
[[noreturn]] void throw_zero_division(const char* message);
[[noreturn]] void throw_value_error(std::string_view message);
[[noreturn]] void throw_type_error(std::string_view message);
[[noreturn]] void throw_overflow_error(std::string_view message);

}  // namespace py
