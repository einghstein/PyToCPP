import threading

start = threading.Event()
ready = threading.Condition()
items = []
log = []
log_lock = threading.Lock()


def waiter(i):
    start.wait()
    with log_lock:
        log.append(f"waiter {i} released")


waiters = [threading.Thread(target=waiter, args=(i,)) for i in range(4)]
for t in waiters:
    t.start()
print("set before:", start.is_set())
start.set()
for t in waiters:
    t.join()
print("set after:", start.is_set())
for line in sorted(log):
    print(line)

consumed = []


def consumer():
    while True:
        with ready:
            ready.wait_for(lambda: items)
            item = items.pop(0)
        if item is None:
            return
        consumed.append(item)


c = threading.Thread(target=consumer)
c.start()
for value in ["a", "b", "c", None]:
    with ready:
        items.append(value)
        ready.notify_all()
c.join()
print(consumed, items)
start.clear()
print(start.is_set(), start.wait(timeout=0.01))
