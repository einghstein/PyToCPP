import threading
class Log:
    def __init__(self):
        self.lines = []
    def log(self, text):
        self.lines.append(f"{self.prefix}{text}")
    prefix = "> "
class Worker(threading.Thread, Log):
    def __init__(self, n):
        threading.Thread.__init__(self, name=f"w{n}")
        Log.__init__(self)
        self.n = n
    def run(self):
        for i in range(self.n):
            self.log(f"{self.name} {i}")
class Counted:
    made = 0
    def note(self):
        Counted.made += 1
        return Counted.made
class Quick(Counted, threading.Thread):
    def __init__(self):
        super().__init__()
        self.result = 0
    def run(self):
        self.result = sum(range(100)) + self.note()
ws = [Worker(n) for n in (1, 3)]
q = Quick()
for w in [*ws, q]: w.start()
for w in [*ws, q]: w.join()
print([w.lines for w in ws], q.result, q.is_alive(), isinstance(q, threading.Thread))
