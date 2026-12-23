// Python's `string` module.
#pragma once

#include "pyrt.hpp"

namespace py::string {

inline const Str ascii_lowercase = "abcdefghijklmnopqrstuvwxyz";
inline const Str ascii_uppercase = "ABCDEFGHIJKLMNOPQRSTUVWXYZ";
inline const Str ascii_letters = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ";
inline const Str digits = "0123456789";
inline const Str hexdigits = "0123456789abcdefABCDEF";
inline const Str octdigits = "01234567";
inline const Str punctuation = "!\"#$%&'()*+,-./:;<=>?@[\\]^_`{|}~";
inline const Str whitespace = " \t\n\r\v\f";
inline const Str printable = digits + ascii_letters + punctuation + whitespace;

inline Str capwords(const Str& s, const Str& sep = None) {
  List<Str> words = List<Str>::make();
  for (const auto& word : s.split(sep)) words.append(word.capitalize());
  return (sep.is_none() ? Str(" ") : sep).join(words);
}

}  // namespace py::string
