// Python's zlib: only the checksums.
#pragma once

#include "mod_binascii.hpp"

namespace py {
namespace zlib {

template <class B>
Int crc32(const B& data, const Int& value = 0) {
  return binascii::crc32(data, value);
}
template <class B>
Int adler32(const B& data, const Int& value = 1) {
  const py::detail::ByteView view(data);
  const std::int64_t start = (value & 0xFFFFFFFF).to_i64();
  std::int64_t a = start & 0xFFFF, b = start >> 16;
  for (const char c : *view) {
    a = (a + static_cast<unsigned char>(c)) % 65521;
    b = (b + a) % 65521;
  }
  return b << 16 | a;
}

}  // namespace zlib
}  // namespace py
