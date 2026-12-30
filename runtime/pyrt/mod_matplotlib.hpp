// matplotlib itself: use() and rcParams.
#pragma once

#include "mod_matplotlib_pyplot.hpp"

namespace py::matplotlib {
inline const Ref<mpl::Rc>& rcParams = mpl::rc();
inline void use(const Str& backend, const Any& = Any()) {
  std::string s = backend.to_std();
  for (char& c : s) c = char(std::tolower(static_cast<unsigned char>(c)));
  mpl::state().quiet = s == "agg" || s == "svg";
}
}  // namespace py::matplotlib
