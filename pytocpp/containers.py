"""What list, dict, OrderedDict and defaultdict give to the classes derived from them.

The translator never runs this module.  For `class Stack(list)` it puts a copy of `_list`, called `_Stack_list`, in
front of the class (see container_classes.py).  The items are in the field `_contents`, an ordinary list or dict.
Like CPython's own methods, these work on the items directly: they do not call what the class overrides, unless
CPython does so too.
"""


class _list:
    __hash__ = None

    def _make(self):
        self._contents = []

    def __init__(self, *given):
        if len(given) > 1:
            raise TypeError(f"list expected at most 1 argument, got {len(given)}")
        if not given:
            self._contents.clear()
        for items in given:
            self._contents[:] = list(items)

    def __len__(self):
        return len(self._contents)

    def __iter__(self):
        return iter(self._contents)

    def __reversed__(self):
        return reversed(self._contents)

    def __contains__(self, item):
        return item in self._contents

    def __getitem__(self, index):
        return self._contents[index]

    def __setitem__(self, index, item):
        self._contents[index] = item

    def __delitem__(self, index):
        del self._contents[index]

    def __repr__(self):
        return repr(self._contents)

    def __add__(self, items):
        return self._contents + items

    def __iadd__(self, items):
        self._contents.extend(items)
        return self

    def __mul__(self, index):
        return self._contents * index

    def __rmul__(self, index):
        return self._contents * index

    def append(self, item):
        self._contents.append(item)

    def extend(self, items):
        self._contents.extend(items)

    def insert(self, index, item):
        self._contents.insert(index, item)

    def pop(self, index=-1):
        return self._contents.pop(index)

    def remove(self, item):
        self._contents.remove(item)

    def clear(self):
        self._contents.clear()

    def index(self, item, start=0, stop=9223372036854775807):
        return self._contents.index(item, start, stop)

    def count(self, item):
        return self._contents.count(item)

    def reverse(self):
        self._contents.reverse()

    def sort(self, *, key=None, reverse=False):
        self._contents.sort(key=key, reverse=reverse)

    def copy(self):
        return self._contents.copy()


class _dict:
    __hash__ = None

    def _make(self):
        self._contents = {}

    def __init__(self, *given, **named):
        if len(given) > 1:
            raise TypeError(f"dict expected at most 1 argument, got {len(given)}")
        for items in given:
            self._contents.update(items)
        self._contents.update(named)

    def __len__(self):
        return len(self._contents)

    def __iter__(self):
        return iter(self._contents)

    def __reversed__(self):
        return reversed(self._contents)

    def __contains__(self, key):
        return key in self._contents

    def __getitem__(self, key):
        return self._contents[key]

    def __setitem__(self, key, value):
        self._contents[key] = value

    def __delitem__(self, key):
        del self._contents[key]

    def __repr__(self):
        return repr(self._contents)

    def __or__(self, items):
        return self._contents | items

    def __ior__(self, items):
        self._contents.update(items)
        return self

    def get(self, key, default=None):
        return self._contents.get(key, default)

    def setdefault(self, key, default=None):
        return self._contents.setdefault(key, default)

    def pop(self, key, *default):
        if len(default) > 1:
            raise TypeError(f"pop expected at most 2 arguments, got {len(default) + 1}")
        for value in default:
            return self._contents.pop(key, value)
        return self._contents.pop(key)

    def popitem(self):
        return self._contents.popitem()

    def update(self, *given, **named):
        if len(given) > 1:
            raise TypeError(f"update expected at most 1 argument, got {len(given)}")
        for items in given:
            self._contents.update(items)
        self._contents.update(named)

    def keys(self):
        return self._contents.keys()

    def values(self):
        return self._contents.values()

    def items(self):
        return self._contents.items()

    def clear(self):
        self._contents.clear()

    def copy(self):
        return self._contents.copy()


class _missing:
    """Instead of dict's own, when a class has __missing__."""

    def __missing__(self, key):
        raise KeyError(key)

    def __getitem__(self, key):
        if key in self._contents:
            return self._contents[key]
        return self.__missing__(key)


class _OrderedDict:
    """Here CPython's update() and some others go through __setitem__ and __getitem__."""

    def _make(self):
        self._contents = OrderedDict()

    def __init__(self, *given, **named):
        if len(given) > 1:
            raise TypeError(f"expected at most 1 arguments, got {len(given)}")
        for items in given:
            for key, value in dict(items).items():
                self[key] = value
        for key, value in named.items():
            self[key] = value

    def __repr__(self):
        shown = type(self).__name__
        return f"{shown}({ {key: self[key] for key in self._contents}!r})" if self._contents else f"{shown}()"

    def update(self, *given, **named):
        if len(given) > 1:
            raise TypeError(f"update() takes at most 1 positional argument ({len(given)} given)")
        for items in given:
            for key, value in dict(items).items():
                self[key] = value
        for key, value in named.items():
            self[key] = value

    def setdefault(self, key, default=None):
        if key in self:
            return self[key]
        self[key] = default
        return default

    def popitem(self, last=True):
        if not self._contents:
            raise KeyError("dictionary is empty")
        return self._contents.popitem(last)

    def move_to_end(self, key, last=True):
        self._contents.move_to_end(key, last)


class _defaultdict:
    def _make(self):
        self._contents = defaultdict()

    def __init__(self, default_factory=None, *given, **named):
        if len(given) > 1:
            raise TypeError(f"dict expected at most 1 argument, got {len(given)}")
        self.default_factory = default_factory
        for items in given:
            self._contents.update(items)
        self._contents.update(named)

    def __missing__(self, key):
        if self.default_factory is None:
            raise KeyError(key)
        value = self.default_factory()
        self[key] = value
        return value

    def __getitem__(self, key):
        if key in self._contents:
            return self._contents[key]
        return self.__missing__(key)

    def __repr__(self):
        return f"{type(self).__name__}({self.default_factory!r}, {self._contents!r})"
