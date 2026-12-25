"""socket: TCP servers and clients, with threads."""
import socket
import threading


def recv_exactly(conn: socket.socket, n: int) -> bytes:
    parts = []
    while n > 0:
        chunk = conn.recv(min(n, 4096))
        if not chunk:
            raise ConnectionError("closed early")
        parts.append(chunk)
        n -= len(chunk)
    return b"".join(parts)


class EchoServer:
    def __init__(self) -> None:
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.sock.bind(("127.0.0.1", 0))
        self.sock.listen()
        self.host, self.port = self.sock.getsockname()
        self.seen: list[str] = []
        self.thread = threading.Thread(target=self.serve)

    def serve(self) -> None:
        while True:
            conn, addr = self.sock.accept()
            with conn:
                self.seen.append(addr[0])
                size = int.from_bytes(recv_exactly(conn, 4), "big")
                if size == 0:
                    break
                data = recv_exactly(conn, size)
                conn.sendall(size.to_bytes(4, "big") + data.upper())


def ask(address, text: str) -> str:
    with socket.create_connection(address, timeout=5) as s:
        data = text.encode()
        s.sendall(len(data).to_bytes(4, "big"))
        if not data:
            return ""
        s.sendall(data)
        return recv_exactly(s, int.from_bytes(recv_exactly(s, 4), "big")).decode()


server = EchoServer()
server.thread.start()
address = (server.host, server.port)
print(ask(address, "hello"))
big = "x" * 1_000_000
print(ask(address, big) == big.upper())
results = {}


def client(i: int) -> None:
    results[i] = ask(address, f"client {i}")


threads = [threading.Thread(target=client, args=(i,)) for i in range(8)]
for t in threads:
    t.start()
for t in threads:
    t.join()
print(sorted(results.items()))
ask(address, "")
server.thread.join()
print(server.seen, server.sock.getsockname() == address)
server.sock.close()
try:
    socket.create_connection(address, timeout=2)
except ConnectionRefusedError as e:
    print(type(e).__name__, e, e.errno)
s = socket.socket()
print(s.connect_ex(address))
s.close()


# a line protocol over makefile()
def calculator(listener):
    conn, _ = listener.accept()
    with conn, conn.makefile("rw", encoding="utf-8", newline="\n") as f:
        for line in f:
            if line.strip() == "quit":
                print("bye", file=f)
                break
            a, op, b = line.split()
            f.write(f"{int(a) + int(b) if op == '+' else int(a) * int(b)} ü\n")
            f.flush()


with socket.create_server(("127.0.0.1", 0)) as listener:
    worker = threading.Thread(target=calculator, args=(listener,))
    worker.start()
    with socket.create_connection(listener.getsockname()) as c:
        lines = c.makefile("r", encoding="utf-8")
        for q in ["2 + 3", "6 * 7", "quit"]:
            c.sendall(q.encode() + b"\r\n")
            print(repr(lines.readline()))
        print(repr(lines.readline()), lines.closed)
        lines.close()
    worker.join()
