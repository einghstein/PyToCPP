"""contextlib: small context managers.  @contextmanager itself belongs to the translator.

Not here: ContextDecorator, ExitStack, chdir() and everything asynchronous.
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
