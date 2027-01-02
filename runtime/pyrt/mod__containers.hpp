// For pytocpp/library/pprint.py.
#pragma once

#include "pyrt.hpp"

namespace py::_containers {

// The name of the type, or "list" or "dict" for an object of `class Stack(list)` that is shown like one.
inline Str shown_as(const Any& x) {
  if (x.object() && x.object()->py_plain_repr()) return Str(std::string(x.object()->py_container()));
  return type_name(x);
}

}  // namespace py::_containers
