"""What async generators need; pytocpp/async_code.py imports it into every module with async code."""
from __future__ import annotations

from typing import Any

from _weakref import watch

_hooks: list[Any] = []                            # [started(body), abandoned(body)], from the event loop


def set_hooks(started: Any, abandoned: Any) -> None:
    _hooks[:] = [started, abandoned]


class Item:
    """One `yield x` of an async generator; anything else it yields is for the event loop."""

    def __init__(self, value: Any) -> None:
        self.value = value


class Body:
    """The running part of an async generator.  It outlives the generator object, so that the
    event loop can close what a `break` left behind."""

    def __init__(self, code: Any) -> None:
        self.code = code
        self.started = False
        self.ended = False

    async def aclose(self) -> None:
        if self.ended or not self.started:
            self.ended = True
            return
        try:
            await self.go_on(None, GeneratorExit())
        except (GeneratorExit, StopAsyncIteration):
            return
        raise RuntimeError("async generator ignored GeneratorExit")

    def abandoned(self) -> None:
        if self.started and not self.ended and _hooks:
            _hooks[1](self)

    def go_on(self, value: Any, error: Any) -> Any:
        if self.ended:
            if error is not None:
                raise error
            raise StopAsyncIteration
        if not self.started:
            self.started = True
            if _hooks:
                _hooks[0](self)
        while True:
            try:
                got = self.code.throw(error) if error is not None else self.code.send(value)
            except StopIteration:
                self.ended = True
                raise StopAsyncIteration from None
            except BaseException:
                self.ended = True
                raise
            error = None
            if isinstance(got, Item):
                return got.value
            value = None
            try:
                value = yield got
            except BaseException as e:
                error = e


class AsyncGenerator:
    def __init__(self, code: Any) -> None:
        self._body = Body(code)
        watch(self, self._body.abandoned)

    def __aiter__(self) -> AsyncGenerator:
        return self

    async def __anext__(self) -> Any:
        return await self._body.go_on(None, None)

    async def asend(self, value: Any) -> Any:
        return await self._body.go_on(value, None)

    async def athrow(self, error: Any) -> Any:
        return await self._body.go_on(None, error)

    async def aclose(self) -> None:
        await self._body.aclose()
