// Python's io.StringIO and io.BytesIO: files that live in memory.
// Real files are in file.hpp.  The text is kept as UTF-8; positions that a program
// sees (tell, seek, truncate) count characters.
#pragma once

#include "file.hpp"

namespace py {
namespace io {

using UnsupportedOperation = py::UnsupportedOperation;
inline const Int SEEK_SET_ = 0, SEEK_CUR_ = 1, SEEK_END_ = 2, DEFAULT_BUFFER_SIZE = 8192;

// What both have in common.  Self is StringIO or BytesIO, Text is Str or Bytes.
template <class Self, class Text>
class MemoryFile : public Object {
 public:
  void close() {
    closed_ = true;
    data_.clear();
  }
  bool closed() const noexcept { return closed_; }
  void flush() { check(); }
  bool readable() { return check(), true; }
  bool writable() { return check(), true; }
  bool seekable() { return check(), true; }
  bool isatty() { return check(), false; }
  Int fileno() { throw_new<UnsupportedOperation>(Str("fileno")); }
  Text getvalue() const { return check(), Text(std::string_view(data_)); }

  Iter<Text> __iter__() {
    check();
    return each_line(Ref<Self>(me()));
  }
  Text __next__() {
    const Text line = me()->readline();
    if (line.view().empty()) throw_new<StopIteration>();
    return line;
  }
  List<Text> readlines(const OptInt& hint = None) {
    check();
    const std::int64_t limit = hint.is_none() ? 0 : (*hint).to_i64();
    std::int64_t total = 0;
    auto lines = List<Text>::make();
    for (Text line; !(line = me()->readline()).view().empty();) {
      total += line.size();
      lines.append(line);
      if (limit > 0 && total >= limit) break;
    }
    return lines;
  }
  template <class X>
  void writelines(const X& lines) {
    check();
    for (const auto& line : lines) me()->write(line);
  }
  Ref<Self> __enter__() { return check(), Ref<Self>(me()); }
  void __exit__(const Any& = None, const Any& = None, const Any& = None) { close(); }

  std::string_view py_module() override { return "_io"; }
  Iter<Any> py_iter() override { return Iter<Any>(__iter__()); }
  Any py_next() override { return __next__(); }
  Any py_enter() override { return __enter__(); }
  bool py_exit(const Any&, const Any&, const Any&) override { return close(), false; }
  bool py_hasattr(std::string_view attribute) override { return attribute == "closed" || Object::py_hasattr(attribute); }
  Any py_getattr(std::string_view attribute) override {
    return attribute == "closed" ? Any(closed_) : Object::py_getattr(attribute);
  }
  [[gnu::cold]] Any py_call_method(std::string_view method, const Args& args) override {
    const auto optional = [&](const char* parameter) { return OptInt(BoundArgs(method, args, {parameter}, 0)[0]); };
    const auto required = [&](const char* parameter) { return BoundArgs(method, args, {parameter}, 1)[0]; };
    if (method == "write") return me()->write(required("s"));
    if (method == "read" || method == "read1") return me()->read(optional("size"));
    if (method == "readline") return me()->readline(optional("size"));
    if (method == "readlines") return Any(cast<List<Any>>(readlines(optional("hint"))));
    if (method == "truncate") return me()->truncate(optional("size"));
    if (method == "writelines") return writelines(required("lines")), Any();
    if constexpr (requires(Self& f, const Any& b) { f.readinto(b); })
      if (method == "readinto") return me()->readinto(required("buffer"));
    if (method == "seek") {
      const BoundArgs a("seek", args, {"pos", "whence"}, 1);
      return me()->seek(to_index(a[0]), a.get<Int>(1, 0));
    }
    BoundArgs(method, args, {}, 0);  // no arguments from here on
    if (method == "getvalue") return getvalue();
    if (method == "flush") return flush(), Any();
    if (method == "close") return close(), Any();
    if (method == "tell") return me()->tell();
    if (method == "readable" || method == "writable" || method == "seekable") return readable();
    if (method == "isatty") return isatty();
    if (method == "fileno") return fileno();
    return Object::py_call_method(method, args);
  }

 protected:
  Self* me() noexcept { return static_cast<Self*>(this); }
  void check() const {
    if (closed_) [[unlikely]] throw_value_error(Self::kClosed);
  }
  static Iter<Text> each_line(Ref<Self> file) {
    for (Text line; !(line = file->readline()).view().empty();) co_yield line;
  }

  std::string data_;
  bool closed_ = false;
};

class StringIO final : public MemoryFile<StringIO, Str> {
 public:
  static constexpr const char* kClosed = "I/O operation on closed file";

  explicit StringIO(const Str& initial_value = "", const Str& newline = "\n") {
    if (newline.is_none()) ends_ = Ends::Translate;
    else if (newline == "") ends_ = Ends::Any;
    else if (newline == "\n") ends_ = Ends::Newline;
    else if (newline == "\r\n" || newline == "\r") ends_ = Ends::Other, end_ = newline.to_std();
    else throw_value_error(fmt("illegal newline value: {!r}", newline).view());
    if (!initial_value.is_none()) write(initial_value);
    at_ = 0;
  }

  Str read(const OptInt& size = None) {
    check();
    if (beyond_) return "";
    const std::size_t from = at_;
    at_ = size.is_none() || *size < 0 ? data_.size() : forward(at_, (*size).to_i64());
    return Str(std::string_view(data_).substr(from, at_ - from));
  }
  Str readline(const OptInt& size = None) {
    check();
    if (beyond_) return "";
    std::size_t stop = line_end();
    if (!size.is_none() && *size >= 0) stop = std::min(stop, forward(at_, (*size).to_i64()));
    const std::size_t from = std::exchange(at_, stop);
    return Str(std::string_view(data_).substr(from, stop - from));
  }
  Int write(const Str& text) {
    check();
    if (text.is_none()) throw_type_error("string argument expected, got 'NoneType'");
    if (text.view().empty()) return 0;
    if (beyond_) {  // a gap after seek()
      data_.append(static_cast<std::size_t>(std::exchange(beyond_, 0)), '\0');
      at_ = data_.size();
    }
    if (ends_ == Ends::Newline || ends_ == Ends::Any) put(text.view(), text.size());
    else put_translated(text);
    return text.size();
  }
  template <std::same_as<Any> A>
  Int write(const A& text) {
    if (!text.template is<Str>()) throw_type_error(fmt("string argument expected, got '{}'", type_name(text)).view());
    return write(cast<Str>(text));
  }
  Int tell() { return check(), characters(0, at_) + beyond_; }
  Int seek(const Int& pos, const Int& whence = 0) {
    check();
    if (whence < 0 || whence > 2) throw_value_error(fmt("Invalid whence ({}, should be 0, 1 or 2)", whence).view());
    if (pos < 0 && whence == 0) throw_value_error(fmt("Negative seek position {}", pos).view());
    if (whence != 0 && pos != 0) throw_error<OSError>("Can't do nonzero cur-relative seeks");
    if (whence == 1) return tell();
    beyond_ = 0;
    if (whence == 2) return at_ = data_.size(), tell();
    const std::int64_t wanted = pos.to_i64(), length = characters(0, data_.size());
    at_ = forward(0, wanted);
    beyond_ = std::max<std::int64_t>(0, wanted - length);
    return pos;
  }
  Int truncate(const OptInt& size = None) {
    check();
    const Int length = size.is_none() ? tell() : *size;
    if (length < 0) throw_value_error(fmt("Negative size value {}", length).view());
    const std::int64_t position = tell().to_i64();
    data_.resize(forward(0, length.to_i64()));
    seek(position);
    return length;
  }

  Str py_type_name() override { return "StringIO"; }

 private:
  enum class Ends { Newline, Any, Translate, Other };

  static bool starts_character(char c) noexcept { return (static_cast<unsigned char>(c) & 0xC0) != 0x80; }
  std::int64_t characters(std::size_t from, std::size_t to) const {
    return std::count_if(data_.begin() + static_cast<std::ptrdiff_t>(from), data_.begin() + static_cast<std::ptrdiff_t>(to),
                         starts_character);
  }
  // The place n characters after `from`, at most the end.
  std::size_t forward(std::size_t from, std::int64_t n) const {
    while (n > 0 && from < data_.size()) {
      do ++from;
      while (from < data_.size() && !starts_character(data_[from]));
      --n;
    }
    return from;
  }
  std::size_t line_end() const {
    if (ends_ == Ends::Other) {
      const std::size_t i = data_.find(end_, at_);
      return i == std::string::npos ? data_.size() : i + end_.size();
    }
    const std::size_t i = ends_ == Ends::Any ? data_.find_first_of("\r\n", at_) : data_.find('\n', at_);
    if (i == std::string::npos) return data_.size();
    return i + (data_[i] == '\r' && i + 1 < data_.size() && data_[i + 1] == '\n' ? 2 : 1);
  }
  void put(std::string_view text, std::int64_t length) {
    if (at_ == data_.size()) data_.append(text);
    else data_.replace(at_, forward(at_, length) - at_, text);
    at_ += text.size();
  }
  void put_translated(const Str& text) {
    std::string out;
    const std::string_view in = text.view();
    for (std::size_t i = 0; i < in.size(); ++i) {
      if (ends_ == Ends::Other) {
        if (in[i] == '\n') out += end_;
        else out += in[i];
      } else if (in[i] == '\r') {
        out += '\n';
        if (i + 1 < in.size() && in[i + 1] == '\n') ++i;
      } else {
        out += in[i];
      }
    }
    put(out, Str(out).size());
  }

  std::size_t at_ = 0;        // in bytes
  std::int64_t beyond_ = 0;   // characters after the end, when seek() went there
  Ends ends_ = Ends::Newline;
  std::string end_;
};

class BytesIO final : public MemoryFile<BytesIO, Bytes> {
 public:
  static constexpr const char* kClosed = "I/O operation on closed file.";

  BytesIO() = default;
  template <class B>
  explicit BytesIO(const B& initial_bytes) {
    if (!is_none(initial_bytes)) data_ = *detail::ByteView(initial_bytes);
  }

  Bytes read(const OptInt& size = None) {
    check();
    return take(size.is_none() || *size < 0 ? left() : std::min(left(), static_cast<std::size_t>((*size).to_i64())));
  }
  Bytes read1(const OptInt& size = None) { return read(size); }
  Bytes readline(const OptInt& size = None) {
    check();
    if (!left()) return take(0);
    const std::size_t i = data_.find('\n', at_);
    std::size_t count = i == std::string::npos ? left() : i + 1 - at_;
    if (!size.is_none() && *size >= 0) count = std::min(count, static_cast<std::size_t>((*size).to_i64()));
    return take(count);
  }
  template <class B>
  Int readinto(const B& buffer) {
    check();
    auto* target = dynamic_cast<ByteArrayObj*>(detail::byte_store(buffer));
    if (!target) detail::wrong_bytes("readinto() argument must be read-write bytes-like object, not {}", buffer);
    const std::size_t count = std::min(left(), target->data.size());
    std::memcpy(target->data.data(), data_.data() + std::min(at_, data_.size()), count);
    at_ += count;
    return count;
  }
  template <class B>
  Int write(const B& bytes) {
    check();
    const detail::ByteView view(bytes);
    if ((*view).empty()) return 0;
    if (at_ > data_.size()) data_.resize(at_, '\0');
    if (at_ == data_.size()) data_.append(*view);
    else data_.replace(at_, std::min((*view).size(), data_.size() - at_), *view);
    at_ += (*view).size();
    return (*view).size();
  }
  Int tell() { return check(), at_; }
  Int seek(const Int& pos, const Int& whence = 0) {
    check();
    if (whence < 0 || whence > 2) throw_value_error(fmt("invalid whence ({}, should be 0, 1 or 2)", whence).view());
    if (pos < 0 && whence == 0) throw_value_error(fmt("negative seek value {}", pos).view());
    const Int from = whence == 0 ? Int(0) : whence == 1 ? Int(at_) : Int(data_.size());
    at_ = static_cast<std::size_t>(std::max<std::int64_t>(0, (from + pos).to_i64()));
    return at_;
  }
  Int truncate(const OptInt& size = None) {
    check();
    const Int length = size.is_none() ? Int(at_) : *size;
    if (length < 0) throw_value_error(fmt("negative size value {}", length).view());
    if (length < data_.size()) data_.resize(static_cast<std::size_t>(length.to_i64()));
    return length;
  }

  Str py_type_name() override { return "BytesIO"; }

 private:
  std::size_t left() const noexcept { return at_ < data_.size() ? data_.size() - at_ : 0; }
  Bytes take(std::size_t count) {
    Bytes out(count ? std::string_view(data_).substr(at_, count) : std::string_view());
    at_ += count;
    return out;
  }

  std::size_t at_ = 0;
};

}  // namespace io
}  // namespace py
