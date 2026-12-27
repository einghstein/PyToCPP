# expect-error: os.environ is always a dict\[str, str\], but here it shares a variable with a dict of other types
import os
from typing import Any


def names(env: Any = None) -> list[Any]:
    table: Any = os.environ if env is None else env
    return [k for k in table]


print(len(names()), names({1: "a", "b": 2}))
