# expect-error: the values in class K\(str, Enum\) must all be of type str
from enum import Enum
class K(str, Enum):
    A = 1
print(K.A.value)
