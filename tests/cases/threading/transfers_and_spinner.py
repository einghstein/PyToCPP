import threading
import time
from queue import Queue


class Account:
    def __init__(self, balance):
        self.balance = balance
        self.lock = threading.Lock()

    def transfer(self, other, amount):
        first, second = sorted([self, other], key=id)
        with first.lock, second.lock:
            if self.balance < amount:
                raise ValueError("insufficient funds")
            self.balance -= amount
            other.balance += amount


a, b = Account(1000), Account(1000)
failures = []


def worker(src, dst, n):
    for i in range(n):
        try:
            src.transfer(dst, 7)
        except ValueError as e:
            failures.append(str(e))


threads = [threading.Thread(target=worker, args=(a, b, 400)), threading.Thread(target=worker, args=(b, a, 400))]
for t in threads:
    t.start()
for t in threads:
    t.join()
print("total", a.balance + b.balance, all(f == "insufficient funds" for f in failures))

jobs, results = Queue(maxsize=3), []


def consumer(name):
    while True:
        item = jobs.get()
        if item is None:
            break
        time.sleep(0.001)
        results.append((item, item ** 2))
        jobs.task_done()


pool = [threading.Thread(target=consumer, args=(f"c{i}",)) for i in range(4)]
for t in pool:
    t.start()
for n in range(20):
    jobs.put(n)
jobs.join()
for _ in pool:
    jobs.put(None)
for t in pool:
    t.join()
print(sorted(results)[-3:], len(results), threading.active_count())
stop = False


def spinner():
    n = 0
    while not stop:
        n += 1
    print("spinner stopped", n > 0)


t = threading.Thread(target=spinner)
t.start()
time.sleep(0.02)
stop = True
t.join()
