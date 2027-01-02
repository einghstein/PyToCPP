"""__init_subclass__: registries, class keyword arguments."""
from abc import ABC, abstractmethod
from dataclasses import dataclass


class Plugin:
    registry = {}
    order: list[str] = []

    def __init_subclass__(cls, /, name=None, priority: int = 0, **kwargs):
        super().__init_subclass__(**kwargs)
        cls.plugin_name = name or cls.__name__.lower()
        cls.priority = priority
        cls.registry[cls.plugin_name] = cls
        Plugin.order.append(cls.__name__)

    def run(self, text):
        raise NotImplementedError


class Upper(Plugin, name="up", priority=5):
    def run(self, text):
        return text.upper()


class Reverse(Plugin):
    def run(self, text):
        return text[::-1]


class Shout(Upper, priority=9):
    def run(self, text):
        return super().run(text) + "!"


class Event(ABC):
    kinds: list[str] = []

    def __init_subclass__(cls):
        super().__init_subclass__()
        if not hasattr(cls, "kind"):
            print("no kind:", cls.__name__)
        Event.kinds.append(cls.__name__)

    @abstractmethod
    def describe(self): ...


@dataclass
class Login(Event):
    user: str
    kind = "login"

    def describe(self):
        return f"{self.user} logs in"


@dataclass
class Logout(Event):
    user: str

    def describe(self):
        return f"{self.user} leaves"


print(Plugin.order, list(Plugin.registry))
for key, cls in sorted(Plugin.registry.items(), key=lambda kv: -kv[1].priority):
    print(key, cls.priority, cls.plugin_name, cls().run("abc"))
print(Shout.plugin_name, Shout().priority, Reverse.priority)
print(Event.kinds, [e.describe() for e in (Login("ann"), Logout("bob"))])
try:
    class Broken(Plugin, colour="red"):
        pass
except TypeError as e:
    print("TypeError:", e)
