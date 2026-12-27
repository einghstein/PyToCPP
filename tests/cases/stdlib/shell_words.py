"""shlex, warnings, platform and typing.cast."""
import platform
import shlex
import warnings
from typing import Any, Dict, List, cast

for text in ("a 'b c' \"d \\\" \\x e\" f\\ g", "", "'' x", "a#b # c", "x'y'\"z\"", "'open", "end\\", '"open'):
    for comments in (False, True):
        try:
            print(shlex.split(text, comments))
        except ValueError as e:
            print("ValueError", e)
print(shlex.quote("it's"), shlex.quote("plain-1.txt"), shlex.quote(""), shlex.join(["ls", "a b", "$x"]))
with warnings.catch_warnings():
    warnings.simplefilter("error")
    try:
        warnings.warn("careful", DeprecationWarning)
    except DeprecationWarning as e:
        print("raised", e)
    warnings.simplefilter("ignore")
    warnings.warn("not shown")
print(platform.system(), platform.python_implementation(), platform.machine() != "")
x: Any = {"a": [1, 2]}
y = cast(Dict[str, List[int]], x)
print(y["a"][1] + 1, cast("int", 3))
