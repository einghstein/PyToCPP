import asyncio
async def job(n, d):
    await asyncio.sleep(d)
    return n * n
async def twice(x: int) -> int:
    return (await job(x, 0)) * 2
class Res:
    async def __aenter__(self):
        print("enter"); await asyncio.sleep(0); return self
    async def __aexit__(self, k, v, t):
        print("exit", k.__name__ if k else None, v); return k is not None and isinstance(v, ValueError)
async def ticks(n):
    for i in range(n):
        await asyncio.sleep(0.001)
        yield i
async def main():
    print(await asyncio.gather(*(job(i, 0.001 * (3 - i)) for i in range(3))))
    print(await twice(4) + 1)
    async with Res() as r:
        print("in", type(r).__name__)
    async with Res():
        raise ValueError("no")
    async for t in ticks(3): print(t, end=" ")
    else: print("end")
    print([x * 2 async for x in ticks(3) if x != 1], [await job(i, 0) for i in range(3)], {k: await twice(k) for k in (1, 2)})
    t = asyncio.create_task(job(7, 10), name="slow")
    await asyncio.sleep(0)
    t.cancel()
    try: await t
    except asyncio.CancelledError: print("cancelled", t.cancelled(), t.get_name())
    try: await asyncio.wait_for(asyncio.sleep(5), 0.01)
    except asyncio.TimeoutError: print("timeout")
asyncio.run(main())
