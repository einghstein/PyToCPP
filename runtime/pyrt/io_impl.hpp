// print(), input() and the output buffer.
#pragma once

#include <cerrno>
#include <unistd.h>

#include "format_impl.hpp"
#include "gil.hpp"

namespace py {

namespace detail {
inline void write_fd(int fd, const char* p, std::size_t n) noexcept {
  while (n > 0) {
    const ::ssize_t done = ::write(fd, p, n);
    if (done < 0) {
      if (errno == EINTR) continue;
      return;  // closed pipe: nobody is left to tell
    }
    p += done;
    n -= static_cast<std::size_t>(done);
  }
}
}  // namespace detail

inline void StdOut::write(std::string_view s) {
  if (s.size() > limit_ - used_) [[unlikely]] {
    if (closed()) throw_value_error("I/O operation on closed file.");
    flush();
    if (s.size() >= kSize) return detail::write_fd(1, s.data(), s.size());
  }
  std::memcpy(buffer_ + used_, s.data(), s.size());
  used_ += s.size();
  if (!s.empty() && s.find('\n') != s.npos) put_line_end();
}
inline void StdOut::put(char c) { write({&c, 1}); }
inline void StdOut::put_line_end() {
  if (tty_ < 0) tty_ = ::isatty(1);
  if (tty_) flush();
}
inline void StdOut::flush() { detail::write_fd(1, buffer_, std::exchange(used_, 0)); }
inline void StdOut::flush_in_signal_handler() noexcept { detail::write_fd(1, buffer_, std::exchange(used_, 0)); }

inline void StdOut::close() {
  flush();
  limit_ = 0;
}

inline void write_err(std::string_view s) {
  out.flush();
  detail::write_fd(2, s.data(), s.size());
}

namespace detail {

template <class T>
inline constexpr bool is_star = false;
template <class T>
inline constexpr bool is_star<Star<T>> = true;

// Calls put(text) for str(x), without allocating a Str for numbers.
template <class T, class F>
void put_str(const T& x, F&& put) {
  if constexpr (std::same_as<T, Str>) {
    put(x.is_none() ? std::string_view("None") : x.view());
  } else if constexpr (StrLike<T>) {
    put(std::string_view(x));
  } else {
    std::string s;
    append_str(s, x);
    put(std::string_view(s));
  }
}
// The items of a print() call with sep between them.
template <class F, class... A>
void put_items([[maybe_unused]] std::string_view sep, [[maybe_unused]] F&& put, const A&... args) {
  [[maybe_unused]] bool first = true;
  [[maybe_unused]] const auto item = [&](const auto& x) {
    if (!std::exchange(first, false)) put(sep);
    put_str(x, put);
  };
  [[maybe_unused]] const auto arg = [&](const auto& x) {
    if constexpr (is_star<std::remove_cvref_t<decltype(x)>>) {
      for (const auto& y : x.iterable) item(y);
    } else {
      item(x);
    }
  };
  (arg(args), ...);
}

}  // namespace detail

template <class... A>
void print(const A&... args) {
  if (!print_target.is_none()) [[unlikely]] return print_to({.file = print_target}, args...);
  detail::put_items(" ", [](std::string_view s) { out.write(s); }, args...);
  out.put('\n');
}
template <class... A>
void print_to(const PrintOpts& opts, const A&... args) {
  const std::string_view sep = opts.sep.is_none() ? std::string_view(" ") : opts.sep.view();
  const std::string_view end = opts.end.is_none() ? std::string_view("\n") : opts.end.view();
  const Any file = !opts.file.is_none() ? opts.file : opts.err ? error_target : print_target;
  if (!file.is_none()) {
    const auto put = [&](std::string_view s) { file.call_method("write", Str(s)); };
    detail::put_items(sep, put, args...);
    put(end);
    if (opts.flush) file.call_method("flush");
  } else if (opts.err) {
    std::string all;
    detail::put_items(sep, [&](std::string_view s) { all += s; }, args...);
    write_err(all += end);
  } else {
    detail::put_items(sep, [](std::string_view s) { out.write(s); }, args...);
    out.write(end);
    if (opts.flush) out.flush();
  }
}

inline bool StdInBuffer::fill() {
  if (closed) throw_value_error("I/O operation on closed file.");
  GilRelease free;
  ::ssize_t n;
  do n = ::read(0, data, sizeof data);
  while (n < 0 && errno == EINTR);
  at = 0;
  end = n > 0 ? static_cast<std::size_t>(n) : 0;
  return end != 0;
}
inline bool read_line(std::string& line) {
  auto& [buffer, at, end, closed] = stdin_buffer;
  line.clear();
  while (true) {
    if (at == end && !stdin_buffer.fill()) return !line.empty();
    const auto* newline = static_cast<const char*>(std::memchr(buffer + at, '\n', end - at));
    const std::size_t stop = newline ? static_cast<std::size_t>(newline - buffer) + 1 : end;
    line.append(buffer + at, stop - at);
    at = stop;
    if (newline) return true;
  }
}
inline Str input() {
  out.flush();
  std::string line;
  if (!read_line(line)) throw_error<EOFError>("EOF when reading a line");
  if (line.back() == '\n') line.pop_back();
  return line;
}
template <class T>
Str input(const T& prompt) {
  if (print_target.is_none()) detail::put_str(prompt, [](std::string_view s) { out.write(s); });
  else print_to({.end = ""}, prompt);
  return input();
}

}  // namespace py
