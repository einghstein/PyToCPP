// The small part of Python's `os` and `os.path` that translated programs use.
#pragma once

#include <cerrno>
#include <climits>
#include <cstring>
#include <dirent.h>
#include <fcntl.h>
#include <signal.h>
#include <spawn.h>
#include <sys/stat.h>
#include <sys/utsname.h>
#include <sys/wait.h>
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

inline const Str sep = "/", curdir = ".", pardir = "..";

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

inline const Int SEEK_SET_ = 0, SEEK_CUR_ = 1, SEEK_END_ = 2;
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

// A key or value for os.environ whose type is only known now.
inline Str env_text(const Any& x) {
  if (!x.is_str()) throw_type_error("str expected, not " + type_name_std(x));
  return x.as_str();
}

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
inline void mkdir(const FsPath& path, const Int& mode = 0777) {
  detail::check(::mkdir(detail::c_path(path).c_str(), static_cast<mode_t>(mode.to_i64())), path);
}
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

// What stat() found out; also a tuple of ten numbers.  st_mtime is a C macro, so st_mtime_ here.
class stat_result final : public Object {
 public:
  explicit stat_result(const struct ::stat& s) : s_(s) {}
#define PYRT_STAT_FIELDS(X) X(st_mode) X(st_ino) X(st_dev) X(st_nlink) X(st_uid) X(st_gid) X(st_size) X(st_blocks) X(st_blksize)
#define X(field) \
  Int field() const { return static_cast<std::int64_t>(s_.field); }
  PYRT_STAT_FIELDS(X)
#undef X
#define PYRT_STAT_TIMES(X) X(st_atim, st_atime_, st_atime_ns) X(st_mtim, st_mtime_, st_mtime_ns) X(st_ctim, st_ctime_, st_ctime_ns)
#define X(field, seconds, nanoseconds)                                                                                        \
  double seconds() const { return static_cast<double>(s_.field.tv_sec) + static_cast<double>(s_.field.tv_nsec) * 1e-9; } \
  Int nanoseconds() const { return static_cast<std::int64_t>(s_.field.tv_sec) * 1000000000 + s_.field.tv_nsec; }
  PYRT_STAT_TIMES(X)
#undef X

  VTuple<Int> fields() const {
    return VTuple<Int>{st_mode(), st_ino(), st_dev(), st_nlink(), st_uid(), st_gid(), st_size(),
                       static_cast<std::int64_t>(s_.st_atim.tv_sec), static_cast<std::int64_t>(s_.st_mtim.tv_sec),
                       static_cast<std::int64_t>(s_.st_ctim.tv_sec)};
  }
  Int __getitem__(const Int& i) const { return fields()[i]; }
  Int __len__() const { return 10; }
  Iter<Int> __iter__() const { return Iter<Int>(fields()); }

  Str py_type_name() override { return "stat_result"; }
  std::string_view py_module() override { return "os"; }
  Str py_repr() override {
    const auto f = fields();
    return fmt("os.stat_result(st_mode={}, st_ino={}, st_dev={}, st_nlink={}, st_uid={}, st_gid={}, st_size={}, st_atime={}, "
               "st_mtime={}, st_ctime={})", f[0], f[1], f[2], f[3], f[4], f[5], f[6], f[7], f[8], f[9]);
  }
  Int py_len() override { return 10; }
  bool py_eq(const Any& other) override {
    const auto* s = dynamic_cast<stat_result*>(other.object());
    return s ? eq(fields(), s->fields()) : eq(Any(fields()), other);
  }
  Any py_getitem(const Any& key) override { return Any(fields()).getitem(key); }
  Iter<Any> py_iter() override { return Iter<Any>(fields()); }
  Any py_getattr(std::string_view name) override {
#define X(field) \
  if (name == #field) return field();
    PYRT_STAT_FIELDS(X)
#undef X
#define X(field, seconds, nanoseconds)     \
  if (std::string_view(#seconds).starts_with(name) && name.size() + 1 == sizeof #seconds - 1) return seconds(); \
  if (name == #nanoseconds) return nanoseconds();
    PYRT_STAT_TIMES(X)
#undef X
    return Object::py_getattr(name);
  }

 private:
  struct ::stat s_;
};
#undef PYRT_STAT_FIELDS
#undef PYRT_STAT_TIMES
inline Ref<stat_result> stat(const FsPath& path, bool follow_symlinks = true) {
  struct ::stat s{};
  const std::string name = detail::c_path(path);
  detail::check(follow_symlinks ? ::stat(name.c_str(), &s) : ::lstat(name.c_str(), &s), path);
  return make<stat_result>(s);
}
inline Ref<stat_result> lstat(const FsPath& path) { return stat(path, false); }

class uname_result final : public Object {
 public:
  Str sysname, nodename, release, version, machine;
  explicit uname_result(const ::utsname& u)
      : sysname(+u.sysname), nodename(+u.nodename), release(+u.release), version(+u.version), machine(+u.machine) {}
  VTuple<Str> fields() const { return VTuple<Str>{sysname, nodename, release, version, machine}; }
  Str __getitem__(const Int& i) const { return fields()[i]; }
  Int __len__() const { return 5; }
  Iter<Str> __iter__() const { return Iter<Str>(fields()); }

  Str py_type_name() override { return "uname_result"; }
  std::string_view py_module() override { return "posix"; }
  Str py_repr() override {
    return fmt("posix.uname_result(sysname={!r}, nodename={!r}, release={!r}, version={!r}, machine={!r})", sysname, nodename,
               release, version, machine);
  }
  Int py_len() override { return 5; }
  bool py_eq(const Any& other) override {
    const auto* u = dynamic_cast<uname_result*>(other.object());
    return u ? eq(fields(), u->fields()) : eq(Any(fields()), other);
  }
  Any py_getitem(const Any& key) override { return Any(fields()).getitem(key); }
  Iter<Any> py_iter() override { return Iter<Any>(fields()); }
  Any py_getattr(std::string_view name) override {
    if (name == "sysname") return sysname;
    if (name == "nodename") return nodename;
    if (name == "release") return release;
    if (name == "version") return version;
    if (name == "machine") return machine;
    return Object::py_getattr(name);
  }
};
inline Ref<uname_result> uname() {
  ::utsname all{};
  detail::check(::uname(&all), None);
  return make<uname_result>(all);
}

class DirEntry final : public Object {
 public:
  Str name, path;
  DirEntry(const Str& folder, const Str& name_, const Int& inode) : name(name_), path(os_path::join(folder, name_)), inode_(inode) {}
  bool is_dir(bool follow_symlinks = true) const { return is(S_IFDIR, follow_symlinks); }
  bool is_file(bool follow_symlinks = true) const { return is(S_IFREG, follow_symlinks); }
  bool is_symlink() const { return is(S_IFLNK, false); }
  Ref<stat_result> stat(bool follow_symlinks = true) const { return os::stat(path, follow_symlinks); }
  Int inode() const { return inode_; }
  Str __fspath__() const { return path; }

  Str py_type_name() override { return "DirEntry"; }
  std::string_view py_module() override { return "posix"; }
  Str py_repr() override { return fmt("<DirEntry {!r}>", name); }
  bool py_hasattr(std::string_view attribute) override {
    return attribute == "__fspath__" || attribute == "name" || attribute == "path" || Object::py_hasattr(attribute);
  }
  Any py_getattr(std::string_view attribute) override {
    if (attribute == "name") return name;
    if (attribute == "path") return path;
    return Object::py_getattr(attribute);
  }
  Any py_call_method(std::string_view method, const Args& args) override {
    const auto follow = [&] { return BoundArgs(method, args, {"follow_symlinks"}, 0).get<bool>(0, true); };
    if (method == "is_dir") return is_dir(follow());
    if (method == "is_file") return is_file(follow());
    if (method == "is_symlink") return is_symlink();
    if (method == "stat") return Any(stat(follow()));
    if (method == "inode") return inode();
    if (method == "__fspath__") return path;
    return Object::py_call_method(method, args);
  }

 private:
  bool is(mode_t kind, bool follow) const {
    struct ::stat s{};
    const std::string text = path.to_std();
    if ((follow ? ::stat(text.c_str(), &s) : ::lstat(text.c_str(), &s)) == 0) return (s.st_mode & S_IFMT) == kind;
    if (errno != ENOENT) detail::fail(path);
    return false;
  }
  Int inode_;
};
// The entries of a folder; can be read once, like Python's.
class _Scandir final : public Object {
 public:
  explicit _Scandir(const Str& folder) : folder_(folder), dir_(::opendir(detail::c_path(folder).c_str())) {
    if (!dir_) detail::fail(folder);
  }
  ~_Scandir() override { close(); }
  void close() {
    if (dir_) ::closedir(std::exchange(dir_, nullptr));
  }
  Iter<Ref<DirEntry>> __iter__() { return entries(self(this)); }
  Ref<_Scandir> __enter__() { return self(this); }
  void __exit__(const Any& = None, const Any& = None, const Any& = None) { close(); }

  Str py_type_name() override { return "ScandirIterator"; }
  std::string_view py_module() override { return "posix"; }
  Iter<Any> py_iter() override { return Iter<Any>(__iter__()); }
  Any py_enter() override { return Any(__enter__()); }
  bool py_exit(const Any&, const Any&, const Any&) override { return close(), false; }

 private:
  static Iter<Ref<DirEntry>> entries(Ref<_Scandir> all) {
    while (all->dir_) {
      const dirent* entry = ::readdir(all->dir_);
      if (!entry) {
        all->close();
        break;
      }
      const std::string_view name = static_cast<const char*>(entry->d_name);
      if (name == "." || name == "..") continue;
      auto found = make<DirEntry>(all->folder_, Str(name), Int(static_cast<std::int64_t>(entry->d_ino)));
      co_yield found;
    }
  }
  Str folder_;
  DIR* dir_;
};
inline Ref<_Scandir> scandir(const FsPath& path = ".") { return make<_Scandir>(Str(path)); }

inline void chmod(const FsPath& path, const Int& mode) {
  detail::check(::chmod(detail::c_path(path).c_str(), static_cast<mode_t>(mode.to_i64())), path);
}
inline bool access(const FsPath& path, const Int& mode) {
  return ::access(detail::c_path(path).c_str(), static_cast<int>(mode.to_i64())) == 0;
}
namespace detail {
inline void check_two(int result, const Str& from, const Str& to) {
  if (result == 0) return;
  const Int code = errno;
  raise(make_os_error(code, Str(static_cast<const char*>(std::strerror(errno))), from, None, to));
}
}  // namespace detail
inline void symlink(const FsPath& from, const FsPath& to, bool = false) {
  detail::check_two(::symlink(detail::c_path(from).c_str(), detail::c_path(to).c_str()), from, to);
}
inline void link(const FsPath& from, const FsPath& to) {
  detail::check_two(::link(detail::c_path(from).c_str(), detail::c_path(to).c_str()), from, to);
}
inline Str readlink(const FsPath& path) {
  char target[PATH_MAX];
  const auto size = ::readlink(detail::c_path(path).c_str(), target, sizeof target);
  if (size < 0) detail::fail(path);
  return Str(std::string_view(target, static_cast<std::size_t>(size)));
}
inline void truncate(const FsPath& path, const Int& length) {
  detail::check(::truncate(detail::c_path(path).c_str(), static_cast<off_t>(length.to_i64())), path);
}
inline void utime(const FsPath& path, const Any& times = None) {
  if (times.is_none()) return detail::check(::utimensat(AT_FDCWD, detail::c_path(path).c_str(), nullptr, 0), path);
  if (py::type_name(times) != "tuple" || len(times) != 2) throw_type_error("utime: 'times' must be either a tuple of two ints or None");
  timespec both[2];
  const auto fill = [](timespec& t, double seconds) {
    const double whole = std::floor(seconds);
    t.tv_sec = static_cast<time_t>(whole);
    t.tv_nsec = static_cast<long>(std::floor((seconds - whole) * 1e9));
  };
  fill(both[0], cast<double>(times[Int(0)]));
  fill(both[1], cast<double>(times[Int(1)]));
  detail::check(::utimensat(AT_FDCWD, detail::c_path(path).c_str(), both, 0), path);
}
inline Int umask(const Int& mask) { return static_cast<std::int64_t>(::umask(static_cast<mode_t>(mask.to_i64()))); }
inline Str strerror(const Int& code) { return static_cast<const char*>(std::strerror(static_cast<int>(code.to_i64()))); }
inline void kill(const Int& pid, const Int& sig) {
  detail::check(::kill(static_cast<pid_t>(pid.to_i64()), static_cast<int>(sig.to_i64())), None);
}
inline Int getppid() { return static_cast<std::int64_t>(::getppid()); }
inline Int getuid() { return static_cast<std::int64_t>(::getuid()); }
inline Int geteuid() { return static_cast<std::int64_t>(::geteuid()); }
inline Int getgid() { return static_cast<std::int64_t>(::getgid()); }
inline Tuple<double, double, double> getloadavg() {
  double load[3];
  if (::getloadavg(load, 3) != 3) throw_error<OSError>("Load averages are unobtainable");
  return {load[0], load[1], load[2]};
}
// Runs a shell command with the variables of os.environ; what wait() says about it.
inline Int system(const Str& command) {
  std::vector<std::string> settings;
  for (const Str& key : environ) settings.push_back(key.to_std() + "=" + environ[key].to_std());
  std::vector<char*> envp;
  for (std::string& s : settings) envp.push_back(s.data());
  envp.push_back(nullptr);
  std::string text = detail::c_path(command);
  char shell[] = "sh", option[] = "-c";
  char* argv[] = {shell, option, text.data(), nullptr};
  pid_t pid = 0;
  if (const int error = ::posix_spawn(&pid, "/bin/sh", nullptr, nullptr, argv, envp.data()); error != 0) {
    errno = error;
    detail::fail(None);
  }
  int status = 0;
  GilRelease free;
  while (::waitpid(pid, &status, 0) < 0 && errno == EINTR) {}
  return status;
}
inline Int waitstatus_to_exitcode(const Int& status) {
  const int s = static_cast<int>(status.to_i64());
  if (WIFEXITED(s)) return WEXITSTATUS(s);
  if (WIFSIGNALED(s)) return -WTERMSIG(s);
  throw_value_error(fmt("invalid wait status: {}", status).to_std());
}

// Files by number.
inline Int open(const FsPath& path, const Int& flags, const Int& mode = 0777) {
  const int fd = ::open(detail::c_path(path).c_str(), static_cast<int>(flags.to_i64()) | O_CLOEXEC, static_cast<mode_t>(mode.to_i64()));
  if (fd < 0) detail::fail(path);
  return fd;
}
inline Bytes read(const Int& fd, const Int& length) {
  if (length < 0) {
    errno = EINVAL;
    detail::fail(None);
  }
  std::string data(static_cast<std::size_t>(length.to_i64()), '\0');
  ssize_t size = 0;
  {
    GilRelease free;
    do size = ::read(static_cast<int>(fd.to_i64()), data.data(), data.size());
    while (size < 0 && errno == EINTR);
  }
  if (size < 0) detail::fail(None);
  data.resize(static_cast<std::size_t>(size));
  return Bytes(std::move(data));
}
template <class B>
Int write(const Int& fd, const B& data) {
  const std::string_view bytes = data.view();
  ssize_t size = 0;
  {
    GilRelease free;
    do size = ::write(static_cast<int>(fd.to_i64()), bytes.data(), bytes.size());
    while (size < 0 && errno == EINTR);
  }
  if (size < 0) detail::fail(None);
  return static_cast<std::int64_t>(size);
}
inline void close(const Int& fd) { detail::check(::close(static_cast<int>(fd.to_i64())), None); }
inline Tuple<Int, Int> pipe() {
  int fds[2];
  detail::check(::pipe2(fds, O_CLOEXEC), None);
  return {fds[0], fds[1]};
}
inline void fsync(const Int& fd) { detail::check(::fsync(static_cast<int>(fd.to_i64())), None); }
inline bool isatty(const Int& fd) { return ::isatty(static_cast<int>(fd.to_i64())) == 1; }
inline const Str devnull = "/dev/null";
inline const Int F_OK_ = F_OK, R_OK_ = R_OK, W_OK_ = W_OK, X_OK_ = X_OK;
inline const Int O_RDONLY_ = O_RDONLY, O_WRONLY_ = O_WRONLY, O_RDWR_ = O_RDWR, O_CREAT_ = O_CREAT, O_EXCL_ = O_EXCL,
                 O_TRUNC_ = O_TRUNC, O_APPEND_ = O_APPEND, O_NONBLOCK_ = O_NONBLOCK;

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
