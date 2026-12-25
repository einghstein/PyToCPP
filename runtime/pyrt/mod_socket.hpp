// Python's `socket`, on top of the sockets of the operating system.
//
// As in CPython a socket with a timeout is non-blocking underneath and waits in
// poll().  Every call that can wait releases the GIL.  An address is a py::Any:
// (host, port) for IPv4, a tuple of four for IPv6, a str for AF_UNIX.
// Constants are plain ints here, not members of AddressFamily and SocketKind.
#pragma once

#include <arpa/inet.h>
#include <fcntl.h>
#include <netdb.h>
#include <netinet/in.h>
#include <netinet/tcp.h>
#include <poll.h>
#include <sys/socket.h>
#include <sys/un.h>
#include <unistd.h>

#include "file.hpp"
#include "sync.hpp"

namespace py::socket {

#define PYRT_SOCKET_CONSTANTS(X)                                                                         \
  X(AF_UNSPEC) X(AF_UNIX) X(AF_INET) X(AF_INET6)                                                         \
  X(SOCK_STREAM) X(SOCK_DGRAM) X(SOCK_RAW) X(SOCK_SEQPACKET) X(SOCK_NONBLOCK) X(SOCK_CLOEXEC)            \
  X(SOL_SOCKET) X(SO_REUSEADDR) X(SO_REUSEPORT) X(SO_KEEPALIVE) X(SO_BROADCAST) X(SO_RCVBUF)             \
  X(SO_SNDBUF) X(SO_ERROR) X(SO_LINGER) X(SO_RCVTIMEO) X(SO_SNDTIMEO) X(SO_TYPE) X(SO_ACCEPTCONN)        \
  X(SO_OOBINLINE) X(IPPROTO_IP) X(IPPROTO_ICMP) X(IPPROTO_TCP) X(IPPROTO_UDP) X(IPPROTO_IPV6)            \
  X(TCP_NODELAY) X(TCP_KEEPIDLE) X(TCP_KEEPINTVL) X(TCP_KEEPCNT) X(TCP_MAXSEG) X(TCP_USER_TIMEOUT)       \
  X(IP_TOS) X(IP_TTL) X(IP_MULTICAST_IF) X(IP_MULTICAST_TTL) X(IP_MULTICAST_LOOP)                        \
  X(IP_ADD_MEMBERSHIP) X(IP_DROP_MEMBERSHIP) X(IPV6_V6ONLY) X(IPV6_JOIN_GROUP) X(IPV6_LEAVE_GROUP)       \
  X(IPV6_MULTICAST_HOPS) X(MSG_PEEK) X(MSG_WAITALL) X(MSG_DONTWAIT) X(MSG_OOB) X(MSG_NOSIGNAL)           \
  X(MSG_TRUNC) X(SHUT_RD) X(SHUT_WR) X(SHUT_RDWR) X(SOMAXCONN) X(INADDR_ANY) X(INADDR_LOOPBACK)          \
  X(INADDR_BROADCAST) X(AI_PASSIVE) X(AI_CANONNAME) X(AI_NUMERICHOST) X(AI_NUMERICSERV)                  \
  X(AI_ADDRCONFIG) X(EAI_AGAIN) X(EAI_FAIL) X(EAI_FAMILY) X(EAI_MEMORY) X(EAI_NONAME) X(EAI_SERVICE)     \
  X(EAI_SOCKTYPE) X(EAI_SYSTEM)

// The C names are macros, which would also rewrite names of the translated program:
// their values are kept as c::AF_INET_c and so on, and the macros go.
namespace c {
#define X(name) inline constexpr std::int64_t name##_c = static_cast<std::int64_t>(name);
// `name##_c` alone keeps the argument unexpanded; the value is expanded.
PYRT_SOCKET_CONSTANTS(X)
#undef X
}  // namespace c
#undef AF_UNSPEC
#undef AF_UNIX
#undef AF_INET
#undef AF_INET6
#undef SOCK_STREAM
#undef SOCK_DGRAM
#undef SOCK_RAW
#undef SOCK_SEQPACKET
#undef SOCK_NONBLOCK
#undef SOCK_CLOEXEC
#undef SOL_SOCKET
#undef SO_REUSEADDR
#undef SO_REUSEPORT
#undef SO_KEEPALIVE
#undef SO_BROADCAST
#undef SO_RCVBUF
#undef SO_SNDBUF
#undef SO_ERROR
#undef SO_LINGER
#undef SO_RCVTIMEO
#undef SO_SNDTIMEO
#undef SO_TYPE
#undef SO_ACCEPTCONN
#undef SO_OOBINLINE
#undef IPPROTO_IP
#undef IPPROTO_ICMP
#undef IPPROTO_TCP
#undef IPPROTO_UDP
#undef IPPROTO_IPV6
#undef TCP_NODELAY
#undef TCP_KEEPIDLE
#undef TCP_KEEPINTVL
#undef TCP_KEEPCNT
#undef TCP_MAXSEG
#undef TCP_USER_TIMEOUT
#undef IP_TOS
#undef IP_TTL
#undef IP_MULTICAST_IF
#undef IP_MULTICAST_TTL
#undef IP_MULTICAST_LOOP
#undef IP_ADD_MEMBERSHIP
#undef IP_DROP_MEMBERSHIP
#undef IPV6_V6ONLY
#undef IPV6_JOIN_GROUP
#undef IPV6_LEAVE_GROUP
#undef IPV6_MULTICAST_HOPS
#undef MSG_PEEK
#undef MSG_WAITALL
#undef MSG_DONTWAIT
#undef MSG_OOB
#undef MSG_NOSIGNAL
#undef MSG_TRUNC
#undef SHUT_RD
#undef SHUT_WR
#undef SHUT_RDWR
#undef SOMAXCONN
#undef INADDR_ANY
#undef INADDR_LOOPBACK
#undef INADDR_BROADCAST
#undef AI_PASSIVE
#undef AI_CANONNAME
#undef AI_NUMERICHOST
#undef AI_NUMERICSERV
#undef AI_ADDRCONFIG
#undef EAI_AGAIN
#undef EAI_FAIL
#undef EAI_FAMILY
#undef EAI_MEMORY
#undef EAI_NONAME
#undef EAI_SERVICE
#undef EAI_SOCKTYPE
#undef EAI_SYSTEM
// Names from <netdb.h> that a program may well use itself.
#undef HOST_NOT_FOUND
#undef TRY_AGAIN
#undef NO_RECOVERY
#undef NO_DATA
#undef NO_ADDRESS
#undef htons
#undef htonl
#undef ntohs
#undef ntohl

#define X(name) inline const Int name = c::name##_c;
PYRT_SOCKET_CONSTANTS(X)
#undef X
#undef PYRT_SOCKET_CONSTANTS
inline const bool has_ipv6 = true;

using error = py::OSError;
using timeout = py::TimeoutError;

class gaierror : public PYRT_BASE OSError {
 public:
  Str py_type_name() override { return "gaierror"; }
  std::string_view py_module() override { return "socket"; }
};

namespace detail {
[[noreturn]] inline void fail(int code) {
  raise(make_os_error(Int(code), Str(static_cast<const char*>(std::strerror(code)))));
}
[[noreturn]] inline void fail_lookup(int code) {
  if (code == c::EAI_SYSTEM_c) fail(errno);
  throw_new<gaierror>(Int(code), Str(static_cast<const char*>(::gai_strerror(code))));
}

inline double default_timeout = -1;   // negative: none

inline double to_timeout(const Any& value) {
  if (value.is_none()) return -1;
  const double seconds = cast<double>(value);
  if (std::isnan(seconds)) throw_value_error("Invalid value NaN (not a number)");
  if (seconds < 0) throw_value_error("Timeout value out of range");
  if (seconds > 9223372036.0) throw_error<OverflowError>("timeout doesn't fit into C timeval");
  return seconds;
}
inline Any shown_timeout(double seconds) { return seconds < 0 ? Any(None) : Any(seconds); }

struct Address {
  sockaddr_storage data{};
  socklen_t size = sizeof(sockaddr_storage);
  sockaddr* get() { return reinterpret_cast<sockaddr*>(&data); }
  const sockaddr* get() const { return reinterpret_cast<const sockaddr*>(&data); }
};

struct Found {   // what getaddrinfo() gave
  addrinfo* first = nullptr;
  Found() = default;
  Found(const Found&) = delete;
  Found& operator=(const Found&) = delete;
  ~Found() { if (first) ::freeaddrinfo(first); }
  int look(const char* host, const char* port, const addrinfo& hints) {
    GilRelease unlocked;
    return ::getaddrinfo(host, port, &hints, &first);
  }
};

inline std::string host_text(const Any& host) {
  if (!host.is_str())
    throw_type_error(fmt("str, bytes or bytearray expected, not {}", type_name(host)).to_std().c_str());
  std::string text = host.as_str().to_std();
  if (text.find('\0') != std::string::npos) throw_type_error("host name must not contain null character");
  return text;
}

inline void find_host(const std::string& host, int family, Address& out) {
  addrinfo hints{};
  hints.ai_family = family;
  Found found;
  if (host.empty()) {
    hints.ai_socktype = c::SOCK_DGRAM_c;
    hints.ai_flags = c::AI_PASSIVE_c;
    if (const int code = found.look(nullptr, "0", hints)) fail_lookup(code);
  } else if (family == c::AF_INET_c && host == "<broadcast>") {
    if (const int code = found.look("255.255.255.255", nullptr, hints)) fail_lookup(code);
  } else if (const int code = found.look(host.c_str(), nullptr, hints)) {
    fail_lookup(code);
  }
  std::memcpy(&out.data, found.first->ai_addr, found.first->ai_addrlen);
  out.size = found.first->ai_addrlen;
}

inline std::uint16_t port_number(const Any& port, const char* caller) {
  const Int n = to_index(port);
  if (n < 0 || n > 65535) throw_error<OverflowError>(std::string(caller) + "(): port must be 0-65535.");
  return static_cast<std::uint16_t>(n.to_i64());
}

inline Address to_address(int family, const Any& address, const char* caller) {
  Address out;
  if (family == c::AF_UNIX_c) {
    auto* unix_address = reinterpret_cast<sockaddr_un*>(&out.data);
    std::string path;
    if (address.is_str()) path = address.as_str().to_std();
    else path = std::string(*py::detail::ByteView(address));
    if (path.size() >= sizeof unix_address->sun_path + (!path.empty() && path[0] == '\0'))
      throw_error<OSError>("AF_UNIX path too long");
    unix_address->sun_family = static_cast<sa_family_t>(family);
    std::memcpy(unix_address->sun_path, path.data(), path.size());
    out.size = static_cast<socklen_t>(offsetof(sockaddr_un, sun_path) + path.size() + (path.empty() || path[0] != '\0'));
    return out;
  }
  const bool six = family == c::AF_INET6_c;
  if (!six && family != c::AF_INET_c) throw_error<OSError>(std::string(caller) + "(): bad family");
  const Str kind = type_name(address);
  if (kind != "tuple")
    throw_type_error(fmt("{}(): {} address must be tuple, not {}", caller, six ? "AF_INET6" : "AF_INET", kind).to_std().c_str());
  const Int count = len(address);
  if (six ? count < 2 || count > 4 : count != 2)
    throw_type_error(six ? "AF_INET6 address must be a tuple (host, port[, flowinfo[, scopeid]])"
                         : "AF_INET address must be a pair (host, port)");
  const auto item = [&](int i) { return address.object()->py_getitem(Any(Int(i))); };
  const std::string host = host_text(item(0));
  const Any port = item(1);
  find_host(host, family, out);
  const std::uint16_t number = ::htons(port_number(port, caller));
  if (six) {
    auto* in = reinterpret_cast<sockaddr_in6*>(&out.data);
    in->sin6_port = number;
    if (count > 2) in->sin6_flowinfo = ::htonl(static_cast<std::uint32_t>(to_index(item(2)).to_i64()));
    if (count > 3) in->sin6_scope_id = static_cast<std::uint32_t>(to_index(item(3)).to_i64());
  } else {
    reinterpret_cast<sockaddr_in*>(&out.data)->sin_port = number;
  }
  return out;
}

inline Any from_address(const Address& address) {
  if (address.size == 0) return None;
  const int family = address.data.ss_family;
  if (family == c::AF_UNIX_c) {
    const auto* in = reinterpret_cast<const sockaddr_un*>(&address.data);
    const std::size_t start = offsetof(sockaddr_un, sun_path);
    if (address.size <= start) return Str("");
    if (in->sun_path[0] == '\0') return Bytes(std::string(in->sun_path, address.size - start));   // Linux: an abstract name
    return Str(std::string(in->sun_path, ::strnlen(in->sun_path, address.size - start)));
  }
  char text[128];
  if (const int code = ::getnameinfo(address.get(), address.size, text, sizeof text, nullptr, 0, NI_NUMERICHOST)) fail_lookup(code);
  if (family == c::AF_INET6_c) {
    const auto* in = reinterpret_cast<const sockaddr_in6*>(&address.data);
    return Tuple<Str, Int, Int, Int>(Str(std::string(text)), Int(::ntohs(in->sin6_port)), Int(::ntohl(in->sin6_flowinfo)),
                                     Int(static_cast<std::int64_t>(in->sin6_scope_id)));
  }
  return Tuple<Str, Int>(Str(std::string(text)), Int(::ntohs(reinterpret_cast<const sockaddr_in*>(&address.data)->sin_port)));
}

// false: the time is up
inline bool wait_for(int fd, short events, const sync::Deadline& deadline) {
  for (;;) {
    int left = -1;
    if (deadline) {
      const auto rest = std::chrono::ceil<std::chrono::milliseconds>(*deadline - sync::Clock::now()).count();
      left = static_cast<int>(std::clamp<std::int64_t>(rest, 0, 1 << 30));
    }
    pollfd one{fd, events, 0};
    int got = 0, code = 0;
    {
      GilRelease unlocked;
      got = ::poll(&one, 1, left);
      code = errno;
    }
    if (got > 0) return true;
    if (got < 0 && code != EINTR) fail(code);
    if (deadline && sync::Clock::now() >= *deadline) return false;
  }
}
[[noreturn]] inline void timed_out() { throw_error<TimeoutError>("timed out"); }
}  // namespace detail

class SocketFile;
class TextSocketFile;
class BinarySocketFile;

class socket final : public Object {
 public:
  explicit socket(const Int& family = -1, const Int& type = -1, const Int& proto = -1, const OptInt& fileno = None) {
    timeout_ = detail::default_timeout;
    if (fileno.is_none()) {
      family_ = family == -1 ? c::AF_INET_c : family.to_i64();
      type_ = type == -1 ? c::SOCK_STREAM_c : type.to_i64();
      proto_ = proto == -1 ? 0 : proto.to_i64();
      fd_ = ::socket(static_cast<int>(family_), static_cast<int>(type_ | c::SOCK_CLOEXEC_c), static_cast<int>(proto_));
      if (fd_ < 0) detail::fail(errno);
      if (type_ & c::SOCK_NONBLOCK_c) timeout_ = 0;
      type_ &= ~(c::SOCK_NONBLOCK_c | c::SOCK_CLOEXEC_c);
    } else {
      if (*fileno < 0) throw_value_error("negative file descriptor");
      const int fd = static_cast<int>((*fileno).to_i64());
      detail::Address own;
      if (::getsockname(fd, own.get(), &own.size) != 0) detail::fail(errno);
      const auto option = [&](int name) {
        int value = 0;
        socklen_t size = sizeof value;
        if (::getsockopt(fd, c::SOL_SOCKET_c, name, &value, &size) != 0) detail::fail(errno);
        return value;
      };
      family_ = family == -1 ? own.data.ss_family : family.to_i64();
      type_ = type == -1 ? option(c::SO_TYPE_c) : type.to_i64();
      proto_ = proto == -1 ? option(SO_PROTOCOL) : proto.to_i64();
      fd_ = fd;
    }
    if (timeout_ >= 0) set_nonblocking(true);
  }
  ~socket() override {
    if (fd_ >= 0) ::close(fd_);
  }

  Int family() const { return family_; }
  Int type() const { return type_; }
  Int proto() const { return proto_; }
  Any timeout() const { return detail::shown_timeout(timeout_); }
  Any gettimeout() const { return timeout(); }
  void settimeout(const Any& value) {
    const double seconds = detail::to_timeout(value);
    set_nonblocking(seconds >= 0);
    timeout_ = seconds;
  }
  void setblocking(bool flag) { settimeout(flag ? Any(None) : Any(0.0)); }
  bool getblocking() const { return timeout_ != 0; }
  Int fileno() const { return Int(fd_); }
  Int detach() {
    closed_ = true;
    return Int(std::exchange(fd_, -1));
  }
  // The files of makefile() keep the connection open, as in Python.
  void close() {
    closed_ = true;
    if (files_ <= 0) really_close();
  }

  void bind(const Any& address) {
    const detail::Address to = detail::to_address(static_cast<int>(family_), address, "bind");
    if (::bind(fd_, to.get(), to.size) != 0) detail::fail(errno);
  }
  void listen(const OptInt& backlog = None) {
    const std::int64_t n = backlog.is_none() ? std::min<std::int64_t>(c::SOMAXCONN_c, 128) : std::max<std::int64_t>(0, (*backlog).to_i64());
    if (::listen(fd_, static_cast<int>(n)) != 0) detail::fail(errno);
  }
  Tuple<Ref<socket>, Any> accept() {
    detail::Address from;
    const int fd = static_cast<int>(retry(POLLIN, deadline(), [&] {
      from.size = sizeof from.data;
      return ::accept4(fd_, from.get(), &from.size, static_cast<int>(c::SOCK_CLOEXEC_c));
    }));
    return Tuple<Ref<socket>, Any>(make<socket>(Int(family_), Int(type_), Int(proto_), OptInt(Int(fd))), detail::from_address(from));
  }
  void connect(const Any& address) {
    if (const int code = connect_to(detail::to_address(static_cast<int>(family_), address, "connect"))) {
      if (code == kTimedOut) detail::timed_out();
      detail::fail(code);
    }
  }
  Int connect_ex(const Any& address) {
    const int code = connect_to(detail::to_address(static_cast<int>(family_), address, "connect_ex"));
    return Int(code == kTimedOut ? EAGAIN : code);
  }
  void shutdown(const Int& how) {
    if (::shutdown(fd_, static_cast<int>(how.to_i64())) != 0) detail::fail(errno);
  }

  Bytes recv(const Int& bufsize, const Int& flags = 0) {
    if (bufsize < 0) throw_value_error("negative buffersize in recv");
    return Bytes(receive(bufsize, flags, nullptr));
  }
  Tuple<Bytes, Any> recvfrom(const Int& bufsize, const Int& flags = 0) {
    if (bufsize < 0) throw_value_error("negative buffersize in recvfrom");
    detail::Address from;
    std::string data = receive(bufsize, flags, &from);
    return Tuple<Bytes, Any>(Bytes(std::move(data)), detail::from_address(from));
  }
  template <class B>
  Int recv_into(const B& buffer, const Int& nbytes = 0, const Int& flags = 0) {
    constexpr const char* message = "recv_into() argument 1 must be read-write bytes-like object, not {}";
    if (nbytes < 0) throw_value_error("negative buffersize in recv_into");
    const std::int64_t room = static_cast<std::int64_t>(py::detail::ByteTarget(buffer, message).size());
    if (nbytes > room) throw_value_error("buffer too small for requested bytes");
    const std::string data = receive(nbytes == 0 ? Int(room) : nbytes, flags, nullptr);
    const py::detail::ByteTarget target(buffer, message);      // another thread may have changed it
    if (target.size() < data.size()) throw_error<BufferError>("the buffer shrank while recv_into() waited");
    std::memcpy(target.data(), data.data(), data.size());
    return data.size();
  }
  template <class B>
  Int send(const B& data, const Int& flags = 0) {
    const std::string bytes(*py::detail::ByteView(data));
    return Int(send_some(bytes, flags, deadline()));
  }
  template <class B>
  void sendall(const B& data, const Int& flags = 0) {
    send_all(*py::detail::ByteView(data), flags);
  }
  template <class B>
  Int sendto(const B& data, const Any& address) { return sendto(data, 0, address); }
  template <class B>
  Int sendto(const B& data, const Int& flags, const Any& address) {
    const std::string bytes(*py::detail::ByteView(data));
    const detail::Address to = detail::to_address(static_cast<int>(family_), address, "sendto");
    return Int(retry(POLLOUT, deadline(), [&] {
      return ::sendto(fd_, bytes.data(), bytes.size(), c_flags(flags) | c::MSG_NOSIGNAL_c, to.get(), to.size);
    }));
  }

  Any getsockname() const {
    detail::Address own;
    if (::getsockname(fd_, own.get(), &own.size) != 0) detail::fail(errno);
    return detail::from_address(own);
  }
  Any getpeername() const {
    detail::Address other;
    if (::getpeername(fd_, other.get(), &other.size) != 0) detail::fail(errno);
    return detail::from_address(other);
  }
  Int getsockopt(const Int& level, const Int& name) const {
    int value = 0;
    socklen_t size = sizeof value;
    if (::getsockopt(fd_, small(level), small(name), &value, &size) != 0) detail::fail(errno);
    return Int(value);
  }
  Bytes getsockopt(const Int& level, const Int& name, const Int& buflen) const {
    if (buflen <= 0 || buflen > 1024) throw_error<OSError>("getsockopt buflen out of range");
    std::string value(static_cast<std::size_t>(buflen.to_i64()), '\0');
    auto size = static_cast<socklen_t>(value.size());
    if (::getsockopt(fd_, small(level), small(name), value.data(), &size) != 0) detail::fail(errno);
    value.resize(size);
    return Bytes(std::move(value));
  }
  void setsockopt(const Int& level, const Int& name, const Any& value) {
    if (py::detail::byte_store(value)) {
      const std::string bytes(*py::detail::ByteView(value));
      if (::setsockopt(fd_, small(level), small(name), bytes.data(), static_cast<socklen_t>(bytes.size())) != 0) detail::fail(errno);
      return;
    }
    const int number = small(to_index(value));
    if (::setsockopt(fd_, small(level), small(name), &number, sizeof number) != 0) detail::fail(errno);
  }
  Ref<socket> dup() const {
    const int fd = ::fcntl(fd_, F_DUPFD_CLOEXEC, 0);
    if (fd < 0) detail::fail(errno);
    auto copy = make<socket>(Int(family_), Int(type_), Int(proto_), OptInt(Int(fd)));
    copy->settimeout(timeout());
    return copy;
  }

  Ref<TextSocketFile> makefile(const Str& mode = "r", const OptInt& buffering = None, const Str& encoding = None,
                               const Str& errors = None, const Str& newline = None);
  Ref<BinarySocketFile> makefile_binary(const Str& mode = "r", const OptInt& buffering = None, const Str& encoding = None,
                                        const Str& errors = None, const Str& newline = None);
  Any makefile_any(const Str& mode = "r", const OptInt& buffering = None, const Str& encoding = None,
                   const Str& errors = None, const Str& newline = None);

  Ref<socket> __enter__() { return Ref<socket>(this); }
  void __exit__(const Any& = None, const Any& = None, const Any& = None) { close(); }

  Str py_type_name() override { return "socket"; }
  std::string_view py_module() override { return "socket"; }
  Str py_repr() override {
    std::string out = std::string("<socket.socket") + (closed_ ? " [closed]" : "") + " fd=" + std::to_string(fd_) +
                      ", family=" + std::to_string(family_) + ", type=" + std::to_string(type_) + ", proto=" + std::to_string(proto_);
    if (!closed_) {
      const auto add = [&](const char* name, int (*ask)(int, sockaddr*, socklen_t*)) {
        detail::Address a;
        if (ask(fd_, a.get(), &a.size) != 0) return;
        const Any shown = detail::from_address(a);
        if (truthy(shown)) out += std::string(", ") + name + "=" + repr(shown).to_std();
      };
      add("laddr", &::getsockname);
      add("raddr", &::getpeername);
    }
    return Str(out + ">");
  }
  Any py_enter() override { return __enter__(); }
  bool py_exit(const Any&, const Any&, const Any&) override { return close(), false; }
  bool py_hasattr(std::string_view name) override {
    return name == "family" || name == "type" || name == "proto" || name == "timeout" || Object::py_hasattr(name);
  }
  Any py_getattr(std::string_view name) override {
    if (name == "family") return family();
    if (name == "type") return type();
    if (name == "proto") return proto();
    if (name == "timeout") return timeout();
    return Object::py_getattr(name);
  }
  [[gnu::cold]] Any py_call_method(std::string_view method, const Args& args) override;

  // -- for the files of makefile() -------------------------------------------
  void file_opened() { ++files_; }
  void file_closed() {
    if (--files_ <= 0 && closed_) really_close();
  }
  std::string receive_some(std::size_t size) { return receive(Int(size), 0, nullptr); }
  void send_all(std::string_view data, const Int& flags = 0) {
    const std::string bytes(data);
    const sync::Deadline until = deadline();
    std::string_view rest = bytes;
    do rest.remove_prefix(send_some(rest, flags, until));
    while (!rest.empty());
  }

 private:
  static constexpr int kTimedOut = -2;

  static int small(const Int& n) {
    if (n < std::numeric_limits<int>::min()) throw_error<OverflowError>("signed integer is less than minimum");
    if (n > std::numeric_limits<int>::max()) throw_error<OverflowError>("signed integer is greater than maximum");
    return static_cast<int>(n.to_i64());
  }
  static int c_flags(const Int& flags) { return small(flags); }
  sync::Deadline deadline() const { return timeout_ > 0 ? sync::deadline_after(timeout_) : std::nullopt; }
  void set_nonblocking(bool on) {
    const int flags = ::fcntl(fd_, F_GETFL);
    if (flags < 0 || ::fcntl(fd_, F_SETFL, on ? flags | O_NONBLOCK : flags & ~O_NONBLOCK) < 0) detail::fail(errno);
  }
  void really_close() {
    const int fd = std::exchange(fd_, -1);
    if (fd < 0) return;
    int code = 0;
    {
      GilRelease unlocked;
      if (::close(fd) != 0) code = errno;
    }
    if (code != 0 && code != ECONNRESET) detail::fail(code);
  }

  // Runs one system call until it is done; `call` must not touch Python values.
  template <class F>
  std::int64_t retry(short events, const sync::Deadline& until, F call) {
    const Ref<socket> alive(this);
    for (;;) {
      if (timeout_ > 0 && !detail::wait_for(fd_, events, until)) detail::timed_out();
      std::int64_t got = 0;
      int code = 0;
      {
        GilRelease unlocked;
        got = call();
        code = errno;
      }
      if (got >= 0) return got;
      if (code == EINTR || (timeout_ > 0 && (code == EAGAIN || code == EWOULDBLOCK))) continue;
      detail::fail(code);
    }
  }
  std::string receive(const Int& size, const Int& flags, detail::Address* from) {
    std::string data(static_cast<std::size_t>(size.to_i64()), '\0');
    const int options = c_flags(flags);
    const std::int64_t got = retry(POLLIN, deadline(), [&] {
      if (!from) return ::recv(fd_, data.data(), data.size(), options);
      from->size = sizeof from->data;
      return ::recvfrom(fd_, data.data(), data.size(), options, from->get(), &from->size);
    });
    data.resize(std::min(data.size(), static_cast<std::size_t>(got)));
    if (data.capacity() > 4096 && data.size() < data.capacity() / 2) data.shrink_to_fit();
    return data;
  }
  std::size_t send_some(std::string_view bytes, const Int& flags, const sync::Deadline& until) {
    const int options = c_flags(flags) | static_cast<int>(c::MSG_NOSIGNAL_c);     // an exception, not SIGPIPE
    return static_cast<std::size_t>(retry(POLLOUT, until, [&] { return ::send(fd_, bytes.data(), bytes.size(), options); }));
  }
  int connect_to(const detail::Address& to) {
    const Ref<socket> alive(this);
    int code = 0;
    {
      GilRelease unlocked;
      if (::connect(fd_, to.get(), to.size) != 0) code = errno;
    }
    if (code != EINTR && !(code == EINPROGRESS && timeout_ > 0)) return code;
    if (timeout_ == 0) return code;
    if (!detail::wait_for(fd_, POLLOUT, deadline())) return kTimedOut;
    socklen_t size = sizeof code;
    if (::getsockopt(fd_, c::SOL_SOCKET_c, c::SO_ERROR_c, &code, &size) != 0) return errno;
    return code == EISCONN ? 0 : code;
  }

  int fd_ = -1;
  std::int64_t family_ = 0, type_ = 0, proto_ = 0;
  double timeout_ = -1;       // negative: wait for ever
  int files_ = 0;
  bool closed_ = false;
};

// What makefile() returns.  Reading never asks for more than one packet at a time, so a
// line is there as soon as it has arrived.
class SocketFile : public Object {
 public:
  ~SocketFile() override {
    if (closed_) return;
    try {
      close();
    } catch (const Raised&) {
    }
  }
  bool closed() const { return closed_; }
  bool readable() { return check(), can_read_; }
  bool writable() { return check(), can_write_; }
  bool seekable() { return check(), false; }
  bool isatty() { return check(), false; }
  Int fileno() { return check(), socket_->fileno(); }
  void flush() {
    check();
    if (!out_.empty()) socket_->send_all(std::exchange(out_, {}));
  }
  void close() {
    if (closed_) return;
    struct Leave {
      SocketFile& file;
      ~Leave() noexcept(false) {
        file.closed_ = true;
        file.socket_->file_closed();
      }
    } leave{*this};
    flush();
  }
  void __exit__(const Any& = None, const Any& = None, const Any& = None) { close(); }
  std::string_view py_module() override { return "_io"; }
  bool py_exit(const Any&, const Any&, const Any&) override { return close(), false; }
  bool py_hasattr(std::string_view name) override { return name == "closed" || Object::py_hasattr(name); }
  Any py_getattr(std::string_view name) override { return name == "closed" ? Any(closed_) : Object::py_getattr(name); }

 protected:
  SocketFile(Ref<socket> s, const Str& mode) : socket_(std::move(s)) {
    for (const char ch : mode.view()) {
      if (ch != 'r' && ch != 'w' && ch != 'b')
        throw_value_error(fmt("invalid mode {!r} (only r, w, b allowed)", mode).to_std().c_str());
      can_read_ |= ch == 'r';
      can_write_ |= ch == 'w';
    }
    can_read_ |= !can_write_;
    socket_->file_opened();
  }
  void check() const {
    if (closed_) [[unlikely]] throw_value_error("I/O operation on closed file.");
  }
  void start_reading(const char* what) {
    check();
    if (!can_read_) throw_new<UnsupportedOperation>(Str(what));
  }
  void start_writing(const char* what) {
    check();
    if (!can_write_) throw_new<UnsupportedOperation>(Str(what));
  }
  bool fill() {
    if (at_ > 0) in_.erase(0, std::exchange(at_, 0));
    const std::string more = socket_->receive_some(8192);
    in_ += more;
    return !more.empty();
  }
  std::size_t left() const { return in_.size() - at_; }
  std::string take(std::size_t n) {
    std::string out = in_.substr(at_, n);
    at_ += out.size();
    return out;
  }
  template <class Self>
  static auto lines_of(Ref<Self> file) -> Iter<decltype(file->readline())> {
    for (;;) {
      auto line = file->readline();
      if (line.view().empty()) break;
      co_yield line;
    }
  }
  template <class Self>
  static Any call(Self* me, std::string_view method, const Args& args) {
    const auto optional = [&](const char* parameter) { return OptInt(BoundArgs(method, args, {parameter}, 0)[0]); };
    const auto required = [&](const char* parameter) { return BoundArgs(method, args, {parameter}, 1)[0]; };
    if (method == "write") return me->write(required("s"));
    if (method == "read") return me->read(optional("size"));
    if (method == "readline") return me->readline(optional("size"));
    if (method == "writelines") return me->writelines(required("lines")), Any();
    if (method == "readlines") return Any(cast<List<Any>>(me->readlines(optional("hint"))));
    BoundArgs(method, args, {}, 0);
    if (method == "flush") return me->flush(), Any();
    if (method == "close") return me->close(), Any();
    if (method == "readable") return me->readable();
    if (method == "writable") return me->writable();
    if (method == "seekable") return me->seekable();
    if (method == "isatty") return me->isatty();
    if (method == "fileno") return me->fileno();
    return me->Object::py_call_method(method, args);
  }

  Ref<socket> socket_;
  std::string in_, out_;
  std::size_t at_ = 0;
  bool can_read_ = false, can_write_ = false, closed_ = false;
};

template <class Self, class Text>
class SocketFileOf : public SocketFile {
 public:
  using SocketFile::SocketFile;
  Text __next__() {
    const Text line = me()->readline();
    if (line.view().empty()) throw_new<StopIteration>();
    return line;
  }
  Iter<Text> __iter__() { return check(), lines_of(Ref<Self>(me())); }
  List<Text> readlines(const OptInt& hint = None) {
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
  Iter<Any> py_iter() override { return Iter<Any>(__iter__()); }
  Any py_next() override { return __next__(); }
  Any py_enter() override { return __enter__(); }
  [[gnu::cold]] Any py_call_method(std::string_view method, const Args& args) override { return call(me(), method, args); }

 private:
  Self* me() noexcept { return static_cast<Self*>(this); }
};

class BinarySocketFile final : public SocketFileOf<BinarySocketFile, Bytes> {
 public:
  BinarySocketFile(Ref<socket> s, const Str& mode, bool raw) : SocketFileOf(std::move(s), mode), raw_(raw) {}

  Bytes read(const OptInt& size = None) {
    start_reading("read");
    if (size.is_none() || *size < 0) {
      if (!size.is_none() && *size < -1 && !raw_) throw_value_error("read length must be non-negative or -1");
      while (fill()) {}
      return Bytes(take(left()));
    }
    const auto n = static_cast<std::size_t>((*size).to_i64());
    if (raw_) {
      if (left() == 0 && n > 0) fill();
    } else {
      while (left() < n && fill()) {}
    }
    return Bytes(take(n));
  }
  Bytes read1(const Int& size = -1) {
    start_reading("read1");
    if (left() == 0 && size != 0) fill();
    return Bytes(take(size < 0 ? left() : static_cast<std::size_t>(size.to_i64())));
  }
  Bytes readline(const OptInt& size = None) {
    start_reading("read");
    const std::size_t limit = size.is_none() || *size < 0 ? std::string::npos : static_cast<std::size_t>((*size).to_i64());
    std::size_t seen = 0;
    for (;;) {
      const std::size_t end = in_.find('\n', at_ + seen);
      if (end != std::string::npos) return Bytes(take(std::min(limit, end + 1 - at_)));
      seen = left();
      if (seen >= limit || !fill()) return Bytes(take(std::min(limit, left())));
    }
  }
  template <class B>
  Int write(const B& data) {
    start_writing("write");
    const std::string bytes(*py::detail::ByteView(data));
    out_ += bytes;
    if (raw_ || out_.size() > 8192) flush();
    return bytes.size();
  }
  Str py_type_name() override {
    return raw_ ? "SocketIO" : can_read_ && can_write_ ? "BufferedRWPair" : can_read_ ? "BufferedReader" : "BufferedWriter";
  }

 private:
  bool raw_;
};

class TextSocketFile final : public SocketFileOf<TextSocketFile, Str> {
 public:
  TextSocketFile(Ref<socket> s, const Str& mode, const OptInt& buffering, const Str& encoding, const Str& errors, const Str& newline)
      : SocketFileOf(std::move(s), mode), encoding_(encoding.is_none() ? Str("UTF-8") : encoding), errors_(errors),
        by_line_(!buffering.is_none() && *buffering == 1) {
    codec_ = py::find_codec(encoding_);
    if (codec_ >= py::Codec::Utf16)
      throw_error<LookupError>(fmt("text files in {!r} are not supported by PyToCPP: read the bytes and decode them", encoding_).view());
    if (newline.is_none()) translate_ = true;
    else if (newline == "") any_end_ = true;
    else if (newline == "\n" || newline == "\r" || newline == "\r\n") end_ = newline.to_std();
    else throw_value_error(fmt("illegal newline value: {!r}", newline).to_std().c_str());
  }

  Str encoding() const { return encoding_; }
  Str read(const OptInt& size = None) {
    start_reading("not readable");
    if (size.is_none() || *size < 0) {
      while (fill()) {}
      std::string raw = take(left());
      if (translate_) translate(raw);
      return decode(raw);
    }
    std::string text;
    for (std::int64_t n = (*size).to_i64(); n > 0 && character(text); --n) {}
    return decode(text);
  }
  Str readline(const OptInt& size = None) {
    start_reading("not readable");
    if (!size.is_none() && *size >= 0) {                      // counts characters
      std::string text;
      for (std::int64_t n = (*size).to_i64(); n > 0 && character(text); --n)
        if (ends_line(text)) break;
      return decode(text);
    }
    std::size_t seen = 0;
    for (;;) {
      const std::string_view rest = std::string_view(in_).substr(at_);
      const bool both = translate_ || any_end_;
      std::size_t found = both ? rest.find_first_of("\r\n", seen) : rest.find(end_, seen);
      if (found != std::string_view::npos) {
        std::size_t size_of_end = both ? 1 : end_.size();
        if (both && rest[found] == '\r') {
          if (found + 1 == rest.size() && fill()) {           // is it "\r\n"?
            seen = found;
            continue;
          }
          if (found + 1 < rest.size() && rest[found + 1] == '\n') size_of_end = 2;
        }
        std::string line = take(found + size_of_end);
        if (translate_) line.replace(found, size_of_end, "\n");
        return decode(line);
      }
      seen = rest.size() < end_.size() ? 0 : rest.size() - end_.size() + 1;
      if (!fill()) return decode(take(left()));
    }
  }
  Int write(const Str& text) {
    start_writing("not writable");
    if (text.is_none()) throw_type_error("write() argument must be str, not None");
    std::string bytes = py::encode_text(text, codec_ == py::Codec::Utf8Sig ? py::Codec::Utf8 : codec_, errors_);
    if (codec_ == py::Codec::Utf8Sig && std::exchange(at_start_, false)) bytes.insert(0, "\xEF\xBB\xBF");
    const bool line = bytes.find('\n') != std::string::npos;
    if (end_ != "\n") {
      std::string changed;
      for (const char ch : bytes)
        if (ch == '\n') changed += end_;
        else changed += ch;
      bytes = std::move(changed);
    }
    out_ += bytes;
    if ((by_line_ && line) || out_.size() > 8192) flush();
    return text.size();
  }
  template <std::same_as<Any> A>
  Int write(const A& text) {
    if (!text.is_str()) throw_type_error(fmt("write() argument must be str, not {}", type_name(text)).to_std().c_str());
    return write(text.as_str());
  }
  Str py_type_name() override { return "TextIOWrapper"; }

 private:
  Str decode(const std::string& raw) {
    auto codec = codec_;
    if (codec == py::Codec::Utf8Sig && !(raw.size() && std::exchange(decode_start_, false))) codec = py::Codec::Utf8;
    return py::decode_bytes(raw, codec, errors_);
  }
  static void translate(std::string& text) {
    std::string out;
    for (std::size_t i = 0; i < text.size(); ++i) {
      if (text[i] != '\r') out += text[i];
      else if (out += '\n'; i + 1 < text.size() && text[i + 1] == '\n') ++i;
    }
    text = std::move(out);
  }
  bool ends_line(const std::string& text) const {
    if (any_end_ && text.ends_with('\r')) return left() == 0 || in_[at_] != '\n';
    return text.ends_with(any_end_ ? "\n" : end_);
  }
  // Appends the bytes of the next character.
  bool character(std::string& text) {
    if (left() == 0 && !fill()) return false;
    const auto first = static_cast<unsigned char>(in_[at_]);
    std::size_t size = 1;
    if (codec_ == py::Codec::Utf8 || codec_ == py::Codec::Utf8Sig)
      size = first >= 0xF0 ? 4 : first >= 0xE0 ? 3 : first >= 0xC0 ? 2 : 1;
    while (left() < size && fill()) {}
    std::string one = take(size);
    if ((translate_ || any_end_) && one == "\r") {
      if (left() == 0) fill();
      if (translate_) {
        one = "\n";
        if (left() > 0 && in_[at_] == '\n') ++at_;
      }
    }
    text += one;
    return true;
  }

  Str encoding_, errors_;
  py::Codec codec_;
  std::string end_ = "\n";
  bool translate_ = false, any_end_ = false, by_line_, at_start_ = true, decode_start_ = true;
};

inline Ref<TextSocketFile> socket::makefile(const Str& mode, const OptInt& buffering, const Str& encoding, const Str& errors,
                                            const Str& newline) {
  if (!buffering.is_none() && *buffering == 0) throw_value_error("unbuffered streams must be binary");
  return make<TextSocketFile>(Ref<socket>(this), mode, buffering, encoding, errors, newline);
}
inline Ref<BinarySocketFile> socket::makefile_binary(const Str& mode, const OptInt& buffering, const Str&, const Str&, const Str&) {
  return make<BinarySocketFile>(Ref<socket>(this), mode, !buffering.is_none() && *buffering == 0);
}
inline Any socket::makefile_any(const Str& mode, const OptInt& buffering, const Str& encoding, const Str& errors, const Str& newline) {
  if (mode.view().find('b') != std::string_view::npos) return makefile_binary(mode, buffering);
  return makefile(mode, buffering, encoding, errors, newline);
}

inline Any socket::py_call_method(std::string_view method, const Args& args) {
  const auto one = [&](const char* parameter) { return BoundArgs(method, args, {parameter}, 1)[0]; };
  const auto with_flags = [&](const char* parameter) { return BoundArgs(method, args, {parameter, "flags"}, 1); };
  if (method == "send") {
    const auto a = with_flags("data");
    return send(a[0], a.get<Int>(1, 0));
  }
  if (method == "sendall") {
    const auto a = with_flags("data");
    return sendall(a[0], a.get<Int>(1, 0)), Any();
  }
  if (method == "recv") {
    const auto a = with_flags("bufsize");
    return recv(to_index(a[0]), a.get<Int>(1, 0));
  }
  if (method == "recvfrom") {
    const auto a = with_flags("bufsize");
    return recvfrom(to_index(a[0]), a.get<Int>(1, 0));
  }
  if (method == "recv_into") {
    const BoundArgs a(method, args, {"buffer", "nbytes", "flags"}, 1);
    return recv_into(a[0], a.get<Int>(1, 0), a.get<Int>(2, 0));
  }
  if (method == "sendto") {
    const BoundArgs a(method, args, {"data", "flags", "address"}, 2);
    return a.has(2) ? sendto(a[0], to_index(a[1]), a[2]) : sendto(a[0], a[1]);
  }
  if (method == "bind") return bind(one("address")), Any();
  if (method == "connect") return connect(one("address")), Any();
  if (method == "connect_ex") return connect_ex(one("address"));
  if (method == "settimeout") return settimeout(one("value")), Any();
  if (method == "setblocking") return setblocking(truthy(one("flag"))), Any();
  if (method == "shutdown") return shutdown(to_index(one("how"))), Any();
  if (method == "listen") return listen(OptInt(BoundArgs(method, args, {"backlog"}, 0)[0])), Any();
  if (method == "setsockopt") {
    const BoundArgs a(method, args, {"level", "option", "value"}, 3);
    return setsockopt(to_index(a[0]), to_index(a[1]), a[2]), Any();
  }
  if (method == "getsockopt") {
    const BoundArgs a(method, args, {"level", "option", "buflen"}, 2);
    if (a.has(2)) return getsockopt(to_index(a[0]), to_index(a[1]), to_index(a[2]));
    return getsockopt(to_index(a[0]), to_index(a[1]));
  }
  if (method == "makefile") {
    const BoundArgs a(method, args, {"mode", "buffering", "encoding", "errors", "newline"}, 0);
    return makefile_any(a.get<Str>(0, "r"), OptInt(a[1]), a.get<Str>(2, None), a.get<Str>(3, None), a.get<Str>(4, None));
  }
  BoundArgs(method, args, {}, 0);  // no arguments from here on
  if (method == "accept") return accept();
  if (method == "close") return close(), Any();
  if (method == "detach") return detach();
  if (method == "dup") return dup();
  if (method == "fileno") return fileno();
  if (method == "getsockname") return getsockname();
  if (method == "getpeername") return getpeername();
  if (method == "gettimeout") return gettimeout();
  if (method == "getblocking") return getblocking();
  return Object::py_call_method(method, args);
}

// ---- Functions -------------------------------------------------------------
inline Any getdefaulttimeout() { return detail::shown_timeout(detail::default_timeout); }
inline void setdefaulttimeout(const Any& timeout) { detail::default_timeout = detail::to_timeout(timeout); }

inline Tuple<Ref<socket>, Ref<socket>> socketpair(const Int& family = c::AF_UNIX_c, const Int& type = c::SOCK_STREAM_c,
                                                  const Int& proto = 0) {
  int fds[2];
  if (::socketpair(static_cast<int>(family.to_i64()), static_cast<int>(type.to_i64() | c::SOCK_CLOEXEC_c),
                   static_cast<int>(proto.to_i64()), fds) != 0)
    detail::fail(errno);
  const auto wrap = [&](int fd) { return make<socket>(family, type, proto, OptInt(Int(fd))); };
  const auto first = wrap(fds[0]);
  return Tuple<Ref<socket>, Ref<socket>>(first, wrap(fds[1]));
}

using AddressInfo = Tuple<Int, Int, Int, Str, Any>;
inline List<AddressInfo> getaddrinfo(const Any& host, const Any& port, const Int& family = 0, const Int& type = 0,
                                     const Int& proto = 0, const Int& flags = 0) {
  addrinfo hints{};
  hints.ai_family = static_cast<int>(family.to_i64());
  hints.ai_socktype = static_cast<int>(type.to_i64());
  hints.ai_protocol = static_cast<int>(proto.to_i64());
  hints.ai_flags = static_cast<int>(flags.to_i64());
  if (!host.is_none() && !host.is_str()) throw_type_error("getaddrinfo() argument 1 must be string or None");
  if (!port.is_none() && !port.is_str() && !port.is_int()) throw_error<OSError>("Int or String expected");
  const std::string name = host.is_none() ? "" : host.as_str().to_std(), service = port.is_none() ? "" : str(port).to_std();
  detail::Found found;
  if (const int code = found.look(host.is_none() ? nullptr : name.c_str(), port.is_none() ? nullptr : service.c_str(), hints))
    detail::fail_lookup(code);
  auto out = List<AddressInfo>::make();
  for (const addrinfo* a = found.first; a; a = a->ai_next) {
    detail::Address address;
    std::memcpy(&address.data, a->ai_addr, a->ai_addrlen);
    address.size = a->ai_addrlen;
    out.append(AddressInfo(Int(a->ai_family), Int(a->ai_socktype), Int(a->ai_protocol),
                           a->ai_canonname ? Str(std::string(a->ai_canonname)) : Str(""), detail::from_address(address)));
  }
  return out;
}

namespace detail {
inline Ref<socket> connect_first(const Any& address, bool given, double timeout, const Any& source) {
  if (len(address) != 2) throw_value_error("create_connection() needs a pair (host, port)");
  const auto item = [&](int i) { return address.object()->py_getitem(Any(Int(i))); };
  const auto found = getaddrinfo(item(0), item(1), 0, c::SOCK_STREAM_c);
  std::optional<Raised> first;
  for (const AddressInfo& info : found) {
    const auto& [family, type, proto, name, place] = info;
    Ref<socket> s;
    try {
      s = make<socket>(family, type, proto);
      if (given) s->settimeout(shown_timeout(timeout));
      if (truthy(source)) s->bind(source);
      s->connect(place);
      return s;
    } catch (const Raised& e) {
      if (!e.is<OSError>()) throw;
      if (!first) first = e;                                  // as Python: the first one is reported
      if (s) s->close();
    }
  }
  if (first) throw *first;
  throw_error<OSError>("getaddrinfo returns an empty list");
}
}  // namespace detail
inline Ref<socket> create_connection(const Any& address) { return detail::connect_first(address, false, -1, None); }
inline Ref<socket> create_connection(const Any& address, const Any& timeout, const Any& source_address = None) {
  return detail::connect_first(address, true, detail::to_timeout(timeout), source_address);
}

inline Ref<socket> create_server(const Any& address, const Int& family = c::AF_INET_c, const OptInt& backlog = None,
                                 bool reuse_port = false) {
  auto s = make<socket>(family, Int(c::SOCK_STREAM_c));
  s->setsockopt(SOL_SOCKET, SO_REUSEADDR, Int(1));
  if (reuse_port) s->setsockopt(SOL_SOCKET, SO_REUSEPORT, Int(1));
  if (family == AF_INET6) s->setsockopt(IPPROTO_IPV6, IPV6_V6ONLY, Int(1));
  try {
    s->bind(address);
  } catch (const Raised& e) {
    if (!e.is<OSError>() || e.is<gaierror>()) throw;
    const auto error = e.as<OSError>();
    raise(make_os_error(error->errno_, fmt("{} (while attempting to bind on address {!r})", error->strerror, address)));
  }
  s->listen(backlog);
  return s;
}

inline Str gethostname() {
  char name[256];
  if (::gethostname(name, sizeof name) != 0) detail::fail(errno);
  return Str(std::string(name));
}
inline Str gethostbyname(const Str& hostname) {
  detail::Address found;
  detail::find_host(detail::host_text(Any(hostname)), c::AF_INET_c, found);
  return cast<Str>(detail::from_address(found).object()->py_getitem(Any(Int(0))));
}
inline Int getservbyname(const Str& name, const Str& protocol = None) {
  const std::string text = name.to_std(), kind = protocol.is_none() ? "" : protocol.to_std();
  const servent* entry = ::getservbyname(text.c_str(), kind.empty() ? nullptr : kind.c_str());
  if (!entry) throw_error<OSError>("service/proto not found");
  return Int(::ntohs(static_cast<std::uint16_t>(entry->s_port)));
}

namespace detail {
template <class T>
T small_number(const Int& x, const char* name, const char* limit) {
  if (x < 0) throw_error<OverflowError>(std::string(name) + "can't convert negative value to unsigned int");
  if (x > std::numeric_limits<T>::max()) throw_error<OverflowError>(limit);
  return static_cast<T>(x.to_i64());
}
}  // namespace detail
inline Int htons(const Int& x) {
  if (x < 0) throw_error<OverflowError>("htons: can't convert negative Python int to C 16-bit unsigned integer");
  return Int(::htons(detail::small_number<std::uint16_t>(x, "", "htons: Python int too large to convert to C 16-bit unsigned integer")));
}
inline Int ntohs(const Int& x) {
  if (x < 0) throw_error<OverflowError>("ntohs: can't convert negative Python int to C 16-bit unsigned integer");
  return Int(::ntohs(detail::small_number<std::uint16_t>(x, "", "ntohs: Python int too large to convert to C 16-bit unsigned integer")));
}
inline Int htonl(const Int& x) {
  return Int(static_cast<std::int64_t>(::htonl(detail::small_number<std::uint32_t>(x, "", "int larger than 32 bits"))));
}
inline Int ntohl(const Int& x) {
  return Int(static_cast<std::int64_t>(::ntohl(detail::small_number<std::uint32_t>(x, "", "int larger than 32 bits"))));
}

inline Bytes inet_pton(const Int& family, const Str& ip) {
  char raw[16];
  if (family != AF_INET && family != AF_INET6) detail::fail(EAFNOSUPPORT);
  if (::inet_pton(static_cast<int>(family.to_i64()), ip.to_std().c_str(), raw) != 1)
    throw_error<OSError>("illegal IP address string passed to inet_pton");
  return Bytes(std::string(raw, family == AF_INET ? 4 : 16));
}
template <class B>
Str inet_ntop(const Int& family, const B& packed) {
  const std::string raw(*py::detail::ByteView(packed));
  if (family != AF_INET && family != AF_INET6) throw_value_error(fmt("unknown address family {}", family).to_std().c_str());
  if (raw.size() != (family == AF_INET ? 4 : 16)) throw_value_error("invalid length of packed IP address string");
  char text[64];
  return Str(std::string(::inet_ntop(static_cast<int>(family.to_i64()), raw.data(), text, sizeof text)));
}
inline Bytes inet_aton(const Str& ip) {
  in_addr raw{};
  if (::inet_aton(ip.to_std().c_str(), &raw) == 0) throw_error<OSError>("illegal IP address string passed to inet_aton");
  return Bytes(std::string(reinterpret_cast<const char*>(&raw), 4));
}
template <class B>
Str inet_ntoa(const B& packed) {
  if ((*py::detail::ByteView(packed)).size() != 4) throw_error<OSError>("packed IP wrong length");
  return inet_ntop(AF_INET, packed);
}

}  // namespace py::socket
