// The runtime half of argparse; the rest is Python (pytocpp/library/argparse.py).
#pragma once

#include <sys/ioctl.h>
#include <unistd.h>

#include <cstdlib>

#include "mod_types.hpp"

namespace py::_argparse {
// shutil.get_terminal_size().columns
inline Int terminal_columns() {
  if (const char* text = std::getenv("COLUMNS")) {
    char* end = nullptr;
    const long columns = std::strtol(text, &end, 10);
    if (end != text && *end == 0 && columns > 0) return columns;
  }
  winsize size{};
  if (::ioctl(STDOUT_FILENO, TIOCGWINSZ, &size) == 0 && size.ws_col > 0) return size.ws_col;
  return 80;
}
}  // namespace py::_argparse
