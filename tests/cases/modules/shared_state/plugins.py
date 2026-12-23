import registry
from registry import counter, entries, register, settings


def load():
    for name in ["alpha", "beta"]:
        register("plugin:" + name)


def snapshot():
    return counter, registry.counter, len(entries), len(registry.entries)


register("plugins-module")
