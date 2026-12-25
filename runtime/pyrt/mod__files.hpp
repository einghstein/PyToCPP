// What shutil and tempfile need from the operating system; the rest of them is Python
// (pytocpp/library/shutil.py and tempfile.py).
#pragma once

#include <fcntl.h>
#include <set>
#include <sys/ioctl.h>

#include "mod_os.hpp"

namespace py::_files {
namespace detail {
using os::detail::c_path;

// Deletes what is in an open folder.  Works with names inside open folders and never
// follows a link, so nothing outside can be reached, not even by renaming meanwhile.
inline bool clear(int folder, const std::string& shown, bool ignore_errors) {
  const auto failed = [&](const std::string& path) {
    if (!ignore_errors) os::detail::fail(Str(path));
    return false;
  };
  DIR* dir = ::fdopendir(folder);
  if (!dir) {
    ::close(folder);
    return failed(shown);
  }
  const std::unique_ptr<DIR, int (*)(DIR*)> closing(dir, ::closedir);
  std::vector<std::string> names;
  while (const dirent* entry = ::readdir(dir)) {
    const std::string name = static_cast<const char*>(entry->d_name);
    if (name != "." && name != "..") names.push_back(name);
  }
  bool done = true;
  for (const std::string& name : names) {
    const std::string path = shown + (shown.ends_with('/') ? "" : "/") + name;
    struct stat s{};
    if (::fstatat(folder, name.c_str(), &s, AT_SYMLINK_NOFOLLOW) != 0) {
      done = failed(path);
    } else if (S_ISDIR(s.st_mode)) {
      const int inside = ::openat(folder, name.c_str(), O_RDONLY | O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC);
      if (inside < 0) done = failed(path);
      else if (!clear(inside, path, ignore_errors)) done = false;
      else if (::unlinkat(folder, name.c_str(), AT_REMOVEDIR) != 0) done = failed(path);
    } else if (::unlinkat(folder, name.c_str(), 0) != 0) {
      done = failed(path);
    }
  }
  return done;
}
inline struct stat status(const FsPath& path) {
  struct stat s{};
  if (::stat(c_path(path).c_str(), &s) != 0) os::detail::fail(path);
  return s;
}
}  // namespace detail

inline void remove_tree(const FsPath& path, bool ignore_errors) {
  const std::string shown = detail::c_path(path);
  if (os_path::islink(path)) {
    if (ignore_errors) return;
    throw_error<OSError>("Cannot call rmtree on a symbolic link");
  }
  const int folder = ::open(shown.c_str(), O_RDONLY | O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC);
  if (folder < 0) {
    if (ignore_errors) return;
    os::detail::fail(path);
  }
  if (detail::clear(folder, shown, ignore_errors) && ::rmdir(shown.c_str()) != 0 && !ignore_errors) os::detail::fail(path);
}
inline void make_private_dir(const Str& path) { os::detail::check(::mkdir(path.to_std().c_str(), 0700), path); }
inline void make_private_file(const Str& path) {
  const int file = ::open(path.to_std().c_str(), O_RDWR | O_CREAT | O_EXCL | O_NOFOLLOW | O_CLOEXEC, 0600);
  if (file < 0) os::detail::fail(path);
  ::close(file);
}
inline void copy_mode(const FsPath& from, const FsPath& to) {
  os::detail::check(::chmod(detail::c_path(to).c_str(), detail::status(from).st_mode & 07777), to);
}
inline void copy_times(const FsPath& from, const FsPath& to) {
  const struct stat s = detail::status(from);
  const struct timespec times[2] = {s.st_atim, s.st_mtim};
  os::detail::check(::utimensat(AT_FDCWD, detail::c_path(to).c_str(), times, 0), to);
}
// The size of the terminal: COLUMNS and LINES, what the terminal says, or these numbers.
inline Tuple<Int, Int> screen_size(Int columns, Int lines) {
  const auto variable = [](const char* name) -> long {
    const char* text = std::getenv(name);
    char* end = nullptr;
    const long number = text ? std::strtol(text, &end, 10) : 0;
    return text && end != text && *end == 0 ? number : 0;
  };
  const long wide = variable("COLUMNS"), high = variable("LINES");
  winsize size{};
  if ((wide <= 0 || high <= 0) && ::ioctl(STDOUT_FILENO, TIOCGWINSZ, &size) == 0) {
    if (size.ws_col > 0) columns = size.ws_col;
    if (size.ws_row > 0) lines = size.ws_row;
  }
  return {wide > 0 ? Int(wide) : columns, high > 0 ? Int(high) : lines};
}
inline bool can_write(const FsPath& path) { return ::access(detail::c_path(path).c_str(), W_OK | X_OK) == 0; }
inline bool can_run(const FsPath& path) { return ::access(detail::c_path(path).c_str(), X_OK) == 0; }

// Deletes a file or folder when nobody uses the object any more, at the latest when the program ends.
class Cleaner final : public Object {
 public:
  explicit Cleaner(const Str& path) : path_(path.to_std()), owner_(::getpid()) {
    all().insert(this);
    py::detail::exit_hook = [] {
      const std::set<Cleaner*> left = std::exchange(all(), {});
      for (Cleaner* one : left) one->clean();
    };
  }
  ~Cleaner() override {
    if (all().erase(this)) clean();
  }
  bool detach() { return all().erase(this) != 0; }  // false: done already
  Str py_type_name() override { return "Cleaner"; }

 private:
  static std::set<Cleaner*>& all() {
    static auto* cleaners = new std::set<Cleaner*>;
    return *cleaners;
  }
  void clean() noexcept {
    if (::getpid() != owner_) return;
    try {
      if (os_path::isdir(Str(path_)) && !os_path::islink(Str(path_))) remove_tree(Str(path_), true);
      else ::unlink(path_.c_str());
    } catch (const Raised&) {
    }
  }
  std::string path_;
  pid_t owner_;
};
}  // namespace py::_files
