"""Bank with threads, an event bus, an observer mixin, generators as coroutines, a LRU store."""
import threading, queue, time, re, sys
from collections import OrderedDict, namedtuple
from concurrent.futures import ThreadPoolExecutor, as_completed
from functools import wraps, lru_cache
from datetime import date, timedelta, datetime

Event = namedtuple("Event", "kind account amount", defaults=[0])

def logged(level="info"):
    def deco(fn):
        @wraps(fn)
        def inner(self, *args, **kwargs):
            try:
                result = fn(self, *args, **kwargs)
            except BankError as e:
                self.audit.append(f"{level}:{fn.__name__}{args} !{e.code}")
                raise
            self.audit.append(f"{level}:{fn.__name__}{args}")
            return result
        return inner
    return deco

class BankError(Exception):
    code = "E0"
    def __str__(self): return f"[{self.code}] {super().__str__()}"
class NoFunds(BankError): code = "E1"
class Unknown(BankError): code = "E2"

class Observable:
    def __init__(self): self._subs = {}
    def subscribe(self, kind, fn): self._subs.setdefault(kind, []).append(fn); return lambda: self._subs[kind].remove(fn)
    def emit(self, event):
        for fn in [*self._subs.get(event.kind, []), *self._subs.get("*", [])]: fn(event)

class Bank(Observable):
    def __init__(self, **start):
        super().__init__()
        self.accounts = dict(start); self.audit = []; self.lock = threading.RLock()
    def __contains__(self, name): return name in self.accounts
    def __getitem__(self, name):
        try: return self.accounts[name]
        except KeyError: raise Unknown(name) from None
    def __iter__(self): return iter(sorted(self.accounts))
    def __len__(self): return len(self.accounts)
    @logged()
    def deposit(self, name, amount):
        with self.lock:
            self.accounts[name] = self[name] + amount
        self.emit(Event("deposit", name, amount))
        return self.accounts[name]
    @logged("warn")
    def withdraw(self, name, amount):
        with self.lock:
            if self[name] < amount: raise NoFunds(f"{name} has {self[name]}, needs {amount}")
            self.accounts[name] -= amount
        self.emit(Event("withdraw", name, amount))
    def move(self, a, b, amount):
        with self.lock:
            self.withdraw(a, amount)
            try: self.deposit(b, amount)
            except BankError:
                self.accounts[a] += amount
                raise

class LRU:
    def __init__(self, size): self.size, self.data, self.hits, self.misses = size, OrderedDict(), 0, 0
    def get(self, key, make):
        if key in self.data: self.hits += 1; self.data.move_to_end(key); return self.data[key]
        self.misses += 1; value = self.data[key] = make(key)
        if len(self.data) > self.size: self.data.popitem(last=False)
        return value

def running_mean():
    total = n = 0
    mean = None
    while True:
        x = yield mean
        if x is None: return (n, mean)
        total += x; n += 1; mean = total / n

def average(values):
    gen = running_mean(); next(gen)
    for v in values: gen.send(v)
    try: gen.send(None)
    except StopIteration as stop: return stop.value

def parse(line):
    m = re.fullmatch(r"(?P<cmd>\w+)\s+(?P<who>[a-z]+)(?:->(?P<to>[a-z]+))?\s+(?P<amt>\d+(?:\.\d\d)?)", line)
    if not m: raise SyntaxError(f"bad line {line!r}")
    return m["cmd"], m["who"], m["to"], float(m["amt"])

bank = Bank(ann=100.0, bob=50.0)
seen = []
stop = bank.subscribe("deposit", seen.append)
bank.subscribe("*", lambda e: seen.append(e._asdict()) if e.amount > 30 else None)
for line in ["deposit ann 25.50", "move ann->bob 40", "withdraw bob 500", "move ann->zed 5", "deposit zed 1", "oops", "withdraw ann 0.50"]:
    try:
        cmd, who, to, amt = parse(line)
        r = getattr(bank, cmd)(who, amt) if to is None else bank.move(who, to, amt)
        print(line, "=>", r)
    except NoFunds as e: print("no funds:", e, e.code, isinstance(e, BankError))
    except (Unknown, SyntaxError) as e: print(type(e).__name__, e, e.args)
stop(); bank.deposit("bob", 1000); bank.deposit("ann", 1000)
print(seen, bank.audit, list(bank), len(bank), "ann" in bank, sep="\n")
def work(i):
    for _ in range(50): bank.move(*(("ann", "bob") if i % 2 else ("bob", "ann")), 1)
    return i
with ThreadPoolExecutor(max_workers=4) as pool:
    print(sorted(f.result() for f in as_completed([pool.submit(work, i) for i in range(6)])), sum(bank.accounts.values()), len(bank.audit))
q, out = queue.Queue(), []
def consumer():
    while (item := q.get()) is not None: out.append(item ** 2); q.task_done()
t = threading.Thread(target=consumer, name="consumer", daemon=True); t.start()
for i in range(5): q.put(i)
q.put(None); t.join(); print(out, t.name, t.is_alive())
c = LRU(2); print([c.get(k, str.upper) for k in "abacab"], c.hits, c.misses, list(c.data))
print(average([1, 2, 6]), average([]))
d = date(2024, 2, 28); print([str(d + timedelta(days=i)) for i in range(3)], (date(2025, 1, 1) - d).days, d.strftime("%d.%m.%Y %A"), datetime(2024, 5, 6, 7, 8).isoformat(), d < date.max, d.replace(month=3).weekday())
@lru_cache(maxsize=None)
def ways(n, coins=(50, 20, 10, 5, 2, 1)): return 1 if n == 0 else 0 if n < 0 or not coins else ways(n - coins[0], coins) + ways(n, coins[1:])
print(ways(100), ways.cache_info().currsize > 100); print("done", file=sys.stderr)
