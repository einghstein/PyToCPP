"""Classes of collections that are written in Python; pytocpp/plainer.py sends their imports here."""
from __future__ import annotations

from typing import Any, Iterator


class ChainMap:
    def __init__(self, *maps: Any) -> None:
        self.maps: list[Any] = list(maps) or [{}]

    def __missing__(self, key: Any) -> Any:
        raise KeyError(key)

    def __getitem__(self, key: Any) -> Any:
        for mapping in self.maps:
            if key in mapping:
                return mapping[key]
        return self.__missing__(key)

    def get(self, key: Any, default: Any = None) -> Any:
        return self[key] if key in self else default

    def _all(self) -> dict[Any, Any]:
        found: dict[Any, Any] = {}
        for mapping in reversed(self.maps):
            for key in mapping:
                found[key] = mapping[key]
        return found

    def __len__(self) -> int:
        return len(self._all())

    def __iter__(self) -> Iterator[Any]:
        return iter(list(self._all()))

    def keys(self) -> Any:
        return self._all().keys()

    def values(self) -> Any:
        return self._all().values()

    def items(self) -> Any:
        return self._all().items()

    def __contains__(self, key: Any) -> bool:
        return any(key in m for m in self.maps)

    def __bool__(self) -> bool:
        return any(self.maps)

    def __repr__(self) -> str:
        return f"ChainMap({', '.join(map(repr, self.maps))})"

    def __eq__(self, other: Any) -> bool:
        return self._all() == (other._all() if isinstance(other, ChainMap) else other)

    def copy(self) -> ChainMap:
        return ChainMap(self.maps[0].copy(), *self.maps[1:])

    def new_child(self, m: Any = None, **kwargs: Any) -> ChainMap:
        if m is None:
            m = kwargs
        elif kwargs:
            m.update(kwargs)
        return ChainMap(m, *self.maps)

    @property
    def parents(self) -> ChainMap:
        return ChainMap(*self.maps[1:])

    def __setitem__(self, key: Any, value: Any) -> None:
        self.maps[0][key] = value

    def setdefault(self, key: Any, default: Any = None) -> Any:
        if key not in self:
            self[key] = default
        return self[key]

    def update(self, other: Any = (), **kwargs: Any) -> None:
        self.maps[0].update(other)
        self.maps[0].update(kwargs)

    def __delitem__(self, key: Any) -> None:
        if key not in self.maps[0]:
            raise KeyError(f"Key not found in the first mapping: {key!r}")
        del self.maps[0][key]

    def pop(self, key: Any, *args: Any) -> Any:
        if key not in self.maps[0] and not args:
            raise KeyError(f"Key not found in the first mapping: {key!r}")
        return self.maps[0].pop(key, args[0]) if args else self.maps[0].pop(key)

    def clear(self) -> None:
        self.maps[0].clear()


class UserDict:
    def __init__(self, dict: Any = None, /, **kwargs: Any) -> None:
        self.data: dict[Any, Any] = {}
        if dict is not None:
            self.update(dict)
        if kwargs:
            self.update(kwargs)

    def __len__(self) -> int:
        return len(self.data)

    def __getitem__(self, key: Any) -> Any:
        return self.data[key]

    def __setitem__(self, key: Any, item: Any) -> None:
        self.data[key] = item

    def __delitem__(self, key: Any) -> None:
        del self.data[key]

    def __iter__(self) -> Iterator[Any]:
        return iter(self.data)

    def __contains__(self, key: Any) -> bool:
        return key in self.data

    def __repr__(self) -> str:
        return repr(self.data)

    def __eq__(self, other: Any) -> bool:
        return self.data == (other.data if isinstance(other, UserDict) else other)

    def get(self, key: Any, default: Any = None) -> Any:
        return self[key] if key in self else default

    def keys(self) -> Any:
        return self.data.keys()

    def values(self) -> Any:
        return [self[k] for k in self.data]

    def items(self) -> Any:
        return [(k, self[k]) for k in self.data]

    def update(self, other: Any = None, **kwargs: Any) -> None:
        if other is not None:
            for key, value in (other.items() if hasattr(other, "items") else other):
                self[key] = value
        for key in kwargs:
            self[key] = kwargs[key]

    def pop(self, key: Any, *args: Any) -> Any:
        if key not in self and args:
            return args[0]
        value = self[key]
        del self[key]
        return value

    def setdefault(self, key: Any, default: Any = None) -> Any:
        if key not in self:
            self[key] = default
        return self[key]

    def clear(self) -> None:
        self.data.clear()


class UserList:
    def __init__(self, initlist: Any = None) -> None:
        self.data: list[Any] = []
        if initlist is not None:
            self.data = list(initlist)

    def __repr__(self) -> str:
        return repr(self.data)

    def __len__(self) -> int:
        return len(self.data)

    def __getitem__(self, i: Any) -> Any:
        return self.data[i]

    def __setitem__(self, i: Any, item: Any) -> None:
        self.data[i] = item

    def __delitem__(self, i: Any) -> None:
        del self.data[i]

    def __iter__(self) -> Iterator[Any]:
        return iter(self.data)

    def __contains__(self, item: Any) -> bool:
        return item in self.data

    def __eq__(self, other: Any) -> bool:
        return self.data == (other.data if isinstance(other, UserList) else other)

    def append(self, item: Any) -> None:
        self.data.append(item)

    def insert(self, i: int, item: Any) -> None:
        self.data.insert(i, item)

    def pop(self, i: int = -1) -> Any:
        return self.data.pop(i)

    def remove(self, item: Any) -> None:
        self.data.remove(item)

    def clear(self) -> None:
        self.data.clear()

    def count(self, item: Any) -> int:
        return self.data.count(item)

    def index(self, item: Any, start: int = 0, stop: int = 9223372036854775807) -> int:
        return self.data.index(item, start, stop)

    def reverse(self) -> None:
        self.data.reverse()

    def sort(self, *, key: Any = None, reverse: bool = False) -> None:
        self.data.sort(key=key, reverse=reverse)

    def extend(self, other: Any) -> None:
        self.data.extend(other)
