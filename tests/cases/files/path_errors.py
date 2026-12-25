"""The text of OSErrors for Path arguments, and with two names."""
import os
from pathlib import Path
p = Path("nope") / "x"
for f in (lambda: os.remove(p), lambda: os.listdir(p), lambda: os.rmdir(p), lambda: os.mkdir(p), lambda: open(p), lambda: p.read_text(), lambda: p.unlink(),
          lambda: p.mkdir(), lambda: os.path.getsize(p), lambda: os.rename(p, "y"), lambda: os.rename("a", "b"), lambda: os.makedirs("/proc/x/y"), lambda: p.stat(), lambda: os.chdir(p), lambda: p.rename("z"),
          lambda: list(p.iterdir()), lambda: os.remove("a")):
    try:
        f()
    except OSError as e:
        print(e, repr(e.filename), e.errno)
