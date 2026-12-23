import threading
import time

results: list[tuple[str, int]] = []
lock = threading.Lock()


def count_vowels(word: str, delay: float) -> None:
    time.sleep(delay)
    n = sum(1 for ch in word if ch in "aeiou")
    with lock:
        results.append((word, n))


words: list[str] = "concurrency makes ordering unpredictable unless you sort the output".split()
threads: list[threading.Thread] = []
for i, word in enumerate(words):
    thread = threading.Thread(target=count_vowels, args=(word, (len(words) - i) * 0.001))
    threads.append(thread)
    thread.start()
for thread in threads:
    thread.join()
for word, n in sorted(results, key=lambda r: (-r[1], r[0])):
    print(f"{word:<14}{n}")
print(len(results), sum(n for _, n in results))

barrier_hits: list[int] = []
semaphore = threading.Semaphore(2)


def limited(i: int) -> None:
    with semaphore:
        with lock:
            barrier_hits.append(i)


pool = [threading.Thread(target=limited, args=(i,)) for i in range(8)]
for p in pool:
    p.start()
for p in pool:
    p.join()
print(sorted(barrier_hits))
