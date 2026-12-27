// print(), input() and buffered standard output.
#pragma once

#include "format.hpp"

namespace py {

// Standard output, buffered.  Flushed when full, on newlines if it is a
// terminal, before stderr is written, before input() and at exit.
class StdOut {
 public:
  void write(std::string_view s);
  void put(char c);
  void flush();
  void flush_in_signal_handler() noexcept;
  void close();  // writing raises ValueError from now on
  bool closed() const noexcept { return limit_ == 0; }

 private:
  static constexpr std::size_t kSize = 1 << 16;
  void put_line_end();
  char buffer_[kSize];
  std::size_t used_ = 0;
  std::size_t limit_ = kSize;  // 0 when closed
  int tty_ = -1;  // unknown until first used
};
inline StdOut out;

// What sys.stdout and sys.stderr are when the program has replaced them, else None.
inline Any print_target, error_target;

void write_err(std::string_view s);        // flushes stdout first, then writes to stderr
bool read_line(std::string& line);         // from stdin, with its newline; false at the end
// What was read from stdin and not used yet; for sys.stdin.buffer.
struct StdInBuffer {
  char data[1 << 16];
  std::size_t at = 0, end = 0;
  bool closed = false;
  bool fill();  // when it is empty; false at the end
};
inline StdInBuffer stdin_buffer;

struct PrintOpts {
  Str sep = " ";
  Str end = "\n";
  bool err = false;    // file=sys.stderr
  bool flush = false;
  Any file{};          // any other object with write()
};

// *xs inside a call to print: print(a, star(xs)).
template <class T>
struct Star {
  T iterable;
};
template <class T>
Star<T> star(const T& iterable) { return {iterable}; }

template <class... A>
void print(const A&... args);
template <class... A>
void print_to(const PrintOpts& opts, const A&... args);

Str input();
template <class T>
Str input(const T& prompt);

}  // namespace py
