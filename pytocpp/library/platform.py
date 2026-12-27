"""platform: what computer the program runs on.  Not here: uname(), architecture(), processor()."""
from __future__ import annotations

import os
import sys

from _process import libc_version


def system() -> str:
    return os.uname().sysname


def node() -> str:
    return os.uname().nodename


def release() -> str:
    return os.uname().release


def version() -> str:
    return os.uname().version


def machine() -> str:
    return os.uname().machine


def platform() -> str:
    return f"{system()}-{release()}-{machine()}-with-glibc{libc_version()}"


def python_version() -> str:
    return ".".join(python_version_tuple())


def python_version_tuple() -> tuple[str, str, str]:
    v = sys.version_info
    return str(v[0]), str(v[1]), str(v[2])


def python_implementation() -> str:
    return "CPython"
