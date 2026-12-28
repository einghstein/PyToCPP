"""logging: loggers, handlers, filters and formatters.

Written after the documented behaviour of Python 3.13.  Where the program shows the place of
a call (lineno, funcName, filename...), the translator passes it as ``_at``.  An exception is
shown without the lines of the program.  Not here: logging.config, logging.handlers and
classes of your own derived from Logger.
"""
from __future__ import annotations

import os
import re
import sys
import time
from typing import ClassVar, Any, Iterable, Mapping, Optional

from _logging import LogRecord, current_exception, exception_text, thread_name

CRITICAL = 50
FATAL = CRITICAL
ERROR = 40
WARNING = 30
WARN = WARNING
INFO = 20
DEBUG = 10
NOTSET = 0

raiseExceptions = True
BASIC_FORMAT = "%(levelname)s:%(name)s:%(message)s"

_level_names: dict[int, str] = {CRITICAL: "CRITICAL", ERROR: "ERROR", WARNING: "WARNING", INFO: "INFO",
                                DEBUG: "DEBUG", NOTSET: "NOTSET"}
_levels: dict[str, int] = {"CRITICAL": CRITICAL, "FATAL": FATAL, "ERROR": ERROR, "WARN": WARNING,
                           "WARNING": WARNING, "INFO": INFO, "DEBUG": DEBUG, "NOTSET": NOTSET}
_DEFAULT_FORMATS = {"%": BASIC_FORMAT, "{": "{levelname}:{name}:{message}", "$": "${levelname}:${name}:${message}"}
_PERCENT_FIELD = re.compile(r"%\(\w+\)[#0+ -]*(\*|\d+)?(\.(\*|\d+))?[diouxefgcrsa%]", re.I)
_BRACE_FIELD = re.compile(r"(?<!\{)(?:\{\{)*\{(\w+)[^{}]*(?:\{[^{}]*\}[^{}]*)*\}")
_DOLLAR_FIELD = re.compile(r"\$(?:(\$)|(\w+)|\{(\w+)\})")
_start = time.time_ns()
_disabled = 0                           # logging.disable()


def getLevelNamesMapping() -> dict[str, int]:
    return _levels.copy()


def getLevelName(level: Any) -> Any:
    if isinstance(level, str):
        return _levels.get(level, f"Level {level}")
    return _level_names.get(level, f"Level {level}")


def addLevelName(level: int, levelName: str) -> None:
    _level_names[level] = levelName
    _levels[levelName] = level


def _level_of(level: Any) -> int:
    if isinstance(level, int):
        return int(level)
    if isinstance(level, str):
        if level not in _levels:
            raise ValueError(f"Unknown level: {level!r}")
        return _levels[level]
    raise TypeError(f"Level not an integer or a valid string: {level!r}")


def _exception_of(exc_info: Any) -> Any:
    """The exception to show for `exc_info`: an exception, a tuple as sys.exc_info() gives, or a flag."""
    if not exc_info:
        return None
    if isinstance(exc_info, BaseException):
        return exc_info
    if isinstance(exc_info, tuple):
        return exc_info[1]
    return current_exception()


def _make_record(name: str, level: int, msg: Any, args: Any, exc_info: Any, extra: Optional[Mapping[str, Any]],
                 at: str) -> LogRecord:
    now = time.time_ns()
    if isinstance(args, tuple) and len(args) == 1 and isinstance(args[0], dict) and args[0]:
        args = args[0]                                       # "%(a)s", {"a": 1}
    record = LogRecord(
        name=name, msg=msg, args=args, levelname=getLevelName(level), levelno=level,
        exc_info=(type(exc_info).__name__, exc_info, None) if exc_info is not None else
        (None, None, None) if at.startswith("!") else None,
        exc_text=None, stack_info=None, created=now / 1e9, msecs=now % 1_000_000_000 // 1_000_000 + 0.0,
        relativeCreated=(now - _start) / 1e6, thread=0, threadName=thread_name(), processName="MainProcess",
        process=os.getpid(), taskName=None)
    place = at.lstrip("!").split("|")
    if len(place) == 3:
        record.pathname = place[0]
        record.filename = os.path.basename(place[0])
        record.module = os.path.splitext(os.path.basename(place[0]))[0]
        record.lineno = int(place[1])
        record.funcName = place[2]
    if extra is not None:
        for key, value in extra.items():
            if key in ("message", "asctime") or hasattr(record, key):
                raise KeyError(f"Attempt to overwrite {key!r} in LogRecord")
            setattr(record, key, value)
    return record


def makeLogRecord(dict: Mapping[str, Any]) -> LogRecord:
    record = _make_record("", NOTSET, "", (), None, None, "")
    record.name = None
    for key, value in dict.items():
        setattr(record, key, value)
    return record


# -- formatters ------------------------------------------------------------------
class Formatter:
    default_time_format = "%Y-%m-%d %H:%M:%S"
    default_msec_format: Optional[str] = "%s,%03d"

    def __init__(self, fmt: Optional[str] = None, datefmt: Optional[str] = None, style: str = "%",
                 validate: bool = True, *, defaults: Optional[Mapping[str, Any]] = None):
        if style not in _DEFAULT_FORMATS:
            raise ValueError(f"Style must be one of: {','.join(_DEFAULT_FORMATS)}")
        default = {"%": "%(message)s", "{": "{message}", "$": "${message}"}[style]
        self._fmt: str = fmt or default
        self._style = style
        self._defaults: dict[str, Any] = {} if defaults is None else {**defaults}
        self.datefmt = datefmt
        if validate:
            self._validate()

    def _validate(self) -> None:
        if self._style == "%" and not _PERCENT_FIELD.search(self._fmt):
            raise ValueError(f"Invalid format '{self._fmt}' for '%' style")
        if self._style == "{" and not _BRACE_FIELD.search(self._fmt):
            raise ValueError("invalid format: no fields")
        if self._style == "$" and not any([m.group(2) or m.group(3) for m in _DOLLAR_FIELD.finditer(self._fmt)]):
            raise ValueError("invalid format: no fields")

    def usesTime(self) -> bool:
        if self._style == "%":
            return "%(asctime)" in self._fmt
        if self._style == "{":
            return "{asctime" in self._fmt
        return "$asctime" in self._fmt or "${asctime}" in self._fmt

    def formatTime(self, record: LogRecord, datefmt: Optional[str] = None) -> str:
        moment = self.converter(record.created)
        if datefmt:
            return time.strftime(datefmt, moment)
        text = time.strftime(self.default_time_format, moment)
        if self.default_msec_format:
            text = self.default_msec_format % (text, record.msecs)
        return text

    def converter(self, seconds: float) -> time.struct_time:
        return time.localtime(seconds)

    def formatException(self, ei: Any) -> str:
        return exception_text(ei[1])

    def formatStack(self, stack_info: str) -> str:
        return stack_info

    def formatMessage(self, record: LogRecord) -> str:
        values: dict[str, Any] = {**self._defaults, **vars(record)}
        try:
            if self._style == "%":
                return self._fmt % values
            if self._style == "{":
                return self._fmt.format_map(values)
            return self._dollars(values)
        except KeyError as problem:
            raise ValueError(f"Formatting field not found in record: {problem}") from None

    def _dollars(self, values: dict[str, Any]) -> str:
        out = ""
        at = 0
        for match in _DOLLAR_FIELD.finditer(self._fmt):
            out += self._fmt[at:match.start()]
            name = match.group(2) or match.group(3)
            out += "$" if match.group(1) else str(values[str(name)])
            at = match.end()
        return out + self._fmt[at:]

    def format(self, record: LogRecord) -> str:
        record.message = record.getMessage()
        if self.usesTime():
            record.asctime = self.formatTime(record, self.datefmt)
        text = self.formatMessage(record)
        if record.exc_info and not record.exc_text:
            record.exc_text = self.formatException(record.exc_info)
        if record.exc_text:
            text += ("" if text.endswith("\n") else "\n") + str(record.exc_text)
        if record.stack_info:
            text += ("" if text.endswith("\n") else "\n") + self.formatStack(str(record.stack_info))
        return text


_default_formatter = Formatter()


# -- filters -----------------------------------------------------------------------
class Filter:
    """Lets events of one logger and of those below it through."""

    def __init__(self, name: str = ""):
        self.name = name

    def filter(self, record: LogRecord) -> Any:
        found = str(record.name)
        return not self.name or found == self.name or found.startswith(self.name + ".")


class Filterer:
    def __init__(self) -> None:
        self.filters: list[Any] = []

    def addFilter(self, filter: Any) -> None:
        if not any([f is filter for f in self.filters]):
            self.filters.append(filter)

    def removeFilter(self, filter: Any) -> None:
        self.filters = [f for f in self.filters if f is not filter]

    def filter(self, record: LogRecord) -> Any:
        """The record, another one in its place, or False."""
        for one in self.filters:
            result = one.filter(record) if hasattr(one, "filter") else one(record)
            if not result:
                return False
            if isinstance(result, LogRecord):
                record = result
        return record


# -- handlers ------------------------------------------------------------------------
class Handler(Filterer):
    def __init__(self, level: Any = NOTSET):
        super().__init__()
        self.name: Optional[str] = None
        self.level = _level_of(level)
        self.formatter: Optional[Formatter] = None

    def get_name(self) -> Optional[str]:
        return self.name

    def set_name(self, name: Optional[str]) -> None:
        self.name = name

    def setLevel(self, level: Any) -> None:
        self.level = _level_of(level)

    def setFormatter(self, fmt: Optional[Formatter]) -> None:
        self.formatter = fmt

    def format(self, record: LogRecord) -> str:
        return _default_formatter.format(record) if self.formatter is None else self.formatter.format(record)

    def emit(self, record: LogRecord) -> None:
        raise NotImplementedError("emit must be implemented by Handler subclasses")

    def handle(self, record: LogRecord) -> Any:
        result = self.filter(record)
        if isinstance(result, LogRecord):
            self.emit(result)
        return result

    def acquire(self) -> None:
        pass

    def release(self) -> None:
        pass

    def flush(self) -> None:
        pass

    def close(self) -> None:
        pass

    def handleError(self, record: LogRecord) -> None:
        """An event that could not be written does not stop the program."""
        if raiseExceptions:
            sys.stderr.write(f"--- Logging error ---\n{exception_text(current_exception())}\n"
                             f"Message: {record.msg!r}\nArguments: {record.args}\n")

    def _shown(self) -> str:
        return f"({getLevelName(self.level)})"

    def __repr__(self) -> str:
        return f"<{type(self).__name__} {self._shown()}>"


class NullHandler(Handler):
    def handle(self, record: LogRecord) -> Any:
        return None

    def emit(self, record: LogRecord) -> None:
        pass


class StreamHandler(Handler):
    terminator = "\n"

    def __init__(self, stream: Any = None):
        super().__init__()
        self.stream: Any = sys.stderr if stream is None else stream

    def flush(self) -> None:
        if self.stream is not None and hasattr(self.stream, "flush"):
            self.stream.flush()

    def emit(self, record: LogRecord) -> None:
        try:
            self._write(self.format(record))
        except RecursionError:
            raise
        except Exception:
            self.handleError(record)

    def _write(self, text: str) -> None:
        self.stream.write(text + self.terminator)
        self.flush()

    def setStream(self, stream: Any) -> Any:
        old = self.stream
        if stream is old:
            return None
        self.flush()
        self.stream = stream
        return old

    def _shown(self) -> str:
        name = str(getattr(self.stream, "name", ""))
        return f"{name}{' ' if name else ''}({getLevelName(self.level)})"


class FileHandler(StreamHandler):
    def __init__(self, filename: Any, mode: str = "a", encoding: Optional[str] = None, delay: bool = False,
                 errors: Optional[str] = None):
        self.baseFilename = os.path.abspath(os.fspath(filename))
        self.mode = mode
        self.encoding = encoding
        self.errors = errors
        self.delay = delay
        self._closed = False
        super().__init__(sys.stderr if delay else self._open())
        if delay:
            self.stream = None

    def _open(self) -> Any:
        return open(self.baseFilename, self.mode, encoding=self.encoding, errors=self.errors)

    def _write(self, text: str) -> None:
        if self.stream is None:
            if self._closed and self.mode == "w":
                return
            self.stream = self._open()
        super()._write(text)

    def close(self) -> None:
        if self.stream is not None:
            self.flush()
            self.stream.close()
            self.stream = None
        self._closed = True

    def _shown(self) -> str:
        return f"{self.baseFilename} ({getLevelName(self.level)})"


class _StderrHandler(StreamHandler):
    """For programs that never set anything up."""

    def __init__(self, level: int):
        super().__init__()
        self.level = level

    def _write(self, text: str) -> None:
        sys.stderr.write(text + "\n")


lastResort: Optional[Handler] = _StderrHandler(WARNING)


# -- loggers ---------------------------------------------------------------------------
class Logger(Filterer):
    manager: ClassVar[Manager]

    def __init__(self, name: str, level: Any = NOTSET):
        super().__init__()
        self.name = name
        self.level = _level_of(level)
        self.parent: Optional[Logger] = None
        self.propagate = True
        self.handlers: list[Handler] = []
        self.disabled = False

    def setLevel(self, level: Any) -> None:
        self.level = _level_of(level)

    def getEffectiveLevel(self) -> int:
        at: Optional[Logger] = self
        while at is not None:
            if at.level:
                return at.level
            at = at.parent
        return NOTSET

    def isEnabledFor(self, level: int) -> bool:
        return not self.disabled and _disabled < level and level >= self.getEffectiveLevel()

    def getChild(self, suffix: str) -> Logger:
        return getLogger(suffix if self.parent is None else f"{self.name}.{suffix}")

    def getChildren(self) -> set[Logger]:
        return {one for one in _loggers.values() if one.parent is self}

    def debug(self, msg: Any, *args: Any, exc_info: Any = None,
              extra: Optional[Mapping[str, Any]] = None, _at: str = "") -> None:
        if self.isEnabledFor(DEBUG):
            self._log(DEBUG, msg, args, exc_info, extra, _at)

    def info(self, msg: Any, *args: Any, exc_info: Any = None,
             extra: Optional[Mapping[str, Any]] = None, _at: str = "") -> None:
        if self.isEnabledFor(INFO):
            self._log(INFO, msg, args, exc_info, extra, _at)

    def warning(self, msg: Any, *args: Any, exc_info: Any = None,
                extra: Optional[Mapping[str, Any]] = None, _at: str = "") -> None:
        if self.isEnabledFor(WARNING):
            self._log(WARNING, msg, args, exc_info, extra, _at)

    def error(self, msg: Any, *args: Any, exc_info: Any = None,
              extra: Optional[Mapping[str, Any]] = None, _at: str = "") -> None:
        if self.isEnabledFor(ERROR):
            self._log(ERROR, msg, args, exc_info, extra, _at)

    def exception(self, msg: Any, *args: Any, exc_info: Any = True,
                  extra: Optional[Mapping[str, Any]] = None, _at: str = "") -> None:
        if self.isEnabledFor(ERROR):
            self._log(ERROR, msg, args, exc_info, extra, _at)

    def critical(self, msg: Any, *args: Any, exc_info: Any = None,
                 extra: Optional[Mapping[str, Any]] = None, _at: str = "") -> None:
        if self.isEnabledFor(CRITICAL):
            self._log(CRITICAL, msg, args, exc_info, extra, _at)

    def fatal(self, msg: Any, *args: Any, exc_info: Any = None,
              extra: Optional[Mapping[str, Any]] = None, _at: str = "") -> None:
        if self.isEnabledFor(CRITICAL):
            self._log(CRITICAL, msg, args, exc_info, extra, _at)

    def log(self, level: Any, msg: Any, *args: Any, exc_info: Any = None,
            extra: Optional[Mapping[str, Any]] = None, _at: str = "") -> None:
        if not isinstance(level, int):
            if raiseExceptions:
                raise TypeError("level must be an integer")
            return
        if self.isEnabledFor(int(level)):
            self._log(int(level), msg, args, exc_info, extra, _at)

    def _log(self, level: int, msg: Any, args: Any, exc_info: Any, extra: Optional[Mapping[str, Any]],
             at: str) -> None:
        shown = _exception_of(exc_info)
        if exc_info and shown is None:
            at = "!" + at                                    # exc_info=True outside of `except`
        self.handle(_make_record(self.name, level, msg, args, shown, extra, at))

    def handle(self, record: LogRecord) -> None:
        if self.disabled:
            return
        result = self.filter(record)
        if isinstance(result, LogRecord):
            self.callHandlers(result)

    def callHandlers(self, record: LogRecord) -> None:
        found = False
        at: Optional[Logger] = self
        while at is not None:
            for handler in at.handlers:
                found = True
                if record.levelno >= handler.level:
                    handler.handle(record)
            at = at.parent if at.propagate else None
        if not found and lastResort is not None and record.levelno >= lastResort.level:
            lastResort.handle(record)

    def hasHandlers(self) -> bool:
        at: Optional[Logger] = self
        while at is not None:
            if at.handlers:
                return True
            at = at.parent if at.propagate else None
        return False

    def addHandler(self, hdlr: Handler) -> None:
        if not any([h is hdlr for h in self.handlers]):
            self.handlers.append(hdlr)

    def removeHandler(self, hdlr: Handler) -> None:
        self.handlers = [h for h in self.handlers if h is not hdlr]

    def __repr__(self) -> str:
        kind = "RootLogger" if self is root else "Logger"
        return f"<{kind} {self.name} ({getLevelName(self.getEffectiveLevel())})>"


class LoggerAdapter:
    """A logger that adds something to every event."""

    def __init__(self, logger: Logger, extra: Optional[Mapping[str, Any]] = None, merge_extra: bool = False):
        self.logger = logger
        self.extra: dict[str, Any] = {} if extra is None else {**extra}
        self.merge_extra = merge_extra

    def process(self, msg: Any, kwargs: dict[str, Any]) -> tuple[Any, dict[str, Any]]:
        if self.merge_extra and "extra" in kwargs:
            kwargs["extra"] = {**self.extra, **kwargs["extra"]}
        else:
            kwargs["extra"] = self.extra
        return msg, kwargs

    def log(self, level: int, msg: Any, *args: Any, exc_info: Any = None,
            extra: Optional[Mapping[str, Any]] = None, _at: str = "") -> None:
        if not self.logger.isEnabledFor(level):
            return
        given: dict[str, Any] = {}
        if exc_info is not None:
            given["exc_info"] = exc_info
        if extra is not None:
            given["extra"] = extra
        msg, given = self.process(msg, given)
        self.logger._log(level, msg, args, given.get("exc_info"), given.get("extra"), _at)

    def debug(self, msg: Any, *args: Any, exc_info: Any = None, extra: Optional[Mapping[str, Any]] = None,
              _at: str = "") -> None:
        self.log(DEBUG, msg, *args, exc_info=exc_info, extra=extra, _at=_at)

    def info(self, msg: Any, *args: Any, exc_info: Any = None, extra: Optional[Mapping[str, Any]] = None,
             _at: str = "") -> None:
        self.log(INFO, msg, *args, exc_info=exc_info, extra=extra, _at=_at)

    def warning(self, msg: Any, *args: Any, exc_info: Any = None, extra: Optional[Mapping[str, Any]] = None,
                _at: str = "") -> None:
        self.log(WARNING, msg, *args, exc_info=exc_info, extra=extra, _at=_at)

    def error(self, msg: Any, *args: Any, exc_info: Any = None, extra: Optional[Mapping[str, Any]] = None,
              _at: str = "") -> None:
        self.log(ERROR, msg, *args, exc_info=exc_info, extra=extra, _at=_at)

    def exception(self, msg: Any, *args: Any, exc_info: Any = True, extra: Optional[Mapping[str, Any]] = None,
                  _at: str = "") -> None:
        self.log(ERROR, msg, *args, exc_info=exc_info, extra=extra, _at=_at)

    def critical(self, msg: Any, *args: Any, exc_info: Any = None, extra: Optional[Mapping[str, Any]] = None,
                 _at: str = "") -> None:
        self.log(CRITICAL, msg, *args, exc_info=exc_info, extra=extra, _at=_at)

    def isEnabledFor(self, level: int) -> bool:
        return self.logger.isEnabledFor(level)

    def setLevel(self, level: Any) -> None:
        self.logger.setLevel(level)

    def getEffectiveLevel(self) -> int:
        return self.logger.getEffectiveLevel()

    def hasHandlers(self) -> bool:
        return self.logger.hasHandlers()

    @property
    def name(self) -> str:
        return self.logger.name


root = Logger("root", WARNING)
_loggers: dict[str, Logger] = {}


class PlaceHolder:
    """Stands in Manager.loggerDict for a parent nobody asked for yet."""


class Manager:
    def __init__(self, rootnode: Logger):
        self.root = rootnode
        self.loggerDict: dict[str, Any] = {}

    def getLogger(self, name: str) -> Logger:
        return getLogger(name)


Logger.manager = Manager(root)


def getLogger(name: Optional[str] = None) -> Logger:
    if not name or name == "root":
        return root
    if name in _loggers:
        return _loggers[name]
    made = Logger(name)
    parent = root
    end = name.rfind(".")
    while end > 0:
        above = _loggers.get(name[:end])
        if above is not None:
            parent = above
            break
        end = name.rfind(".", 0, end)
    made.parent = parent
    for other in _loggers.values():
        if other.parent is parent and other.name.startswith(name + "."):
            other.parent = made
    _loggers[name] = made
    known = Logger.manager.loggerDict
    known[name] = made
    end = name.rfind(".")
    while end > 0:
        if name[:end] not in known:
            known[name[:end]] = PlaceHolder()
        end = name.rfind(".", 0, end)
    return made


def basicConfig(*, filename: Any = None, filemode: str = "a", format: Optional[str] = None,
                datefmt: Optional[str] = None, style: str = "%", level: Any = None, stream: Any = None,
                handlers: Optional[Iterable[Handler]] = None, force: bool = False,
                encoding: Optional[str] = None, errors: Optional[str] = "backslashreplace") -> None:
    if force:
        for old in root.handlers:
            old.close()
        root.handlers = []
    if root.handlers:
        return
    if handlers is None and stream is not None and filename is not None:
        raise ValueError("'stream' and 'filename' should not be specified together")
    if handlers is not None and (stream is not None or filename is not None):
        raise ValueError("'stream' or 'filename' should not be specified together with 'handlers'")
    chosen: list[Handler] = []
    if handlers is not None:
        chosen = list(handlers)
    elif filename:
        chosen.append(FileHandler(filename, filemode, encoding, errors=errors))
    else:
        chosen.append(StreamHandler(stream))
    if style not in _DEFAULT_FORMATS:
        raise ValueError(f"Style must be one of: {','.join(_DEFAULT_FORMATS)}")
    formatter = Formatter(_DEFAULT_FORMATS[style] if format is None else format, datefmt, style)
    for handler in chosen:
        if handler.formatter is None:
            handler.setFormatter(formatter)
        root.addHandler(handler)
    if level is not None:
        root.setLevel(level)


def _ready() -> Logger:
    if not root.handlers:
        basicConfig()
    return root


def debug(msg: Any, *args: Any, exc_info: Any = None, extra: Optional[Mapping[str, Any]] = None,
          _at: str = "") -> None:
    _ready().debug(msg, *args, exc_info=exc_info, extra=extra, _at=_at)


def info(msg: Any, *args: Any, exc_info: Any = None, extra: Optional[Mapping[str, Any]] = None,
         _at: str = "") -> None:
    _ready().info(msg, *args, exc_info=exc_info, extra=extra, _at=_at)


def warning(msg: Any, *args: Any, exc_info: Any = None, extra: Optional[Mapping[str, Any]] = None,
            _at: str = "") -> None:
    _ready().warning(msg, *args, exc_info=exc_info, extra=extra, _at=_at)


def error(msg: Any, *args: Any, exc_info: Any = None, extra: Optional[Mapping[str, Any]] = None,
          _at: str = "") -> None:
    _ready().error(msg, *args, exc_info=exc_info, extra=extra, _at=_at)


def exception(msg: Any, *args: Any, exc_info: Any = True, extra: Optional[Mapping[str, Any]] = None,
              _at: str = "") -> None:
    _ready().exception(msg, *args, exc_info=exc_info, extra=extra, _at=_at)


def critical(msg: Any, *args: Any, exc_info: Any = None, extra: Optional[Mapping[str, Any]] = None,
             _at: str = "") -> None:
    _ready().critical(msg, *args, exc_info=exc_info, extra=extra, _at=_at)


def log(level: Any, msg: Any, *args: Any, exc_info: Any = None, extra: Optional[Mapping[str, Any]] = None,
        _at: str = "") -> None:
    _ready().log(level, msg, *args, exc_info=exc_info, extra=extra, _at=_at)


def disable(level: Any = CRITICAL) -> None:
    global _disabled
    _disabled = _level_of(level)


def shutdown() -> None:
    for one in [root, *_loggers.values()]:
        for handler in one.handlers:
            handler.flush()
            handler.close()
