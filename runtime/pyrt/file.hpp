// Text and binary files: what open() returns.
//
// Both read raw bytes into their own buffer; writing goes through stdio.  A
// TextFile splits and translates line ends and decodes on the way out.  The
// translator picks open(), open_binary() or, for a mode it does not know,
// open_any().  Files left open are flushed when the program ends (exit_process)
// and closed when the last reference goes.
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

// What text and binary files share: the stream, the read buffer, and changing
// between reading and writing.
class FileBase : public Object {
 public:
  Str name, mode;

  ~FileBase() override {
    if (file_) std::fclose(file_);
  }
  void close() {
    if (!file_) return;
    drop_buffer(0);
    if (std::fclose(std::exchange(file_, nullptr)) != 0) throw_os_error(None);
  }
  bool closed() const noexcept { return !file_; }
  bool seekable() { return check_open(), ::ftello(file_) >= 0; }
  bool isatty() { return check_open(), ::isatty(::fileno(file_)) == 1; }
  Int fileno() { return check_open(), ::fileno(file_); }
  void __exit__(const Any& = None, const Any& = None, const Any& = None) { close(); }

  std::string_view py_module() override { return "_io"; }
  bool py_exit(const Any&, const Any&, const Any&) override { return close(), false; }

 protected:
  FileBase(const Str& path, const Str& mode_) : name(path), mode(mode_) {}

  void open_file(bool binary) {
    const std::string flags = parse_mode(binary);
    if (name.is_none()) throw_type_error("expected str, bytes or os.PathLike object, not NoneType");
    file_ = std::fopen(name.to_std().c_str(), flags.c_str());
    if (!file_) throw_os_error(name);
    struct stat info {};
    if (::fstat(::fileno(file_), &info) == 0) {
      if (info.st_blksize > 1) block_ = info.st_blksize;
      if (S_ISDIR(info.st_mode)) {
        std::fclose(std::exchange(file_, nullptr));
        errno = EISDIR;
        throw_os_error(name);
      }
    }
    if (flags[0] == 'a') ::fseeko(file_, 0, SEEK_END);
    base_ = std::max<std::int64_t>(0, ::ftello(file_));  // -1 for pipes
  }
  std::string parse_mode(bool binary) {
    char kind = 0;
    bool plus = false, text = false, bytes = false, two = false;
    for (const char c : mode.view()) {
      bool& seen = c == '+' ? plus : c == 't' ? text : bytes;
      if (c == 'r' || c == 'w' || c == 'a' || c == 'x') {
        if (c == kind) throw_value_error(fmt("invalid mode: {!r}", mode).to_std());
        two |= std::exchange(kind, c) != 0;
      } else if ((c == '+' || c == 't' || c == 'b') && !seen) {
        seen = true;
      } else {
        throw_value_error(fmt("invalid mode: {!r}", mode).to_std());
      }
    }
    if (text && bytes) throw_value_error("can't have text and binary mode at once");
    if (two) throw_value_error("must have exactly one of create/read/write/append mode");
    if (!kind) throw_value_error("Must have exactly one of create/read/write/append mode and at most one plus");
    if (bytes != binary) throw_value_error("PyToCPP opens this file in text mode: write a binary mode as a constant");
    can_read_ = kind == 'r' || plus;
    can_write_ = kind != 'r' || plus;
    writing_ = !can_read_;
    if (binary) mode = Str(std::string(1, plus && kind == 'w' ? 'r' : kind) + (plus ? "b+" : "b"));
    std::string flags(1, kind == 'x' ? 'w' : kind);
    if (plus) flags += '+';
    if (kind == 'x') flags += 'x';
    return flags + 'e';  // not inherited by child processes
  }
  void check_open(const char* message = "I/O operation on closed file.") const {
    if (!file_) [[unlikely]] throw_value_error(message);
  }

  // -- switching between reading and writing ---------------------------------
  void switch_to_reading() {
    if (!writing_) return;
    std::fflush(file_);
    ::fseeko(file_, 0, SEEK_CUR);  // C requires a seek between writing and reading
    drop_buffer(::ftello(file_));
    writing_ = false;
  }
  void switch_to_writing() {
    if (writing_) return;
    ::fseeko(file_, position(), SEEK_SET);
    drop_buffer(position());
    writing_ = true;
  }
  void drop_buffer(std::int64_t at) {
    base_ = at;
    buffer_.clear();
    pos_ = 0;
    chunk_ = 1 << 13;
  }
  std::int64_t offset() const { return writing_ ? static_cast<std::int64_t>(::ftello(file_)) : position(); }
  void write_raw(std::string_view data) {
    if (std::fwrite(data.data(), 1, data.size(), file_) != data.size()) throw_os_error(None);
  }
  std::int64_t truncate_at(const OptInt& size) {
    switch_to_writing();
    std::fflush(file_);
    const std::int64_t length = size.is_none() ? ::ftello(file_) : (*size).to_i64();
    if (::ftruncate(::fileno(file_), length) != 0) throw_os_error(None);
    return length;
  }

  // -- raw input: buffer_[pos_...] is unread, buffer_[0] is at file offset base_
  std::int64_t position() const { return base_ + static_cast<std::int64_t>(pos_); }
  bool fill() {
    buffer_.erase(0, pos_);
    base_ += static_cast<std::int64_t>(std::exchange(pos_, 0));
    const std::size_t had = buffer_.size();
    buffer_.resize(had + chunk_);
    const std::size_t got = std::fread(buffer_.data() + had, 1, chunk_, file_);
    buffer_.resize(had + got);
    chunk_ = std::max<std::size_t>(chunk_, 1 << 16);  // small steps only right after a seek
    if (got > 0) return true;
    if (std::ferror(file_)) throw_os_error(None);
    std::clearerr(file_);  // a file that grows can be read further
    return false;
  }
  std::string take(std::size_t n) {  // the next n bytes of the buffer
    if (pos_ == 0 && n == buffer_.size()) {
      base_ += static_cast<std::int64_t>(n);
      return std::exchange(buffer_, std::string());
    }
    std::string out = buffer_.substr(pos_, n);
    pos_ += n;
    return out;
  }
  std::string take_all() {
    while (fill()) {}
    return take(buffer_.size() - pos_);
  }

  std::FILE* file_ = nullptr;
  std::string buffer_;
  std::size_t pos_ = 0;
  std::int64_t base_ = 0;
  std::size_t chunk_ = 1 << 13;
  std::int64_t block_ = 8192;   // what Python would read at a time
  bool can_read_ = false, can_write_ = false;
  bool writing_ = false;        // the last operation; the read buffer is empty then
};

class TextFile final : public FileBase {
 public:
  Str encoding;

  TextFile(const Str& path, const Str& mode_, const Str& encoding_, const Str& errors, const Str& newline)
      : FileBase(path, mode_), encoding(encoding_.is_none() ? Str("UTF-8") : encoding_), errors_(errors) {
    codec_ = find_codec(encoding);
    if (codec_ >= Codec::Utf16)
      throw_error<LookupError>(fmt("text files in {!r} are not supported by PyToCPP: read the bytes and decode them", encoding).view());
    set_newline(newline);
    open_file(false);
    if (can_read_ && !write_newline_.empty()) {
      close();
      throw_value_error("reading with this newline value is not supported by PyToCPP");
    }
  }

  // -- reading ---------------------------------------------------------------
  Str read(const OptInt& size = None) {
    start_reading();
    const std::int64_t limit = size.is_none() ? -1 : (*size).to_i64();
    const std::int64_t at = position();
    std::string text;
    if (limit < 0) {
      text = take_all();
      if (translate_) translate_line_ends(text);
    } else {
      for (std::int64_t n = 0; n < limit && take_char(text); ++n) {}
    }
    return decode(text, at);
  }
  Str readline(const OptInt& size = None) {
    start_reading();
    const std::int64_t limit = size.is_none() ? -1 : (*size).to_i64();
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
    const bool plain = write_newline_.empty() && codec_ == Codec::Utf8 && text.isascii();
    if (plain) write_raw(text.view());
    else write_raw(encode(text));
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
  Int truncate(const OptInt& size = None) {
    start_writing();
    return truncate_at(size);
  }

  // -- position and state ----------------------------------------------------
  Int tell() {
    check_open();
    return offset();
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
  bool readable() { return check_open(), can_read_; }
  bool writable() { return check_open(), can_write_; }

  Ref<TextFile> __enter__() {
    check_open();
    return self(this);
  }

  // -- the dynamic protocol --------------------------------------------------
  Str py_type_name() override { return "TextIOWrapper"; }
  Str py_repr() override { return fmt("<_io.TextIOWrapper name={!r} mode={!r} encoding={!r}>", name, mode, encoding); }
  Iter<Any> py_iter() override { return Iter<Any>(__iter__()); }
  Any py_next() override { return __next__(); }
  Any py_enter() override { return __enter__(); }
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
  void set_newline(const Str& newline) {
    if (newline.is_none()) return;
    translate_ = false;
    if (newline == "\n") cr_ends_line_ = false;
    else if (newline == "\r\n" || newline == "\r") write_newline_ = newline.to_std();
    else if (!(newline == "")) throw_error<ValueError>(fmt("illegal newline value: {}", newline).view());
  }
  void start_reading() {
    check_open();
    if (!can_read_) throw_new<UnsupportedOperation>(Str("not readable"));
    switch_to_reading();
    if (codec_ == Codec::Utf8Sig && position() == 0) {
      while (buffer_.size() < 3 && fill()) {}
      if (buffer_.starts_with(kByteOrderMark)) pos_ = 3;
    }
  }
  void start_writing() {
    check_open();
    if (!can_write_) throw_new<UnsupportedOperation>(Str("not writable"));
    switch_to_writing();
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
    if (codec_ != Codec::Latin1 && codec_ != Codec::Ascii && lead >= 0xC2) size = lead >= 0xF0 ? 4 : lead >= 0xE0 ? 3 : 2;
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
  Str decode(const std::string& raw, std::int64_t at) const {
    const Codec codec = codec_ == Codec::Utf8Sig ? Codec::Utf8 : codec_;
    if (at == 0) return decode_bytes(raw, codec, errors_);
    try {
      return decode_bytes(raw, codec, errors_);
    } catch (const Raised& e) {
      if (!e.is<UnicodeDecodeError>()) throw;
    }
    // The error counts from the start of the file.
    std::string whole(static_cast<std::size_t>(at), '\0');
    if (::pread(::fileno(file_), whole.data(), whole.size(), 0) != at) return decode_bytes(raw, codec, errors_);
    return decode_bytes(whole + raw, codec, errors_);
  }
  std::string encode(const Str& text) const {
    std::string out = encode_text(text, codec_ == Codec::Utf8Sig ? Codec::Utf8 : codec_, errors_);
    if (codec_ == Codec::Utf8Sig && ::ftello(file_) == 0) out.insert(0, kByteOrderMark);
    if (write_newline_.empty()) return out;
    std::string converted;
    for (const char c : out) c == '\n' ? converted += write_newline_ : converted += c;
    return converted;
  }

  static constexpr const char* kByteOrderMark = "\xEF\xBB\xBF";
  Codec codec_ = Codec::Utf8;
  Str errors_;
  bool translate_ = true;       // newline=None: every line end reads as \n
  bool cr_ends_line_ = true;    // a lone \r ends a line
  std::string write_newline_;   // what \n is written as, when not \n
};

// open(path, "rb"), "wb"...: io.BufferedReader, BufferedWriter and BufferedRandom,
// and io.FileIO when opened with buffering=0.
class BinaryFile final : public FileBase {
 public:
  BinaryFile(const Str& path, const Str& mode_, bool raw) : FileBase(path, mode_), raw_(raw) {
    open_file(true);
    if (raw_) std::setvbuf(file_, nullptr, _IONBF, 0);
  }

  // -- reading ---------------------------------------------------------------
  Bytes read(const OptInt& size = None) {
    start_reading("read of closed file");
    const std::int64_t n = size.is_none() ? -1 : (*size).to_i64();
    if (n < -1 && !raw_) throw_value_error("read length must be non-negative or -1");
    return Bytes(n < 0 ? take_all() : take(buffered(static_cast<std::size_t>(n))));
  }
  Bytes readall() { return read(); }
  // At most one step of the buffer, as much as is there without waiting.
  Bytes read1(const Int& size = -1) {
    if (!can_read_) unsupported("read1");
    start_reading("read of closed file");
    const std::int64_t n = size < 0 ? block_ : size.to_i64();
    if (pos_ == buffer_.size() && n > 0) fill();
    return Bytes(take(std::min(static_cast<std::size_t>(n), buffer_.size() - pos_)));
  }
  Bytes peek(const Int& = 0) {
    start_reading("peek of closed file");
    if (pos_ == buffer_.size()) fill();
    const auto step = static_cast<std::size_t>(block_ - position() % block_);
    return Bytes(buffer_.substr(pos_, step));
  }
  Bytes readline(const OptInt& size = None) {
    start_reading("readline of closed file");
    const std::int64_t limit = size.is_none() ? -1 : (*size).to_i64();
    return Bytes(take_line(limit < 0 ? std::string::npos : static_cast<std::size_t>(limit)));
  }
  List<Bytes> readlines(const OptInt& hint = None) {
    check_open(closed_text("I/O operation on closed file."));
    start_reading();
    const std::int64_t limit = hint.is_none() ? 0 : (*hint).to_i64();
    std::int64_t total = 0;
    auto lines = List<Bytes>::make();
    for (std::string line; !(line = take_line()).empty();) {
      total += static_cast<std::int64_t>(line.size());
      lines.append(Bytes(std::move(line)));
      if (limit > 0 && total >= limit) break;
    }
    return lines;
  }
  template <class B>
  Int readinto(const B& buffer) {
    ByteStore* store = detail::byte_store(buffer);
    auto* target = dynamic_cast<ByteArrayObj*>(store);
    if (!target) detail::wrong_bytes("readinto() argument must be read-write bytes-like object, not {}", buffer);
    start_reading("readinto of closed file");
    const std::string data = take(buffered(target->data.size()));
    std::memcpy(target->data.data(), data.data(), data.size());
    return data.size();
  }
  Iter<Bytes> __iter__() {
    check_open(closed_text("I/O operation on closed file."));
    return each_line(self(this));
  }
  Bytes __next__() {
    const Bytes line = readline();
    if (line.size() == 0) throw_new<StopIteration>();
    return line;
  }

  // -- writing ---------------------------------------------------------------
  template <class B>
  Int write(const B& data) {
    if (!can_write_) unsupported("write");
    const detail::ByteView bytes(data);
    check_open(closed_text("write to closed file"));
    switch_to_writing();
    write_raw(*bytes);
    return (*bytes).size();
  }
  template <class X>
  void writelines(const X& lines) {
    check_open(closed_text("I/O operation on closed file."));
    for (const auto& line : lines) write(line);
  }
  void flush() {
    check_open(closed_text(can_write_ ? "flush of closed file" : "I/O operation on closed file."));
    if (writing_ && std::fflush(file_) != 0) throw_os_error(None);
  }
  Int truncate(const OptInt& size = None) {
    if (file_ && !can_write_) unsupported("truncate");
    check_open(closed_text("truncate of closed file"));
    const std::int64_t at = offset(), length = truncate_at(size);
    ::fseeko(file_, at, SEEK_SET);
    return length;
  }

  // -- position and state ----------------------------------------------------
  Int tell() {
    check_open(closed_text("I/O operation on closed file"));
    return offset();
  }
  Int seek(const Int& to, const Int& whence = 0) {
    check_open(closed_text("seek of closed file"));
    if (whence < 0 || whence > 2) throw_value_error(fmt("whence value {} unsupported", whence).to_std());
    std::int64_t target = to.to_i64();
    if (whence == 1) target += offset();
    if (!writing_ && whence != 2 && target >= base_ && target <= base_ + static_cast<std::int64_t>(buffer_.size())) {
      pos_ = static_cast<std::size_t>(target - base_);
      return target;
    }
    if (::fseeko(file_, target, whence == 2 ? SEEK_END : SEEK_SET) != 0) throw_os_error(None);
    drop_buffer(::ftello(file_));
    return base_;
  }
  bool readable() {
    if (can_read_) check_open(closed_text("I/O operation on closed file"));
    return can_read_;
  }
  bool writable() {
    if (can_write_) check_open(closed_text("I/O operation on closed file"));
    return can_write_;
  }
  Ref<BinaryFile> __enter__() {
    check_open(closed_text("I/O operation on closed file."));
    return self(this);
  }

  // -- the dynamic protocol --------------------------------------------------
  Str py_type_name() override {
    return raw_ ? "FileIO" : !can_write_ ? "BufferedReader" : can_read_ ? "BufferedRandom" : "BufferedWriter";
  }
  Str py_repr() override {
    if (raw_) return fmt("<_io.FileIO name={!r} mode={!r} closefd=True>", name, mode);
    return fmt("<_io.{} name={!r}>", py_type_name(), name);
  }
  Iter<Any> py_iter() override { return Iter<Any>(__iter__()); }
  Any py_next() override { return __next__(); }
  Any py_enter() override { return __enter__(); }
  bool py_hasattr(std::string_view attribute) override {
    return attribute == "name" || attribute == "mode" || attribute == "closed" || Object::py_hasattr(attribute);
  }
  Any py_getattr(std::string_view attribute) override {
    if (attribute == "name") return name;
    if (attribute == "mode") return mode;
    if (attribute == "closed") return closed();
    return Object::py_getattr(attribute);
  }
  [[gnu::cold]] Any py_call_method(std::string_view method, const Args& args) override {
    const auto optional = [&](const char* parameter) { return OptInt(BoundArgs(method, args, {parameter}, 0)[0]); };
    const auto required = [&](const char* parameter) { return BoundArgs(method, args, {parameter}, 1)[0]; };
    if (method == "write") return write(required("buffer"));
    if (method == "read") return read(optional("size"));
    if (method == "read1") return read1(BoundArgs(method, args, {"size"}, 0).get<Int>(0, -1));
    if (method == "peek") return peek(BoundArgs(method, args, {"size"}, 0).get<Int>(0, 0));
    if (method == "readline") return readline(optional("size"));
    if (method == "readlines") return Any(cast<List<Any>>(readlines(optional("hint"))));
    if (method == "readinto") return readinto(required("buffer"));
    if (method == "truncate") return truncate(optional("pos"));
    if (method == "writelines") return writelines(required("lines")), Any();
    if (method == "seek") {
      const BoundArgs a("seek", args, {"target", "whence"}, 1);
      return seek(to_index(a[0]), a.get<Int>(1, 0));
    }
    BoundArgs(method, args, {}, 0);  // no arguments from here on
    if (method == "readall" && raw_) return readall();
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
  const char* closed_text(const char* message) const { return raw_ ? "I/O operation on closed file" : message; }
  [[noreturn]] void unsupported(const char* method) const {
    if (!raw_) throw_new<UnsupportedOperation>(Str(method));
    throw_new<UnsupportedOperation>(Str(can_read_ ? "File not open for writing" : "File not open for reading"));
  }
  void start_reading(const char* closed = "read of closed file") {
    if (!can_read_) unsupported("read");
    check_open(closed_text(closed));
    switch_to_reading();
  }
  // Fills the buffer up to n unread bytes; how many there are, at most n.
  std::size_t buffered(std::size_t n) {
    while (buffer_.size() - pos_ < n && fill()) {}
    return std::min(n, buffer_.size() - pos_);
  }
  // The next line with its \n, cut off after `limit` bytes; empty at the end.
  std::string take_line(std::size_t limit = std::string::npos) {
    for (std::size_t seen = 0;;) {
      const std::size_t i = buffer_.find('\n', pos_ + seen);
      if (i != std::string::npos) return take(std::min(i + 1 - pos_, limit));
      seen = buffer_.size() - pos_;
      if (seen >= limit || !fill()) return take(std::min(seen, limit));
    }
  }
  static Iter<Bytes> each_line(Ref<BinaryFile> file) {
    for (Bytes line; (line = file->readline()).size() > 0;) co_yield line;
  }

  bool raw_;
};

// `buffering` has no effect a program can see, apart from speed.
inline Ref<TextFile> open(const FsPath& file, const Str& mode = "r", const OptInt& buffering = -1,
                          const Str& encoding = None, const Str& errors = None, const Str& newline = None) {
  if (!buffering.is_none() && *buffering == 0) throw_value_error("can't have unbuffered text I/O");
  return make<TextFile>(file, mode, encoding, errors, newline);
}
inline Ref<BinaryFile> open_binary(const FsPath& file, const Str& mode, const OptInt& buffering = -1,
                                   const Str& encoding = None, const Str& errors = None, const Str& newline = None) {
  if (!encoding.is_none()) throw_value_error("binary mode doesn't take an encoding argument");
  if (!errors.is_none()) throw_value_error("binary mode doesn't take an errors argument");
  if (!newline.is_none()) throw_value_error("binary mode doesn't take a newline argument");
  return make<BinaryFile>(file, mode, !buffering.is_none() && *buffering == 0);
}
// For a mode that is only known at run time.
inline Any open_any(const FsPath& file, const Str& mode, const OptInt& buffering = -1, const Str& encoding = None,
                    const Str& errors = None, const Str& newline = None) {
  if (!mode.is_none() && mode.view().find('b') != std::string_view::npos)
    return open_binary(file, mode, buffering, encoding, errors, newline);
  return open(file, mode, buffering, encoding, errors, newline);
}

}  // namespace py
