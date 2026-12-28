"""An installed package that looks at the interpreter in ways that have one answer here."""
import io
import logging
import os

import habits
from habits import Atom, Entry, Source

print(habits.NAMES, habits.hex_number("a 0X12", pos=2), habits.hex_number("12"))
print(os.path.basename(habits.calling_folder()), os.path.exists(os.path.join(habits.calling_folder(), "main.py")))
print(Atom(1) != Atom(1), Atom(1) != Atom(2), Atom(1) != "x", len({Atom(3), Atom(3), Atom(4)}), Entry().size())
print(habits.counted(4))
logging.getLogger("pack.part")
print(habits.known_logger("pack.part"), habits.known_logger("pack"), habits.known_logger("other"))

source = Source(io.BytesIO(b"first line\nsecond line\n"))
part = source.part(6, 11)
print(part.size, part.read(4), part.tell(), part.read(), part.seek(0), list(part), part.closed)
with source.part(0, 5) as p:
    print(p.getvalue(), p.seek(-2, os.SEEK_END), p.read(), p.readable())
print(p.closed)
try:
    p.read()
except ValueError as e:
    print("error", e)
try:
    source.part(-1, 2)
except OSError as e:
    print("error", e)
mine = Source(__file__)
print(mine.part(0, 9).read())
del mine
