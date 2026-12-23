import queue
import threading
import time

inbox = queue.Queue()
processed = []


def server():
    while True:
        message = inbox.get()
        processed.append(message.upper())
        inbox.task_done()


t = threading.Thread(target=server, daemon=True)
print("daemon:", t.daemon)
t.start()
for word in ["ping", "pong", "quit"]:
    inbox.put(word)
inbox.join()
print(processed)
print(t.is_alive())


def sleeper():
    time.sleep(30)
    print("never printed")


s = threading.Thread(target=sleeper)
s.daemon = True
s.start()
s.join(timeout=0.02)
print("still alive:", s.is_alive())
print("main done")
