"""Loggers, levels, handlers, formats."""
import io
import logging
import os
import sys
from logging import Formatter, Logger, StreamHandler, getLogger

logger = logging.getLogger(__name__)


class ListHandler(logging.Handler):
    """Keeps what it gets."""

    def __init__(self, level=logging.NOTSET):
        super().__init__(level)
        self.lines: list[str] = []

    def emit(self, record: logging.LogRecord) -> None:
        self.lines.append(self.format(record))


class ColorFormatter(logging.Formatter):
    COLORS = {"WARNING": "yellow", "ERROR": "red"}

    def format(self, record: logging.LogRecord) -> str:
        text = super().format(record)
        color = self.COLORS.get(record.levelname)
        return f"<{color}>{text}</{color}>" if color else text


class OnlyShort(logging.Filter):
    def filter(self, record):
        return len(record.getMessage()) < 12


def no_secrets(record: logging.LogRecord) -> bool:
    return "secret" not in record.getMessage()


class Service:
    def __init__(self, name: str) -> None:
        self.log: Logger = getLogger(f"app.{name}")
        self.count = 0

    def run(self, n: int) -> int:
        self.log.debug("run %d", n)
        for i in range(n):
            self.count += i
            self.log.info("step %d of %d (%.1f%%)", i + 1, n, (i + 1) / n * 100)
        if n > 2:
            self.log.warning("%s: too many: %r", self.log.name, [n])
        return self.count


def main() -> None:
    logging.basicConfig(stream=sys.stdout, level=logging.INFO, format="%(levelname)-8s|%(name)s|%(message)s")
    logger.info("started")
    logger.debug("not shown")
    logging.warning("from the root")
    logging.getLogger().error("root %s %s", 1, None)
    service = Service("db")
    print(service.run(3))
    service.log.setLevel("DEBUG")
    print(service.run(1), service.log.getEffectiveLevel(), service.log.level, logging.getLevelName(service.log.level))

    # a handler of its own, propagation
    app = logging.getLogger("app")
    keep = ListHandler()
    keep.setFormatter(ColorFormatter("%(name)s %(message)s"))
    app.addHandler(keep)
    app.addHandler(keep)
    app.propagate = False
    app.setLevel(logging.DEBUG)
    service.run(3)
    app.error("bad %(what)s: %(n)03d", {"what": "thing", "n": 7})
    app.info("plain % sign, no arguments")
    app.log(25, "between")
    app.log(logging.CRITICAL, "critical")
    print(*keep.lines, sep="\n")
    keep.lines.clear()
    keep.addFilter(OnlyShort())
    keep.addFilter(no_secrets)
    for text in ["short", "a very long message", "secret", "ok"]:
        app.info(text)
    print(keep.lines, app.hasHandlers(), app.isEnabledFor(10), logger.isEnabledFor(10))
    keep.setLevel(logging.ERROR)
    app.warning("w")
    app.error("e")
    print(keep.lines, keep, app, logging.getLogger(), service.log)
    app.removeHandler(keep)
    app.propagate = True
    app.info("back at the root")

    # formats
    out = io.StringIO()
    for style, fmt in (("{", "{levelname:>10}: {message} [{name}]"), ("$", "$levelname ${message} $$5"), ("%", None)):
        handler = logging.StreamHandler(out)
        handler.setFormatter(logging.Formatter(fmt, style=style))
        special = logging.getLogger("special." + ("a" if style == "{" else "b"))
        special.propagate = False
        special.handlers.clear()
        special.addHandler(handler)
        special.warning("style %s", style)
    print(out.getvalue(), end="")
    for bad in (("no field", "%"), ("no field", "{"), ("no field", "$"), ("%(message)s", "?")):
        try:
            logging.Formatter(bad[0], style=bad[1])
        except ValueError as e:
            print("ValueError:", e)

    # time
    record = logging.makeLogRecord({"name": "x", "msg": "at %s", "args": ("noon",), "levelname": "INFO", "levelno": 20})
    record.created = 86400 * 365.0
    record.msecs = 250.0
    os.environ["TZ"] = "UTC"
    print(Formatter("%(asctime)s %(message)s", "%Y").format(record), Formatter("%(message)s").format(record))
    print(record.getMessage(), record.name, record.levelno, record.args)

    # exceptions
    handler = StreamHandler(out)
    out.truncate(0)
    out.seek(0)
    fail = logging.getLogger("fail")
    fail.addHandler(handler)
    fail.propagate = False
    try:
        {}["missing"]
    except KeyError as e:
        fail.exception("lookup failed: %s", e)
        fail.error("again", exc_info=True)
        fail.error("without")
        fail.error("this one", exc_info=ValueError("other"))
    lines = [line for line in out.getvalue().split("\n") if not line.startswith("  ")]
    print("\n".join(lines))
    fail.info("extra", extra={"user": "me"})
    handler.setFormatter(logging.Formatter("%(user)s %(message)s", defaults={"user": "nobody"}))
    fail.warning("one", extra={"user": "me"})
    fail.warning("two")
    try:
        fail.warning("three", extra={"message": 1})
    except KeyError as e:
        print("KeyError:", e)
    print(out.getvalue().splitlines()[-2:])

    # levels
    logging.addLevelName(15, "TRACE")
    print(logging.getLevelName(15), logging.getLevelName("TRACE"), logging.getLevelName(17), logging.getLevelName("X"))
    print(sorted(logging.getLevelNamesMapping()))
    for level in ("nope", 1.5, None):
        try:
            logger.setLevel(level)
        except (ValueError, TypeError) as e:
            print(type(e).__name__, e)
    logging.disable(logging.ERROR)
    logger.error("disabled")
    logger.critical("still")
    logging.disable(logging.NOTSET)
    logger.error("enabled")

    # tree
    leaf = getLogger("one.two.three")
    print(leaf.parent.name)
    middle = getLogger("one.two")
    one = getLogger("one")
    print(leaf.parent is middle, middle.parent is one, one.parent is getLogger(), one.getChild("two") is middle)
    print(getLogger("one.two.three") is leaf, getLogger("") is getLogger(), logging.root.name)

    # files
    path = "log1_test.log"
    logging.basicConfig(filename=path, filemode="w", level="DEBUG", format="%(levelname).1s %(message)s", force=True)
    logging.debug("to the file")
    logger.info("ünïcode")
    logging.shutdown()
    with open(path, encoding="utf-8") as f:
        print(f.read(), end="")
    logging.getLogger().handlers.clear()
    more = logging.FileHandler(path, encoding="utf-8")
    logger.addHandler(more)
    logger.warning("appended")
    more.close()
    logger.removeHandler(more)
    with open(path) as f:
        print(f.read().splitlines())
    os.remove(path)
    adapter = logging.LoggerAdapter(logger, {"user": "ann"})
    logger.addHandler(keep)
    keep.setLevel(0)
    keep.filters.clear()
    keep.setFormatter(logging.Formatter("%(user)s: %(message)s"))
    adapter.warning("hello %s", "you")
    adapter.info("low")
    print(keep.lines)


main()
getLogger("lonely").warning("last resort")
getLogger("lonely").info("not shown")
