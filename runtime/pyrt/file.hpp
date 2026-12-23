// Text files: what open() returns.
//
// A TextFile reads raw bytes into its own buffer, splits and translates line ends
// and decodes on the way out; writing goes through stdio.  Binary modes are not
// supported because the runtime has no bytes type.  Files left open are flushed
// when the program ends (exit_process) and closed when the last reference goes.
#pragma once

#include <cerrno>
#include <cstdio>
#include <cstring>
#include <sys/stat.h>
#include <unistd.h>

#include "pyrt.hpp"

namespace py {

// OSError for the current errno, as the subclass Python picks.
[[noreturn]] inline void throw_os_error(const Str& path) {
  const Int code = errno;
  const Str text = static_cast<const char*>(std::strerror(errno));
  switch (errno) {
    case ENOENT: throw_new<FileNotFoundError>(code, text, path);
    case EEXIST: throw_new<FileExistsError>(code, text, path);
    case EACCES:
    case EPERM: throw_new<PermissionError>(code, text, path);
    case EISDIR: throw_new<IsADirectoryError>(code, text, path);
    case ENOTDIR: throw_new<NotADirectoryError>(code, text, path);
    default: throw_new<OSError>(code, text, path);
  }
}

// A file name argument: a str, or anything with __fspath__() (pathlib.Path),
// also inside an Any.
struct FsPath : Str {
  FsPath(const Str& s) : Str(s) {}
  FsPath(NoneType) : Str(None) {}
  template <std::size_t N>
  FsPath(const char (&literal)[N]) : Str(literal) {}
  FsPath(const Any& x) : Str(None) {
    if (py::is_none(x)) return;
    if (x.is_str()) Str::operator=(x.as_str());
    else if (x.object() && x.object()->py_hasattr("__fspath__"))
      Str::operator=(cast<Str>(x.call_method("__fspath__")));
    else throw_type_error(("expected str, bytes or os.PathLike object, not " + type_name(x).to_std()).c_str());
  }
  template <class T>
    requires requires(const T& t) { t.__fspath__(); }
  FsPath(const Ref<T>& path) : Str(path.get() ? path->__fspath__() : Str(None)) {}
};

class UnsupportedOperation : public OSError {
 public:
  Str py_type_name() override { return "UnsupportedOperation"; }
  std::string_view py_module() override { return "io"; }
};

class TextFile final : public Object {
 public:
  Str name, mode, encoding;

  TextFile(const Str& path, const Str& mode_, const Str& encoding_, const Str& errors, const Str& newline)
      : name(path), mode(mode_), encoding(encoding_.is_none() ? Str("UTF-8") : encoding_) {
    set_codec();
    set_errors(errors);
    set_newline(newline);
    if (path.is_none()) throw_type_error("expected str, bytes or os.PathLike object, not NoneType");
    const std::string flags = parse_mode();
    file_ = std::fopen(path.to_std().c_str(), flags.c_str());
    if (!file_) throw_os_error(path);
    struct stat info {};
    if (::fstat(::fileno(file_), &info) == 0 && S_ISDIR(info.st_mode)) {
      std::fclose(std::exchange(file_, nullptr));
      errno = EISDIR;
      throw_os_error(path);
    }
    if (flags[0] == 'a') ::fseeko(file_, 0, SEEK_END);
    base_ = std::max<std::int64_t>(0, ::ftello(file_));  // -1 for pipes
  }
  ~TextFile() override {
    if (file_) std::fclose(file_);
  }

  // -- reading ---------------------------------------------------------------
  Str read(const Any& size = None) {
    start_reading();
    const std::int64_t limit = size.is_none() ? -1 : cast<Int>(size).to_i64();
    const std::int64_t at = position();
    std::string text;
    if (limit < 0) {
      while (fill()) {}
      text = buffer_.substr(pos_);
      pos_ = buffer_.size();
      if (translate_) translate_line_ends(text);
    } else {
      for (std::int64_t n = 0; n < limit && take_char(text); ++n) {}
    }
    return decode(text, at);
  }
  Str readline(const Any& size = None) {
    start_reading();
    const std::int64_t limit = size.is_none() ? -1 : cast<Int>(size).to_i64();
    const std::int64_t at = position();
    std::string line;
    if (limit < 0) {
      take_line(line);
    } else {
      for (std::int64_t n = 0; n < limit && (line.empty() || line.back() != '\n') && take_char(line); ++n) {}
    }
    return decode(line, at);
  }
  List<Str> readlines() {
    start_reading();
    auto lines = List<Str>::make();
    std::string line;
    for (std::int64_t at = position(); take_line(line); at = position()) lines.append(decode(line, at));
    return lines;
  }
  Iter<Str> __iter__() {
    start_reading();
    return each_line(self(this));
  }
  Str __next__() {
    start_reading();
    const std::int64_t at = position();
    std::string line;
    if (!take_line(line)) throw_new<StopIteration>();
    return decode(line, at);
  }

  // -- writing ---------------------------------------------------------------
  Int write(const Str& text) {
    if (text.is_none()) throw_type_error("write() argument must be str, not None");
    start_writing();
    const std::string encoded = encode(text);
    if (std::fwrite(encoded.data(), 1, encoded.size(), file_) != encoded.size()) throw_os_error(None);
    return len(text);
  }
  template <class X>
  void writelines(X&& lines) {
    start_writing();
    for (Str line : each<Str>(lines)) write(line);
  }
  void flush() {
    check_open();
    if (writing_ && std::fflush(file_) != 0) throw_os_error(None);
  }
  Int truncate(const Any& size = None) {
    start_writing();
    std::fflush(file_);
    const std::int64_t length = size.is_none() ? ::ftello(file_) : cast<Int>(size).to_i64();
    if (::ftruncate(::fileno(file_), length) != 0) throw_os_error(None);
    return length;
  }

  // -- position and state ----------------------------------------------------
  Int tell() {
    check_open();
    return writing_ ? static_cast<std::int64_t>(::ftello(file_)) : position();
  }
  Int seek(const Int& offset, const Int& whence = 0) {
    check_open();
    std::int64_t target = offset.to_i64();
    if (whence == 0) {
      if (target < 0) throw_error<ValueError>(fmt("negative seek position {}", offset).view());
    } else if (whence == 1 || whence == 2) {
      if (target != 0)
        throw_new<UnsupportedOperation>(Str(whence == 1 ? "can't do nonzero cur-relative seeks"
                                                        : "can't do nonzero end-relative seeks"));
      if (whence == 1) target = tell().to_i64();
    } else {
      throw_error<ValueError>(fmt("invalid whence ({}, should be 0, 1 or 2)", whence).view());
    }
    if (::fseeko(file_, target, whence == 2 ? SEEK_END : SEEK_SET) != 0) throw_os_error(None);
    drop_buffer(::ftello(file_));
    return base_;
  }
  void close() {
    if (!file_) return;
    buffer_.clear();
    pos_ = 0;
    if (std::fclose(std::exchange(file_, nullptr)) != 0) throw_os_error(None);
  }
  bool closed() const noexcept { return !file_; }
  bool readable() { return check_open(), can_read_; }
  bool writable() { return check_open(), can_write_; }
  bool seekable() { return check_open(), ::ftello(file_) >= 0; }
  bool isatty() { return check_open(), ::isatty(::fileno(file_)) == 1; }
  Int fileno() { return check_open(), ::fileno(file_); }

  Ref<TextFile> __enter__() {
    check_open();
    return self(this);
  }
  void __exit__(const Any& = None, const Any& = None, const Any& = None) { close(); }

  // -- the dynamic protocol --------------------------------------------------
  Str py_type_name() override { return "TextIOWrapper"; }
  std::string_view py_module() override { return "_io"; }
  Str py_repr() override { return fmt("<_io.TextIOWrapper name={!r} mode={!r} encoding={!r}>", name, mode, encoding); }
  Iter<Any> py_iter() override { return Iter<Any>(__iter__()); }
  Any py_next() override { return __next__(); }
  Any py_enter() override { return __enter__(); }
  bool py_exit(const Any&, const Any&, const Any&) override { return close(), false; }
  Any py_getattr(std::string_view attribute) override {
    if (attribute == "name") return name;
    if (attribute == "mode") return mode;
    if (attribute == "encoding") return encoding;
    if (attribute == "closed") return closed();
    return Object::py_getattr(attribute);
  }
  [[gnu::cold]] Any py_call_method(std::string_view method, const Args& args) override {
    const auto optional = [&](const char* parameter) {
      return BoundArgs(method, args, {parameter}, 0).get<Any>(0, None);
    };
    const auto required = [&](const char* parameter) {
      return BoundArgs(method, args, {parameter}, 1).get<Any>(0);
    };
    if (method == "write") {
      const Any text = required("text");
      if (!text.is<Str>()) throw_type_error(fmt("write() argument must be str, not {}", type_name(text)).view());
      return write(cast<Str>(text));
    }
    if (method == "read") return read(optional("size"));
    if (method == "readline") return readline(optional("size"));
    if (method == "truncate") return truncate(optional("size"));
    if (method == "writelines") return writelines(required("lines")), Any();
    if (method == "seek") {
      const BoundArgs a("seek", args, {"cookie", "whence"}, 1);
      return seek(a.get<Int>(0), a.get<Int>(1, 0));
    }
    BoundArgs(method, args, {}, 0);  // no arguments from here on
    if (method == "readlines") return Any(cast<List<Any>>(readlines()));
    if (method == "flush") return flush(), Any();
    if (method == "close") return close(), Any();
    if (method == "tell") return tell();
    if (method == "readable") return readable();
    if (method == "writable") return writable();
    if (method == "seekable") return seekable();
    if (method == "isatty") return isatty();
    if (method == "fileno") return fileno();
    return Object::py_call_method(method, args);
  }

 private:
  enum class Codec { Utf8, Ascii, Latin1 };
  enum class OnError { Strict, Ignore, Replace };

  // -- open() arguments ------------------------------------------------------
  void set_codec() {
    std::string key = encoding.to_std();
    for (char& c : key) c = c == '_' ? '-' : static_cast<char>(std::tolower(static_cast<unsigned char>(c)));
    if (key == "utf-8" || key == "utf8") codec_ = Codec::Utf8;
    else if (key == "ascii" || key == "us-ascii") codec_ = Codec::Ascii;
    else if (key == "latin-1" || key == "latin1" || key == "iso-8859-1") codec_ = Codec::Latin1;
    else throw_error<LookupError>(fmt("encoding {!r} is not supported by PyToCPP (use utf-8, ascii or latin-1)", encoding).view());
  }
  void set_errors(const Str& errors) {
    if (errors.is_none() || errors == "strict") on_error_ = OnError::Strict;
    else if (errors == "ignore") on_error_ = OnError::Ignore;
    else if (errors == "replace") on_error_ = OnError::Replace;
    else throw_error<LookupError>(fmt("error handler {!r} is not supported by PyToCPP", errors).view());
  }
  void set_newline(const Str& newline) {
    if (newline.is_none()) return;
    translate_ = false;
    if (newline == "\n") cr_ends_line_ = false;
    else if (newline == "\r\n" || newline == "\r") write_newline_ = newline.to_std();
    else if (!(newline == "")) throw_error<ValueError>(fmt("illegal newline value: {}", newline).view());
  }
  std::string parse_mode() {
    char kind = 0;
    bool plus = false, text = false;
    for (const char c : mode.view()) {
      if (c == 'b') throw_error<ValueError>("binary files are not supported by PyToCPP");
      if ((c == 'r' || c == 'w' || c == 'a' || c == 'x') && !kind) kind = c;
      else if (c == '+' && !plus) plus = true;
      else if (c == 't' && !text) text = true;
      else if (c == 'r' || c == 'w' || c == 'a' || c == 'x')
        throw_error<ValueError>("must have exactly one of create/read/write/append mode");
      else throw_error<ValueError>(fmt("invalid mode: {!r}", mode).view());
    }
    if (!kind) throw_error<ValueError>("Must have exactly one of create/read/write/append mode and at most one plus");
    can_read_ = kind == 'r' || plus;
    can_write_ = kind != 'r' || plus;
    if (can_read_ && !write_newline_.empty())
      throw_error<ValueError>("reading with this newline value is not supported by PyToCPP");
    writing_ = !can_read_;
    std::string flags(1, kind == 'x' ? 'w' : kind);
    if (plus) flags += '+';
    if (kind == 'x') flags += 'x';
    return flags + 'e';  // not inherited by child processes
  }

  // -- switching between reading and writing ---------------------------------
  void check_open() const {
    if (!file_) throw_error<ValueError>("I/O operation on closed file.");
  }
  void start_reading() {
    check_open();
    if (!can_read_) throw_new<UnsupportedOperation>(Str("not readable"));
    if (!writing_) return;
    std::fflush(file_);
    ::fseeko(file_, 0, SEEK_CUR);  // C requires a seek between writing and reading
    drop_buffer(::ftello(file_));
    writing_ = false;
  }
  void start_writing() {
    check_open();
    if (!can_write_) throw_new<UnsupportedOperation>(Str("not writable"));
    if (writing_) return;
    ::fseeko(file_, position(), SEEK_SET);
    drop_buffer(position());
    writing_ = true;
  }
  void drop_buffer(std::int64_t at) {
    base_ = at;
    buffer_.clear();
    pos_ = 0;
  }

  // -- raw input: buffer_[pos_...] is unread, buffer_[0] is at file offset base_
  std::int64_t position() const { return base_ + static_cast<std::int64_t>(pos_); }
  bool fill() {
    char chunk[1 << 16];
    const std::size_t got = std::fread(chunk, 1, sizeof chunk, file_);
    if (got == 0) {
      if (std::ferror(file_)) throw_os_error(None);
      std::clearerr(file_);  // a file that grows can be read further
      return false;
    }
    buffer_.erase(0, pos_);
    base_ += static_cast<std::int64_t>(pos_);
    pos_ = 0;
    buffer_.append(chunk, got);
    return true;
  }
  // Appends one character (one line end counts as one) to `out`.
  bool take_char(std::string& out) {
    if (pos_ == buffer_.size() && !fill()) return false;
    const auto lead = static_cast<unsigned char>(buffer_[pos_]);
    if (lead == '\r' && translate_) {
      if (pos_ + 1 == buffer_.size()) fill();
      pos_ += pos_ + 1 < buffer_.size() && buffer_[pos_ + 1] == '\n' ? 2 : 1;
      out += '\n';
      return true;
    }
    std::size_t size = 1;
    if (codec_ == Codec::Utf8 && lead >= 0xC2) size = lead >= 0xF0 ? 4 : lead >= 0xE0 ? 3 : 2;
    while (pos_ + size > buffer_.size() && fill()) {}
    size = std::min(size, buffer_.size() - pos_);
    out.append(buffer_, pos_, size);
    pos_ += size;
    return true;
  }
  // The next line with its line end; false at the end of the file.
  bool take_line(std::string& line) {
    line.clear();
    std::size_t seen = 0;
    while (true) {
      std::size_t i = pos_ + seen;
      while (i < buffer_.size() && buffer_[i] != '\n' && !(cr_ends_line_ && buffer_[i] == '\r')) ++i;
      seen = i - pos_;
      if (i == buffer_.size()) {
        if (fill()) continue;
        line.assign(buffer_, pos_, seen);
        pos_ += seen;
        return seen != 0;
      }
      std::size_t end = i + 1;
      if (buffer_[i] == '\r') {
        if (end == buffer_.size() && fill()) continue;  // is a \n next?
        if (end < buffer_.size() && buffer_[end] == '\n') ++end;
      }
      line.assign(buffer_, pos_, (translate_ ? i : end) - pos_);
      if (translate_) line += '\n';
      pos_ = end;
      return true;
    }
  }
  static void translate_line_ends(std::string& text) {
    std::size_t out = text.find('\r');
    if (out == std::string::npos) return;
    for (std::size_t in = out; in < text.size(); ++in) {
      if (text[in] == '\r') {
        text[out++] = '\n';
        if (in + 1 < text.size() && text[in + 1] == '\n') ++in;
      } else {
        text[out++] = text[in];
      }
    }
    text.resize(out);
  }
  static Iter<Str> each_line(Ref<TextFile> file) {
    std::string line;
    while (true) {
      file->start_reading();
      const std::int64_t at = file->position();
      if (!file->take_line(line)) co_return;
      co_yield file->decode(line, at);
    }
  }

  // -- text <-> bytes --------------------------------------------------------
  static void append_utf8(std::string& out, char32_t c) { out += Str::from_code_point(c).view(); }

  Str decode(const std::string& raw, std::int64_t at) const {
    std::size_t bad = 0;
    while (bad < raw.size() && static_cast<unsigned char>(raw[bad]) < 0x80) ++bad;
    if (bad == raw.size()) return Str(raw);
    std::string out = raw.substr(0, bad);
    for (std::size_t i = bad; i < raw.size();) {
      const auto byte = static_cast<unsigned char>(raw[i]);
      if (byte < 0x80) {
        out += raw[i++];
        continue;
      }
      if (codec_ == Codec::Latin1) {
        append_utf8(out, byte);
        ++i;
        continue;
      }
      const char* reason = "ordinal not in range(128)";
      std::size_t skip = 1;
      if (codec_ == Codec::Utf8) {
        const std::size_t size = byte >= 0xF0 ? 4 : byte >= 0xE0 ? 3 : 2;
        reason = byte < 0xC2 || byte > 0xF4 ? "invalid start byte" : nullptr;
        while (!reason && skip < size) {
          if (i + skip == raw.size()) {
            reason = "unexpected end of data";
            break;
          }
          const auto next = static_cast<unsigned char>(raw[i + skip]);
          const unsigned low = skip > 1 ? 0x80 : byte == 0xE0 ? 0xA0 : byte == 0xF0 ? 0x90 : 0x80;
          const unsigned high = skip > 1 ? 0xBF : byte == 0xED ? 0x9F : byte == 0xF4 ? 0x8F : 0xBF;
          if (next < low || next > high) {
            reason = "invalid continuation byte";
            break;
          }
          ++skip;
        }
        if (!reason) {
          out.append(raw, i, size);
          i += size;
          continue;
        }
      }
      if (on_error_ == OnError::Strict)
        throw_error<UnicodeDecodeError>(fmt("'{}' codec can't decode byte 0x{:02x} in position {}: {}",
                                            codec_ == Codec::Utf8 ? "utf-8" : "ascii", Int(byte),
                                            Int(at + static_cast<std::int64_t>(i)), reason).view());
      if (on_error_ == OnError::Replace) append_utf8(out, 0xFFFD);
      i += skip;
    }
    return Str(out);
  }

  std::string encode(const Str& text) const {
    std::string out;
    if (codec_ == Codec::Utf8 || text.view().size() == static_cast<std::size_t>(len(text).to_i64())) {
      out = text.view();
    } else {
      std::int64_t index = 0;
      for (Str c : text) {
        const std::int64_t code = ord(c).to_i64();
        if (code < (codec_ == Codec::Ascii ? 0x80 : 0x100)) out += static_cast<char>(code);
        else if (on_error_ == OnError::Replace) out += '?';
        else if (on_error_ == OnError::Strict) {
          const Str shown = code < 0x100     ? fmt("\\x{:02x}", Int(code))
                            : code < 0x10000 ? fmt("\\u{:04x}", Int(code))
                                             : fmt("\\U{:08x}", Int(code));
          throw_error<UnicodeEncodeError>(fmt("'{}' codec can't encode character '{}' in position {}: ordinal not in range({})",
                                              codec_ == Codec::Ascii ? "ascii" : "latin-1", shown, Int(index),
                                              Int(codec_ == Codec::Ascii ? 128 : 256)).view());
        }
        ++index;
      }
    }
    if (write_newline_.empty()) return out;
    std::string converted;
    for (const char c : out) c == '\n' ? converted += write_newline_ : converted += c;
    return converted;
  }

  std::FILE* file_ = nullptr;
  std::string buffer_;
  std::size_t pos_ = 0;
  std::int64_t base_ = 0;
  Codec codec_ = Codec::Utf8;
  OnError on_error_ = OnError::Strict;
  bool can_read_ = false, can_write_ = false;
  bool writing_ = false;        // the last operation; the read buffer is empty then
  bool translate_ = true;       // newline=None: every line end reads as \n
  bool cr_ends_line_ = true;    // a lone \r ends a line
  std::string write_newline_;   // what \n is written as, when not \n
};

// `buffering` has no effect a program can see, apart from speed.
inline Ref<TextFile> open(const FsPath& file, const Str& mode = "r", const Any& = None, const Str& encoding = None,
                          const Str& errors = None, const Str& newline = None) {
  return make<TextFile>(file, mode, encoding, errors, newline);
}

}  // namespace py
