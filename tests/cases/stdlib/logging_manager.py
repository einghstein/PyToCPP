import logging
from logging import getLogger
a = getLogger("a.b.c")
print("a" in logging.Logger.manager.loggerDict, list(logging.Logger.manager.loggerDict), "x" in a.manager.loggerDict)
getLogger("a")
print([type(v).__name__ for v in logging.Logger.manager.loggerDict.values()], a.parent.name, logging.Logger.manager.getLogger("a") is getLogger("a"))
