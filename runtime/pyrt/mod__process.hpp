// The runtime half of subprocess and platform; the rest is Python (pytocpp/library).
#pragma once

#include <fcntl.h>
#include <poll.h>
#include <signal.h>
#include <sys/wait.h>
#include <gnu/libc-version.h>

#include <chrono>
#include <thread>

#include "file.hpp"

namespace py::_process {
inline constexpr int kRunning = 1 << 20;  // wait(): it has not ended yet

namespace detail {
using Clock = std::chrono::steady_clock;
inline Clock::time_point deadline(double seconds) {
  return Clock::now() + std::chrono::duration_cast<Clock::duration>(std::chrono::duration<double>(std::min(seconds, 1e9)));
}
inline int to_fd(const Int& fd) { return static_cast<int>(fd.to_i64()); }
inline void check(int result) {
  if (result < 0) throw_os_error(None);
}
// In the child, between fork() and exec(): only calls that are safe there.
[[noreturn]] inline void run_child(char* const* argv, char* const* env, const std::vector<std::string>& places, const char* cwd,
                                   const int (&streams)[3], int report) {
  int sent[2] = {0, 0};  // errno, and 1 if the folder is to blame
  int from[3];
  for (int i = 0; i < 3; ++i)  // first out of the way of 0, 1 and 2
    from[i] = streams[i] >= 0 && streams[i] < 3 && streams[i] != i ? ::fcntl(streams[i], F_DUPFD_CLOEXEC, 3) : streams[i];
  bool ok = true;
  for (int i = 0; i < 3 && ok; ++i) {
    if (from[i] < 0) continue;
    ok = from[i] == i ? ::fcntl(i, F_SETFD, 0) == 0 : ::dup2(from[i], i) >= 0;
  }
  if (ok && *cwd && ::chdir(cwd) != 0) {
    ok = false;
    sent[1] = 1;
  }
  sent[0] = errno;
  if (ok) {
    ::signal(SIGPIPE, SIG_DFL);
    int kept = 0;
    for (const std::string& path : places) {
      ::execve(path.c_str(), argv, env);
      if (errno != ENOENT && errno != ENOTDIR && !kept) kept = errno;
    }
    sent[0] = kept ? kept : errno;
  }
  [[maybe_unused]] const auto n = ::write(report, sent, sizeof sent);
  ::_exit(255);
}
}  // namespace detail

// Starts a program; its number.  A stream of -1 is the one of this program.
inline Int spawn(const List<Str>& args, const Str& cwd, const List<Str>& env, const Int& in, const Int& out_, const Int& err) {
  std::vector<std::string> words, settings, places;
  for (const Str& s : args) words.push_back(s.to_std());
  for (const Str& s : env) settings.push_back(s.to_std());
  for (const std::string& s : words)
    if (s.find('\0') != s.npos) throw_value_error("embedded null byte");
  std::string path;
  bool known = false;
  for (const std::string& s : settings)
    if (s.starts_with("PATH=")) path = s.substr(5), known = true;
  if (!known) path = "/bin:/usr/bin";
  if (words.empty()) throw_error<IndexError>("list index out of range");
  if (words[0].find('/') != std::string::npos) {
    places.push_back(words[0]);
  } else {
    for (std::size_t at = 0; at <= path.size();) {
      const std::size_t end = std::min(path.find(':', at), path.size());
      const std::string folder = path.substr(at, end - at);
      places.push_back(folder.empty() ? words[0] : folder + "/" + words[0]);
      at = end + 1;
    }
  }
  std::vector<char*> argv, envp;
  for (std::string& s : words) argv.push_back(s.data());
  for (std::string& s : settings) envp.push_back(s.data());
  argv.push_back(nullptr);
  envp.push_back(nullptr);
  const std::string folder = cwd.to_std();
  const int streams[3] = {detail::to_fd(in), detail::to_fd(out_), detail::to_fd(err)};
  int report[2];
  detail::check(::pipe2(report, O_CLOEXEC));
  const pid_t pid = ::fork();
  if (pid == 0) detail::run_child(argv.data(), envp.data(), places, folder.c_str(), streams, report[1]);
  const int fork_error = errno;
  ::close(report[1]);
  int sent[2] = {0, 0};
  ssize_t n = 0;
  if (pid > 0) {
    do n = ::read(report[0], sent, sizeof sent);
    while (n < 0 && errno == EINTR);
  }
  ::close(report[0]);
  if (pid < 0) {
    errno = fork_error;
    throw_os_error(None);
  }
  if (n == sizeof sent) {
    int status;
    ::waitpid(pid, &status, 0);
    errno = sent[0];
    throw_os_error(sent[1] ? cwd : args[0]);
  }
  return pid;
}

inline Tuple<Int, Int> pipe() {
  int fds[2];
  detail::check(::pipe2(fds, O_CLOEXEC));
  return {fds[0], fds[1]};
}
inline Int open_null() {
  const int fd = ::open("/dev/null", O_RDWR | O_CLOEXEC);
  detail::check(fd);
  return fd;
}
inline void close(const Int& fd) { ::close(detail::to_fd(fd)); }

// The exit code, -N after signal N, or kRunning after so many seconds; negative: no limit.
inline Int wait(const Int& pid, double seconds) {
  const auto end = detail::deadline(seconds);
  int status = 0;
  pid_t got = 0;
  {
    GilRelease free;
    for (auto pause = std::chrono::microseconds(500);; pause = std::min(pause * 2, std::chrono::microseconds(50000))) {
      got = ::waitpid(static_cast<pid_t>(pid.to_i64()), &status, seconds < 0 ? 0 : WNOHANG);
      if (got > 0 || (got < 0 && errno != EINTR)) break;
      if (seconds >= 0) {
        const auto left = end - detail::Clock::now();
        if (left <= left.zero()) break;
        std::this_thread::sleep_for(std::min<detail::Clock::duration>(pause, left));
      }
    }
  }
  if (got == 0) return kRunning;
  if (got < 0) return 0;  // somebody else has waited for it
  return WIFSIGNALED(status) ? -WTERMSIG(status) : WEXITSTATUS(status);
}

// Writes `data` and reads both streams at the same time, so that nobody waits for the other;
// closes `in`.  The third value: was there enough time?
inline Tuple<Bytes, Bytes, bool> exchange(const Int& in, const Bytes& data, const Int& out_, const Int& err, double seconds) {
  const auto end = detail::deadline(seconds);
  const std::string text(data.view());
  std::string got[2];
  std::size_t at = 0;
  pollfd fds[3] = {{detail::to_fd(in), POLLOUT, 0}, {detail::to_fd(out_), POLLIN, 0}, {detail::to_fd(err), POLLIN, 0}};
  bool in_time = true;
  int problem = 0;
  {
    GilRelease free;
    const auto done = [&](pollfd& p) {
      ::close(p.fd);
      p.fd = -1;
    };
    if (fds[0].fd >= 0) {
      ::fcntl(fds[0].fd, F_SETFL, ::fcntl(fds[0].fd, F_GETFL) | O_NONBLOCK);
      if (text.empty()) done(fds[0]);
    }
    sigset_t pipe_signal, before;
    sigemptyset(&pipe_signal);
    sigaddset(&pipe_signal, SIGPIPE);
    pthread_sigmask(SIG_BLOCK, &pipe_signal, &before);
    while (fds[0].fd >= 0 || fds[1].fd >= 0 || fds[2].fd >= 0) {
      int limit = -1;
      if (seconds >= 0) {
        const auto left = std::chrono::ceil<std::chrono::milliseconds>(end - detail::Clock::now()).count();
        if (left <= 0) {
          in_time = false;
          break;
        }
        limit = static_cast<int>(std::min<long long>(left, 1 << 30));
      }
      if (::poll(fds, 3, limit) < 0 && errno != EINTR) {
        problem = errno;
        break;
      }
      if (fds[0].fd >= 0 && fds[0].revents) {
        const ssize_t n = ::write(fds[0].fd, text.data() + at, std::min<std::size_t>(text.size() - at, 1 << 16));
        if (n > 0) at += static_cast<std::size_t>(n);
        if (at == text.size() || (n < 0 && errno != EAGAIN && errno != EINTR)) done(fds[0]);  // it may not want everything
      }
      for (int i = 1; i < 3; ++i) {
        if (fds[i].fd < 0 || !fds[i].revents) continue;
        char part[1 << 16];
        const ssize_t n = ::read(fds[i].fd, part, sizeof part);
        if (n > 0) got[i - 1].append(part, static_cast<std::size_t>(n));
        else if (n == 0 || errno != EINTR) done(fds[i]);
      }
    }
    timespec now{};
    while (sigtimedwait(&pipe_signal, nullptr, &now) > 0) {}  // SIGPIPE of our own writing
    pthread_sigmask(SIG_SETMASK, &before, nullptr);
  }
  if (problem) {
    errno = problem;
    throw_os_error(None);
  }
  return {Bytes(std::move(got[0])), Bytes(std::move(got[1])), in_time};
}

inline void kill(const Int& pid, const Int& signal) {
  detail::check(::kill(static_cast<pid_t>(pid.to_i64()), static_cast<int>(signal.to_i64())));
}
inline Str signal_name(const Int& number) {
  const char* name = ::sigabbrev_np(static_cast<int>(number.to_i64()));
  return name ? Str(std::string("SIG") + name) : Str(None);
}
inline Str libc_version() { return ::gnu_get_libc_version(); }
}  // namespace py::_process
