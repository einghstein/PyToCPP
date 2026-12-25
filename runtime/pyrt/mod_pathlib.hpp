// Python's pathlib: PurePosixPath (PurePath is another name for it) works on the text of a
// path, Path (PosixPath) adds the file system.  Windows paths are not supported.
#pragma once

#include <algorithm>
#include <fcntl.h>
#include <pwd.h>
#include <utime.h>

#include "mod_os.hpp"

#undef st_mtime  // a <sys/stat.h> macro, and the name of a stat_result field

namespace py {
namespace pathlib {

class PurePosixPath;
class Path;
using Pure = Ref<PurePosixPath>;
using P = Ref<Path>;

// os.stat_result, the fields programs use.
class StatResult final : public Object {
 public:
  explicit StatResult(const struct ::stat& s) : s_(s) {}
  Int st_size() const { return static_cast<std::int64_t>(s_.st_size); }
  Int st_mode() const { return static_cast<std::int64_t>(s_.st_mode); }
  double st_mtime() const { return static_cast<double>(s_.st_mtim.tv_sec) + static_cast<double>(s_.st_mtim.tv_nsec) * 1e-9; }
  Str py_type_name() override { return "stat_result"; }
  std::string_view py_module() override { return "os"; }
  Any py_getattr(std::string_view name) override {
    if (name == "st_size") return st_size();
    if (name == "st_mode") return st_mode();
    if (name == "st_mtime") return st_mtime();
    return Object::py_getattr(name);
  }

 private:
  struct ::stat s_;
};

namespace detail {
using Parts = std::vector<std::string>;

struct Parsed {
  std::string root;
  Parts tail;
};
inline Parsed parse(std::string_view text) {
  Parsed out;
  const std::size_t first = text.find_first_not_of('/');
  const std::size_t slashes = first == text.npos ? text.size() : first;
  if (slashes) out.root = slashes == 2 ? "//" : "/";
  for (std::size_t at = slashes; at < text.size();) {
    const std::size_t end = std::min(text.find('/', at), text.size());
    const std::string_view part = text.substr(at, end - at);
    if (!part.empty() && part != ".") out.tail.emplace_back(part);
    at = end + 1;
  }
  return out;
}
inline std::string join(const std::string& root, const Parts& tail) {
  std::string out = root;
  for (std::size_t i = 0; i < tail.size(); ++i) out += (i ? "/" : "") + tail[i];
  return out.empty() ? "." : out;
}
// `next` appended to the unparsed path `base`, as posixpath.join does.
inline void add(std::string& base, const std::string& next) {
  if (next.starts_with('/')) base = next;
  else if (!next.empty()) base += (base.empty() || base.ends_with('/') ? "" : "/") + next;
}

inline std::u32string code_points(std::string_view text) {
  std::u32string out;
  for (std::size_t i = 0; i < text.size();) {
    const auto lead = static_cast<unsigned char>(text[i]);
    const std::size_t size = lead >= 0xF0 ? 4 : lead >= 0xE0 ? 3 : lead >= 0xC0 ? 2 : 1;
    char32_t c = size == 1 ? lead : lead & (0x7F >> size);
    for (std::size_t k = 1; k < size && i + k < text.size(); ++k) c = (c << 6) | (static_cast<unsigned char>(text[i + k]) & 0x3F);
    out += c;
    i += size;
  }
  return out;
}
// Does pattern[at] (one unit: ?, [..] or a literal) match c?  Advances `at`.
inline bool match_one(const std::u32string& pattern, std::size_t& at, char32_t c) {
  const char32_t p = pattern[at++];
  if (p == U'?') return true;
  if (p != U'[') return p == c;
  std::size_t end = at;
  if (end < pattern.size() && pattern[end] == U'!') ++end;
  if (end < pattern.size() && pattern[end] == U']') ++end;
  while (end < pattern.size() && pattern[end] != U']') ++end;
  if (end >= pattern.size()) return c == U'[';
  const bool negated = pattern[at] == U'!';
  bool found = false;
  for (std::size_t i = at + (negated ? 1 : 0); i < end;) {
    if (i + 2 < end && pattern[i + 1] == U'-') {
      found = found || (pattern[i] <= c && c <= pattern[i + 2]);
      i += 3;
    } else {
      found = found || pattern[i] == c;
      ++i;
    }
  }
  at = end + 1;
  return found != negated;
}
// fnmatch of one path component.
inline bool wildcard(std::string_view pattern_, std::string_view name_) {
  const std::u32string pattern = code_points(pattern_), name = code_points(name_);
  std::size_t p = 0, n = 0, star = std::u32string::npos, resume = 0;
  while (n < name.size()) {
    if (p < pattern.size() && pattern[p] == U'*') {
      star = ++p;
      resume = n;
      continue;
    }
    std::size_t after = p;
    if (p < pattern.size() && match_one(pattern, after, name[n])) {
      p = after;
      ++n;
    } else if (star != std::u32string::npos) {
      p = star;
      n = ++resume;
    } else {
      return false;
    }
  }
  while (p < pattern.size() && pattern[p] == U'*') ++p;
  return p == pattern.size();
}

inline bool is_dir(const std::string& path, bool follow = true) {
  struct ::stat s{};
  return (follow ? ::stat(path.c_str(), &s) : ::lstat(path.c_str(), &s)) == 0 && S_ISDIR(s.st_mode);
}
inline Parts entries(const std::string& path) {
  Parts out;
  if (DIR* dir = ::opendir(path.c_str())) {
    while (const dirent* entry = ::readdir(dir)) {
      const std::string name = static_cast<const char*>(entry->d_name);
      if (name != "." && name != "..") out.push_back(name);
    }
    ::closedir(dir);
  }
  return out;
}
inline std::string child(const std::string& base, const std::string& name) {
  return base == "." ? name : base + (base.ends_with('/') ? "" : "/") + name;
}
inline void select(const std::string& base, const Parts& pattern, std::size_t i, bool dirs_only, Parts& out) {
  if (i == pattern.size()) {
    if (!dirs_only || is_dir(base)) out.push_back(base);
    return;
  }
  const std::string& part = pattern[i];
  if (part == "**") {
    while (i + 1 < pattern.size() && pattern[i + 1] == "**") ++i;
    if (!is_dir(base)) return;
    const bool last = i + 1 == pattern.size();
    Parts pending{base};
    if (last) out.push_back(base);
    while (!pending.empty()) {
      const std::string dir = std::move(pending.back());
      pending.pop_back();
      if (!last) select(dir, pattern, i + 1, dirs_only, out);
      for (const std::string& name : entries(dir)) {
        const std::string path = child(dir, name);
        const bool walk = is_dir(path, false);
        if (walk) pending.push_back(path);
        if (last && (!dirs_only || walk)) out.push_back(path);
      }
    }
  } else if (part.find_first_of("*?[") != part.npos) {
    for (const std::string& name : entries(base)) {
      if (!wildcard(part, name)) continue;
      const std::string path = child(base, name);
      if (i + 1 < pattern.size() && !is_dir(path)) continue;
      select(path, pattern, i + 1, dirs_only, out);
    }
  } else {
    const std::string path = child(base, part);
    struct ::stat s{};
    if (i + 1 == pattern.size() ? ::lstat(path.c_str(), &s) == 0 : is_dir(path)) select(path, pattern, i + 1, dirs_only, out);
  }
}

// os.path.realpath: follows links as far as the path exists, then keeps the rest.
inline std::string realpath(const std::string& path) {
  Parts todo = parse(path).tail, done;
  std::reverse(todo.begin(), todo.end());
  int links = 0;
  while (!todo.empty()) {
    const std::string part = std::move(todo.back());
    todo.pop_back();
    if (part == "..") {
      if (!done.empty()) done.pop_back();
      continue;
    }
    done.push_back(part);
    char target[PATH_MAX];
    const ssize_t size = ::readlink(join("/", done).c_str(), target, sizeof target);
    if (size < 0 || ++links > 40) continue;
    const Parsed link = parse(std::string_view(target, static_cast<std::size_t>(size)));
    done.pop_back();
    if (!link.root.empty()) done.clear();
    todo.insert(todo.end(), link.tail.rbegin(), link.tail.rend());
  }
  return join("/", done);
}
}  // namespace detail

template <class C>
class Parents;

// The class of a.parent, a / b, ...: that of the path itself.
class PurePosixPath : public Object {
 public:
  // PurePath(), PurePath("a", "b/c", other_path)
  template <class... A>
  explicit PurePosixPath(const A&... segments) {
    std::string raw;
    (detail::add(raw, os::detail::c_path(FsPath(segments))), ...);
    assign(detail::parse(raw));
  }
  Pure build(detail::Parsed parsed) const {
    Pure out = empty();
    out->assign(std::move(parsed));
    return out;
  }

  // -- the pure part ---------------------------------------------------------
  Str __fspath__() const { return str_; }
  const std::string& text() const { return text_; }
  const detail::Parsed& parsed() const { return p_; }
  Str as_posix() const { return str_; }
  Str anchor() const { return Str(p_.root); }
  Str root() const { return Str(p_.root); }
  Str drive() const { return Str(""); }
  std::string name_() const { return p_.tail.empty() ? std::string() : p_.tail.back(); }
  Str name() const { return Str(name_()); }
  std::size_t suffix_at() const {
    const std::string name = name_();
    const std::size_t dot = name.rfind('.');
    return dot == name.npos || dot == 0 || dot + 1 == name.size() ? name.size() : dot;
  }
  Str suffix() const { return Str(name_().substr(suffix_at())); }
  Str stem() const { return Str(name_().substr(0, suffix_at())); }
  List<Str> suffixes() const {
    auto out = List<Str>::make();
    const std::string name = name_();
    if (name.ends_with('.')) return out;
    for (std::size_t dot = name.find('.', std::min(name.find_first_not_of('.'), name.size())); dot != name.npos;) {
      const std::size_t next = name.find('.', dot + 1);
      out.append(Str(name.substr(dot, next == name.npos ? next : next - dot)));
      dot = next;
    }
    return out;
  }
  VTuple<Str> parts() const {
    auto out = List<Str>::make();
    if (!p_.root.empty()) out.append(Str(p_.root));
    for (const std::string& part : p_.tail) out.append(Str(part));
    return VTuple<Str>::from(out);
  }
  Pure parent() const {
    detail::Parts tail = p_.tail;
    if (!tail.empty()) tail.pop_back();
    return build({p_.root, std::move(tail)});
  }
  Ref<Parents<PurePosixPath>> parents();
  bool is_absolute() const { return !p_.root.empty(); }
  template <class... A>
  Pure joinpath(const A&... segments) const {
    std::string raw = text_;
    (detail::add(raw, os::detail::c_path(FsPath(segments))), ...);
    return build(detail::parse(raw));
  }
  Pure with_name(const Str& name) const {
    const std::string n = os::detail::c_path(name);
    if (n.empty() || n.find('/') != n.npos || n == ".") throw_value_error(("Invalid name " + repr(name).to_std()).c_str());
    if (p_.tail.empty()) throw_value_error((repr_().to_std() + " has an empty name").c_str());
    detail::Parts tail = p_.tail;
    tail.back() = n;
    return build({p_.root, std::move(tail)});
  }
  Pure with_stem(const Str& stem) const {
    const std::string suffix = name_().substr(suffix_at());
    if (suffix.empty()) return with_name(stem);
    if (!truthy(stem)) throw_value_error((repr_().to_std() + " has a non-empty suffix").c_str());
    return with_name(Str(stem.to_std() + suffix));
  }
  Pure with_suffix(const Str& suffix) const {
    const std::string stem = name_().substr(0, suffix_at()), s = os::detail::c_path(suffix);
    if (stem.empty()) throw_value_error((repr_().to_std() + " has an empty name").c_str());
    if (!s.empty() && !(s.starts_with('.') && s.size() > 1)) throw_value_error(("Invalid suffix " + repr(suffix).to_std()).c_str());
    return with_name(Str(stem + s));
  }
  // Is `base` this path or one of its parents?
  bool under(const detail::Parsed& base) const {
    return base.root == p_.root && base.tail.size() <= p_.tail.size() &&
           std::equal(base.tail.begin(), base.tail.end(), p_.tail.begin());
  }
  template <class O>
  bool is_relative_to(const O& other) const {
    return under(detail::parse(os::detail::c_path(FsPath(other))));
  }
  template <class O>
  Pure relative_to(const O& other) const {
    const std::string text = os::detail::c_path(FsPath(other));
    const detail::Parsed base = detail::parse(text);
    if (!under(base))
      throw_value_error((repr(str_).to_std() + " is not in the subpath of " + repr(Str(detail::join(base.root, base.tail))).to_std()).c_str());
    return build({"", detail::Parts(p_.tail.begin() + static_cast<std::ptrdiff_t>(base.tail.size()), p_.tail.end())});
  }
  template <class O>
  bool match(const O& pattern) const {
    const detail::Parsed want = detail::parse(os::detail::c_path(FsPath(pattern)));
    const auto all = [](const detail::Parsed& p) {
      detail::Parts out = p.tail;
      if (!p.root.empty()) out.insert(out.begin(), p.root);
      return out;
    };
    const detail::Parts have = all(p_), need = all(want);
    if (need.empty()) throw_value_error("empty pattern");
    if (have.size() < need.size() || (have.size() > need.size() && !want.root.empty())) return false;
    for (std::size_t i = 1; i <= need.size(); ++i) {
      const std::string &part = have[have.size() - i], &glob = need[need.size() - i];
      const bool is_root = part.starts_with('/');
      if (is_root ? part != glob : !detail::wildcard(glob, part)) return false;
    }
    return true;
  }

  // -- the dynamic protocol --------------------------------------------------
  virtual const char* class_name() const { return "PurePosixPath"; }
  Str repr_() const { return Str(class_name() + ("(" + repr(str_).to_std() + ")")); }
  Str py_type_name() override { return class_name(); }
  Ref<Object> py_copy(CopyMemo*) override { return Ref<Object>(this); }  // it cannot change
  std::string_view py_module() override { return "pathlib._local"; }
  Str py_str() override { return str_; }
  Str py_repr() override { return repr_(); }
  Int py_hash() override { return py::hash(str_); }
  bool py_eq(const Any& other) override {
    const auto* path = dynamic_cast<PurePosixPath*>(other.object());
    return path && path->text_ == text_;
  }
  bool py_lt(const Any& other) override { return dynamic_cast<PurePosixPath*>(other.object()) ? compare(other) < 0 : Object::py_lt(other); }
  bool py_le(const Any& other) override { return dynamic_cast<PurePosixPath*>(other.object()) ? compare(other) <= 0 : Object::py_le(other); }
  bool py_gt(const Any& other) override { return dynamic_cast<PurePosixPath*>(other.object()) ? compare(other) > 0 : Object::py_gt(other); }
  bool py_ge(const Any& other) override { return dynamic_cast<PurePosixPath*>(other.object()) ? compare(other) >= 0 : Object::py_ge(other); }
  [[gnu::cold]] bool py_binop(BinOp op, const Any& other, bool reflected, Any& result) override {
    if (op != BinOp::TrueDiv || !(other.is_str() || dynamic_cast<PurePosixPath*>(other.object()))) return false;
    const std::string that = os::detail::c_path(FsPath(other));
    std::string raw = reflected ? that : text_;
    detail::add(raw, reflected ? text_ : that);
    result = Any(build(detail::parse(raw)));
    return true;
  }
  Any py_getattr(std::string_view attribute) override {
    if (attribute == "name") return name();
    if (attribute == "stem") return stem();
    if (attribute == "suffix") return suffix();
    if (attribute == "suffixes") return Any(suffixes());
    if (attribute == "parts") return Any(parts());
    if (attribute == "parent") return Any(parent());
    if (attribute == "anchor" || attribute == "root") return anchor();
    if (attribute == "drive") return drive();
    if (attribute == "parents") return all_parents();
    return Object::py_getattr(attribute);
  }
  virtual Any all_parents();
  [[gnu::cold]] Any py_call_method(std::string_view method, const Args& args) override {
    const auto one = [&](const char* parameter) { return BoundArgs(method, args, {parameter}, 1).get<Any>(0); };
    if (method == "with_name") return Any(with_name(cast<Str>(one("name"))));
    if (method == "with_stem") return Any(with_stem(cast<Str>(one("stem"))));
    if (method == "with_suffix") return Any(with_suffix(cast<Str>(one("suffix"))));
    if (method == "relative_to") return Any(relative_to(one("other")));
    if (method == "is_relative_to") return is_relative_to(one("other"));
    if (method == "match") return match(one("path_pattern"));
    if (method == "joinpath") {
      Pure out = build(p_);
      for (const Any& segment : args.pos) out = out->joinpath(segment);
      return Any(out);
    }
    if (method == "is_absolute" || method == "as_posix" || method == "__fspath__") {
      BoundArgs(method, args, {}, 0);
      return method == "is_absolute" ? Any(is_absolute()) : Any(str_);
    }
    return Object::py_call_method(method, args);
  }
  bool py_hasattr(std::string_view name) override { return name == "__fspath__" || Object::py_hasattr(name); }

 protected:
  virtual Pure empty() const { return Pure(new PurePosixPath()); }
  void assign(detail::Parsed parsed) {
    p_ = std::move(parsed);
    text_ = detail::join(p_.root, p_.tail);
    str_ = Str(text_);
  }
  // CPython compares str(path).split('/').
  int compare(const Any& other) const {
    const auto split = [](std::string_view text) {
      std::vector<std::string_view> out;
      for (std::size_t at = 0; at <= text.size();) {
        const std::size_t end = std::min(text.find('/', at), text.size());
        out.push_back(text.substr(at, end - at));
        at = end + 1;
      }
      return out;
    };
    const auto a = split(text_), b = split(dynamic_cast<PurePosixPath*>(other.object())->text_);
    return a < b ? -1 : b < a ? 1 : 0;
  }
  detail::Parsed p_;
  std::string text_;  // str(self)
  Str str_;
};

class Path final : public PurePosixPath {
 public:
  using PurePosixPath::PurePosixPath;
  static P from(const std::string& text) { return P(new Path(Str(text))); }

  // -- the pure part gives this class ----------------------------------------
  P parent() const { return mine(PurePosixPath::parent()); }
  Ref<Parents<Path>> parents();
  template <class... A>
  P joinpath(const A&... segments) const { return mine(PurePosixPath::joinpath(segments...)); }
  P with_name(const Str& name) const { return mine(PurePosixPath::with_name(name)); }
  P with_stem(const Str& stem) const { return mine(PurePosixPath::with_stem(stem)); }
  P with_suffix(const Str& suffix) const { return mine(PurePosixPath::with_suffix(suffix)); }
  template <class O>
  P relative_to(const O& other) const { return mine(PurePosixPath::relative_to(other)); }

  // -- the file system -------------------------------------------------------
  bool exists() const { return os_path::exists(str_); }
  bool is_file() const { return os_path::isfile(str_); }
  bool is_dir() const { return os_path::isdir(str_); }
  bool is_symlink() const {
    struct ::stat s{};
    return ::lstat(text_.c_str(), &s) == 0 && S_ISLNK(s.st_mode);
  }
  Ref<StatResult> stat() const {
    struct ::stat s{};
    if (::stat(text_.c_str(), &s) != 0) throw_os_error(str_);
    return Ref<StatResult>(new StatResult(s));
  }
  void mkdir(const Int& mode = 0777, bool parents = false, bool exist_ok = false) const {
    if (::mkdir(text_.c_str(), static_cast<mode_t>(mode.to_i64())) == 0) return;
    const int error = errno;
    if (error == ENOENT) {
      if (parents && !p_.tail.empty()) {
        parent()->mkdir(0777, true, true);
        return mkdir(mode, false, exist_ok);
      }
    } else if (exist_ok && os_path::isdir(str_)) {
      return;
    }
    errno = error;
    throw_os_error(str_);
  }
  void rmdir() const { os::rmdir(str_); }
  void unlink(bool missing_ok = false) const {
    if (::unlink(text_.c_str()) != 0 && !(missing_ok && errno == ENOENT)) throw_os_error(str_);
  }
  template <class T>
  P rename(const T& target) const {
    const FsPath to(target);
    os::rename(str_, to);
    return from(to.to_std());
  }
  template <class T>
  P replace(const T& target) const {
    return rename(target);
  }
  void touch(const Int& mode = 0666, bool exist_ok = true) const {
    if (exist_ok && ::utime(text_.c_str(), nullptr) == 0) return;
    const int fd = ::open(text_.c_str(), O_CREAT | O_WRONLY | O_CLOEXEC | (exist_ok ? 0 : O_EXCL),
                          static_cast<mode_t>(mode.to_i64()));
    if (fd < 0) throw_os_error(str_);
    ::close(fd);
  }
  Iter<P> iterdir() const {
    std::vector<P> found;
    for (const Str& name : os::listdir(str_)) found.push_back(from(detail::child(text_, name.to_std())));
    return each_of(std::move(found));
  }
  template <class T>
  Iter<P> glob(const T& pattern) const {
    const std::string raw = os::detail::c_path(FsPath(pattern));
    const detail::Parsed want = detail::parse(raw);
    if (!want.root.empty()) throw_error<NotImplementedError>("Non-relative patterns are unsupported");
    if (want.tail.empty()) throw_value_error("Unacceptable pattern: PosixPath('.')");
    return run_glob(want.tail, raw.ends_with('/'));
  }
  template <class T>
  Iter<P> rglob(const T& pattern) const {
    std::string raw = "**";
    const std::string rest = os::detail::c_path(FsPath(pattern));
    if (rest.starts_with('/')) throw_error<NotImplementedError>("Non-relative patterns are unsupported");
    detail::add(raw, rest);
    return glob(Str(raw));
  }
  Ref<TextFile> open(const Str& mode = "r", const Int& buffering = -1, const Str& encoding = None,
                     const Str& errors = None, const Str& newline = None) const {
    return py::open(str_, mode, buffering, encoding, errors, newline);
  }
  Ref<BinaryFile> open_binary(const Str& mode, const Int& buffering = -1, const Str& encoding = None,
                              const Str& errors = None, const Str& newline = None) const {
    return py::open_binary(str_, mode, buffering, encoding, errors, newline);
  }
  Any open_any(const Str& mode, const Int& buffering = -1, const Str& encoding = None, const Str& errors = None,
               const Str& newline = None) const {
    return py::open_any(str_, mode, buffering, encoding, errors, newline);
  }
  Bytes read_bytes() const {
    return py::open_binary(str_, "rb")->read();
  }
  template <class T>
  Int write_bytes(const T& data) const {
    const py::detail::ByteView bytes(data, "memoryview: a bytes-like object is required, not '{}'");
    const Ref<BinaryFile> file = py::open_binary(str_, "wb");
    const Int written = file->write(data);
    file->close();
    return written;
  }
  Str read_text(const Str& encoding = None, const Str& errors = None, const Str& newline = None) const {
    const Ref<TextFile> file = py::open(str_, "r", None, encoding, errors, newline);
    return file->read();
  }
  Int write_text(const Str& data, const Str& encoding = None, const Str& errors = None, const Str& newline = None) const {
    if (data.is_none()) throw_type_error("data must be str, not NoneType");
    const Ref<TextFile> file = py::open(str_, "w", None, encoding, errors, newline);
    const Int written = file->write(data);
    file->close();
    return written;
  }
  P absolute() const {
    if (is_absolute()) return mine(build(p_));
    detail::Parts tail = detail::parse(os::getcwd().to_std()).tail;
    tail.insert(tail.end(), p_.tail.begin(), p_.tail.end());
    return mine(build({"/", std::move(tail)}));
  }
  P resolve() const {
    return from(detail::realpath(absolute()->text()));
  }
  P expanduser() const {
    if (!p_.root.empty() || p_.tail.empty() || !p_.tail[0].starts_with('~')) return mine(build(p_));
    const std::string user = p_.tail[0].substr(1);
    const char* home = user.empty() ? std::getenv("HOME") : nullptr;
    if (!home) {
      const passwd* entry = user.empty() ? ::getpwuid(::getuid()) : ::getpwnam(user.c_str());
      if (!entry) throw_error<RuntimeError>("Could not determine home directory.");
      home = entry->pw_dir;
    }
    detail::Parsed out = detail::parse(home);
    out.tail.insert(out.tail.end(), p_.tail.begin() + 1, p_.tail.end());
    return mine(build(std::move(out)));
  }
  static P cwd() { return from(os::getcwd().to_std()); }
  static P home() { return from("~")->expanduser(); }

  // -- the dynamic protocol --------------------------------------------------
  const char* class_name() const override { return "PosixPath"; }
  [[gnu::cold]] Any py_call_method(std::string_view method, const Args& args) override {
    const auto one = [&](const char* parameter) { return BoundArgs(method, args, {parameter}, 1).get<Any>(0); };
    if (method == "rename") return Any(rename(one("target")));
    if (method == "replace") return Any(replace(one("target")));
    if (method == "glob") return Any(glob(one("pattern")));
    if (method == "rglob") return Any(rglob(one("pattern")));
    if (method == "write_text") {
      const BoundArgs a(method, args, {"data", "encoding", "errors", "newline"}, 1);
      return write_text(a.get<Str>(0), a.get<Str>(1, None), a.get<Str>(2, None), a.get<Str>(3, None));
    }
    if (method == "read_text") {
      const BoundArgs a(method, args, {"encoding", "errors", "newline"}, 0);
      return read_text(a.get<Str>(0, None), a.get<Str>(1, None), a.get<Str>(2, None));
    }
    if (method == "touch") {
      const BoundArgs a(method, args, {"mode", "exist_ok"}, 0);
      return touch(a.get<Int>(0, 0666), a.get<bool>(1, true)), Any();
    }
    if (method == "mkdir") {
      const BoundArgs a(method, args, {"mode", "parents", "exist_ok"}, 0);
      mkdir(a.get<Int>(0, 0777), a.get<bool>(1, false), a.get<bool>(2, false));
      return Any();
    }
    if (method == "unlink") return unlink(BoundArgs(method, args, {"missing_ok"}, 0).get<bool>(0, false)), Any();
    if (method == "open") {
      const BoundArgs a(method, args, {"mode", "buffering", "encoding", "errors", "newline"}, 0);
      return open_any(a.get<Str>(0, "r"), a.get<Int>(1, -1), a.get<Str>(2, None), a.get<Str>(3, None), a.get<Str>(4, None));
    }
    if (method == "write_bytes") return write_bytes(one("data"));
    static constexpr std::string_view plain[] = {"exists", "is_file", "is_dir", "is_symlink", "stat", "rmdir", "iterdir", "read_bytes", "resolve", "absolute", "expanduser"};
    if (std::ranges::find(plain, method) == std::end(plain)) return PurePosixPath::py_call_method(method, args);
    BoundArgs(method, args, {}, 0);
    if (method == "exists") return exists();
    if (method == "is_file") return is_file();
    if (method == "is_dir") return is_dir();
    if (method == "is_symlink") return is_symlink();
    if (method == "stat") return Any(stat());
    if (method == "rmdir") return rmdir(), Any();
    if (method == "iterdir") return Any(iterdir());
    if (method == "read_bytes") return read_bytes();
    if (method == "resolve") return Any(resolve());
    if (method == "absolute") return Any(absolute());
    if (method == "expanduser") return Any(expanduser());
    return Any();
  }

 protected:
  Pure empty() const override { return Pure(new Path()); }
  Any all_parents() override;

 private:
  static P mine(const Pure& path) { return P(static_cast<Path*>(path.get())); }
  static Iter<P> each_of(std::vector<P> paths) {
    for (P& path : paths) co_yield std::move(path);
  }
  Iter<P> run_glob(const detail::Parts& pattern, bool dirs_only) const {
    detail::Parts results;
    detail::select(text_, pattern, 0, dirs_only, results);
    std::vector<P> found;
    for (const std::string& path : results) found.push_back(from(path));
    return each_of(std::move(found));
  }
};

// Path.parents: a lazy sequence.
template <class C>
class Parents final : public Object {
 public:
  using P = Ref<C>;
  explicit Parents(P path) : path_(std::move(path)) {}
  Int __len__() const { return static_cast<std::int64_t>(path_->parsed().tail.size()); }
  P __getitem__(const Int& index) const {
    const std::int64_t size = __len__().to_i64();
    std::int64_t i = index.to_i64();
    if (i < 0) i += size;
    if (i < 0 || i >= size) throw_index_error(index.to_i64() >= size ? "tuple index out of range" : "index out of range");
    const detail::Parts& tail = path_->parsed().tail;
    const auto end = tail.begin() + static_cast<std::ptrdiff_t>(size - i - 1);
    return P(static_cast<C*>(path_->build({path_->parsed().root, detail::Parts(tail.begin(), end)}).get()));
  }
  Iter<P> __iter__() { return each_parent(self(this)); }

  Str py_type_name() override { return "_PathParents"; }
  std::string_view py_module() override { return "pathlib._local"; }
  Str py_repr() override { return Str("<" + path_->py_type_name().to_std() + ".parents>"); }
  Int py_len() override { return __len__(); }
  Any py_getitem(const Any& key) override { return Any(__getitem__(cast<Int>(key))); }
  Iter<Any> py_iter() override { return Iter<Any>(__iter__()); }

 private:
  static Iter<P> each_parent(Ref<Parents> parents) {
    for (std::int64_t i = 0, n = parents->__len__().to_i64(); i < n; ++i) co_yield parents->__getitem__(Int(i));
  }
  P path_;
};

inline Ref<Parents<PurePosixPath>> PurePosixPath::parents() { return Ref<Parents<PurePosixPath>>(new Parents<PurePosixPath>(self(this))); }
inline Ref<Parents<Path>> Path::parents() { return Ref<Parents<Path>>(new Parents<Path>(self(this))); }
inline Any PurePosixPath::all_parents() { return Any(parents()); }
inline Any Path::all_parents() { return Any(parents()); }

// Path(a, b, ...) and Path(*segments).
template <class... A>
P path(const A&... segments) {
  return make<Path>(segments...);
}
template <class Segments>
P path_star(const Segments& segments) {
  P out = make<Path>();
  for (const auto& segment : segments) out = out->joinpath(segment);
  return out;
}
template <class... A>
Pure pure_path(const A&... segments) {
  return make<PurePosixPath>(segments...);
}
template <class Segments>
Pure pure_path_star(const Segments& segments) {
  Pure out = make<PurePosixPath>();
  for (const auto& segment : segments) out = out->joinpath(segment);
  return out;
}

}  // namespace pathlib

// `path / other` and `str / path`; the class is that of the left path.
template <std::derived_from<pathlib::PurePosixPath> C, class S>
Ref<C> truediv(const Ref<C>& a, const S& b) {
  return a->joinpath(b);
}
template <class S, std::derived_from<pathlib::PurePosixPath> C>
  requires(!requires(const S& a) { a->parsed(); })
Ref<C> truediv(const S& a, const Ref<C>& b) {
  std::string raw = os::detail::c_path(FsPath(a));
  pathlib::detail::add(raw, b->text());
  return Ref<C>(static_cast<C*>(b->build(pathlib::detail::parse(raw)).get()));
}

}  // namespace py
