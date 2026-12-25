"""Where a message came from, handlers of your own, filters that change records."""
import logging
import sys

logging.basicConfig(level=logging.DEBUG, stream=sys.stdout,
                    format="%(filename)s:%(lineno)d %(funcName)s [%(module)s] %(threadName)s %(message)s")
log = logging.getLogger("place")
log.info("at the top")


class Worker:
    def __init__(self) -> None:
        self.log = log.getChild("worker")

    def work(self) -> None:
        self.log.warning("in a method")
        for i in range(2):
            self.log.debug("loop %d", i)

        def inner() -> None:
            logging.error("in a function inside")

        inner()


class Context(logging.Filter):
    def __init__(self, user: str) -> None:
        super().__init__()
        self.user = user

    def filter(self, record: logging.LogRecord) -> bool:
        record.user = self.user
        record.msg = f"[{self.user}] {record.msg}"
        return True


class Counting(logging.StreamHandler):
    def __init__(self) -> None:
        super().__init__(sys.stdout)
        self.counts: dict[str, int] = {}

    def emit(self, record: logging.LogRecord) -> None:
        self.counts[record.levelname] = self.counts.get(record.levelname, 0) + 1
        super().emit(record)


Worker().work()
handler = Counting()
handler.addFilter(Context("ann"))
handler.setFormatter(logging.Formatter("{user}|{levelname}|{message}|{lineno}", style="{"))
log.propagate = False
log.addHandler(handler)
Worker().work()
log.critical(
    "several %s",
    "lines",
)
print(handler.counts)


def configure(verbose: int) -> None:
    level = {0: logging.WARNING, 1: logging.INFO}.get(verbose, logging.DEBUG)
    logging.getLogger().setLevel(level)
    print(logging.getLevelName(level), logging.getLogger().isEnabledFor(logging.INFO))


for n in range(3):
    configure(n)
log.removeHandler(handler)
log.warning("nobody hears this")
bad = logging.getLogger("bad")
bad.info("wrong number %d %d", 1)
print("goes on")
