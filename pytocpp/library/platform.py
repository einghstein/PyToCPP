"""platform: the names of the system, for Linux, and the Python version the program was translated for."""
import sys


def _read(name: str) -> str:
    try:
        with open("/proc/sys/kernel/" + name) as f:
            return f.read().strip()
    except OSError:
        return ""


def system() -> str:
    return _read("ostype")


def node() -> str:
    return _read("hostname")


def release() -> str:
    return _read("osrelease")


def version() -> str:
    return _read("version")


def machine() -> str:
    return _read("arch")


def python_version() -> str:
    v = sys.version_info
    return f"{v.major}.{v.minor}.{v.micro}"


def python_version_tuple() -> tuple[str, str, str]:
    v = sys.version_info
    return (str(v.major), str(v.minor), str(v.micro))


def python_implementation() -> str:
    return "CPython"
