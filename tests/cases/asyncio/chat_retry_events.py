"""Chat simulation, rate limiter, retry, event bus, async iterators with state; errors that leave main()."""
import asyncio
import random
from abc import ABC, abstractmethod
from collections import defaultdict
from functools import wraps
from typing import Any, AsyncIterator, Awaitable, Callable, Optional

def retry(times: int):
    def deco(f):
        @wraps(f)
        async def inner(*args, **kwargs):
            for i in range(times):
                try:
                    return await f(*args, **kwargs)
                except ConnectionError as e:
                    print(f"try {i + 1} failed: {e}")
                    await asyncio.sleep(0)
            raise ConnectionError("gave up")
        return inner
    return deco

class Flaky:
    def __init__(self, fails: int) -> None:
        self.left = fails
    @retry(3)
    async def get(self, key: str) -> str:
        if self.left:
            self.left -= 1
            raise ConnectionError(key)
        return key * 2

class Handler(ABC):
    @abstractmethod
    async def handle(self, event: str) -> Optional[str]: ...

class Upper(Handler):
    async def handle(self, event: str) -> Optional[str]:
        await asyncio.sleep(0)
        return event.upper()

class Quiet(Handler):
    async def handle(self, event: str) -> Optional[str]:
        return None

class Bus:
    def __init__(self) -> None:
        self.subs: dict[str, list[Callable[[Any], Awaitable[None]]]] = defaultdict(list)
    def on(self, name: str):
        def add(f):
            self.subs[name].append(f)
            return f
        return add
    async def emit(self, name: str, value: Any) -> int:
        for f in self.subs[name]:
            await f(value)
        return len(self.subs[name])

bus = Bus()
@bus.on("msg")
async def log_it(v):
    print("log", v)
@bus.on("msg")
async def count_it(v):
    await asyncio.sleep(0)
    print("count", len(v))

class Room:
    def __init__(self) -> None:
        self.queues: dict[str, asyncio.Queue] = {}
        self.history: list[tuple[str, str]] = []
    def join(self, who: str) -> asyncio.Queue:
        self.queues[who] = asyncio.Queue(maxsize=2)
        return self.queues[who]
    async def say(self, who: str, text: str) -> None:
        self.history.append((who, text))
        for name, q in self.queues.items():
            if name != who:
                await q.put((who, text))
    async def leave(self, who: str) -> None:
        await self.queues.pop(who).put(None)

async def listen(name: str, q: asyncio.Queue) -> int:
    n = 0
    while (m := await q.get()) is not None:
        who, text = m
        print(f"[{name}] {who}: {text}")
        n += 1
    return n

async def numbers(n: int) -> AsyncIterator[int]:
    try:
        for i in range(n):
            yield i
            await asyncio.sleep(0)
    finally:
        print("numbers closed")

async def fib(n: int) -> int:
    if n < 2:
        return n
    return await fib(n - 1) + await fib(n - 2)

async def main() -> int:
    print(await Flaky(2).get("ab"))
    try:
        await Flaky(5).get("zz")
    except ConnectionError as e:
        print("error:", e)
    for h in (Upper(), Quiet()):
        r = await h.handle("hey")
        print(r if r is not None else "-")
    print(await bus.emit("msg", "hello"), await bus.emit("none", 0))
    room = Room()
    tasks = [asyncio.create_task(listen(n, room.join(n))) for n in ("ann", "bob")]
    for i, who in enumerate(["ann", "bob", "ann", "ann", "bob"]):
        await room.say(who, f"line {i}")
    await room.leave("ann")
    await room.leave("bob")
    print(await asyncio.gather(*tasks), len(room.history))
    async for i in numbers(5):
        if i == 2:
            break
    gen = numbers(3)
    print(await anext(gen), await gen.__anext__())
    await gen.aclose()
    total = 0
    async for i in numbers(4):
        total += i
    print(total, await fib(10))
    results: list[int] = await asyncio.gather(*(fib(i) for i in range(6)))
    print(sum(results), max(results), [r + 1 for r in results])
    first, *rest = await asyncio.gather(fib(3), fib(4), fib(5))
    print(first, rest)
    lock = asyncio.Lock()
    async with lock:
        print(lock.locked())
        if await fib(4) == 3 and not await fib(0):
            return 7
    return 8

print(asyncio.run(main()))
async def bad():
    await asyncio.sleep(0)
    raise LookupError("end")
asyncio.run(bad())
