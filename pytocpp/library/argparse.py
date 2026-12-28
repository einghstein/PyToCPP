"""argparse: command lines into objects, usage and help texts.

Written after the documented behaviour of Python 3.13.  Actions are chosen by name; classes
of your own derived from Action are not supported.
"""
from __future__ import annotations

import os
import re
import sys
import textwrap
from typing import Any, Callable, Iterable, Optional, Sequence

from _argparse import Namespace, terminal_columns

SUPPRESS = "==SUPPRESS=="
OPTIONAL = "?"
ZERO_OR_MORE = "*"
ONE_OR_MORE = "+"
PARSER = "A..."
REMAINDER = "..."
BooleanOptionalAction = "BooleanOptionalAction"

_UNSET = "==UNSET=="                    # an argument that was not given
_NEGATIVE_NUMBER = re.compile(r"-(?:\d+(?:_\d+)*(?:\.\d+(?:_\d+)*)?|\.\d+(?:_\d+)*)$")
_BLANKS = re.compile(r"\s+", re.ASCII)
_LONG_BREAK = re.compile(r"\n\n\n+")
_WITHOUT_VALUE = ("store_const", "store_true", "store_false", "append_const", "count", "help", "version",
                  "BooleanOptionalAction")
_WITH_VALUE = ("store", "append", "extend", "parsers")


class ArgumentTypeError(Exception):
    """Raised by a `type` function; its text is shown to the user."""


class Action:
    """What one argument does and how it is described."""

    def __init__(self, kind: str, option_strings: list[str], dest: str, nargs: Any = None, const: Any = None,
                 default: Any = None, type: Optional[Callable[[str], Any]] = None,
                 choices: Optional[list[Any]] = None, required: bool = False, help: Optional[str] = None,
                 metavar: Any = None, version: Optional[str] = None, deprecated: bool = False):
        self.kind = kind
        self.option_strings = option_strings
        self.dest = dest
        self.nargs = nargs
        self.const = const
        self.default = default
        self.type = type
        self.choices = choices
        self.required = required
        self.help = help
        self.metavar = metavar
        self.version = version
        self.deprecated = deprecated

    def format_usage(self) -> str:
        if self.kind == "BooleanOptionalAction":
            return " | ".join(self.option_strings)
        return self.option_strings[0]

    def _name(self) -> str:
        """How messages call it."""
        if self.option_strings:
            return "/".join(self.option_strings)
        shown = self.metavar
        if isinstance(shown, tuple):
            names = [str(part) for part in shown]
            if self.nargs == ONE_OR_MORE or self.nargs == ZERO_OR_MORE and len(names) == 2:
                return f"{names[0]}[, {names[1]}]"
            return ", ".join(names)
        if shown is not None and shown != SUPPRESS:
            return str(shown)
        if self.dest != SUPPRESS and self.dest:
            return self.dest
        if self.choices:
            return "{" + ",".join([str(c) for c in self.choices]) + "}"
        return "None"

    def _type_name(self) -> str:
        return str(getattr(self.type, "__name__", repr(self.type)))

    def _subactions(self) -> list[Action]:
        return []

    def _subparser(self, name: str) -> Optional[ArgumentParser]:
        return None

    def _is_deprecated(self, name: str) -> bool:
        return False


class ArgumentError(Exception):
    """Something is wrong with one argument (or with the whole line: None)."""

    def __init__(self, argument: Optional[Action], message: str):
        self.argument_name = None if argument is None else argument._name()
        self.message = message

    def __str__(self) -> str:
        if self.argument_name is None:
            return self.message
        return f"argument {self.argument_name}: {self.message}"


class FileType:
    """A `type` that opens files; "-" is stdin or stdout."""

    def __init__(self, mode: str = "r", bufsize: int = -1, encoding: Optional[str] = None,
                 errors: Optional[str] = None):
        self._mode = mode
        self._bufsize = bufsize
        self._encoding = encoding
        self._errors = errors

    def __call__(self, string: str) -> Any:
        if string == "-":
            if "r" in self._mode:
                return sys.stdin.buffer if "b" in self._mode else sys.stdin
            if any([c in self._mode for c in "wax"]):
                return sys.stdout.buffer if "b" in self._mode else sys.stdout
            raise ValueError(f'argument "-" with mode {self._mode!r}')
        try:
            return open(string, self._mode, self._bufsize, self._encoding, self._errors)
        except OSError as e:
            raise ArgumentTypeError(f"can't open '{string}': {e}") from None

    def __repr__(self) -> str:
        parts = [repr(self._mode)]
        if self._bufsize != -1:
            parts.append(repr(self._bufsize))
        if self._encoding is not None:
            parts.append(f"encoding={self._encoding!r}")
        if self._errors is not None:
            parts.append(f"errors={self._errors!r}")
        return f"FileType({', '.join(parts)})"


# -- help texts ------------------------------------------------------------------
class HelpFormatter:
    _raw_description = False
    _raw_text = False
    _show_defaults = False
    _show_types = False

    def __init__(self, prog: str, indent_increment: int = 2, max_help_position: int = 24,
                 width: Optional[int] = None):
        self._width = terminal_columns() - 2 if width is None else width
        self._prog = prog
        self._step = indent_increment
        self._max_help_position = min(max_help_position, max(self._width - 20, indent_increment * 2))

    # texts
    def _fill(self, text: str, indent: str) -> str:
        if "%(prog)" in text:
            text = text % {"prog": self._prog}
        if self._raw_description or self._raw_text:
            return "".join([indent + line for line in text.splitlines(keepends=True)]) + "\n\n"
        text = _BLANKS.sub(" ", text).strip()
        width = max(self._width - len(indent), 11)
        return textwrap.fill(text, width, initial_indent=indent, subsequent_indent=indent) + "\n\n"

    def _lines_of(self, text: str, width: int) -> list[str]:
        if self._raw_text:
            return text.splitlines()
        return textwrap.wrap(_BLANKS.sub(" ", text).strip(), width)

    def _help_of(self, action: Action) -> str:
        text = action.help or ""
        if self._show_defaults and "%(default)" not in text and action.default != SUPPRESS \
                and (action.option_strings or action.nargs in (OPTIONAL, ZERO_OR_MORE)):
            text += " (default: %(default)s)"
        values: dict[str, Any] = {"prog": self._prog}
        every: dict[str, Any] = {
            "option_strings": action.option_strings, "dest": action.dest, "nargs": action.nargs,
            "const": action.const, "default": action.default,
            "type": getattr(action.type, "__name__", action.type),
            "choices": None if action.choices is None else ", ".join([str(c) for c in action.choices]),
            "required": action.required, "help": action.help, "metavar": action.metavar,
            "version": action.version, "deprecated": action.deprecated}
        for name, value in every.items():
            if value != SUPPRESS:
                values[name] = value
        return text % values

    # names of values
    def _check_type(self, action: Action) -> None:
        if self._show_types and not hasattr(action.type, "__name__"):
            raise AttributeError(f"'{type(action.type).__name__}' object has no attribute '__name__'")

    def _metavars(self, action: Action, count: int) -> list[str]:
        found = action.metavar
        if found is None:
            if action.choices is not None:
                found = "{" + ",".join([str(c) for c in action.choices]) + "}"
            elif self._show_types and hasattr(action.type, "__name__"):
                found = str(action.type.__name__)
            else:
                found = action.dest.upper() if action.option_strings else action.dest
        if isinstance(found, tuple):
            return [str(part) for part in found]
        return [str(found)] * count

    def _values_of(self, action: Action) -> str:
        nargs = action.nargs
        if nargs is None:
            return self._joined(self._metavars(action, 1), 1)
        if nargs == OPTIONAL:
            return f"[{self._joined(self._metavars(action, 1), 1)}]"
        if nargs == ZERO_OR_MORE:
            names = self._metavars(action, 1)
            if len(names) == 2:
                return f"[{names[0]} [{names[1]} ...]]"
            return f"[{self._joined(names, 1)} ...]"
        if nargs == ONE_OR_MORE:
            names = self._metavars(action, 2)
            self._joined(names, 2)
            return f"{names[0]} [{names[1]} ...]"
        if nargs == REMAINDER:
            return "..."
        if nargs == PARSER:
            return f"{self._joined(self._metavars(action, 1), 1)} ..."
        if nargs == SUPPRESS:
            return ""
        if not isinstance(nargs, int):
            raise ValueError("invalid nargs value")
        return self._joined(self._metavars(action, nargs), nargs)

    def _joined(self, names: list[str], count: int) -> str:
        if len(names) != count:
            raise TypeError("not enough arguments for format string" if len(names) < count else
                            "not all arguments converted during string formatting")
        return " ".join(names)

    def _invocation(self, action: Action) -> str:
        if not action.option_strings:
            self._check_type(action)
            return " ".join(self._metavars(action, 1))
        if action.nargs == 0:
            return ", ".join(action.option_strings)
        self._check_type(action)
        return f"{', '.join(action.option_strings)} {self._values_of(action)}"

    # one argument
    def _action(self, action: Action, indent: int, longest: int) -> str:
        position = min(longest + 2, self._max_help_position)
        room = position - indent - 2
        header = self._invocation(action)
        out = " " * indent + header
        first = position
        if not action.help:
            out += "\n"
        elif len(header) <= room:
            out += " " * (room - len(header) + 2)
            first = 0
        else:
            out += "\n"
        text = self._help_of(action) if action.help and action.help.strip() else ""
        if text:
            lines = self._lines_of(text, max(self._width - position, 11))
            out += " " * first + lines[0] + "\n"
            for line in lines[1:]:
                out += " " * position + line + "\n"
        elif not out.endswith("\n"):
            out += "\n"
        for sub in action._subactions():
            out += self._action(sub, indent + self._step, longest)
        return out

    # the usage line
    def _usage(self, usage: Optional[str], actions: list[Action], groups: list[_MutuallyExclusiveGroup],
               prefix: str = "usage: ") -> str:
        if usage is not None:
            text = usage % {"prog": self._prog}
        else:
            optionals = [a for a in actions if a.option_strings]
            positionals = [a for a in actions if not a.option_strings]
            parts = " ".join(self._usage_parts(optionals + positionals, groups))
            text = f"{self._prog} {parts}" if parts and self._prog else parts or self._prog
            if len(prefix) + len(text) > self._width:
                text = self._wrapped_usage(prefix, self._usage_parts(optionals, groups),
                                           self._usage_parts(positionals, groups))
        return f"{prefix}{text}\n\n"

    def _wrapped_usage(self, prefix: str, options: list[str], others: list[str]) -> str:
        if len(prefix) + len(self._prog) <= 0.75 * self._width:
            indent = " " * (len(prefix) + len(self._prog) + 1)
            if options:
                lines = self._usage_lines([self._prog] + options, indent, len(prefix) - 1, True)
                lines += self._usage_lines(others, indent, len(indent) - 1, False)
            elif others:
                lines = self._usage_lines([self._prog] + others, indent, len(prefix) - 1, True)
            else:
                lines = [self._prog]
        else:
            indent = " " * len(prefix)
            lines = self._usage_lines(options + others, indent, len(indent) - 1, False)
            if len(lines) > 1:
                lines = self._usage_lines(options, indent, len(indent) - 1, False)
                lines += self._usage_lines(others, indent, len(indent) - 1, False)
            lines = [self._prog] + lines
        return "\n".join(lines)

    def _usage_lines(self, parts: list[str], indent: str, start: int, bare: bool) -> list[str]:
        lines: list[str] = []
        line: list[str] = []
        length = start
        for part in parts:
            if length + 1 + len(part) > self._width and line:
                lines.append(indent + " ".join(line))
                line = []
                length = len(indent) - 1
            line.append(part)
            length += len(part) + 1
        if line:
            lines.append(indent + " ".join(line))
        if bare:
            lines[0] = lines[0][len(indent):]
        return lines

    def _usage_parts(self, actions: list[Action], groups: list[_MutuallyExclusiveGroup]) -> list[str]:
        spans: dict[int, _MutuallyExclusiveGroup] = {}       # first action -> group
        grouped: set[int] = set()
        for group in groups:
            members = group._group_actions
            if not members:
                raise ValueError("empty group")
            if all([a.help == SUPPRESS for a in members]):
                continue
            start = next((i for i, a in enumerate(actions) if a is members[0]), -1)
            if start < 0 or len(actions) - start < len(members):
                continue
            if all([actions[start + i] is a for i, a in enumerate(members)]):
                spans[start] = group
                grouped.update(range(start, start + len(members)))
        parts: list[str] = []
        shown: list[bool] = []
        for i, action in enumerate(actions):
            part = ""
            if action.help == SUPPRESS:
                pass
            elif not action.option_strings:
                self._check_type(action)
                part = self._values_of(action)
                if i in grouped and part.startswith("[") and part.endswith("]"):
                    part = part[1:-1]
            else:
                if action.nargs != 0:
                    self._check_type(action)
                part = action.format_usage() if action.nargs == 0 \
                    else f"{action.option_strings[0]} {self._values_of(action)}"
                if not action.required and i not in grouped:
                    part = f"[{part}]"
            parts.append(part)
            shown.append(action.help != SUPPRESS)
        for start in sorted(spans, reverse=True):
            group = spans[start]
            end = start + len(group._group_actions)
            inside = [parts[i] for i in range(start, end) if shown[i]]
            opening, closing = "(" if len(inside) > 1 else "", ")" if len(inside) > 1 else ""
            if not group.required:
                opening, closing = "[", "]"
            inside[0] = opening + inside[0]
            inside[-1] += closing
            for i in range(start, end):
                at = i - start
                shown[i] = at < len(inside)
                if shown[i]:
                    parts[i] = inside[at] + (" |" if at < len(inside) - 1 else "")
        return [part for part, visible in zip(parts, shown) if visible]


class RawDescriptionHelpFormatter(HelpFormatter):
    _raw_description = True


class RawTextHelpFormatter(RawDescriptionHelpFormatter):
    _raw_text = True


class ArgumentDefaultsHelpFormatter(HelpFormatter):
    _show_defaults = True


class MetavarTypeHelpFormatter(HelpFormatter):
    _show_types = True


# -- groups ------------------------------------------------------------------------
class _ArgumentGroup:
    def __init__(self, parser: ArgumentParser, title: Optional[str], description: Optional[str]):
        self._parser = parser
        self.title = title
        self.description = description
        self._group_actions: list[Action] = []

    def add_argument(self, *names: str, action: str = "store", nargs: Any = None, const: Any = _UNSET,
                     default: Any = _UNSET, type: Optional[Callable[[str], Any]] = None,
                     choices: Optional[Iterable[Any]] = None, required: Optional[bool] = None,
                     help: Optional[str] = None, metavar: Any = None, dest: Optional[str] = None,
                     version: Optional[str] = None, deprecated: bool = False) -> Action:
        made = self._parser._make_action(list(names), action, nargs, const, default, type, choices, required,
                                         help, metavar, dest, version, deprecated)
        self._add(made)
        return made

    def add_mutually_exclusive_group(self, *, required: bool = False) -> _MutuallyExclusiveGroup:
        group = _MutuallyExclusiveGroup(self._parser, self, required)
        self._parser._mutually_exclusive_groups.append(group)
        return group

    def _add(self, action: Action) -> None:
        self._parser._register(action)
        self._group_actions.append(action)


class _MutuallyExclusiveGroup:
    def __init__(self, parser: ArgumentParser, container: Optional[_ArgumentGroup], required: bool):
        self._parser = parser
        self._container = container
        self.required = required
        self._group_actions: list[Action] = []

    def add_argument(self, *names: str, action: str = "store", nargs: Any = None, const: Any = _UNSET,
                     default: Any = _UNSET, type: Optional[Callable[[str], Any]] = None,
                     choices: Optional[Iterable[Any]] = None, required: Optional[bool] = None,
                     help: Optional[str] = None, metavar: Any = None, dest: Optional[str] = None,
                     version: Optional[str] = None, deprecated: bool = False) -> Action:
        made = self._parser._make_action(list(names), action, nargs, const, default, type, choices, required,
                                         help, metavar, dest, version, deprecated)
        self._add(made)
        return made

    def _add(self, action: Action) -> None:
        if action.required:
            raise ValueError("mutually exclusive arguments must be optional")
        if self._container is not None:
            self._container._add(action)
        else:
            self._parser._add(action)
        self._group_actions.append(action)


class _SubParsersAction(Action):
    """The commands of a program."""

    def __init__(self, prog: str, parser: ArgumentParser, dest: str, required: bool, help: Optional[str],
                 metavar: Optional[str]):
        super().__init__("parsers", [], dest, nargs=PARSER, choices=[], required=required, help=help,
                         metavar=metavar)
        self._prog_prefix = prog
        self._parent = parser
        self._parsers: dict[str, ArgumentParser] = {}
        self._listed: list[Action] = []
        self._deprecated: set[str] = set()

    def add_parser(self, name: str, *, help: Optional[str] = _UNSET, aliases: Sequence[str] = (),
                   deprecated: bool = False, prog: Optional[str] = None, usage: Optional[str] = None,
                   description: Optional[str] = None, epilog: Optional[str] = None,
                   parents: Sequence[ArgumentParser] = (),
                   formatter_class: Callable[[str], HelpFormatter] = HelpFormatter, prefix_chars: str = "-",
                   fromfile_prefix_chars: Optional[str] = None, argument_default: Any = None,
                   conflict_handler: str = "error", add_help: bool = True, allow_abbrev: bool = True,
                   exit_on_error: bool = True) -> ArgumentParser:
        if name in self._parsers:
            raise ArgumentError(self, f"conflicting subparser: {name}")
        for alias in aliases:
            if alias in self._parsers:
                raise ArgumentError(self, f"conflicting subparser alias: {alias}")
        if help != _UNSET:
            shown = f"{name} ({', '.join(aliases)})" if aliases else name
            self._listed.append(Action("store", [], shown, help=help, metavar=shown))
        parser = ArgumentParser(prog or f"{self._prog_prefix} {name}", usage, description, epilog, parents,
                                formatter_class, prefix_chars, fromfile_prefix_chars, argument_default,
                                conflict_handler, add_help, allow_abbrev, exit_on_error)
        for known in [name, *aliases]:
            self._parsers[known] = parser
            if self.choices is not None:
                self.choices.append(known)
            if deprecated:
                self._deprecated.add(known)
        return parser

    def _subactions(self) -> list[Action]:
        return self._listed

    def _subparser(self, name: str) -> Optional[ArgumentParser]:
        return self._parsers.get(name)

    def _is_deprecated(self, name: str) -> bool:
        return name in self._deprecated


class _Option:
    """What an argument that looks like an option can mean."""

    def __init__(self, action: Optional[Action], text: str, sep: Optional[str], value: Optional[str]):
        self.action = action
        self.text = text
        self.sep = sep
        self.value = value


# -- the parser ----------------------------------------------------------------------
class ArgumentParser:
    def __init__(self, prog: Optional[str] = None, usage: Optional[str] = None,
                 description: Optional[str] = None, epilog: Optional[str] = None,
                 parents: Sequence[ArgumentParser] = (),
                 formatter_class: Callable[[str], HelpFormatter] = HelpFormatter, prefix_chars: str = "-",
                 fromfile_prefix_chars: Optional[str] = None, argument_default: Any = None,
                 conflict_handler: str = "error", add_help: bool = True, allow_abbrev: bool = True,
                 exit_on_error: bool = True):
        if conflict_handler not in ("error", "resolve"):
            raise ValueError(f"invalid conflict_resolution value: {conflict_handler!r}")
        self.prog = os.path.basename(sys.argv[0]) if prog is None else prog
        self.usage = usage
        self.description = description
        self.epilog = epilog
        self.formatter_class = formatter_class
        self.prefix_chars = prefix_chars
        self.fromfile_prefix_chars = fromfile_prefix_chars
        self.argument_default = argument_default
        self.conflict_handler = conflict_handler
        self.add_help = add_help
        self.allow_abbrev = allow_abbrev
        self.exit_on_error = exit_on_error
        self._actions: list[Action] = []
        self._by_option: dict[str, Action] = {}
        self._defaults: dict[str, Any] = {}
        self._negative_options = False
        self._mutually_exclusive_groups: list[_MutuallyExclusiveGroup] = []
        self._positionals = _ArgumentGroup(self, "positional arguments", None)
        self._optionals = _ArgumentGroup(self, "options", None)
        self._groups = [self._positionals, self._optionals]
        self._commands: Optional[_SubParsersAction] = None
        self._extras_of_commands: list[str] = []
        if add_help:
            sign = "-" if "-" in prefix_chars else prefix_chars[0]
            self.add_argument(sign + "h", sign * 2 + "help", action="help", default=SUPPRESS,
                              help="show this help message and exit")
        for parent in parents:
            self._take_over(parent)

    def _take_over(self, parent: ArgumentParser) -> None:
        """Share the arguments of another parser."""
        by_title: dict[Optional[str], _ArgumentGroup] = {}
        for group in self._groups:
            if group.title in by_title:
                raise ValueError(f"cannot merge actions - two groups are named {group.title!r}")
            by_title[group.title] = group
        exclusive: list[tuple[_MutuallyExclusiveGroup, _MutuallyExclusiveGroup]] = []
        for group in parent._groups:
            if group.title not in by_title:
                by_title[group.title] = self.add_argument_group(group.title, group.description)
        for old in parent._mutually_exclusive_groups:
            container = None if old._container is None else by_title[old._container.title]
            new = _MutuallyExclusiveGroup(self, container, old.required)
            self._mutually_exclusive_groups.append(new)
            exclusive.append((old, new))
        for action in parent._actions:
            chosen = next((new for old, new in exclusive if any([a is action for a in old._group_actions])), None)
            if chosen is not None:
                chosen._add(action)
                continue
            for group in parent._groups:
                if any([a is action for a in group._group_actions]):
                    by_title[group.title]._add(action)
        self._defaults.update(parent._defaults)

    # adding arguments
    def add_argument(self, *names: str, action: str = "store", nargs: Any = None, const: Any = _UNSET,
                     default: Any = _UNSET, type: Optional[Callable[[str], Any]] = None,
                     choices: Optional[Iterable[Any]] = None, required: Optional[bool] = None,
                     help: Optional[str] = None, metavar: Any = None, dest: Optional[str] = None,
                     version: Optional[str] = None, deprecated: bool = False) -> Action:
        made = self._make_action(list(names), action, nargs, const, default, type, choices, required, help,
                                 metavar, dest, version, deprecated)
        try:
            self.formatter_class(self.prog)._values_of(made)
        except TypeError:
            raise ValueError("length of metavar tuple does not match nargs") from None
        self._add(made)
        return made

    def _make_action(self, names: list[str], kind: str, nargs: Any, const: Any, default: Any,
                     type: Optional[Callable[[str], Any]], choices: Optional[Iterable[Any]],
                     required: Optional[bool], help: Optional[str], metavar: Any, dest: Optional[str],
                     version: Optional[str], deprecated: bool) -> Action:
        if kind not in _WITHOUT_VALUE and kind not in _WITH_VALUE or kind == "parsers":
            raise ValueError(f'unknown action "{kind}"')
        if kind in ("help", "version") and (required is not None or not names
                                            or names[0][0] not in self.prefix_chars):
            raise TypeError(f"the action {kind!r} takes no 'required' and needs options")
        needed = bool(required)
        if not names or len(names) == 1 and names[0][0] not in self.prefix_chars:
            if names and dest is not None:
                raise ValueError("dest supplied twice for positional argument")
            if required is not None:
                raise TypeError("'required' is an invalid argument for positionals")
            if dest is None and not names:
                raise TypeError("a positional argument needs a name")
            target = names[0] if names else str(dest)
            names = []
            needed = not (nargs in (OPTIONAL, ZERO_OR_MORE, REMAINDER, SUPPRESS) or nargs == 0)
        else:
            target = self._dest_of(names, dest)
        if default == _UNSET:
            if target in self._defaults:
                default = self._defaults[target]
            else:
                default = self.argument_default
                if default is None and kind in ("store_true", "store_false"):
                    default = kind == "store_false"
        if kind in _WITHOUT_VALUE:
            if nargs is not None:
                raise TypeError(f"the action {kind!r} takes no nargs")
            nargs = 0
            if kind in ("help", "version") and default is None:
                default = SUPPRESS
        elif nargs == 0 and nargs is not False:
            raise ValueError("nargs for append actions must be != 0; if arg strings are not supplying the "
                             "value to append, the append const action may be more appropriate"
                             if kind != "store" else
                             "nargs for store actions must be != 0; if you have nothing to store, actions "
                             "such as store true or store const may be more appropriate")
        if const == _UNSET:
            const = None
        elif kind in ("store", "append", "extend") and const is not None and nargs != OPTIONAL:
            raise ValueError(f"nargs must be {OPTIONAL!r} to supply const")
        if kind in ("store_true", "store_false"):
            const = kind == "store_true"
        if kind == "BooleanOptionalAction":
            every: list[str] = []
            for name in names:
                every.append(name)
                if name.startswith("--"):
                    every.append("--no-" + name[2:])
            names = every
        if kind == "version" and help is None:
            help = "show program's version number and exit"
        return Action(kind, names, target, nargs, const, default, type,
                      None if choices is None else list(choices), needed, help, metavar, version, deprecated)

    def _dest_of(self, names: list[str], dest: Optional[str]) -> str:
        long = ""
        for name in names:
            if name[0] not in self.prefix_chars:
                raise ValueError(f"invalid option string {name!r}: must start with a character "
                                 f"{self.prefix_chars!r}")
            if not long and len(name) > 1 and name[1] in self.prefix_chars:
                long = name
        if dest is not None:
            return dest
        found = (long or names[0]).lstrip(self.prefix_chars)
        if not found:
            raise ValueError(f"dest= is required for options like {names[-1]!r}")
        return found.replace("-", "_")

    def _register(self, action: Action) -> None:
        taken = [name for name in action.option_strings if name in self._by_option]
        if taken and self.conflict_handler == "error":
            many = "s" if len(taken) > 1 else ""
            raise ArgumentError(action, f"conflicting option string{many}: {', '.join(taken)}")
        for name in taken:
            old = self._by_option.pop(name)
            if name not in old.option_strings:
                raise ValueError("list.remove(x): x not in list")
            old.option_strings.remove(name)
            if not old.option_strings:
                self._forget(old)
        self._actions.append(action)
        for name in action.option_strings:
            self._by_option[name] = action
            if _NEGATIVE_NUMBER.match(name):
                self._negative_options = True

    def _forget(self, action: Action) -> None:
        self._actions = [a for a in self._actions if a is not action]
        for group in self._groups:
            group._group_actions = [a for a in group._group_actions if a is not action]

    def _add(self, action: Action) -> None:
        (self._optionals if action.option_strings else self._positionals)._add(action)

    def add_argument_group(self, title: Optional[str] = None,
                           description: Optional[str] = None) -> _ArgumentGroup:
        group = _ArgumentGroup(self, title, description)
        self._groups.append(group)
        return group

    def add_mutually_exclusive_group(self, *, required: bool = False) -> _MutuallyExclusiveGroup:
        group = _MutuallyExclusiveGroup(self, None, required)
        self._mutually_exclusive_groups.append(group)
        return group

    def add_subparsers(self, *, title: Optional[str] = _UNSET, description: Optional[str] = _UNSET,
                       prog: Optional[str] = None, dest: str = SUPPRESS, required: bool = False,
                       help: Optional[str] = None, metavar: Optional[str] = None) -> _SubParsersAction:
        if self._commands is not None:
            raise ArgumentError(None, "cannot have multiple subparser arguments")
        group = self._positionals
        if title != _UNSET or description != _UNSET:
            group = self.add_argument_group("subcommands" if title == _UNSET else title,
                                            None if description == _UNSET else description)
        if prog is None:
            prog = "" if self.usage == SUPPRESS else self.formatter_class(self.prog)._usage(
                self.usage, [a for a in self._actions if not a.option_strings],
                self._mutually_exclusive_groups, "").strip()
        made = _SubParsersAction(prog, self, dest, required, help, metavar)
        group._add(made)
        self._commands = made
        return made

    def set_defaults(self, **kwargs: Any) -> None:
        self._defaults.update(kwargs)
        for action in self._actions:
            if action.dest in kwargs:
                action.default = kwargs[action.dest]

    def get_default(self, dest: str) -> Any:
        for action in self._actions:
            if action.dest == dest and action.default is not None:
                return action.default
        return self._defaults.get(dest)

    # texts
    def format_usage(self) -> str:
        formatter = self.formatter_class(self.prog)
        return self._tidy(self._usage_text(formatter))

    def _usage_text(self, formatter: HelpFormatter) -> str:
        if self.usage == SUPPRESS:
            return ""
        return formatter._usage(self.usage, self._actions, self._mutually_exclusive_groups)

    def format_help(self) -> str:
        formatter = self.formatter_class(self.prog)
        step = formatter._step
        longest = 0
        for action in self._actions:
            if action.help != SUPPRESS:
                longest = max(longest, len(formatter._invocation(action)) + step)
                for sub in action._subactions():
                    longest = max(longest, len(formatter._invocation(sub)) + 2 * step)
        text = self._usage_text(formatter)
        if self.description is not None and self.description != SUPPRESS:
            text += formatter._fill(self.description, "")
        for group in self._groups:
            inside = ""
            if group.description is not None and group.description != SUPPRESS:
                inside = formatter._fill(group.description, " " * step)
            for action in group._group_actions:
                if action.help != SUPPRESS:
                    inside += formatter._action(action, step, longest)
            if inside:
                title = "" if group.title is None or group.title == SUPPRESS else f"{group.title}:\n"
                text += f"\n{title}{inside}\n"
        if self.epilog is not None and self.epilog != SUPPRESS:
            text += formatter._fill(self.epilog, "")
        return self._tidy(text)

    def _tidy(self, text: str) -> str:
        return _LONG_BREAK.sub("\n\n", text).strip("\n") + "\n" if text else text

    def print_usage(self, file: Any = None) -> None:
        self._print(self.format_usage(), sys.stdout if file is None else file)

    def print_help(self, file: Any = None) -> None:
        self._print(self.format_help(), sys.stdout if file is None else file)

    def _print(self, message: Optional[str], file: Any) -> None:
        if message:
            file.write(message)

    def exit(self, status: int = 0, message: Optional[str] = None) -> None:
        self._print(message, sys.stderr)
        sys.exit(status)

    def error(self, message: str) -> None:
        self.print_usage(sys.stderr)
        self.exit(2, f"{self.prog}: error: {message}\n")

    def _warning(self, message: str) -> None:
        self._print(f"{self.prog}: warning: {message}\n", sys.stderr)

    # reading a command line
    def parse_args(self, args: Optional[Iterable[str]] = None,
                   namespace: Optional[Namespace] = None) -> Namespace:
        result, rest = self.parse_known_args(args, namespace)
        if rest:
            message = f"unrecognized arguments: {' '.join(rest)}"
            if not self.exit_on_error:
                raise ArgumentError(None, message)
            self.error(message)
        return result

    def parse_known_args(self, args: Optional[Iterable[str]] = None,
                         namespace: Optional[Namespace] = None) -> tuple[Namespace, list[str]]:
        words = sys.argv[1:] if args is None else list(args)
        result = _namespace(namespace)
        own: set[str] = set()                                # still the defaults
        for action in self._actions:
            if action.dest != SUPPRESS and action.default != SUPPRESS and not hasattr(result, action.dest):
                setattr(result, action.dest, action.default)
                own.add(action.dest)
        for dest, value in self._defaults.items():
            if not hasattr(result, dest):
                setattr(result, dest, value)
        self._extras_of_commands = []
        rest: list[str] = []
        if self.exit_on_error:
            try:
                rest = _Reader(self, words, result, own).run()
            except ArgumentError as problem:
                self.error(str(problem))
        else:
            rest = _Reader(self, words, result, own).run()
        return result, rest + self._extras_of_commands

    def convert_arg_line_to_args(self, arg_line: str) -> list[str]:
        return [arg_line]


def _namespace(given: Any) -> Namespace:
    if given is None:
        return Namespace()
    if isinstance(given, Namespace):
        return given
    raise TypeError(f"namespace must be an argparse.Namespace in C++, not {type(given).__name__}")


class _Reader:
    """Goes once through a command line."""

    def __init__(self, parser: ArgumentParser, words: list[str], result: Namespace, own: set[str]):
        self.parser = parser
        self.words = words if parser.fromfile_prefix_chars is None else self.with_files(words)
        self.result = result
        self.own = own
        self.seen: list[Action] = []
        self.given: list[Action] = []
        self.warned: set[str] = set()
        self.extras: list[str] = []
        self.options: dict[int, list[_Option]] = {}
        self.positionals = [a for a in parser._actions if not a.option_strings]
        # A for an argument, O for an option, - for "--"
        shape: list[str] = []
        for i, word in enumerate(self.words):
            if "-" in shape:
                shape.append("A")
            elif word == "--":
                shape.append("-")
            else:
                found = self.option_meanings(word)
                if found:
                    self.options[i] = found
                shape.append("O" if found else "A")
        self.shape = "".join(shape)

    def with_files(self, words: list[str]) -> list[str]:
        out: list[str] = []
        prefixes = self.parser.fromfile_prefix_chars or ""
        for word in words:
            if not word or word[0] not in prefixes:
                out.append(word)
                continue
            try:
                with open(word[1:]) as file:
                    inside: list[str] = []
                    for line in file.read().splitlines():
                        inside.extend(self.parser.convert_arg_line_to_args(line))
                    out.extend(self.with_files(inside))
            except OSError as problem:
                raise ArgumentError(None, str(problem)) from None
        return out

    def option_meanings(self, word: str) -> list[_Option]:
        """Empty for a word that is no option."""
        parser = self.parser
        if not word or word[0] not in parser.prefix_chars:
            return []
        if word in parser._by_option:
            return [_Option(parser._by_option[word], word, None, None)]
        if len(word) == 1:
            return []
        name, sep, value = word.partition("=")
        if sep and name in parser._by_option:
            return [_Option(parser._by_option[name], name, sep, value)]
        found = self.abbreviations(word)
        if found:
            return found
        if _NEGATIVE_NUMBER.match(word) and not parser._negative_options or " " in word:
            return []
        return [_Option(None, word, None, None)]

    def abbreviations(self, word: str) -> list[_Option]:
        parser = self.parser
        start, equals, rest = word.partition("=")
        sep = equals if equals else None
        value = rest if equals else None
        found: list[_Option] = []
        long = word[1] in parser.prefix_chars
        for name, action in parser._by_option.items():
            if not long and name == word[:2]:
                found.append(_Option(action, name, "", word[2:]))
            elif parser.allow_abbrev and name.startswith(start):
                found.append(_Option(action, name, sep, value))
        return found

    # counting values
    def pattern(self, action: Action) -> str:
        nargs = action.nargs
        option = bool(action.option_strings)
        if nargs is None:
            return "(A)" if option else "(-*A-*)"
        if nargs == OPTIONAL:
            return "(A?)" if option else "(-*A?-*)"
        if nargs == ZERO_OR_MORE:
            return "(A*)" if option else "(-*[A-]*)"
        if nargs == ONE_OR_MORE:
            return "(A+)" if option else "(-*A[A-]*)"
        if nargs == REMAINDER:
            return "([AO]*)" if option else "(.*)"
        if nargs == PARSER:
            return "(A[AO]*)" if option else "(-*A[-AO]*)"
        if nargs == SUPPRESS:
            return "()" if option else "(-*)"
        return f"([AO]{{{nargs}}})" if option else f"((?:-*A){{{nargs}}}-*)"

    def count_for(self, action: Action, shape: str) -> int:
        match = re.match(self.pattern(action), shape)
        if match is not None:
            return len(match.group(1))
        nargs = action.nargs
        if nargs is None:
            raise ArgumentError(action, "expected one argument")
        if nargs == OPTIONAL:
            raise ArgumentError(action, "expected at most one argument")
        if nargs == ONE_OR_MORE:
            raise ArgumentError(action, "expected at least one argument")
        raise ArgumentError(action, f"expected {nargs} argument{'' if nargs == 1 else 's'}")

    def counts_for_positionals(self, shape: str) -> list[int]:
        for i in range(len(self.positionals), 0, -1):
            match = re.match("".join([self.pattern(a) for a in self.positionals[:i]]), shape)
            if match is not None:
                counts = [len(match.group(k + 1)) for k in range(i)]
                if match.end() < len(shape) and shape[match.end()] == "O":
                    while counts and not counts[-1]:
                        counts.pop()
                return counts
        return []

    # values
    def convert(self, action: Action, text: str) -> Any:
        if action.type is None:
            return text
        try:
            return action.type(text)
        except ArgumentTypeError as problem:
            raise ArgumentError(action, str(problem)) from None
        except (TypeError, ValueError):
            raise ArgumentError(action, f"invalid {action._type_name()} value: {text!r}") from None

    def check(self, action: Action, value: Any) -> None:
        if action.choices is not None and value not in action.choices:
            choices = ", ".join([str(c) for c in action.choices])
            raise ArgumentError(action, f"invalid choice: {str(value)!r} (choose from {choices})")

    def value_of(self, action: Action, words: list[str]) -> Any:
        nargs = action.nargs
        if not words and nargs == OPTIONAL:
            value = action.const if action.option_strings else action.default
            if isinstance(value, str) and value != SUPPRESS:
                value = self.convert(action, value)
                self.check(action, value)
            return value
        if not words and nargs == ZERO_OR_MORE and not action.option_strings:
            if action.default is None:
                return words
            self.check(action, action.default)
            return action.default
        if len(words) == 1 and (nargs is None or nargs == OPTIONAL):
            value = self.convert(action, words[0])
            self.check(action, value)
            return value
        if nargs == SUPPRESS:
            return SUPPRESS
        values = [self.convert(action, word) for word in words]
        if nargs == PARSER:
            self.check(action, values[0])
        elif nargs != REMAINDER:
            for value in values:
                self.check(action, value)
        return values

    # doing it
    def take(self, action: Action, words: list[str], option: Optional[str] = None) -> None:
        self.seen.append(action)
        value = self.value_of(action, words)
        if action.option_strings or words:
            self.given.append(action)
            for group in self.parser._mutually_exclusive_groups:
                if any([a is action for a in group._group_actions]):
                    for other in group._group_actions:
                        if other is not action and any([g is other for g in self.given]):
                            raise ArgumentError(action, f"not allowed with argument {other._name()}")
        if isinstance(value, str) and value == SUPPRESS:
            return
        self.act(action, words, value, option)

    def act(self, action: Action, words: list[str], value: Any, option: Optional[str]) -> None:
        kind = action.kind
        if kind == "store":
            self.store(action, value)
        elif kind in ("store_const", "store_true", "store_false"):
            self.store(action, action.const)
        elif kind == "BooleanOptionalAction":
            if option is not None:
                self.store(action, not option.startswith("--no-"))
        elif kind == "count":
            count = getattr(self.result, action.dest, None)
            self.store(action, 1 if count is None else count + 1)
        elif kind in ("append", "append_const", "extend"):
            old = getattr(self.result, action.dest, None)
            if old is not None and not isinstance(old, list):
                raise AttributeError(f"'{type(old).__name__}' object has no attribute "
                                     f"'{'extend' if kind == 'extend' else 'append'}'")
            items: list[Any] = [] if old is None else list(old)
            if kind == "extend":
                items.extend(value)
            else:
                items.append(value if kind == "append" else action.const)
            self.store(action, items)
        elif kind == "help":
            self.parser.print_help()
            self.parser.exit()
        elif kind == "version":
            formatter = self.parser.formatter_class(self.parser.prog)
            self.parser._print(self.parser._tidy(formatter._fill(action.version or "", "")), sys.stdout)
            self.parser.exit()
        else:
            self.command(action, words)

    def store(self, action: Action, value: Any) -> None:
        if action.dest != SUPPRESS:
            setattr(self.result, action.dest, value)
            self.own.discard(action.dest)

    def command(self, action: Action, words: list[str]) -> None:
        name = words[0]
        self.store(action, name)
        parser = action._subparser(name)
        if parser is None:
            return
        if action._is_deprecated(name):
            self.parser._warning(f"command '{name}' is deprecated")
        inner, rest = parser.parse_known_args(words[1:], None)
        assert isinstance(inner, Namespace)     # else vars() could mean any class of the program
        for key, value in vars(inner).items():
            setattr(self.result, key, value)
            self.own.discard(key)
        self.parser._extras_of_commands.extend(rest)

    def take_option(self, start: int) -> int:
        meanings = self.options[start]
        if len(meanings) > 1:
            names = ", ".join([m.text for m in meanings])
            raise ArgumentError(None, f"ambiguous option: {self.words[start]} could match {names}")
        action = meanings[0].action
        name = meanings[0].text
        sep = meanings[0].sep
        value = meanings[0].value
        if action is None:
            self.extras.append(self.words[start])
            return start + 1
        todo: list[tuple[Action, list[str], str]] = []
        stop = start + 1
        while value is not None:
            count = self.count_for(action, "A")
            if count == 1:
                todo.append((action, [value], name))
                break
            if count != 0 or name[1] in self.parser.prefix_chars or value == "" \
                    or sep or value[0] in self.parser.prefix_chars:
                raise ArgumentError(action, f"ignored explicit argument {value!r}")
            todo.append((action, [], name))                  # -abc is -a -b -c
            name = name[0] + value[0]
            if name not in self.parser._by_option:
                self.extras.append(name[0] + value)
                break
            action = self.parser._by_option[name]
            value = value[1:]
            if not value:
                sep = value = None
            elif value[0] == "=":
                sep = "="
                value = value[1:]
            else:
                sep = ""
        if value is None:
            stop += self.count_for(action, self.shape[start + 1:])
            todo.append((action, self.words[start + 1:stop], name))
        for one, words, text in todo:
            if one.deprecated and text not in self.warned:
                self.parser._warning(f"option '{text}' is deprecated")
                self.warned.add(text)
            self.take(one, words, text)
        return stop

    def take_positionals(self, start: int) -> int:
        counts = self.counts_for_positionals(self.shape[start:])
        actions = self.positionals[:len(counts)]
        self.positionals = self.positionals[len(counts):]
        for action, count in zip(actions, counts):
            words = self.words[start:start + count]
            shape = self.shape[start:start + count]
            if action.nargs == PARSER:
                if shape[0] == "-":
                    words.remove("--")
            elif action.nargs != REMAINDER and "-" in shape:
                words.remove("--")
            start += count
            if words and action.deprecated and action.dest not in self.warned:
                self.parser._warning(f"argument '{action.dest}' is deprecated")
                self.warned.add(action.dest)
            self.take(action, words)
        return start

    def run(self) -> list[str]:
        at = 0
        last = max(self.options, default=-1)
        while at <= last:
            following = at
            while following not in self.options:
                following += 1
            if at != following:
                end = self.take_positionals(at)
                if end > at:
                    at = end
                    continue
            if at not in self.options:
                self.extras.extend(self.words[at:following])
                at = following
            at = self.take_option(at)
        at = self.take_positionals(at)
        self.extras.extend(self.words[at:])
        self.finish()
        return self.extras

    def finish(self) -> None:
        missing = []
        for action in self.parser._actions:
            if any([a is action for a in self.seen]):
                continue
            if action.required:
                missing.append(action._name())
            elif isinstance(action.default, str) and action.dest in self.own \
                    and getattr(self.result, action.dest) == action.default:
                setattr(self.result, action.dest, self.convert(action, action.default))
        if missing:
            raise ArgumentError(None, f"the following arguments are required: {', '.join(missing)}")
        for group in self.parser._mutually_exclusive_groups:
            if group.required and not any([g is a for a in group._group_actions for g in self.given]):
                names = " ".join([a._name() for a in group._group_actions if a.help != SUPPRESS])
                raise ArgumentError(None, f"one of the arguments {names} is required")
