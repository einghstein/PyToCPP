"""stat: the numbers of os.stat().st_mode."""
from __future__ import annotations

ST_MODE = 0
ST_INO = 1
ST_DEV = 2
ST_NLINK = 3
ST_UID = 4
ST_GID = 5
ST_SIZE = 6
ST_ATIME = 7
ST_MTIME = 8
ST_CTIME = 9
S_IFDOOR = 0o0
S_IFPORT = 0o0
S_IFWHT = 0o0
S_IXOTH = 0o1
S_IWOTH = 0o2
S_IROTH = 0o4
S_IRWXO = 0o7
S_IXGRP = 0o10
S_IWGRP = 0o20
S_IRGRP = 0o40
S_IRWXG = 0o70
S_IEXEC = 0o100
S_IXUSR = 0o100
S_IWRITE = 0o200
S_IWUSR = 0o200
S_IREAD = 0o400
S_IRUSR = 0o400
S_IRWXU = 0o700
S_ISVTX = 0o1000
S_ISGID = 0o2000
S_ISUID = 0o4000
S_IFIFO = 0o10000
S_IFCHR = 0o20000
S_IFDIR = 0o40000
S_IFBLK = 0o60000
S_IFREG = 0o100000
S_IFLNK = 0o120000
S_IFSOCK = 0o140000


def S_IFMT(mode: int) -> int:
    return mode & 0o170000


def S_IMODE(mode: int) -> int:
    return mode & 0o7777


def S_ISDIR(mode: int) -> bool:
    return mode & 0o170000 == S_IFDIR


def S_ISCHR(mode: int) -> bool:
    return mode & 0o170000 == S_IFCHR


def S_ISBLK(mode: int) -> bool:
    return mode & 0o170000 == S_IFBLK


def S_ISREG(mode: int) -> bool:
    return mode & 0o170000 == S_IFREG


def S_ISFIFO(mode: int) -> bool:
    return mode & 0o170000 == S_IFIFO


def S_ISLNK(mode: int) -> bool:
    return mode & 0o170000 == S_IFLNK


def S_ISSOCK(mode: int) -> bool:
    return mode & 0o170000 == S_IFSOCK


_KINDS = {S_IFLNK: "l", S_IFSOCK: "s", S_IFREG: "-", S_IFBLK: "b", S_IFDIR: "d", S_IFCHR: "c", S_IFIFO: "p"}


def filemode(mode: int) -> str:
    """'-rwxr-xr-x', as in `ls -l`."""
    text = _KINDS.get(mode & 0o170000, "?")
    for shift, special, letter in ((6, S_ISUID, "s"), (3, S_ISGID, "s"), (0, S_ISVTX, "t")):
        bits = mode >> shift
        text += "r" if bits & 4 else "-"
        text += "w" if bits & 2 else "-"
        if mode & special:
            text += letter if bits & 1 else letter.upper()
        else:
            text += "x" if bits & 1 else "-"
    return text
