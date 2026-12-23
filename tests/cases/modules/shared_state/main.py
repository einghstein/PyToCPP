import registry
import plugins
from registry import register

print(registry.entries)
registry.settings["verbose"] = True
plugins.load()
register("main")
print(registry.counter, len(registry.entries))
print(plugins.snapshot())
print(plugins.settings)
registry.reset()
print(registry.counter, registry.entries)
print(plugins.snapshot())
register("again")
print(registry.entries, plugins.entries)
registry.counter = 40
print(register("after manual set"), plugins.snapshot())
