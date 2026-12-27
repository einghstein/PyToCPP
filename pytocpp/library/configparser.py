"""configparser: settings in INI files.

Not here: converters, dict_type, sections without a name, optionxform() overridden in a subclass
(assigning `parser.optionxform = str` works).
"""
from __future__ import annotations

import os
from collections.abc import MutableMapping
from typing import Any, Callable, Iterator, Optional

DEFAULTSECT = "DEFAULT"
MAX_INTERPOLATION_DEPTH = 10
_UNSET = object()
_STATES = {"1": True, "yes": True, "true": True, "on": True, "0": False, "no": False, "false": False, "off": False}


class Error(Exception):
    def __init__(self, msg: str = "") -> None:
        self.message = msg
        super().__init__(msg)

    def __repr__(self) -> str:
        return self.message

    def __str__(self) -> str:
        return self.message


class NoSectionError(Error):
    def __init__(self, section: Any) -> None:
        super().__init__(f"No section: {section!r}")
        self.section = section
        self.args = (section,)


def _place(source: Any, lineno: Any) -> str:
    return f"While reading from {source!r}" + (f" [line {lineno:2d}]" if lineno is not None else "")


class DuplicateSectionError(Error):
    def __init__(self, section: str, source: Any = None, lineno: Any = None) -> None:
        super().__init__(f"Section {section!r} already exists" if source is None
                         else f"{_place(source, lineno)}: section {section!r} already exists")
        self.section = section
        self.source = source
        self.lineno = lineno
        self.args = (section, source, lineno)


class DuplicateOptionError(Error):
    def __init__(self, section: str, option: str, source: Any = None, lineno: Any = None) -> None:
        what = f"{option!r} in section {section!r} already exists"
        super().__init__("Option " + what if source is None else f"{_place(source, lineno)}: option {what}")
        self.section = section
        self.option = option
        self.source = source
        self.lineno = lineno
        self.args = (section, option, source, lineno)


class NoOptionError(Error):
    def __init__(self, option: str, section: str) -> None:
        super().__init__(f"No option {option!r} in section: {section!r}")
        self.option = option
        self.section = section
        self.args = (option, section)


class InterpolationError(Error):
    def __init__(self, option: str, section: str, msg: str) -> None:
        super().__init__(msg)
        self.option = option
        self.section = section
        self.args = (option, section, msg)


class InterpolationMissingOptionError(InterpolationError):
    def __init__(self, option: str, section: str, rawval: Any, reference: str) -> None:
        super().__init__(option, section, f"Bad value substitution: option {option!r} in section {section!r} contains "
                         f"an interpolation key {reference!r} which is not a valid option name. Raw value: {rawval!r}")
        self.reference = reference
        self.args = (option, section, rawval, reference)


class InterpolationSyntaxError(InterpolationError):
    pass


class InterpolationDepthError(InterpolationError):
    def __init__(self, option: str, section: str, rawval: Any) -> None:
        super().__init__(option, section, "Recursion limit exceeded in value substitution: option "
                         f"{option!r} in section {section!r} contains an interpolation key which cannot be "
                         f"substituted in {MAX_INTERPOLATION_DEPTH} steps. Raw value: {rawval!r}")
        self.args = (option, section, rawval)


class ParsingError(Error):
    def __init__(self, source: Any, *args: Any) -> None:
        super().__init__(f"Source contains parsing errors: {source!r}")
        self.source = source
        self.errors: list[tuple[int, str]] = []
        self.args = (source,)

    def append(self, lineno: int, line: str) -> None:
        self.errors.append((lineno, line))
        self.message += f"\n\t[line {lineno:2d}]: {line}"


class MissingSectionHeaderError(ParsingError):
    def __init__(self, filename: Any, lineno: int, line: str) -> None:
        super().__init__(filename)
        self.message = f"File contains no section headers.\nfile: {filename!r}, line: {lineno}\n{line!r}"
        self.lineno = lineno
        self.line = line
        self.args = (filename, lineno, line)


class MultilineContinuationError(ParsingError):
    def __init__(self, filename: Any, lineno: int, line: str) -> None:
        super().__init__(filename)
        self.message = f"Key without value continued with an indented line.\nfile: {filename!r}, line: {lineno}\n{line!r}"
        self.lineno = lineno
        self.line = line
        self.args = (filename, lineno, line)


class Interpolation:
    """Values as they are written."""

    def before_get(self, parser: RawConfigParser, section: str, option: str, value: Any, defaults: dict[str, Any]) -> Any:
        return value

    def before_set(self, parser: RawConfigParser, section: str, option: str, value: Any) -> Any:
        return value


class BasicInterpolation(Interpolation):
    """%(name)s"""

    def before_get(self, parser: RawConfigParser, section: str, option: str, value: Any, defaults: dict[str, Any]) -> Any:
        parts: list[str] = []
        self._fill(parser, option, parts, value or "", section, defaults, 1)
        return "".join(parts)

    def before_set(self, parser: RawConfigParser, section: str, option: str, value: Any) -> Any:
        text: str = value
        i = 0
        plain = ""
        while i < len(text):                                  # what is left after %% and %(name)s
            if text.startswith("%%", i):
                i += 2
            elif text.startswith("%(", i) and ")s" in text[i + 2:] and text.index(")", i) > i + 2 \
                    and text.startswith("s", text.index(")", i) + 1):
                i = text.index(")", i) + 2
            else:
                plain += text[i]
                i += 1
        if "%" in plain:
            raise ValueError(f"invalid interpolation syntax in {value!r} at position {plain.index('%')}")
        return value

    def _fill(self, parser: RawConfigParser, option: str, parts: list[str], rest: str, section: str,
              known: dict[str, Any], depth: int) -> None:
        raw = parser.get(section, option, raw=True, fallback=rest)
        if depth > MAX_INTERPOLATION_DEPTH:
            raise InterpolationDepthError(option, section, raw)
        while rest:
            before, percent, rest = rest.partition("%")
            parts.append(before)
            if not percent:
                return
            if rest.startswith("%"):
                parts.append("%")
                rest = rest[1:]
            elif rest.startswith("("):
                end = rest.find(")")
                if end < 2 or not rest.startswith("s", end + 1):
                    raise InterpolationSyntaxError(option, section, f"bad interpolation variable reference {'%' + rest!r}")
                name = parser.optionxform(rest[1:end])
                rest = rest[end + 2:]
                if name not in known:
                    raise InterpolationMissingOptionError(option, section, raw, name)
                value = known[name]
                if "%" in value:
                    self._fill(parser, option, parts, value, section, known, depth + 1)
                else:
                    parts.append(value)
            else:
                raise InterpolationSyntaxError(option, section,
                                               f"'%' must be followed by '%' or '(', found: {'%' + rest!r}")


class ExtendedInterpolation(Interpolation):
    """${name} and ${section:name}"""

    def before_get(self, parser: RawConfigParser, section: str, option: str, value: Any, defaults: dict[str, Any]) -> Any:
        parts: list[str] = []
        self._fill(parser, option, parts, value or "", section, defaults, 1)
        return "".join(parts)

    def before_set(self, parser: RawConfigParser, section: str, option: str, value: Any) -> Any:
        text: str = value
        i = 0
        plain = ""
        while i < len(text):
            if text.startswith("$$", i):
                i += 2
            elif text.startswith("${", i) and text.find("}", i) > i + 2:
                i = text.index("}", i) + 1
            else:
                plain += text[i]
                i += 1
        if "$" in plain:
            raise ValueError(f"invalid interpolation syntax in {value!r} at position {plain.index('$')}")
        return value

    def _fill(self, parser: RawConfigParser, option: str, parts: list[str], rest: str, section: str,
              known: dict[str, Any], depth: int) -> None:
        raw = parser.get(section, option, raw=True, fallback=rest)
        if depth > MAX_INTERPOLATION_DEPTH:
            raise InterpolationDepthError(option, section, raw)
        while rest:
            before, dollar, rest = rest.partition("$")
            parts.append(before)
            if not dollar:
                return
            if rest.startswith("$"):
                parts.append("$")
                rest = rest[1:]
            elif rest.startswith("{"):
                end = rest.find("}")
                if end < 2:
                    raise InterpolationSyntaxError(option, section, f"bad interpolation variable reference {'$' + rest!r}")
                path = rest[1:end].split(":")
                rest = rest[end + 1:]
                place, name = section, option
                value: Any = None
                try:
                    if len(path) == 1:
                        name = parser.optionxform(path[0])
                        value = known[name]
                    elif len(path) == 2:
                        place = path[0]
                        name = parser.optionxform(path[1])
                        value = parser.get(place, name, raw=True)
                    else:
                        raise InterpolationSyntaxError(option, section, f"More than one ':' found: {rest!r}")
                except (KeyError, NoSectionError, NoOptionError):
                    raise InterpolationMissingOptionError(option, section, raw, ":".join(path)) from None
                if value is None:
                    continue
                if "$" in value:
                    self._fill(parser, name, parts, value, place, dict(parser.items(place, raw=True)), depth + 1)
                else:
                    parts.append(value)
            else:
                raise InterpolationSyntaxError(option, section,
                                               f"'$' must be followed by '$' or '{{', found: {'$' + rest!r}")


class SectionProxy(MutableMapping[str, Any]):
    """parser["section"]"""

    def __init__(self, parser: RawConfigParser, name: str) -> None:
        self._parser = parser
        self._name = name

    def __repr__(self) -> str:
        return f"<Section: {self._name}>"

    def __getitem__(self, key: str) -> Any:
        if not self._parser.has_option(self._name, key):
            raise KeyError(key)
        return self._parser.get(self._name, key)

    def __setitem__(self, key: str, value: Any) -> None:
        self._parser._check(key, value)
        self._parser.set(self._name, key, value)

    def __delitem__(self, key: str) -> None:
        if not (self._parser.has_option(self._name, key) and self._parser.remove_option(self._name, key)):
            raise KeyError(key)

    def __contains__(self, key: object) -> bool:
        return isinstance(key, str) and self._parser.has_option(self._name, key)

    def _options(self) -> list[str]:
        return self._parser.options(self._name) if self._name != self._parser.default_section \
            else list(self._parser.defaults())

    def __len__(self) -> int:
        return len(self._options())

    def __iter__(self) -> Iterator[str]:
        return iter(self._options())

    def keys(self) -> list[str]:
        return self._options()

    def values(self) -> list[Any]:
        return [self[key] for key in self._options()]

    def items(self) -> list[tuple[str, Any]]:
        return [(key, self[key]) for key in self._options()]

    @property
    def parser(self) -> RawConfigParser:
        return self._parser

    @property
    def name(self) -> str:
        return self._name

    def get(self, option: str, fallback: Any = None, *, raw: bool = False, vars: Any = None) -> Any:
        return self._parser.get(self._name, option, raw=raw, vars=vars, fallback=fallback)

    def getint(self, option: str, fallback: Any = None, *, raw: bool = False, vars: Any = None) -> Any:
        return self._parser.getint(self._name, option, raw=raw, vars=vars, fallback=fallback)

    def getfloat(self, option: str, fallback: Any = None, *, raw: bool = False, vars: Any = None) -> Any:
        return self._parser.getfloat(self._name, option, raw=raw, vars=vars, fallback=fallback)

    def getboolean(self, option: str, fallback: Any = None, *, raw: bool = False, vars: Any = None) -> Any:
        return self._parser.getboolean(self._name, option, raw=raw, vars=vars, fallback=fallback)


class RawConfigParser(MutableMapping[str, Any]):
    _checks_values = False

    def __init__(self, defaults: Any = None, dict_type: None = None, allow_no_value: bool = False, *,
                 delimiters: Any = ("=", ":"), comment_prefixes: Any = ("#", ";"), inline_comment_prefixes: Any = None,
                 strict: bool = True, empty_lines_in_values: bool = True, default_section: str = "DEFAULT",
                 interpolation: Any = _UNSET) -> None:
        self.optionxform: Callable[[str], str] = lambda option: option.lower()
        self.default_section = default_section
        self._sections: dict[str, dict[str, Any]] = {}
        self._defaults: dict[str, Any] = {}
        self._proxies: dict[str, SectionProxy] = {default_section: SectionProxy(self, default_section)}
        self._delimiters: list[str] = list(delimiters)
        self._comments: list[str] = list(comment_prefixes or ())
        self._inline: list[str] = list(inline_comment_prefixes or ())
        self._strict = strict
        self._allow_no_value = allow_no_value
        self._empty_lines = empty_lines_in_values
        self._interpolation: Interpolation = self._usual_interpolation() if interpolation is _UNSET \
            else Interpolation() if interpolation is None else interpolation
        if defaults:
            self.read_dict({default_section: defaults})

    def _usual_interpolation(self) -> Interpolation:
        return Interpolation()

    # -- what there is -------------------------------------------------------
    def defaults(self) -> dict[str, Any]:
        return self._defaults

    def sections(self) -> list[str]:
        return list(self._sections)

    def has_section(self, section: Any) -> bool:
        return section in self._sections

    def options(self, section: Any) -> list[str]:
        if section not in self._sections:
            raise NoSectionError(section)
        return list({**self._sections[section], **self._defaults})

    def has_option(self, section: Any, option: str) -> bool:
        key = self.optionxform(option)
        if not section or section == self.default_section:
            return key in self._defaults
        return section in self._sections and (key in self._sections[section] or key in self._defaults)

    def add_section(self, section: Any) -> None:
        if self._checks_values and not isinstance(section, str):
            raise TypeError("section names must be strings")
        if section == self.default_section:
            raise ValueError(f"Invalid section name: {section!r}")
        if section in self._sections:
            raise DuplicateSectionError(section)
        self._new_section(section)

    def _new_section(self, section: str) -> dict[str, Any]:
        made: dict[str, Any] = {}
        self._sections[section] = made
        self._proxies[section] = SectionProxy(self, section)
        return made

    def __getitem__(self, key: str) -> SectionProxy:
        if key != self.default_section and key not in self._sections:
            raise KeyError(key)
        return self._proxies[key]

    def __setitem__(self, key: str, value: Any) -> None:
        if key in self and self[key] is value:
            return
        if key == self.default_section:
            self._defaults.clear()
        elif key in self._sections:
            self._sections[key].clear()
        self.read_dict({key: value})

    def __delitem__(self, key: str) -> None:
        if key == self.default_section:
            raise ValueError("Cannot remove the default section.")
        if key not in self._sections:
            raise KeyError(key)
        self.remove_section(key)

    def __contains__(self, key: object) -> bool:
        return key == self.default_section or key in self._sections

    def __len__(self) -> int:
        return len(self._sections) + 1

    def __iter__(self) -> Iterator[str]:
        return iter([self.default_section, *self._sections])

    def keys(self) -> list[str]:
        return [self.default_section, *self._sections]

    def values(self) -> list[SectionProxy]:
        return [self._proxies[name] for name in self.keys()]

    # -- reading files -------------------------------------------------------
    def read(self, filenames: Any, encoding: Optional[str] = None) -> list[str]:
        names = [filenames] if isinstance(filenames, str) or hasattr(filenames, "__fspath__") else list(filenames)
        done: list[str] = []
        for given in names:
            name = os.fspath(given)
            try:
                with open(name, encoding=encoding) as file:
                    self._read(file.read().splitlines(True), name)
            except OSError:
                continue
            done.append(name)
        return done

    def read_file(self, f: Any, source: Optional[str] = None) -> None:
        if source is None:
            source = f.name if hasattr(f, "name") else "<???>"
        self._read([line for line in f], source)

    def read_string(self, string: str, source: str = "<string>") -> None:
        self._read(_lines(string), source)

    def read_dict(self, dictionary: Any, source: str = "<dict>") -> None:
        added: set[Any] = set()
        for name, pairs in dictionary.items():
            section = str(name)
            if section != self.default_section and section not in self._sections:
                self.add_section(section)
            elif self._strict and section in added:
                raise DuplicateSectionError(section, source)
            added.add(section)
            given: Any = pairs
            for key in given.keys():
                option = self.optionxform(str(key))
                value = given[key]
                if value is not None:
                    value = str(value)
                if self._strict and (section, option) in added:
                    raise DuplicateOptionError(section, option, source)
                added.add((section, option))
                self.set(section, option, value)

    def _without_comment(self, line: str) -> Optional[str]:
        """The line up to its comment, or None if there is no comment."""
        start = -1
        for prefix in self._inline:
            i = line.find(prefix)
            while i >= 0 and (start < 0 or i < start):
                if i == 0 or line[i - 1].isspace():
                    start = i
                    break
                i = line.find(prefix, i + 1)
        bare = line.strip()
        if any(bare.startswith(prefix) for prefix in self._comments):
            start = 0
        return None if start < 0 else line[:start]

    def _split(self, text: str) -> Optional[tuple[str, Optional[str]]]:
        """'name = value' at its first delimiter; None if it has none and needs one."""
        at, size = -1, 0
        for delimiter in self._delimiters:
            i = text.find(delimiter)
            if i >= 0 and (at < 0 or i < at):
                at, size = i, len(delimiter)
        if at >= 0:
            return text[:at], text[at + size:].strip()
        return (text, None) if self._allow_no_value else None

    def _read(self, lines: list[str], source: Any) -> None:
        added: set[tuple[str, Optional[str]]] = set()
        section = ""
        current: Optional[dict[str, Any]] = None
        option: Optional[str] = None
        values: list[tuple[dict[str, Any], str, list[str]]] = []      # what each option gets in the end
        level: int = 0
        problem: Optional[ParsingError] = None
        for number, line in enumerate(lines, 1):
            kept = self._without_comment(line)
            text = (line if kept is None else kept).strip()
            if not text:
                if not self._empty_lines:
                    level = 1 << 60                           # the value ends here
                elif kept is None and current is not None and option and current[option] is not None:
                    values[-1][2].append("")
                continue
            indent = len(line) - len(line.lstrip())
            if current is not None and option and indent > level:
                if current[option] is None:
                    raise MultilineContinuationError(source, number, line)
                values[-1][2].append(text)
                continue
            level = indent
            end = text.rfind("]")
            if text[0] == "[" and end > 1:
                section = text[1:end]
                option = None
                if section in self._sections:
                    if self._strict and (section, None) in added:
                        raise DuplicateSectionError(section, source, number)
                    current = self._sections[section]
                    added.add((section, None))
                elif section == self.default_section:
                    current = self._defaults
                else:
                    current = self._new_section(section)
                    added.add((section, None))
                continue
            if current is None:
                raise MissingSectionHeaderError(source, number, line)
            pair = self._split(text)
            if pair is None or not pair[0]:
                if problem is None:
                    problem = ParsingError(source)
                problem.append(number, repr(line))
                if pair is None:
                    continue
            option = self.optionxform(pair[0].rstrip())
            if self._strict and (section, option) in added:
                raise DuplicateOptionError(section, option, source, number)
            added.add((section, option))
            if pair[1] is None:
                current[option] = None
            else:
                current[option] = pair[1]
                values.append((current, option, [pair[1]]))
        for target, name, parts in values:
            if target.get(name) is not None:
                target[name] = "\n".join(parts).rstrip()
        if problem is not None:
            raise problem

    # -- values --------------------------------------------------------------
    def _known(self, section: Any, vars: Any) -> dict[str, Any]:
        """The options of a section on top of the defaults, and `vars` on top of both."""
        if section not in self._sections and section != self.default_section:
            raise NoSectionError(section)
        known = dict(self._defaults)
        known.update(self._sections.get(section, {}))
        if vars:
            for key, value in vars.items():
                known[self.optionxform(key)] = None if value is None else str(value)
        return known

    def get(self, section: Any, option: str, *, raw: bool = False, vars: Any = None, fallback: Any = _UNSET) -> Any:
        if section not in self._sections and section != self.default_section:
            if fallback is _UNSET:
                raise NoSectionError(section)
            return fallback
        known = self._known(section, vars)
        key = self.optionxform(option)
        if key not in known:
            if fallback is _UNSET:
                raise NoOptionError(key, section)
            return fallback
        value = known[key]
        if raw or value is None:
            return value
        return self._interpolation.before_get(self, section, key, value, known)

    def getint(self, section: Any, option: str, *, raw: bool = False, vars: Any = None, fallback: Any = _UNSET) -> Any:
        if fallback is not _UNSET and not self._has(section, option, vars):
            return fallback
        return int(self.get(section, option, raw=raw, vars=vars))

    def getfloat(self, section: Any, option: str, *, raw: bool = False, vars: Any = None, fallback: Any = _UNSET) -> Any:
        if fallback is not _UNSET and not self._has(section, option, vars):
            return fallback
        return float(self.get(section, option, raw=raw, vars=vars))

    def getboolean(self, section: Any, option: str, *, raw: bool = False, vars: Any = None, fallback: Any = _UNSET) -> Any:
        if fallback is not _UNSET and not self._has(section, option, vars):
            return fallback
        value: str = self.get(section, option, raw=raw, vars=vars)
        if value.lower() not in _STATES:
            raise ValueError(f"Not a boolean: {value}")
        return _STATES[value.lower()]

    def _has(self, section: Any, option: str, vars: Any) -> bool:
        if section not in self._sections and section != self.default_section:
            return False
        return self.optionxform(option) in self._known(section, vars)

    def items(self, section: Any = _UNSET, raw: bool = False, vars: Any = None) -> list[tuple[str, Any]]:
        if section is _UNSET:
            return [(name, self._proxies[name]) for name in self.keys()]
        if section not in self._sections and section != self.default_section:
            raise NoSectionError(section)
        known = self._known(section, None)
        names = list(known)
        if vars:
            known = self._known(section, vars)
        if raw:
            return [(name, known[name]) for name in names]
        return [(name, self._interpolation.before_get(self, section, name, known[name], known)) for name in names]

    def _check(self, option: Any = "", value: Any = "") -> None:
        if not isinstance(option, str):
            raise TypeError("option keys must be strings")
        if (not self._allow_no_value or value) and not isinstance(value, str):
            raise TypeError("option values must be strings")

    def set(self, section: Any, option: str, value: Any = None) -> None:
        if self._checks_values:
            self._check(option, value)
        if value:
            value = self._interpolation.before_set(self, section, option, value)
        if not section or section == self.default_section:
            self._defaults[self.optionxform(option)] = value
        elif section in self._sections:
            self._sections[section][self.optionxform(option)] = value
        else:
            raise NoSectionError(section)

    def remove_option(self, section: Any, option: str) -> bool:
        if section and section != self.default_section and section not in self._sections:
            raise NoSectionError(section)
        options = self._defaults if not section or section == self.default_section else self._sections[section]
        key = self.optionxform(option)
        if key not in options:
            return False
        del options[key]
        return True

    def remove_section(self, section: Any) -> bool:
        if section not in self._sections:
            return False
        del self._sections[section]
        del self._proxies[section]
        return True

    def write(self, fp: Any, space_around_delimiters: bool = True) -> None:
        between = f" {self._delimiters[0]} " if space_around_delimiters else self._delimiters[0]
        if self._defaults:
            self._write_section(fp, self.default_section, self._defaults, between)
        for name, options in self._sections.items():
            self._write_section(fp, name, options, between)

    def _write_section(self, fp: Any, name: str, options: dict[str, Any], between: str) -> None:
        fp.write(f"[{name}]\n")
        for key, value in options.items():
            if value is None and self._allow_no_value:
                fp.write(f"{key}\n")
            else:
                text = str(value).replace("\n", "\n\t")
                fp.write(f"{key}{between}{text}\n")
        fp.write("\n")


class ConfigParser(RawConfigParser):
    _checks_values = True

    def _usual_interpolation(self) -> Interpolation:
        return BasicInterpolation()


def _lines(text: str) -> list[str]:
    """What io.StringIO gives: lines end with a newline only."""
    lines = [line + "\n" for line in text.split("\n")]
    last = lines.pop()[:-1]
    return lines + [last] if last else lines
