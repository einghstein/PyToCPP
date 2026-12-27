"""fnmatch, glob and shlex."""
from __future__ import annotations

import fnmatch
import glob
import os
import shlex
import tempfile
from fnmatch import fnmatchcase

for name, pattern in (("notes.txt", "*.txt"), ("a1", "[a-c][0-9]"), ("d1", "[!a-c]?"), ("x*y", "x[*]y"), ("", "*"),
                      ("a.b.c", "a.*.c"), ("[", "["), ("ab", "a[]b]"), ("a]", "a[]b]"), ("Ä", "?")):
    print(name, pattern, fnmatchcase(name, pattern), fnmatch.fnmatch(name, pattern))
print(fnmatch.filter(["a.py", "b.txt", "c.py", ".py"], "*.py"))

with tempfile.TemporaryDirectory() as root:
    for path in ("a.py", "b.py", "c.txt", ".hidden.py", "sub/d.py", "sub/deep/e.py", "sub/.secret/f.py", "[x].py"):
        full = os.path.join(root, path)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "w") as f:
            f.write(path)

    def show(pattern: str, **options: bool) -> None:
        found = glob.glob(os.path.join(root, pattern), **options)
        print(pattern, sorted(os.path.relpath(p, root) + ("/" if p.endswith("/") else "") for p in found))

    for pattern in ("*.py", "*", ".*", "sub/*", "*/", "*/*.py", "sub/*/e.py", "nothing*", "a.py", "missing.py", "[ab].py"):
        show(pattern)
    show("**/*.py", recursive=True)
    show("**", recursive=True)
    show("sub/**/", recursive=True)
    show("**/*.py", recursive=True, include_hidden=True)
    print(sorted(glob.glob("*.py", root_dir=root)), sorted(glob.glob("**/e.py", root_dir=root, recursive=True)))
    print(sum(1 for _ in glob.iglob(os.path.join(root, "*"))))
    print([os.path.basename(p) for p in glob.glob(os.path.join(glob.escape(root), glob.escape("[x].py")))])
print(glob.escape("a*b?[c]"), glob.has_magic("a*"), glob.has_magic("a"))

for line in ("cp 'my file' \"to here\"", r"a\ b c\\d", "x='1 2'\"3\" y", "one # two", "''", "", '"a \\"q\\" b"'):
    print(shlex.split(line), shlex.split(line, comments=True), shlex.split(line, posix=False))
for line in ("'open", '"open', "end\\"):
    try:
        print(shlex.split(line))
    except ValueError as e:
        print("ValueError", e)
words = ["plain", "two words", "it's", "", "a/b-c_d.e", "$HOME", "ü"]
print([shlex.quote(w) for w in words])
joined = shlex.join(words)
print(joined, shlex.split(joined) == words)
