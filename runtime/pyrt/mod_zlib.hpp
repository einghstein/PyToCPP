// Python's zlib.  The checksums are written here; compressing uses the system's zlib, as Python does.  It is opened
// when it is first needed: programs that do not compress do not need it, and no program needs its header or a flag.
#pragma once

#include <dlfcn.h>

#include "mod_binascii.hpp"

namespace py {
namespace zlib {

template <class B>
Int crc32(const B& data, const Int& value = 0) {
  return binascii::crc32(data, value);
}
template <class B>
Int adler32(const B& data, const Int& value = 1) {
  const py::detail::ByteView view(data);
  const std::int64_t start = (value & 0xFFFFFFFF).to_i64();
  std::int64_t a = start & 0xFFFF, b = start >> 16;
  for (const char c : *view) {
    a = (a + static_cast<unsigned char>(c)) % 65521;
    b = (b + a) % 65521;
  }
  return b << 16 | a;
}

class error : public PYRT_BASE Exception {
 public:
  Str py_type_name() override { return "error"; }
  std::string_view py_module() override { return "zlib"; }
};

inline const Int DEFLATED = 8, DEF_BUF_SIZE = 16384, DEF_MEM_LEVEL = 8, MAX_WBITS = 15, Z_BEST_COMPRESSION = 9, Z_BEST_SPEED = 1,
                 Z_DEFAULT_COMPRESSION = -1, Z_DEFAULT_STRATEGY = 0, Z_FILTERED = 1, Z_FINISH = 4, Z_FULL_FLUSH = 3,
                 Z_HUFFMAN_ONLY = 2, Z_NO_COMPRESSION = 0, Z_NO_FLUSH = 0, Z_SYNC_FLUSH = 2;

namespace detail {
struct Stream {                                             // zlib's z_stream, which never changes
  const unsigned char* next_in = nullptr;
  unsigned avail_in = 0;
  unsigned long total_in = 0;
  unsigned char* next_out = nullptr;
  unsigned avail_out = 0;
  unsigned long total_out = 0;
  const char* msg = nullptr;
  void* state = nullptr;
  void *zalloc = nullptr, *zfree = nullptr, *opaque = nullptr;
  int data_type = 0;
  unsigned long adler = 0, reserved = 0;
};
enum Result { Ok = 0, StreamEnd = 1, NeedDict = 2, StreamError = -2, DataError = -3, MemError = -4, BufError = -5 };

struct Library {
  int (*deflate_init)(Stream*, int, int, int, int, int, const char*, int);
  int (*deflate)(Stream*, int);
  int (*deflate_end)(Stream*);
  int (*inflate_init)(Stream*, int, const char*, int);
  int (*inflate)(Stream*, int);
  int (*inflate_end)(Stream*);
  Library() {
    void* lib = nullptr;
    for (const char* name : {"libz.so.1", "libz.so", "libz.1.dylib"})
      if (!lib) lib = dlopen(name, RTLD_NOW);
    if (!lib) throw_new<ImportError>(Str("PyToCPP: zlib is not installed on this computer; on Debian/Ubuntu: sudo apt install zlib1g"));
    const auto get = [&]<class F>(F*& f, const char* name) {
      f = reinterpret_cast<F*>(dlsym(lib, name));
      if (!f) throw_new<ImportError>(Str(std::string("PyToCPP: zlib has no ") + name));
    };
    get(deflate_init, "deflateInit2_"), get(deflate, "deflate"), get(deflate_end, "deflateEnd");
    get(inflate_init, "inflateInit2_"), get(inflate, "inflate"), get(inflate_end, "inflateEnd");
  }
};
inline const Library& library() {
  static const Library lib;
  return lib;
}
inline int small(const Int& x) {
  const std::int64_t n = x.to_i64();
  if (n != static_cast<int>(n)) throw_new<OverflowError>(Str("Python int too large to convert to C int"));
  return static_cast<int>(n);
}
[[noreturn]] PYRT_COLD inline void fail(const Stream& s, int result, const char* doing) {
  const char* why = s.msg;
  if (!why) why = result == BufError ? "incomplete or truncated stream" : result == StreamError ? "inconsistent stream state" : result == DataError ? "invalid input data" : nullptr;
  throw_new<error>(Str("Error " + std::to_string(result) + " " + doing + (why ? std::string(": ") + why : std::string())));
}
inline constexpr std::size_t kMost = std::size_t(1) << 30;  // zlib counts with 32 bits

// Runs `step` until the input is used up and no more comes out, or until `limit` bytes are made.
// Returns the last result; `in` becomes what was not read.
template <class Step>
int pump(Stream& s, std::string_view& in, std::string& out, std::size_t limit, bool finish, Step step) {
  int result = Ok;
  std::size_t room = 16384;
  for (;;) {
    const std::size_t now = std::min(in.size(), kMost), have = out.size();
    room = std::min({room, kMost, limit - have});
    out.resize(have + room);
    s.next_in = reinterpret_cast<const unsigned char*>(in.data());
    s.avail_in = static_cast<unsigned>(now);
    s.next_out = reinterpret_cast<unsigned char*>(out.data() + have);
    s.avail_out = static_cast<unsigned>(room);
    result = step(finish && now == in.size());
    in.remove_prefix(now - s.avail_in);
    out.resize(have + room - s.avail_out);
    if (result != Ok && result != BufError) return result;
    if (s.avail_out != 0 && (in.empty() || result == BufError)) return result;
    if (out.size() >= limit) return result;
    room *= 2;
  }
}
inline constexpr std::size_t kNoLimit = static_cast<std::size_t>(-1) >> 1;
}  // namespace detail

class Compress final : public Object {
 public:
  Compress(int level, int method, int wbits, int memory, int strategy, bool alone) {
    const int result = detail::library().deflate_init(&s_, level, method, wbits, memory, strategy, "1.2.11", sizeof(detail::Stream));
    open_ = result == detail::Ok;
    if (open_) return;
    if (result == detail::MemError) throw_new<MemoryError>(Str("Can't allocate memory for compression object"));
    if (!alone) throw_value_error("Invalid initialization option");
    if (result == detail::StreamError) throw_new<error>(Str("Bad compression level"));
    detail::fail(s_, result, "while compressing data");
  }
  ~Compress() override { if (open_) detail::library().deflate_end(&s_); }
  Compress(const Compress&) = delete;
  Compress& operator=(const Compress&) = delete;
  Str py_type_name() override { return "Compress"; }
  std::string_view py_module() override { return "zlib"; }

  template <class B>
  Bytes compress(const B& data) { return run(data, 0, "while compressing data"); }
  Bytes flush(const Int& mode = 4) {
    const int how = detail::small(mode);
    if (how == 0) return bytes_();
    return run(bytes_(), how, "while flushing");
  }
  template <class B>
  Bytes run(const B& data, int how, const char* doing) {
    const py::detail::ByteView view(data);
    if (!open_) detail::fail(s_, detail::StreamError, doing);
    std::string_view in = *view;
    std::string out;
    const int result = detail::pump(s_, in, out, detail::kNoLimit, true, [&](bool last) { return detail::library().deflate(&s_, last ? how : 0); });
    if (result == detail::StreamEnd) open_ = false, detail::library().deflate_end(&s_);
    else if (result != detail::Ok && result != detail::BufError) detail::fail(s_, result, doing);
    return Bytes(std::move(out));
  }

 private:
  detail::Stream s_;
  bool open_ = false;
};

class Decompress final : public Object {
 public:
  Decompress(int wbits, bool alone) {
    const int result = detail::library().inflate_init(&s_, wbits, "1.2.11", sizeof(detail::Stream));
    open_ = result == detail::Ok;
    if (open_) return;
    if (!alone) throw_value_error("Invalid initialization option");
    detail::fail(s_, result, "while preparing to decompress data");
  }
  ~Decompress() override { if (open_) detail::library().inflate_end(&s_); }
  Decompress(const Decompress&) = delete;
  Decompress& operator=(const Decompress&) = delete;
  Str py_type_name() override { return "Decompress"; }
  std::string_view py_module() override { return "zlib"; }

  bool eof() const { return eof_; }
  Bytes unused_data() const { return Bytes(unused_); }
  Bytes unconsumed_tail() const { return Bytes(tail_); }

  template <class B>
  Bytes decompress(const B& data, const Int& max_length = 0) {
    if (max_length < Int(0)) throw_value_error("max_length must be non-negative");
    const py::detail::ByteView view(data);
    return run(*view, max_length == Int(0) ? detail::kNoLimit : static_cast<std::size_t>(max_length.to_i64()), "while decompressing data");
  }
  Bytes flush(const Int& length = 16384) {
    if (length <= Int(0)) throw_value_error("length must be greater than zero");
    const std::string rest = tail_;
    return run(rest, detail::kNoLimit, "while decompressing data");
  }

 private:
  Bytes run(std::string_view in, std::size_t limit, const char* doing) {
    std::string out;
    const auto ended = [&] {                                // the tail is not emptied here, as in Python
      eof_ = true;
      unused_ += in;
      if (!tail_.empty()) tail_ = std::string(in);
      return Bytes(std::move(out));
    };
    if (eof_) return ended();
    const int result = detail::pump(s_, in, out, limit, false, [&](bool) { return detail::library().inflate(&s_, 2); });
    if (result == detail::StreamEnd) return ended();
    tail_ = std::string(in);
    if (result != detail::Ok && result != detail::BufError) detail::fail(s_, result, doing);
    return Bytes(std::move(out));
  }
  detail::Stream s_;
  bool open_ = false, eof_ = false;
  std::string unused_, tail_;
};

inline Ref<Compress> compressobj(const Int& level = -1, const Int& method = 8, const Int& wbits = 15, const Int& memory = 8, const Int& strategy = 0) {
  using detail::small;
  return Ref<Compress>(new Compress(small(level), small(method), small(wbits), small(memory), small(strategy), false));
}
inline Ref<Decompress> decompressobj(const Int& wbits = 15) { return Ref<Decompress>(new Decompress(detail::small(wbits), false)); }

template <class B>
Bytes compress(const B& data, const Int& level = -1, const Int& wbits = 15) {
  Compress c(detail::small(level), 8, detail::small(wbits), 8, 0, true);
  return c.run(data, 4, "while compressing data");
}
template <class B>
Bytes decompress(const B& data, const Int& wbits = 15, const Int& = 16384) {
  Decompress d(detail::small(wbits), true);
  Bytes out = d.decompress(data);
  if (!d.eof()) detail::fail({}, detail::BufError, "while decompressing data");
  return out;
}

}  // namespace zlib
}  // namespace py
