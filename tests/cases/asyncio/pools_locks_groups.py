"""Worker pool, pipeline, errors, groups, locks, events, conditions, priority queues, context managers."""
import asyncio, time
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
@dataclass(order=True)
class Job:
    pri: int
    name: str = field(compare=False)
class Bank:
    def __init__(self): self.money = {"a": 100, "b": 50}; self.lock = asyncio.Lock()
    async def move(self, src, dst, n):
        async with self.lock:
            if self.money[src] < n: raise ValueError(f"{src} has only {self.money[src]}")
            have = self.money[src]
            await asyncio.sleep(0.001)
            self.money[src] = have - n
            self.money[dst] += n
        return n
async def worker(name, q, out):
    while True:
        job = await q.get()
        try:
            await asyncio.sleep(0.001 * job.pri)
            out.append((name, job.name))
        finally:
            q.task_done()
@asynccontextmanager
async def conn(name):
    print("open", name)
    try:
        yield name.upper()
    except KeyError as e:
        print("conn saw", repr(e)); raise
    finally:
        await asyncio.sleep(0)
        print("close", name)
async def fail(after, msg):
    await asyncio.sleep(after); raise RuntimeError(msg)
async def limited(sem, i, log):
    async with sem:
        log.append(f"+{i}"); await asyncio.sleep(0.002); log.append(f"-{i}")
async def find(xs, want):
    for x in xs:
        async with asyncio.timeout(1):
            await asyncio.sleep(0)
            if x == want: return x * 10
            if x < 0: continue
            if x == 99: break
    return None
class Countdown:
    def __init__(self, n): self.n = n
    def __aiter__(self): return self
    async def __anext__(self):
        if self.n == 0: raise StopAsyncIteration
        self.n -= 1; await asyncio.sleep(0); return self.n
class Waitable:
    def __await__(self):
        yield from asyncio.sleep(0).__await__() if False else iter(())
        return "waited"
async def main() -> None:
    bank = Bank()
    print(await asyncio.gather(bank.move("a", "b", 60), bank.move("a", "b", 60), bank.move("b", "a", 5), return_exceptions=True), bank.money)
    q: asyncio.PriorityQueue[Job] = asyncio.PriorityQueue(); out = []
    for p, n in [(3, "c"), (1, "a"), (2, "b"), (5, "e")]: q.put_nowait(Job(p, n))
    ws = [asyncio.create_task(worker(f"w{i}", q, out)) for i in range(2)]
    await q.join()
    for w in ws: w.cancel()
    print(out, await asyncio.gather(*ws, return_exceptions=True), q.empty())
    async with conn("db") as c: print("use", c)
    try:
        async with conn("x"), conn("y") as y:
            print(y); raise KeyError("k")
    except KeyError: print("outer")
    try:
        async with asyncio.TaskGroup() as tg:
            tg.create_task(fail(0.001, "one")); t2 = tg.create_task(asyncio.sleep(5))
    except* RuntimeError as eg:
        print("group", eg, [str(e) for e in eg.exceptions], t2.cancelled())
    try:
        async with asyncio.TaskGroup() as tg:
            ts = [tg.create_task(asyncio.sleep(0.001 * i, i)) for i in range(3)]
        print([t.result() for t in ts])
    except* ValueError: print("never")
    log = []; sem = asyncio.Semaphore(2)
    await asyncio.gather(*[limited(sem, i, log) for i in range(4)]); print(log)
    print(await find([1, 2, 3], 2), await find([-1, 5], 7), await find([99, 2], 2))
    print([n async for n in Countdown(3)], await Waitable())
    ev = asyncio.Event()
    async def setter(): await asyncio.sleep(0.001); ev.set(); return "set"
    st = asyncio.create_task(setter()); await ev.wait(); print(ev.is_set(), await st)
    cond = asyncio.Condition(); items = []
    async def consumer():
        async with cond:
            await cond.wait_for(lambda: len(items) >= 2); return sum(items)
    async def producer():
        for i in (4, 5):
            async with cond: items.append(i); cond.notify_all()
            await asyncio.sleep(0)
    r, _ = await asyncio.gather(consumer(), producer()); print(r)
    done, pending = await asyncio.wait([asyncio.create_task(asyncio.sleep(0.001, "fast")), asyncio.create_task(asyncio.sleep(1, "slow"))], return_when=asyncio.FIRST_COMPLETED)
    print([d.result() for d in done], len(pending)); [p.cancel() for p in pending]
    for f in asyncio.as_completed([asyncio.sleep(0.004, "B"), asyncio.sleep(0.001, "A")]): print(await f, end=" ")
    print()
    try: await asyncio.gather(fail(0.001, "boom"), asyncio.sleep(0.002))
    except RuntimeError as e: print("caught", e)
    t0 = time.perf_counter(); await asyncio.gather(*(asyncio.sleep(0.05) for _ in range(50))); print(time.perf_counter() - t0 < 0.5)
    loop = asyncio.get_running_loop(); fut = loop.create_future(); loop.call_later(0.001, fut.set_result, 42); print(await fut)
    async def inner():
        try: await asyncio.sleep(10)
        except asyncio.CancelledError: print("cleanup"); raise
    try: await asyncio.wait_for(inner(), 0.005)
    except TimeoutError as e: print("TO", type(e).__name__, type(e.__cause__).__name__)
    print(await asyncio.shield(asyncio.sleep(0.001, "sh")), asyncio.current_task().get_name())
if __name__ == "__main__":
    asyncio.run(main())
