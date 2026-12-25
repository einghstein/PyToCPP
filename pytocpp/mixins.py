"""What the abstract classes of collections.abc give to the classes derived from them.

The translator never runs this module.  It puts a copy of a class in front of every class that
is derived from it (see loader.py), so that each program class gets methods of its own types.
"""
from abc import abstractmethod as _abstractmethod
from collections.abc import Mapping as _Mapping


class Iterator:
    @_abstractmethod
    def __next__(self): ...

    def __iter__(self):
        return self


class Sequence:
    @_abstractmethod
    def __getitem__(self, index): ...

    @_abstractmethod
    def __len__(self): ...

    def __iter__(self):
        i = 0
        while True:
            try:
                value = self[i]
            except IndexError:
                return
            yield value
            i += 1

    def __contains__(self, value):
        for item in self:
            if value in (item,):                     # the same object or an equal one
                return True
        return False

    def __reversed__(self):
        for i in range(len(self) - 1, -1, -1):
            yield self[i]

    def index(self, value, start=0, stop=None):
        size = len(self)
        i = max(size + start, 0) if start < 0 else start
        end = size if stop is None else stop + size if stop < 0 else stop
        while i < end:
            try:
                item = self[i]
            except IndexError:
                break
            if value in (item,):                     # the same object or an equal one
                return i
            i += 1
        raise ValueError

    def count(self, value):
        n = 0
        for item in self:
            if value in (item,):                     # the same object or an equal one
                n += 1
        return n


class MutableSequence(Sequence):
    @_abstractmethod
    def __setitem__(self, index, value): ...

    @_abstractmethod
    def __delitem__(self, index): ...

    @_abstractmethod
    def insert(self, index, value): ...

    def append(self, value):
        self.insert(len(self), value)

    def clear(self):
        while len(self):
            self.pop()

    def reverse(self):
        n = len(self)
        for i in range(n // 2):
            self[i], self[n - i - 1] = self[n - i - 1], self[i]

    def extend(self, values):
        for value in list(values):
            self.append(value)

    def pop(self, index=-1):
        value = self[index]
        del self[index]
        return value

    def remove(self, value):
        del self[self.index(value)]

    def __iadd__(self, values):
        self.extend(values)
        return self


class _KeysView:
    def __init__(self, mapping):
        self._mapping = mapping

    def __len__(self):
        return len(self._mapping)

    def __iter__(self):
        yield from self._mapping

    def __contains__(self, key):
        return key in self._mapping

    def __repr__(self):
        return f"KeysView({self._mapping!r})"


class _ItemsView:
    def __init__(self, mapping):
        self._mapping = mapping

    def __len__(self):
        return len(self._mapping)

    def __iter__(self):
        for key in self._mapping:
            yield key, self._mapping[key]

    def __repr__(self):
        return f"ItemsView({self._mapping!r})"


class _ValuesView:
    def __init__(self, mapping):
        self._mapping = mapping

    def __len__(self):
        return len(self._mapping)

    def __iter__(self):
        for key in self._mapping:
            yield self._mapping[key]

    def __repr__(self):
        return f"ValuesView({self._mapping!r})"


class Mapping:
    @_abstractmethod
    def __getitem__(self, key): ...

    @_abstractmethod
    def __iter__(self): ...

    @_abstractmethod
    def __len__(self): ...

    def get(self, key, default=None):
        try:
            return self[key]
        except KeyError:
            return default

    def __contains__(self, key):
        try:
            self[key]
        except KeyError:
            return False
        return True

    def keys(self):
        return _KeysView(self)

    def items(self):
        return _ItemsView(self)

    def values(self):
        return _ValuesView(self)

    def __eq__(self, other):
        if not isinstance(other, _Mapping):
            return NotImplemented
        return dict(self.items()) == dict(other.items())


class MutableMapping(Mapping):
    @_abstractmethod
    def __setitem__(self, key, value): ...

    @_abstractmethod
    def __delitem__(self, key): ...

    def pop(self, key, *default):
        try:
            value = self[key]
        except KeyError:
            if not default:
                raise
            return default[0]
        del self[key]
        return value

    def popitem(self):
        for key in self:
            value = self[key]
            del self[key]
            return key, value
        raise KeyError

    def clear(self):
        while len(self):
            self.popitem()

    def update(self, other=(), **more):
        for key, value in dict(other).items():
            self[key] = value
        for name, value in more.items():
            self[name] = value

    def setdefault(self, key, default=None):
        try:
            return self[key]
        except KeyError:
            self[key] = default
        return default
