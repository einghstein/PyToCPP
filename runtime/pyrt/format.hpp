// f-strings, format() and Python's format mini-language.
#pragma once

#include "func.hpp"

namespace py {

// Appends format(x, spec) to out.  Overloads for other types may be added; the
// generic version calls the object's py_format.
void format_to(std::string& out, const Int& x, std::string_view spec);
void format_to(std::string& out, double x, std::string_view spec);
void format_to(std::string& out, const Str& x, std::string_view spec);
void format_to(std::string& out, const Any& x, std::string_view spec);
template <class T>
void format_to(std::string& out, const T& x, std::string_view spec);

template <class T>
Str format(const T& x, const Str& spec = "");

// A formatting argument with its type erased.  Refers to the value.
struct FmtArg {
  const void* value;
  void (*write)(std::string& out, const void* value, char conversion, std::string_view spec);
  Any (*box)(const void* value);

  template <class T>
  static FmtArg of(const T& x);
};

// fmt("x = {} {:>8.2f} {!r}", a, b, c): fields take the arguments in order; a
// {} nested in a format spec takes the next one.
Str fmt_args(std::string_view format, const FmtArg* args, std::size_t count);
template <class... A>
Str fmt(std::string_view format, const A&... args) {
  const FmtArg list[] = {FmtArg::of(args)..., FmtArg{}};
  return fmt_args(format, list, sizeof...(A));
}

}  // namespace py
