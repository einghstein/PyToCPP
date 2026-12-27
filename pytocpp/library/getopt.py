"""getopt: options in the style of the C function, such as `-v -o FILE --long=VALUE`."""
import os


class GetoptError(Exception):
    def __init__(self, msg: str, opt: str = "") -> None:
        self.msg = msg
        self.opt = opt
        super().__init__(msg, opt)

    def __str__(self) -> str:
        return self.msg


error = GetoptError


def _long(option: str, known: list[str], rest: list[str]) -> tuple[str, str]:
    """The full name and the value of `--option`, which may be shortened."""
    name, equals, value = option.partition("=")
    fitting = [k for k in known if k.startswith(name)]
    if not fitting:
        raise GetoptError(f"option --{name} not recognized", name)
    if name in fitting:
        return "--" + name, _no_value(name, equals, value)
    if name + "=" in fitting:
        full = name + "="
    elif len(fitting) > 1:
        raise GetoptError(f"option --{name} not a unique prefix", name)
    else:
        full = fitting[0]
    if not full.endswith("="):
        return "--" + full, _no_value(full, equals, value)
    full = full[:-1]
    if not equals:
        if not rest:
            raise GetoptError(f"option --{full} requires argument", full)
        value = rest.pop(0)
    return "--" + full, value


def _no_value(name: str, equals: str, value: str) -> str:
    if equals:
        raise GetoptError(f"option --{name} must not have an argument", name)
    return value


def _short(letters: str, known: str, rest: list[str], found: list[tuple[str, str]]) -> None:
    """The options in "-abc"; the rest of the letters may be the value of one."""
    while letters:
        letter, letters = letters[0], letters[1:]
        at = known.find(letter)
        if at < 0 or letter == ":":
            raise GetoptError(f"option -{letter} not recognized", letter)
        value = ""
        if known[at + 1:at + 2] == ":":
            if letters:
                value, letters = letters, ""
            elif rest:
                value = rest.pop(0)
            else:
                raise GetoptError(f"option -{letter} requires argument", letter)
        found.append(("-" + letter, value))


def _names(longopts: str | list[str]) -> list[str]:
    return [longopts] if isinstance(longopts, str) else list(longopts)


def getopt(args: list[str], shortopts: str, longopts: str | list[str] = []) -> tuple[list[tuple[str, str]], list[str]]:
    """Stops at the first argument that is no option."""
    found: list[tuple[str, str]] = []
    known, rest = _names(longopts), list(args)
    while rest and rest[0].startswith("-") and rest[0] != "-":
        option = rest.pop(0)
        if option == "--":
            break
        if option.startswith("--"):
            found.append(_long(option[2:], known, rest))
        else:
            _short(option[1:], shortopts, rest, found)
    return found, rest


def gnu_getopt(args: list[str], shortopts: str, longopts: str | list[str] = []) -> tuple[list[tuple[str, str]], list[str]]:
    """Options may also come after other arguments."""
    found: list[tuple[str, str]] = []
    others: list[str] = []
    known, rest = _names(longopts), list(args)
    stop = shortopts.startswith("+") or bool(os.environ.get("POSIXLY_CORRECT"))
    shortopts = shortopts.removeprefix("+")
    while rest:
        option = rest.pop(0)
        if option == "--":
            others += rest
            break
        if option.startswith("--"):
            found.append(_long(option[2:], known, rest))
        elif option.startswith("-") and option != "-":
            _short(option[1:], shortopts, rest, found)
        elif stop:
            others += [option, *rest]
            break
        else:
            others.append(option)
    return found, others
