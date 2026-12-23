import queue
import threading

jobs: queue.Queue[int] = queue.Queue(maxsize=4)
results: queue.Queue[tuple[int, int]] = queue.Queue()
STOP: int = -1
WORKERS: int = 3


def producer(count: int) -> None:
    for i in range(count):
        jobs.put(i)
    for _ in range(WORKERS):
        jobs.put(STOP)


def consumer() -> None:
    while True:
        item = jobs.get()
        if item == STOP:
            jobs.task_done()
            break
        results.put((item, item * item))
        jobs.task_done()


threads: list[threading.Thread] = [threading.Thread(target=consumer) for _ in range(WORKERS)]
feeder = threading.Thread(target=producer, args=(50,))
for t in threads:
    t.start()
feeder.start()
feeder.join()
jobs.join()
for t in threads:
    t.join()
collected: list[tuple[int, int]] = []
while not results.empty():
    collected.append(results.get())
collected.sort()
print(len(collected), collected[:5], collected[-3:])
print(sum(sq for _, sq in collected))
print(jobs.qsize(), results.qsize())
try:
    results.get_nowait()
except queue.Empty:
    print("empty")
