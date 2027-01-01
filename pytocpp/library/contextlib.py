"""contextlib: small context managers.  @contextmanager itself belongs to the translator.

Not here: ContextDecorator, ExitStack, AsyncExitStack and chdir().
"""
from __future__ import annotations

import sys
from typing import Any


class nullcontext:
    def __init__(self, enter_result: Any = None) -> None:
        self.enter_result = enter_result

    def __enter__(self) -> Any:
        return self.enter_result

    def __exit__(self, kind: Any, value: Any, trace: Any) -> None:
        pass


class closing:
    def __init__(self, thing: Any) -> None:
        self.thing = thing

    def __enter__(self) -> Any:
        return self.thing

    def __exit__(self, kind: Any, value: Any, trace: Any) -> None:
        self.thing.close()


class suppress:
    def __init__(self, *exceptions: Any) -> None:
        self._exceptions = exceptions

    def __enter__(self) -> None:
        pass

    def __exit__(self, kind: Any, value: Any, trace: Any) -> bool:
        return value is not None and isinstance(value, self._exceptions)


class redirect_stdout:
    def __init__(self, new_target: Any) -> None:
        self._new_target = new_target
        self._old_targets: list[Any] = []

    def __enter__(self) -> Any:
        self._old_targets.append(sys.stdout)
        sys.stdout = self._new_target
        return self._new_target

    def __exit__(self, kind: Any, value: Any, trace: Any) -> None:
        sys.stdout = self._old_targets.pop()


class redirect_stderr:
    def __init__(self, new_target: Any) -> None:
        self._new_target = new_target
        self._old_targets: list[Any] = []

    def __enter__(self) -> Any:
        self._old_targets.append(sys.stderr)
        sys.stderr = self._new_target
        return self._new_target

    def __exit__(self, kind: Any, value: Any, trace: Any) -> None:
        sys.stderr = self._old_targets.pop()


class aclosing:
    def __init__(self, thing: Any) -> None:
        self.thing = thing

    async def __aenter__(self) -> Any:
        return self.thing

    async def __aexit__(self, kind: Any, value: Any, trace: Any) -> None:
        await self.thing.aclose()


class _AsyncManager:
    """What a function decorated with @asynccontextmanager returns."""

    def __init__(self, items: Any) -> None:
        self._items = items

    async def __aenter__(self) -> Any:
        try:
            return await self._items.__anext__()
        except StopAsyncIteration:
            raise RuntimeError("generator didn't yield") from None

    async def __aexit__(self, kind: Any, value: Any, trace: Any) -> bool:
        if value is None:
            try:
                await self._items.__anext__()
            except StopAsyncIteration:
                return False
            raise RuntimeError("generator didn't stop")
        try:
            await self._items.athrow(value)
        except StopAsyncIteration as e:
            return e is not value
        except BaseException as e:
            if e is not value:
                raise
            return False
        raise RuntimeError("generator didn't stop after athrow()")


def asynccontextmanager(func: Any) -> Any:
    def helper(*args: Any, **kwargs: Any) -> Any:
        return _AsyncManager(func(*args, **kwargs))
    return helper
