# expect-error: auto\(\) in the class K\(str, Enum\) is not supported
from enum import Enum, auto
class K(str, Enum):
    A = auto()
print(K.A)
