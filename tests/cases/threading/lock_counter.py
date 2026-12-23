import threading

counter = 0
lock = threading.Lock()
per_thread = {}


def work(name, amount):
    global counter
    for _ in range(amount):
        with lock:
            counter += 1
    with lock:
        per_thread[name] = amount


threads = [threading.Thread(target=work, args=(f"t{i}", 2000 + i * 100)) for i in range(6)]
for t in threads:
    t.start()
for t in threads:
    t.join()
print("counter", counter)
print(sorted(per_thread.items()))
print([t.is_alive() for t in threads])
rlock = threading.RLock()


def nested(depth):
    with rlock:
        return depth if depth == 0 else depth + nested(depth - 1)


print(nested(10))
print(lock.acquire(blocking=False), lock.locked(), lock.acquire(blocking=False))
lock.release()
print(lock.locked())
