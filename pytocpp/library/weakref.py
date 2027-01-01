"""weakref, after CPython's.  The references themselves are C++ (mod__weakref.hpp).

An object dies when its last reference goes: there is no garbage collector, so a cycle of
objects lives on unless one of its links is a weak reference.  Not here: proxy() and
references to functions, methods and classes (WeakMethod).
"""
from __future__ import annotations

import atexit
from typing import Any, Iterator

from _weakref import getweakrefcount, getweakrefs, ref

ReferenceType = ref


class WeakValueDictionary:
    def __init__(self, other: Any = (), /, **kw: Any) -> None:
        self.data: dict[Any, Any] = {}
        self.update(other, **kw)

    def _live(self) -> list[Any]:
        found: list[Any] = []
        for key, wr in list(self.data.items()):
            o = wr()
            if o is not None:
                found.append((key, o))
        return found

    def __getitem__(self, key: Any) -> Any:
        o = self.data[key]()
        if o is None:
            raise KeyError(key)
        return o

    def __setitem__(self, key: Any, value: Any) -> None:
        data = self.data

        def remove(wr: Any) -> None:
            if data.get(key) is wr:
                del data[key]
        self.data[key] = ref(value, remove)

    def __delitem__(self, key: Any) -> None:
        del self.data[key]

    def __len__(self) -> int:
        return len(self.data)

    def __contains__(self, key: Any) -> bool:
        return key in self.data and self.data[key]() is not None

    def __iter__(self) -> Iterator[Any]:
        return iter([k for k, _ in self._live()])

    def __repr__(self) -> str:
        return f"<WeakValueDictionary at {id(self):#x}>"

    def get(self, key: Any, default: Any = None) -> Any:
        if key not in self.data:
            return default
        o = self.data[key]()
        return default if o is None else o

    def keys(self) -> Iterator[Any]:
        return iter([k for k, _ in self._live()])

    def values(self) -> Iterator[Any]:
        return iter([v for _, v in self._live()])

    def items(self) -> Iterator[Any]:
        return iter(self._live())

    def pop(self, key: Any, *args: Any) -> Any:
        o = self.get(key)
        if o is None:
            if args:
                return args[0]
            raise KeyError(key)
        del self.data[key]
        return o

    def popitem(self) -> Any:
        while True:
            key, wr = self.data.popitem()
            o = wr()
            if o is not None:
                return key, o

    def setdefault(self, key: Any, default: Any = None) -> Any:
        o = self.get(key)
        if o is None:
            self[key] = default
            return default
        return o

    def update(self, other: Any = None, /, **kwargs: Any) -> None:
        if other is not None:
            for key, value in (other.items() if hasattr(other, "items") else other):
                self[key] = value
        for key in kwargs:
            self[key] = kwargs[key]

    def clear(self) -> None:
        self.data.clear()

    def copy(self) -> WeakValueDictionary:
        return WeakValueDictionary(self._live())

    def valuerefs(self) -> list[Any]:
        return list(self.data.values())


class WeakKeyDictionary:
    def __init__(self, dict: Any = None) -> None:
        self.data: dict[Any, Any] = {}
        if dict is not None:
            self.update(dict)

    def _remove(self) -> Any:
        data = self.data

        def remove(wr: Any) -> None:
            data.pop(wr, None)
        return remove

    def _live(self) -> list[Any]:
        found: list[Any] = []
        for wr, value in list(self.data.items()):
            o = wr()
            if o is not None:
                found.append((o, value))
        return found

    def __getitem__(self, key: Any) -> Any:
        return self.data[ref(key)]

    def __setitem__(self, key: Any, value: Any) -> None:
        self.data[ref(key, self._remove())] = value

    def __delitem__(self, key: Any) -> None:
        del self.data[ref(key)]

    def __len__(self) -> int:
        return len(self.data)

    def __contains__(self, key: Any) -> bool:
        return ref(key) in self.data

    def __iter__(self) -> Iterator[Any]:
        return iter([k for k, _ in self._live()])

    def __repr__(self) -> str:
        return f"<WeakKeyDictionary at {id(self):#x}>"

    def get(self, key: Any, default: Any = None) -> Any:
        return self.data.get(ref(key), default)

    def keys(self) -> Iterator[Any]:
        return iter([k for k, _ in self._live()])

    def values(self) -> Iterator[Any]:
        return iter([v for _, v in self._live()])

    def items(self) -> Iterator[Any]:
        return iter(self._live())

    def pop(self, key: Any, *args: Any) -> Any:
        return self.data.pop(ref(key), args[0]) if args else self.data.pop(ref(key))

    def setdefault(self, key: Any, default: Any = None) -> Any:
        if key not in self:
            self[key] = default
        return self[key]

    def update(self, other: Any) -> None:
        for key, value in (other.items() if hasattr(other, "items") else other):
            self[key] = value

    def clear(self) -> None:
        self.data.clear()

    def keyrefs(self) -> list[Any]:
        return list(self.data)


class WeakSet:
    def __init__(self, data: Any = None) -> None:
        self.data: set[Any] = set()
        if data is not None:
            self.update(data)

    def add(self, item: Any) -> None:
        data = self.data

        def remove(wr: Any) -> None:
            data.discard(wr)
        if ref(item) not in data:
            data.add(ref(item, remove))

    def update(self, other: Any) -> None:
        for item in other:
            self.add(item)

    def discard(self, item: Any) -> None:
        self.data.discard(ref(item))

    def remove(self, item: Any) -> None:
        self.data.remove(ref(item))

    def clear(self) -> None:
        self.data.clear()

    def pop(self) -> Any:
        while self.data:
            o = self.data.pop()()
            if o is not None:
                return o
        raise KeyError("pop from empty WeakSet")

    def copy(self) -> WeakSet:
        return WeakSet(self)

    def __iter__(self) -> Iterator[Any]:
        return iter([o for o in [wr() for wr in list(self.data)] if o is not None])

    def __len__(self) -> int:
        return len(self.data)

    def __contains__(self, item: Any) -> bool:
        return ref(item) in self.data


_finalizers: dict[int, Any] = {}
_numbers: list[int] = [0]


class _Info:
    def __init__(self, wr: Any, func: Any, args: Any, kwargs: Any) -> None:
        self.wr = wr
        self.func = func
        self.args = args
        self.kwargs = kwargs
        self.atexit = True


class finalize:
    def __init__(self, obj: Any, func: Any, /, *args: Any, **kwargs: Any) -> None:
        if not _numbers[0]:
            atexit.register(_finish_all)
        _numbers[0] += 1
        number = self._number = _numbers[0]

        def dies(wr: Any) -> None:
            _call(number)
        _finalizers[number] = _Info(ref(obj, dies), func, args, kwargs)

    def __call__(self, _: Any = None) -> Any:
        return _call(self._number)

    def detach(self) -> Any:
        info = _finalizers.get(self._number)
        o = info.wr() if info is not None else None
        if o is None:
            return None
        del _finalizers[self._number]
        return o, info.func, info.args, info.kwargs

    def peek(self) -> Any:
        info = _finalizers.get(self._number)
        o = info.wr() if info is not None else None
        return None if o is None else (o, info.func, info.args, info.kwargs)

    @property
    def alive(self) -> bool:
        return self._number in _finalizers

    @property
    def atexit(self) -> bool:
        info = _finalizers.get(self._number)
        return info is not None and info.atexit

    @atexit.setter
    def atexit(self, value: bool) -> None:
        info = _finalizers.get(self._number)
        if info is not None:
            info.atexit = value


def _call(number: int) -> Any:
    info = _finalizers.pop(number, None)
    return None if info is None else info.func(*info.args, **info.kwargs)


def _finish_all() -> None:
    for number in sorted(_finalizers, reverse=True):
        if number in _finalizers and _finalizers[number].atexit:
            _call(number)
