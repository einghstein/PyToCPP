"""Names that C headers define as macros."""
from enum import Enum

TMP_MAX = 5
PATH_MAX = [1, 2]
OVERFLOW = "too much"
LITTLE_ENDIAN = True
B0, B50 = 0, 50


class Flow(Enum):
    ECHO = 1
    OVERFLOW = 2
    DOMAIN = 3


class Stat:
    st_mtime = 0.5

    def __init__(self, EPERM: int) -> None:
        self.EPERM = EPERM
        self.st_atime = 1

    def major(self) -> int:
        return self.EPERM


def SIGINT(S_IRUSR: int, M_PI: float = 3.0) -> float:
    CR0 = S_IRUSR * 2
    return CR0 + M_PI


print(TMP_MAX, PATH_MAX, OVERFLOW, LITTLE_ENDIAN, B0 + B50, [f.name for f in Flow], Flow.OVERFLOW)
s = Stat(3)
print(s.EPERM, s.st_mtime, s.st_atime, s.major(), SIGINT(2), SIGINT(S_IRUSR=1, M_PI=1.5), getattr(s, "EPERM"))
