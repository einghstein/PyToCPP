// The small part of Python's `os` and `os.path` that translated programs use.
#pragma once

#include <cerrno>
#include <climits>
#include <cstring>
#include <dirent.h>
#include <sys/stat.h>
#include <thread>
#include <unistd.h>

#include "pyrt.hpp"

namespace py {

namespace os::detail {
[[noreturn]] inline void fail(const Str& path) { throw_os_error(path); }
inline void check(int result, const Str& path) {
  if (result != 0) fail(path);
}
inline std::string c_path(const Str& path) {
  if (path.is_none()) throw_type_error("expected str, bytes or os.PathLike object, not NoneType");
  return path.to_std();
}
}  // namespace os::detail

// ---- os.path ------------------------------------------------------------------------
namespace os_path {

inline const Str sep = "/";

template <class... P>
Str join(const FsPath& first, const P&... rest) {
  std::string path = os::detail::c_path(first);
  const auto add = [&](const Str& part) {
    const std::string p = os::detail::c_path(part);
    if (p.starts_with('/')) path = p;
    else path += (path.empty() || path.ends_with('/') ? "" : "/") + p;
  };
  (add(FsPath(rest)), ...);
  return path;
}
template <class Parts>
Str join_star(const FsPath& first, const Parts& rest) {
  Str path = first;
  for (const auto& part : rest) path = join(path, FsPath(part));
  return path;
}

inline Tuple<Str, Str> split(const FsPath& p) {
  const std::string path = os::detail::c_path(p);
  const std::size_t tail = path.rfind('/') + 1;  // 0 when there is no slash
  std::string head = path.substr(0, tail);
  if (const std::size_t end = head.find_last_not_of('/'); end != head.npos) head.resize(end + 1);
  return {Str(head), Str(path.substr(tail))};
}
inline Str basename(const FsPath& p) { return split(p).at<1>(); }
inline Str dirname(const FsPath& p) { return split(p).at<0>(); }
inline Tuple<Str, Str> splitext(const FsPath& p) {
  const std::string path = os::detail::c_path(p);
  const std::size_t name = path.rfind('/') + 1, dot = path.rfind('.');
  // Leading dots belong to the name: ".bashrc" has no extension.
  if (dot == path.npos || dot < name || path.find_first_not_of('.', name) > dot) return {p, Str("")};
  return {Str(path.substr(0, dot)), Str(path.substr(dot))};
}
inline bool isabs(const FsPath& p) { return os::detail::c_path(p).starts_with('/'); }
inline Str normpath(const FsPath& p) {
  const std::string path = os::detail::c_path(p);
  const std::string root = path.starts_with("//") && !path.starts_with("///") ? "//" : path.starts_with('/') ? "/" : "";
  std::vector<std::string> parts;
  for (std::size_t at = 0; at <= path.size();) {
    const std::size_t end = std::min(path.find('/', at), path.size());
    const std::string part = path.substr(at, end - at);
    at = end + 1;
    if (part.empty() || part == ".") continue;
    if (part != ".." || (root.empty() && parts.empty()) || (!parts.empty() && parts.back() == "..")) parts.push_back(part);
    else if (!parts.empty()) parts.pop_back();
  }
  std::string out = root;
  for (std::size_t i = 0; i < parts.size(); ++i) out += (i ? "/" : "") + parts[i];
  return out.empty() ? Str(".") : Str(out);
}

inline std::optional<struct stat> status(const FsPath& path) {
  struct stat s{};
  if (::stat(os::detail::c_path(path).c_str(), &s) != 0) return std::nullopt;
  return s;
}
inline bool exists(const FsPath& path) { return status(path).has_value(); }
inline bool isfile(const FsPath& path) {
  const auto s = status(path);
  return s && S_ISREG(s->st_mode);
}
inline bool isdir(const FsPath& path) {
  const auto s = status(path);
  return s && S_ISDIR(s->st_mode);
}
inline bool islink(const FsPath& path) {
  struct stat s{};
  return ::lstat(os::detail::c_path(path).c_str(), &s) == 0 && S_ISLNK(s.st_mode);
}
inline bool lexists(const FsPath& path) {
  struct stat s{};
  return ::lstat(os::detail::c_path(path).c_str(), &s) == 0;
}
inline bool samefile(const FsPath& a, const FsPath& b) {
  const auto x = status(a);
  if (!x) os::detail::fail(a);
  const auto y = status(b);
  if (!y) os::detail::fail(b);
  return x->st_ino == y->st_ino && x->st_dev == y->st_dev;
}
inline Int getsize(const FsPath& path) {
  const auto s = status(path);
  if (!s) os::detail::fail(path);
  return static_cast<std::int64_t>(s->st_size);
}
inline double getmtime(const FsPath& path) {
  const auto s = status(path);
  if (!s) os::detail::fail(path);
  return static_cast<double>(s->st_mtim.tv_sec) + static_cast<double>(s->st_mtim.tv_nsec) * 1e-9;
}

}  // namespace os_path

// ---- os --------------------------------------------------------------------------------
namespace os {

inline const Str name = "posix", sep = "/", linesep = "\n", pathsep = ":", curdir = ".", pardir = "..";

inline const Dict<Str, Str> environ = [] {
  Dict<Str, Str> variables = Dict<Str, Str>::make();
  for (char** entry = ::environ; entry && *entry; ++entry) {
    const std::string_view text = *entry;
    if (const std::size_t equals = text.find('='); equals != text.npos)
      variables.set(Str(text.substr(0, equals)), Str(text.substr(equals + 1)));
  }
  return variables;
}();

template <class D = NoneType>
auto getenv(const Str& key, const D& otherwise = {}) {
  const bool found = environ.contains(key);
  if constexpr (std::same_as<D, NoneType> || StrLike<D>) return found ? environ[key] : Str(otherwise);
  else return found ? Any(environ[key]) : Any(otherwise);
}

inline Str getcwd() {
  char buffer[PATH_MAX];
  if (!::getcwd(buffer, sizeof buffer)) detail::fail(".");
  return static_cast<const char*>(buffer);
}
inline void chdir(const FsPath& path) { detail::check(::chdir(detail::c_path(path).c_str()), path); }
inline List<Str> listdir(const FsPath& path = ".") {
  DIR* dir = ::opendir(detail::c_path(path).c_str());
  if (!dir) detail::fail(path);
  List<Str> names = List<Str>::make();
  while (const dirent* entry = ::readdir(dir)) {
    const std::string_view name = static_cast<const char*>(entry->d_name);
    if (name != "." && name != "..") names.append(Str(name));
  }
  ::closedir(dir);
  return names;
}
inline void mkdir(const FsPath& path) { detail::check(::mkdir(detail::c_path(path).c_str(), 0777), path); }
inline void makedirs(const FsPath& path, const Int& mode = 0777, bool exist_ok = false) {
  const Str parent = os_path::dirname(path);
  if (truthy(parent) && !os_path::exists(parent)) makedirs(parent, 0777, true);
  if (::mkdir(detail::c_path(path).c_str(), static_cast<mode_t>(mode.to_i64())) != 0) {
    const int error = errno;
    if (exist_ok && os_path::isdir(path)) return;
    errno = error;
    detail::fail(path);
  }
}
inline void remove(const FsPath& path) { detail::check(::unlink(detail::c_path(path).c_str()), path); }
inline void unlink(const FsPath& path) { remove(path); }
inline void rmdir(const FsPath& path) { detail::check(::rmdir(detail::c_path(path).c_str()), path); }
inline void rename(const FsPath& from, const FsPath& to) {
  if (::rename(detail::c_path(from).c_str(), detail::c_path(to).c_str()) == 0) return;
  const Int code = errno;
  raise(make_os_error(code, Str(static_cast<const char*>(std::strerror(errno))), Str(from), None, Str(to)));
}
inline void replace(const FsPath& from, const FsPath& to) { rename(from, to); }
inline Int cpu_count() { return Int(std::max(1U, std::thread::hardware_concurrency())); }
inline Int getpid() { return static_cast<std::int64_t>(::getpid()); }
inline Bytes urandom(const Int& size) {
  if (size < 0) throw_value_error("negative argument not allowed");
  std::string bytes(static_cast<std::size_t>(size.to_i64()), '\0');
  for (std::size_t i = 0; i < bytes.size(); i += 256)
    if (::getentropy(bytes.data() + i, std::min<std::size_t>(256, bytes.size() - i)) != 0) throw_os_error(None);
  return Bytes(std::move(bytes));
}
[[noreturn]] inline void _exit(const Int& status) { ::_exit(static_cast<int>(status.to_i64())); }

// A folder that cannot be read is left out, as with onerror=None.
inline Iter<Tuple<Str, List<Str>, List<Str>>> walk(const FsPath path, bool topdown = true, NoneType = {}, bool followlinks = false) {
  const Str top = path;
  List<Str> names = List<Str>::make(), dirs = List<Str>::make(), files = List<Str>::make();
  try {
    names = listdir(top);
  } catch (const Raised& e) {
    if (!e.is<OSError>()) throw;
    co_return;
  }
  for (const Str& name : names) (os_path::isdir(os_path::join(top, name)) ? dirs : files).append(name);
  if (topdown) co_yield Tuple<Str, List<Str>, List<Str>>{top, dirs, files};
  for (const Str& name : dirs) {
    const Str inside = os_path::join(top, name);
    if (!followlinks && os_path::islink(inside)) continue;
    auto deeper = walk(inside, topdown, None, followlinks);
    for (const auto& found : deeper) co_yield found;
  }
  if (!topdown) co_yield Tuple<Str, List<Str>, List<Str>>{top, dirs, files};
}

inline Str fspath(const FsPath& path) { return detail::c_path(path), Str(path); }

}  // namespace os

namespace os_path {
inline Str abspath(const FsPath& path) { return normpath(isabs(path) ? Str(path) : join(os::getcwd(), path)); }
inline Str realpath(const FsPath& path) {
  char buffer[PATH_MAX];
  return ::realpath(os::detail::c_path(path).c_str(), buffer) ? Str(static_cast<const char*>(buffer)) : abspath(path);
}
inline Str expanduser(const FsPath& path) {
  const std::string p = os::detail::c_path(path);
  if (!(p == "~" || p.starts_with("~/")) || !os::environ.contains(Str("HOME"))) return path;
  return os::environ[Str("HOME")] + Str(p.substr(1));
}
inline Str relpath(const FsPath& path, const FsPath& start = ".") {
  const auto parts = [](const Str& p) {
    std::vector<Str> out;
    for (const auto& part : abspath(p).split("/"))
      if (truthy(part)) out.push_back(part);
    return out;
  };
  const std::vector<Str> from = parts(start), to = parts(path);
  std::size_t shared = 0;
  while (shared < from.size() && shared < to.size() && eq(from[shared], to[shared])) ++shared;
  std::string out;
  for (std::size_t i = shared; i < from.size(); ++i) out += out.empty() ? ".." : "/..";
  for (std::size_t i = shared; i < to.size(); ++i) out += (out.empty() ? "" : "/") + to[i].to_std();
  return out.empty() ? Str(".") : Str(out);
}
}  // namespace os_path

}  // namespace py
