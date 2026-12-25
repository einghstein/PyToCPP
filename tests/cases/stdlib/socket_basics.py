"""socket: UDP, pairs, timeouts, files, errors and helpers."""
import os
import socket
import tempfile
import threading
import time
from typing import Any

a, b = socket.socketpair()
print(a.send(b"abc"), b.recv(2), b.recv(10))
a.sendall(bytearray(b"xyz"))
buf = bytearray(8)
print(b.recv_into(buf), buf, b.gettimeout())
a.sendall(memoryview(b"0123456789")[2:5])
print(b.recv_into(memoryview(buf)[4:]), buf)
a.sendall(b"peek")
print(b.recv(2, socket.MSG_PEEK), b.recv(100))
b.settimeout(0.05)
start = time.monotonic()
try:
    b.recv(1)
except socket.timeout as e:
    print(type(e).__name__, e, 0.04 < time.monotonic() - start < 2, b.timeout, b.getblocking())
b.setblocking(False)
try:
    b.recv(1)
except BlockingIOError as e:
    print(type(e).__name__, e, b.gettimeout(), b.getblocking())
b.settimeout(None)
a.shutdown(socket.SHUT_WR)
print(b.recv(10), b.recv(10))
b.sendall(b"still\n")
print(a.recv(10))
b.close()
b.close()
print(b.fileno(), b)
for use in (lambda: b.recv(1), lambda: a.sendall(b"x"), lambda: a.recv(-1), lambda: a.settimeout(-1),
            lambda: b.getsockname()):
    try:
        print(use())
    except (OSError, ValueError) as e:
        print(type(e).__name__, e)
a.close()

# files
a, b = socket.socketpair()
with a.makefile("wb") as w:
    print(w.write(b"one\ntwo\r\nthree"), w.writable(), w.readable())
    a.close()
    print(a.fileno() >= 0)
print(a.fileno())
with b.makefile("rb") as r:
    print(r.readline(), r.read(2), r.readline(), r.read(), r.read(), r.readline())
b.close()
for newline in (None, "", "\n", "\r\n"):
    a, b = socket.socketpair()
    a.sendall("a\r\nbé\rc\n€uro\r".encode())
    a.close()
    f = b.makefile("r", encoding="utf-8", newline=newline)
    print(repr(newline), repr(f.readline(2)), repr(f.read(2)), f.readlines())
    f.close()
    try:
        f.read()
    except ValueError as e:
        print(e)
    b.close()
a, b = socket.socketpair()
out = a.makefile("w", newline="\r\n")
print(out.write("hi\nyou\n"))
out.writelines(["x\n", "y\n"])
out.close()
print(b.recv(100))
try:
    a.makefile("x")
except ValueError as e:
    print(e)


def reader(sock: socket.socket, mode: str) -> Any:
    return sock.makefile(mode)


a.sendall(b"l1\nl2\n")
a.close()
print([line for line in reader(b, "rb")])
b.close()

# UDP
with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as one, socket.socket(type=socket.SOCK_DGRAM) as two:
    one.bind(("127.0.0.1", 0))
    two.bind(("localhost", 0))
    print(two.sendto(b"ping", one.getsockname()), two.sendto(b"again", 0, one.getsockname()))
    data, sender = one.recvfrom(1024)
    print(data, sender == two.getsockname(), type(sender).__name__, len(sender))
    print(one.recvfrom(1024)[0])
    one.connect(two.getsockname())
    print(one.getpeername() == two.getsockname(), one.send(b""), two.recv(10))
    print(one.family, one.type == socket.SOCK_DGRAM, f"{two.proto}")
    for bad in (("127.0.0.1", 70000), "nowhere", ("127.0.0.1",), (5, 5)):
        try:
            two.sendto(b"x", bad)
        except (OverflowError, TypeError) as e:
            print(type(e).__name__, e)

# Unix sockets
with tempfile.TemporaryDirectory() as folder:
    path = os.path.join(folder, "s")
    with socket.socket(socket.AF_UNIX) as server:
        server.bind(path)
        server.listen(1)
        with socket.socket(socket.AF_UNIX) as c:
            c.connect(path)
            conn, addr = server.accept()
            c.sendall(b"unix")
            print(conn.recv(9), repr(addr), c.getpeername() == path)
            conn.close()
    try:
        socket.socket(socket.AF_UNIX).connect(path + "x")
    except FileNotFoundError as e:
        print(e)

# IPv6, when there is one
try:
    with socket.create_server(("::1", 0), family=socket.AF_INET6) as six:
        print(len(six.getsockname()), six.getsockname()[0])
except OSError:
    print(4, "::1")

# options and helpers
s = socket.socket()
print(s.getsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR), s.getsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 4))
s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, True)
print(s.getsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY))
s.settimeout(0.05)
s.bind(("127.0.0.1", 0))
s.listen(1)
try:
    s.accept()
except TimeoutError as e:
    print("accept", e)
taken = s.getsockname()
try:
    socket.create_server(taken)
except OSError as e:
    print(str(e).replace(str(taken[1]), "PORT"), e.errno == 98)
copy = s.dup()
s.close()
print(copy.getsockname() == taken, copy.gettimeout())
raw = copy.detach()
back = socket.socket(fileno=raw)
print(back.fileno() == raw, back.type, back.family == socket.AF_INET)
back.close()
print(socket.htons(80), socket.ntohl(1), socket.inet_aton("10.0.0.1"), socket.inet_ntoa(b"\x7f\0\0\1"))
print(socket.inet_pton(socket.AF_INET6, "::1"), socket.inet_ntop(socket.AF_INET6, bytes(15) + b"\2"))
print(socket.gethostbyname("127.0.0.1"), len(socket.gethostname()) > 0, socket.getdefaulttimeout())
print(socket.getaddrinfo("127.0.0.1", 80, type=socket.SOCK_STREAM, proto=6)[0][4])
try:
    socket.getaddrinfo("no.such.host.invalid", 80, flags=socket.AI_NUMERICHOST)
except socket.gaierror as e:
    print(type(e).__name__, e, e.errno == socket.EAI_NONAME, isinstance(e, OSError))
for wrong in (lambda: socket.inet_aton("x"), lambda: socket.inet_pton(socket.AF_INET, "1"), lambda: socket.htons(-1)):
    try:
        wrong()
    except (socket.error, OverflowError) as e:
        print(type(e).__name__, e)

# a timeout while another thread works, and through Any
x, y = socket.socketpair()
things: list[Any] = [x, 5]


def later() -> None:
    time.sleep(0.05)
    y.sendall(b"late")


t = threading.Thread(target=later)
t.start()
things[0].settimeout(5)
print(things[0].recv(10), things[0].gettimeout())
t.join()
NO_DATA = "a name that C uses, too"
print(NO_DATA)
