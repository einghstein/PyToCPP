import threading


class Summer(threading.Thread):
    def __init__(self, name: str, numbers: list[int]) -> None:
        super().__init__(name=name)
        self.numbers = numbers
        self.result: int = 0

    def run(self) -> None:
        for n in self.numbers:
            self.result += n
        self.who: str = threading.current_thread().name


data: list[int] = list(range(1, 1001))
workers: list[Summer] = [Summer(f"worker-{i}", data[i::4]) for i in range(4)]
for w in workers:
    w.start()
for w in workers:
    w.join()
for w in workers:
    print(w.name, w.who, len(w.numbers), w.result, w.is_alive())
print("total", sum(w.result for w in workers))
print(threading.current_thread().name)
