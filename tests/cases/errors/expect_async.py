# expect-error: async generator expression
import asyncio


async def numbers():
    for i in range(3):
        yield i


async def main():
    squares = (n * n async for n in numbers())
    async for s in squares:
        print(s)


asyncio.run(main())
